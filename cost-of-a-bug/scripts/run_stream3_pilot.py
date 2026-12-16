#!/usr/bin/env python3
"""Stream 3 Equal-Budget Generation + Cross-Family Verification Pilot Runner.

Implements Protocol Section 8 on a balanced 10-PR pilot slice
(5 defect PRs + 5 paired human-verified clean PRs across Python, Go, TypeScript, Java, C++):

Tracks (Strict Cross-Family Verifiers):
  - Generator `gpt-6.2-sol`       -> Verifier `claude-sonnet-5-5` (low)
  - Generator `claude-sonnet-5-5` -> Verifier `gpt-6.2-sol` (low)

Arms per PR per Track (on `repo_context`):
  - Arm A (`high`):                    1 x `high` generation pass (baseline budget B)
  - Arm B (`high_verified`):           Arm A candidates -> cross-family KEEP/DROP verifier
  - Arm C (`low_multi_verified`):      3 x `low` passes -> deterministic dedup -> cross-family verifier
  - Arm D (`low_exhaustive_verified`): 1 x `low` exhaustive pass -> cross-family verifier

Strict provenance & guardrails:
  - Every generation and verification call writes to its own immutable receipt directory.
  - Completed receipts are never overwritten on resume.
  - Verifier receives ONLY one candidate finding + its localized `relevant` code excerpt
    and may return ONLY KEEP or DROP (no new findings).
  - 100% of generation + verification tokens, uncached list-price USD, and latency are tracked.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import statistics
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench.runner import load_pack_text
from tracecr_bench.scorer import (
    CROSS_FAMILY_JUDGES,
    JUDGE_SYSTEM,
    build_judge_prompt,
    parse_judge_matches,
)
from tracecr_bench.transport import call_model, write_json

MANIFEST_DIR = ROOT / "data" / "manifests"
RUNS_DIR = ROOT / "runs"

# Balanced 5-language paired pilot slice (5 defect PRs + 5 human-verified clean PRs; 4/5 same-repo)
PILOT_DEFECT_IDS = [
    "infiniflow__ragflow#pr7151",       # Python (l1=10, l0=3)
    "microsoft__typescript-go#pr1446",  # Go     (l1=13, l0=4)
    "n8n-io__n8n#pr20188",              # TS     (l1=6,  l0=4)
    "keycloak__keycloak#pr40283",       # Java   (l1=17, l0=2)
    "ClickHouse__ClickHouse#pr80391",   # C++    (l1=7,  l0=4)
]

PILOT_CLEAN_IDS = [
    "open-feature__python-sdk#pr577",   # Python (paired w/ ragflow#7151)
    "microsoft__typescript-go#pr4142",  # Go     (same-repo pair)
    "n8n-io__n8n#pr30900",              # TS     (same-repo pair)
    "keycloak__keycloak#pr33832",       # Java   (same-repo pair)
    "ClickHouse__ClickHouse#pr93108",   # C++    (same-repo pair)
]

# Strict cross-family verifier mapping (Protocol §8.5 Guardrail 2)
CROSS_FAMILY_VERIFIER: dict[str, tuple[str, str]] = {
    "gpt-6.2-sol": ("claude-sonnet-5-5", "low"),
    "claude-sonnet-5-5": ("gpt-6.2-sol", "low"),
}

# Frozen uncached list pricing ($ per 1M tokens) for consistent cross-provider USD accounting
PRICING_PER_1M: dict[str, dict[str, float]] = {
    "claude-sonnet-5-5": {"input": 3.00, "output": 15.00},
    "gpt-6.2-sol": {"input": 2.50, "output": 15.00},
    "deepseek-v4.1-flash": {"input": 0.27, "output": 1.10},
}

STANDARD_GEN_SYSTEM = (
    "You are an expert software engineer performing a careful, grounded code review. "
    "Base your findings ONLY on the provided Pull Request packet. Do not assume unshown "
    "repository behavior unless it is explicitly visible in the packet. "
    "For every finding, include a calibrated `confidence` score between 0.0 and 1.0 "
    "(where 1.0 means certain real defect and 0.1 means speculative concern). "
    "Return ONLY a single valid JSON object with no surrounding markdown commentary:\n"
    '{"findings": [{"path": "relative/file/path", "start_line": 1, "end_line": 1, '
    '"side": "right", "category": "Code Defect | Security Vulnerability | Performance | '
    'Maintainability and Readability", "severity": "high | medium | low", '
    '"confidence": 0.85, '
    '"comment": "Concrete explanation of the defect and why it occurs."}]}\n'
    'If the PR contains no material defects, return {"findings": []}. '
    "Do not call any tools."
)

EXHAUSTIVE_GEN_SYSTEM = (
    "You are an expert software engineer performing an EXHAUSTIVE first-pass defect discovery "
    "code review. Your goal is high recall: report ALL plausible code defects, edge-case bugs, "
    "security issues, race conditions, API/contract mismatches, and regressions supported by the "
    "provided Pull Request packet (a separate downstream verifier will filter false alarms). "
    "Still base every candidate ONLY on the provided packet—do not invent unseen code—and assign "
    "an honest calibrated `confidence` score between 0.0 and 1.0 to each finding. "
    "Return ONLY a single valid JSON object with no surrounding markdown commentary:\n"
    '{"findings": [{"path": "relative/file/path", "start_line": 1, "end_line": 1, '
    '"side": "right", "category": "Code Defect | Security Vulnerability | Performance | '
    'Maintainability and Readability", "severity": "high | medium | low", '
    '"confidence": 0.65, '
    '"comment": "Concrete explanation of the candidate defect and why it occurs."}]}\n'
    'If the PR contains no plausible defects, return {"findings": []}. '
    "Do not call any tools."
)

VERIFIER_SYSTEM = (
    "You are a strict, skeptical code-review verifier deciding whether a single candidate finding "
    "should be KEPT (sent to an automated patching stage) or DROPPED (filtered out as a false "
    "positive, speculative concern, style nitpick, or unsupported claim).\n"
    "Rules:\n"
    "1. Evaluate ONLY the single candidate finding against the provided PR diff and surrounding "
    "code excerpt.\n"
    "2. Output KEEP only if the finding identifies a concrete, verifiable defect, bug, security "
    "issue, or broken invariant clearly supported by the shown code.\n"
    "3. Output DROP if the claim is contradicted by the code, relies on unshown assumptions, "
    "is merely a minor style/readability preference, or describes intended behavior.\n"
    "4. Do NOT invent or suggest new findings.\n"
    "Return ONLY a single valid JSON object with no surrounding markdown:\n"
    '{"verdict": "KEEP | DROP", "confidence": 0.85, "reason": "One concise grounded sentence."}\n'
    "Do not call any tools."
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def estimate_list_cost_usd(model: str, input_tokens: int | None, output_tokens: int | None) -> float:
    rates = PRICING_PER_1M.get(model, {"input": 3.00, "output": 15.00})
    in_tok = max(0, int(input_tokens or 0))
    out_tok = max(0, int(output_tokens or 0))
    return (in_tok * rates["input"] + out_tok * rates["output"]) / 1_000_000.0


def parse_findings_with_confidence(text: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    raw = (text or "").strip()
    if not raw:
        return None, "empty_text"
    candidates: list[str] = []
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidates.extend(reversed(fenced))
    if raw.startswith("{") and raw.endswith("}"):
        candidates.append(raw)
    elif "{" in raw and "}" in raw:
        candidates.append(raw[raw.find("{") : raw.rfind("}") + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("findings"), list):
            parsed: list[dict[str, Any]] = []
            valid = True
            for x in obj["findings"]:
                if not (isinstance(x, dict) and isinstance(x.get("path"), str) and x.get("path")
                        and isinstance(x.get("comment"), str) and x.get("comment")):
                    valid = False
                    break
                item = dict(x)
                try:
                    c = float(item.get("confidence", 0.5))
                    item["confidence"] = max(0.0, min(1.0, c))
                except (TypeError, ValueError):
                    item["confidence"] = 0.5
                parsed.append(item)
            if valid:
                return parsed, None
    return None, "json_schema_mismatch"


def parse_verifier_json(text: str) -> tuple[dict[str, Any] | None, str | None]:
    raw = (text or "").strip()
    if not raw:
        return None, "empty_text"
    candidates: list[str] = []
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidates.extend(reversed(fenced))
    if raw.startswith("{") and raw.endswith("}"):
        candidates.append(raw)
    elif "{" in raw and "}" in raw:
        candidates.append(raw[raw.find("{") : raw.rfind("}") + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            verdict = str(obj.get("verdict") or "").strip().upper()
            if verdict in ("KEEP", "DROP"):
                try:
                    conf = float(obj.get("confidence", 0.5))
                    conf = max(0.0, min(1.0, conf))
                except (TypeError, ValueError):
                    conf = 0.5
                return {
                    "verdict": verdict,
                    "confidence": conf,
                    "reason": str(obj.get("reason") or "")[:500],
                }, None
    return None, "verifier_json_mismatch"


def _norm_path(p: str) -> str:
    return (p or "").strip().lstrip("./")


def _word_set(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z0-9_]{3,}", (text or "").lower())}


def deduplicate_findings(findings_lists: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Deterministically deduplicate findings across m passes (Arm C).

    Two findings are merged if they target the same normalized file path AND either:
      - their line ranges overlap within +/- 5 lines AND share >= 0.20 token Jaccard, OR
      - their line ranges overlap within +/- 2 lines, OR
      - their comment token Jaccard is >= 0.45 on the same file.
    Keeps the representative with the highest confidence and records `support_count`.
    """
    clusters: list[dict[str, Any]] = []
    for pass_idx, flist in enumerate(findings_lists):
        for f in flist:
            fpath = _norm_path(f.get("path", ""))
            try:
                fs = int(f.get("start_line") or 0)
                fe = int(f.get("end_line") or fs)
            except (TypeError, ValueError):
                fs, fe = 0, 0
            words = _word_set(f.get("comment", ""))
            matched_cluster = None
            for cl in clusters:
                if cl["norm_path"] != fpath:
                    continue
                cs, ce = cl["start_line"], cl["end_line"]
                overlap_5 = fs > 0 and cs > 0 and not (fe + 5 < cs or ce + 5 < fs)
                overlap_2 = fs > 0 and cs > 0 and not (fe + 2 < cs or ce + 2 < fs)
                union = words | cl["words"]
                jacc = (len(words & cl["words"]) / len(union)) if union else 0.0
                if (overlap_5 and jacc >= 0.20) or overlap_2 or jacc >= 0.45:
                    matched_cluster = cl
                    break
            if matched_cluster is None:
                rep = dict(f)
                rep["support_count"] = 1
                rep["source_passes"] = [pass_idx]
                clusters.append({
                    "norm_path": fpath,
                    "start_line": fs,
                    "end_line": fe,
                    "words": set(words),
                    "rep": rep,
                })
            else:
                matched_cluster["words"] |= words
                if pass_idx not in matched_cluster["rep"]["source_passes"]:
                    matched_cluster["rep"]["source_passes"].append(pass_idx)
                    matched_cluster["rep"]["support_count"] = len(matched_cluster["rep"]["source_passes"])
                # Keep higher-confidence wording as representative
                if float(f.get("confidence", 0.5)) > float(matched_cluster["rep"].get("confidence", 0.5)):
                    sc = matched_cluster["rep"]["support_count"]
                    sp = list(matched_cluster["rep"]["source_passes"])
                    rep = dict(f)
                    rep["support_count"] = sc
                    rep["source_passes"] = sp
                    matched_cluster["rep"] = rep
    return [c["rep"] for c in clusters]


def extract_relevant_excerpt(pack_text: str, finding: dict[str, Any], max_chars: int = 16000) -> str:
    """Extract ONLY PR header + target file diff + surrounding lines (+/-60) from repo_context.txt."""
    target_path = _norm_path(finding.get("path", ""))
    try:
        start_line = int(finding.get("start_line") or 1)
        end_line = int(finding.get("end_line") or start_line)
    except (TypeError, ValueError):
        start_line, end_line = 1, 1

    lines = pack_text.splitlines()
    # 1. PR Header (up to ## Unified Diff)
    header_lines: list[str] = []
    diff_start = 0
    for i, ln in enumerate(lines):
        if ln.startswith("## Unified Diff"):
            diff_start = i
            break
        header_lines.append(ln)

    # 2. Extract file-specific diff hunk
    file_diff_lines: list[str] = []
    in_target_diff = False
    full_files_start = len(lines)
    for i in range(diff_start, len(lines)):
        ln = lines[i]
        if ln.startswith("## Full Modified Files"):
            full_files_start = i
            break
        if ln.startswith("diff --git "):
            in_target_diff = (target_path in ln) or (Path(target_path).name in ln)
        if in_target_diff:
            file_diff_lines.append(ln)

    # 3. Extract surrounding code window from Full Modified Files or 1-Hop Related Files
    file_content_lines: list[str] = []
    in_target_file = False
    for i in range(full_files_start, len(lines)):
        ln = lines[i]
        if ln.startswith("### File: `") or ln.startswith("### Related File: `"):
            if in_target_file:
                break
            m = re.search(r"`([^`]+)`", ln)
            if m:
                fpath = _norm_path(m.group(1))
                if fpath == target_path or fpath.endswith("/" + target_path) or target_path.endswith("/" + fpath):
                    in_target_file = True
                    continue
        elif in_target_file:
            if ln.startswith("## "):
                break
            file_content_lines.append(ln)

    # Strip code fence if present
    if file_content_lines and file_content_lines[0].startswith("```"):
        file_content_lines = file_content_lines[1:]
    if file_content_lines and file_content_lines[-1].startswith("```"):
        file_content_lines = file_content_lines[:-1]

    window_lines: list[str] = []
    if file_content_lines:
        lo = max(1, start_line - 60)
        hi = min(len(file_content_lines), max(end_line, start_line) + 60)
        for idx in range(lo, hi + 1):
            window_lines.append(f"{idx:5d} | {file_content_lines[idx - 1]}")

    parts = [
        "=== PR HEADER ===",
        "\n".join(header_lines[:12]),
        f"\n=== TARGET FILE DIFF ({target_path}) ===",
        ("\n".join(file_diff_lines))[:9000] if file_diff_lines else "(No direct diff block matched target path; see code window below.)",
        f"\n=== SURROUNDING CODE WINDOW ({target_path}, lines {max(1, start_line - 60)}-{max(end_line, start_line) + 60}) ===",
        ("\n".join(window_lines))[:7000] if window_lines else "(Target file text not found in pack.)",
    ]
    out = "\n".join(parts)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n...[truncated]..."
    return out


def candidate_fingerprint(finding: dict[str, Any]) -> str:
    norm = {
        "path": _norm_path(finding.get("path", "")),
        "start_line": int(finding.get("start_line") or 0),
        "end_line": int(finding.get("end_line") or 0),
        "comment": (finding.get("comment") or "").strip(),
    }
    return hashlib.sha256(json.dumps(norm, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def run_cached_call(
    call_dir: Path,
    model: str,
    system: str,
    prompt: str,
    *,
    effort: str,
    max_output_tokens: int,
    timeout: int = 360,
    temperature: float | None = None,
) -> dict[str, Any]:
    """Run or resume a single model call with immutable receipt caching."""
    summary_path = call_dir / "call_summary.json"
    if summary_path.exists():
        rec = json.loads(summary_path.read_text(encoding="utf-8"))
        if rec.get("status") == "DELIVERED":
            return rec
    rec = call_model(
        call_dir=call_dir,
        model=model,
        system=system,
        prompt=prompt,
        effort=effort,
        max_output_tokens=max_output_tokens,
        temperature=temperature,
    )
    rec["list_cost_usd"] = round(
        estimate_list_cost_usd(model, rec.get("input_tokens"), rec.get("output_tokens")), 6
    )
    write_json(summary_path, rec)
    return rec


def load_pilot_prs() -> list[dict[str, Any]]:
    defect_all = json.loads((MANIFEST_DIR / "first_study_defect_20.json").read_text(encoding="utf-8"))["prs"]
    clean_all = json.loads((MANIFEST_DIR / "first_study_clean_16_human_verified.json").read_text(encoding="utf-8"))["prs"]
    d_map = {p["instance_id"]: p for p in defect_all}
    c_map = {p["instance_id"]: p for p in clean_all}

    prs: list[dict[str, Any]] = []
    for pid in PILOT_DEFECT_IDS:
        p = dict(d_map[pid])
        p["split"] = "defect"
        prs.append(p)
    for pid in PILOT_CLEAN_IDS:
        p = dict(c_map[pid])
        p["split"] = "clean"
        prs.append(p)
    return prs


def score_defect_findings_cross_family(
    judge_dir: Path,
    gen_model: str,
    pr: dict[str, Any],
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Score surviving findings on a defect PR using 2-judge cross-family consensus."""
    refs = pr.get("reference_comments", [])
    n_l1 = sum(1 for r in refs if r.get("label") == 1)
    n_l0 = sum(1 for r in refs if r.get("label") == 0)
    if not findings:
        return {
            "n_findings": 0,
            "tp_label1": 0,
            "fp_label0_traps": 0,
            "unmatched": 0,
            "total_label1": n_l1,
            "total_label0": n_l0,
            "recall_label1": 0.0,
            "matched_l1_ref_indices": [],
            "matched_l0_ref_indices": [],
            "matched_finding_indices_l1": [],
            "matched_finding_indices_l0": [],
            "judge_status": "EMPTY_FINDINGS",
        }

    judges = CROSS_FAMILY_JUDGES[gen_model]
    prompt = build_judge_prompt(pr["instance_id"], refs, findings)
    judge_matches: list[set[tuple[int, int]]] = []
    for j_model, j_effort in judges:
        j_dir = judge_dir / f"{j_model}__{j_effort}"
        rec = run_cached_call(
            call_dir=j_dir,
            model=j_model,
            system=JUDGE_SYSTEM,
            prompt=prompt,
            effort=j_effort,
            max_output_tokens=2048,
            timeout=180,
            temperature=0.0 if j_model == "deepseek-v4.1-flash" else None,
        )
        if rec.get("status") != "DELIVERED":
            return {"n_findings": len(findings), "judge_status": f"JUDGE_ERR:{j_model}:{rec.get('status')}"}
        try:
            ms = parse_judge_matches(rec.get("text", ""))
        except ValueError as e:
            return {"n_findings": len(findings), "judge_status": f"JUDGE_PARSE_ERR:{j_model}:{e}"}
        pairs = set()
        for m in ms:
            fi, ri = m["finding_idx"], m["ref_idx"]
            if 0 <= fi < len(findings) and 0 <= ri < len(refs):
                pairs.add((fi, ri))
        judge_matches.append(pairs)

    # Consensus: intersection of the 2 independent cross-family judges (matches scorer.py)
    consensus = judge_matches[0] & judge_matches[1]
    l1_refs = sorted({ri for _, ri in consensus if refs[ri].get("label") == 1})
    l0_refs = sorted({ri for _, ri in consensus if refs[ri].get("label") == 0})
    l1_fidx = sorted({fi for fi, ri in consensus if refs[ri].get("label") == 1})
    l0_fidx = sorted({fi for fi, ri in consensus if refs[ri].get("label") == 0})
    matched_fidx = set(l1_fidx) | set(l0_fidx)
    return {
        "n_findings": len(findings),
        "tp_label1": len(l1_refs),
        "fp_label0_traps": len(l0_refs),
        "unmatched": len(findings) - len(matched_fidx),
        "total_label1": n_l1,
        "total_label0": n_l0,
        "recall_label1": round(len(l1_refs) / n_l1, 4) if n_l1 else 0.0,
        "matched_l1_ref_indices": l1_refs,
        "matched_l0_ref_indices": l0_refs,
        "matched_finding_indices_l1": l1_fidx,
        "matched_finding_indices_l0": l0_fidx,
        "judge_status": "OK",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Stream 3 Equal-Budget Cross-Family Pilot.")
    parser.add_argument("--run-id", default="stream3_pilot")
    parser.add_argument("--models", nargs="+", default=["gpt-6.2-sol", "claude-sonnet-5-5"])
    parser.add_argument("--multi-m", type=int, default=3)
    parser.add_argument("--workers-per-provider", type=int, default=2)
    parser.add_argument("--skip-judge", action="store_true")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    prs = load_pilot_prs()

    write_json(run_dir / "pricing_snapshot.json", {
        "created_at": utc_now(),
        "unit": "USD per 1M tokens (uncached list pricing)",
        "rates": PRICING_PER_1M,
    })
    write_json(run_dir / "pilot_manifest.json", {
        "created_at": utc_now(),
        "protocol_section": "PROTOCOL.md Section 8 (Stream 3)",
        "context": "repo_context",
        "models": args.models,
        "verifiers": {m: CROSS_FAMILY_VERIFIER[m] for m in args.models},
        "multi_m": args.multi_m,
        "defect_prs": PILOT_DEFECT_IDS,
        "clean_prs": PILOT_CLEAN_IDS,
        "total_prs": len(prs),
    })

    # Pre-load verified repo_context packs
    packs: dict[str, tuple[str, str]] = {}
    for pr in prs:
        packs[pr["instance_id"]] = load_pack_text(pr, "repo_context")

    # Provider semaphores to prevent rate-limit bursts
    provider_sems = {
        "gpt-6.2-sol": threading.Semaphore(args.workers_per_provider),
        "claude-sonnet-5-5": threading.Semaphore(args.workers_per_provider),
        "deepseek-v4.1-flash": threading.Semaphore(3),
    }

    def guarded_call(call_dir: Path, model: str, system: str, prompt: str, *, effort: str, max_output_tokens: int, timeout: int = 360) -> dict[str, Any]:
        sem = provider_sems[model]
        with sem:
            return run_cached_call(
                call_dir=call_dir,
                model=model,
                system=system,
                prompt=prompt,
                effort=effort,
                max_output_tokens=max_output_tokens,
                timeout=timeout,
            )

    print(f"[Stream 3 Pilot] Starting {len(prs)} PRs x {len(args.models)} tracks (cross-family verifiers)...", flush=True)

    # --- STAGE 1: GENERATION (Arms A, C[0..m-1], D) ---
    # Interleave models round-robin so both provider lanes stay saturated concurrently
    per_model_gen: dict[str, list[tuple[str, str, str, int, dict[str, Any]]]] = {m: [] for m in args.models}
    for model in args.models:
        for pr in prs:
            per_model_gen[model].append((model, pr["instance_id"], "high", 0, pr))
            for rep in range(args.multi_m):
                per_model_gen[model].append((model, pr["instance_id"], "low_multi", rep, pr))
            per_model_gen[model].append((model, pr["instance_id"], "low_exhaustive", 0, pr))
    gen_jobs: list[tuple[str, str, str, int, dict[str, Any]]] = []
    max_len = max(len(v) for v in per_model_gen.values())
    for i in range(max_len):
        for model in args.models:
            if i < len(per_model_gen[model]):
                gen_jobs.append(per_model_gen[model][i])

    gen_results: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    gen_lock = threading.Lock()
    done_gen = 0

    def _run_gen(job: tuple[str, str, str, int, dict[str, Any]]) -> None:
        nonlocal done_gen
        model, pr_id, mode, rep, _pr = job
        pack_text, pack_sha = packs[pr_id]
        pr_slug = pr_id.replace("#", "__")
        cdir = run_dir / "receipts" / "gen" / model / pr_slug / f"{mode}_rep{rep}"
        if mode == "high":
            effort, system = "high", STANDARD_GEN_SYSTEM
        elif mode == "low_multi":
            effort, system = "low", STANDARD_GEN_SYSTEM
        else:
            effort, system = "low", EXHAUSTIVE_GEN_SYSTEM

        prompt = f"Review the following Pull Request packet and return ONLY the JSON findings object.\n\n{pack_text}"
        rec = guarded_call(cdir, model, system, prompt, effort=effort, max_output_tokens=4096, timeout=420)
        findings, parse_err = (parse_findings_with_confidence(rec.get("text", "")) if rec.get("status") == "DELIVERED" else (None, rec.get("status")))
        out = {
            "model": model,
            "pr_id": pr_id,
            "mode": mode,
            "rep": rep,
            "pack_sha256": pack_sha,
            "status": rec.get("status"),
            "parse_error": parse_err,
            "findings": findings if findings is not None else [],
            "input_tokens": rec.get("input_tokens") or 0,
            "output_tokens": rec.get("output_tokens") or 0,
            "reasoning_tokens": rec.get("reasoning_tokens") or 0,
            "latency_s": rec.get("elapsed_seconds") or rec.get("latency_s") or 0.0,
            "list_cost_usd": rec.get("list_cost_usd") or 0.0,
            "cost_usd_reported": rec.get("cost_usd_reported"),
        }
        with gen_lock:
            gen_results[(model, pr_id, mode, rep)] = out
            done_gen += 1
            print(
                f"  [GEN {done_gen:3d}/{len(gen_jobs)}] {model:17s} | {mode:14s} r{rep} | {pr_id:34s} | "
                f"{out['status']} n={len(out['findings']):2d} ${out['list_cost_usd']:.4f} {out['latency_s']:.1f}s",
                flush=True,
            )

    def _run_model_lane(jobs: list[tuple[str, str, str, int, dict[str, Any]]]) -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers_per_provider) as ex:
            list(ex.map(_run_gen, jobs))

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.models)) as lane_ex:
        list(lane_ex.map(_run_model_lane, [per_model_gen[m] for m in args.models]))

    # --- STAGE 2: CROSS-FAMILY VERIFICATION (Arms B, C, D) ---
    # Collect unique (gen_model, pr_id, candidate_fp) to verify once per candidate per track
    verify_tasks: dict[tuple[str, str, str], dict[str, Any]] = {}
    arm_candidates: dict[tuple[str, str, str], list[dict[str, Any]]] = {}

    for model in args.models:
        for pr in prs:
            pr_id = pr["instance_id"]
            # Arm A & B candidates: from high rep0
            high_cands = list(gen_results[(model, pr_id, "high", 0)]["findings"])
            arm_candidates[(model, pr_id, "A_high")] = high_cands
            arm_candidates[(model, pr_id, "B_high_verified")] = high_cands

            # Arm C candidates: deduplicated union of m low passes
            low_lists = [gen_results[(model, pr_id, "low_multi", r)]["findings"] for r in range(args.multi_m)]
            dedup_cands = deduplicate_findings(low_lists)
            arm_candidates[(model, pr_id, "C_low_multi_verified")] = dedup_cands

            # Arm D candidates: low_exhaustive rep0
            exh_cands = list(gen_results[(model, pr_id, "low_exhaustive", 0)]["findings"])
            arm_candidates[(model, pr_id, "D_low_exhaustive_verified")] = exh_cands

            for arm_name in ("B_high_verified", "C_low_multi_verified", "D_low_exhaustive_verified"):
                for f in arm_candidates[(model, pr_id, arm_name)]:
                    fp = candidate_fingerprint(f)
                    if (model, pr_id, fp) not in verify_tasks:
                        verify_tasks[(model, pr_id, fp)] = f

    print(f"\n[Stream 3 Pilot] Stage 2: Verifying {len(verify_tasks)} unique candidates via cross-family verifiers...", flush=True)
    verify_results: dict[tuple[str, str, str], dict[str, Any]] = {}
    ver_lock = threading.Lock()
    done_ver = 0

    def _run_ver(item: tuple[tuple[str, str, str], dict[str, Any]]) -> None:
        nonlocal done_ver
        (gen_model, pr_id, fp), finding = item
        v_model, v_effort = CROSS_FAMILY_VERIFIER[gen_model]
        pack_text, _ = packs[pr_id]
        excerpt = extract_relevant_excerpt(pack_text, finding)
        pr_slug = pr_id.replace("#", "__")
        cdir = run_dir / "receipts" / "verify" / f"{gen_model}__by__{v_model}" / pr_slug / fp
        prompt = (
            f"=== CANDIDATE FINDING ===\n"
            f"path: {finding.get('path')}\n"
            f"lines: {finding.get('start_line')}-{finding.get('end_line')}\n"
            f"category: {finding.get('category')}\n"
            f"severity: {finding.get('severity')}\n"
            f"comment: {finding.get('comment')}\n\n"
            f"{excerpt}\n\n"
            f"Return ONLY the JSON verdict object (KEEP or DROP)."
        )
        rec = guarded_call(cdir, v_model, VERIFIER_SYSTEM, prompt, effort=v_effort, max_output_tokens=512, timeout=180)
        parsed, perr = (parse_verifier_json(rec.get("text", "")) if rec.get("status") == "DELIVERED" else (None, rec.get("status")))
        out = {
            "gen_model": gen_model,
            "verifier_model": v_model,
            "verifier_effort": v_effort,
            "pr_id": pr_id,
            "fp": fp,
            "status": rec.get("status"),
            "parse_error": perr,
            "verdict": parsed["verdict"] if parsed else "KEEP",  # fail-safe: if verifier fails, mark error & note
            "verifier_ok": parsed is not None,
            "verifier_confidence": parsed["confidence"] if parsed else None,
            "reason": parsed["reason"] if parsed else "",
            "input_tokens": rec.get("input_tokens") or 0,
            "output_tokens": rec.get("output_tokens") or 0,
            "reasoning_tokens": rec.get("reasoning_tokens") or 0,
            "latency_s": rec.get("elapsed_seconds") or rec.get("latency_s") or 0.0,
            "list_cost_usd": rec.get("list_cost_usd") or 0.0,
        }
        with ver_lock:
            verify_results[(gen_model, pr_id, fp)] = out
            done_ver += 1
            if done_ver % 10 == 0 or done_ver == len(verify_tasks):
                print(f"  [VER {done_ver:3d}/{len(verify_tasks)}] {gen_model} -> {v_model} | {pr_id} | {out['verdict']}", flush=True)

    ver_by_model: dict[str, list[tuple[tuple[str, str, str], dict[str, Any]]]] = {}
    for item in verify_tasks.items():
        gm = item[0][0]
        ver_by_model.setdefault(gm, []).append(item)

    def _run_ver_lane(items: list[tuple[tuple[str, str, str], dict[str, Any]]]) -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers_per_provider) as ex:
            list(ex.map(_run_ver, items))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(ver_by_model))) as lane_ex:
        list(lane_ex.map(_run_ver_lane, list(ver_by_model.values())))

    # --- STAGE 3: ASSEMBLE ARMS & CROSS-FAMILY JUDGE SCORING ---
    print("\n[Stream 3 Pilot] Stage 3: Assembling arm outputs and running 2-judge cross-family scoring...", flush=True)
    arm_records: list[dict[str, Any]] = []
    for model in args.models:
        v_model, v_effort = CROSS_FAMILY_VERIFIER[model]
        for pr in prs:
            pr_id = pr["instance_id"]
            pr_slug = pr_id.replace("#", "__")
            split = pr["split"]

            # Precompute gen costs
            g_high = gen_results[(model, pr_id, "high", 0)]
            g_lows = [gen_results[(model, pr_id, "low_multi", r)] for r in range(args.multi_m)]
            g_exh = gen_results[(model, pr_id, "low_exhaustive", 0)]

            arm_specs = [
                ("A_high", [g_high], False),
                ("B_high_verified", [g_high], True),
                ("C_low_multi_verified", g_lows, True),
                ("D_low_exhaustive_verified", [g_exh], True),
            ]

            for arm_name, gen_list, use_ver in arm_specs:
                cands = arm_candidates[(model, pr_id, arm_name)]
                gen_cost = sum(g["list_cost_usd"] for g in gen_list)
                gen_in_tok = sum(g["input_tokens"] for g in gen_list)
                gen_out_tok = sum(g["output_tokens"] for g in gen_list)
                gen_rtok = sum(g["reasoning_tokens"] for g in gen_list)
                gen_lat_seq = sum(g["latency_s"] for g in gen_list)
                gen_lat_par = max((g["latency_s"] for g in gen_list), default=0.0)

                ver_cost = 0.0
                ver_in_tok = 0
                ver_out_tok = 0
                ver_rtok = 0
                ver_lat_seq = 0.0
                ver_lat_par = 0.0
                surviving: list[dict[str, Any]] = []
                dropped_count = 0

                if use_ver:
                    for f in cands:
                        fp = candidate_fingerprint(f)
                        vr = verify_results[(model, pr_id, fp)]
                        ver_cost += vr["list_cost_usd"]
                        ver_in_tok += vr["input_tokens"]
                        ver_out_tok += vr["output_tokens"]
                        ver_rtok += vr["reasoning_tokens"]
                        ver_lat_seq += vr["latency_s"]
                        ver_lat_par = max(ver_lat_par, vr["latency_s"])
                        if vr["verdict"] == "KEEP":
                            sf = dict(f)
                            sf["verifier_confidence"] = vr["verifier_confidence"]
                            sf["verifier_reason"] = vr["reason"]
                            surviving.append(sf)
                        else:
                            dropped_count += 1
                else:
                    surviving = list(cands)

                score_info: dict[str, Any] = {}
                if split == "defect" and not args.skip_judge:
                    jdir = run_dir / "receipts" / "judge" / model / arm_name / pr_slug
                    score_info = score_defect_findings_cross_family(jdir, model, pr, surviving)
                elif split == "clean":
                    score_info = {
                        "n_findings": len(surviving),
                        "clean_fp_leakage": len(surviving),
                        "judge_status": "CLEAN_SPLIT",
                    }

                arm_records.append({
                    "gen_model": model,
                    "verifier_model": v_model if use_ver else None,
                    "pr_id": pr_id,
                    "language": pr["language"],
                    "split": split,
                    "arm": arm_name,
                    "n_candidates_pre_verify": len(cands),
                    "n_dropped_by_verifier": dropped_count,
                    "n_surviving": len(surviving),
                    "gen_cost_usd": round(gen_cost, 6),
                    "ver_cost_usd": round(ver_cost, 6),
                    "total_cost_usd": round(gen_cost + ver_cost, 6),
                    "gen_input_tokens": gen_in_tok,
                    "gen_output_tokens": gen_out_tok,
                    "gen_reasoning_tokens": gen_rtok,
                    "ver_input_tokens": ver_in_tok,
                    "ver_output_tokens": ver_out_tok,
                    "ver_reasoning_tokens": ver_rtok,
                    "latency_seq_s": round(gen_lat_seq + ver_lat_seq, 2),
                    "latency_par_s": round(gen_lat_par + ver_lat_par, 2),
                    "score": score_info,
                    "surviving_findings": surviving,
                })

    # --- STAGE 4: AGGREGATE SUMMARY ---
    summary: dict[str, Any] = {}
    for model in args.models:
        for arm_name in ("A_high", "B_high_verified", "C_low_multi_verified", "D_low_exhaustive_verified"):
            d_rows = [r for r in arm_records if r["gen_model"] == model and r["arm"] == arm_name and r["split"] == "defect"]
            c_rows = [r for r in arm_records if r["gen_model"] == model and r["arm"] == arm_name and r["split"] == "clean"]
            all_rows = d_rows + c_rows

            tot_l1 = sum(r["score"].get("total_label1", 0) for r in d_rows)
            tp_l1 = sum(r["score"].get("tp_label1", 0) for r in d_rows)
            fp_l0 = sum(r["score"].get("fp_label0_traps", 0) for r in d_rows)
            unmatched_d = sum(r["score"].get("unmatched", 0) for r in d_rows)
            surv_d = sum(r["n_surviving"] for r in d_rows)
            cand_d = sum(r["n_candidates_pre_verify"] for r in d_rows)

            surv_c = sum(r["n_surviving"] for r in c_rows)
            cand_c = sum(r["n_candidates_pre_verify"] for r in c_rows)

            key = f"{model}|{arm_name}"
            summary[key] = {
                "gen_model": model,
                "verifier_model": CROSS_FAMILY_VERIFIER[model][0] if arm_name != "A_high" else None,
                "arm": arm_name,
                "n_defect_prs": len(d_rows),
                "n_clean_prs": len(c_rows),
                "defect_candidates_per_pr": round(cand_d / len(d_rows), 2) if d_rows else 0,
                "defect_surviving_per_pr": round(surv_d / len(d_rows), 2) if d_rows else 0,
                "defect_tp_label1_total": tp_l1,
                "defect_tp_label1_per_pr": round(tp_l1 / len(d_rows), 2) if d_rows else 0,
                "defect_pool_recall": round(tp_l1 / tot_l1, 4) if tot_l1 else 0,
                "defect_fp_label0_traps_total": fp_l0,
                "defect_unmatched_surviving": unmatched_d,
                "clean_candidates_per_pr": round(cand_c / len(c_rows), 2) if c_rows else 0,
                "clean_fp_leakage_per_pr": round(surv_c / len(c_rows), 2) if c_rows else 0,
                "clean_fp_leakage_total": surv_c,
                "mean_gen_cost_usd": round(statistics.mean(r["gen_cost_usd"] for r in all_rows), 5) if all_rows else 0,
                "mean_ver_cost_usd": round(statistics.mean(r["ver_cost_usd"] for r in all_rows), 5) if all_rows else 0,
                "mean_total_cost_usd": round(statistics.mean(r["total_cost_usd"] for r in all_rows), 5) if all_rows else 0,
                "mean_latency_par_s": round(statistics.mean(r["latency_par_s"] for r in all_rows), 1) if all_rows else 0,
                "mean_latency_seq_s": round(statistics.mean(r["latency_seq_s"] for r in all_rows), 1) if all_rows else 0,
            }

    report = {
        "generated_at": utc_now(),
        "run_id": args.run_id,
        "summary": summary,
        "records": arm_records,
    }
    out_path = run_dir / "stream3_pilot_report.json"
    write_json(out_path, report)

    print("\n=== STREAM 3 EQUAL-BUDGET PILOT SUMMARY ===", flush=True)
    header = f"{'Track | Arm':44s} | {'Cost/PR':8s} | {'Lat(p)':6s} | {'TP/PR':6s} | {'Rec%':6s} | {'L0':3s} | {'CleanFP/PR':10s}"
    print(header, flush=True)
    print("-" * len(header), flush=True)
    for k, s in summary.items():
        print(
            f"{k:44s} | ${s['mean_total_cost_usd']:7.4f} | {s['mean_latency_par_s']:5.1f}s | "
            f"{s['defect_tp_label1_per_pr']:6.2f} | {s['defect_pool_recall']*100:5.1f}% | "
            f"{s['defect_fp_label0_traps_total']:3d} | {s['clean_fp_leakage_per_pr']:6.2f} ({s['clean_candidates_per_pr']:.1f} pre)",
            flush=True,
        )
    print(f"\nSaved full report to {out_path}", flush=True)


if __name__ == "__main__":
    main()

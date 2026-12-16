#!/usr/bin/env python3
"""Cross-family semantic scorer & blinded human-adjudication exporter for TraceCR-Bench.

Implements Protocol §6:
  1. Strict cross-family judge independence (no model family judges its own outputs).
  2. Separates Pool-Bounded Recall and Raw Pool-Matched Precision from Human-Adjusted
     Precision (computed once blinded human verdicts on unmatched findings are supplied).
  3. Reports granularity strata (`Diff Level`, `File Level`, `Repo Level`), pure-human
     (`is_ai_comment == False`) strata, Line Precision, and `label=0` Known-FP Trap Rate.
  4. Exports blinded human-audit packs (`unmatched_human_audit_blind.json` and
     `label0_trap_audit_blind.json`) plus a private unblinding key.
  5. Exports raw trace autopsy packets for exposed-trace models (`deepseek-v4.1-flash`).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import hashlib
import json
import random
import re
import secrets
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench.transport import call_model, write_json

MANIFEST_DIR = ROOT / "data" / "manifests"
RUNS_DIR = ROOT / "runs"

# Strict cross-family judge mapping (Protocol §6.3: zero self-family judging)
CROSS_FAMILY_JUDGES: dict[str, list[tuple[str, str]]] = {
    "deepseek-v4.1-flash": [("gpt-6.2-sol", "low"), ("claude-sonnet-5-5", "low")],
    "gpt-6.2-sol": [("deepseek-v4.1-flash", "none"), ("claude-sonnet-5-5", "low")],
    "gpt-6-luna": [("deepseek-v4.1-flash", "none"), ("claude-sonnet-5-5", "low")],
    "gpt-6.1-terra": [("deepseek-v4.1-flash", "none"), ("claude-sonnet-5-5", "low")],
    "claude-sonnet-5-5": [("deepseek-v4.1-flash", "none"), ("gpt-6.2-sol", "low")],
}

JUDGE_SYSTEM = (
    "You are an impartial code-review evaluation judge. Given a list of ground-truth "
    "reference review comments (both label=1 true defects and label=0 rejected comments) "
    "and a list of candidate model review findings for the SAME pull request, determine "
    "which candidate findings semantically match which reference comments.\n"
    "Two comments match ONLY if they refer to the same underlying code issue/concern "
    "in the same or directly related code location (minor line offsets are acceptable). "
    "Each reference comment may be matched at most once (pick the best candidate finding). "
    "Each candidate finding may match at most one reference comment.\n"
    "Return ONLY valid JSON matching:\n"
    '{"matches": [{"finding_idx": 0, "ref_idx": 2, "rationale": "short 1-sentence reason"}]}'
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def lines_overlap(f: dict[str, Any], r: dict[str, Any], tolerance: int = 5) -> bool:
    if (f.get("path") or "").strip().lstrip("./") != (r.get("path") or "").strip().lstrip("./"):
        return False
    try:
        fs = int(f.get("start_line") or 0)
        fe = int(f.get("end_line") or fs)
        rs = int(r.get("from_line") or 0)
        re_ = int(r.get("to_line") or rs)
    except (TypeError, ValueError):
        return False
    if fs <= 0 or rs <= 0:
        return False
    return not (fe + tolerance < rs or re_ + tolerance < fs)


def parse_judge_matches(text: str) -> list[dict[str, Any]]:
    raw = text.strip()
    candidates = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidates.reverse()
    if "{" in raw and "}" in raw:
        candidates.append(raw[raw.find("{") : raw.rfind("}") + 1])
    for c in candidates:
        try:
            obj = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("matches"), list):
            if all(isinstance(m, dict) and type(m.get("finding_idx")) is int and type(m.get("ref_idx")) is int for m in obj["matches"]):
                return obj["matches"]
    raise ValueError("Judge response lacks a valid matches list")


def build_judge_prompt(pr_id: str, refs: list[dict[str, Any]], findings: list[dict[str, Any]]) -> str:
    ref_lines = []
    for i, r in enumerate(refs):
        ref_lines.append(
            f"[REF {i}] path={r['path']} lines={r['from_line']}-{r['to_line']} "
            f"cat={r['category']} note={r['note']}"
        )
    find_lines = []
    for i, f in enumerate(findings):
        find_lines.append(
            f"[FINDING {i}] path={f.get('path')} lines={f.get('start_line')}-{f.get('end_line')} "
            f"cat={f.get('category')} comment={f.get('comment')}"
        )
    return (
        f"Pull Request: {pr_id}\n\n"
        f"=== REFERENCE COMMENTS ({len(refs)}) ===\n"
        + "\n".join(ref_lines)
        + f"\n\n=== CANDIDATE FINDINGS ({len(findings)}) ===\n"
        + "\n".join(find_lines)
        + "\n\nReturn ONLY the JSON object with semantic matches."
    )


def judge_cell_findings(
    judge_dir: Path,
    participant_model: str,
    pr_id: str,
    refs: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    *,
    judge_mode: str = "fast",
) -> dict[str, Any]:
    """Run cross-family semantic matching for one cell's findings."""
    if not findings:
        return {"judge_models": [], "matches": []}

    judges = CROSS_FAMILY_JUDGES[participant_model]
    active_judges = judges[:1] if judge_mode == "fast" else judges
    prompt = build_judge_prompt(pr_id, refs, findings)

    per_judge_matches: list[set[tuple[int, int]]] = []
    judge_names: list[str] = []
    rationales: dict[tuple[int, int], str] = {}

    for j_model, j_effort in active_judges:
        j_dir = judge_dir / f"judge_{j_model.replace('.', '_')}"
        cache_path = j_dir / "parsed_matches.json"
        receipt = j_dir / "result.json"
        fingerprint_path = j_dir / "judge_input.sha256"
        request = [j_model, j_effort, JUDGE_SYSTEM, prompt, 2048, 0.0]
        fingerprint = hashlib.sha256(json.dumps(request).encode()).hexdigest()
        parsed = None
        if receipt.exists() and fingerprint_path.exists() and fingerprint_path.read_text() == fingerprint:
            previous = json.loads(receipt.read_text())
            if previous.get("status") == "DELIVERED":
                try:
                    parsed = parse_judge_matches(previous.get("text", ""))
                except ValueError:
                    pass  # Retry malformed receipts independently of a cached empty list.
        if parsed is None:
            res = call_model(j_dir, j_model, JUDGE_SYSTEM, prompt, effort=j_effort, max_output_tokens=2048, temperature=0.0)
            if res.get("status") != "DELIVERED":
                raise RuntimeError(f"Judge failed at {j_dir}: {res.get('status')}")
            parsed = parse_judge_matches(res.get("text", ""))
            write_json(cache_path, parsed)
            fingerprint_path.write_text(fingerprint)

        pairs: set[tuple[int, int]] = set()
        used_f: set[int] = set()
        used_r: set[int] = set()
        for m in parsed:
            fi, ri = m.get("finding_idx"), m.get("ref_idx")
            if (
                isinstance(fi, int)
                and isinstance(ri, int)
                and 0 <= fi < len(findings)
                and 0 <= ri < len(refs)
                and fi not in used_f
                and ri not in used_r
            ):
                pairs.add((fi, ri))
                used_f.add(fi)
                used_r.add(ri)
                rationales[(fi, ri)] = str(m.get("rationale") or "")
        per_judge_matches.append(pairs)
        judge_names.append(j_model)

    # In fast mode (1 judge), keep all matches; in panel mode (2 judges), take intersection
    # and report exact inter-judge agreement!
    if len(per_judge_matches) == 1:
        consensus = per_judge_matches[0]
        agreement = None
    else:
        union = per_judge_matches[0] | per_judge_matches[1]
        consensus = per_judge_matches[0] & per_judge_matches[1]
        agreement = round(len(consensus) / len(union), 4) if union else 1.0

    final_matches = [
        {"finding_idx": fi, "ref_idx": ri, "rationale": rationales.get((fi, ri), "")}
        for fi, ri in sorted(consensus)
    ]
    return {
        "judge_models": judge_names,
        "inter_judge_jaccard": agreement,
        "matches": final_matches,
    }


def apply_human_audit_adjustment(
    cond_summary: dict[str, Any],
    human_audit_path: Path,
    key_path: Path,
) -> dict[str, Any]:
    """Compute Human-Adjusted Precision & F1 from completed blinded human audit verdicts."""
    audit = json.loads(human_audit_path.read_text(encoding="utf-8"))
    key = json.loads(key_path.read_text(encoding="utf-8"))
    by_cond: dict[str, list[str]] = collections.defaultdict(list)
    for item in audit.get("items", []):
        verdict = item.get("human_verdict")
        if verdict not in {"TRUE_DEFECT", "NITPICK_VALID", "FALSE_POSITIVE"}:
            continue
        meta = key.get(item["audit_id"])
        if meta:
            ck = f"{meta['model']}|{meta['context']}|{meta['effort']}"
            by_cond[ck].append(verdict)

    for ck, stats in cond_summary.items():
        verdicts = by_cond.get(ck, [])
        if not verdicts:
            stats["human_adjusted_precision"] = None
            stats["human_adjusted_f1"] = None
            stats["human_audited_unmatched_n"] = 0
            continue
        p_true = sum(1 for v in verdicts if v == "TRUE_DEFECT") / len(verdicts)
        tp_pool = stats["total_tp_label_1"]
        n_unmatched = stats["total_unmatched_findings"]
        n_total = stats["total_findings"]
        adj_prec = (tp_pool + p_true * n_unmatched) / n_total if n_total else 0.0
        rec = stats["pool_bounded_recall"]
        adj_f1 = (2 * adj_prec * rec / (adj_prec + rec)) if (adj_prec + rec) > 0 else 0.0
        stats["human_audited_unmatched_n"] = len(verdicts)
        stats["unmatched_true_defect_rate"] = round(p_true, 4)
        stats["human_adjusted_precision"] = round(adj_prec, 4)
        stats["human_adjusted_f1"] = round(adj_f1, 4)
    return cond_summary


def apply_frozen_audit(
    analysis_dir: Path, records: list[dict[str, Any]], audit_path: Path,
    judge_mode: str, *, verify_only: bool = False,
) -> dict[str, Any]:
    """Reconstruct the adjusted report offline, validating finding identity before unblinding."""
    paths = {name: analysis_dir / filename for name, filename in (
        ("base", "score_report.json"), ("pool", "unmatched_human_audit_blind.json"),
        ("key", "unmatched_human_audit_key.json"))}
    paths["audit"] = audit_path
    raw = {name: path.read_bytes() for name, path in paths.items()}
    base, pool, key, audit = (json.loads(raw[name]) for name in ("base", "pool", "key", "audit"))
    if base["judge_mode"] != judge_mode:
        raise ValueError("Judge mode differs from the frozen base report")
    fields = ("instance_id", "model", "context", "effort", "replicate")
    by_cell = {tuple(row[f] for f in fields): row for row in records}
    by_id = {item["audit_id"]: item for item in pool["items"]}
    if len(by_cell) != len(records) or len(by_id) != len(pool["items"]) or set(key) != set(by_id):
        raise ValueError("Duplicate cell or inconsistent frozen pool/key IDs")
    for aid, item in by_id.items():
        meta = key[aid]
        source = by_cell[tuple(meta[f] for f in fields)]
        if item["instance_id"] != source["instance_id"] or item["finding"] not in source["findings"]:
            raise ValueError(f"Frozen key points to the wrong source for {aid}")
    seen = set()
    for item in audit["items"]:
        aid = item["audit_id"]
        original = by_id[aid]
        if item.get("human_verdict") not in {"TRUE_DEFECT", "FALSE_POSITIVE", "NITPICK_VALID", "UNSURE"}:
            raise ValueError(f"Missing or invalid verdict for {aid}")
        if aid in seen or any(item[f] != original[f] for f in ("instance_id", "target_commit", "finding")):
            raise ValueError(f"Duplicate or mismatched audit finding {aid}")
        seen.add(aid)
    summary = apply_human_audit_adjustment(base["condition_summary"], audit_path, paths["key"])
    result = {**base, "condition_summary": summary, "human_audit_applied": {
        "reviewer_id": audit.get("reviewer_id"), "n_items": len(seen),
        "input_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}}}
    target = analysis_dir / "score_report_human_adjusted.json"
    if target.exists() or verify_only:
        existing = json.loads(target.read_text())
        fingerprints = existing.get("human_audit_applied", {}).get("input_sha256")
        if fingerprints and fingerprints != result["human_audit_applied"]["input_sha256"]:
            raise ValueError("Audit input hashes differ from the existing lock")
        for field in ("run_id", "judge_mode", "cells", "condition_summary"):
            if result[field] != existing[field]:
                raise ValueError(f"Adjusted lock disagrees on {field}")
    else:
        write_json(target, result)
    print(json.dumps(result["human_audit_applied"], indent=2))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a TraceCR-Bench run and export blinded audit packs.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_DIR / "first_study_defect_20.json")
    parser.add_argument("--judge-mode", choices=["fast", "panel"], default="fast")
    parser.add_argument("--apply-human-audit", type=Path, default=None)
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    records_path = run_dir / "records.json"
    if not records_path.exists():
        sys.exit(f"Missing {records_path}")

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    pr_by_id = {p["instance_id"]: p for p in manifest["prs"]}
    records = json.loads(records_path.read_text(encoding="utf-8"))

    analysis_dir = run_dir / "analysis"
    judge_root = analysis_dir / "judges"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    if args.apply_human_audit:
        apply_frozen_audit(analysis_dir, records, args.apply_human_audit, args.judge_mode)
        return
    for name in ("unmatched_human_audit_blind.json", "unmatched_human_audit_key.json"):
        if (analysis_dir / name).exists():
            sys.exit(f"Audit export exists at {analysis_dir / name}. Apply the saved audit or score under a fresh run ID.")

    scored_cells: list[dict[str, Any]] = []
    unmatched_pool: list[dict[str, Any]] = []
    label0_trap_pool: list[dict[str, Any]] = []
    trace_autopsy: list[dict[str, Any]] = []

    # Pre-judge all eligible cells concurrently (safe: gpt-6.2-sol uses file lock internally)
    judge_outputs: dict[int, dict[str, Any]] = {}
    eligible_indices = [
        idx for idx, rec in enumerate(records)
        if rec.get("status") == "DELIVERED" and rec.get("parse_ok")
    ]
    print(f"Judging {len(eligible_indices)} delivered cells in mode={args.judge_mode}...", flush=True)

    def _run_judge_idx(idx: int) -> tuple[int, dict[str, Any]]:
        rec = records[idx]
        pr = pr_by_id[rec["instance_id"]]
        inst_slug = rec["instance_id"].replace("#", "__")
        j_dir = judge_root / inst_slug / rec["context"] / rec["model"].replace(".", "_") / rec["effort"] / f"rep_{rec['replicate']}"
        out = judge_cell_findings(j_dir, rec["model"], rec["instance_id"], pr["reference_comments"], rec.get("findings") or [], judge_mode=args.judge_mode)
        return idx, out

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(_run_judge_idx, idx) for idx in eligible_indices]
        done_n = 0
        for fut in concurrent.futures.as_completed(futs):
            idx, out = fut.result()
            judge_outputs[idx] = out
            done_n += 1
            if done_n % 20 == 0 or done_n == len(eligible_indices):
                print(f"  Judged {done_n}/{len(eligible_indices)} cells", flush=True)

    for idx, rec in enumerate(records):
        pr = pr_by_id[rec["instance_id"]]
        refs = pr["reference_comments"]
        findings = rec.get("findings") or []

        if rec["status"] != "DELIVERED" or not rec.get("parse_ok"):
            scored_cells.append({**rec, "scored": False})
            continue

        inst_slug = rec["instance_id"].replace("#", "__")
        j_out = judge_outputs[idx]
        matches = j_out["matches"]

        matched_f_idxs = {m["finding_idx"] for m in matches}
        tp_matches = [m for m in matches if refs[m["ref_idx"]]["label"] == 1]
        fp_trap_matches = [m for m in matches if refs[m["ref_idx"]]["label"] == 0]

        line_hits = sum(1 for m in tp_matches if lines_overlap(findings[m["finding_idx"]], refs[m["ref_idx"]]))
        total_pos = sum(1 for r in refs if r["label"] == 1)
        pos_by_ctx = collections.Counter(r["context"] for r in refs if r["label"] == 1)
        tp_by_ctx = collections.Counter(refs[m["ref_idx"]]["context"] for m in tp_matches)
        total_human_pos = sum(1 for r in refs if r["label"] == 1 and not r.get("is_ai_comment", True))
        tp_human = sum(1 for m in tp_matches if not refs[m["ref_idx"]].get("is_ai_comment", True))

        # Collect unmatched findings for blinded human adjudication
        for fi, f in enumerate(findings):
            if fi not in matched_f_idxs:
                unmatched_pool.append({
                    "instance_id": rec["instance_id"],
                    "pr_url": pr["pr_url"],
                    "target_commit": pr["target_commit"],
                    "language": pr["language"],
                    "model": rec["model"],
                    "context": rec["context"],
                    "effort": rec["effort"],
                    "replicate": rec["replicate"],
                    "finding": f,
                })

        # Collect label=0 trap hits for human re-verification
        for m in fp_trap_matches:
            label0_trap_pool.append({
                "instance_id": rec["instance_id"],
                "pr_url": pr["pr_url"],
                "model": rec["model"],
                "context": rec["context"],
                "effort": rec["effort"],
                "finding": findings[m["finding_idx"]],
                "matched_label0_ref": refs[m["ref_idx"]],
                "judge_rationale": m["rationale"],
            })

        # Collect exposed-trace autopsy packets (DeepSeek)
        if rec["model"].startswith("deepseek-") and (rec.get("reasoning_text_chars") or 0) > 0:
            cell_res_path = (
                run_dir / "cells" / inst_slug / rec["context"]
                / rec["model"].replace(".", "_") / rec["effort"] / f"rep_{rec['replicate']}" / "result.json"
            )
            raw_trace = ""
            if cell_res_path.exists():
                raw_trace = json.loads(cell_res_path.read_text(encoding="utf-8")).get("reasoning_text", "")
            matched_ref_idxs = {m["ref_idx"] for m in tp_matches}
            trace_autopsy.append({
                "instance_id": rec["instance_id"],
                "context": rec["context"],
                "effort": rec["effort"],
                "reasoning_tokens": rec.get("reasoning_tokens"),
                "reasoning_text": raw_trace,
                "n_findings": len(findings),
                "matched_label_1": [refs[i] for i in sorted(matched_ref_idxs)],
                "missed_label_1": [r for i, r in enumerate(refs) if r["label"] == 1 and i not in matched_ref_idxs],
                "unmatched_findings": [f for fi, f in enumerate(findings) if fi not in matched_f_idxs],
                "taxonomy_label": None,  # CONTEXT_VACUUM_SPECULATION | EMITTED_TRACE_OMISSION | NITPICK_DRIFT | VALID_MULTISTEP_CATCH
            })

        scored_cells.append({
            "instance_id": rec["instance_id"],
            "model": rec["model"],
            "context": rec["context"],
            "effort": rec["effort"],
            "replicate": rec["replicate"],
            "scored": True,
            "n_findings": len(findings),
            "tp_label_1": len(tp_matches),
            "total_label_1": total_pos,
            "tp_human_label_1": tp_human,
            "total_human_label_1": total_human_pos,
            "fp_trap_label_0": len(fp_trap_matches),
            "unmatched_findings": len(findings) - len(matched_f_idxs),
            "line_hits": line_hits,
            "tp_diff": tp_by_ctx.get("Diff Level", 0),
            "total_diff": pos_by_ctx.get("Diff Level", 0),
            "tp_file": tp_by_ctx.get("File Level", 0),
            "total_file": pos_by_ctx.get("File Level", 0),
            "tp_repo": tp_by_ctx.get("Repo Level", 0),
            "total_repo": pos_by_ctx.get("Repo Level", 0),
            "input_tokens": rec.get("input_tokens"),
            "output_tokens": rec.get("output_tokens"),
            "reasoning_tokens": rec.get("reasoning_tokens"),
            "elapsed_seconds": rec.get("elapsed_seconds"),
            "cost_usd_reported": rec.get("cost_usd_reported"),
            "judge_models": j_out["judge_models"],
        })

    # Aggregate by (model, context, effort)
    by_cond: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for c in scored_cells:
        if c.get("scored"):
            by_cond[f"{c['model']}|{c['context']}|{c['effort']}"].append(c)

    cond_summary: dict[str, Any] = {}
    for ck, rows in sorted(by_cond.items()):
        tot_f = sum(r["n_findings"] for r in rows)
        tot_tp = sum(r["tp_label_1"] for r in rows)
        tot_pos = sum(r["total_label_1"] for r in rows)
        tot_unm = sum(r["unmatched_findings"] for r in rows)
        tot_trap = sum(r["fp_trap_label_0"] for r in rows)
        tot_line = sum(r["line_hits"] for r in rows)

        rec_rate = tot_tp / tot_pos if tot_pos else 0.0
        raw_prec = tot_tp / tot_f if tot_f else 0.0
        raw_f1 = (2 * raw_prec * rec_rate / (raw_prec + rec_rate)) if (raw_prec + rec_rate) > 0 else 0.0

        def _rate(num_k: str, den_k: str) -> float | None:
            d = sum(r[den_k] for r in rows)
            return round(sum(r[num_k] for r in rows) / d, 4) if d else None

        r_toks = [r["reasoning_tokens"] for r in rows if r.get("reasoning_tokens") is not None]
        costs = [r["cost_usd_reported"] for r in rows if r.get("cost_usd_reported") is not None]
        cond_summary[ck] = {
            "n_cells": len(rows),
            "total_findings": tot_f,
            "mean_findings_per_pr": round(tot_f / len(rows), 2),
            "total_tp_label_1": tot_tp,
            "total_label_1_pool": tot_pos,
            "total_unmatched_findings": tot_unm,
            "total_label_0_traps": tot_trap,
            "pool_bounded_recall": round(rec_rate, 4),
            "pool_bounded_recall_diff": _rate("tp_diff", "total_diff"),
            "pool_bounded_recall_file": _rate("tp_file", "total_file"),
            "pool_bounded_recall_repo": _rate("tp_repo", "total_repo"),
            "pool_bounded_recall_human_only": _rate("tp_human_label_1", "total_human_label_1"),
            "raw_pool_matched_precision": round(raw_prec, 4),
            "raw_pool_matched_f1": round(raw_f1, 4),
            "line_precision_on_matched_tp": round(tot_line / tot_tp, 4) if tot_tp else None,
            "known_fp_trap_rate": round(tot_trap / tot_f, 4) if tot_f else 0.0,
            "mean_input_tokens": round(statistics.mean(r["input_tokens"] for r in rows if r.get("input_tokens") is not None), 1),
            "mean_output_tokens": round(statistics.mean(r["output_tokens"] for r in rows if r.get("output_tokens") is not None), 1),
            "mean_reasoning_tokens": round(statistics.mean(r_toks), 1) if r_toks else None,
            "mean_elapsed_seconds": round(statistics.mean(r["elapsed_seconds"] for r in rows if r.get("elapsed_seconds") is not None), 2),
            "mean_cost_usd_reported": round(statistics.mean(costs), 5) if costs else None,
        }

    # Export cryptographically shuffled, blinded human adjudication pack for unmatched findings
    rng = random.Random(secrets.randbits(64))
    rng.shuffle(unmatched_pool)
    blind_items = []
    key_map = {}
    for idx, item in enumerate(unmatched_pool, 1):
        aid = f"U-{idx:04d}"
        blind_items.append({
            "audit_id": aid,
            "instance_id": item["instance_id"],
            "pr_url": item["pr_url"],
            "target_commit": item["target_commit"],
            "language": item["language"],
            "finding": item["finding"],
            "human_verdict": None,  # TRUE_DEFECT | NITPICK_VALID | FALSE_POSITIVE
            "reviewer_id": None,
            "notes": "",
        })
        key_map[aid] = {
            "model": item["model"],
            "context": item["context"],
            "effort": item["effort"],
            "replicate": item["replicate"],
            "instance_id": item["instance_id"],
        }

    blind_path = analysis_dir / "unmatched_human_audit_blind.json"
    key_path = analysis_dir / "unmatched_human_audit_key.json"
    write_json(blind_path, {
        "generated_at": utc_now(),
        "instructions": "Adjudicate each finding strictly against the repo at target_commit. Set human_verdict to TRUE_DEFECT, NITPICK_VALID, or FALSE_POSITIVE.",
        "n_items": len(blind_items),
        "items": blind_items,
    })
    write_json(key_path, key_map)
    write_json(analysis_dir / "label0_trap_audit.json", {
        "generated_at": utc_now(),
        "n_items": len(label0_trap_pool),
        "items": label0_trap_pool,
    })
    write_json(analysis_dir / "deepseek_trace_autopsy.json", {
        "generated_at": utc_now(),
        "scope_note": "Exposed-trace model (deepseek-v4.1-flash) only; do not generalize to hidden-trace commercial models.",
        "n_traces": len(trace_autopsy),
        "traces": trace_autopsy,
    })

    report = {
        "run_id": args.run_id,
        "scored_at": utc_now(),
        "judge_mode": args.judge_mode,
        "caveat": (
            "raw_pool_matched_precision treats unmatched findings as non-matches and MUST NOT "
            "be interpreted as true false-positive rate until unmatched_human_audit_blind.json "
            "is adjudicated and applied via --apply-human-audit."
        ),
        "condition_summary": cond_summary,
        "cells": scored_cells,
    }
    write_json(analysis_dir / "score_report.json", report)
    print(json.dumps(cond_summary, indent=2))
    print(f"\nExported {len(blind_items)} blinded unmatched findings -> {blind_path}")
    print(f"Exported {len(label0_trap_pool)} label=0 trap hits -> {analysis_dir / 'label0_trap_audit.json'}")
    print(f"Exported {len(trace_autopsy)} exposed DeepSeek traces -> {analysis_dir / 'deepseek_trace_autopsy.json'}")


if __name__ == "__main__":
    main()

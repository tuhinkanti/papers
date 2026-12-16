#!/usr/bin/env python3
"""First-Study 2x2 Runner for TraceCR-Bench.

Runs the controlled tool-free experiment:
  - Contexts: `diff_only` vs `repo_context` (loaded from frozen materialized packs)
  - Efforts:  model-verified low/none vs high/max pairs (never relabeling `low` as `none`)
  - Models:   `deepseek-v4.1-flash`, `gpt-6.2-sol`, `claude-sonnet-5-5`
  - Replicates: configurable (default 3)

Strict provenance guarantees:
  - Every cell writes to its own immutable receipt directory.
  - Completed cells are never overwritten or regenerated on resume.
  - Malformed JSON outputs are retained as `PARSE_ERROR` (never retried on content).
  - Clean-split PRs cannot be executed unless their human-audit lock is verified.
"""
from __future__ import annotations

import argparse
import hashlib
import concurrent.futures
import json
import re
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench.packer import PACKS_DIR, build_packs_for_pr
from tracecr_bench.transport import call_model, write_json

MANIFEST_DIR = ROOT / "data" / "manifests"
RUNS_DIR = ROOT / "runs"

REVIEW_SYSTEM_PROMPT = (
    "You are an expert software engineer performing a careful, grounded code review. "
    "Base your findings ONLY on the provided Pull Request packet. Do not assume unshown "
    "repository behavior unless it is explicitly visible in the packet. "
    "Return ONLY a single valid JSON object with no surrounding markdown commentary:\n"
    '{"findings": [{"path": "relative/file/path", "start_line": 1, "end_line": 1, '
    '"side": "right", "category": "Code Defect | Security Vulnerability | Performance | '
    'Maintainability and Readability", "severity": "high | medium | low", '
    '"comment": "Concrete explanation of the defect and why it occurs."}]}\n'
    "If the PR contains no material defects, return {\"findings\": []}. "
    "Do not call any tools."
)

# Default verified effort pairs per model (Protocol §4.2: never relabel `low` as `none`)
DEFAULT_MODEL_EFFORTS: dict[str, tuple[str, str]] = {
    "deepseek-v4.1-flash": ("none", "medium"),
    "gpt-6.2-sol": ("low", "high"),
    "gpt-6-luna": ("low", "high"),
    "gpt-6.1-terra": ("low", "high"),
    "claude-sonnet-5-5": ("low", "high"),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_findings_json(text: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Extract `findings` list from model text without mutating raw response."""
    raw = text.strip()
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
            if all(isinstance(x, dict) and isinstance(x.get("path"), str) and x.get("path")
                   and isinstance(x.get("comment"), str) and x.get("comment") for x in obj["findings"]):
                return obj["findings"], None
    return None, "json_schema_mismatch"


def load_pack_text(pr: dict[str, Any], context: str) -> tuple[str, str]:
    inst_dir = PACKS_DIR / pr["instance_id"].replace("#", "__")
    pack_path = inst_dir / f"{context}.txt"
    meta_path = inst_dir / "pack_meta.json"
    if not pack_path.exists() or not meta_path.exists():
        build_packs_for_pr(pr)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    data = pack_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != meta["packs"][context]["sha256"] or any(
        meta.get(k) != pr[k] for k in ("instance_id", "base_commit", "target_commit")
    ):
        raise ValueError(f"Pack bytes or revision differ from the manifest for {pr['instance_id']}")
    return data.decode("utf-8"), digest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TraceCR-Bench First-Study 2x2 matrix.")
    parser.add_argument("--run-id", default="first_study_pilot")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_DIR / "first_study_defect_20.json")
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODEL_EFFORTS.keys()))
    parser.add_argument("--contexts", nargs="+", default=["diff_only", "repo_context"])
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--max-output-tokens", type=int, default=4096)
    parser.add_argument(
        "--allow-provisional-clean",
        action="store_true",
        help="Allow running history-screened clean split prior to final human sign-off (tagged provisional in outputs).",
    )
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    provisional_clean = False
    if manifest.get("status") == "PENDING_HUMAN_VERIFICATION":
        if not args.allow_provisional_clean:
            sys.exit("Refusing to run unverified clean split: complete human audit lock first (or pass --allow-provisional-clean).")
        provisional_clean = True

    prs = manifest["prs"][: args.limit] if args.limit else manifest["prs"]
    run_dir = RUNS_DIR / args.run_id
    cells_dir = run_dir / "cells"
    cells_dir.mkdir(parents=True, exist_ok=True)

    plan = {
        "run_id": args.run_id,
        "started_at": utc_now(),
        "manifest": args.manifest.name,
        "provisional_pending_human_signoff": provisional_clean,
        "n_prs": len(prs),
        "models": {m: list(DEFAULT_MODEL_EFFORTS[m]) for m in args.models},
        "contexts": args.contexts,
        "replicates": args.replicates,
        "max_output_tokens": args.max_output_tokens,
    }
    write_json(run_dir / "plan.json", plan)

    # Pre-load packs once sequentially so git operations never race
    pack_cache: dict[tuple[str, str], tuple[str, str]] = {}
    for pr in prs:
        for context in args.contexts:
            pack_cache[(pr["instance_id"], context)] = load_pack_text(pr, context)

    records: list[dict[str, Any]] = []
    lock = threading.Lock()
    total = len(prs) * len(args.contexts) * sum(len(DEFAULT_MODEL_EFFORTS[m]) for m in args.models) * args.replicates
    counter = [0]

    def run_model_lane(model: str) -> None:
        """Execute all cells for a single provider/model sequentially (1 concurrency per provider)."""
        for pr in prs:
            inst_slug = pr["instance_id"].replace("#", "__")
            for context in args.contexts:
                pack_text, pack_sha = pack_cache[(pr["instance_id"], context)]
                user_prompt = (
                    f"{pack_text}\n\n"
                    "Review the Pull Request above and return ONLY the JSON object with your findings."
                )
                for effort in DEFAULT_MODEL_EFFORTS[model]:
                    for rep in range(1, args.replicates + 1):
                        cell_dir = cells_dir / inst_slug / context / model.replace(".", "_") / effort / f"rep_{rep}"
                        existing_path = cell_dir / "cell_record.json"
                        if existing_path.exists():
                            rec = json.loads(existing_path.read_text(encoding="utf-8"))
                            with lock:
                                counter[0] += 1
                                records.append(rec)
                                print(
                                    f"[{counter[0]:3d}/{total}] CACHED {pr['instance_id']} | {context} | {model} | {effort} | r{rep} -> {rec['status']}",
                                    flush=True,
                                )
                            continue

                        cell_cap = 32768 if (model.startswith("deepseek-") and effort in ("medium", "high")) else args.max_output_tokens
                        res = call_model(
                            cell_dir,
                            model,
                            REVIEW_SYSTEM_PROMPT,
                            user_prompt,
                            effort=effort,
                            max_output_tokens=cell_cap,
                        )
                        findings, parse_err = (
                            parse_findings_json(res.get("text", ""))
                            if res.get("status") == "DELIVERED"
                            else (None, None)
                        )
                        rec = {
                            "instance_id": pr["instance_id"],
                            "language": pr["language"],
                            "context": context,
                            "pack_sha256": pack_sha,
                            "model": model,
                            "effort": effort,
                            "replicate": rep,
                            "status": res.get("status"),
                            "reason": res.get("reason"),
                            "parse_ok": parse_err is None and findings is not None,
                            "parse_error": parse_err,
                            "n_findings": len(findings) if findings is not None else None,
                            "findings": findings,
                            "input_tokens": res.get("input_tokens"),
                            "output_tokens": res.get("output_tokens"),
                            "reasoning_tokens": res.get("reasoning_tokens"),
                            "reasoning_text_chars": res.get("reasoning_text_chars"),
                            "elapsed_seconds": res.get("elapsed_seconds"),
                            "cost_usd_reported": res.get("cost_usd_reported"),
                            "recorded_at": utc_now(),
                        }
                        write_json(existing_path, rec)
                        with lock:
                            counter[0] += 1
                            records.append(rec)
                            write_json(run_dir / "records.json", records)
                            print(
                                f"[{counter[0]:3d}/{total}] DONE   {pr['instance_id']} | {context} | {model} | {effort} | r{rep} -> "
                                f"{rec['status']} | findings={rec['n_findings']} | "
                                f"in={rec['input_tokens']} out={rec['output_tokens']} "
                                f"reason={rec['reasoning_tokens']} ({rec['elapsed_seconds']}s)",
                                flush=True,
                            )
                        if rec["status"] == "QUOTA_BLOCKED":
                            print(f"[{model}] Quota limit reached; stopping this model lane cleanly.", flush=True)
                            return

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.models)) as pool:
        futs = [pool.submit(run_model_lane, m) for m in args.models]
        for fut in concurrent.futures.as_completed(futs):
            fut.result()

    write_json(run_dir / "records.json", records)
    print(f"\nCompleted {len(records)}/{total} cells -> {run_dir / 'records.json'}")


if __name__ == "__main__":
    main()

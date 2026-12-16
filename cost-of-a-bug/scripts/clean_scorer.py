#!/usr/bin/env python3
"""Deterministic scorer for TraceCR-Bench Clean (Zero-Defect) PR Split.

Measures over-thinking false-positive inflation directly without requiring LLM judges:
  - Abstention Rate: % of clean PRs where model returned `{"findings": []}`
  - Mean Findings per Clean PR (total, high/medium/low severity, and by category)
  - Paired PR-cluster bootstrap 95% CIs for:
      * Effort FP Inflation: Findings/PR(high/med) - Findings/PR(low/none)
      * Context Effect on Clean Findings: Findings/PR(repo) - Findings/PR(diff)
      * Context Effect on High Reasoning Tokens: ReasonTok(repo) - ReasonTok(diff)
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
RUNS_DIR = ROOT / "runs"


def paired_bootstrap(diffs: list[float], n_boot: int = 5000, seed: int = 42) -> tuple[float | None, float | None, float | None]:
    if not diffs:
        return (None, None, None)
    rng = random.Random(seed)
    boots = sorted(statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(n_boot))
    return (
        round(statistics.mean(diffs), 4),
        round(boots[int(0.025 * n_boot)], 4),
        round(boots[int(0.975 * n_boot)], 4),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Score Clean-PR abstention and over-thinking FP inflation.")
    parser.add_argument("--run-id", default="first_study_20pr_clean")
    parser.add_argument("--verified-audit", type=Path, default=None, help="Signed human audit JSON to lock scoring strictly to verified_zero_material_defects==true PRs.")
    parser.add_argument("--output", type=Path, help="Destination for a new analysis version")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    records_path = run_dir / "records.json"
    plan_path = run_dir / "plan.json"
    if not records_path.exists():
        sys.exit(f"Missing {records_path}")

    records = json.loads(records_path.read_text(encoding="utf-8"))
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    delivered = [r for r in records if r.get("status") == "DELIVERED" and r.get("parse_ok")]

    locked_ids: set[str] | None = None
    audit_meta: dict[str, Any] | None = None
    if args.verified_audit:
        audit = json.loads(args.verified_audit.read_text(encoding="utf-8"))
        locked_ids = {r["instance_id"] for r in audit.get("reviews", []) if r.get("verified_zero_material_defects") is True}
        delivered = [r for r in delivered if r["instance_id"] in locked_ids]
        audit_meta = {
            "audit_file": str(args.verified_audit),
            "reviewer_id": audit.get("reviewer_id"),
            "qualified_languages": audit.get("qualified_languages"),
            "navigation_tools_used": audit.get("navigation_tools_used"),
            "verified_clean_pr_count": len(locked_ids),
        }

    by_cond: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in delivered:
        by_cond[f"{r['model']}|{r['context']}|{r['effort']}"].append(r)

    summary: dict[str, Any] = {}
    for ck, rows in sorted(by_cond.items()):
        n = len(rows)
        counts = [int(r.get("n_findings") or 0) for r in rows]
        abstentions = sum(1 for c in counts if c == 0)
        sev_counts: collections.Counter[str] = collections.Counter()
        cat_counts: collections.Counter[str] = collections.Counter()
        for r in rows:
            for f in (r.get("findings") or []):
                sev_counts[str(f.get("severity") or "unknown").lower()] += 1
                cat_counts[str(f.get("category") or "unknown")] += 1
        r_toks = [r["reasoning_tokens"] for r in rows if r.get("reasoning_tokens") is not None]
        costs = [r["cost_usd_reported"] for r in rows if r.get("cost_usd_reported") is not None]
        summary[ck] = {
            "n_cells": n,
            "abstention_rate": round(abstentions / n, 4),
            "abstentions": abstentions,
            "total_findings": sum(counts),
            "mean_findings_per_clean_pr": round(statistics.mean(counts), 2),
            "median_findings_per_clean_pr": statistics.median(counts),
            "high_severity_findings": sev_counts.get("high", 0),
            "medium_severity_findings": sev_counts.get("medium", 0),
            "low_severity_findings": sev_counts.get("low", 0),
            "code_defect_findings": cat_counts.get("Code Defect", 0),
            "maintainability_findings": cat_counts.get("Maintainability and Readability", 0),
            "mean_reasoning_tokens": round(statistics.mean(r_toks), 1) if r_toks else None,
            "mean_elapsed_seconds": round(statistics.mean(r["elapsed_seconds"] for r in rows if r.get("elapsed_seconds") is not None), 2),
            "mean_cost_usd_reported": round(statistics.mean(costs), 5) if costs else None,
        }

    # Protocol §7: Replicates are averaged within each PR, never counted as independent PRs
    by_key_reps: dict[tuple[str, str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for r in delivered:
        by_key_reps[(r["model"], r["context"], r["effort"], r["instance_id"])].append(r)

    by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    within_pr_sds: dict[str, list[float]] = collections.defaultdict(list)
    for k, reps in by_key_reps.items():
        f_vals = [float(x.get("n_findings") or 0) for x in reps]
        rt_vals = [float(x["reasoning_tokens"]) for x in reps if x.get("reasoning_tokens") is not None]
        by_key[k] = {
            "n_replicates": len(reps),
            "n_findings": statistics.mean(f_vals),
            "reasoning_tokens": statistics.mean(rt_vals) if len(rt_vals) == len(reps) else None,
        }
        if len(f_vals) >= 2:
            within_pr_sds[f"{k[0]}|{k[1]}|{k[2]}"].append(statistics.stdev(f_vals))

    for ck, sds in within_pr_sds.items():
        if ck in summary:
            summary[ck]["mean_within_pr_findings_sd"] = round(statistics.mean(sds), 3)
            summary[ck]["n_unique_prs"] = len({r["instance_id"] for r in by_cond[ck]})

    prs = sorted({r["instance_id"] for r in delivered})

    contrasts: dict[str, Any] = {}
    for m, lo_e, hi_e in (
        ("claude-sonnet-5-5", "low", "high"),
        ("gpt-6.2-sol", "low", "high"),
        ("deepseek-v4.1-flash", "none", "medium"),
    ):
        mc: dict[str, Any] = {}
        for label, ctxA, effA, ctxB, effB, field in (
            (f"effort_diff_only_findings ({hi_e}-{lo_e})", "diff_only", hi_e, "diff_only", lo_e, "n_findings"),
            (f"effort_repo_ctx_findings ({hi_e}-{lo_e})", "repo_context", hi_e, "repo_context", lo_e, "n_findings"),
            (f"context_on_{hi_e}_findings (repo-diff)", "repo_context", hi_e, "diff_only", hi_e, "n_findings"),
            (f"context_on_{hi_e}_reason_tok (repo-diff)", "repo_context", hi_e, "diff_only", hi_e, "reasoning_tokens"),
        ):
            diffs = []
            for pr in prs:
                a = by_key.get((m, ctxA, effA, pr))
                b = by_key.get((m, ctxB, effB, pr))
                if a and b and a[field] is not None and b[field] is not None:
                    diffs.append(a[field] - b[field])
            mean, lo, hi = paired_bootstrap(diffs)
            mc[label] = {"n_pairs": len(diffs), "mean_delta": mean, "ci95": [lo, hi]}
        contrasts[m] = mc

    out_dir = run_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "run_id": args.run_id,
        "provisional_pending_human_signoff": (audit_meta is None) and plan.get("provisional_pending_human_signoff", True),
        "human_signoff": audit_meta,
        "condition_summary": summary,
        "paired_contrasts": contrasts,
    }
    fname = "clean_score_report_locked.json" if audit_meta else "clean_score_report.json"
    out_path = args.output or out_dir / fname
    if audit_meta and out_path.exists() and json.loads(out_path.read_text()) != report:
        sys.exit(f"Existing lock differs at {out_path}. Select a new --output path.")
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved {out_path}")


if __name__ == "__main__":
    main()

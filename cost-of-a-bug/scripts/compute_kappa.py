#!/usr/bin/env python3
"""Second-rater export and inter-rater reliability (Cohen's kappa) for TraceCR-Bench.

Usage:
  1. Export blank second-rater blind template (same 36 items, rater 1 verdicts stripped):
       python3 tracecr_bench/scripts/compute_kappa.py --export-rater2
  2. Compute exact Cohen's kappa & agreement once rater 2 finishes:
       python3 tracecr_bench/scripts/compute_kappa.py --rater2 path/to/rater2.json
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_DIR = ROOT / "runs" / "first_study_20pr_defect" / "analysis"
RATER1_PATH = ANALYSIS_DIR / "unmatched_human_audit_sample_blind.json"
RATER2_TEMPLATE_PATH = ANALYSIS_DIR / "unmatched_human_audit_rater2_template.json"


def cohens_kappa(y1: list[str], y2: list[str]) -> tuple[float, float]:
    assert len(y1) == len(y2) and len(y1) > 0
    n = len(y1)
    po = sum(1 for a, b in zip(y1, y2) if a == b) / n
    c1 = collections.Counter(y1)
    c2 = collections.Counter(y2)
    labels = set(c1.keys()) | set(c2.keys())
    pe = sum((c1[l] / n) * (c2[l] / n) for l in labels)
    kappa = (po - pe) / (1.0 - pe) if pe < 1.0 else 1.0
    return round(kappa, 4), round(po, 4)


def export_rater2_template() -> None:
    r1 = json.loads(RATER1_PATH.read_text(encoding="utf-8"))
    blank_items = []
    for item in r1["items"]:
        blank_items.append({
            **item,
            "human_verdict": None,
            "reviewer_id": "rater_2",
            "reviewed_at": None,
            "notes": "",
        })
    out = {
        "generated_at": r1.get("generated_at"),
        "reviewer_id": "rater_2",
        "instructions": (
            "Independent second-rater blind adjudication of the exact 36 unmatched findings. "
            "Set human_verdict to TRUE_DEFECT, NITPICK_VALID, FALSE_POSITIVE, or UNSURE "
            "using source code only (no AI finding adjudication)."
        ),
        "qualified_languages": r1.get("qualified_languages"),
        "n_items": len(blank_items),
        "items": blank_items,
    }
    RATER2_TEMPLATE_PATH.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Exported blank second-rater template ({len(blank_items)} items) -> {RATER2_TEMPLATE_PATH}")


def evaluate_kappa(rater2_path: Path) -> None:
    r1 = {x["audit_id"]: x.get("human_verdict") for x in json.loads(RATER1_PATH.read_text())["items"]}
    r2 = {x["audit_id"]: x.get("human_verdict") for x in json.loads(rater2_path.read_text())["items"]}
    shared = sorted(k for k in r1 if k in r2 and r1[k] and r2[k])
    if not shared:
        raise SystemExit("No overlapping completed verdicts between rater 1 and rater 2.")
    y1 = [r1[k] for k in shared]
    y2 = [r2[k] for k in shared]
    kappa, po = cohens_kappa(y1, y2)
    # Also compute binary TRUE_DEFECT vs non-TRUE_DEFECT kappa
    b1 = ["TRUE_DEFECT" if v == "TRUE_DEFECT" else "OTHER" for v in y1]
    b2 = ["TRUE_DEFECT" if v == "TRUE_DEFECT" else "OTHER" for v in y2]
    b_kappa, b_po = cohens_kappa(b1, b2)
    res: dict[str, Any] = {
        "n_shared": len(shared),
        "multiclass_cohens_kappa": kappa,
        "multiclass_agreement": po,
        "binary_true_defect_kappa": b_kappa,
        "binary_agreement": b_po,
        "disagreement_ids": [k for k in shared if r1[k] != r2[k]],
    }
    print(json.dumps(res, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Second-rater export & Cohen's kappa calculator.")
    parser.add_argument("--export-rater2", action="store_true")
    parser.add_argument("--rater2", type=Path, default=None)
    args = parser.parse_args()
    if args.export_rater2:
        export_rater2_template()
    if args.rater2:
        evaluate_kappa(args.rater2)


if __name__ == "__main__":
    main()

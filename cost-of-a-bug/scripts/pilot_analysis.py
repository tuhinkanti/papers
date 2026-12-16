"""Reproduce the one-replicate pilot checks using local receipts only."""
import argparse
import collections
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from tracecr_bench.scorer import apply_frozen_audit, parse_judge_matches


def read(path):
    return json.loads(path.read_bytes())


def paired(rows):
    """Paired ratio of sums. For tokens each observation has denominator one."""
    if not rows:
        return {"n_pairs": 0, "delta": None, "ci95": None}
    def estimate(sample):
        return sum(x for x, _ in sample) / sum(y for _, y in sample)
    rng = random.Random(42)
    draws = sorted(estimate(rng.choices(rows, k=len(rows))) for _ in range(10000))
    return {"n_pairs": len(rows), "delta": estimate(rows), "ci95": [draws[250], draws[9749]]}


def analyze(root):
    defect = root / "runs/first_study_20pr_defect"
    analysis = defect / "analysis"
    clean = root / "runs/first_study_20pr_clean"
    records = read(defect / "records.json")
    lock = apply_frozen_audit(analysis, records, analysis / "unmatched_human_audit_sample_blind.json",
                              "panel", verify_only=True)
    audit_receipt = lock["human_audit_applied"]
    judge_count = 0
    judge_exceptions = []
    correction_sensitivity = []
    for path in sorted((analysis / "judges").rglob("parsed_matches.json")):
        result = read(path.with_name("result.json"))
        try:
            matches = parse_judge_matches(result["text"])
        except ValueError:
            judge_exceptions.append(str(path.relative_to(analysis)))
            marker = "Correction: replace that output with the following."
            if marker in result["text"]:
                corrected = parse_judge_matches(result["text"].rsplit(marker, 1)[1])
                other, = [p for p in path.parent.parent.glob("judge_*/parsed_matches.json") if p != path]
                other_votes = {(m["finding_idx"],m["ref_idx"]) for m in read(other)}
                recovered = sorted({(m["finding_idx"],m["ref_idx"]) for m in corrected} & other_votes)
                correction_sensitivity.append({"receipt":str(path.relative_to(analysis)), "historical_cache":read(path),
                                               "explicit_correction_consensus":recovered})
            continue
        if result["status"] != "DELIVERED" or matches != read(path):
            raise ValueError(f"Judge cache disagrees with raw result at {path}")
        judge_count += 1
    cells = lock["cells"]
    expected_judges = sum(len(row["judge_models"]) for row in cells if row["scored"])
    if judge_count + len(judge_exceptions) != expected_judges:
        raise ValueError("Judge receipt count differs from the lock")
    if len(cells) != 240 or any(r["replicate"] != 1 for r in cells):
        raise ValueError("Expected the frozen one-replicate defect study")
    manifest = read(root / "data/manifests/first_study_defect_20.json")["prs"]
    n_refs = sum(ref["label"] == 1 for pr in manifest for ref in pr["reference_comments"])
    clean_ids = {r["instance_id"] for r in read(root / "data/manifests/clean_split_audit_qualified.json")["reviews"]
                 if r["verified_zero_material_defects"] is True}
    clean_rows = [read(p) for p in sorted((clean / "cells").glob("*/*/*/*/rep_1/cell_record.json"))]
    clean_rows = [r for r in clean_rows if r["instance_id"] in clean_ids]
    clean_lock = read(clean / "analysis/clean_score_report_locked.json")
    counts = {}
    recalls = {}
    token_effect = {}
    for model, low, high in (("claude-sonnet-5-5","low","high"), ("gpt-6.2-sol","low","high"),
                             ("deepseek-v4.1-flash","none","medium")):
        for context in ("repo_context", "diff_only"):
            arms = []
            for effort in (low, high):
                key = "|".join((model, context, effort))
                attempted = [r for r in cells if (r["model"], r["context"], r["effort"]) == (model, context, effort)]
                valid = {r["instance_id"]: r for r in attempted if r["scored"]}
                arms.append(valid)
                cr = [r for r in clean_rows if (r["model"],r["context"],r["effort"]) == (model,context,effort)]
                good = [r for r in cr if r["status"] == "DELIVERED" and r["parse_ok"]]
                summary = clean_lock["condition_summary"][key]
                if (len(good), sum(r["n_findings"] for r in good)) != (summary["n_cells"], summary["total_findings"]):
                    raise ValueError(f"Clean lock disagrees with rep 1 for {key}")
                counts[key] = {"defect_attempted":len(attempted), "defect_scored":len(valid),
                               "defect_status":dict(collections.Counter(r.get("status","DELIVERED") for r in attempted)),
                               "operational_recall":sum(r["tp_label_1"] for r in valid.values())/n_refs,
                               "clean_status":dict(collections.Counter(r["status"] for r in cr)),
                               "clean_without_cell_record":len(clean_ids)-len(cr),"clean_scored":len(good)}
            a,b=arms
            ids=sorted(a.keys() & b.keys())
            recalls[f"{model}|{context}"] = paired([(b[i]["tp_label_1"]-a[i]["tp_label_1"],a[i]["total_label_1"]) for i in ids])
        hi = {ctx:{r["instance_id"]:r["reasoning_tokens"] for r in cells if r["scored"] and
                   (r["model"],r["effort"],r["context"])==(model,high,ctx) and r["reasoning_tokens"] is not None}
              for ctx in ("diff_only","repo_context")}
        a,b=hi.values()
        token_effect[model]=paired([(b[i]-a[i],1) for i in sorted(a.keys() & b.keys())])
    return {"audit":audit_receipt, "verified_judge_receipts":judge_count, "unparseable_judge_receipts":judge_exceptions,"explicit_correction_sensitivity":correction_sensitivity, "conditions":counts,
            "paired_pool_recall":recalls,"paired_defect_reasoning_tokens":token_effect,
            "clean_paired":clean_lock["paired_contrasts"], "method":"Defect: paired complete PRs, ratio of sums, 10000 percentile bootstrap draws, seed 42. Clean: original nominal locked intervals. Exploratory, unadjusted."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    report=analyze(args.root)
    args.output.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")

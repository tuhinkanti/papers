"""Offline analysis of the raw second low review on frozen two-comment packets."""
import itertools
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from experiment import list_for
from analysis import intervals
sys.path.insert(0, str(ROOT.parent / "TraceCR-effort-value"))
from value import price

PASSES = ("low1", "low2", "high")
MEASURES = ("low1", "low2", "high", "high_increment", "low2_increment",
            "increment_difference", "high_minus_low2", "swapped_increment_difference",
            "symmetric_increment_difference", "high_minus_mean_low")


def read(path):
    return json.loads(path.read_bytes())


def observation(cell, grade_file, kind, refs):
    grade = read(grade_file)
    path = cell / kind / "result.json"
    receipt = read(path)
    findings = list_for(receipt)
    status = grade["status"]
    assert status in ("OK", "UNRESOLVED", "NO_DELIVERY"), (grade_file, status)
    assert (status == "NO_DELIVERY") == (findings is None), grade_file
    pairs = grade["pairs"]
    if status != "OK":
        assert not pairs, grade_file
    for field, cap in (("finding_idx", len(findings or [])), ("ref_idx", len(refs))):
        indices = [p[field] for p in pairs]
        assert len(set(indices)) == len(indices) and all(0 <= i < cap for i in indices), grade_file
    hits = sorted(p["ref_idx"] for p in pairs if refs[p["ref_idx"]]["label"] == 1)
    return {"grade": status, "transport": receipt["status"], "hits": hits,
            "trap_hits": len(pairs) - len(hits), "comments": len(findings or []),
            "usd": price(path, receipt), "seconds": receipt.get("elapsed_seconds")}


def measurements(passes, den):
    a, b, h = [set(passes[k]["hits"]) for k in PASSES]
    high_gain = len(h - a)
    low_gain = len(b - a)
    swap = len(h - b) - len(a - b)
    metrics = dict(low1=len(a), low2=len(b), high=len(h), high_increment=high_gain,
                   low2_increment=low_gain, increment_difference=high_gain - low_gain,
                   high_minus_low2=len(h) - len(b), swapped_increment_difference=swap,
                   symmetric_increment_difference=(high_gain - low_gain + swap) / 2,
                   high_minus_mean_low=len(h) - (len(a) + len(b)) / 2)
    regions = {"low1_only": a-b-h, "low2_only": b-a-h, "high_only": h-a-b,
               "low1_low2_only": (a & b)-h, "low1_high_only": (a & h)-b,
               "low2_high_only": (b & h)-a, "all_three": a & b & h}
    return {k: v / den for k, v in metrics.items()}, {k: sorted(v) for k,v in regions.items()}


def operational_contrast_bounds(passes, positives):
    """Sharp per-PR bounds with at most one positive reference per unresolved comment."""
    def options(kind):
        obs = passes[kind]
        if obs["grade"] != "UNRESOLVED":
            return [frozenset(obs["hits"])]
        return [frozenset(c) for n in range(min(len(positives), obs["comments"]) + 1)
                for c in itertools.combinations(positives, n)]
    a_values, b_values, h_values = [options(k) for k in PASSES]
    lower, upper = [], []
    for a in a_values:
        fresh_high = [len(h-a) for h in h_values]
        fresh_low = [len(b-a) for b in b_values]
        lower.append(min(fresh_high) - max(fresh_low))
        upper.append(max(fresh_high) - min(fresh_low))
    return [min(lower) / len(positives), max(upper) / len(positives)]


def summarize(plan, cohort, model):
    per_pr = {}
    complete = {}
    repo = {pr: cohort[pr]["repo"] for pr in plan["prs"]}
    counters = {k: Counter() for k in PASSES}
    regions = Counter()
    for pr in plan["prs"]:
        slug = pr.replace("#", "__")
        cell = ROOT / "cells" / slug / model
        paths = (cell / "grades/one_low/grade.json", HERE / "grades" / slug / model / "grade.json",
                 cell / "grades/one_high/grade.json")
        refs = cohort[pr]["reference_comments"]
        positive = [i for i,v in enumerate(refs) if v["label"] == 1]
        obs = {k: observation(cell, p, k, refs) for k,p in zip(PASSES,paths)}
        for k in PASSES:
            counters[k][obs[k]["grade"]] += 1
        item = {"passes": obs, "positive_refs": len(positive), "repo": repo[pr],
                "operational_increment_difference_bounds": operational_contrast_bounds(obs, positive)}
        if all(v["grade"] == "OK" for v in obs.values()):
            metrics, membership = measurements(obs, len(positive))
            complete[pr] = metrics
            item.update(recall_measures=metrics, membership=membership)
            regions.update({k: len(v) for k,v in membership.items()})
        per_pr[pr] = item
    estimates = {k: intervals({p: row[k] for p,row in complete.items()}, repo) for k in MEASURES}
    pairs = [p for p in complete if all(per_pr[p]["passes"][k]["usd"] is not None for k in ("high", "low2"))]
    spend = {k: mean(per_pr[p]["passes"][k]["usd"] for p in pairs) if pairs else None for k in ("high","low2")}
    added_per_usd = {}
    for k in ("low2", "high"):
        new_hits = sum(len(set(per_pr[p]["passes"][k]["hits"]) - set(per_pr[p]["passes"]["low1"]["hits"])) for p in pairs)
        total_usd = sum(per_pr[p]["passes"][k]["usd"] for p in pairs)
        added_per_usd[k] = {"new_hits": new_hits, "total_usd": total_usd,
                            "usd_per_added_match": total_usd / new_hits if new_hits else None}
    outputs = {}
    for k in PASSES:
        rows = [per_pr[p]["passes"][k] for p in complete]
        outputs[k] = dict(hits=sum(len(v["hits"]) for v in rows), comments=sum(v["comments"] for v in rows),
                          trap_hits=sum(v["trap_hits"] for v in rows))
    directions = Counter("high" if r["increment_difference"] > 0 else "low2" if r["increment_difference"] < 0
                         else "tie" for r in complete.values())
    return dict(per_pr=per_pr, grades=counters, complete_prs=len(complete),
                complete_repos=len({repo[p] for p in complete}), estimates=estimates,
                regions=regions, outputs=outputs, directions=directions,
                cost_common_prs=len(pairs), mean_extra_pass_usd=spend, priced_added_matches=added_per_usd,
                operational_increment_difference_bounds=[mean(v["operational_increment_difference_bounds"][i]
                                                             for v in per_pr.values()) for i in (0,1)])


def signed(value):
    return f"{100 * value:+.2f}"


def estimate(item):
    lo, hi = item["ci95"]
    return f"{signed(item['mean'])} [{signed(lo)}, {signed(hi)}]"


def report(out):
    models = out["models"]
    lines = ["# Does raising effort add more than a fresh low-effort pass?", "",
             "This exploratory analysis reuses reviews from the prospective two-comment study. Both candidate second passes started fresh on the same packet. For a given PR, credit a second pass only for positive reference IDs the first low pass missed. The two lists together can contain up to four comments. The original two-comment selector plays no role in this comparison.",
             "", "## Additional known defects", "",
             "The middle columns count distinct new PR/reference matches over the complete triplets for each reviewer. The contrast averages paired recall differences in percentage points, with each PR weighted equally. Brackets are nominal 95% repository-cluster bootstrap intervals (10,000 draws).",
             "", "| Reviewer | PRs / repos | High adds | Fresh low adds | High minus fresh low, pp | PRs favoring high / tied / favoring low |",
             "|---|---:|---:|---:|---:|---:|"]
    for m,x in models.items():
        r=x["regions"]; d=x["directions"]
        lines.append(f"| {m} | {x['complete_prs']} / {x['complete_repos']} | {r['high_only']+r['low2_high_only']} | {r['low2_only']+r['low2_high_only']} | {estimate(x['estimates']['increment_difference'])} | {d.get('high',0)} / {d.get('tie',0)} / {d.get('low2',0)} |")
    lines += ["", "## Where the overlap occurs", "",
              "Each column counts positive PR/reference matches in exactly that subset of the three passes. A high-only hit means neither of these two observed low draws found it. Future low draws could still find it.",
              "", "| Reviewer | First low only | Fresh low only | High only | Both lows only | First low + high only | Fresh low + high only | All three |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    region_order=["low1_only","low2_only","high_only","low1_low2_only","low1_high_only","low2_high_only","all_three"]
    for m,x in models.items():
        lines.append("| "+m+" | "+" | ".join(str(x["regions"][k]) for k in region_order)+" |")
    lines += ["", "## Sensitivity to which low pass came first", "",
              "The raw contrast compares high with the fresh low pass as standalone reviews. The swapped contrast starts with low pass two and compares the new matches from high and low pass one. The symmetric contrast averages the original and swapped differences within each PR. The last column uses all 23 scheduled PRs, treating undelivered lists as empty and allowing unresolved comments to match any positive reference within the one-to-one grading rule. This last range measures missing grades only.",
              "", "| Reviewer | Raw high minus fresh low (pp, 95% CI) | Swapped (pp, 95% CI) | Symmetric (pp, 95% CI) | All-PR bounds on original contrast (pp) |",
              "|---|---:|---:|---:|---:|"]
    for m,x in models.items():
        e=x["estimates"];lo,hi=x["operational_increment_difference_bounds"]
        lines.append(f"| {m} | {estimate(e['high_minus_low2'])} | {estimate(e['swapped_increment_difference'])} | {estimate(e['symmetric_increment_difference'])} | [{signed(lo)}, {signed(hi)}] |")
    lines += ["", "## Review cost and finding volume", "",
              "Costs refer to the additional review alone, on the same priced complete-triplet PRs for high and fresh low. GPT costs use the original study’s API-equivalent prices. Sonnet uses CLI-reported USD. The initial low call is common to both options. Research grading and selector costs are excluded. The outputs column shows known positive matches / emitted comments among all complete triplets for each pass.",
              "", "| Reviewer | Priced PRs | Fresh low USD/PR | High USD/PR | First low hits/comments | Fresh low hits/comments | High hits/comments |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for m,x in models.items():
        c=x["mean_extra_pass_usd"];v=x["outputs"]
        ratios=[f"{v[k]['hits']}/{v[k]['comments']}" for k in PASSES]
        lines.append(f"| {m} | {x['cost_common_prs']} | {c['low2']:.5f} | {c['high']:.5f} | "+" | ".join(ratios)+" |")
    lines += ["", "How much extra review spend bought one additional positive reference after the common first pass? These ratios divide total second-pass cost by the number of added matches on the same paired, priced PRs. A few changed matches can move a ratio substantially.", "",
              "| Reviewer | Fresh low new hits | Fresh low USD/new hit | High new hits | High USD/new hit |",
              "|---|---:|---:|---:|---:|"]
    for m,x in models.items():
        row = [m]
        for kind in ("low2", "high"):
            v = x["priced_added_matches"][kind]
            row += [str(v["new_hits"]), f'{v["usd_per_added_match"]:.4f}' if v["new_hits"] else "undefined"]
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "## Coverage", "", "Each entry counts successfully scored / undelivered / unresolved reviews among the 23 scheduled PRs. Failed deliveries contribute no findings to the all-PR sensitivity.", "",
              "| Reviewer | First low | Fresh low | High |",
              "|---|---:|---:|---:|"]
    for m,x in models.items():
        counts = [" / ".join(str(x["grades"][k].get(s,0)) for s in ("OK","NO_DELIVERY","UNRESOLVED")) for k in PASSES]
        lines.append("| " + " | ".join([m, *counts]) + " |")
    lines += ["", "The reference pool is incomplete. A reference match establishes neither human-confirmed severity nor overall precision. Model-specific coverage and the small number of repository clusters limit generalization. All contrasts are exploratory; intervals have no multiple-testing adjustment. The JSON includes per-PR reference sets, grade statuses and excluded rows.", "",
              "[Per-PR data and intervals](analysis.json) · [Original capped-strategy results](../results.json)"]
    return "\n".join(lines)+"\n"


def main():
    plan=read(ROOT/"lock.json");cohort={p["instance_id"]:p for p in read(ROOT/"cohort.json")}
    missing=[(p,m) for p in plan["prs"] for m in plan["models"] if not
             (HERE/"grades"/p.replace("#","__")/m/"grade.json").is_file()]
    if missing:
        raise SystemExit(f"Pending raw second-low grades: {len(missing)}")
    models={m:summarize(plan,cohort,m) for m in plan["models"]}
    out={"models":models,"method":"Equal-PR estimates on complete triplets; nominal 95% repository-cluster bootstrap intervals, 10,000 draws, seed 40731. Operational bounds include all 23 scheduled PRs."}
    (HERE/"analysis.json").write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    (HERE/"ANALYSIS.md").write_text(report(out))

if __name__ == "__main__":
    main()

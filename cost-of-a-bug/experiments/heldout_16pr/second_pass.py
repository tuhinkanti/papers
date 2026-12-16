"""Post-hoc independent-pass yield. Run from any directory; reads frozen receipts only."""
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
CONTEXTS = ("diff", "relevant", "control")


def read(path):
    return json.loads(path.read_bytes())


def interval(values, repos):
    groups = defaultdict(list)
    for pr, value in values.items():
        groups[repos[pr]].append(value)
    if not groups:
        return None
    totals = [(sum(v), len(v)) for _, v in sorted(groups.items())]
    rng = random.Random(40731)
    draws = []
    for _ in range(10000):
        sample = rng.choices(totals, k=len(totals))
        draws.append(sum(x for x, n in sample) / sum(n for x, n in sample))
    draws.sort()
    return {"mean": mean(values.values()), "ci95": [draws[250], draws[9749]],
            "prs": len(values), "repositories": len(groups)}


def compare_pair(first, second, denominator):
    a, b = first["hits"], second["hits"]
    shared, first_only, second_only = a & b, a - b, b - a
    single = (len(a) + len(b)) / (2 * denominator)
    union = len(a | b) / denominator
    gain = (len(first_only) + len(second_only)) / (2 * denominator)
    assert abs(union - single - gain) < 1e-12
    return {"first_only": sorted(first_only), "second_only": sorted(second_only),
            "shared": sorted(shared), "single": single, "union": union, "gain": gain,
            "observed_gain": len(second_only)/denominator,
            "second_findings": second["findings"], "second_trap_hits": second["traps"]}


def main():
    cohort = read(ROOT/"cohort.json")
    refs = {p["instance_id"]: p["reference_comments"] for p in cohort}
    repos = {p["instance_id"]: p["repo"] for p in cohort}
    positive = {pr: sum(ref["label"] == 1 for ref in pool) for pr, pool in refs.items()}
    records = {}
    counts = Counter()
    for row in read(ROOT/"lock.json")["schedule"]:
        pr, m, ctx, effort, rep = (row[k] for k in ("pr","model","context","effort","rep"))
        key = (pr,m,ctx,effort,rep)
        assert key not in records
        path = ROOT/"cells"/pr.replace("#","__")/m/ctx/effort/str(rep)
        r = read(path/"record.json")
        assert all(r[k] == v for k,v in row.items())
        ok = r["status"] == "DELIVERED"
        hits, traps = set(), 0
        if ok:
            grade = read(path/"grade/matches.json")
            assert grade["status"] == "OK"
            for match in grade["matches"]:
                i = match["ref_idx"]
                if refs[pr][i]["label"] == 1:
                    hits.add(i)
                else:
                    traps += 1
        counts[r["status"]] += 1
        records[key] = {"ok":ok, "hits":hits, "traps":traps, "findings":len(r["findings"] or [])}
    arms, contrasts = {}, {}
    for m in sorted({k[1] for k in records}):
        for ctx in CONTEXTS:
            comparisons = defaultdict(dict)
            for effort in ("low","high"):
                pairs, operational = {}, {}
                for pr in refs:
                    a,b = [records[pr,m,ctx,effort,i] for i in (1,2)]
                    v = compare_pair(a,b,positive[pr])
                    operational[pr] = v["gain"]
                    if a["ok"] and b["ok"]:
                        pairs[pr] = v
                arms["|".join((m,ctx,effort))] = {
                    "paired_prs":pairs,
                    "mean_single_recall":mean(v["single"] for v in pairs.values()),
                    "mean_union_recall":mean(v["union"] for v in pairs.values()),
                    "yield":interval({pr:v["gain"] for pr,v in pairs.items()},repos),
                    "observed_second_pass_gain":mean(v["observed_gain"] for v in pairs.values()),
                    "actual_new_reference_hits":sum(len(v["second_only"]) for v in pairs.values()),
                    "prs_with_actual_new_hits":sum(bool(v["second_only"]) for v in pairs.values()),
                    "operational_yield_all_prs":mean(operational.values())}
            low, high = [arms["|".join((m,ctx,e))]["paired_prs"] for e in ("low","high")]
            for pr in sorted(low.keys() & high.keys()):
                a,b = low[pr],high[pr]
                comparisons["two_low_minus_one_high"][pr] = a["union"] - b["single"]
                comparisons["repeat_yield_high_minus_low"][pr] = b["gain"] - a["gain"]
            contrasts[m+"|"+ctx] = {k:interval(v,repos) for k,v in comparisons.items()}
    report = {"receipts":dict(counts),"positive_references":sum(positive.values()),
              "arms":arms,"complete_quartet_contrasts":contrasts}
    (ROOT/"second_pass.json").write_text(json.dumps(report,indent=2)+"\n")
    print('model context | low/high extra pp | two low minus one high pp [CI] | high minus low repeat benefit pp [CI]')
    for key, x in contrasts.items():
        metrics=[arms[key+'|'+e] for e in ('low','high')]
        print(key,[round(100*v['yield']['mean'],2) for v in metrics],
              [(round(100*v['mean'],2),[round(100*t,2) for t in v['ci95']],v['prs']) for v in x.values()])
if __name__ == "__main__":
    main()

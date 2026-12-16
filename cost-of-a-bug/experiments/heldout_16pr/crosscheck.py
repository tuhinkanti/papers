"""Post-hoc audit of yield and input balance on the completed, frozen held-out run."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import json

ROOT = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text())

def load_reviews(refs):
    rows = {}
    for path in sorted((ROOT / "cells").glob("*/*/*/*/*/record.json")):
        r = read(path)
        if r["status"] != "DELIVERED":
            continue
        grade = read(path.parent / "grade/matches.json")
        assert grade["status"] == "OK"
        matches = grade["matches"]
        labels = Counter(refs[r["pr"]][m["ref_idx"]]["label"] for m in matches)
        assert len(matches) == len({m["finding_idx"] for m in matches}) == len({m["ref_idx"] for m in matches})
        rows[r["model"],r["context"],r["effort"],r["pr"],r["rep"]] = {
            "findings":len(r["findings"]), "positive":labels[1], "trap":labels[0],
            "tokens":r.get("reasoning_tokens"), "inputs":r.get("input_tokens"),
            "seconds":r["wall_seconds"], "advertised_tools":r.get("advertised_tools")}
    return rows

def main():
    refs = {p["instance_id"]:p["reference_comments"] for p in read(ROOT / "cohort.json")}
    rows = load_reviews(refs)
    locked = read(ROOT / "results.json")
    out = {}
    for model in sorted(locked):
        arms = {}
        equal_volume = {}
        for context in ("diff","relevant","control"):
            for effort in ("low","high"):
                subset = [r for (m,c,e,_,_),r in rows.items() if (m,c,e)==(model,context,effort)]
                n = len(subset)
                total, pos, traps = (sum(r[f] for r in subset) for f in ("findings","positive","trap"))
                arms[context+"|"+effort] = dict(delivered=n, findings=total, findings_per_review=total/n,
                    positive_matches=pos, raw_pool_precision=pos/total, trap_matches=traps, trap_share=traps/total,
                    trap_matches_per_review=traps/n, unmatched=total-pos-traps,
                    mean_reasoning_tokens=mean(r["tokens"] for r in subset if r["tokens"] is not None),
                    mean_wall_seconds=mean(r["seconds"] for r in subset))
            deltas = defaultdict(list)
            observed = defaultdict(list)
            for pr,reference in refs.items():
                positives = sum(r["label"]==1 for r in reference)
                for rep in (1,2):
                    a,b = (rows.get((model,context,e,pr,rep)) for e in ("low","high"))
                    if a is None or b is None:
                        continue
                    k = min(a["findings"],b["findings"])
                    def expected(r):
                        return k*r["positive"]/r["findings"] if k else 0
                    deltas[pr].append((expected(b)-expected(a))/positives)
                    observed[pr].append((b["positive"]-a["positive"])/positives)
            orig = mean(mean(v) for v in observed.values())
            assert abs(orig-locked[model]["delivered_paired_effort_delta"][context]["mean"])<1e-9
            equal_volume[context] = dict(observed_delta=orig, expected_thinned_delta=mean(mean(v) for v in deltas.values()),
                                         prs=len(deltas),replicate_pairs=sum(map(len,deltas.values())))
        triples = 0
        balanced = Counter()
        ratios = []
        for pr in refs:
            for rep in (1,2):
                group = [rows.get((model,c,"high",pr,rep)) for c in ("relevant","control","diff")]
                if any(r is None or r["inputs"] is None for r in group):
                    continue
                triples += 1
                a,b,d = [r["inputs"] for r in group]
                if a>d:
                    ratio = (a-b)/(a-d)
                    ratios.append(ratio)
                    if abs(ratio)<=.02:
                        balanced[pr]+=1
        out[model] = dict(arms=arms, equal_volume=equal_volume, length_balance=dict(
            complete_high_effort_triples=triples, positive_appended_denominators=len(ratios),pass_count=sum(balanced.values()),
            both_replicates_pass=sum(v==2 for v in balanced.values()),min_signed_fraction=min(ratios),max_signed_fraction=max(ratios)),
            advertised_tools_on_delivered=dict(Counter(r["advertised_tools"] for (m,*_),r in rows.items() if m==model)))
    (ROOT/"crosscheck.json").write_text(json.dumps(out,indent=2)+"\n")
    print("verified",len(rows),"scored deliveries")
    for m,r in out.items():
        print(m,r["length_balance"],[round(100*x["expected_thinned_delta"],2) for x in r["equal_volume"].values()])
        for ctx in ("diff","relevant","control"):
            print(ctx,[(v['delivered'],v['findings'],v['positive_matches'],v['trap_matches'],round(v['raw_pool_precision']*100,1),round(v['mean_wall_seconds'])) for e in ('low','high') if (v:=r['arms'][ctx+'|'+e])])
if __name__=="__main__":
    main()

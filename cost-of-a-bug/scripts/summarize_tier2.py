"""Compute paired cap contrasts and conservative, jointly verified field yield."""
import json
from collections import Counter, defaultdict
from pathlib import Path

from reprice_review_receipts import price
from run_tier2_caps import MODELS, OUT as CAPS, original, study
from run_tier2_field import ARMS, JUDGES, OUT as FIELD
from analysis import intervals


def cap_report():
    prior = study.load(study.ROOT/"results.json")
    differences = defaultdict(dict)
    report = {}
    statuses = Counter()
    repos = {pr: study.PRS[pr]["repo"] for pr in original["prs"]}
    for model in MODELS:
        effect = {2:{}, 5:{}}
        arm_hits = Counter()
        for pr in repos:
            denom = sum(r["label"]==1 for r in study.PRS[pr]["reference_comments"])
            for k in effect:
                recall = []
                for effort in ("low","high"):
                    if k==2 and model in prior:
                        row=prior[model]["per_pr"][pr]["one_"+effort]
                        state,hits=row["status"],len(row["hits"])
                    else:
                        path=CAPS/pr.replace("#","__")/model/str(k)/effort/"grade.json"
                        row=study.load(path) if path.is_file() else {}
                        state,hits=row.get("status","MISSING"),len(row.get("matches",[]))
                    statuses[model,str(k),effort,state]+=1
                    arm_hits[k,effort]+=hits
                    if state=="OK":
                        recall.append(hits/denom)
                if len(recall)==2:
                    effect[k][pr]=recall[1]-recall[0]
        shared=effect[2].keys() & effect[5].keys()
        differences[model]={pr:effect[5][pr]-effect[2][pr] for pr in shared}
        report[model]={"matched_high_minus_low":{k:intervals(v,repos) for k,v in effect.items()},
                       "paired_effort_by_cap":intervals(differences[model],repos),
                       "observed_hits":{f"K{k}_{e}":v for (k,e),v in arm_hits.items()}}
    report["coverage"]={"|".join(key):v for key,v in statuses.items()}
    report["model_contrasts"]={}
    for m in MODELS[:-1]:
        sol=differences[MODELS[-1]]
        shared=sol.keys() & differences[m].keys()
        report["model_contrasts"][m+"_minus_Sol"]=intervals({pr:differences[m][pr]-sol[pr] for pr in shared},repos)
    return report


def judge_rows(path, ids, packet):
    if not path.is_file():
        return None
    res=study.load(path)
    if res.get("status")!="DELIVERED":
        return None
    try:
        raw=json.loads(res["text"].strip().removeprefix("```json").removesuffix("```").strip())
        items={v["id"]:v for v in raw["items"]}
        if set(items)!=ids or len(raw["items"])!=len(ids):
            return None
        source={line[1:].strip() for line in packet.splitlines()
                if line.startswith((" ","+")) and not line.startswith("+++")}
        for key,v in items.items():
            if v["verdict"] not in ("supported","insufficient","suggestion","contradicted"):
                return None
            if v["verdict"]=="supported":
                q=v["quote"].strip()
                if not q or not any(q in line for line in source):
                    return None
                group=set(v["same"])
                if key not in group or not group<=ids or v["priority"] not in ("P0","P1","P2","P3"):
                    return None
                if any(set(items[g]["same"])!=group or items[g]["verdict"]!="supported" for g in group):
                    return None
        return items
    except (ValueError,TypeError,KeyError,AttributeError):
        return None


def field_report():
    coverage=Counter()
    strata=Counter()
    cells={}
    totals=defaultdict(Counter)
    matched_cost=defaultdict(dict)
    for row in study.load(FIELD/"intake.json"):
        num=row["number"]
        dst=FIELD/str(num)
        strata[row["opener_type"]]+=1
        prices={}
        for arm in ARMS:
            path=dst/arm/"result.json"
            if path.is_file():
                receipt=study.load(path)
                money=price(path,receipt)
                totals[arm]["receipts"]+=1
                if money:
                    prices[arm]=money[0]
                    totals[arm]["priced"]+=1
                    totals[arm]["known_cache_mix_usd"]+=money[0]
                    totals[arm]["known_uncached_usd"]+=money[1]
        if not (dst/"reviews.json").exists():
            coverage["unreviewable_or_pending"]+=1
            continue
        reviews=study.load(dst/"reviews.json")
        if any(reviews[a] is None for a in ARMS):
            coverage["incomplete_triplet"]+=1
            continue
        ids={key for v in reviews.values() for key in v}
        if not ids:
            coverage["silent_triplets"]+=1
        else:
            coverage["commented_triplets"]+=1
        packet=(dst/"packet.txt").read_text()
        panels=[judge_rows(dst/"judges"/m/"result.json",ids,packet) if ids else {} for m in JUDGES]
        if None in panels:
            coverage["unresolved_panel"]+=1
            continue
        groups={}
        for key in ids:
            a,b=[panel[key] for panel in panels]
            if a["verdict"]==b["verdict"]=="supported":
                if set(a["same"])!=set(b["same"]):
                    break
                groups[key]=(tuple(sorted(a["same"])),all(v["priority"] in ("P0","P1") for v in [a,b]))
        else:
            evidence={}
            for name,members in {**reviews,"two_low":reviews["low1"]+reviews["low2"]}.items():
                selected={groups[k][0] for k in members if k in groups}
                serious={groups[k][0] for k in members if k in groups and groups[k][1]}
                evidence[name]={"defects":len(selected),"P0_P1":len(serious)}
            if set(prices)==set(ARMS):
                prices["two_low"]=prices["low1"]+prices["low2"]
                for name,usd in prices.items():
                    matched_cost[num][name]=usd
            cells[num]=evidence
            coverage["valid_panel_triplets"]+=1
            continue
        coverage["unresolved_grouping"]+=1
    policies={}
    for arm in [*ARMS,"two_low"]:
        usd=sum(v[arm] for v in matched_cost.values())
        bugs=sum(cells[num][arm]["defects"] for num in matched_cost)
        serious=sum(cells[num][arm]["P0_P1"] for num in matched_cost)
        policies[arm]={"matched_prs":len(matched_cost),"usd":usd,"panel_supported_defects":bugs,
                       "panel_P0_P1":serious,"usd_per_supported_defect":usd/bugs if bugs else None}
    field_contrasts={}
    for candidate in ("low1","two_low"):
        delta={num:cells[num][candidate]["defects"]-cells[num]["high"]["defects"] for num in sorted(matched_cost)}
        # A single field repository supports resampling PRs within this stream only.
        estimate=intervals(delta,{num:num for num in delta}) if delta else None
        if estimate:
            field_contrasts[candidate+"_minus_high"]={
                "defects_per_pr":estimate["mean"],"paired_pr_ci95":estimate["ci95"],
                "positive_prs":sum(x>0 for x in delta.values()),"negative_prs":sum(x<0 for x in delta.values()),
                "ties":sum(x==0 for x in delta.values()),
                "leave_one_pr_out_range":[min(estimate["leave_one_repo_out"].values()),
                                          max(estimate["leave_one_repo_out"].values())] if len(delta)>1 else None}
    return {"paired_field_contrasts":field_contrasts,"matched_policies":policies,"openers":dict(strata),"coverage":dict(coverage),"spend_all_attempts":dict(totals),
            "graded_prs":cells,"supported_defects_on_graded_triplets":{
            arm:sum(pr[arm]["defects"] for pr in cells.values()) for arm in [*ARMS,"two_low"]}}


def markdown_report(caps, field):
    from run_tier2_caps import BENCH
    missing=sum(v for k,v in caps["coverage"].items() if k.endswith("|MISSING"))
    rows = ["# Generalization experiments · What does it cost an AI reviewer to find a bug?", "",f"Coverage at this readout: {184-missing}/184 new cap cells have a grading disposition. Field coverage appears below.", "", "## Effort across two comment caps", "",
            "The 23 previously pinned defect PRs receive the original two-comment prompt or a five-comment version. Each cell uses one low or high pass. The original GPT two-comment grades are reused. Hydrogen is the lower-priced Gemini model in the held-out comparison. Each estimate is a within-PR change in reference recall, with equal PR weight and repository-clustered bootstrap intervals.", "",
            "| Model | K=2 high − low | K=5 high − low | Change in effort effect (K=5 − K=2) |", "|---|---:|---:|---:|"]
    def effect(v):
        if v is None:
            return "Pending"
        a,b=v["ci95"]
        return f'{100*v["mean"]:+.2f} pp [{100*a:+.2f}, {100*b:+.2f}], {v["pr_count"]} PRs'
    for m in MODELS:
        x=caps[m]
        rows.append("| "+" | ".join([m,effect(x["matched_high_minus_low"][2]),effect(x["matched_high_minus_low"][5]),effect(x["paired_effort_by_cap"])])+" |")
    rows.extend(["","Intervals cover observed complete pairs. The cap interaction uses PRs with valid grades for all four model cells. Each model contrast in the accompanying JSON uses the intersection of the two models’ complete PRs.", "",
                 "## Metabase field replay", "",
                 "The sample comprises 80 consecutive PR openings, 75 from GitHub user accounts and five from bot accounts. Each PR uses the base and head at intake. OpenFeature used first-review-ready snapshots. The replay compares three Luna passes with counterbalanced order on the same PR. Two blinded judges assess the bounded diff and deduplicated comments. A defect requires agreement, a supporting source quotation, and consistent grouping. Diff-only adjudication and intake-time revision selection limit cross-study comparisons.", "",
                 "| Policy | Fully priced, graded PRs | Known review USD | Jointly supported defects | Joint P0/P1 | USD / supported defect |",
                 "|---|---:|---:|---:|---:|---:|"])
    for arm in ["low1","high","two_low"]:
        x=field["matched_policies"][arm]
        ratio=x["usd_per_supported_defect"]
        unit=f'{ratio:.5f}' if ratio is not None else "undefined"
        rows.append(f'| {arm} | {x["matched_prs"]} | {x["usd"]:.5f} | {x["panel_supported_defects"]} | {x["panel_P0_P1"]} | {unit} |')
    for name,contrast in field["paired_field_contrasts"].items():
        lo,hi=contrast["paired_pr_ci95"]
        rows.append(f'\n{name.replace("_"," ")}: {contrast["defects_per_pr"]:+.3f} supported defects per PR (paired PR bootstrap 95% interval {lo:+.3f} to {hi:+.3f}).')
    rows.extend(["",f'Coverage across the 80 enrolled PRs: {dict(field["coverage"])}.',
                 "Review spend excludes judging and human time. Silent complete triplets are included. Incomplete triplets, missing prices or unresolved panel evidence restrict the matched comparison. The JSON retains known costs for all attempts.", ""])
    (BENCH/"paper/tier2_generalization.md").write_text("\n".join(rows))


if __name__=="__main__":
    caps=cap_report()
    field=field_report()
    study.save(CAPS/"analysis.json",caps)
    study.save(FIELD/"analysis.json",field)
    markdown_report(caps,field)

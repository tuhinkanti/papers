"""Validate an actual blind export and score its supported, within-PR behavior assignments."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import os
import re
import sys

HERE=Path(__file__).resolve().parent
FORMAT="tracecr-paper1-human-v1"
POLICIES={"low1":("low1",),"high":("high",),"low2":("low2",),"low1+low2":("low1","low2"),"low1+high":("low1","high")}
PAIRS=(("high","low1"),("low1+low2","low1"),("low1+high","low1"),("high","low1+low2"))
VALID={"supported","contradicted","insufficient","suggestion"}
PRIORITIES={"P0","P1","P2","P3","uncertain"}


def read(path):
    def strict(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError("Duplicate JSON field "+k)
            result[k]=v
        return result
    return json.loads(path.read_bytes(),object_pairs_hook=strict)


def fingerprint(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def load_version(root,version=None):
    key=read(root/"organizer.json")
    if version and version!=key["version"]:
        for p in sorted((root/"versions").glob("*/organizer.json")):
            candidate=read(p)
            if candidate["version"]==version:
                key=candidate;root=p.parent;break
        else:raise ValueError("Unknown exported packet version. Use the original packet directory and archive.")
    html=(root/"Rater-A.html").read_text()
    match=re.search(r'<script type="application/json" id="packet">(.*?)</script>',html,re.S)
    if not match:raise ValueError("Missing blinded packet")
    blind=json.loads(match[1])
    if key["schema"]!=FORMAT or blind["version"]!=key["version"] or blind["schema"]!=FORMAT:
        raise ValueError("Organizer and blinded packet version differ")
    inventory={}
    for id,c in blind["cases"].items():
        pr=key["cases"][id]
        if hashlib.sha256(c["diff"].encode()).hexdigest()!=pr["packet_sha256"]:
            raise ValueError("Embedded diff hash mismatch")
        proof=fingerprint([pr["packet_sha256"],c["lines"]])
        ids=[i["id"] for i in c["comments"]]
        if proof!=c["source_fingerprint"] or set(ids)!=set(pr["original_comment_ids"]):
            raise ValueError("Blinded comments or evidence do not match the organizer")
        for item in c["comments"]:
            expected="C"+fingerprint([id,{k:v for k,v in item.items() if k!="id"}])[:16]
            if item["id"]!=expected:raise ValueError("Blinded comment identity mismatch")
        inventory[id]={"source":proof,"comments":ids}
    if inventory!=key["inventory"] or fingerprint(inventory)!=key["version"]:
        raise ValueError("Frozen packet inventory differs")
    return key,blind


def checked_export(export,blind):
    if export.get("format")!=FORMAT or export.get("packet_version")!=blind["version"] or not isinstance(export.get("cases"),dict):
        raise ValueError("Wrong rating form or frozen version")
    results={}
    for k,r in export["cases"].items():
        if k not in blind["cases"]:raise ValueError(f"Unknown blinded PR {k}")
        c=blind["cases"][k];ids={x["id"] for x in c["comments"]}
        groups=r.get("groups");skips=r.get("skipped")
        if not isinstance(groups,list) or not isinstance(skips,list) or len(set(skips))!=len(skips) or not set(skips)<=ids:
            raise ValueError("Invalid group/skip roster")
        complete,by_id={},{}
        for group in groups:
            if not isinstance(group,dict):raise ValueError("Misformatted assessment")
            g=group.get("id")
            if not isinstance(g,str) or not re.fullmatch(r"G[A-Za-z0-9_-]{1,100}",g) or g in by_id:
                raise ValueError("Missing or duplicate behavior identity")
            members=group.get("members")
            if not isinstance(members,list) or len(set(members))!=len(members) or not set(members)<=ids:
                raise ValueError("A behavior has unknown or duplicate comments")
            if set(members)&set(skips):raise ValueError("A skipped comment was also assessed")
            v,p=(group.get(t) for t in ("verdict","priority"))
            if v not in VALID|{""} or p not in PRIORITIES|{""} or not all(isinstance(group.get(t),str) for t in ("why","quote","path","location")):
                raise ValueError("Malformed verdict, priority or evidence field")
            if group["quote"]:
                source=c["lines"].get(group["path"],{}).get(group["location"])
                if not group["quote"].strip() or source is None or group["quote"] not in source:
                    raise ValueError("Source quotation does not match the pinned file/revision/line")
            complete[g]=bool(members and v and group["why"].strip() and
                             (v!="supported" or (p and group["quote"])))
            by_id[g]=group
        disposition={}
        for cid in ids:
            hits=[g for g,group in by_id.items() if cid in group["members"]]
            disposition[cid]="skipped" if cid in skips else ("rated" if hits and all(complete[g] for g in hits) else "draft" if hits else "open")
        results[k]={"by_group":by_id,"complete":complete,"comments":disposition}
    return results


def summarize_model(policies):
    out={}
    for policy,rows in policies.items():
        cost=sum((r["usd"] for r in rows.values()),Decimal(0))
        out[policy]={"prs":len(rows),"review_usd":str(cost),"zero_comment_prs":sum(not r["items"] for r in rows.values())}
        for metric in ("bugs","p0p1"):
            hits=set().union(*(r[metric] for r in rows.values()))
            out[policy][metric]={"supported":len(hits),"ids":sorted(hits),"usd_per_supported":str(cost/len(hits)) if hits else None}
        out[policy]["insufficient_groups"]=len(set().union(*(r["insufficient"] for r in rows.values())))
    pairs={}
    for a,b in PAIRS:
        if a not in out or b not in out:continue
        delta=Decimal(out[a]["review_usd"])-Decimal(out[b]["review_usd"])
        row=pairs[f"{a} vs {b}"]={"extra_review_usd":str(delta)}
        for metric in ("bugs","p0p1"):
            x=set(out[a][metric]["ids"]);y=set(out[b][metric]["ids"]);add=x-y;loss=y-x;net=len(add)-len(loss)
            row[metric]={"added":sorted(add),"lost":sorted(loss),"net":net,
                         "prs_gaining":sum(bool(x[metric]-policies[b][pr][metric]) for pr,x in policies[a].items()),
                         "usd_per_net_additional":str(delta/net) if net>0 and delta>0 else None}
    return {"policies":out,"paired_comparisons":pairs}


def calculate(key,validated):
    work=defaultdict(dict)
    dispositions=Counter();behavior_counts=Counter();per_pr={}
    for cid,r in key["cases"].items():
        case=validated.get(cid,{"comments":{},"by_group":{},"complete":{}})
        ids=r["original_comment_ids"]
        states={i:case["comments"].get(i,"open") for i in ids};dispositions.update(states.values())
        per_pr[r["pr"]]={"cohort":r["cohort"],"comments":states,"behaviors":{}}
        groups={}
        for gid,g in case["by_group"].items():
            if not case["complete"][gid]:continue
            group_id=r["pr"]+"/"+gid;groups[group_id]=g
            behavior_counts[g["verdict"]]+=1
            per_pr[r["pr"]]["behaviors"][gid]={"verdict":g["verdict"],"priority":g["priority"] if g["verdict"]=="supported" else None,
              "comment_ids":g["members"],"original_comment_ids":[ids[i] for i in g["members"]],"why":g["why"],
              "source":{"path":g["path"],"location":g["location"],"quote":g["quote"]} if g["quote"] else None}
        for reviewer,arms in r["arms"].items():
            item=work[(r["cohort"],reviewer)]
            problem=[]
            for arm,cell in arms.items():
                if cell["status"]!="DELIVERED" or cell["usd"] is None:problem.append(arm+" "+(cell["status"] if cell["status"]!="DELIVERED" else "unpriced"))
                for c in cell["items"]:
                    if states[c]!="rated":problem.append(arm+" "+c+" "+states[c])
            if problem:
                item[r["pr"]]={"missing":problem};continue
            policy={}
            for name,aa in POLICIES.items():
                items=set(i for a in aa for i in arms[a]["items"])
                hits={gid:g for gid,g in groups.items() if items.intersection(g["members"])}
                policy[name]={"usd":sum((Decimal(str(arms[a]["usd"])) for a in aa),Decimal(0)),"items":items,
                              "bugs":{gid for gid,g in hits.items() if g["verdict"]=="supported"},
                              "p0p1":{gid for gid,g in hits.items() if g["verdict"]=="supported" and g["priority"] in {"P0","P1"}},
                              "insufficient":{gid for gid,g in hits.items() if g["verdict"]=="insufficient"}}
            item[r["pr"]]={"policy":policy}
    results={}
    for (cohort,model),rows in work.items():
        complete=sorted(p for p,r in rows.items() if "policy" in r)
        available={a:{pr:rows[pr]["policy"][a] for pr in complete} for a in POLICIES} if complete else {}
        results.setdefault(cohort,{})[model]={"eligible_prs":len(rows),"complete_prs":complete,
            "incomplete_prs":{pr:r["missing"] for pr,r in rows.items() if "missing" in r},**summarize_model(available)}
    # When generator coverage differs, expose an explicit common roster before comparing policies.
    common={}
    for cohort,models in results.items():
        keep=sorted(set.intersection(*(set(m["complete_prs"]) for m in models.values())))
        common[cohort]={"complete_prs":keep, "by_model":{m:summarize_model({a:{pr:work[cohort,m][pr]["policy"][a] for pr in keep}
                                for a in POLICIES} if keep else {}) for m in models}}
    return {"format":"tracecr-paper1-human-results-v1","latest_packet_version":key["version"],"comment_dispositions":dict(dispositions),
            "distinct_rated_behaviors_by_verdict":dict(behavior_counts),"per_pr":per_pr,"per_stratum_reviewer":results,
            "common_roster":common,
            "interpretation":"Each paired estimate uses completed, priced triplets whose own comments all have finished human assessments. Empty completed reviews count in spend. A complete insufficient-evidence verdict earns zero confirmed credit and is counted separately. Skipped, unfinished or missing judgments stay unresolved. Partial exports may select easier PRs. Rates are descriptive of this completed roster and do not establish true recall, underlying prevalence or production-wide accuracy."}


def score(path,root):
    export=read(path)
    if not isinstance(export,dict) or not isinstance(export.get("packet_version"),str):
        raise ValueError("Missing exported packet version")
    _,orig=load_version(root,export["packet_version"])
    verified=checked_export(export,orig)
    key,latest=load_version(root)
    for k,r in verified.items():
        if k not in latest["cases"] or not set(r["comments"])<={c["id"] for c in latest["cases"][k]["comments"]}:
            raise ValueError("Current packet no longer contains the rated comments")
    result=calculate(key,verified)
    result.update(rated_packet_version=export["packet_version"],export_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return result


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("export",type=Path)
    parser.add_argument("--packet-dir",type=Path,default=HERE);parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        out=json.dumps(score(args.export,args.packet_dir),indent=2,sort_keys=True)+"\n"
        if args.out:
            # Prevent accidental replacement of a human export or prior scored submission.
            with args.out.open("x") as dest:dest.write(out)
        else:print(out,end="")
    except (ValueError,KeyError,TypeError,OSError) as error:sys.exit(str(error))

"""Prepare two independent, condition-blind human packets and an organizer-only key."""
import argparse
import collections
import hashlib
import json
import random
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_text())


def prepare(root, output):
    output.mkdir(parents=True, exist_ok=False)
    rng = random.Random(47031)
    a = root / "runs/first_study_20pr_defect/analysis"
    manifests = root / "data/manifests"
    defect = load(manifests / "first_study_defect_20.json")["prs"]
    clean = load(manifests / "first_study_clean_16_human_verified.json")["prs"]
    prs = {pr["instance_id"]: pr for pr in defect + clean}
    items = {}
    sources = collections.defaultdict(list)

    def add(pr_id, path, line, comment, kind, source):
        pr = prs[pr_id]
        signature = (pr_id, path, line, comment, kind)
        ident = hashlib.sha256(json.dumps(signature).encode()).hexdigest()[:16]
        items[ident] = {"id":ident,"task":kind,"snapshot":f"https://github.com/{pr['repo']}/tree/{pr['target_commit']}",
                        "base_commit":pr["base_commit"],"language":pr["language"],"path":path,"line":line,
                        "comment":comment,"verdict":"","priority":"","matching_reference_ids":[],
                        "evidence":"","confidence":""}
        sources[ident].append(source)
        return ident

    references = {}
    for pr in defect:
        refs = []
        for n, ref in enumerate(pr["reference_comments"]):
            ref_id = f"R{n+1}"
            refs.append({"id":ref_id,"path":ref["path"],"line":ref["from_line"],"text":ref["note"]})
            add(pr["instance_id"],ref["path"],ref["from_line"],ref["note"],"assess_reference",
                {"instance_id":pr["instance_id"],"ref_idx":n,"original_label":ref["label"]})
        references[f"https://github.com/{pr['repo']}/tree/{pr['target_commit']}"] = refs

    key = load(a / "unmatched_human_audit_key.json")
    groups = collections.defaultdict(lambda:collections.defaultdict(list))
    for item in load(a / "unmatched_human_audit_blind.json")["items"]:
        meta = key[item["audit_id"]]
        groups[tuple(meta[k] for k in ("model","effort","context"))][item["instance_id"]].append(item)
    for condition, strata in sorted(groups.items()):
        for bucket in strata.values():
            rng.shuffle(bucket)
        selected = 0
        while strata and selected < 30:
            ids = sorted(strata)
            rng.shuffle(ids)
            for pr_id in ids:
                item = strata[pr_id].pop()
                f = item["finding"]
                add(pr_id,f["path"],f["start_line"],f["comment"],"assess_finding",
                    {"kind":"unmatched","audit_id":item["audit_id"],"condition":condition})
                selected += 1
                if not strata[pr_id]:
                    del strata[pr_id]
                if selected == 30:
                    break

    for row in load(a / "label0_trap_audit.json")["items"]:
        f=row["finding"]
        add(row["instance_id"],f["path"],f["start_line"],f["comment"],"assess_finding",
            {"kind":"trap","instance_id":row["instance_id"],"reference":row["matched_label0_ref"],
             "condition":[row["model"],row["effort"],row["context"]]})
    clean_ids={pr["instance_id"] for pr in clean}
    for path in sorted((root/"runs/first_study_20pr_clean/cells").glob("*/*/*/*/rep_1/cell_record.json")):
        row=load(path)
        if row["instance_id"] not in clean_ids or row["status"]!="DELIVERED" or not row["parse_ok"]:
            continue
        for i,f in enumerate(row["findings"]):
            add(row["instance_id"],f["path"],f["start_line"],f["comment"],"assess_finding",
                {"kind":"clean","cell":str(path.relative_to(root)),"finding_idx":i})
    # A balanced calibration slice lets raters independently recover reference matches.
    # Keep identities and panel decisions exclusively in the organizer key.
    records=load(root/"runs/first_study_20pr_defect/records.json")
    buckets={True:[],False:[]}
    for r in records:
        if r["status"]!="DELIVERED" or not r["parse_ok"] or not r["findings"]:
            continue
        folder=a/"judges"/r["instance_id"].replace("#","__")/r["context"]/r["model"].replace(".","_")/r["effort"]/"rep_1"
        votes=[{(m["finding_idx"],m["ref_idx"]) for m in load(p)} for p in sorted(folder.glob("judge_*/parsed_matches.json"))]
        if len(votes)!=2:
            raise ValueError(f"Expected two judges in {folder}")
        pairs=votes[0] & votes[1]
        for i,f in enumerate(r["findings"]):
            matched=sorted(j for fi,j in pairs if fi==i)
            buckets[bool(matched)].append((r,i,f,matched))
    for bucket in buckets.values():
        for r,i,f,matched in rng.sample(bucket,50):
            add(r["instance_id"],f["path"],f["start_line"],f["comment"],"assess_finding",
                {"kind":"calibration","instance_id":r["instance_id"],"condition":[r["model"],r["effort"],r["context"]],
                 "finding_idx":i,"panel_ref_indices":matched})

    instructions = """Work independently. Use the linked commit snapshot and the base commit. Review at the pinned revision using source and tests. Record evidence (file, line, triggering input or violated invariant) and confidence for each decision. Leave changes in your own copy of ratings.json. Save incremental progress. No condition identities or prior verdicts are needed.

For assess_reference and assess_finding, set verdict to TRUE_DEFECT, VALID_NITPICK, FALSE_POSITIVE or UNSURE. For TRUE_DEFECT, enter P0 for an immediate release blocker with critical impact, P1 for a serious defect requiring urgent remediation, or OTHER. Use UNSURE when impact or reachability cannot be established. State the evidence for severity. These working definitions should be agreed before either rater starts.

Complete validity and severity first. Then open references.json and list all IDs describing the same underlying issue for each assess_finding at that snapshot. An empty list means no equivalent reference found. For snapshots without supplied references, leave the list empty. Call out duplicate findings in evidence. Keep any unresolved priority as UNSURE. Return ratings.json to the organizer. Do not consult the other rater or model outputs. The organizer reconciles disagreements after both independent submissions.
"""
    for name in ("A","B"):
        rows=list(items.values())
        rng.shuffle(rows)
        with zipfile.ZipFile(output/f"Rater-{name}.zip","w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("READ-ME.txt",instructions)
            z.writestr("ratings.json",json.dumps({"rater":name,"items":rows},indent=2))
            z.writestr("references.json",json.dumps(references,indent=2))
    (output/"organizer-key.json").write_text(json.dumps(sources,indent=2))
    print(f"{len(items)} unique tasks per rater; {sum(map(len,sources.values()))} source occurrences")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    prepare(args.root,args.output)

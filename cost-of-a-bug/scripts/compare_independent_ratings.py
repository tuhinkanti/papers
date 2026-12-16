"""Compare returned A/B forms with the frozen packets. Save disputes for reconciliation."""
import argparse
import collections
import json
import zipfile
from pathlib import Path


def checked(packet, returned, name):
    with zipfile.ZipFile(packet) as archive:
        original = json.loads(archive.read("ratings.json"))
        refs = json.loads(archive.read("references.json"))
    submitted = json.loads(returned.read_text())
    if submitted["rater"] != name or original["rater"] != name:
        raise ValueError(f"Expected Rater {name}")
    expected = {r["id"]:r for r in original["items"]}
    out = {}
    editable = {"verdict","priority","evidence","confidence","matching_reference_ids"}
    for row in submitted["items"]:
        ident = row["id"]
        if ident in out or ident not in expected:
            raise ValueError(f"Unexpected or duplicate ID {ident}")
        baseline = expected[ident]
        if any(row.get(k) != v for k,v in baseline.items() if k not in editable):
            raise ValueError(f"Prompt changed for {ident}")
        if row["verdict"] not in {"TRUE_DEFECT","VALID_NITPICK","FALSE_POSITIVE","UNSURE",""}:
            raise ValueError(f"Unknown verdict for {ident}")
        if row["verdict"] and not row["evidence"].strip():
            raise ValueError(f"Missing evidence for {ident}")
        if row["verdict"] == "TRUE_DEFECT" and row["priority"] not in {"P0","P1","OTHER","UNSURE"}:
            raise ValueError(f"Missing or invalid priority for {ident}")
        valid_refs = {r["id"] for r in refs.get(row["snapshot"], [])}
        if not set(row["matching_reference_ids"]).issubset(valid_refs):
            raise ValueError(f"Invalid reference ID for {ident}")
        out[ident] = row
    if set(out) != set(expected):
        raise ValueError(f"Missing items in Rater {name} form")
    return out


def compare(packets, path_a, path_b):
    a = checked(packets/"Rater-A.zip",path_a,"A")
    b = checked(packets/"Rater-B.zip",path_b,"B")
    both = [i for i in a if a[i]["verdict"] and b[i]["verdict"]]
    agree = sum(a[i]["verdict"]==b[i]["verdict"] for i in both)
    n=len(both)
    ac,bc = [collections.Counter(rows[i]["verdict"] for i in both) for rows in (a,b)]
    expected=sum(count*bc[k] for k,count in ac.items())
    kappa=(n*agree-expected)/(n*n-expected) if n*n!=expected else None
    dispute=[i for i in both if (a[i]["verdict"],a[i]["priority"],set(a[i]["matching_reference_ids"]))
             != (b[i]["verdict"],b[i]["priority"],set(b[i]["matching_reference_ids"]))]
    return {"items":len(a),"both_completed":n,"verdict_agreement":agree/n if n else None,
            "verdict_kappa":kappa,"disagreements_for_reconciliation":dispute}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("packets","rater_a","rater_b"):
        p.add_argument(arg,type=Path)
    args=p.parse_args()
    print(json.dumps(compare(args.packets,args.rater_a,args.rater_b),indent=2))

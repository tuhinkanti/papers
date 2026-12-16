"""Build a self-contained, blinded human packet from real local review receipts."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
FIELD=HERE.parents[1]
PANEL=FIELD/"prospective-panel"
NOV=FIELD/"november-audit"
SHARED=FIELD/"field-ledger"
sys.path[:0]=[str(PANEL),str(FIELD),str(NOV)]
import coordinate
import evidence
import field_audit
import score_replay

SCHEMA="tracecr-paper1-human-v1"
ARMS=("low1","high","low2")
FIELDS=("path","side","start_line","end_line","comment")


def read(p): return json.loads(p.read_bytes())
def enc(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def sha(raw): return hashlib.sha256(raw).hexdigest()
def digest(x): return sha(enc(x))
def checked(path, expected):
    data=path.read_bytes()
    if sha(data)!=expected: raise ValueError(f"Frozen source changed at {path}")
    return data


def publish(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and path.read_bytes()==raw:return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(raw);f.flush();os.fsync(f.fileno());name=f.name
    os.replace(name,path)


def as_json(data):
    return (json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()


def november_sources(pr,row):
    d=NOV/"llm-judging"
    rec=read(d/"lock.json")["cases"][pr.split("/")[1].replace("#","-")]
    if (rec["pr"],rec["head_sha"],rec["merge_base"],rec["diff_sha256"])!=(pr,row["head_sha"],row["merge_base"],row["sha256"]):
        raise ValueError("November context does not match pinned review")
    raw=checked(d/rec["context_path"],rec["context_sha256"])
    blocks=[]; block=None
    for line in raw.decode().splitlines():
        m=re.fullmatch(r"@@ (HEAD|BASE) ([a-f0-9]{40}) (.+) L\d+-L\d+ @@",line)
        if m:
            block={"revision":m[1],"path":m[3],"lines":[]}
            blocks.append(block)
        elif block and re.match(r"^\d+\t",line):
            n,s=line.split("\t",1);block["lines"].append([int(n),s])
    if not blocks: raise ValueError(f"Missing frozen November excerpt sections in {pr}")
    return blocks,{"origin":str((d/rec["context_path"]).relative_to(FIELD)),"sha256":sha(raw)}


def reconstructed_sources(pr,row,comments,patch):
    """Reconstruct a complete text postimage from a cached preimage and verify both Git blob IDs."""
    if row.get("clipped") or row.get("binary_files"):return [],{}
    parts=patch.split(b"diff --git ")[1:]
    if len(parts)!=len(row["files"]):return [],{}
    repos=[evidence.CACHE/row["repo"].split("/")[1],Path("/private/tmp/tracecr-pinned-judge-20261204")/row["repo"].split("/")[1],
           evidence.BENCH_REPOS/(row["repo"].replace("/","__")+".git")]
    obj,anchors={},{}
    for c in comments:
        if evidence.safe_path(c["path"]):
            anchors.setdefault(c["path"],set()).add(c["start_line"] if type(c["start_line"]) is int and c["start_line"]>0 else 1)
    sections=[];proof=[]
    with tempfile.TemporaryDirectory() as tmp:
        for part,meta in zip(parts,row["files"]):
            path=meta["path"]
            if not evidence.safe_path(path):return [],{}
            ids=re.search(rb"(?m)^index ([0-9a-f]{40})\.\.([0-9a-f]{40})(?: |$)",part)
            if not ids:return [],{}
            before,after=(x.decode() for x in ids.groups()); obj[path]=(before,after)
            if int(before,16):
                pre=None
                for repo in repos:
                    if not repo.is_dir():continue
                    try:pre=evidence.builder.git(repo,"cat-file","blob",before);break
                    except ValueError:continue
                if pre is None:return [],{}
                if hashlib.sha1(b"blob "+str(len(pre)).encode()+b"\0"+pre).hexdigest()!=before:raise ValueError("Preimage hash mismatch")
                target=Path(tmp)/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(pre)
                if path in anchors:sections+=excerpt("BASE",path,pre,anchors[path])
        result=subprocess.run(["git","-c","core.hooksPath=/dev/null","apply","--no-index","--whitespace=nowarn","-"],
                              cwd=tmp,input=patch,capture_output=True)
        if result.returncode:return [],{}
        for path,(before,after) in obj.items():
            if not int(after,16):continue
            target=Path(tmp)/path
            if target.is_symlink() or not target.is_file():return [],{}
            post=target.read_bytes()
            if hashlib.sha1(b"blob "+str(len(post)).encode()+b"\0"+post).hexdigest()!=after:raise ValueError("Postimage hash mismatch")
            if path in anchors:sections+=excerpt("HEAD",path,post,anchors[path])
            proof.append(dict(path=path,base_blob=before,head_blob=after))
    return sections,{"origin":"cached preimage and bounded review diff; reconstructed postimage verified against full Git blob IDs","files":proof}


def excerpt(side,path,data,anchors):
    lines=data.decode(errors="replace").splitlines()
    indices=sorted({i for n in anchors for i in range(max(n-18,1),min(n+18,len(lines))+1)})
    return [{"revision":side,"path":path,"lines":[[n,lines[n-1]] for n in indices]}] if indices else []


def live_sources(pr,row,comments,raw):
    d=PANEL/"cases"/pr.split("/")[1].replace("#","-")
    spec={k:row[k] for k in ("repo","merge_base","head_sha","head_tree")}
    def trim(obj):
        return [{k:b[k] for k in ("path","revision","lines")} for b in obj["sections"]]
    cached=None
    for profile in ("common","luna"):
        f=d/profile
        if not (f/"evidence.sha256.json").is_file():continue
        case=read(f/"case.json"); lock=read(f/"evidence.sha256.json")
        checked(f/"case.json",lock["case_sha256"])
        obj=json.loads(checked(f/"evidence.json",lock["sha256"]))
        if (case["pr"]!=pr or case["diff_sha256"]!=row["sha256"] or
            any(obj[k]!=spec[k] for k in ("merge_base","head_sha","head_tree"))):
            raise ValueError("Frozen live context mismatch")
        selected=(trim(obj),{"origin":str((f/"evidence.json").relative_to(FIELD)),"sha256":lock["sha256"]})
        if all(any(all(a.get(k)==c.get(k) for k in FIELDS) for a in case["comments"]) for c in comments):
            return selected
        if cached is None:cached=selected
    try:
        obj=evidence.case_evidence(dict(spec,pr=pr,comments=comments),allow_fetch=False)
        if obj["sections"]:return trim(obj),{"origin":"verified local commit objects","sha256":digest(obj)}
    except evidence.Unavailable:
        pass
    sec,proof=reconstructed_sources(pr,row,comments,raw)
    if sec:return sec,proof
    return cached or ([],{"origin":"supplemental excerpts unavailable; pinned diff supplied"})


def collect_case(data, cohort, pr, row, packet_folder, models, *, old=None):
    case_id="P"+digest([cohort,pr,row["head_sha"],row["merge_base"]])[:12]
    public={};mapped={}; native={}
    for model,arms in models.items():
        mapped[model]={}
        for arm in ARMS:
            path=arms.get(arm)
            if not path or not path.is_file():
                mapped[model][arm]={"status":"pending","items":[],"usd":None};continue
            raw=path.read_bytes();r=json.loads(raw)
            if (r["model"],r["arm"],r["pr"],r["packet_sha256"])!=(model,arm,pr,row.get("sha256")):
                raise ValueError(f"Receipt identity mismatch at {path}")
            ids=[]; old_ids=[]
            if r["status"]=="DELIVERED":
                if not isinstance(r["findings"],list) or len(r["findings"])>2:raise ValueError("Invalid review output")
                for finding in r["findings"]:
                    item={k:finding.get(k) for k in FIELDS}
                    if not isinstance(item["comment"],str) or not item["comment"].strip():raise ValueError("Empty comment")
                    cid="C"+digest([case_id,item])[:16]
                    hist=(field_audit.digest(dict(item,pr=pr))[:16] if old is not None else
                          sha(json.dumps([pr,item],sort_keys=True,ensure_ascii=False).encode())[:28])
                    ids.append(cid);old_ids.append(hist);native[cid]=hist
                    v=dict(item,id=cid)
                    if public.setdefault(cid,v)!=v:raise ValueError("Comment ID collision")
            if old is not None and old[arm]["items"]!=old_ids:raise ValueError("Blinded organizer disagrees with receipt")
            mapped[model][arm]={"status":r["status"],"usd":r.get("api_equivalent_usd"),"items":ids,
                                "receipt":str(path.relative_to(FIELD)),"sha256":sha(raw)}
    private={"pr":pr,"cohort":cohort,"repo":row["repo"],"head_sha":row["head_sha"],"merge_base":row["merge_base"],
             "prior_exposure":row.get("known_prior_exposure",False),"packet_sha256":row.get("sha256"),
             "packet_status":row.get("status","pending"),"arms":mapped,"original_comment_ids":native}
    data["key"][case_id]=private
    if not public:return
    packet=(packet_folder/row["packet"]).resolve()
    if not packet.is_relative_to(packet_folder.resolve()):raise ValueError("Invalid packet location")
    raw=checked(packet,row["sha256"])
    if len(raw)!=row["bytes"]:raise ValueError("Packet byte length changed")
    comments=sorted(public.values(),key=lambda c:c["id"])
    sec,proof=november_sources(pr,row) if old is not None else live_sources(pr,row,comments,raw)
    patch=raw.decode()
    lines=evidence.line_index(patch,{"sections":sec})
    # Expose code lines with revision/path/line so the human can cite by clicking.
    index={p:{} for p in sorted(lines)}
    for p,records in lines.items():
        for category,rev,num,s in records:
            key=f"{rev}:{num}"
            if key in index[p] and index[p][key]!=s:
                raise ValueError(f"Evidence line mismatch at {pr} {p} {key}")
            index[p][key]=s
    private["source_provenance"]=proof
    private["packet_path"]=str(packet.relative_to(FIELD))
    data["cases"][case_id]={"id":case_id,"comments":comments,"diff":patch,"lines":index,
        "clipped":bool(row.get("clipped")),"binary_files":row.get("binary_files",0),
        "excerpts":bool(sec),"source_fingerprint":digest([row["sha256"],index])}


def gather():
    data={"key":{},"cases":{}}
    sr=NOV/"replay"
    ass=read(sr/"assignment.json")
    ledger=read(SHARED/"ledger.json")["entries"].values()
    for wave,plan in score_replay.load_waves(sr,ass):
        folder=(sr/wave["plan"]).parent
        mfile=sr/wave["manifest"];rm=read(mfile)["rows"]
        items=[e for e in ledger if e["cohort"]==plan["cohort"]]
        roster,_=score_replay.receipt_key(SHARED,plan,items)
        old=read(folder/"audit"/"organizer.json")["roster"]
        for pr in wave["prs"]:
            if old[pr]!=roster[pr]:raise ValueError("November receipt join differs from original organizer")
            files={e["arm"]:SHARED/e["record"] for e in items if e["pr"]==pr and e.get("record")}
            collect_case(data,"november",pr,rm[pr],mfile.parent,{"gpt-6-luna":files},old=old[pr])
    pins,strata=coordinate.cohort(coordinate.enroll.check_lock())
    for pin in pins:
        pr=pin["id"]; cohort="live_"+strata[pr]+("_prior" if pin["known_prior_exposure"] else "")
        manifest=coordinate.manifest_for(pin,strata[pr],False)
        row=read(manifest)["rows"][pr] if manifest else dict(pin,status="pending")
        files={m:{a:coordinate.cell_path(pr,m,a) for a in ARMS} for m in (coordinate.LUNA,coordinate.SONNET)}
        collect_case(data,cohort,pr,row,manifest.parent if manifest else None,files)
    return data


def read_packet(path):
    raw=path.read_text()
    match=re.search(r'<script type="application/json" id="packet">(.*?)</script>',raw,re.S)
    if not match:raise ValueError("Missing embedded blind packet")
    return json.loads(match[1])


def retain_previous(cases, previous):
    for k,old in previous["cases"].items():
        if k not in cases:raise ValueError("A previously rated PR left the delivery snapshot. Previous packet was preserved.")
        new=cases[k]
        if old["diff"]!=new["diff"]:raise ValueError("Previously blind-reviewed patch changed.")
        latest={c["id"]:c for c in new["comments"]}
        if any(latest.get(c["id"])!=c for c in old["comments"]):
            raise ValueError("A previous comment disappeared or changed; preserve the separate audit version.")
        for path,lines in old["lines"].items():
            dest=new["lines"].setdefault(path,{})
            for loc,src in lines.items():
                if dest.setdefault(loc,src)!=src:raise ValueError("Changed pinned source across packet releases")
        new["excerpts"] = new["excerpts"] or old["excerpts"]
        new["source_fingerprint"]=digest([sha(new["diff"].encode()),new["lines"]])


def build(out):
    out=Path(out)
    data=gather()
    if (out/"Rater-A.html").is_file():retain_previous(data["cases"],read_packet(out/"Rater-A.html"))
    inventory={k:{'source':c['source_fingerprint'],'comments':[x['id'] for x in c['comments']]}
               for k,c in data['cases'].items()}
    version=digest(inventory)
    blind={"schema":SCHEMA,"version":version,"cases":data["cases"]}
    key={"schema":SCHEMA,"version":version,"cases":data["key"],"inventory":inventory}
    stats={}
    for c in key["cases"].values():
        row=stats.setdefault(c["cohort"],Counter())
        ids={i for model in c["arms"].values() for cell in model.values() for i in cell["items"]}
        row.update(prs=1,commented_prs=int(bool(ids)),unique_comments=len(ids),raw_comments=sum(len(a["items"]) for m in c["arms"].values() for a in m.values()))
        for model in c["arms"].values():
            for cell in model.values():row["cells_"+cell["status"]]+=1
    key["counts"]=stats
    template=(HERE/"rater-template.html").read_text()
    embed=enc(blind).decode().replace("&","\\u0026").replace("<","\\u003c").replace(">","\\u003e")
    html=template.replace("__PAYLOAD__",embed).encode()
    # Each immutable version remains available for checking exports and source fragments.
    # The summary and latest form may advance without writing into any rater export.
    study=digest([version,key["cases"],sha(html)])[:24]
    archive=out/"versions"/study
    for path,raw in ((archive/"organizer.json",as_json(key)),(archive/"Rater-A.html",html)):
        if path.exists() and path.read_bytes()!=raw:raise ValueError("Existing immutable packet would change")
        publish(path,raw)
    publish(out/"organizer.json",as_json(key));publish(out/"Rater-A.html",html)
    print(json.dumps({"counts":stats,"commented_prs":len(inventory),"unique_comments":sum(len(i["comments"]) for i in inventory.values()),
                      "version":version,"archive":str(archive)},indent=2))
    return key


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,default=HERE)
    build(p.parse_args().out)

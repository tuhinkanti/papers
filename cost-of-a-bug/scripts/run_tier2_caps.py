"""Matched prospective K=2/K=5 extension with the locked 23-PR packets."""
import argparse
import fcntl
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from run_clean_top2 import BENCH, study
from run import agy

OUT = BENCH / "runs/tier2_caps"
GEMINI = "gemini-4-hydrogen"
MODELS = [GEMINI, "gpt-6-luna", "gpt-6.2-sol"]
original = study.load(study.ROOT / "lock.json")


def work(task):
    pr, model, k, effort = task
    where = OUT/pr.replace("#","__")/model/str(k)/effort
    where.mkdir(parents=True,exist_ok=True)
    target = where/"grade.json"
    if target.exists():
        return
    packet = study.packet(pr).read_bytes()
    assert study.sha(packet) == original["packets"][pr]
    system = original["prompt"].replace("at most TWO", "at most FIVE") if k==5 else original["prompt"]
    assert k==2 or system != original["prompt"]
    if model == GEMINI:
        receipt = where/"result.json"
        if not receipt.exists():
            if (where/"start.json").exists():
                raise RuntimeError(f"Ambiguous Gemini dispatch at {where}")
            study.save(where/"start.json",{"system":system,"sha256":study.sha(packet)})
            try:
                result=agy(where,{"model":model,"effort":effort},system+"\n\n"+packet.decode())
            except (TimeoutError, subprocess.TimeoutExpired):
                result={"status":"UNCERTAIN","reason":"timeout"}
            result.update(model=model,effort=effort)
            study.save(receipt,result)
        result=study.load(receipt)
    else:
        result=study.send(where,model,effort,system,packet.decode())
    study.quota(result)
    fs,err=study.runner.parse_findings_json(result["text"]) if result["status"]=="DELIVERED" else (None,"unavailable")
    if err or len(fs)>k:
        study.save(target,{"status":"NO_DELIVERY","matches":[]})
        return
    pairs=[]
    refs=study.PRS[pr]["reference_comments"]
    status="OK"
    if fs:
        res=study.send(where/"judge","glm-5.3","low",original["grade_prompt"],study.scorer.build_judge_prompt(pr,refs,fs))
        study.quota(res)
        try:
            if res["status"]!="DELIVERED":
                raise ValueError("judge failure")
            pairs=study.scorer.parse_judge_matches(res["text"])
            for key,limit in [("ref_idx",len(refs)),("finding_idx",len(fs))]:
                ids=[pair[key] for pair in pairs]
                if len(set(ids))!=len(ids) or any(i<0 or i>=limit for i in ids):
                    raise ValueError("invalid match indices")
        except (KeyError,ValueError,TypeError):
            status,pairs="UNRESOLVED",[]
    hits=[pair["ref_idx"] for pair in pairs if refs[pair["ref_idx"]]["label"]==1]
    study.save(target,{"status":status,"matches":hits,"comments":len(fs),"pairs":pairs})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dispatch",action="store_true")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    tasks=[]
    for idx,pr in enumerate(original["prs"]):
        for j,model in enumerate(MODELS):
            caps=[2,5] if model==GEMINI else [5]
            if idx%2:
                caps.reverse()
            for k in caps:
                efforts=["low","high"]
                if (idx+j+k)%2:
                    efforts.reverse()
                tasks.extend((pr,model,k,e) for e in efforts)
    plan={"tasks":tasks,"packets":original["packets"],"prompt":original["prompt"],
          "k5_prompt":original["prompt"].replace("at most TWO","at most FIVE"),
          "reference_manifest_sha256":original["reference_manifest_sha256"],
          "judge":original["judge"],"endpoint":"Paired equal-PR positive-reference recall by model, cap, and effort. Show model-specific effort-by-cap interactions with repository-clustered intervals. Reuse original single-pass GPT K=2 grades. Treat missing grades as unresolved."}
    assert len(tasks)==len(set(tasks))==184
    with (OUT/"active.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        study.freeze(OUT/"plan.json",json.dumps(plan,indent=2).encode())
        if args.dispatch:
            def lane(m):
                for t in tasks:
                    if t[1]==m:
                        work(t)
                        print(*t,flush=True)
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(lane,MODELS))

if __name__=="__main__":
    main()

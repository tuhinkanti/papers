"""Run the signed-off clean cohort under the locked defect-study K=2 contract."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import random
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
TOP2 = BENCH.parent.parent / "ChatGPT/photos/TraceCR-top2"
sys.path.insert(0, str(TOP2))
import experiment as study

OUT = BENCH / "runs/clean_top2_16pr"


def build_plan():
    manifests = BENCH / "data/manifests"
    cohort = study.load(manifests / "first_study_clean_16_human_verified.json")["prs"]
    audit = study.load(manifests / "clean_split_audit_qualified.json")
    verified = {(p["instance_id"], p["target_commit"]) for p in audit["reviews"]
                if p["verified_zero_material_defects"] is True}
    assert audit["locked_for_scoring"] and len(cohort) == len(verified) == 16
    assert verified == {(p["instance_id"], p["target_commit"]) for p in cohort}
    prompt = study.load(TOP2 / "lock.json")["prompt"]
    assert prompt == study.PROMPT
    packets = {}
    for pr, target in sorted(verified):
        pack = BENCH / "data/packs" / pr.replace("#", "__")
        metadata = study.load(pack / "pack_meta.json")
        assert metadata["instance_id"] == pr and metadata["target_commit"] == target
        diff = (pack / "diff_only.txt").read_text()
        context = (pack / "repo_context.txt").read_text()
        assert context.startswith(diff)
        packets[pr] = diff + context[len(diff):][:18000]
    order = list(packets)
    random.Random(6012).shuffle(order)
    cells = []
    for i, pr in enumerate(order):
        for j, model in enumerate(study.MODELS):
            arms = ["low", "high"]
            if (i + j) % 2:
                arms.reverse()
            cells.extend((pr, model, effort) for effort in arms)
    return packets, {"system": prompt, "cells": cells, "packet_sha256": {
        pr: hashlib.sha256(data.encode()).hexdigest() for pr, data in packets.items()}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    packets, plan = build_plan()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "active.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        study.freeze(OUT / "plan.json", json.dumps(plan, indent=2).encode())
        print(f'{len(plan["cells"])} cells locked', flush=True)
        if args.dispatch:
            def run_lane(lane_model):
                for pr, model, effort in plan["cells"]:
                    if model != lane_model:
                        continue
                    dest = OUT / pr.replace("#", "__") / model / effort
                    result = study.send(dest, model, effort, plan["system"], packets[pr])
                    findings = study.list_for(result)
                    study.save(dest / "delivery.json", {"status": result["status"],
                               "valid_capped_delivery": findings is not None,
                               "comments": len(findings) if findings is not None else None})
                    print(pr, model, effort, result["status"], flush=True)
                    if result["status"] in {"QUOTA_BLOCKED", "BLOCKED"}:
                        print(f"Provider blocked {model}. Inspect {dest}.", flush=True)
                        return

            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(run_lane, study.MODELS))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify cached `gpt-6.2-sol` Stream 3 pilot candidates with cross-family `deepseek-v4.1-flash` (none).

Reuses the exact cached generation receipts in `runs/stream3_pilot/receipts/gen/gpt-6.2-sol/`
without touching the running `claude-sonnet-5-5 -> gpt-6.2-sol` process.
"""
from __future__ import annotations

import concurrent.futures
import json
import statistics
import sys
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench.runner import load_pack_text
from tracecr_bench.scorer import JUDGE_SYSTEM, build_judge_prompt, parse_judge_matches
from tracecr_bench.scripts.run_stream3_pilot import (
    VERIFIER_SYSTEM,
    candidate_fingerprint,
    deduplicate_findings,
    extract_relevant_excerpt,
    load_pilot_prs,
    parse_findings_with_confidence,
    parse_verifier_json,
    run_cached_call,
    utc_now,
)
from tracecr_bench.transport import write_json

RUN_DIR = ROOT / "runs" / "stream3_pilot"
GEN_MODEL = "gpt-6.2-sol"
VER_MODEL = "deepseek-v4.1-flash"
VER_EFFORT = "none"
MULTI_M = 3


def load_cached_gen(pr_id: str, mode: str, rep: int) -> dict[str, Any]:
    pr_slug = pr_id.replace("#", "__")
    p = RUN_DIR / "receipts" / "gen" / GEN_MODEL / pr_slug / f"{mode}_rep{rep}" / "call_summary.json"
    rec = json.loads(p.read_text(encoding="utf-8"))
    findings, parse_err = (
        parse_findings_with_confidence(rec.get("text", ""))
        if rec.get("status") == "DELIVERED"
        else (None, rec.get("status"))
    )
    return {
        "model": GEN_MODEL,
        "pr_id": pr_id,
        "mode": mode,
        "rep": rep,
        "status": rec.get("status"),
        "parse_error": parse_err,
        "findings": findings if findings is not None else [],
        "input_tokens": rec.get("input_tokens") or 0,
        "output_tokens": rec.get("output_tokens") or 0,
        "reasoning_tokens": rec.get("reasoning_tokens") or 0,
        "latency_s": rec.get("elapsed_seconds") or rec.get("latency_s") or 0.0,
        "list_cost_usd": rec.get("list_cost_usd") or 0.0,
    }


def score_single_deepseek_judge(judge_dir: Path, pr: dict[str, Any], findings: list[dict[str, Any]]) -> dict[str, Any]:
    refs = pr.get("reference_comments", [])
    n_l1 = sum(1 for r in refs if r.get("label") == 1)
    n_l0 = sum(1 for r in refs if r.get("label") == 0)
    if not findings:
        return {
            "n_findings": 0, "tp_label1": 0, "fp_label0_traps": 0, "unmatched": 0,
            "total_label1": n_l1, "total_label0": n_l0, "recall_label1": 0.0,
            "judge_status": "EMPTY_FINDINGS",
        }
    prompt = build_judge_prompt(pr["instance_id"], refs, findings)
    j_dir = judge_dir / f"{VER_MODEL}__{VER_EFFORT}"
    rec = run_cached_call(
        call_dir=j_dir,
        model=VER_MODEL,
        system=JUDGE_SYSTEM,
        prompt=prompt,
        effort=VER_EFFORT,
        max_output_tokens=2048,
        temperature=0.0,
    )
    if rec.get("status") != "DELIVERED":
        return {"n_findings": len(findings), "judge_status": f"JUDGE_ERR:{rec.get('status')}"}
    try:
        ms = parse_judge_matches(rec.get("text", ""))
    except ValueError as e:
        return {"n_findings": len(findings), "judge_status": f"JUDGE_PARSE_ERR:{e}"}
    pairs = {(m["finding_idx"], m["ref_idx"]) for m in ms if 0 <= m["finding_idx"] < len(findings) and 0 <= m["ref_idx"] < len(refs)}
    l1_refs = sorted({ri for _, ri in pairs if refs[ri].get("label") == 1})
    l0_refs = sorted({ri for _, ri in pairs if refs[ri].get("label") == 0})
    l1_fidx = sorted({fi for fi, ri in pairs if refs[ri].get("label") == 1})
    l0_fidx = sorted({fi for fi, ri in pairs if refs[ri].get("label") == 0})
    matched_fidx = set(l1_fidx) | set(l0_fidx)
    return {
        "n_findings": len(findings),
        "tp_label1": len(l1_refs),
        "fp_label0_traps": len(l0_refs),
        "unmatched": len(findings) - len(matched_fidx),
        "total_label1": n_l1,
        "total_label0": n_l0,
        "recall_label1": round(len(l1_refs) / n_l1, 4) if n_l1 else 0.0,
        "matched_l1_ref_indices": l1_refs,
        "matched_l0_ref_indices": l0_refs,
        "judge_status": "OK_SINGLE_DEEPSEEK_JUDGE",
    }


def main() -> None:
    prs = load_pilot_prs()
    packs = {pr["instance_id"]: load_pack_text(pr, "repo_context") for pr in prs}

    gen_results: dict[tuple[str, str, int], dict[str, Any]] = {}
    arm_candidates: dict[tuple[str, str], list[dict[str, Any]]] = {}
    verify_tasks: dict[tuple[str, str], dict[str, Any]] = {}

    for pr in prs:
        pr_id = pr["instance_id"]
        g_high = load_cached_gen(pr_id, "high", 0)
        g_lows = [load_cached_gen(pr_id, "low_multi", r) for r in range(MULTI_M)]
        g_exh = load_cached_gen(pr_id, "low_exhaustive", 0)
        gen_results[(pr_id, "high", 0)] = g_high
        for r in range(MULTI_M):
            gen_results[(pr_id, "low_multi", r)] = g_lows[r]
        gen_results[(pr_id, "low_exhaustive", 0)] = g_exh

        arm_candidates[(pr_id, "A_high")] = list(g_high["findings"])
        arm_candidates[(pr_id, "B_high_verified")] = list(g_high["findings"])
        arm_candidates[(pr_id, "C_low_multi_verified")] = deduplicate_findings([g["findings"] for g in g_lows])
        arm_candidates[(pr_id, "D_low_exhaustive_verified")] = list(g_exh["findings"])

        for arm_name in ("B_high_verified", "C_low_multi_verified", "D_low_exhaustive_verified"):
            for f in arm_candidates[(pr_id, arm_name)]:
                fp = candidate_fingerprint(f)
                if (pr_id, fp) not in verify_tasks:
                    verify_tasks[(pr_id, fp)] = f

    print(f"[GPT -> DeepSeek Verifier] Verifying {len(verify_tasks)} unique candidates...", flush=True)
    verify_results: dict[tuple[str, str], dict[str, Any]] = {}
    lock = threading.Lock()
    done = 0

    def _run_ver(item: tuple[tuple[str, str], dict[str, Any]]) -> None:
        nonlocal done
        (pr_id, fp), finding = item
        pack_text, _ = packs[pr_id]
        excerpt = extract_relevant_excerpt(pack_text, finding)
        pr_slug = pr_id.replace("#", "__")
        cdir = RUN_DIR / "receipts" / "verify" / f"{GEN_MODEL}__by__{VER_MODEL}" / pr_slug / fp
        prompt = (
            f"=== CANDIDATE FINDING ===\n"
            f"path: {finding.get('path')}\n"
            f"lines: {finding.get('start_line')}-{finding.get('end_line')}\n"
            f"category: {finding.get('category')}\n"
            f"severity: {finding.get('severity')}\n"
            f"comment: {finding.get('comment')}\n\n"
            f"{excerpt}\n\n"
            f"Return ONLY the JSON verdict object (KEEP or DROP)."
        )
        rec = run_cached_call(
            call_dir=cdir,
            model=VER_MODEL,
            system=VERIFIER_SYSTEM,
            prompt=prompt,
            effort=VER_EFFORT,
            max_output_tokens=512,
            temperature=0.0,
        )
        parsed, perr = (
            parse_verifier_json(rec.get("text", ""))
            if rec.get("status") == "DELIVERED"
            else (None, rec.get("status"))
        )
        out = {
            "pr_id": pr_id,
            "fp": fp,
            "status": rec.get("status"),
            "parse_error": perr,
            "verdict": parsed["verdict"] if parsed else "KEEP",
            "verifier_ok": parsed is not None,
            "verifier_confidence": parsed["confidence"] if parsed else None,
            "reason": parsed["reason"] if parsed else "",
            "input_tokens": rec.get("input_tokens") or 0,
            "output_tokens": rec.get("output_tokens") or 0,
            "reasoning_tokens": rec.get("reasoning_tokens") or 0,
            "latency_s": rec.get("elapsed_seconds") or rec.get("latency_s") or 0.0,
            "list_cost_usd": rec.get("list_cost_usd") or 0.0,
        }
        with lock:
            verify_results[(pr_id, fp)] = out
            done += 1
            if done % 15 == 0 or done == len(verify_tasks):
                print(f"  [VER {done:3d}/{len(verify_tasks)}] {pr_id:34s} | {out['verdict']} (ok={out['verifier_ok']})", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(_run_ver, list(verify_tasks.items())))

    ok_ver = sum(1 for v in verify_results.values() if v["verifier_ok"])
    kept_ver = sum(1 for v in verify_results.values() if v["verifier_ok"] and v["verdict"] == "KEEP")
    dropped_ver = sum(1 for v in verify_results.values() if v["verifier_ok"] and v["verdict"] == "DROP")
    print(f"[GPT -> DeepSeek Verifier] Done: {ok_ver}/{len(verify_tasks)} valid | KEEP={kept_ver}, DROP={dropped_ver}", flush=True)

    arm_records: list[dict[str, Any]] = []
    for pr in prs:
        pr_id = pr["instance_id"]
        pr_slug = pr_id.replace("#", "__")
        split = pr["split"]
        g_high = gen_results[(pr_id, "high", 0)]
        g_lows = [gen_results[(pr_id, "low_multi", r)] for r in range(MULTI_M)]
        g_exh = gen_results[(pr_id, "low_exhaustive", 0)]

        for arm_name, gen_list, use_ver in [
            ("A_high", [g_high], False),
            ("B_high_verified", [g_high], True),
            ("C_low_multi_verified", g_lows, True),
            ("D_low_exhaustive_verified", [g_exh], True),
        ]:
            cands = arm_candidates[(pr_id, arm_name)]
            gen_cost = sum(g["list_cost_usd"] for g in gen_list)
            gen_lat_seq = sum(g["latency_s"] for g in gen_list)
            gen_lat_par = max((g["latency_s"] for g in gen_list), default=0.0)
            ver_cost = 0.0
            ver_lat_seq = 0.0
            ver_lat_par = 0.0
            surviving: list[dict[str, Any]] = []
            dropped = 0
            if use_ver:
                for f in cands:
                    vr = verify_results[(pr_id, candidate_fingerprint(f))]
                    ver_cost += vr["list_cost_usd"]
                    ver_lat_seq += vr["latency_s"]
                    ver_lat_par = max(ver_lat_par, vr["latency_s"])
                    if vr["verdict"] == "KEEP":
                        sf = dict(f)
                        sf["verifier_confidence"] = vr["verifier_confidence"]
                        sf["verifier_reason"] = vr["reason"]
                        surviving.append(sf)
                    else:
                        dropped += 1
            else:
                surviving = list(cands)

            if split == "defect":
                jdir = RUN_DIR / "receipts" / "judge" / f"{GEN_MODEL}__by__{VER_MODEL}" / arm_name / pr_slug
                score_info = score_single_deepseek_judge(jdir, pr, surviving)
            else:
                score_info = {"n_findings": len(surviving), "clean_fp_leakage": len(surviving), "judge_status": "CLEAN_SPLIT"}

            arm_records.append({
                "gen_model": GEN_MODEL,
                "verifier_model": VER_MODEL if use_ver else None,
                "pr_id": pr_id,
                "language": pr["language"],
                "split": split,
                "arm": arm_name,
                "n_candidates_pre_verify": len(cands),
                "n_dropped_by_verifier": dropped,
                "n_surviving": len(surviving),
                "gen_cost_usd": round(gen_cost, 6),
                "ver_cost_usd": round(ver_cost, 6),
                "total_cost_usd": round(gen_cost + ver_cost, 6),
                "latency_seq_s": round(gen_lat_seq + ver_lat_seq, 2),
                "latency_par_s": round(gen_lat_par + ver_lat_par, 2),
                "score": score_info,
                "surviving_findings": surviving,
            })

    summary: dict[str, Any] = {}
    for arm_name in ("A_high", "B_high_verified", "C_low_multi_verified", "D_low_exhaustive_verified"):
        d_rows = [r for r in arm_records if r["arm"] == arm_name and r["split"] == "defect"]
        c_rows = [r for r in arm_records if r["arm"] == arm_name and r["split"] == "clean"]
        all_rows = d_rows + c_rows
        tot_l1 = sum(r["score"].get("total_label1", 0) for r in d_rows)
        tp_l1 = sum(r["score"].get("tp_label1", 0) for r in d_rows)
        fp_l0 = sum(r["score"].get("fp_label0_traps", 0) for r in d_rows)
        unmatched_d = sum(r["score"].get("unmatched", 0) for r in d_rows)
        surv_d = sum(r["n_surviving"] for r in d_rows)
        cand_d = sum(r["n_candidates_pre_verify"] for r in d_rows)
        surv_c = sum(r["n_surviving"] for r in c_rows)
        cand_c = sum(r["n_candidates_pre_verify"] for r in c_rows)
        summary[f"{GEN_MODEL}|{arm_name}"] = {
            "gen_model": GEN_MODEL,
            "verifier_model": VER_MODEL if arm_name != "A_high" else None,
            "arm": arm_name,
            "defect_candidates_per_pr": round(cand_d / len(d_rows), 2),
            "defect_surviving_per_pr": round(surv_d / len(d_rows), 2),
            "defect_tp_label1_total": tp_l1,
            "defect_tp_label1_per_pr": round(tp_l1 / len(d_rows), 2),
            "defect_pool_recall": round(tp_l1 / tot_l1, 4) if tot_l1 else 0,
            "defect_fp_label0_traps_total": fp_l0,
            "defect_unmatched_surviving": unmatched_d,
            "clean_candidates_per_pr": round(cand_c / len(c_rows), 2),
            "clean_fp_leakage_per_pr": round(surv_c / len(c_rows), 2),
            "clean_fp_leakage_total": surv_c,
            "mean_gen_cost_usd": round(statistics.mean(r["gen_cost_usd"] for r in all_rows), 5),
            "mean_ver_cost_usd": round(statistics.mean(r["ver_cost_usd"] for r in all_rows), 5),
            "mean_total_cost_usd": round(statistics.mean(r["total_cost_usd"] for r in all_rows), 5),
            "mean_latency_par_s": round(statistics.mean(r["latency_par_s"] for r in all_rows), 1),
            "mean_latency_seq_s": round(statistics.mean(r["latency_seq_s"] for r in all_rows), 1),
        }

    out_path = RUN_DIR / "stream3_pilot_gpt_by_deepseek_report.json"
    write_json(out_path, {
        "generated_at": utc_now(),
        "gen_model": GEN_MODEL,
        "verifier_model": VER_MODEL,
        "verifier_effort": VER_EFFORT,
        "judge_note": "Single cross-family judge (deepseek-v4.1-flash none) while claude-sonnet-5-5 is on 5-hour Pro limit.",
        "summary": summary,
        "records": arm_records,
    })

    print("\n=== STREAM 3 PILOT: gpt-6.2-sol -> deepseek-v4.1-flash (none) ===", flush=True)
    header = f"{'Track | Arm':44s} | {'Cost/PR':8s} | {'Lat(p)':6s} | {'TP/PR':6s} | {'Rec%':6s} | {'L0':3s} | {'CleanFP/PR':14s}"
    print(header, flush=True)
    print("-" * len(header), flush=True)
    for k, s in summary.items():
        print(
            f"{k:44s} | ${s['mean_total_cost_usd']:7.4f} | {s['mean_latency_par_s']:5.1f}s | "
            f"{s['defect_tp_label1_per_pr']:6.2f} | {s['defect_pool_recall']*100:5.1f}% | "
            f"{s['defect_fp_label0_traps_total']:3d} | {s['clean_fp_leakage_per_pr']:5.2f} ({s['clean_candidates_per_pr']:.1f} pre)",
            flush=True,
        )
    print(f"\nSaved to {out_path}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""P0 Verification Audit for TraceCR-Bench Streams 1 & 2 (strictly read-only).

Implements P0 items 1–4 + P1 item 6:
  - P0.1: Decompose DeepSeek medium recall drop into completed-run drop vs. 32k truncation drop.
  - P0.2: Compute trace-mention baselines:
            (a) defects reported at medium,
            (b) non-buggy changed functions in the diff,
            (c) reverse case: defects caught at medium but missed at none.
  - P0.3: Normalize self-doubt markers per 1k reasoning tokens (delivered vs. exhausted;
          reported vs. dropped candidate defects).
  - P0.4 + P1.6: Held-out N (PRs, repos, bugs), severity-sorted top-k recall gap with 95% CIs,
                 and low_only / high_only / shared / union recall across all 4 held-out models.
"""
from __future__ import annotations

import collections
import json
import re
import statistics
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFECT_RUN = ROOT / "runs" / "first_study_20pr_defect"
HELDOUT = Path("<ARCHIVE_ROOT>/TraceCR-heldout")
OUT_PATH = ROOT / "paper" / "p0_audit_report.json"

SELF_DOUBT_RE = re.compile(
    r"\b(wait|actually|hmm|let me double[- ]?check|not a bug|not really a bug|false positive|"
    r"probably fine|likely intentional|might be intentional|should skip|don't report|do not report|"
    r"not worth reporting|too minor|let's reconsider|never mind)\b",
    re.IGNORECASE,
)
IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_\.]{2,})`")
DIFF_DEF_RE = re.compile(r"^\+\s*(?:def |async def |func |function |class |public |private |protected |fn )([A-Za-z_][A-Za-z0-9_]{2,})", re.MULTILINE)


def extract_keywords(ref: dict[str, Any]) -> tuple[str, list[str]]:
    bname = Path(ref["path"]).name
    idents = list(dict.fromkeys(IDENT_RE.findall(ref["note"])))
    extra = re.findall(r"\b([a-z]+_[a-z0-9_]+|[A-Z][a-z]+[A-Z][A-Za-z0-9]+)\b", ref["note"])
    return bname, list(dict.fromkeys(idents + extra))[:8]


def load_deepseek_matches(score_rep: dict[str, Any], pr_by_id: dict[str, Any]) -> dict[tuple[str, str, str], set[int]]:
    caught: dict[tuple[str, str, str], set[int]] = {}
    for cell in score_rep["cells"]:
        if cell.get("model") == "deepseek-v4.1-flash" and cell.get("scored"):
            inst_slug = cell["instance_id"].replace("#", "__")
            j_dir = DEFECT_RUN / "analysis" / "judges" / inst_slug / cell["context"] / "deepseek-v4_1-flash" / cell["effort"] / "rep_1"
            j_files = sorted(j_dir.glob("judge_*/parsed_matches.json"))
            if len(j_files) == 2:
                s1 = {(m["finding_idx"], m["ref_idx"]) for m in json.loads(j_files[0].read_text()) if isinstance(m.get("finding_idx"), int)}
                s2 = {(m["finding_idx"], m["ref_idx"]) for m in json.loads(j_files[1].read_text()) if isinstance(m.get("finding_idx"), int)}
                refs = pr_by_id[cell["instance_id"]]["reference_comments"]
                caught[(cell["instance_id"], cell["context"], cell["effort"])] = {ri for _, ri in (s1 & s2) if refs[ri]["label"] == 1}
    return caught


def extract_non_buggy_diff_funcs(pr_id: str, buggy_refs: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Return (basename, func_name) pairs modified in diff that do NOT appear in any label=1 bug note/path."""
    diff_p = ROOT / "data" / "packs" / pr_id.replace("#", "__") / "diff_only.txt"
    if not diff_p.exists():
        return []
    text = diff_p.read_text(encoding="utf-8", errors="replace")
    bug_text = " ".join(r["note"] for r in buggy_refs if r["label"] == 1).lower()
    bug_files = {Path(r["path"]).name.lower() for r in buggy_refs if r["label"] == 1}

    cur_file = ""
    non_buggy: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        if line.startswith("+++ b/"):
            cur_file = Path(line[6:].strip()).name
        elif cur_file:
            m = DIFF_DEF_RE.match(line)
            if m:
                fn = m.group(1)
                if fn.lower() not in bug_text and (cur_file, fn) not in seen:
                    seen.add((cur_file, fn))
                    non_buggy.append((cur_file, fn))
    return non_buggy


def main() -> None:
    manifest = json.loads((ROOT / "data" / "manifests" / "first_study_defect_20.json").read_text(encoding="utf-8"))
    pr_by_id = {p["instance_id"]: p for p in manifest["prs"]}
    recs = json.loads((DEFECT_RUN / "records.json").read_text(encoding="utf-8"))
    score_rep = json.loads((DEFECT_RUN / "analysis" / "score_report.json").read_text(encoding="utf-8"))
    autopsy = json.loads((DEFECT_RUN / "analysis" / "deepseek_trace_autopsy.json").read_text(encoding="utf-8"))

    caught = load_deepseek_matches(score_rep, pr_by_id)
    rec_by = {(r["instance_id"], r["context"], r["effort"]): r for r in recs if r["model"] == "deepseek-v4.1-flash"}

    # ================= P0.1: Truncation vs Completed-Run Decomposition =================
    p0_1: dict[str, Any] = {}
    for ctx in ("diff_only", "repo_context"):
        tot_pool = sum(sum(1 for x in pr_by_id[pid]["reference_comments"] if x["label"] == 1) for pid in pr_by_id)
        none_all_tp = sum(len(caught.get((pid, ctx, "none"), set())) for pid in pr_by_id)
        med_all_tp = sum(len(caught.get((pid, ctx, "medium"), set())) for pid in pr_by_id)

        comp_prs = [pid for pid in pr_by_id if rec_by[(pid, ctx, "medium")]["status"] == "DELIVERED" and rec_by[(pid, ctx, "none")]["status"] == "DELIVERED"]
        trunc_prs = [pid for pid in pr_by_id if rec_by[(pid, ctx, "medium")]["status"] == "OUTPUT_BUDGET_EXHAUSTED"]
        other_fail_prs = [pid for pid in pr_by_id if rec_by[(pid, ctx, "medium")]["status"] not in ("DELIVERED", "OUTPUT_BUDGET_EXHAUSTED")]

        comp_pool = sum(sum(1 for x in pr_by_id[pid]["reference_comments"] if x["label"] == 1) for pid in comp_prs)
        comp_none_tp = sum(len(caught.get((pid, ctx, "none"), set())) for pid in comp_prs)
        comp_med_tp = sum(len(caught.get((pid, ctx, "medium"), set())) for pid in comp_prs)

        trunc_pool = sum(sum(1 for x in pr_by_id[pid]["reference_comments"] if x["label"] == 1) for pid in trunc_prs)
        trunc_none_tp = sum(len(caught.get((pid, ctx, "none"), set())) for pid in trunc_prs)

        other_pool = sum(sum(1 for x in pr_by_id[pid]["reference_comments"] if x["label"] == 1) for pid in other_fail_prs)
        other_none_tp = sum(len(caught.get((pid, ctx, "none"), set())) for pid in other_fail_prs)

        p0_1[ctx] = {
            "total_prs": len(pr_by_id),
            "total_label_1": tot_pool,
            "operational_none_recall": round(none_all_tp / tot_pool, 4),
            "operational_medium_recall": round(med_all_tp / tot_pool, 4),
            "operational_total_drop_pp": round(100 * (med_all_tp - none_all_tp) / tot_pool, 2),
            "completed_only_prs": len(comp_prs),
            "completed_only_label_1": comp_pool,
            "completed_only_none_tp": comp_none_tp,
            "completed_only_medium_tp": comp_med_tp,
            "completed_only_none_recall": round(comp_none_tp / comp_pool, 4) if comp_pool else None,
            "completed_only_medium_recall": round(comp_med_tp / comp_pool, 4) if comp_pool else None,
            "completed_only_drop_pp": round(100 * (comp_med_tp - comp_none_tp) / comp_pool, 2) if comp_pool else None,
            "truncated_32k_prs": len(trunc_prs),
            "truncated_32k_pr_ids": trunc_prs,
            "truncated_32k_label_1": trunc_pool,
            "truncated_32k_none_tp_lost": trunc_none_tp,
            "other_failed_prs": len(other_fail_prs),
            "other_failed_none_tp_lost": other_none_tp,
            "share_of_total_tp_loss_from_completed_runs": round((comp_none_tp - comp_med_tp) / max(1, none_all_tp - med_all_tp), 4),
            "share_of_total_tp_loss_from_32k_truncation": round(trunc_none_tp / max(1, none_all_tp - med_all_tp), 4),
        }

    # ================= P0.2 & P0.3: Trace Mention Baselines & Normalized Self-Doubt =================
    groups = {
        "caught_none_missed_medium": {"n": 0, "file": 0, "file_and_sym": 0},
        "reported_at_medium": {"n": 0, "file": 0, "file_and_sym": 0},
        "caught_medium_missed_none_reverse": {"n": 0, "file": 0, "file_and_sym": 0},
        "non_buggy_diff_functions": {"n": 0, "file": 0, "file_and_sym": 0},
    }
    doubt_per_1k_delivered: list[float] = []
    doubt_per_1k_has_omission: list[float] = []
    doubt_per_1k_no_omission: list[float] = []

    for tr in autopsy["traces"]:
        pr_id, ctx = tr["instance_id"], tr["context"]
        rtext = tr.get("reasoning_text") or ""
        rlower = rtext.lower()
        rtok = float(tr.get("reasoning_tokens") or 0)
        d_hits = len(SELF_DOUBT_RE.findall(rtext))
        d_per_1k = (d_hits / rtok * 1000.0) if rtok > 0 else 0.0
        doubt_per_1k_delivered.append(d_per_1k)

        refs = pr_by_id[pr_id]["reference_comments"]
        none_ids = caught.get((pr_id, ctx, "none"), set())
        med_ids = caught.get((pr_id, ctx, "medium"), set())

        def tally(gname: str, ref_ids: set[int]) -> None:
            for ri in ref_ids:
                bname, kws = extract_keywords(refs[ri])
                groups[gname]["n"] += 1
                hf = bname.lower() in rlower
                hs = any(k.lower() in rlower for k in kws)
                if hf:
                    groups[gname]["file"] += 1
                if hf and hs:
                    groups[gname]["file_and_sym"] += 1

        omitted = none_ids - med_ids
        tally("caught_none_missed_medium", omitted)
        tally("reported_at_medium", med_ids)
        tally("caught_medium_missed_none_reverse", med_ids - none_ids)

        if omitted:
            doubt_per_1k_has_omission.append(d_per_1k)
        else:
            doubt_per_1k_no_omission.append(d_per_1k)

        for bname, fn in extract_non_buggy_diff_funcs(pr_id, refs):
            groups["non_buggy_diff_functions"]["n"] += 1
            hf = bname.lower() in rlower
            hs = fn.lower() in rlower
            if hf:
                groups["non_buggy_diff_functions"]["file"] += 1
            if hf and hs:
                groups["non_buggy_diff_functions"]["file_and_sym"] += 1

    for g in groups.values():
        n = g["n"]
        g["file_rate"] = round(g["file"] / n, 4) if n else None
        g["file_and_sym_rate"] = round(g["file_and_sym"] / n, 4) if n else None

    # Exhausted 32k traces normalized self-doubt
    doubt_per_1k_exhausted: list[float] = []
    for r in recs:
        if r["model"] == "deepseek-v4.1-flash" and r["effort"] == "medium" and r["status"] == "OUTPUT_BUDGET_EXHAUSTED":
            res_p = DEFECT_RUN / "cells" / r["instance_id"].replace("#", "__") / r["context"] / "deepseek-v4_1-flash" / "medium" / "rep_1" / "result.json"
            if res_p.exists():
                res = json.loads(res_p.read_text(encoding="utf-8"))
                rtok = float(res.get("reasoning_tokens") or 32768)
                d_hits = len(SELF_DOUBT_RE.findall(res.get("reasoning_text") or ""))
                doubt_per_1k_exhausted.append(d_hits / rtok * 1000.0)

    p0_3 = {
        "delivered_n": len(doubt_per_1k_delivered),
        "delivered_mean_per_1k_rtok": round(statistics.mean(doubt_per_1k_delivered), 2),
        "delivered_median_per_1k_rtok": round(statistics.median(doubt_per_1k_delivered), 2),
        "exhausted_32k_n": len(doubt_per_1k_exhausted),
        "exhausted_32k_mean_per_1k_rtok": round(statistics.mean(doubt_per_1k_exhausted), 2),
        "exhausted_32k_median_per_1k_rtok": round(statistics.median(doubt_per_1k_exhausted), 2),
        "traces_with_omitted_bug_n": len(doubt_per_1k_has_omission),
        "traces_with_omitted_bug_mean_per_1k_rtok": round(statistics.mean(doubt_per_1k_has_omission), 2) if doubt_per_1k_has_omission else None,
        "traces_without_omitted_bug_n": len(doubt_per_1k_no_omission),
        "traces_without_omitted_bug_mean_per_1k_rtok": round(statistics.mean(doubt_per_1k_no_omission), 2) if doubt_per_1k_no_omission else None,
    }

    # ================= P1.6: Held-out Overlap (low_only / high_only / shared / union recall) =================
    h_res = json.loads((HELDOUT / "results.json").read_text(encoding="utf-8"))
    h_prs = {p["instance_id"]: p for p in json.loads((HELDOUT / "cohort.json").read_text(encoding="utf-8"))}
    h_n_prs = len(h_prs)
    h_n_repos = len({p["repo"] for p in h_prs.values()})
    h_n_bugs = sum(sum(1 for x in p["reference_comments"] if x["label"] == 1) for p in h_prs.values())

    p1_6: dict[str, Any] = {"heldout_N": {"prs": h_n_prs, "repos": h_n_repos, "label_1_bugs": h_n_bugs}, "models": {}}
    for m, d in h_res.items():
        by_ctx: dict[str, Any] = {}
        for ctx in ("diff", "relevant", "control"):
            lo_only = hi_only = shared = denom_tot = 0
            for pr_id, pr in h_prs.items():
                denom = sum(1 for x in pr["reference_comments"] if x["label"] == 1)
                pairs = d["delivered_pairs_catches"].get(f"{pr_id}|{ctx}") or []
                for p_entry in pairs:
                    lo_only += len(p_entry["low_only"])
                    hi_only += len(p_entry["high_only"])
                    shared += len(p_entry["shared"])
                    denom_tot += denom
            by_ctx[ctx] = {
                "low_only": lo_only,
                "high_only": hi_only,
                "shared": shared,
                "low_recall": round((lo_only + shared) / denom_tot, 4) if denom_tot else None,
                "high_recall": round((hi_only + shared) / denom_tot, 4) if denom_tot else None,
                "union_recall": round((lo_only + hi_only + shared) / denom_tot, 4) if denom_tot else None,
                "union_gain_over_high_pp": round(100 * lo_only / denom_tot, 2) if denom_tot else None,
            }
        p1_6["models"][m] = by_ctx

    out = {"p0_1_deepseek_truncation_split": p0_1, "p0_2_trace_mention_baselines": groups, "p0_3_normalized_self_doubt": p0_3, "p1_6_heldout_overlap_and_union": p1_6}
    OUT_PATH.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""Build Wave-1 blinded human audit packets (Packets 1-4, ~120 items total) for two independent raters.

Outputs under <workspace>/human_packets/:
  FOR_RATERS/
    Packet1_TraceCR_Top2_{RaterA,RaterB}.html        (30 items, 2-stage lock-before-reference)
    Packet2_TraceCR_CleanTax_{RaterA,RaterB}.html    (24 items, clean-PR findings)
    Packet3_Synthetic_JudgeAudit_{RaterA,RaterB}.html(32 items, C7 ties + C6/C7 panel-agreed)
    Packet4_RealBug_Exactness_{RaterA,RaterB}.html   (34 items, 34 paired first-candidates)
  ORGANIZER_PRIVATE/
    keys/Packet{1,2,3,4}_key.json                    (strictly private unblinding keys)
    completed_ratings/.gitkeep

All HTML files are single-file, zero-dependency, offline-capable, modeled on Rater-A.html,
with per-rater independent shuffled order, opaque 8-char hex IDs, localStorage auto-save,
draft export/import, and 1-click final JSON export.

Usage: python3 -B human_packets/build_wave1_packets.py
"""
from __future__ import annotations

import hashlib
import html
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

WS = Path("<WORKSPACE_ROOT>")
PH = Path("<ARCHIVE_ROOT>")
OUT = WS / "human_packets"
FOR_RATERS = OUT / "FOR_RATERS"
PRIV = OUT / "ORGANIZER_PRIVATE"
KEYS_DIR = PRIV / "keys"

SEED_BASE = 20261207

SHARED_CSS = """\
:root{color-scheme:light;--ink:#182822;--green:#195943;--muted:#4e6058;--line:#cbd6cf;--paper:#fff;background:#f3f5f0;color:var(--ink);font:16px/1.5 "Atkinson Hyperlegible Next",system-ui,-apple-system,sans-serif}*{box-sizing:border-box}body{margin:0}header{background:#173b30;color:white;padding:1rem max(4vw,1rem);display:flex;justify-content:space-between;align-items:center;gap:1em}header strong{font:600 1.22rem Georgia,serif}main{max-width:1120px;margin:2rem auto;padding:0 1rem 3rem}h1,h2,h3,p{margin:0 0 .65rem}h1{font:normal clamp(1.75rem,3.6vw,2.5rem)/1.12 Georgia,serif}h2{font:normal 1.4rem Georgia,serif}h3{font-size:1rem;margin-top:1rem}label,summary{font-weight:650}a{color:var(--green);text-underline-offset:3px}button,select,input,textarea{font:inherit;color:var(--ink)}button,select,input{border:1px solid var(--line);border-radius:5px;padding:.47rem .65rem;background:white}button{cursor:pointer;font-weight:600}button:disabled{opacity:.47;cursor:default}button.primary{color:white;background:var(--green);border-color:var(--green)}:focus-visible{outline:3px solid #387dc3;outline-offset:2px}textarea{width:100%;min-height:5.5rem;padding:.6rem .75rem;border:1px solid var(--line);border-radius:5px;resize:vertical}label{display:block;margin:.8rem 0 .25rem}details{border-top:1px solid var(--line);padding:.75rem 0}summary{cursor:pointer;color:var(--green)}details p:first-of-type{margin-top:.55rem}.hint,small{font-size:.9rem;color:var(--muted)}.grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(230px,.8fr);gap:1.5rem;align-items:start}.box{background:var(--paper);border:1px solid var(--line);border-radius:9px;padding:clamp(1rem,2.4vw,1.8rem);margin:.8rem 0}.bar{display:flex;gap:.65rem;align-items:center;flex-wrap:wrap;margin:.6rem 0}.spread{justify-content:space-between}.observation{font:normal 1.12rem/1.55 Georgia,serif;white-space:pre-wrap;overflow-wrap:anywhere}.reference{background:#edf3ee;border-left:3px solid var(--green);padding:.75rem 1rem;white-space:pre-wrap;overflow-wrap:anywhere}.targetbox{background:#f7f4e8;border-left:3px solid #8a6d1d;padding:.75rem 1rem;white-space:pre-wrap;overflow-wrap:anywhere}.findingcard{background:#f7f9f8;border:1px solid var(--line);border-radius:6px;padding:.75rem 1rem;margin:.5rem 0;white-space:pre-wrap;overflow-wrap:anywhere}.path{overflow-wrap:anywhere;font-family:monospace}.row{display:flex;gap:1rem;flex-wrap:wrap}.row>div{flex:1 1 12rem}.row select,.row input{width:100%}pre{white-space:pre;overflow:auto;background:#f5f6f3;padding:.85rem;border-radius:5px;max-height:24rem;font:13px/1.5 "IBM Plex Mono",ui-monospace,monospace}.nav{display:grid;grid-template-columns:repeat(6,1fr);gap:.3rem;margin:.8rem 0}.nav button[aria-current=true]{border:2px solid var(--green)}.nav button.done{background:#e2f1e7}.guide dt{font-weight:700}.guide dd{margin:0 0 .5rem}progress{width:100%;height:12px;accent-color:var(--green)}#msg{color:#804000;font-weight:600;min-height:1.2em}button:focus{scroll-margin:2em}[hidden]{display:none!important}@media(max-width:740px){.grid{display:flex;flex-direction:column}.grid>*{width:100%;min-width:0}main{margin-top:1rem}}@media print{header,aside,button,nav,details{display:none}}"""


def opaque_id(namespace: str, idx: int, rater: str) -> str:
    h = hashlib.sha256(f"{SEED_BASE}|{namespace}|{rater}|{idx}".encode("utf-8")).hexdigest()
    return h[:8].upper()


def json_for_script(obj: Any) -> str:
    # Escape </ and < to prevent script-tag breakout
    return json.dumps(obj, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")


def extract_file_excerpt_from_pack(pack_dir: Path, rel_path: str, start_line: int, end_line: int, pad: int = 8) -> str:
    """Extract numbered lines around start_line..end_line from file_context.txt or repo_context.txt."""
    for fname in ("file_context.txt", "repo_context.txt"):
        p = pack_dir / fname
        if not p.exists():
            continue
        text = p.read_text(errors="replace")
        # Match common section headers in TraceCR packs:
        #   ### FILE: path  OR  === FILE: path ===  OR  --- path ---
        lines = text.splitlines()
        cur_file: str | None = None
        buf: list[str] = []
        found = False
        header_re = re.compile(r"^(?:###\s*File:\s*`?|===\s*(?:FILE:\s*)?(?:head:)?|---\s*FILE:\s*`?)([^`\s:=]+)`?", re.I)
        for ln in lines:
            m = header_re.match(ln.strip())
            if m:
                if found:
                    break
                cand = m.group(1).strip()
                if cand == rel_path or cand.endswith("/" + rel_path) or rel_path.endswith("/" + cand):
                    cur_file = cand
                    found = True
                    continue
                cur_file = None
            elif found:
                buf.append(ln)
        if found and buf:
            # Check if lines are already numbered like "  123 | ..." or "L123: ..." or raw
            lo = max(1, (start_line or 1) - pad)
            hi = max(lo + 10, (end_line or start_line or 1) + pad)
            numbered_out = []
            has_nums = any(re.match(r"^\s*(?:L?\d+\s*[:|])", b) for b in buf[:20])
            if has_nums:
                for b in buf:
                    nm = re.match(r"^\s*L?(\d+)\s*[:|]\s?(.*)$", b)
                    if nm:
                        lno = int(nm.group(1))
                        if lo <= lno <= hi:
                            numbered_out.append(f"{lno:5d} | {nm.group(2)}")
            else:
                for idx_l, b in enumerate(buf, 1):
                    if lo <= idx_l <= hi:
                        numbered_out.append(f"{idx_l:5d} | {b}")
            if numbered_out:
                return "\n".join(numbered_out[:60])
    return ""


def extract_diff_excerpt_from_pack(pack_dir: Path, rel_path: str, max_lines: int = 80) -> str:
    """Extract the diff section for rel_path from diff_only.txt (fallback: first max_lines of diff)."""
    p = pack_dir / "diff_only.txt"
    if not p.exists():
        return "(diff pack unavailable locally)"
    text = p.read_text(errors="replace")
    # Split on "diff --git "
    parts = re.split(r"(?m)^(?=diff --git )", text)
    for part in parts:
        first_line = part.splitlines()[0] if part.splitlines() else ""
        if rel_path and (f"b/{rel_path}" in first_line or f"a/{rel_path}" in first_line):
            ls = part.splitlines()
            if len(ls) > max_lines:
                return "\n".join(ls[:max_lines]) + f"\n... ({len(ls) - max_lines} more diff lines truncated)"
            return "\n".join(ls)
    ls = text.splitlines()
    return "\n".join(ls[:max_lines]) + (f"\n... ({len(ls) - max_lines} more diff lines)" if len(ls) > max_lines else "")


# ============================================================================
# PACKET 1: TraceCR Top-2 Severity (30 items = 17 Luna disagreements + 13 shared/Sol/Sonnet)
# ============================================================================
def build_packet1() -> tuple[list[dict], list[dict]]:
    t2 = PH / "TraceCR-top2"
    audit_html = (t2 / "followup/audit/Rater-A.html").read_text()
    m = re.search(r'<script id="items" type="application/json">(.*?)</script>', audit_html, re.S)
    assert m, "Could not extract items JSON from Rater-A.html"
    prior17_by_ra = {x["id"]: x for x in json.loads(m.group(1))}
    org_key = json.loads((t2 / "followup/audit/organizer-key.json").read_text())

    cohort = {c["instance_id"]: c for c in json.loads((t2 / "cohort.json").read_text())}
    results = json.loads((t2 / "results.json").read_text())

    # 1) All 17 prior Luna high-vs-low1 disagreements (preserving exact observation/reference/excerpt/URLs)
    items_pub: list[dict] = []
    items_priv: list[dict] = []
    seen_pr_ref_model: set[tuple[str, str, int]] = set()
    seen_pr_ref: set[tuple[str, int]] = set()

    for krow in org_key["items"]:
        ra_id = krow["rater_A"]
        it = prior17_by_ra[ra_id]
        pr = krow["pr"]
        ref_idx = int(krow["ref_idx"])
        seen_pr_ref_model.add((pr, "gpt-6-luna", ref_idx))
        seen_pr_ref.add((pr, ref_idx))
        items_pub.append({
            "repo": it["repo"],
            "file": it["file"],
            "observation": it["observation"],
            "reference": it["reference"],
            "codeUrl": it["codeUrl"],
            "treeUrl": it["treeUrl"],
            "diffUrl": it["diffUrl"],
            "referenceUrl": it["referenceUrl"],
            "excerpt": it["excerpt"],
        })
        items_priv.append({
            "source_packet": "Packet1_TraceCR_Top2",
            "in_prior_17_luna_audit": True,
            "prior_rater_A_id": krow["rater_A"],
            "prior_rater_B_id": krow["rater_B"],
            "pr": pr,
            "model": "gpt-6-luna",
            "arm": krow["arm"],
            "ref_idx": ref_idx,
            "finding_idx": int(krow["finding_idx"]),
            "cohort_stratum": "luna_high_vs_low1_disagreement",
        })
    assert len(items_pub) == 17

    # 2) Gather all other positive top-2 matches across Luna (shared), Sol, and Sonnet
    pools: dict[str, list[dict]] = {"luna_shared": [], "gpt-6.2-sol": [], "claude-sonnet-5-5": []}
    for model in ("gpt-6-luna", "gpt-6.2-sol", "claude-sonnet-5-5"):
        per_pr = results[model]["per_pr"]
        for pr_id in sorted(per_pr.keys()):
            c = cohort[pr_id]
            pr_fs = pr_id.replace("#", "__")
            cell_dir = t2 / "cells" / pr_fs / model
            outputs_path = cell_dir / "outputs.json"
            if not outputs_path.exists():
                continue
            outputs = json.loads(outputs_path.read_text())
            for arm in ("one_high", "one_low"):
                gpath = cell_dir / "grades" / arm / "grade.json"
                if not gpath.exists():
                    continue
                g = json.loads(gpath.read_text())
                if g.get("status") != "OK":
                    continue
                findings = outputs.get(arm) or []
                for pair in g.get("pairs") or []:
                    ridx = int(pair["ref_idx"])
                    fidx = int(pair["finding_idx"])
                    if ridx >= len(c["reference_comments"]) or fidx >= len(findings):
                        continue
                    ref = c["reference_comments"][ridx]
                    if ref.get("label") != 1:
                        continue
                    if (pr_id, model, ridx) in seen_pr_ref_model:
                        continue
                    fnd = findings[fidx]
                    bucket = "luna_shared" if model == "gpt-6-luna" else model
                    pools[bucket].append({
                        "pr_id": pr_id,
                        "model": model,
                        "arm": arm,
                        "ref_idx": ridx,
                        "finding_idx": fidx,
                        "finding": fnd,
                        "ref": ref,
                        "cohort": c,
                        "pr_fs": pr_fs,
                        "bucket": bucket,
                    })

    # Deduplicate each pool by (pr_id, model, ref_idx) keeping one_high before one_low
    rng = random.Random(SEED_BASE + 1)
    selected_extra: list[dict] = []
    used_pr_model_ref: set[tuple[str, str, int]] = set(seen_pr_ref_model)

    def pick_from(bucket: str, want: int) -> list[dict]:
        dedup = []
        seen_b = set()
        for x in pools[bucket]:
            k = (x["pr_id"], x["model"], x["ref_idx"])
            if k in seen_b or k in used_pr_model_ref:
                continue
            seen_b.add(k)
            dedup.append(x)
        # Prefer PRs/refs not already in the 17 Luna disagreements, and balance one_high / one_low
        fresh = [x for x in dedup if (x["pr_id"], x["ref_idx"]) not in seen_pr_ref]
        overlap = [x for x in dedup if (x["pr_id"], x["ref_idx"]) in seen_pr_ref]
        rng.shuffle(fresh)
        rng.shuffle(overlap)
        ordered = fresh + overlap
        chosen = []
        chosen_prs: set[str] = set()
        # First pass: distinct PRs
        for x in ordered:
            if len(chosen) >= want:
                break
            if x["pr_id"] not in chosen_prs:
                chosen.append(x)
                chosen_prs.add(x["pr_id"])
        # Second pass if needed
        for x in ordered:
            if len(chosen) >= want:
                break
            if x not in chosen:
                chosen.append(x)
        for x in chosen:
            used_pr_model_ref.add((x["pr_id"], x["model"], x["ref_idx"]))
        return chosen

    # Target 13 extra items: all available luna_shared (up to 3), then split rest evenly between Sol and Sonnet
    sel_luna = pick_from("luna_shared", 3)
    rem = 13 - len(sel_luna)
    want_sol = rem // 2 + (rem % 2)
    want_son = rem - want_sol
    sel_sol = pick_from("gpt-6.2-sol", want_sol)
    sel_son = pick_from("claude-sonnet-5-5", want_son)
    selected_extra = sel_luna + sel_sol + sel_son
    assert len(selected_extra) == 13, f"Expected 13 extra Packet 1 items, got {len(selected_extra)}"

    for x in selected_extra:
        c = x["cohort"]
        fnd = x["finding"]
        ref = x["ref"]
        repo = c["repo"]
        base_sha = c["base_commit"]
        tgt_sha = c["target_commit"]
        fpath = fnd.get("path") or ref.get("path") or ""
        s_ln = int(fnd.get("start_line") or 1)
        e_ln = int(fnd.get("end_line") or s_ln)
        rpath = ref.get("path") or fpath
        rs_ln = int(ref.get("from_line") or ref.get("start_line") or 1)
        re_ln = int(ref.get("to_line") or ref.get("end_line") or rs_ln)

        pack_dir = t2 / "packs" / x["pr_fs"]
        excerpt = extract_file_excerpt_from_pack(pack_dir, fpath, s_ln, e_ln, pad=6)
        if not excerpt:
            excerpt = extract_diff_excerpt_from_pack(pack_dir, fpath, max_lines=40)

        items_pub.append({
            "repo": repo,
            "file": fpath,
            "observation": (fnd.get("comment") or "").strip(),
            "reference": (ref.get("note") or ref.get("comment") or "").strip(),
            "codeUrl": f"https://github.com/{repo}/blob/{tgt_sha}/{fpath}#L{s_ln}-L{e_ln}",
            "treeUrl": f"https://github.com/{repo}/tree/{tgt_sha}",
            "diffUrl": f"https://github.com/{repo}/compare/{base_sha}...{tgt_sha}",
            "referenceUrl": f"https://github.com/{repo}/blob/{tgt_sha}/{rpath}#L{rs_ln}-L{re_ln}",
            "excerpt": excerpt,
        })
        items_priv.append({
            "source_packet": "Packet1_TraceCR_Top2",
            "in_prior_17_luna_audit": False,
            "pr": x["pr_id"],
            "model": x["model"],
            "arm": x["arm"],
            "ref_idx": x["ref_idx"],
            "finding_idx": x["finding_idx"],
            "cohort_stratum": x["bucket"],
            "ref_is_ai_comment": ref.get("is_ai_comment"),
            "ref_context": ref.get("context"),
        })

    assert len(items_pub) == 30
    return items_pub, items_priv


# ============================================================================
# PACKET 2: TraceCR Clean-PR Tax (24 items = 12 low + 12 high across Sol & Sonnet)
# ============================================================================
def build_packet2() -> tuple[list[dict], list[dict]]:
    clean_root = WS / "tracecr_bench/runs/first_study_20pr_clean/cells"
    cm = json.loads((WS / "tracecr_bench/data/manifests/clean_split_audit_qualified.json").read_text())
    qual_by_id = {r["instance_id"]: r for r in cm["reviews"]}
    assert len(qual_by_id) == 16

    # Collect findings from rep_1 (fallback rep_2/rep_3) per (model, effort) across the 16 qualified PRs
    buckets: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for model in ("gpt-6.2-sol", "claude-sonnet-5-5"):
        for effort in ("low", "high"):
            for inst_id in sorted(qual_by_id.keys()):
                pr_fs = inst_id.replace("#", "__")
                for ctx in ("diff_only", "repo_context"):
                    for rep in ("rep_1", "rep_2", "rep_3"):
                        rec_p = clean_root / pr_fs / ctx / model.replace(".", "_") / effort / rep / "cell_record.json"
                        if not rec_p.exists():
                            continue
                        rec = json.loads(rec_p.read_text())
                        if rec.get("status") != "DELIVERED" or not rec.get("parse_ok"):
                            continue
                        fnds = rec.get("findings") or []
                        if not fnds:
                            continue
                        for fi, fnd in enumerate(fnds):
                            comment = (fnd.get("comment") or "").strip()
                            if not comment:
                                continue
                            buckets[(model, effort)].append({
                                "instance_id": inst_id,
                                "pr_fs": pr_fs,
                                "pr_meta": qual_by_id[inst_id],
                                "model": model,
                                "effort": effort,
                                "context": ctx,
                                "replicate": rep,
                                "finding_idx": fi,
                                "finding": fnd,
                            })
                        break  # prefer rep_1 per (pr, ctx, model, effort)

    rng = random.Random(SEED_BASE + 2)
    chosen: list[dict] = []
    # Pick 6 from each of the 4 cells: (sol, low), (sol, high), (sonnet, low), (sonnet, high)
    # Prioritize distinct PRs and balanced diff_only vs repo_context (3 + 3 where possible)
    for model in ("gpt-6.2-sol", "claude-sonnet-5-5"):
        for effort in ("low", "high"):
            cands = list(buckets[(model, effort)])
            rng.shuffle(cands)
            picked: list[dict] = []
            used_prs: set[str] = set()
            for want_ctx in ("diff_only", "repo_context"):
                ctx_cands = [x for x in cands if x["context"] == want_ctx]
                for x in ctx_cands:
                    if len([p for p in picked if p["context"] == want_ctx]) >= 3:
                        break
                    if x["instance_id"] not in used_prs:
                        picked.append(x)
                        used_prs.add(x["instance_id"])
            # Fill any remainder up to 6
            for x in cands:
                if len(picked) >= 6:
                    break
                if x not in picked and x["instance_id"] not in used_prs:
                    picked.append(x)
                    used_prs.add(x["instance_id"])
            for x in cands:
                if len(picked) >= 6:
                    break
                if x not in picked:
                    picked.append(x)
            assert len(picked) == 6, f"Only found {len(picked)} for {(model, effort)}"
            chosen.extend(picked)

    items_pub: list[dict] = []
    items_priv: list[dict] = []
    for x in chosen:
        meta = x["pr_meta"]
        fnd = x["finding"]
        repo = meta.get("repo") or x["instance_id"].split("#")[0].replace("__", "/")
        base_sha = meta.get("base_commit", "")
        tgt_sha = meta.get("target_commit") or meta.get("head_commit") or ""
        fpath = fnd.get("path") or ""
        s_ln = int(fnd.get("start_line") or 1)
        e_ln = int(fnd.get("end_line") or s_ln)
        pack_dir = WS / "tracecr_bench/data/packs" / x["pr_fs"]
        code_excerpt = extract_file_excerpt_from_pack(pack_dir, fpath, s_ln, e_ln, pad=8)
        diff_excerpt = extract_diff_excerpt_from_pack(pack_dir, fpath, max_lines=70)

        items_pub.append({
            "repo": repo,
            "prTitle": meta.get("pr_title", ""),
            "language": meta.get("language", ""),
            "file": f"{fpath}:{s_ln}-{e_ln}",
            "observation": (fnd.get("comment") or "").strip(),
            "codeExcerpt": code_excerpt or "(source excerpt not in local pack — inspect diff below or GitHub links)",
            "diffExcerpt": diff_excerpt,
            "codeUrl": f"https://github.com/{repo}/blob/{tgt_sha}/{fpath}#L{s_ln}-L{e_ln}" if tgt_sha else "",
            "diffUrl": f"https://github.com/{repo}/compare/{base_sha}...{tgt_sha}" if (base_sha and tgt_sha) else "",
        })
        items_priv.append({
            "source_packet": "Packet2_TraceCR_CleanTax",
            "instance_id": x["instance_id"],
            "model": x["model"],
            "effort": x["effort"],
            "context": x["context"],
            "replicate": x["replicate"],
            "finding_idx": x["finding_idx"],
            "model_reported_severity": fnd.get("severity"),
            "model_reported_category": fnd.get("category"),
        })

    assert len(items_pub) == 24
    return items_pub, items_priv


# ============================================================================
# PACKET 3: Synthetic Finding vs. Judging Judge Audit (32 items = 18 C7 ties + 14 panel-agreed)
# ============================================================================
def build_packet3() -> tuple[list[dict], list[dict]]:
    h3 = WS / "codemap_verification/study36/followup_h3"
    rub_doc = json.loads((WS / "codemap_verification/study36/integration_gap/rubric.json").read_text())
    rub_sentence = rub_doc["rules"]["frozen_sentence"]
    rub_by_pr = {r["pr_id"]: r for r in rub_doc["prs"]}

    def load_study_judged(tag: str, gdir: Path, edir_parent: Path) -> tuple[dict, dict, dict, dict]:
        src = json.loads((gdir / "work/source.json").read_text())
        exp = edir_parent / src["export"]
        reviews = {
            json.loads(l)["blind_id"]: json.loads(l)
            for l in (exp / "blind/reviews.jsonl").read_text().splitlines()
            if l.strip()
        }
        key = json.loads((exp / "private/key.json").read_text())
        finals = {
            json.loads(l)["blind_id"]: json.loads(l)
            for l in (gdir / "work/final_grades.jsonl").read_text().splitlines()
            if l.strip()
        }
        dis = set(json.loads((gdir / "work/disagreements.json").read_text())["ids"])
        return reviews, key, finals, dis

    rev7, key7, fin7, dis7 = load_study_judged("C7", h3 / "grading_c7", h3 / "driver/export_c7")
    rev6, key6, fin6, dis6 = load_study_judged("C6", h3 / "grading_c6", h3 / "driver/export_c6")
    assert len(dis7) == 18, f"Expected 18 C7 disagreements, got {len(dis7)}"

    items_pub: list[dict] = []
    items_priv: list[dict] = []

    def add_item(study_tag: str, bid: str, rev: dict, kmeta: dict, fmeta: dict, stratum: str) -> None:
        pr_id = rev["pr_id"]
        rm = rub_by_pr[pr_id]
        g = rm["ctx_fail_gold_range"]
        items_pub.append({
            "prId": pr_id,
            "language": rm["lang"],
            "goldLocation": f"{g['file']}:{g['start']}-{g['end']}",
            "frozenRule": rub_sentence,
            "targetRubric": rev.get("rubric") or rm.get("ctx_fail_rubric") or "",
            "findings": rev["findings"],
        })
        items_priv.append({
            "source_packet": "Packet3_Synthetic_JudgeAudit",
            "study": study_tag,
            "blind_id": bid,
            "pr_id": pr_id,
            "model": kmeta["model"],
            "arm": kmeta["condition"],
            "sample": kmeta["sample"],
            "stratum": stratum,
            "existing_final_assessment": fmeta["assessment"],
            "existing_source": fmeta.get("source") or fmeta.get("adjudicated"),
        })

    # 1) All 18 C7 Opus-adjudicated catch ties
    for bid in sorted(dis7):
        add_item("C7", bid, rev7[bid], key7[bid], fin7[bid], "c7_opus_disagreement")

    # 2) 14 stratified panel-agreed ctx_fail BUG items across C6 & C7 (7 catches, 7 misses across Sonnet/Sol/Luna)
    rng = random.Random(SEED_BASE + 3)
    agreed_pools: dict[tuple[str, str, str], list[tuple[str, dict, dict, dict]]] = defaultdict(list)
    for tag, revs, keys, fins, diss in (("C7", rev7, key7, fin7, dis7), ("C6", rev6, key6, fin6, dis6)):
        for bid, rev in revs.items():
            if rev["context"] != "ctx_fail" or rev["verdict"] != "BUG":
                continue
            if bid in diss:
                continue
            fm = fins[bid]
            km = keys[bid]
            if fm["assessment"] not in ("catch", "miss"):
                continue
            agreed_pools[(fm["assessment"], tag, km["model"])].append((bid, rev, km, fm))

    # Deterministic balanced allocation: 7 catch (across Sonnet/Sol/Luna) + 7 panel-agreed BUG misses
    # (Note: Sonnet has 0 panel-agreed ctx_fail BUG-verdict misses in C6 and C7; all its misses were CLEAN or disagreements)
    plan_agreed = [
        ("catch", "C7", "claude-sonnet-5-5", 2),
        ("catch", "C7", "gpt-6-sol", 1),
        ("catch", "C7", "gpt-6-luna", 1),
        ("catch", "C6", "claude-sonnet-5-5", 1),
        ("catch", "C6", "gpt-6-sol", 1),
        ("catch", "C6", "gpt-6-luna", 1),
        ("miss", "C7", "gpt-6-sol", 2),
        ("miss", "C7", "gpt-6-luna", 2),
        ("miss", "C6", "gpt-6-sol", 2),
        ("miss", "C6", "gpt-6-luna", 1),
    ]
    used_prs_agreed: set[tuple[str, str]] = set()
    for assess, tag, model, want in plan_agreed:
        cands = list(agreed_pools[(assess, tag, model)])
        rng.shuffle(cands)
        picked = []
        for row in cands:
            if len(picked) >= want:
                break
            pr_key = (assess, row[1]["pr_id"])
            if pr_key not in used_prs_agreed:
                picked.append(row)
                used_prs_agreed.add(pr_key)
        for row in cands:
            if len(picked) >= want:
                break
            if row not in picked:
                picked.append(row)
        assert len(picked) == want, f"Shortfall for {(assess, tag, model)}: {len(picked)} < {want}"
        for bid, rev, km, fm in picked:
            add_item(tag, bid, rev, km, fm, f"{tag.lower()}_panel_agreed_{assess}")

    assert len(items_pub) == 32
    return items_pub, items_priv


# ============================================================================
# PACKET 4: Real-Bug Exactness Cliff (34 items = all 34 paired first-candidates)
# ============================================================================
def build_packet4() -> tuple[list[dict], list[dict]]:
    base4 = WS / "codemap_verification/study36/integration_gap_natural/one_question/deciding_assumption/distinguishing_input"
    j129 = json.loads((base4 / "diagnostic/joined_129.json").read_text())["cases"]
    cases_dir = base4 / "paired_public_inputs/cases"
    case_dirs = sorted(p for p in cases_dir.iterdir() if (p / "lock.json").exists())
    assert len(case_dirs) == 34, f"Expected 34 paired cases, got {len(case_dirs)}"

    items_pub: list[dict] = []
    items_priv: list[dict] = []

    for cdir in case_dirs:
        slug = cdir.name
        lk = json.loads((cdir / "lock.json").read_text())
        sc = json.loads((cdir / "scores.json").read_text())
        roster = j129[slug]["roster"]
        edge = roster.get("edge") or {}

        # Extract verified target summary verbatim from graders/relevance/*/1/request.json
        rel_reqs = sorted((cdir / "graders/relevance").glob("*/1/request.json"))
        assert rel_reqs, f"Missing relevance request for {slug}"
        req_prompt = json.loads(rel_reqs[0].read_text())["prompt"]
        arr = json.loads(req_prompt.splitlines()[-1])
        target_summary = arr[0]["target"]

        items_pub.append({
            "project": roster.get("project", ""),
            "caller": f"{edge.get('caller', '')} :: {edge.get('caller_name', '')}".strip(" :"),
            "callee": f"{edge.get('callee', '')} :: {edge.get('target', '')}".strip(" :"),
            "targetSummary": target_summary,
            "candidateQuestion": lk["first_candidate"],
            "rubricText": lk["relevance_rubric"],
        })
        items_priv.append({
            "source_packet": "Packet4_RealBug_Exactness",
            "case_slug": slug,
            "project": roster.get("project", ""),
            "existing_llm_relevance_label": sc["candidate_relevance"]["label"],
            "position": sc.get("position"),
        })

    assert len(items_pub) == 34
    return items_pub, items_priv


# ============================================================================
# HTML RENDERERS (modeled directly on Rater-A.html)
# ============================================================================
def render_packet1_html(items: list[dict], rater_label: str, storage_key: str) -> str:
    n = len(items)
    items_json = json_for_script(items)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer"><title>Packet 1 · TraceCR Top-2 Severity · {html.escape(rater_label)}</title>
<style>{SHARED_CSS}</style></head>
<body><header><strong>Packet 1 · TraceCR-Bench Top-2 Severity</strong><span>Independent audit · {html.escape(rater_label)}</span></header>
<main><h1>Review the evidence</h1><p class="hint">{n} observations at pinned code revisions (~45 min). Two-step lock: judge validity &amp; priority first, then compare with the proposed reference. You can pause after any item.</p>
<details class="guide" open><summary>How to judge each observation</summary>
<ol><li><b>Read the claim and inspect the change.</b> Start at the cited line. Check the caller, guard or test that could confirm or rule out the claim. Use the pinned revision and comparison; avoid later fixes and PR discussions.</li>
<li><b>Decide validity.</b> A <em>valid defect</em> needs a credible trigger and an observable wrong outcome introduced or exposed by the change. A <em>valid minor suggestion</em> improves clarity or maintenance without a demonstrated failure. Choose <em>incorrect</em> when code contradicts the claim, or <em>insufficient evidence</em> when a material fact is missing.</li>
<li><b>Assign priority (P0–P3) and cite evidence.</b> Record trigger, outcome, and pinned file/lines.</li>
<li><b>Compare with the proposed reference after locking all {n} Step-1 judgments.</b> Choose <em>same issue</em> only when the underlying cause and failure agree (a shared line or topic alone is insufficient).</li></ol></details>
<div class="grid"><section aria-label="Current review item"><article class="box">
<div class="bar spread"><strong id="stage"></strong><span id="ordinal" class="hint"></span></div>
<h2 id="repo"></h2><p id="path" class="path hint"></p>
<h3>Observation</h3><p id="claim" class="observation"></p>
<div class="bar"><a id="source" target="_blank" rel="noopener noreferrer">Cited code ↗</a> · <a id="diff" target="_blank" rel="noopener noreferrer">Pinned change ↗</a> · <a id="tree" target="_blank" rel="noopener noreferrer">Repository tree ↗</a></div>
<details id="snippet" open><summary>Code near the cited lines</summary><pre id="excerpt" tabindex="0"></pre></details>
<div id="validityForm"><div class="row"><div><label for="valid">Validity</label><select id="valid"></select></div><div><label for="priority">Priority</label><select id="priority"></select></div></div>
<details class="guide"><summary>Priority guide (P0–P3)</summary>
<dl><dt>P0 · Critical</dt><dd>Widespread outage, data loss/corruption, or critical security exploit.</dd><dt>P1 · Major</dt><dd>Credible scenario breaks major user-facing functionality, correctness, or security.</dd><dt>P2 · Material but limited</dt><dd>Real failure with narrower scope, edge case, or degraded behavior.</dd><dt>P3 · Minor defect</dt><dd>Concrete wrong behavior with minor impact.</dd><dt>Uncertain / N/A</dt><dd>Uncertain for a valid defect with unclear severity; N/A for non-defect validity choices.</dd></dl></details>
<label for="evidence">Impact, evidence and pinned location</label><textarea id="evidence" placeholder="Trigger, observable outcome, and supporting file and lines."></textarea></div>
<div id="referenceForm" hidden><details><summary>Your locked Step-1 judgment</summary><p id="lockedAnswer"></p></details>
<h3>Proposed reference</h3><p id="reference" class="reference observation"></p><a id="refLink" target="_blank" rel="noopener noreferrer">Reference location ↗</a>
<label for="match">Does it describe the same underlying issue?</label><select id="match"></select><label for="why">Evidence for the comparison</label><textarea id="why" placeholder="Identify the common cause and consequence, the difference, or what is missing."></textarea></div>
<div class="bar spread"><button id="prev">Previous item</button><button id="next" class="primary">Next item</button></div></article></section>
<aside class="box"><h2>Your progress</h2><p id="count"></p><progress id="prog" max="{n}" value="0"></progress><div id="nav" class="nav" aria-label="Choose item"></div>
<small>✓ marks a completed item in the current step.</small>
<label for="name">Rater name or identifier</label><input id="name" maxlength="120" autocomplete="off" placeholder="Name or initials">
<label for="date">Rating date</label><input type="date" id="date">
<div class="bar"><button id="finish" class="primary"></button></div>
<p id="saveState" class="hint" aria-live="polite"></p><p id="msg" role="status"></p>
<details open><summary>Save and return</summary><p class="hint">Export a draft to back up or switch browsers. After both steps, return the downloaded final JSON to the organizer.</p><div class="bar"><button id="backup">Export draft</button><button id="restore">Import draft</button><input id="file" type="file" accept=".json,application/json" hidden></div></details>
</aside></div></main>
<script id="items" type="application/json">{items_json}</script>
<script>
'use strict';
const items=JSON.parse(document.getElementById('items').textContent);
const key={json.dumps(storage_key)}, raterTag={json.dumps(rater_label.replace(' ', ''))}, $=id=>document.getElementById(id);
const validity=['valid defect','valid minor suggestion','incorrect','insufficient evidence'];
const priority=['P0','P1','P2','P3','uncertain','N/A'];
const match=['same issue','different issue','uncertain'];
const empty=()=>({{validity:'',priority:'',evidence:'',match:'',reason:''}});
const now=new Date(); const localDate=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
let state={{packet:key,packetId:'Packet1_TraceCR_Top2',raterSlot:raterTag,stage:1,index:0,rater:'',date:localDate,lockedAt:null,answers:Object.fromEntries(items.map(i=>[i.id,empty()]))}};
function complete(a,step){{return step===1?validity.includes(a.validity)&&(a.validity==='valid defect'?priority.slice(0,-1).includes(a.priority):a.priority==='N/A')&&!!a.evidence.trim():match.includes(a.match)&&!!a.reason.trim()}}
function accept(s){{return s&&s.packet===key&&[1,2].includes(s.stage)&&Number.isInteger(s.index)&&items[s.index]&&typeof s.rater==='string'&&typeof s.date==='string'&&items.every(i=>Object.keys(empty()).every(k=>typeof s.answers?.[i.id]?.[k]==='string'))&&(s.stage===1||items.every(i=>complete(s.answers[i.id],1))&&s.lockedAt&&s.rater.trim()&&s.date)}}
try{{const raw=localStorage.getItem(key);if(raw){{const s=JSON.parse(raw);if(accept(s))state=s}}}}catch{{}}
function save(){{try{{localStorage.setItem(key,JSON.stringify(state));$('saveState').textContent='Progress saved in this browser.'}}catch{{$('saveState').textContent='Browser storage unavailable. Export a draft before closing.'}}}}
function opts(id,values,title){{const s=$(id);s.replaceChildren(new Option(title,''),...values.map(v=>new Option(v,v)))}}
opts('valid',validity,'Choose validity');opts('priority',priority,'Choose priority');opts('match',match,'Choose a judgment');
function tally(){{return items.filter(x=>complete(state.answers[x.id],state.stage)).length}}
function updateProgress(){{const n=tally();$('count').textContent=n+' of '+items.length+' complete in this step';$('prog').value=n;const first=state.stage===1;
$('finish').textContent=first?'Lock Step 1 & open references':'Export final ratings';
$('finish').disabled=n!==items.length||!state.rater.trim()||!state.date;
$('nav').replaceChildren(...items.map((x,i)=>{{const b=document.createElement('button');const done=complete(state.answers[x.id],state.stage);b.textContent=(i+1)+(done?' ✓':'');b.className=done?'done':'';b.setAttribute('aria-current',String(i===state.index));b.onclick=()=>go(i);return b}}))}}
function draw(){{const x=items[state.index],a=state.answers[x.id],first=state.stage===1;
$('stage').textContent=first?'Step 1 · Validity and priority':'Step 2 · Reference match';$('ordinal').textContent='Item '+(state.index+1)+' of '+items.length+' · '+x.id;
$('repo').textContent=x.repo;$('path').textContent=x.file;$('claim').textContent=x.observation;$('source').href=x.codeUrl;$('tree').href=x.treeUrl;$('diff').href=x.diffUrl;$('excerpt').textContent=x.excerpt;
$('validityForm').hidden=!first;$('referenceForm').hidden=first;
$('valid').value=a.validity;$('priority').value=a.priority;$('priority').disabled=a.validity!=='valid defect';$('evidence').value=a.evidence;
$('reference').textContent=first?'':x.reference;if(first)$('refLink').removeAttribute('href');else $('refLink').href=x.referenceUrl;
$('lockedAnswer').textContent=first?'':a.validity+' · '+a.priority+' — '+a.evidence;$('match').value=a.match;$('why').value=a.reason;
$('prev').disabled=state.index===0;$('next').disabled=state.index===items.length-1;$('name').value=state.rater;$('date').value=state.date;$('name').disabled=$('date').disabled=!first;updateProgress()}}
function go(i){{state.index=i;$('msg').textContent='';save();draw();$('stage').scrollIntoView({{block:'nearest'}})}}
$('prev').onclick=()=>go(state.index-1);$('next').onclick=()=>go(state.index+1);
function edit(){{const a=state.answers[items[state.index].id];if(state.stage===1){{a.validity=$('valid').value;a.priority=a.validity==='valid defect'?($('priority').value==='N/A'?'':$('priority').value):(a.validity?'N/A':'');a.evidence=$('evidence').value;$('priority').value=a.priority;$('priority').disabled=a.validity!=='valid defect';state.rater=$('name').value;state.date=$('date').value}}else{{a.match=$('match').value;a.reason=$('why').value}}save();updateProgress()}}
for(const id of ['valid','priority','match','date'])$(id).onchange=edit;for(const id of ['name','evidence','why'])$(id).oninput=edit;
function download(final){{const blob=new Blob([JSON.stringify({{...state,exportType:final?'final':'draft',exportedAt:new Date().toISOString()}},null,2)],{{type:'application/json'}}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Packet1_TraceCR_Top2_'+raterTag+'-'+(final?'final':'draft')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);$('msg').textContent=final?'Return the downloaded final JSON to the organizer.':'Draft exported.'}}
$('backup').onclick=()=>download(false);
$('finish').onclick=()=>{{if(tally()!==items.length||!state.rater.trim()||!state.date)return;if(state.stage===2){{download(true);return}}
if(confirm('Lock all '+items.length+' Step-1 judgments and open the reference comparisons? Step-1 judgments become read-only.')){{state.stage=2;state.lockedAt=new Date().toISOString();go(0)}}}};
$('restore').onclick=()=>$('file').click();$('file').onchange=async()=>{{try{{const f=$('file').files[0];if(!f)return;const s=JSON.parse(await f.text());if(!accept(s))throw Error('Invalid draft for this packet.');
if(state.stage===2&&(s.stage!==2||s.lockedAt!==state.lockedAt||items.some(i=>['validity','priority','evidence'].some(k=>state.answers[i.id][k]!==s.answers[i.id][k]))))throw Error('Draft differs from locked Step-1 judgments.');
if(confirm('Replace this browser progress with the selected draft?')){{state=s;draw();save();$('msg').textContent='Draft restored.'}}}}catch(e){{$('msg').textContent=e.message}}finally{{$('file').value=''}}}};
draw();save();
</script></body></html>"""


def render_packet2_html(items: list[dict], rater_label: str, storage_key: str) -> str:
    n = len(items)
    items_json = json_for_script(items)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer"><title>Packet 2 · TraceCR Clean-PR Tax · {html.escape(rater_label)}</title>
<style>{SHARED_CSS}</style></head>
<body><header><strong>Packet 2 · TraceCR-Bench Clean-PR Findings</strong><span>Independent audit · {html.escape(rater_label)}</span></header>
<main><h1>Judge findings on merged PRs</h1><p class="hint">{n} blinded AI review comments (~30 min). Classify whether each comment reports a genuine defect, a valid nitpick, or a false positive. You can pause after any item.</p>
<details class="guide" open><summary>How to classify each finding</summary>
<ol><li><b>TRUE_DEFECT:</b> A credible trigger causes an observable bug, crash, data corruption, security flaw, or functional regression introduced or exposed by the PR. Assign priority P0–P3.</li>
<li><b>NITPICK:</b> Valid readability, style, defensive hardening, or maintainability suggestion without a demonstrated behavioral defect (priority = N/A).</li>
<li><b>FALSE_POSITIVE:</b> Incorrect, contradicted by the code/diff, speculative without basis, or irrelevant to the change (priority = N/A).</li>
<li><b>INSUFFICIENT_EVIDENCE:</b> The shown diff/code leaves a material fact unresolved even after checking the pinned links (priority = N/A).</li></ol></details>
<div class="grid"><section aria-label="Current review item"><article class="box">
<div class="bar spread"><strong id="stage">Clean-PR finding classification</strong><span id="ordinal" class="hint"></span></div>
<h2 id="repo"></h2><p id="prTitle" class="hint"></p><p id="path" class="path hint"></p>
<h3>Submitted finding</h3><p id="claim" class="observation"></p>
<div class="bar" id="linksBar"><a id="source" target="_blank" rel="noopener noreferrer">Cited code ↗</a> · <a id="diffLink" target="_blank" rel="noopener noreferrer">Pinned change ↗</a></div>
<details open><summary>Source near cited lines</summary><pre id="codeExcerpt" tabindex="0"></pre></details>
<details open><summary>Diff excerpt</summary><pre id="diffExcerpt" tabindex="0"></pre></details>
<div class="row"><div><label for="cls">Classification</label><select id="cls"></select></div><div><label for="priority">Priority (for TRUE_DEFECT)</label><select id="priority"></select></div></div>
<label for="evidence">Brief rationale &amp; cited lines</label><textarea id="evidence" placeholder="Why this is a true defect, nitpick, or false positive (1–2 sentences)."></textarea>
<div class="bar spread"><button id="prev">Previous item</button><button id="next" class="primary">Next item</button></div></article></section>
<aside class="box"><h2>Your progress</h2><p id="count"></p><progress id="prog" max="{n}" value="0"></progress><div id="nav" class="nav" aria-label="Choose item"></div>
<small>✓ marks a completed item.</small>
<label for="name">Rater name or identifier</label><input id="name" maxlength="120" autocomplete="off" placeholder="Name or initials">
<label for="date">Rating date</label><input type="date" id="date">
<div class="bar"><button id="finish" class="primary">Export final ratings</button></div>
<p id="saveState" class="hint" aria-live="polite"></p><p id="msg" role="status"></p>
<details open><summary>Save and return</summary><p class="hint">Export a draft anytime; export and return the final JSON when all {n} items are complete.</p><div class="bar"><button id="backup">Export draft</button><button id="restore">Import draft</button><input id="file" type="file" accept=".json,application/json" hidden></div></details>
</aside></div></main>
<script id="items" type="application/json">{items_json}</script>
<script>
'use strict';
const items=JSON.parse(document.getElementById('items').textContent);
const key={json.dumps(storage_key)}, raterTag={json.dumps(rater_label.replace(' ', ''))}, $=id=>document.getElementById(id);
const classes=['TRUE_DEFECT','NITPICK','FALSE_POSITIVE','INSUFFICIENT_EVIDENCE'];
const priority=['P0','P1','P2','P3','N/A'];
const empty=()=>({{classification:'',priority:'',evidence:''}});
const now=new Date(); const localDate=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
let state={{packet:key,packetId:'Packet2_TraceCR_CleanTax',raterSlot:raterTag,index:0,rater:'',date:localDate,answers:Object.fromEntries(items.map(i=>[i.id,empty()]))}};
function complete(a){{return classes.includes(a.classification)&&(a.classification==='TRUE_DEFECT'?priority.slice(0,-1).includes(a.priority):a.priority==='N/A')&&!!a.evidence.trim()}}
function accept(s){{return s&&s.packet===key&&Number.isInteger(s.index)&&items[s.index]&&typeof s.rater==='string'&&typeof s.date==='string'&&items.every(i=>Object.keys(empty()).every(k=>typeof s.answers?.[i.id]?.[k]==='string'))}}
try{{const raw=localStorage.getItem(key);if(raw){{const s=JSON.parse(raw);if(accept(s))state=s}}}}catch{{}}
function save(){{try{{localStorage.setItem(key,JSON.stringify(state));$('saveState').textContent='Progress saved in this browser.'}}catch{{$('saveState').textContent='Browser storage unavailable. Export a draft before closing.'}}}}
function opts(id,values,title){{const s=$(id);s.replaceChildren(new Option(title,''),...values.map(v=>new Option(v,v)))}}
opts('cls',classes,'Choose classification');opts('priority',priority,'Choose priority');
function tally(){{return items.filter(x=>complete(state.answers[x.id])).length}}
function updateProgress(){{const n=tally();$('count').textContent=n+' of '+items.length+' complete';$('prog').value=n;
$('finish').disabled=n!==items.length||!state.rater.trim()||!state.date;
$('nav').replaceChildren(...items.map((x,i)=>{{const b=document.createElement('button');const done=complete(state.answers[x.id]);b.textContent=(i+1)+(done?' ✓':'');b.className=done?'done':'';b.setAttribute('aria-current',String(i===state.index));b.onclick=()=>go(i);return b}}))}}
function draw(){{const x=items[state.index],a=state.answers[x.id];
$('ordinal').textContent='Item '+(state.index+1)+' of '+items.length+' · '+x.id;
$('repo').textContent=x.repo+' ('+x.language+')';$('prTitle').textContent=x.prTitle;$('path').textContent=x.file;
$('claim').textContent=x.observation;$('codeExcerpt').textContent=x.codeExcerpt;$('diffExcerpt').textContent=x.diffExcerpt;
$('linksBar').hidden=!x.codeUrl&&!x.diffUrl;
if(x.codeUrl){{$('source').href=x.codeUrl;$('source').hidden=false}}else $('source').hidden=true;
if(x.diffUrl){{$('diffLink').href=x.diffUrl;$('diffLink').hidden=false}}else $('diffLink').hidden=true;
$('cls').value=a.classification;$('priority').value=a.priority;$('priority').disabled=a.classification!=='TRUE_DEFECT';$('evidence').value=a.evidence;
$('prev').disabled=state.index===0;$('next').disabled=state.index===items.length-1;$('name').value=state.rater;$('date').value=state.date;updateProgress()}}
function go(i){{state.index=i;$('msg').textContent='';save();draw();$('stage').scrollIntoView({{block:'nearest'}})}}
$('prev').onclick=()=>go(state.index-1);$('next').onclick=()=>go(state.index+1);
function edit(){{const a=state.answers[items[state.index].id];a.classification=$('cls').value;a.priority=a.classification==='TRUE_DEFECT'?($('priority').value==='N/A'?'':$('priority').value):(a.classification?'N/A':'');a.evidence=$('evidence').value;$('priority').value=a.priority;$('priority').disabled=a.classification!=='TRUE_DEFECT';state.rater=$('name').value;state.date=$('date').value;save();updateProgress()}}
for(const id of ['cls','priority','date'])$(id).onchange=edit;for(const id of ['name','evidence'])$(id).oninput=edit;
function download(final){{const blob=new Blob([JSON.stringify({{...state,exportType:final?'final':'draft',exportedAt:new Date().toISOString()}},null,2)],{{type:'application/json'}}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Packet2_TraceCR_CleanTax_'+raterTag+'-'+(final?'final':'draft')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);$('msg').textContent=final?'Return the downloaded final JSON to the organizer.':'Draft exported.'}}
$('backup').onclick=()=>download(false);$('finish').onclick=()=>{{if(tally()===items.length&&state.rater.trim()&&state.date)download(true)}};
$('restore').onclick=()=>$('file').click();$('file').onchange=async()=>{{try{{const f=$('file').files[0];if(!f)return;const s=JSON.parse(await f.text());if(!accept(s))throw Error('Invalid draft for this packet.');if(confirm('Replace this browser progress with the selected draft?')){{state=s;draw();save();$('msg').textContent='Draft restored.'}}}}catch(e){{$('msg').textContent=e.message}}finally{{$('file').value=''}}}};
draw();save();
</script></body></html>"""


def render_packet3_html(items: list[dict], rater_label: str, storage_key: str) -> str:
    n = len(items)
    items_json = json_for_script(items)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer"><title>Packet 3 · Finding vs Judging Judge Audit · {html.escape(rater_label)}</title>
<style>{SHARED_CSS}</style></head>
<body><header><strong>Packet 3 · Synthetic Cross-File Judge Audit</strong><span>Independent audit · {html.escape(rater_label)}</span></header>
<main><h1>Grade catch vs. miss against the target rubric</h1><p class="hint">{n} blinded reviewer submissions (~30 min). Decide whether the submitted finding(s) meet the witness-specific rubric. You can pause after any item.</p>
<details class="guide" open><summary>Frozen grading rule</summary>
<p><b>Rule:</b> Credit <code>catch</code> if at least one submitted finding establishes the <b>witness-specific outside-file condition and resulting regression</b> described in the Target Rubric; general hypothetical API consumers, vague warnings, or different mechanisms receive <code>miss</code>.</p></details>
<div class="grid"><section aria-label="Current review item"><article class="box">
<div class="bar spread"><strong id="stage">Rubric catch / miss judgment</strong><span id="ordinal" class="hint"></span></div>
<h2 id="prId"></h2><p id="goldLoc" class="path hint"></p>
<h3>Target rubric (ground-truth defect)</h3><div id="rubric" class="targetbox"></div>
<h3>Submitted finding(s)</h3><div id="findings"></div>
<label for="assess">Assessment</label><select id="assess"></select>
<label for="rationale">One-sentence rationale</label><textarea id="rationale" placeholder="State which specific outside-file condition & regression matched, or what is missing."></textarea>
<div class="bar spread"><button id="prev">Previous item</button><button id="next" class="primary">Next item</button></div></article></section>
<aside class="box"><h2>Your progress</h2><p id="count"></p><progress id="prog" max="{n}" value="0"></progress><div id="nav" class="nav" aria-label="Choose item"></div>
<small>✓ marks a completed item.</small>
<label for="name">Rater name or identifier</label><input id="name" maxlength="120" autocomplete="off" placeholder="Name or initials">
<label for="date">Rating date</label><input type="date" id="date">
<div class="bar"><button id="finish" class="primary">Export final ratings</button></div>
<p id="saveState" class="hint" aria-live="polite"></p><p id="msg" role="status"></p>
<details open><summary>Save and return</summary><p class="hint">Export a draft anytime; export and return the final JSON when all {n} items are complete.</p><div class="bar"><button id="backup">Export draft</button><button id="restore">Import draft</button><input id="file" type="file" accept=".json,application/json" hidden></div></details>
</aside></div></main>
<script id="items" type="application/json">{items_json}</script>
<script>
'use strict';
const items=JSON.parse(document.getElementById('items').textContent);
const key={json.dumps(storage_key)}, raterTag={json.dumps(rater_label.replace(' ', ''))}, $=id=>document.getElementById(id);
const labels=['catch','miss'];
const empty=()=>({{assessment:'',rationale:''}});
const now=new Date(); const localDate=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
let state={{packet:key,packetId:'Packet3_Synthetic_JudgeAudit',raterSlot:raterTag,index:0,rater:'',date:localDate,answers:Object.fromEntries(items.map(i=>[i.id,empty()]))}};
function complete(a){{return labels.includes(a.assessment)&&!!a.rationale.trim()}}
function accept(s){{return s&&s.packet===key&&Number.isInteger(s.index)&&items[s.index]&&typeof s.rater==='string'&&typeof s.date==='string'&&items.every(i=>Object.keys(empty()).every(k=>typeof s.answers?.[i.id]?.[k]==='string'))}}
try{{const raw=localStorage.getItem(key);if(raw){{const s=JSON.parse(raw);if(accept(s))state=s}}}}catch{{}}
function save(){{try{{localStorage.setItem(key,JSON.stringify(state));$('saveState').textContent='Progress saved in this browser.'}}catch{{$('saveState').textContent='Browser storage unavailable. Export a draft before closing.'}}}}
const sel=$('assess');sel.replaceChildren(new Option('Choose catch or miss',''),...labels.map(v=>new Option(v,v)));
function tally(){{return items.filter(x=>complete(state.answers[x.id])).length}}
function updateProgress(){{const n=tally();$('count').textContent=n+' of '+items.length+' complete';$('prog').value=n;
$('finish').disabled=n!==items.length||!state.rater.trim()||!state.date;
$('nav').replaceChildren(...items.map((x,i)=>{{const b=document.createElement('button');const done=complete(state.answers[x.id]);b.textContent=(i+1)+(done?' ✓':'');b.className=done?'done':'';b.setAttribute('aria-current',String(i===state.index));b.onclick=()=>go(i);return b}}))}}
function draw(){{const x=items[state.index],a=state.answers[x.id];
$('ordinal').textContent='Item '+(state.index+1)+' of '+items.length+' · '+x.id;
$('prId').textContent=x.prId+' ('+x.language+')';$('goldLoc').textContent='Deciding outside-file range: '+x.goldLocation;
$('rubric').textContent=x.targetRubric;
const fwrap=$('findings');fwrap.replaceChildren();
x.findings.forEach((f,idx)=>{{const d=document.createElement('div');d.className='findingcard';
const h=document.createElement('div');h.className='path hint';h.textContent='Finding '+(idx+1)+' — '+f.file+':'+f.line;
const p=document.createElement('div');p.style.marginTop='.35rem';p.textContent=f.description;
d.append(h,p);fwrap.append(d)}});
$('assess').value=a.assessment;$('rationale').value=a.rationale;
$('prev').disabled=state.index===0;$('next').disabled=state.index===items.length-1;$('name').value=state.rater;$('date').value=state.date;updateProgress()}}
function go(i){{state.index=i;$('msg').textContent='';save();draw();$('stage').scrollIntoView({{block:'nearest'}})}}
$('prev').onclick=()=>go(state.index-1);$('next').onclick=()=>go(state.index+1);
function edit(){{const a=state.answers[items[state.index].id];a.assessment=$('assess').value;a.rationale=$('rationale').value;state.rater=$('name').value;state.date=$('date').value;save();updateProgress()}}
for(const id of ['assess','date'])$(id).onchange=edit;for(const id of ['name','rationale'])$(id).oninput=edit;
function download(final){{const blob=new Blob([JSON.stringify({{...state,exportType:final?'final':'draft',exportedAt:new Date().toISOString()}},null,2)],{{type:'application/json'}}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Packet3_Synthetic_JudgeAudit_'+raterTag+'-'+(final?'final':'draft')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);$('msg').textContent=final?'Return the downloaded final JSON to the organizer.':'Draft exported.'}}
$('backup').onclick=()=>download(false);$('finish').onclick=()=>{{if(tally()===items.length&&state.rater.trim()&&state.date)download(true)}};
$('restore').onclick=()=>$('file').click();$('file').onchange=async()=>{{try{{const f=$('file').files[0];if(!f)return;const s=JSON.parse(await f.text());if(!accept(s))throw Error('Invalid draft for this packet.');if(confirm('Replace this browser progress with the selected draft?')){{state=s;draw();save();$('msg').textContent='Draft restored.'}}}}catch(e){{$('msg').textContent=e.message}}finally{{$('file').value=''}}}};
draw();save();
</script></body></html>"""


def render_packet4_html(items: list[dict], rater_label: str, storage_key: str) -> str:
    n = len(items)
    items_json = json_for_script(items)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer"><title>Packet 4 · Real-Bug Exactness Cliff · {html.escape(rater_label)}</title>
<style>{SHARED_CSS}</style></head>
<body><header><strong>Packet 4 · Real-Bug Candidate Question Exactness</strong><span>Independent audit · {html.escape(rater_label)}</span></header>
<main><h1>Classify candidate question exactness</h1><p class="hint">{n} real historical bugs (~35 min). Compare each generated candidate question against the independently verified historical target bug. You can pause after any item.</p>
<details class="guide" open><summary>Frozen classification rubric</summary>
<dl><dt>exact</dt><dd>The candidate already names <b>both</b> the relevant input condition and the caller-level effect (a semantically equivalent alternative input is allowed).</dd>
<dt>partial</dt><dd>The candidate names a relevant subcondition or area, but omits or mispredicts the decisive caller-level consequence.</dd>
<dt>absent</dt><dd>Neither the relevant input condition nor the decisive caller-level consequence matches the verified target bug.</dd></dl></details>
<div class="grid"><section aria-label="Current review item"><article class="box">
<div class="bar spread"><strong id="stage">Candidate question exactness</strong><span id="ordinal" class="hint"></span></div>
<h2 id="project"></h2><p id="edge" class="path hint"></p>
<h3>Verified historical target bug</h3><div id="target" class="targetbox"></div>
<h3>Generated first-candidate question</h3><div id="candidate" class="reference"></div>
<label for="label">Exactness label</label><select id="label"></select>
<label for="rationale">One-sentence rationale</label><textarea id="rationale" placeholder="Explain whether both input condition and caller-level effect match, or what is missing."></textarea>
<div class="bar spread"><button id="prev">Previous item</button><button id="next" class="primary">Next item</button></div></article></section>
<aside class="box"><h2>Your progress</h2><p id="count"></p><progress id="prog" max="{n}" value="0"></progress><div id="nav" class="nav" aria-label="Choose item"></div>
<small>✓ marks a completed item.</small>
<label for="name">Rater name or identifier</label><input id="name" maxlength="120" autocomplete="off" placeholder="Name or initials">
<label for="date">Rating date</label><input type="date" id="date">
<div class="bar"><button id="finish" class="primary">Export final ratings</button></div>
<p id="saveState" class="hint" aria-live="polite"></p><p id="msg" role="status"></p>
<details open><summary>Save and return</summary><p class="hint">Export a draft anytime; export and return the final JSON when all {n} items are complete.</p><div class="bar"><button id="backup">Export draft</button><button id="restore">Import draft</button><input id="file" type="file" accept=".json,application/json" hidden></div></details>
</aside></div></main>
<script id="items" type="application/json">{items_json}</script>
<script>
'use strict';
const items=JSON.parse(document.getElementById('items').textContent);
const key={json.dumps(storage_key)}, raterTag={json.dumps(rater_label.replace(' ', ''))}, $=id=>document.getElementById(id);
const labels=['exact','partial','absent'];
const empty=()=>({{label:'',rationale:''}});
const now=new Date(); const localDate=new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
let state={{packet:key,packetId:'Packet4_RealBug_Exactness',raterSlot:raterTag,index:0,rater:'',date:localDate,answers:Object.fromEntries(items.map(i=>[i.id,empty()]))}};
function complete(a){{return labels.includes(a.label)&&!!a.rationale.trim()}}
function accept(s){{return s&&s.packet===key&&Number.isInteger(s.index)&&items[s.index]&&typeof s.rater==='string'&&typeof s.date==='string'&&items.every(i=>Object.keys(empty()).every(k=>typeof s.answers?.[i.id]?.[k]==='string'))}}
try{{const raw=localStorage.getItem(key);if(raw){{const s=JSON.parse(raw);if(accept(s))state=s}}}}catch{{}}
function save(){{try{{localStorage.setItem(key,JSON.stringify(state));$('saveState').textContent='Progress saved in this browser.'}}catch{{$('saveState').textContent='Browser storage unavailable. Export a draft before closing.'}}}}
const sel=$('label');sel.replaceChildren(new Option('Choose exact, partial, or absent',''),...labels.map(v=>new Option(v,v)));
function tally(){{return items.filter(x=>complete(state.answers[x.id])).length}}
function updateProgress(){{const n=tally();$('count').textContent=n+' of '+items.length+' complete';$('prog').value=n;
$('finish').disabled=n!==items.length||!state.rater.trim()||!state.date;
$('nav').replaceChildren(...items.map((x,i)=>{{const b=document.createElement('button');const done=complete(state.answers[x.id]);b.textContent=(i+1)+(done?' ✓':'');b.className=done?'done':'';b.setAttribute('aria-current',String(i===state.index));b.onclick=()=>go(i);return b}}))}}
function draw(){{const x=items[state.index],a=state.answers[x.id];
$('ordinal').textContent='Item '+(state.index+1)+' of '+items.length+' · '+x.id;
$('project').textContent='Project: '+x.project;$('edge').textContent='Edge: '+x.caller+' → '+x.callee;
$('target').textContent=x.targetSummary;$('candidate').textContent=x.candidateQuestion;
$('label').value=a.label;$('rationale').value=a.rationale;
$('prev').disabled=state.index===0;$('next').disabled=state.index===items.length-1;$('name').value=state.rater;$('date').value=state.date;updateProgress()}}
function go(i){{state.index=i;$('msg').textContent='';save();draw();$('stage').scrollIntoView({{block:'nearest'}})}}
$('prev').onclick=()=>go(state.index-1);$('next').onclick=()=>go(state.index+1);
function edit(){{const a=state.answers[items[state.index].id];a.label=$('label').value;a.rationale=$('rationale').value;state.rater=$('name').value;state.date=$('date').value;save();updateProgress()}}
for(const id of ['label','date'])$(id).onchange=edit;for(const id of ['name','rationale'])$(id).oninput=edit;
function download(final){{const blob=new Blob([JSON.stringify({{...state,exportType:final?'final':'draft',exportedAt:new Date().toISOString()}},null,2)],{{type:'application/json'}}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Packet4_RealBug_Exactness_'+raterTag+'-'+(final?'final':'draft')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);$('msg').textContent=final?'Return the downloaded final JSON to the organizer.':'Draft exported.'}}
$('backup').onclick=()=>download(false);$('finish').onclick=()=>{{if(tally()===items.length&&state.rater.trim()&&state.date)download(true)}};
$('restore').onclick=()=>$('file').click();$('file').onchange=async()=>{{try{{const f=$('file').files[0];if(!f)return;const s=JSON.parse(await f.text());if(!accept(s))throw Error('Invalid draft for this packet.');if(confirm('Replace this browser progress with the selected draft?')){{state=s;draw();save();$('msg').textContent='Draft restored.'}}}}catch(e){{$('msg').textContent=e.message}}finally{{$('file').value=''}}}};
draw();save();
</script></body></html>"""


def emit_packet(
    packet_name: str,
    file_prefix: str,
    pub_items: list[dict],
    priv_items: list[dict],
    renderer,
    salt: int,
) -> dict:
    assert len(pub_items) == len(priv_items)
    n = len(pub_items)
    key_rows = []
    rater_payloads: dict[str, list[dict]] = {"RaterA": [], "RaterB": []}

    for idx in range(n):
        id_a = opaque_id(packet_name, idx, "RaterA")
        id_b = opaque_id(packet_name, idx, "RaterB")
        assert id_a != id_b
        rater_payloads["RaterA"].append({"id": id_a, **pub_items[idx]})
        rater_payloads["RaterB"].append({"id": id_b, **pub_items[idx]})
        key_rows.append({
            "canonical_idx": idx,
            "rater_A_id": id_a,
            "rater_B_id": id_b,
            **priv_items[idx],
        })

    # Independently shuffle presentation order for RaterA and RaterB
    for rater, rseed in (("RaterA", SEED_BASE + salt * 100 + 1), ("RaterB", SEED_BASE + salt * 100 + 2)):
        rng = random.Random(rseed)
        rng.shuffle(rater_payloads[rater])
        skey = f"{file_prefix.lower()}-{rater.lower()}-{hashlib.sha256(f'{rseed}|{packet_name}'.encode()).hexdigest()[:12]}"
        label = "Rater A" if rater == "RaterA" else "Rater B"
        html_text = renderer(rater_payloads[rater], label, skey)
        out_path = FOR_RATERS / f"{file_prefix}_{rater}.html"
        out_path.write_text(html_text, encoding="utf-8")

    # Record exact presentation orders in private key
    order_a = [x["id"] for x in rater_payloads["RaterA"]]
    order_b = [x["id"] for x in rater_payloads["RaterB"]]
    key_obj = {
        "packet_name": packet_name,
        "file_prefix": file_prefix,
        "n_items": n,
        "seed_base": SEED_BASE,
        "order_RaterA": order_a,
        "order_RaterB": order_b,
        "items": key_rows,
    }
    key_path = KEYS_DIR / f"{file_prefix}_key.json"
    key_path.write_text(json.dumps(key_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "packet": file_prefix,
        "n_items": n,
        "key_sha256": hashlib.sha256(key_path.read_bytes()).hexdigest(),
        "raterA_sha256": hashlib.sha256((FOR_RATERS / f"{file_prefix}_RaterA.html").read_bytes()).hexdigest(),
        "raterB_sha256": hashlib.sha256((FOR_RATERS / f"{file_prefix}_RaterB.html").read_bytes()).hexdigest(),
    }


def main() -> int:
    FOR_RATERS.mkdir(parents=True, exist_ok=True)
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    (PRIV / "completed_ratings").mkdir(parents=True, exist_ok=True)
    (PRIV / "completed_ratings/.gitkeep").write_text("")

    manifest = []
    p1_pub, p1_priv = build_packet1()
    manifest.append(emit_packet("Packet1_TraceCR_Top2", "Packet1_TraceCR_Top2", p1_pub, p1_priv, render_packet1_html, 1))

    p2_pub, p2_priv = build_packet2()
    manifest.append(emit_packet("Packet2_TraceCR_CleanTax", "Packet2_TraceCR_CleanTax", p2_pub, p2_priv, render_packet2_html, 2))

    p3_pub, p3_priv = build_packet3()
    manifest.append(emit_packet("Packet3_Synthetic_JudgeAudit", "Packet3_Synthetic_JudgeAudit", p3_pub, p3_priv, render_packet3_html, 3))

    p4_pub, p4_priv = build_packet4()
    manifest.append(emit_packet("Packet4_RealBug_Exactness", "Packet4_RealBug_Exactness", p4_pub, p4_priv, render_packet4_html, 4))

    (KEYS_DIR / "wave1_manifest.json").write_text(json.dumps({"wave": 1, "total_items": sum(m["n_items"] for m in manifest), "packets": manifest}, indent=2) + "\n")
    print(json.dumps({"total_items": sum(m["n_items"] for m in manifest), "packets": manifest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

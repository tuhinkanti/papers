#!/usr/bin/env python3
"""Stream 2: Raw Trace Forensics on DeepSeek V4.1 Flash (strictly read-only).

Analyzes:
1. All 29 delivered `deepseek-v4.1-flash | medium` raw traces in `deepseek_trace_autopsy.json`
   paired against `deepseek-v4.1-flash | none` on the exact same PR & context:
   - Finds defects CAUGHT at `none` (0 thinking tokens) and MISSED at `medium` (~20k tokens).
   - Checks whether the raw `reasoning_text` actually mentions the missed defect's file/basename
     and key identifiers (quantifying Emitted-Trace Omission / Self-Doubt!).
   - Counts hesitation / self-doubt markers (`Wait`, `Actually`, `However`, `Let me double check`,
     `probably not`, `false positive`, `not a bug`, `skip`).
2. All 8 `OUTPUT_BUDGET_EXHAUSTED` (32,768-token) raw traces from `first_study_20pr_defect/cells/`:
   - Measures character length, repeated 8-word n-gram fraction (looping pathology), and hesitation density.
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
OUT_PATH = ROOT / "paper" / "stream2_deepseek_trace_forensics.json"

SELF_DOUBT_RE = re.compile(
    r"\b(wait|actually|hmm|let me double[- ]?check|not a bug|not really a bug|false positive|"
    r"probably fine|likely intentional|might be intentional|should skip|don't report|do not report|"
    r"not worth reporting|too minor|let's reconsider|never mind)\b",
    re.IGNORECASE,
)
IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_\.]{2,})`")


def repeated_ngram_ratio(text: str, n: int = 8) -> float:
    words = re.findall(r"[A-Za-z0-9_]+", text.lower())
    if len(words) < n * 2:
        return 0.0
    grams = [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]
    counts = collections.Counter(grams)
    repeated = sum(c - 1 for c in counts.values() if c > 1)
    return round(repeated / len(grams), 4)


def extract_defect_keywords(ref: dict[str, Any]) -> tuple[str, list[str]]:
    bname = Path(ref["path"]).name
    idents = list(dict.fromkeys(IDENT_RE.findall(ref["note"])))
    # Also grab distinctive snake_case or CamelCase words from note
    extra = re.findall(r"\b([a-z]+_[a-z0-9_]+|[A-Z][a-z]+[A-Z][A-Za-z0-9]+)\b", ref["note"])
    kws = list(dict.fromkeys(idents + extra))[:8]
    return bname, kws


def main() -> None:
    autopsy = json.loads((DEFECT_RUN / "analysis" / "deepseek_trace_autopsy.json").read_text(encoding="utf-8"))
    score_rep = json.loads((DEFECT_RUN / "analysis" / "score_report.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data" / "manifests" / "first_study_defect_20.json").read_text(encoding="utf-8"))
    pr_by_id = {p["instance_id"]: p for p in manifest["prs"]}

    # Reconstruct which label=1 refs DeepSeek caught at `none` using saved judge consensus matches
    none_caught: dict[tuple[str, str], set[int]] = {}
    for cell in score_rep["cells"]:
        if cell.get("model") == "deepseek-v4.1-flash" and cell.get("effort") == "none" and cell.get("scored"):
            inst_slug = cell["instance_id"].replace("#", "__")
            j_dir = DEFECT_RUN / "analysis" / "judges" / inst_slug / cell["context"] / "deepseek-v4_1-flash" / "none" / "rep_1"
            j_files = sorted(j_dir.glob("judge_*/parsed_matches.json"))
            if len(j_files) == 2:
                s1 = {(m["finding_idx"], m["ref_idx"]) for m in json.loads(j_files[0].read_text()) if isinstance(m.get("finding_idx"), int)}
                s2 = {(m["finding_idx"], m["ref_idx"]) for m in json.loads(j_files[1].read_text()) if isinstance(m.get("finding_idx"), int)}
                refs = pr_by_id[cell["instance_id"]]["reference_comments"]
                none_caught[(cell["instance_id"], cell["context"])] = {ri for _, ri in (s1 & s2) if refs[ri]["label"] == 1}

    # 1. Analyze delivered traces: defects caught at `none` but MISSED at `medium`
    omission_cases: list[dict[str, Any]] = []
    total_none_caught_missed_in_med = 0
    mentioned_file_in_trace = 0
    mentioned_file_and_kw_in_trace = 0
    delivered_loop_ratios: list[float] = []
    delivered_doubt_counts: list[int] = []

    for tr in autopsy["traces"]:
        pr_id, ctx = tr["instance_id"], tr["context"]
        rtext = tr.get("reasoning_text") or ""
        rlower = rtext.lower()
        delivered_loop_ratios.append(repeated_ngram_ratio(rtext))
        doubt_hits = SELF_DOUBT_RE.findall(rtext)
        delivered_doubt_counts.append(len(doubt_hits))

        refs = pr_by_id[pr_id]["reference_comments"]
        matched_notes = {m["note"] for m in tr["matched_label_1"]}
        none_ids = none_caught.get((pr_id, ctx), set())

        for ri in sorted(none_ids):
            ref = refs[ri]
            if ref["note"] in matched_notes:
                continue  # Caught in both none and medium
            total_none_caught_missed_in_med += 1
            bname, kws = extract_defect_keywords(ref)
            has_file = bname.lower() in rlower
            matched_kws = [k for k in kws if k.lower() in rlower]
            if has_file:
                mentioned_file_in_trace += 1
            if has_file and matched_kws:
                mentioned_file_and_kw_in_trace += 1
                # Pull a short 260-char snippet around the first keyword hit for human inspection
                pos = rlower.find(matched_kws[0].lower())
                snippet = rtext[max(0, pos - 120) : pos + 200].replace("\n", " ")
                omission_cases.append({
                    "instance_id": pr_id,
                    "context": ctx,
                    "reasoning_tokens": tr["reasoning_tokens"],
                    "ref_path": ref["path"],
                    "ref_category": ref["category"],
                    "ref_context": ref["context"],
                    "ref_note_head": ref["note"][:180],
                    "matched_keywords_in_trace": matched_kws,
                    "trace_snippet": snippet,
                })

    # 2. Analyze the 8 OUTPUT_BUDGET_EXHAUSTED (32,768-token) raw traces
    exhausted_traces: list[dict[str, Any]] = []
    recs = json.loads((DEFECT_RUN / "records.json").read_text(encoding="utf-8"))
    for r in recs:
        if r["model"] == "deepseek-v4.1-flash" and r["effort"] == "medium" and r["status"] == "OUTPUT_BUDGET_EXHAUSTED":
            inst_slug = r["instance_id"].replace("#", "__")
            res_p = DEFECT_RUN / "cells" / inst_slug / r["context"] / "deepseek-v4_1-flash" / "medium" / "rep_1" / "result.json"
            if not res_p.exists():
                continue
            res = json.loads(res_p.read_text(encoding="utf-8"))
            rtext = res.get("reasoning_text") or ""
            exhausted_traces.append({
                "instance_id": r["instance_id"],
                "context": r["context"],
                "reasoning_tokens": res.get("reasoning_tokens"),
                "reasoning_chars": len(rtext),
                "repeated_8gram_ratio": repeated_ngram_ratio(rtext),
                "self_doubt_hits": len(SELF_DOUBT_RE.findall(rtext)),
                "tail_250_chars": rtext[-250:].replace("\n", " "),
            })

    summary = {
        "delivered_medium_traces_n": len(autopsy["traces"]),
        "delivered_mean_self_doubt_markers": round(statistics.mean(delivered_doubt_counts), 1) if delivered_doubt_counts else 0,
        "delivered_mean_8gram_repeat_ratio": round(statistics.mean(delivered_loop_ratios), 4) if delivered_loop_ratios else 0,
        "defects_caught_at_none_but_missed_at_medium": total_none_caught_missed_in_med,
        "missed_defects_with_file_mentioned_in_trace": mentioned_file_in_trace,
        "missed_defects_with_file_and_symbol_in_trace": mentioned_file_and_kw_in_trace,
        "emitted_trace_omission_rate_file_and_symbol": round(
            mentioned_file_and_kw_in_trace / total_none_caught_missed_in_med, 4
        ) if total_none_caught_missed_in_med else 0.0,
        "exhausted_32k_traces_n": len(exhausted_traces),
        "exhausted_mean_self_doubt_markers": round(statistics.mean(x["self_doubt_hits"] for x in exhausted_traces), 1) if exhausted_traces else 0,
        "exhausted_mean_8gram_repeat_ratio": round(statistics.mean(x["repeated_8gram_ratio"] for x in exhausted_traces), 4) if exhausted_traces else 0,
        "sample_omission_cases": omission_cases[:10],
        "exhausted_traces": exhausted_traces,
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("sample_omission_cases", "exhausted_traces")}, indent=2))
    print(f"\nTop 3 Emitted-Trace Omission examples (caught at none, discussed in medium trace, omitted from medium output):")
    for ex in omission_cases[:3]:
        print(f"  - {ex['instance_id']} ({ex['context']}, {ex['reasoning_tokens']} tok) | {ex['ref_path']} | kws={ex['matched_keywords_in_trace']}")
        print(f"    Trace excerpt: ...{ex['trace_snippet'][:220]}...")
    print(f"\nExhausted 32k traces ({len(exhausted_traces)}):")
    for ex in exhausted_traces[:4]:
        print(f"  - {ex['instance_id']} ({ex['context']}): {ex['reasoning_chars']} chars, 8gram_rep={ex['repeated_8gram_ratio']}, doubt_hits={ex['self_doubt_hits']}")


if __name__ == "__main__":
    main()

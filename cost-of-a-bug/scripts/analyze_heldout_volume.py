#!/usr/bin/env python3
"""Stream 1: Volume-Controlled Recall@k, Precision, Traps, and High-Only Catch Breakdown
on the 768-cell TraceCR-heldout study (strictly read-only over saved receipts).

Tests whether high-effort recall gains persist when finding counts are matched:
- `order`: `high` truncated to `k = len(low)` in emitted order
- `severity`: `high` truncated to `k = len(low)` sorted by severity
- `random_asymmetric`: exact hypergeometric expectation with `high` truncated to
  `k = min(len(low), len(high))` while keeping `low` untrimmed
  (reported in Paper 1 Table 3 / Figure 1, matching the `order` and `severity` rule)
- `random_symmetric`: exact hypergeometric expectation with both `low` and `high`
  truncated uniformly at random (without replacement) to `k = min(len(low), len(high))`
"""
from __future__ import annotations

import collections
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
HELDOUT = REPO_ROOT / "experiments" / "heldout_16pr"
OUT_PATH = REPO_ROOT / "summaries" / "stream1_volume_controlled.json"

SEV_RANK = {"high": 0, "medium": 1, "low": 2}


def expected_random_recall(cell: dict[str, Any], k: int) -> float:
    """Exact expected recall of a uniform random k-subset of findings (without replacement).

    For each ground-truth positive reference r matched by m_r distinct findings out of n
    total findings, P(r matched) = 1 - C(n - m_r, k) / C(n, k) (or 1 if k >= n or n - m_r < k).
    """
    n = len(cell["findings"])
    denom = cell["total_pos"]
    if denom == 0 or n == 0 or k <= 0:
        return 0.0
    if k >= n:
        return len(cell["pos_refs"]) / denom
    ref_counts: dict[int, int] = collections.Counter(cell["f_to_pos"].values())
    total_ways = math.comb(n, k)
    exp_hits = 0.0
    for m_r in ref_counts.values():
        if n - m_r < k:
            exp_hits += 1.0
        else:
            exp_hits += 1.0 - math.comb(n - m_r, k) / total_ways
    return exp_hits / denom


def repo_bootstrap(values: dict[str, float], repos: dict[str, str], n_boot: int = 10000, seed: int = 40731) -> dict[str, Any]:
    clusters: dict[str, list[float]] = collections.defaultdict(list)
    for pr, v in values.items():
        if v is not None:
            clusters[repos[pr]].append(v)
    if not clusters:
        return {"mean": None, "ci95": None, "pr_count": 0}
    names = sorted(clusters)

    def est(draw: list[str]) -> float:
        return sum(sum(clusters[k]) for k in draw) / sum(len(clusters[k]) for k in draw)

    rng = random.Random(seed)
    boots = sorted(est(rng.choices(names, k=len(names))) for _ in range(n_boot))
    return {
        "mean": round(est(names), 4),
        "ci95": [round(boots[250], 4), round(boots[9749], 4)],
        "pr_count": sum(len(v) for v in clusters.values()),
    }


def main() -> None:
    lock = json.loads((HELDOUT / "lock.json").read_text(encoding="utf-8"))
    prs = {p["instance_id"]: p for p in json.loads((HELDOUT / "cohort.json").read_text(encoding="utf-8"))}
    repos = {pid: p["repo"] for pid, p in prs.items()}

    # Load all delivered + graded cells
    cells: dict[tuple[str, str, str, str, int], dict[str, Any]] = {}
    for r in lock["schedule"]:
        p = HELDOUT / "cells" / r["pr"].replace("#", "__") / r["model"] / r["context"] / r["effort"] / str(r["rep"])
        rec = json.loads((p / "record.json").read_text(encoding="utf-8"))
        g_p = p / "grade" / "matches.json"
        g = json.loads(g_p.read_text(encoding="utf-8")) if g_p.exists() else None
        if rec["status"] == "DELIVERED" and g and g.get("status") == "OK":
            refs = prs[r["pr"]]["reference_comments"]
            findings = rec.get("findings") or []
            # Map finding_idx -> matched ref_idx (and whether label==1 or label==0)
            f_to_pos = {
                m["finding_idx"]: m["ref_idx"]
                for m in g["matches"]
                if refs[m["ref_idx"]]["label"] == 1
            }
            f_to_neg = {
                m["finding_idx"]: m["ref_idx"]
                for m in g["matches"]
                if refs[m["ref_idx"]]["label"] == 0
            }
            cells[(r["model"], r["pr"], r["context"], r["effort"], r["rep"])] = {
                "findings": findings,
                "f_to_pos": f_to_pos,
                "f_to_neg": f_to_neg,
                "pos_refs": set(f_to_pos.values()),
                "neg_refs": set(f_to_neg.values()),
                "total_pos": sum(1 for x in refs if x["label"] == 1),
            }

    models = ["gpt-6.2-sol", "gpt-6-luna", "gemini-4-neon", "gemini-4-hydrogen"]
    contexts = ["diff", "relevant", "control"]
    report: dict[str, Any] = {}

    for m in models:
        m_out: dict[str, Any] = {"by_context": {}, "high_only_vs_low_only": {}}
        cat_hi = collections.Counter()
        cat_lo = collections.Counter()
        ctx_hi = collections.Counter()
        ctx_lo = collections.Counter()
        hum_hi = collections.Counter()
        hum_lo = collections.Counter()

        for ctx in contexts:
            raw_delta: dict[str, float] = {}
            at_k_order_delta: dict[str, float] = {}
            at_k_sev_delta: dict[str, float] = {}
            at_k_rand_sym_delta: dict[str, float] = {}
            at_k_rand_asym_delta: dict[str, float] = {}
            prec_lo_list: list[float] = []
            prec_hi_list: list[float] = []
            trap_lo_tot = 0
            trap_hi_tot = 0
            f_lo_tot = 0
            f_hi_tot = 0
            tp_lo_tot = 0
            tp_hi_tot = 0
            tp_hi_at_k_order = 0
            tp_hi_at_k_sev = 0

            for pr_id, pr in prs.items():
                refs = pr["reference_comments"]
                d_raw, d_ord, d_sev, d_rand_sym, d_rand_asym = [], [], [], [], []
                for rep in (1, 2):
                    lo = cells.get((m, pr_id, ctx, "low", rep))
                    hi = cells.get((m, pr_id, ctx, "high", rep))
                    if not lo or not hi:
                        continue
                    denom = lo["total_pos"]
                    k = len(lo["findings"])
                    k_min = min(len(lo["findings"]), len(hi["findings"]))

                    # 1. Full high vs low
                    r_lo = len(lo["pos_refs"]) / denom
                    r_hi = len(hi["pos_refs"]) / denom
                    d_raw.append(r_hi - r_lo)

                    # 2. High truncated to k findings in emitted order
                    hi_ord_refs = {hi["f_to_pos"][i] for i in range(min(k, len(hi["findings"]))) if i in hi["f_to_pos"]}
                    d_ord.append(len(hi_ord_refs) / denom - r_lo)

                    # 3. High truncated to k findings sorted by severity (high > medium > low, stable tie-break by order)
                    sev_idxs = sorted(
                        range(len(hi["findings"])),
                        key=lambda i: (SEV_RANK.get(str(hi["findings"][i].get("severity", "")).lower(), 3), i),
                    )[:k]
                    hi_sev_refs = {hi["f_to_pos"][i] for i in sev_idxs if i in hi["f_to_pos"]}
                    d_sev.append(len(hi_sev_refs) / denom - r_lo)

                    # 4. Exact hypergeometric random selection at k_min = min(len(lo), len(hi))
                    #    Symmetric: both low and high evaluated at k_min (reported in Paper 1 Table 3)
                    #    Asymmetric: high evaluated at k_min, low untrimmed
                    r_hi_rand = expected_random_recall(hi, k_min)
                    r_lo_rand = expected_random_recall(lo, k_min)
                    d_rand_sym.append(r_hi_rand - r_lo_rand)
                    d_rand_asym.append(r_hi_rand - r_lo)

                    f_lo_tot += len(lo["findings"])
                    f_hi_tot += len(hi["findings"])
                    tp_lo_tot += len(lo["pos_refs"])
                    tp_hi_tot += len(hi["pos_refs"])
                    tp_hi_at_k_order += len(hi_ord_refs)
                    tp_hi_at_k_sev += len(hi_sev_refs)
                    trap_lo_tot += len(lo["neg_refs"])
                    trap_hi_tot += len(hi["neg_refs"])

                    if lo["findings"]:
                        prec_lo_list.append(len(lo["pos_refs"]) / len(lo["findings"]))
                    if hi["findings"]:
                        prec_hi_list.append(len(hi["pos_refs"]) / len(hi["findings"]))

                    # Breakdown of high_only vs low_only catches
                    for ri in hi["pos_refs"] - lo["pos_refs"]:
                        cat_hi[refs[ri]["category"]] += 1
                        ctx_hi[refs[ri]["context"]] += 1
                        hum_hi["human" if not refs[ri].get("is_ai_comment", True) else "ai"] += 1
                    for ri in lo["pos_refs"] - hi["pos_refs"]:
                        cat_lo[refs[ri]["category"]] += 1
                        ctx_lo[refs[ri]["context"]] += 1
                        hum_lo["human" if not refs[ri].get("is_ai_comment", True) else "ai"] += 1

                if d_raw:
                    raw_delta[pr_id] = statistics.mean(d_raw)
                    at_k_order_delta[pr_id] = statistics.mean(d_ord)
                    at_k_sev_delta[pr_id] = statistics.mean(d_sev)
                    at_k_rand_sym_delta[pr_id] = statistics.mean(d_rand_sym)
                    at_k_rand_asym_delta[pr_id] = statistics.mean(d_rand_asym)

            m_out["by_context"][ctx] = {
                "full_effort_delta_recall": repo_bootstrap(raw_delta, repos),
                "volume_matched_order_delta_recall": repo_bootstrap(at_k_order_delta, repos),
                "volume_matched_severity_delta_recall": repo_bootstrap(at_k_sev_delta, repos),
                "volume_matched_random_symmetric_delta_recall": repo_bootstrap(at_k_rand_sym_delta, repos),
                "volume_matched_random_asymmetric_delta_recall": repo_bootstrap(at_k_rand_asym_delta, repos),
                "low_total_findings": f_lo_tot,
                "high_total_findings": f_hi_tot,
                "finding_volume_ratio_hi_over_lo": round(f_hi_tot / f_lo_tot, 2) if f_lo_tot else None,
                "low_pooled_raw_precision": round(tp_lo_tot / f_lo_tot, 4) if f_lo_tot else None,
                "high_pooled_raw_precision": round(tp_hi_tot / f_hi_tot, 4) if f_hi_tot else None,
                "high_at_k_sev_tp_vs_low_tp": [tp_hi_at_k_sev, tp_lo_tot],
                "low_label0_traps": trap_lo_tot,
                "high_label0_traps": trap_hi_tot,
                "low_trap_rate": round(trap_lo_tot / f_lo_tot, 4) if f_lo_tot else None,
                "high_trap_rate": round(trap_hi_tot / f_hi_tot, 4) if f_hi_tot else None,
            }

        m_out["high_only_vs_low_only"] = {
            "by_granularity": {
                k: {"high_only": ctx_hi[k], "low_only": ctx_lo[k], "net": ctx_hi[k] - ctx_lo[k]}
                for k in ("Diff Level", "File Level", "Repo Level")
            },
            "by_category": {
                k: {"high_only": cat_hi[k], "low_only": cat_lo[k], "net": cat_hi[k] - cat_lo[k]}
                for k in sorted(set(cat_hi) | set(cat_lo))
            },
            "by_origin": {
                k: {"high_only": hum_hi[k], "low_only": hum_lo[k], "net": hum_hi[k] - hum_lo[k]}
                for k in ("human", "ai")
            },
        }
        report[m] = m_out

    OUT_PATH.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    for m, d in report.items():
        print(f"\n==================== {m} ====================")
        for ctx, s in d["by_context"].items():
            f_d = s["full_effort_delta_recall"]
            o_d = s["volume_matched_order_delta_recall"]
            sv_d = s["volume_matched_severity_delta_recall"]
            rs_d = s["volume_matched_random_symmetric_delta_recall"]
            ra_d = s["volume_matched_random_asymmetric_delta_recall"]
            print(
                f"  {ctx:8s} | vol={s['finding_volume_ratio_hi_over_lo']}x ({s['low_total_findings']}->{s['high_total_findings']}) "
                f"| full ΔR={100*f_d['mean']:+5.2f}pp [{100*f_d['ci95'][0]:+5.2f},{100*f_d['ci95'][1]:+5.2f}] "
                f"| @k(ord) ΔR={100*o_d['mean']:+5.2f}pp [{100*o_d['ci95'][0]:+5.2f},{100*o_d['ci95'][1]:+5.2f}] "
                f"| @k(sev) ΔR={100*sv_d['mean']:+5.2f}pp [{100*sv_d['ci95'][0]:+5.2f},{100*sv_d['ci95'][1]:+5.2f}] "
                f"| @k(rand-sym) ΔR={100*rs_d['mean']:+5.2f}pp [{100*rs_d['ci95'][0]:+5.2f},{100*rs_d['ci95'][1]:+5.2f}] "
                f"| @k(rand-asym) ΔR={100*ra_d['mean']:+5.2f}pp "
                f"| rawP: {100*s['low_pooled_raw_precision']:.1f}%->{100*s['high_pooled_raw_precision']:.1f}% "
                f"| traps: {s['low_label0_traps']}->{s['high_label0_traps']}"
            )
        print("  Net (high_only - low_only) by granularity:", d["high_only_vs_low_only"]["by_granularity"])
        print("  Net (high_only - low_only) by category:", d["high_only_vs_low_only"]["by_category"])


if __name__ == "__main__":
    main()

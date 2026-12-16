"""Reusable inter-rater agreement (Cohen's kappa, weighted kappa, confusion matrix) and
unblinded breakdown scorer for Wave-1 (and Wave-2) human packets.

Usage:
  python3 -B score_kappa.py \
      --key keys/Packet1_TraceCR_Top2_key.json \
      --rater-a completed_ratings/Packet1_TraceCR_Top2_RaterA-final.json \
      --rater-b completed_ratings/Packet1_TraceCR_Top2_RaterB-final.json \
      [--out results_packet1.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

PACKET_FIELDS: dict[str, list[tuple[str, list[str], bool]]] = {
    # packet_name -> [(field_name, ordered_categories, is_ordinal), ...]
    "Packet1_TraceCR_Top2": [
        ("validity", ["valid defect", "valid minor suggestion", "incorrect", "insufficient evidence"], False),
        ("priority", ["P0", "P1", "P2", "P3", "uncertain", "N/A"], True),
        ("match", ["same issue", "different issue", "uncertain"], False),
    ],
    "Packet2_TraceCR_CleanTax": [
        ("classification", ["TRUE_DEFECT", "NITPICK", "FALSE_POSITIVE", "INSUFFICIENT_EVIDENCE"], False),
        ("priority", ["P0", "P1", "P2", "P3", "N/A"], True),
    ],
    "Packet3_Synthetic_JudgeAudit": [
        ("assessment", ["catch", "miss"], False),
    ],
    "Packet4_RealBug_Exactness": [
        ("label", ["exact", "partial", "absent"], True),
    ],
}


def cohen_kappa(pairs: list[tuple[str, str]], categories: list[str], weighted: str | None = None) -> dict[str, Any]:
    n = len(pairs)
    if n == 0:
        return {"n": 0, "agreement": None, "kappa": None}
    cats = list(categories)
    for a, b in pairs:
        if a not in cats:
            cats.append(a)
        if b not in cats:
            cats.append(b)
    idx = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    mat = [[0] * k for _ in range(k)]
    for a, b in pairs:
        mat[idx[a]][idx[b]] += 1

    agree = sum(mat[i][i] for i in range(k)) / n
    row_tot = [sum(mat[i]) for i in range(k)]
    col_tot = [sum(mat[i][j] for i in range(k)) for j in range(k)]

    if weighted is None:
        po = agree
        pe = sum(row_tot[i] * col_tot[i] for i in range(k)) / (n * n)
        kap = 1.0 if (1.0 - pe) == 0 else (po - pe) / (1.0 - pe)
    else:
        denom = max(1, k - 1)
        w = [[0.0] * k for _ in range(k)]
        for i in range(k):
            for j in range(k):
                d = abs(i - j) / denom
                w[i][j] = d if weighted == "linear" else d * d
        obs_d = sum(w[i][j] * mat[i][j] for i in range(k) for j in range(k)) / n
        exp_d = sum(w[i][j] * row_tot[i] * col_tot[j] for i in range(k) for j in range(k)) / (n * n)
        kap = 1.0 if exp_d == 0 else 1.0 - (obs_d / exp_d)

    conf = {cats[i]: {cats[j]: mat[i][j] for j in range(k) if mat[i][j]} for i in range(k) if any(mat[i])}
    return {"n": n, "agreement": round(agree, 4), "kappa": round(kap, 4), "confusion": conf}


def score(key_path: Path, ra_path: Path, rb_path: Path | None = None, prior17_a: Path | None = None) -> dict[str, Any]:
    key = json.loads(key_path.read_text())
    ra = json.loads(ra_path.read_text())
    if prior17_a is not None:
        p17 = json.loads(prior17_a.read_text())["answers"]
        merged_a = dict(ra["answers"])
        for row in key["items"]:
            if row.get("in_prior_17_luna_audit") and row["rater_A_id"] not in merged_a:
                merged_a[row["rater_A_id"]] = p17[row["prior_rater_A_id"]]
        ra = {**ra, "answers": merged_a, "merged_prior_17": True}
    rb = json.loads(rb_path.read_text()) if rb_path else None

    pname = key["packet_name"]
    fields = PACKET_FIELDS.get(pname)
    if not fields:
        # Generic fallback: infer string fields from first answer
        sample_a = next(iter(ra["answers"].values()))
        fields = [(k, sorted({v.get(k, "") for v in ra["answers"].values()}), False) for k in sample_a if k not in ("evidence", "rationale", "reason", "why")]

    out: dict[str, Any] = {
        "packet_name": pname,
        "n_items": key["n_items"],
        "rater_A": {"name": ra.get("rater"), "date": ra.get("date"), "exportType": ra.get("exportType")},
        "rater_B": {"name": rb.get("rater"), "date": rb.get("date"), "exportType": rb.get("exportType")} if rb else None,
        "fields": {},
        "unblinded_by_stratum": {},
        "disagreements": [],
    }

    for fname, cats, is_ord in fields:
        pairs = []
        dist_a: Counter = Counter()
        dist_b: Counter = Counter()
        for row in key["items"]:
            va = ra["answers"][row["rater_A_id"]][fname]
            dist_a[va] += 1
            if rb:
                vb = rb["answers"][row["rater_B_id"]][fname]
                dist_b[vb] += 1
                pairs.append((va, vb))
                if va != vb:
                    out["disagreements"].append({
                        "canonical_idx": row["canonical_idx"],
                        "field": fname,
                        "rater_A_id": row["rater_A_id"],
                        "rater_B_id": row["rater_B_id"],
                        "rater_A_val": va,
                        "rater_B_val": vb,
                        "meta": {k: v for k, v in row.items() if k not in ("canonical_idx", "rater_A_id", "rater_B_id")},
                    })
        fres: dict[str, Any] = {"dist_A": dict(dist_a)}
        if rb:
            fres["dist_B"] = dict(dist_b)
            fres["unweighted"] = cohen_kappa(pairs, cats, weighted=None)
            if is_ord:
                fres["linear_weighted"] = cohen_kappa(pairs, cats, weighted="linear")
                fres["quadratic_weighted"] = cohen_kappa(pairs, cats, weighted="quadratic")
            # For Packet 1/2 priority, also compute ordinal kappa restricted to items both rated as defect (P0-P3)
            if fname == "priority":
                p_sub = [(a, b) for a, b in pairs if a in ("P0", "P1", "P2", "P3") and b in ("P0", "P1", "P2", "P3")]
                if p_sub:
                    fres["p0_p3_only_linear"] = cohen_kappa(p_sub, ["P0", "P1", "P2", "P3"], weighted="linear")
        out["fields"][fname] = fres

    # Existing AI/LLM judge agreement check for Packet 3 and Packet 4
    if pname == "Packet3_Synthetic_JudgeAudit":
        for label, rdoc, id_col in (("rater_A", ra, "rater_A_id"), ("rater_B", rb, "rater_B_id")):
            if not rdoc:
                continue
            pairs = [(rdoc["answers"][row[id_col]]["assessment"], row["existing_final_assessment"]) for row in key["items"]]
            out[f"{label}_vs_ai_panel"] = cohen_kappa(pairs, ["catch", "miss"])
            for strat in sorted({row["stratum"] for row in key["items"]}):
                sp = [(rdoc["answers"][row[id_col]]["assessment"], row["existing_final_assessment"]) for row in key["items"] if row["stratum"] == strat]
                out["unblinded_by_stratum"].setdefault(strat, {})[f"{label}_vs_ai"] = cohen_kappa(sp, ["catch", "miss"])
    elif pname == "Packet4_RealBug_Exactness":
        for label, rdoc, id_col in (("rater_A", ra, "rater_A_id"), ("rater_B", rb, "rater_B_id")):
            if not rdoc:
                continue
            pairs = [(rdoc["answers"][row[id_col]]["label"], row["existing_llm_relevance_label"]) for row in key["items"]]
            out[f"{label}_vs_llm_relevance"] = {
                "unweighted": cohen_kappa(pairs, ["exact", "partial", "absent"]),
                "linear_weighted": cohen_kappa(pairs, ["exact", "partial", "absent"], weighted="linear"),
            }
    elif pname == "Packet2_TraceCR_CleanTax":
        for eff in ("low", "high"):
            for label, rdoc, id_col in (("rater_A", ra, "rater_A_id"), ("rater_B", rb, "rater_B_id")):
                if not rdoc:
                    continue
                cnt = Counter(rdoc["answers"][row[id_col]]["classification"] for row in key["items"] if row["effort"] == eff)
                out["unblinded_by_stratum"].setdefault(eff, {})[label] = dict(cnt)
    elif pname == "Packet1_TraceCR_Top2":
        for flag_name, pred in (("prior_17_luna", lambda r: r.get("in_prior_17_luna_audit")), ("new_13_other", lambda r: not r.get("in_prior_17_luna_audit"))):
            for label, rdoc, id_col in (("rater_A", ra, "rater_A_id"), ("rater_B", rb, "rater_B_id")):
                if not rdoc:
                    continue
                cnt = Counter((rdoc["answers"][row[id_col]]["validity"], rdoc["answers"][row[id_col]]["priority"]) for row in key["items"] if pred(row))
                out["unblinded_by_stratum"].setdefault(flag_name, {})[label] = {f"{k[0]}|{k[1]}": v for k, v in sorted(cnt.items())}

    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True, type=Path)
    ap.add_argument("--rater-a", required=True, type=Path)
    ap.add_argument("--rater-b", type=Path, default=None)
    ap.add_argument("--prior-17-a", type=Path, default=None, help="Prior 17-item Luna Rater-A JSON to merge with Remaining13")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    res = score(args.key, args.rater_a, args.rater_b, prior17_a=args.prior_17_a)
    txt = json.dumps(res, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(txt, encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Prepare language-qualified human review queues for TraceCR-Bench.

Creates:
1. data/manifests/clean_split_audit_qualified.json
   - Filtered to the reviewer's qualified languages from the 18 pack-verified clean PRs.
2. runs/first_study_20pr_defect/analysis/unmatched_human_audit_sample_blind.json
   - Deterministic stratified sample (up to N items per model x context x effort condition)
     restricted to the reviewer's qualified languages, strictly blinded and enriched with
     local diff/file excerpts from materialized packs at `target_commit`.
"""
from __future__ import annotations

import argparse
import collections
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = ROOT / "data" / "manifests"
PACKS_DIR = ROOT / "data" / "packs"
ANALYSIS_DIR = ROOT / "runs" / "first_study_20pr_defect" / "analysis"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def extract_code_snippet(instance_id: str, rel_path: str, start_line: int | None, end_line: int | None, radius: int = 25) -> str:
    """Extract +/- radius lines around [start_line, end_line] from materialized file_context pack."""
    inst_dir = PACKS_DIR / instance_id.replace("#", "__")
    fc_path = inst_dir / "file_context.txt"
    if not fc_path.exists():
        return "(file_context pack not found locally)"
    text = fc_path.read_text(encoding="utf-8", errors="replace")
    norm_path = (rel_path or "").strip().lstrip("./")
    marker = f"### File: `{norm_path}`"
    idx = text.find(marker)
    if idx == -1:
        # Fallback: return matching diff hunk from diff_only.txt
        do_path = inst_dir / "diff_only.txt"
        if do_path.exists():
            dtext = do_path.read_text(encoding="utf-8", errors="replace")
            fidx = dtext.find(f"+++ b/{norm_path}")
            if fidx != -1:
                return dtext[max(0, fidx - 200) : fidx + 3500]
        return f"(File `{norm_path}` not found in local pack; check GitHub link.)"

    block_start = text.find("```\n", idx)
    block_end = text.find("\n```", block_start + 4) if block_start != -1 else -1
    if block_start == -1 or block_end == -1:
        return "(Could not parse numbered file block)"
    lines = text[block_start + 4 : block_end].splitlines()
    if not start_line or start_line <= 0:
        return "\n".join(lines[:60])
    lo = max(0, start_line - 1 - radius)
    hi = min(len(lines), (end_line or start_line) + radius)
    return "\n".join(lines[lo:hi])


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare language-qualified human review queues.")
    parser.add_argument("--reviewer-id", default="tuhin")
    parser.add_argument(
        "--languages",
        nargs="+",
        default=["Java", "Python", "TypeScript", "JavaScript", "Go", "C++"],
    )
    parser.add_argument("--per-condition", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20261130)
    args = parser.parse_args()

    allowed_langs = set(args.languages)

    # 1. Clean split audit queue (from 18 pack-verified clean PRs)
    clean_manifest = json.loads((MANIFEST_DIR / "first_study_clean_18_pack_verified.json").read_text(encoding="utf-8"))
    clean_items = []
    for pr in clean_manifest["prs"]:
        if pr["language"] not in allowed_langs:
            continue
        clean_items.append({
            "instance_id": pr["instance_id"],
            "paired_defect_id": pr["paired_defect_id"],
            "repo": pr["repo"],
            "pr_number": pr["pr_number"],
            "pr_url": pr["pr_url"],
            "language": pr["language"],
            "pr_title": pr.get("pr_title") or "",
            "pr_change_line_count": pr["pr_change_line_count"],
            "prod_files": pr.get("prod_files") or [],
            "base_commit": pr["base_commit"],
            "target_commit": pr["target_commit"],
            "reviewer_id": args.reviewer_id,
            "reviewed_at": None,
            "verified_zero_material_defects": None,  # true | false | "unsure"
            "notes": "",
        })

    clean_out = MANIFEST_DIR / "clean_split_audit_qualified.json"
    if not clean_out.exists():
        clean_out.write_text(json.dumps({
            "audit_version": "1.0",
            "generated_at": utc_now(),
            "reviewer_id": args.reviewer_id,
            "qualified_languages": sorted(allowed_langs),
            "excluded_languages": ["Rust"],
            "locked_for_scoring": False,
            "reviews": clean_items,
        }, indent=2, sort_keys=True), encoding="utf-8")
        print(f"Created {clean_out} ({len(clean_items)} clean PRs)")
    else:
        print(f"Preserving existing {clean_out}")

    # 2. Stratified blinded unmatched-findings sample
    blind_all = json.loads((ANALYSIS_DIR / "unmatched_human_audit_blind.json").read_text(encoding="utf-8"))
    key_map = json.loads((ANALYSIS_DIR / "unmatched_human_audit_key.json").read_text(encoding="utf-8"))

    by_cond: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for item in blind_all["items"]:
        if item["language"] not in allowed_langs:
            continue
        meta = key_map[item["audit_id"]]
        ck = f"{meta['model']}|{meta['context']}|{meta['effort']}"
        by_cond[ck].append(item)

    rng = random.Random(args.seed)
    sampled: list[dict[str, Any]] = []
    per_cond_counts: dict[str, int] = {}
    for ck, pool in sorted(by_cond.items()):
        rng.shuffle(pool)
        take = pool[: args.per_condition]
        per_cond_counts[ck] = len(take)
        sampled.extend(take)

    # Shuffle final order so conditions are interleaved and strictly blinded
    rng.shuffle(sampled)
    for item in sampled:
        f = item["finding"]
        item["code_snippet"] = extract_code_snippet(
            item["instance_id"],
            f.get("path", ""),
            f.get("start_line"),
            f.get("end_line"),
        )
        item["reviewer_id"] = args.reviewer_id

    sample_out = ANALYSIS_DIR / "unmatched_human_audit_sample_blind.json"
    if not sample_out.exists():
        sample_out.write_text(json.dumps({
            "generated_at": utc_now(),
            "reviewer_id": args.reviewer_id,
            "qualified_languages": sorted(allowed_langs),
            "excluded_languages": ["Rust"],
            "per_condition_target": args.per_condition,
            "n_items": len(sampled),
            "items": sampled,
        }, indent=2, sort_keys=True), encoding="utf-8")
        print(f"Created {sample_out} ({len(sampled)} blinded items across {len(per_cond_counts)} conditions)")
    else:
        print(f"Preserving existing {sample_out}")
    print("Stratified counts:", json.dumps(per_cond_counts, indent=2))


if __name__ == "__main__":
    main()

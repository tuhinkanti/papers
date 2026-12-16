#!/usr/bin/env python3
"""Build the frozen 16-PR held-out new-repository manifest and 3-arm context packs.

Implements `EXPERIMENT_CONTEXT_EFFORT.md`:
  - Selects all PRs in `core_defect_60.json` whose repository is ABSENT from
    `first_study_defect_20.json` (16 PRs, 15 new repos, 149 label=1 refs, 8 languages).
  - Enriches GitHub dates and pre-fix commit checks.
  - Materializes `diff_only`, `repo_context` (relevant), and `length_control`
    (unrelated same-repo files at `target_commit`, excluding modified files and
    1-hop neighbors, matched within 2% of `repo_context` appended character length).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench import packer
from tracecr_bench.scripts.build_defect_split import build_summary, enrich_github_metadata

MANIFEST_DIR = ROOT / "data" / "manifests"
PACKS_DIR = packer.PACKS_DIR

EXTS_BY_LANG = {
    "Python": {".py"},
    "Go": {".go"},
    "TypeScript": {".ts", ".tsx"},
    "JavaScript": {".js", ".jsx", ".mjs", ".cjs"},
    "Java": {".java"},
    "C++": {".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh"},
    "C": {".c", ".h"},
    "Rust": {".rs"},
    "PHP": {".php"},
    "C#": {".cs"},
}


def build_length_control_pack(pr: dict[str, Any], pack_meta: dict[str, Any], seed: int = 20261201) -> dict[str, Any]:
    """Build deterministic unrelated same-repo `length_control` pack matched to `repo_context` length."""
    inst_dir = PACKS_DIR / pr["instance_id"].replace("#", "__")
    diff_text = (inst_dir / "diff_only.txt").read_text(encoding="utf-8")
    repo_text = (inst_dir / "repo_context.txt").read_text(encoding="utf-8")
    target_extra_chars = max(0, len(repo_text) - len(diff_text))

    repo_dir = packer.REPOS_DIR / f"{pr['repo'].replace('/', '__')}.git"
    target_commit = pr["target_commit"]
    tree_files = packer.list_tree_files(repo_dir, target_commit)

    # Exclude all modified files and all 1-hop neighbors (relevant evidence)
    excluded = set(pack_meta.get("modified_files_included") or []) | set(pack_meta.get("neighbor_files_included") or [])
    diff_names = packer.run_git(repo_dir, ["diff", "--name-only", f"{pack_meta['merge_base_commit']}..{target_commit}"]).stdout
    excluded |= {p.strip() for p in diff_names.splitlines() if p.strip()}

    exts = EXTS_BY_LANG.get(pr["language"], set())
    same_lang_pool = [p for p in tree_files if p not in excluded and Path(p).suffix.lower() in exts]
    fallback_pool = [p for p in tree_files if p not in excluded and p not in set(same_lang_pool)]

    rng = random.Random(f"{seed}:{pr['instance_id']}")
    rng.shuffle(same_lang_pool)
    rng.shuffle(fallback_pool)
    pool = same_lang_pool + fallback_pool

    header = "\n## Additional Repository Files (Control Context at Review Commit)\n"
    blocks: list[str] = []
    included_control: list[str] = []
    used_chars = len(header)
    exact_trimmed = False

    for fpath in pool:
        if used_chars >= target_extra_chars:
            break
        blob = packer.read_blob_text(repo_dir, target_commit, fpath, max_bytes=120_000)
        if not blob or len(blob.strip()) < 80:
            continue
        numbered = f"### Control File: `{fpath}` (at {target_commit[:12]})\n```\n{packer.add_line_numbers(blob)}\n```\n"
        remaining = target_extra_chars - used_chars
        if len(numbered) <= remaining:
            blocks.append(numbered)
            included_control.append(fpath)
            used_chars += len(numbered) + 1
        elif remaining > 400:
            # Trim cleanly on a whole-line boundary to match target_extra_chars within <2%
            lines = numbered.splitlines(keepends=True)
            acc = []
            acc_len = 0
            for ln in lines:
                if acc_len + len(ln) > remaining - 8:
                    break
                acc.append(ln)
                acc_len += len(ln)
            if acc:
                trimmed = "".join(acc)
                if not trimmed.endswith("```\n"):
                    trimmed += "\n```\n"
                blocks.append(trimmed)
                included_control.append(fpath)
                used_chars += len(trimmed)
                exact_trimmed = True
                break

    control_text = diff_text + header + ("\n".join(blocks) if blocks else "(No unrelated control files found.)\n")
    out_path = inst_dir / "length_control.txt"
    out_path.write_text(control_text, encoding="utf-8")

    rel_len_diff = (
        abs(len(control_text) - len(repo_text)) / max(len(repo_text), 1)
        if len(repo_text) > 0
        else 0.0
    )
    info = {
        "path": str(out_path.relative_to(ROOT)),
        "sha256": packer.sha256_text(control_text),
        "chars": len(control_text),
        "est_tokens": packer.est_tokens(control_text),
        "repo_context_chars": len(repo_text),
        "relative_char_diff_vs_repo": round(rel_len_diff, 5),
        "within_2pct": rel_len_diff <= 0.02,
        "control_files_included": included_control,
        "trimmed_last_file": exact_trimmed,
    }
    pack_meta["packs"]["length_control"] = info
    (inst_dir / "pack_meta.json").write_text(json.dumps(pack_meta, indent=2, sort_keys=True), encoding="utf-8")
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description="Build held-out 16-PR new-repo manifest & 3-arm packs.")
    parser.add_argument("--skip-pack", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    first20 = json.loads((MANIFEST_DIR / "first_study_defect_20.json").read_text(encoding="utf-8"))
    core60 = json.loads((MANIFEST_DIR / "core_defect_60.json").read_text(encoding="utf-8"))

    first_repos = {p["repo"] for p in first20["prs"]}
    heldout = [p for p in core60["prs"] if p["repo"] not in first_repos]
    print(f"Found {len(heldout)} held-out PRs across {len({p['repo'] for p in heldout})} new repos")

    for i, pr in enumerate(heldout, 1):
        if "github" not in pr:
            pr["github"] = enrich_github_metadata(pr["repo"], pr["pr_number"], pr["target_commit"])
        gh = pr["github"]
        print(
            f"  [{i:2d}/{len(heldout)}] {pr['instance_id']} | {pr['language']:10s} | "
            f"lines={pr['pr_change_line_count']:4d} | created={str(gh.get('pr_created_at'))[:10]} | "
            f"pre_fix={gh.get('target_commit_is_pre_fix')} | ok={gh.get('github_verified')}"
        )

    manifest_path = MANIFEST_DIR / "heldout_16pr_new_repos.json"
    payload = {
        "manifest_name": "heldout_16pr_new_repos",
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "exclusion_rule": "All PRs in core_defect_60.json whose repository is absent from first_study_defect_20.json",
        "summary": build_summary(heldout),
        "prs": heldout,
    }
    manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Wrote {manifest_path}: {json.dumps(payload['summary'])}")

    if args.skip_pack:
        return

    to_pack = heldout[: args.limit] if args.limit else heldout
    metas = []
    for i, pr in enumerate(to_pack, 1):
        inst_dir = PACKS_DIR / pr["instance_id"].replace("#", "__")
        meta_path = inst_dir / "pack_meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if "length_control" in meta.get("packs", {}) and (inst_dir / "length_control.txt").exists():
                ctrl = meta["packs"]["length_control"]
                metas.append(meta)
                p = meta["packs"]
                print(
                    f"  CACHED [{i:2d}/{len(to_pack)}] {pr['instance_id']} | "
                    f"diff={p['diff_only']['est_tokens']:5d}t | "
                    f"repo={p['repo_context']['est_tokens']:6d}t | "
                    f"ctrl={ctrl['est_tokens']:6d}t (delta={ctrl['relative_char_diff_vs_repo']*100:.2f}%, ok={ctrl['within_2pct']})"
                )
                continue
        meta = packer.build_packs_for_pr(pr)
        ctrl = build_length_control_pack(pr, meta)
        metas.append(meta)
        p = meta["packs"]
        print(
            f"  PACK [{i:2d}/{len(to_pack)}] {pr['instance_id']} | "
            f"diff={p['diff_only']['est_tokens']:5d}t | "
            f"repo={p['repo_context']['est_tokens']:6d}t | "
            f"ctrl={ctrl['est_tokens']:6d}t (delta={ctrl['relative_char_diff_vs_repo']*100:.2f}%, ok={ctrl['within_2pct']})"
        )

    stats_path = MANIFEST_DIR / "heldout_16pr_new_repos_pack_stats.json"
    stats_path.write_text(
        json.dumps({"manifest": manifest_path.name, "n_prs": len(metas), "items": metas}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"Wrote {stats_path}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build deterministic, stratified defect PR manifests from AACR-Bench v1.

Creates:
- data/manifests/first_study_defect_20.json  (20 PRs for the 2x2 First Study)
- data/manifests/core_defect_60.json         (60 PRs superset for full-scale expansion)

Never redistributes third-party source code; stores only metadata, commit SHAs,
ground-truth comment counts/references, GitHub dates (for contamination checks),
and SHA-256 provenance of the AACR-Bench v1 dataset file.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
AACR_V1_PATH = ROOT / "data" / "cache" / "aacr_v1.json"
MANIFEST_DIR = ROOT / "data" / "manifests"
PR_URL_RE = re.compile(r"^https://github\.com/([^/]+/[^/]+)/pull/(\d+)$")

# Target language distribution for First Study (20 PRs) across 6 major languages
FIRST_STUDY_LANG_QUOTAS = {
    "Python": 4,
    "Go": 4,
    "TypeScript": 4,
    "Java": 3,
    "C++": 3,
    "Rust": 2,
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pr_url(url: str) -> tuple[str, int]:
    m = PR_URL_RE.match(url.strip())
    if not m:
        raise ValueError(f"Unrecognized GitHub PR URL: {url}")
    return m.group(1), int(m.group(2))


def gh_api_json(endpoint: str) -> dict[str, Any] | None:
    proc = subprocess.run(
        ["gh", "api", endpoint],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def enrich_github_metadata(repo: str, pr_number: int, target_commit: str) -> dict[str, Any]:
    pr_meta = gh_api_json(f"repos/{repo}/pulls/{pr_number}")
    if not pr_meta:
        return {
            "github_verified": False,
            "pr_created_at": None,
            "pr_merged_at": None,
            "pr_head_sha": None,
            "pr_merge_commit_sha": None,
            "pr_title": None,
            "target_commit_is_pre_fix": None,
            "target_commit_date": None,
        }
    commit_meta = gh_api_json(f"repos/{repo}/commits/{target_commit}")
    target_date = None
    if commit_meta and isinstance(commit_meta.get("commit"), dict):
        committer = commit_meta["commit"].get("committer") or {}
        author = commit_meta["commit"].get("author") or {}
        target_date = committer.get("date") or author.get("date")
    head_sha = (pr_meta.get("head") or {}).get("sha")
    return {
        "github_verified": commit_meta is not None,
        "pr_created_at": pr_meta.get("created_at"),
        "pr_merged_at": pr_meta.get("merged_at"),
        "pr_head_sha": head_sha,
        "pr_merge_commit_sha": pr_meta.get("merge_commit_sha"),
        "pr_title": pr_meta.get("title"),
        "target_commit_is_pre_fix": (head_sha != target_commit) if head_sha else None,
        "target_commit_date": target_date,
    }


def size_band(lines: int) -> str:
    if lines < 80:
        return "small"
    if lines < 250:
        return "medium"
    return "large"


def summarize_prs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_url: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for row in rows:
        by_url[row["pr_url"]].append(row)

    prs: list[dict[str, Any]] = []
    for url, items in sorted(by_url.items()):
        repo, pr_number = parse_pr_url(url)
        first = items[0]
        pos = [r for r in items if r["label"] == 1]
        neg = [r for r in items if r["label"] == 0]
        pos_by_ctx = collections.Counter(r["context"] for r in pos)
        neg_by_ctx = collections.Counter(r["context"] for r in neg)
        pos_by_cat = collections.Counter(r["category"] for r in pos)
        human_pos = sum(1 for r in pos if not r.get("is_ai_comment", True))
        ai_pos = sum(1 for r in pos if r.get("is_ai_comment", True))
        lines = int(first["pr_change_line_count"])
        prs.append({
            "instance_id": f"{repo.replace('/', '__')}#pr{pr_number}",
            "repo": repo,
            "pr_number": pr_number,
            "pr_url": url,
            "clone_url": f"https://github.com/{repo}.git",
            "language": first["project_main_language"],
            "pr_category": first["pr_category"],
            "pr_change_line_count": lines,
            "size_band": size_band(lines),
            "base_commit": first["pr_source_commit"],
            "target_commit": first["pr_target_commit"],
            "counts": {
                "total_comments": len(items),
                "label_1_total": len(pos),
                "label_0_total": len(neg),
                "label_1_diff": pos_by_ctx.get("Diff Level", 0),
                "label_1_file": pos_by_ctx.get("File Level", 0),
                "label_1_repo": pos_by_ctx.get("Repo Level", 0),
                "label_0_diff": neg_by_ctx.get("Diff Level", 0),
                "label_0_file": neg_by_ctx.get("File Level", 0),
                "label_0_repo": neg_by_ctx.get("Repo Level", 0),
                "label_1_human": human_pos,
                "label_1_ai": ai_pos,
                "categories_label_1": dict(sorted(pos_by_cat.items())),
            },
            "reference_comments": [
                {
                    "path": r["path"],
                    "from_line": r["from_line"],
                    "to_line": r["to_line"],
                    "side": r["side"],
                    "category": r["category"],
                    "context": r["context"],
                    "label": r["label"],
                    "is_ai_comment": r["is_ai_comment"],
                    "source_model": r.get("source_model", ""),
                    "note": r["note"],
                }
                for r in items
            ],
        })
    return prs


def score_candidate(pr: dict[str, Any]) -> tuple[int, int, int, int]:
    """Deterministic richness score (source/label-structure only, never model outputs):
    prioritize PRs that contain BOTH Repo-Level and Diff-Level label=1 comments,
    at least one label=0 trap comment, and at least one human PR comment.
    """
    c = pr["counts"]
    has_repo_and_diff = int(c["label_1_repo"] >= 1 and c["label_1_diff"] >= 1)
    has_repo = int(c["label_1_repo"] >= 1)
    has_trap = int(c["label_0_total"] >= 1)
    has_human = int(c["label_1_human"] >= 1)
    return (has_repo_and_diff, has_repo, has_trap, has_human)


def select_stratified(
    prs: list[dict[str, Any]],
    lang_quotas: dict[str, int],
    seed: int,
    exclude_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    exclude = exclude_ids or set()
    selected: list[dict[str, Any]] = []
    used_repos: collections.Counter[str] = collections.Counter()

    for lang, quota in lang_quotas.items():
        pool = [
            p for p in prs
            if p["language"] == lang
            and p["instance_id"] not in exclude
            and p["counts"]["label_1_total"] >= 1
        ]
        # Deterministic shuffle before stable sort so ties break reproducibly by seed
        rng.shuffle(pool)
        # Prefer diverse repositories and balanced size bands
        picked_for_lang: list[dict[str, Any]] = []
        size_counts: collections.Counter[str] = collections.Counter()

        while len(picked_for_lang) < quota and pool:
            pool.sort(
                key=lambda p: (
                    score_candidate(p),
                    -used_repos[p["repo"]],
                    -size_counts[p["size_band"]],
                ),
                reverse=True,
            )
            chosen = pool.pop(0)
            picked_for_lang.append(chosen)
            used_repos[chosen["repo"]] += 1
            size_counts[chosen["size_band"]] += 1

        selected.extend(picked_for_lang)

    return selected


def build_summary(selected: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "n_prs": len(selected),
        "by_language": dict(sorted(collections.Counter(p["language"] for p in selected).items())),
        "by_size_band": dict(sorted(collections.Counter(p["size_band"] for p in selected).items())),
        "total_label_1": sum(p["counts"]["label_1_total"] for p in selected),
        "total_label_0": sum(p["counts"]["label_0_total"] for p in selected),
        "label_1_diff": sum(p["counts"]["label_1_diff"] for p in selected),
        "label_1_file": sum(p["counts"]["label_1_file"] for p in selected),
        "label_1_repo": sum(p["counts"]["label_1_repo"] for p in selected),
        "label_1_human": sum(p["counts"]["label_1_human"] for p in selected),
        "label_1_ai": sum(p["counts"]["label_1_ai"] for p in selected),
        "prs_with_repo_label_1": sum(1 for p in selected if p["counts"]["label_1_repo"] >= 1),
        "prs_with_diff_label_1": sum(1 for p in selected if p["counts"]["label_1_diff"] >= 1),
        "prs_with_label_0": sum(1 for p in selected if p["counts"]["label_0_total"] >= 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build stratified AACR-Bench v1 defect splits.")
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--skip-github", action="store_true", help="Skip GitHub API date/commit enrichment")
    args = parser.parse_args()

    if not AACR_V1_PATH.exists():
        sys.exit(f"Missing {AACR_V1_PATH}; download Alibaba-Aone/aacr-bench data/v1/dataset.json first.")

    aacr_sha = sha256_file(AACR_V1_PATH)
    rows = json.loads(AACR_V1_PATH.read_text(encoding="utf-8"))
    all_prs = summarize_prs(rows)

    first_20 = select_stratified(all_prs, FIRST_STUDY_LANG_QUOTAS, seed=args.seed)

    # Core-60 is a strict superset of First-20 across all 10 languages
    extra_quotas = {
        "C++": 7,
        "Java": 6,
        "TypeScript": 6,
        "Go": 5,
        "Python": 5,
        "C": 4,
        "JavaScript": 3,
        "Rust": 2,
        "PHP": 1,
        "C#": 1,
    }
    first_ids = {p["instance_id"] for p in first_20}
    extra_40 = select_stratified(all_prs, extra_quotas, seed=args.seed + 1, exclude_ids=first_ids)
    core_60 = first_20 + extra_40

    if not args.skip_github:
        print(f"Enriching GitHub dates & pre-fix verification for {len(first_20)} First-Study PRs...")
        for i, pr in enumerate(first_20, 1):
            meta = enrich_github_metadata(pr["repo"], pr["pr_number"], pr["target_commit"])
            pr["github"] = meta
            print(
                f"  [{i:2d}/{len(first_20)}] {pr['instance_id']} | {pr['language']:10s} | "
                f"lines={pr['pr_change_line_count']:4d} | created={str(meta['pr_created_at'])[:10]} | "
                f"pre_fix={meta['target_commit_is_pre_fix']} | ok={meta['github_verified']}"
            )

    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    for filename, subset, name in (
        ("first_study_defect_20.json", first_20, "first_study_defect_20"),
        ("core_defect_60.json", core_60, "core_defect_60"),
    ):
        payload = {
            "manifest_name": name,
            "generated_at": generated_at,
            "seed": args.seed,
            "source_dataset": {
                "name": "Alibaba-Aone/aacr-bench",
                "version": "v1",
                "license": "Apache-2.0",
                "sha256": aacr_sha,
            },
            "summary": build_summary(subset),
            "prs": subset,
        }
        out_path = MANIFEST_DIR / filename
        out_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        print(f"Wrote {out_path} ({len(subset)} PRs): {json.dumps(payload['summary'])}")


if __name__ == "__main__":
    main()

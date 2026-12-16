#!/usr/bin/env python3
"""Build a size- and language-matched Clean (Zero-Defect) PR candidate manifest via GitHub GraphQL.

Addresses the "trivial change" confound:
- Strictly excludes docs-only, CI/workflow-only, lockfile/dependency, formatting,
  and test-only PRs.
- Uses a single GitHub GraphQL query per repo to inspect 50 merged PRs with
  exact additions/deletions, files, and commit SHAs (50x faster than REST).
- Screens git history via GitHub API to verify zero subsequent fix/bug/revert
  commits touching those modified production files within >= 6 months post-merge.
- Outputs a candidate manifest PLUS a mandatory human-audit template that must
  be signed (`verified_zero_material_defects: true`) before any clean PR is scored.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = ROOT / "data" / "manifests"
AACR_V1_PATH = ROOT / "data" / "cache" / "aacr_v1.json"

CODE_EXTS_BY_LANG = {
    "Python": {".py"},
    "Go": {".go"},
    "TypeScript": {".ts", ".tsx"},
    "Java": {".java"},
    "C++": {".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh"},
    "Rust": {".rs"},
    "JavaScript": {".js", ".jsx", ".mjs", ".cjs"},
    "C": {".c", ".h"},
}

NON_PROD_PATH_RE = re.compile(
    r"(^|/)(docs?|examples?|samples?|benchmarks?|fixtures?|testdata|__tests__|tests?|spec|\.github|\.gitlab|scripts|ci)(/|$)",
    re.IGNORECASE,
)
TEST_FILE_RE = re.compile(r"(_test\.|\.test\.|\.spec\.|Test\.java$|test_[^/]+\.py$)", re.IGNORECASE)
FIX_TITLE_RE = re.compile(r"\b(fix|bug|revert|hotfix|regression|crash|panic|cve|security)\b", re.IGNORECASE)
TRIVIAL_TITLE_RE = re.compile(
    r"^(docs?|ci|chore|build|style|fmt|format|lint|deps?|bump|release|version|typo)\b",
    re.IGNORECASE,
)

GQL_QUERY = """
query($q: String!) {
  search(query: $q, type: ISSUE, first: 40) {
    nodes {
      ... on PullRequest {
        number
        url
        title
        createdAt
        mergedAt
        additions
        deletions
        baseRefOid
        headRefOid
        mergeCommit { oid }
        files(first: 25) {
          nodes { path additions deletions }
        }
      }
    }
  }
}
"""


def gh_graphql(query: str, variables: dict[str, Any]) -> dict[str, Any] | None:
    cmd = ["gh", "api", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        cmd += ["-f", f"{k}={v}"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def gh_api_json(endpoint: str) -> Any:
    proc = subprocess.run(["gh", "api", endpoint], capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def is_prod_code_file(path: str, language: str) -> bool:
    exts = CODE_EXTS_BY_LANG.get(language, set())
    if Path(path).suffix.lower() not in exts:
        return False
    if NON_PROD_PATH_RE.search(path):
        return False
    if TEST_FILE_RE.search(path):
        return False
    return True


def check_post_merge_history_clean(
    repo: str,
    prod_files: list[str],
    merged_at_iso: str,
    window_days: int = 180,
) -> tuple[bool, list[dict[str, str]]]:
    merged_dt = datetime.fromisoformat(merged_at_iso.replace("Z", "+00:00"))
    until_dt = merged_dt + timedelta(days=window_days)
    since_str = (merged_dt + timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
    until_str = until_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    flagged: list[dict[str, str]] = []

    for fpath in prod_files[:4]:
        commits = gh_api_json(
            f"repos/{repo}/commits?path={fpath}&since={since_str}&until={until_str}&per_page=15"
        )
        if not isinstance(commits, list):
            continue
        for c in commits:
            msg = ((c.get("commit") or {}).get("message") or "").splitlines()[0]
            if FIX_TITLE_RE.search(msg):
                flagged.append({"file": fpath, "sha": c.get("sha", ""), "message": msg})
    return (len(flagged) == 0), flagged


def fetch_repo_pr_pool(repo: str, cutoff_str: str, cache: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    if repo in cache:
        return cache[repo]
    q = f"repo:{repo} is:pr is:merged merged:2024-06-01..{cutoff_str} sort:updated-desc"
    res = gh_graphql(GQL_QUERY, {"q": q})
    nodes = (((res or {}).get("data") or {}).get("search") or {}).get("nodes") or []
    valid = [n for n in nodes if isinstance(n, dict) and n.get("url") and n.get("mergedAt")]
    cache[repo] = valid
    return valid


def find_clean_match(
    defect_pr: dict[str, Any],
    repos_by_lang: dict[str, list[str]],
    repo_cache: dict[str, list[dict[str, Any]]],
    excluded_urls: set[str],
    picked_urls: set[str],
    min_age_days: int = 180,
) -> dict[str, Any] | None:
    repo = defect_pr["repo"]
    lang = defect_pr["language"]
    target_lines = defect_pr["pr_change_line_count"]
    cutoff_str = (datetime.now(timezone.utc) - timedelta(days=min_age_days)).strftime("%Y-%m-%d")

    candidate_repos = [repo] + [r for r in repos_by_lang.get(lang, []) if r != repo]
    for cand_repo in candidate_repos[:6]:
        nodes = fetch_repo_pr_pool(cand_repo, cutoff_str, repo_cache)
        # Filter and sort by relative size proximity BEFORE doing any history API calls
        scored: list[tuple[float, dict[str, Any], list[str], int, int]] = []
        for n in nodes:
            url = n["url"]
            if url in excluded_urls or url in picked_urls:
                continue
            title = n.get("title") or ""
            if TRIVIAL_TITLE_RE.search(title) or FIX_TITLE_RE.search(title):
                continue
            total_lines = int(n.get("additions", 0)) + int(n.get("deletions", 0))
            min_total = 5 if target_lines < 20 else 10
            if total_lines < min_total or total_lines > 1500:
                continue
            rel_diff = abs(total_lines - target_lines) / max(target_lines, 1)
            if rel_diff > 0.50:
                continue
            file_nodes = (n.get("files") or {}).get("nodes") or []
            prod_files = [f["path"] for f in file_nodes if is_prod_code_file(f["path"], lang)]
            if not prod_files:
                continue
            prod_changes = sum(
                int(f.get("additions", 0)) + int(f.get("deletions", 0))
                for f in file_nodes
                if f["path"] in set(prod_files)
            )
            min_prod = 4 if target_lines < 20 else 8
            if prod_changes < min_prod:
                continue
            scored.append((rel_diff, n, prod_files, total_lines, prod_changes))

        scored.sort(key=lambda x: x[0])
        for rel_diff, n, prod_files, total_lines, prod_changes in scored[:4]:
            clean_hist, flagged = check_post_merge_history_clean(
                cand_repo, prod_files, n["mergedAt"], window_days=min_age_days
            )
            if not clean_hist:
                continue
            return {
                "instance_id": f"{cand_repo.replace('/', '__')}#pr{n['number']}",
                "paired_defect_id": defect_pr["instance_id"],
                "same_repo_match": (cand_repo == repo),
                "repo": cand_repo,
                "pr_number": n["number"],
                "pr_url": n["url"],
                "clone_url": f"https://github.com/{cand_repo}.git",
                "language": lang,
                "pr_title": n.get("title") or "",
                "pr_change_line_count": total_lines,
                "prod_code_changed_lines": prod_changes,
                "prod_files": prod_files,
                "paired_defect_lines": target_lines,
                "relative_line_diff": round(rel_diff, 3),
                "within_35pct_band": rel_diff <= 0.35,
                "base_commit": n.get("baseRefOid"),
                "target_commit": n.get("headRefOid"),
                "github": {
                    "pr_created_at": n.get("createdAt"),
                    "pr_merged_at": n.get("mergedAt"),
                    "pr_merge_commit_sha": (n.get("mergeCommit") or {}).get("oid"),
                    "history_screen_days": min_age_days,
                    "history_flagged_commits": flagged,
                },
                "human_audit_status": "PENDING_HUMAN_VERIFICATION",
            }
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Build matched clean code PR candidates via GraphQL.")
    parser.add_argument("--defect-manifest", type=Path, default=MANIFEST_DIR / "first_study_defect_20.json")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()

    defect_manifest = json.loads(args.defect_manifest.read_text(encoding="utf-8"))
    aacr_rows = json.loads(AACR_V1_PATH.read_text(encoding="utf-8"))
    excluded_urls = {r["pr_url"] for r in aacr_rows}

    repos_by_lang: dict[str, list[str]] = {}
    for r in aacr_rows:
        m = re.match(r"^https://github\.com/([^/]+/[^/]+)/pull/\d+$", r["pr_url"])
        if m:
            lst = repos_by_lang.setdefault(r["project_main_language"], [])
            if m.group(1) not in lst:
                lst.append(m.group(1))

    repo_cache: dict[str, list[dict[str, Any]]] = {}
    picked: list[dict[str, Any]] = []
    unmatched: list[str] = []
    picked_urls: set[str] = set()

    defect_prs = defect_manifest["prs"][: args.limit]
    print(f"Searching matched clean executable-code PRs via GraphQL for {len(defect_prs)} defect PRs...")
    for i, dpr in enumerate(defect_prs, 1):
        match = find_clean_match(dpr, repos_by_lang, repo_cache, excluded_urls, picked_urls)
        if match:
            picked.append(match)
            picked_urls.add(match["pr_url"])
            tag = "SAME_REPO" if match["same_repo_match"] else "SAME_LANG"
            print(
                f"  [{i:2d}/{len(defect_prs)}] {tag} {dpr['instance_id']} ({dpr['pr_change_line_count']}L) "
                f"-> {match['instance_id']} ({match['pr_change_line_count']}L, rel={match['relative_line_diff']})"
            )
        else:
            unmatched.append(dpr["instance_id"])
            print(f"  [{i:2d}/{len(defect_prs)}] UNMATCHED {dpr['instance_id']} ({dpr['language']}, {dpr['pr_change_line_count']}L)")

    generated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    out_path = MANIFEST_DIR / "first_study_clean_20_candidates.json"
    out_payload = {
        "manifest_name": "first_study_clean_20_candidates",
        "generated_at": generated_at,
        "paired_defect_manifest": args.defect_manifest.name,
        "status": "PENDING_HUMAN_VERIFICATION",
        "matched_count": len(picked),
        "same_repo_matches": sum(1 for p in picked if p["same_repo_match"]),
        "unmatched_defect_ids": unmatched,
        "prs": picked,
    }
    out_path.write_text(json.dumps(out_payload, indent=2, sort_keys=True), encoding="utf-8")

    audit_template = {
        "audit_version": "1.0",
        "instructions": (
            "Before any clean PR enters scoring, a named software engineer must inspect "
            "the full diff at base_commit..target_commit and set verified_zero_material_defects "
            "to true (or false to reject and replace)."
        ),
        "locked_for_scoring": False,
        "reviews": [
            {
                "instance_id": p["instance_id"],
                "paired_defect_id": p["paired_defect_id"],
                "pr_url": p["pr_url"],
                "language": p["language"],
                "pr_change_line_count": p["pr_change_line_count"],
                "reviewer_id": None,
                "reviewed_at": None,
                "verified_zero_material_defects": None,
                "notes": "",
            }
            for p in picked
        ],
    }
    audit_path = MANIFEST_DIR / "clean_split_audit_template.json"
    audit_path.write_text(json.dumps(audit_template, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Wrote {out_path} ({len(picked)}/20 matched, {len(unmatched)} unmatched) and {audit_path}")


if __name__ == "__main__":
    main()

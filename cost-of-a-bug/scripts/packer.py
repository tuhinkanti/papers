#!/usr/bin/env python3
"""Deterministic, zero-leakage context packer for TraceCR-Bench.

Materializes three context regimes strictly from `base_commit` and `target_commit`:
  - `diff_only`:    PR metadata + unified diff (`git diff base..target`)
  - `file_context`: `diff_only` + full line-numbered modified files at `target_commit`
  - `repo_context`: `file_context` + deterministic 1-hop static cross-file context
                    resolved strictly from `target_commit`'s git tree.

Zero post-fix leakage guarantee:
  - Only `base_commit` and `target_commit` are fetched into a bare repo cache.
  - All file reads use `git show <target_commit>:<path>` (never working tree HEAD).
  - Automated guard asserts `target_commit` is never `pr_merge_commit_sha`.
  - Packed third-party code is written under gitignored `data/packs/`; only
    SHA-256 hashes and token/size telemetry belong in versioned manifests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPOS_DIR = ROOT / "data" / "repos"
PACKS_DIR = ROOT / "data" / "packs"
MANIFEST_DIR = ROOT / "data" / "manifests"

IGNORED_DIRS = {"node_modules", "vendor", ".git", "dist", "build", "target", "__pycache__", ".venv"}

# Language-specific local import / include extractors
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))", re.MULTILINE)
TS_IMPORT_RE = re.compile(r"""(?:from|import)\s+['"](\.[^'"]+)['"]|require\(\s*['"](\.[^'"]+)['"]\s*\)""")
CPP_INCLUDE_RE = re.compile(r'^\s*#include\s+"([^"]+)"', re.MULTILINE)
JAVA_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w\.]+);", re.MULTILINE)
RUST_USE_RE = re.compile(r"^\s*(?:use\s+(?:crate|super)::([\w:]+)|mod\s+(\w+)\s*;)", re.MULTILINE)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def est_tokens(text: str) -> int:
    """Conservative ~3.6 chars/token estimate for code+diff sizing diagnostics."""
    return max(1, int(round(len(text) / 3.6)))


def run_git(repo_dir: Path, args: list[str], *, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        ["git", "--git-dir", str(repo_dir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=check,
        env=env,
    )


def ensure_commits_fetched(repo: str, clone_url: str, base_commit: str, target_commit: str) -> Path:
    """Fetch ONLY base_commit and target_commit into a bare repo cache (no HEAD/main)."""
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    repo_dir = REPOS_DIR / f"{repo.replace('/', '__')}.git"
    if not repo_dir.exists():
        subprocess.run(
            ["git", "init", "--bare", str(repo_dir)],
            capture_output=True,
            text=True,
            check=True,
        )
        run_git(repo_dir, ["remote", "add", "origin", clone_url])

    for sha in (base_commit, target_commit):
        probe = run_git(repo_dir, ["cat-file", "-e", f"{sha}^{{commit}}"], check=False)
        if probe.returncode != 0:
            run_git(repo_dir, ["fetch", "--depth=1", "origin", sha], timeout=180)
            # Verify commit object is now present
            run_git(repo_dir, ["cat-file", "-e", f"{sha}^{{commit}}"])
    return repo_dir


def add_line_numbers(content: str) -> str:
    lines = content.splitlines()
    return "\n".join(f"{i:5d} | {line}" for i, line in enumerate(lines, 1))


def list_tree_files(repo_dir: Path, commit: str) -> list[str]:
    proc = run_git(repo_dir, ["ls-tree", "-r", "--name-only", commit])
    return [p for p in proc.stdout.splitlines() if p and not (set(Path(p).parts) & IGNORED_DIRS)]


def read_blob_text(repo_dir: Path, commit: str, path: str, max_bytes: int = 250_000) -> str | None:
    size_proc = run_git(repo_dir, ["cat-file", "-s", f"{commit}:{path}"], check=False)
    if size_proc.returncode != 0:
        return None
    try:
        if int(size_proc.stdout.strip()) > max_bytes:
            return None
    except ValueError:
        return None
    raw = subprocess.run(
        ["git", "--git-dir", str(repo_dir), "show", f"{commit}:{path}"],
        capture_output=True,
        timeout=30,
    )
    if raw.returncode != 0 or b"\x00" in raw.stdout[:8192]:
        return None
    return raw.stdout.decode("utf-8", errors="replace")


def resolve_1hop_neighbors(
    language: str,
    modified_files: dict[str, str],
    tree_files: list[str],
) -> list[str]:
    """Deterministically resolve 1-hop static cross-file neighbors from target_commit's tree."""
    tree_set = set(tree_files)
    modified_set = set(modified_files.keys())
    candidates: list[str] = []

    def add(p: str) -> None:
        norm = os.path.normpath(p).replace("\\", "/")
        if norm in tree_set and norm not in modified_set and norm not in candidates:
            candidates.append(norm)

    # Index by basename and suffix for fast deterministic lookup
    by_basename: dict[str, list[str]] = {}
    for tf in tree_files:
        by_basename.setdefault(Path(tf).name, []).append(tf)

    for mpath, content in sorted(modified_files.items()):
        parent = Path(mpath).parent

        if language == "Python":
            for m in PY_IMPORT_RE.finditer(content):
                mod = (m.group(1) or m.group(2) or "").lstrip(".")
                if not mod:
                    continue
                rel = mod.replace(".", "/")
                for cand in (f"{rel}.py", f"{rel}/__init__.py", str(parent / f"{rel}.py")):
                    add(cand)
                # Also check suffix match for src/-rooted packages
                tail = f"/{rel}.py"
                for tf in tree_files:
                    if tf.endswith(tail):
                        add(tf)
                        break

        elif language == "Go":
            # Same-package sibling .go files (non-test first) are the canonical 1-hop Go context
            siblings = sorted(
                tf for tf in tree_files
                if Path(tf).parent == parent and tf.endswith(".go") and not tf.endswith("_test.go")
            )
            for sib in siblings:
                add(sib)

        elif language in ("TypeScript", "JavaScript"):
            for m in TS_IMPORT_RE.finditer(content):
                spec = m.group(1) or m.group(2) or ""
                if not spec.startswith("."):
                    continue
                base = str(parent / spec)
                for ext in ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js"):
                    add(base + ext)

        elif language == "C++":
            # Matching header/source pair first
            stem = Path(mpath).stem
            for ext in (".h", ".hpp", ".hh", ".cpp", ".cc", ".cxx"):
                add(str(parent / f"{stem}{ext}"))
            for m in CPP_INCLUDE_RE.finditer(content):
                inc = m.group(1)
                add(str(parent / inc))
                for match in sorted(by_basename.get(Path(inc).name, []))[:2]:
                    add(match)

        elif language == "Java":
            for m in JAVA_IMPORT_RE.finditer(content):
                fqn = m.group(1)
                cls_path = fqn.replace(".", "/") + ".java"
                for tf in tree_files:
                    if tf.endswith(cls_path):
                        add(tf)
                        break

        elif language == "Rust":
            for m in RUST_USE_RE.finditer(content):
                if m.group(2):  # `mod foo;`
                    mod_name = m.group(2)
                    add(str(parent / f"{mod_name}.rs"))
                    add(str(parent / mod_name / "mod.rs"))
                elif m.group(1):
                    parts = m.group(1).split("::")
                    rel = "/".join(parts[:2])
                    for tf in tree_files:
                        if tf.endswith(f"/{rel}.rs") or tf.endswith(f"/{parts[0]}.rs"):
                            add(tf)
                            break

    return candidates


def resolve_merge_base(repo: str, base_commit: str, target_commit: str) -> str:
    """Resolve exact PR merge-base via GitHub three-dot compare so unrelated main commits never leak into the diff."""
    proc = subprocess.run(
        [
            "gh", "api",
            f"repos/{repo}/compare/{base_commit}...{target_commit}",
            "--jq", ".merge_base_commit.sha",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    sha = proc.stdout.strip()
    if proc.returncode == 0 and len(sha) == 40:
        return sha
    raise RuntimeError(f"Could not verify merge base for {repo} at {target_commit}")


def build_packs_for_pr(
    pr: dict[str, Any],
    *,
    max_file_ctx_chars: int = 120_000,
    max_repo_extra_chars: int = 80_000,
) -> dict[str, Any]:
    """Materialize diff_only, file_context, and repo_context packs for one PR."""
    base_commit = pr["base_commit"]
    target_commit = pr["target_commit"]
    gh_meta = pr.get("github") or {}

    # Zero-leakage guard: target_commit must never be the post-merge commit
    if gh_meta.get("pr_merge_commit_sha") and target_commit == gh_meta["pr_merge_commit_sha"]:
        raise RuntimeError(f"Leakage guard triggered: target_commit == merge_commit_sha for {pr['instance_id']}")

    diff_base = pr.get("merge_base_commit") or resolve_merge_base(pr["repo"], base_commit, target_commit)
    repo_dir = ensure_commits_fetched(pr["repo"], pr["clone_url"], diff_base, target_commit)

    diff_text = run_git(repo_dir, ["diff", "--no-color", f"{diff_base}..{target_commit}"]).stdout
    names_out = run_git(repo_dir, ["diff", "--name-only", f"{diff_base}..{target_commit}"]).stdout
    modified_paths = sorted(p for p in names_out.splitlines() if p.strip())

    header = (
        f"# Pull Request Under Review\n"
        f"- Repository: {pr['repo']}\n"
        f"- Language: {pr['language']}\n"
        f"- PR Number: #{pr['pr_number']}\n"
        f"- Title: {gh_meta.get('pr_title') or pr.get('pr_title') or '(unavailable)'}\n"
        f"- Base Commit: {base_commit}\n"
        f"- Review Commit: {target_commit}\n\n"
        f"## Unified Diff\n```diff\n{diff_text}\n```\n"
    )
    diff_only_text = header

    # File context: full line-numbered modified files at target_commit
    modified_contents: dict[str, str] = {}
    file_blocks: list[str] = []
    file_chars_used = 0
    file_truncated = False
    included_modified: list[str] = []

    for mpath in modified_paths:
        blob = read_blob_text(repo_dir, target_commit, mpath)
        if blob is None:
            continue
        modified_contents[mpath] = blob
        numbered = f"### File: `{mpath}` (at {target_commit[:12]})\n```\n{add_line_numbers(blob)}\n```\n"
        if file_chars_used + len(numbered) > max_file_ctx_chars:
            file_truncated = True
            continue
        file_blocks.append(numbered)
        file_chars_used += len(numbered)
        included_modified.append(mpath)

    file_context_text = (
        diff_only_text
        + "\n## Full Modified Files (at Review Commit)\n"
        + ("\n".join(file_blocks) if file_blocks else "(No modified text files within budget.)\n")
    )

    # Repo context: deterministic 1-hop static neighbors strictly from target_commit
    tree_files = list_tree_files(repo_dir, target_commit)
    neighbor_paths = resolve_1hop_neighbors(pr["language"], modified_contents, tree_files)

    repo_blocks: list[str] = []
    repo_chars_used = 0
    repo_truncated = False
    included_neighbors: list[str] = []

    for npath in neighbor_paths:
        blob = read_blob_text(repo_dir, target_commit, npath, max_bytes=120_000)
        if blob is None:
            continue
        numbered = f"### Related File: `{npath}` (at {target_commit[:12]})\n```\n{add_line_numbers(blob)}\n```\n"
        if repo_chars_used + len(numbered) > max_repo_extra_chars:
            repo_truncated = True
            continue
        repo_blocks.append(numbered)
        repo_chars_used += len(numbered)
        included_neighbors.append(npath)

    repo_context_text = (
        file_context_text
        + "\n## 1-Hop Related Repository Files (at Review Commit)\n"
        + ("\n".join(repo_blocks) if repo_blocks else "(No 1-hop local imports/siblings resolved.)\n")
    )

    inst_dir = PACKS_DIR / pr["instance_id"].replace("#", "__")
    inst_dir.mkdir(parents=True, exist_ok=True)
    packs = {
        "diff_only": diff_only_text,
        "file_context": file_context_text,
        "repo_context": repo_context_text,
    }
    telemetry: dict[str, Any] = {}
    for regime, text in packs.items():
        p = inst_dir / f"{regime}.txt"
        p.write_text(text, encoding="utf-8")
        telemetry[regime] = {
            "path": str(p.relative_to(ROOT)),
            "sha256": sha256_text(text),
            "chars": len(text),
            "est_tokens": est_tokens(text),
        }

    meta = {
        "instance_id": pr["instance_id"],
        "repo": pr["repo"],
        "language": pr["language"],
        "base_commit": base_commit,
        "merge_base_commit": diff_base,
        "target_commit": target_commit,
        "modified_files_total": len(modified_paths),
        "modified_files_included": included_modified,
        "file_context_truncated": file_truncated,
        "neighbor_candidates_total": len(neighbor_paths),
        "neighbor_files_included": included_neighbors,
        "repo_context_truncated": repo_truncated,
        "packs": telemetry,
    }
    (inst_dir / "pack_meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    return meta


def summarize_pack_sizes(metas: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"n_prs": len(metas), "by_regime": {}}
    for regime in ("diff_only", "file_context", "repo_context"):
        toks = sorted(m["packs"][regime]["est_tokens"] for m in metas)
        if not toks:
            continue
        p95_idx = min(len(toks) - 1, int(0.95 * len(toks)))
        summary["by_regime"][regime] = {
            "min_est_tokens": toks[0],
            "median_est_tokens": int(statistics.median(toks)),
            "p95_est_tokens": toks[p95_idx],
            "max_est_tokens": toks[-1],
            "fits_32k_with_20pct_headroom": sum(1 for t in toks if t <= int(32768 * 0.8)),
            "fits_64k_with_20pct_headroom": sum(1 for t in toks if t <= int(65536 * 0.8)),
            "fits_128k_with_20pct_headroom": sum(1 for t in toks if t <= int(131072 * 0.8)),
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Materialize deterministic context packs for a manifest.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=MANIFEST_DIR / "first_study_defect_20.json",
    )
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    prs = manifest["prs"][: args.limit] if args.limit else manifest["prs"]

    metas: list[dict[str, Any]] = []
    for i, pr in enumerate(prs, 1):
        meta = build_packs_for_pr(pr)
        metas.append(meta)
        p = meta["packs"]
        print(
            f"[{i:2d}/{len(prs)}] {pr['instance_id']} | "
            f"diff={p['diff_only']['est_tokens']:5d}t | "
            f"file={p['file_context']['est_tokens']:6d}t | "
            f"repo={p['repo_context']['est_tokens']:6d}t "
            f"(+{len(meta['neighbor_files_included'])} neighbors)"
        )

    stats = summarize_pack_sizes(metas)
    stats_path = MANIFEST_DIR / f"{args.manifest.stem}_pack_stats.json"
    stats_path.write_text(
        json.dumps({"manifest": args.manifest.name, "summary": stats, "items": metas}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"\nPack size summary written to {stats_path}:")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()

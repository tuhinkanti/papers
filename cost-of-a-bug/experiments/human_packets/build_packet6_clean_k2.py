"""Build Packet 6: Blinded Human False-Alarm Audit of K=2 Clean-PR Comments (32 items: 8 per model).

Models: gpt-6-luna, gpt-6.2-sol, claude-haiku-5-5, claude-sonnet-5-5 (all low effort, K=2, 16 clean PRs).
Outputs:
  human_packets/FOR_RATERS/Packet6_Clean_K2_RaterA.html
  human_packets/ORGANIZER_PRIVATE/keys/Packet6_Clean_K2_key.json
"""
from __future__ import annotations

import hashlib
import html
import json
import random
import sys
from pathlib import Path

WS = Path("<WORKSPACE_ROOT>")
BENCH = WS / "tracecr_bench"
PACKS = BENCH / "data/packs"
OUT_HTML = WS / "human_packets/FOR_RATERS/Packet6_Clean_K2_RaterA.html"
OUT_KEY = WS / "human_packets/ORGANIZER_PRIVATE/keys/Packet6_Clean_K2_key.json"
SEED = 20261214

sys.path.insert(0, str(WS))
sys.path.insert(0, str(WS / "human_packets"))
from tracecr_bench import runner  # noqa: E402
import build_wave1_packets as bwp  # noqa: E402


def load_all_91() -> list[dict]:
    plan = json.loads((BENCH / "runs/clean_top2_16pr/plan.json").read_text())
    manifest = {
        p["instance_id"]: p
        for p in json.loads((BENCH / "data/manifests/first_study_clean_16_human_verified.json").read_text())["prs"]
    }
    prs = sorted(plan["packet_sha256"])
    rows = []
    for m in ("gpt-6-luna", "gpt-6.2-sol", "claude-sonnet-5-5"):
        for pr in prs:
            slug = pr.replace("#", "__")
            rp = BENCH / "runs/clean_top2_16pr" / slug / m / "low" / "result.json"
            if not rp.exists():
                continue
            r = json.loads(rp.read_text())
            if r.get("status") != "DELIVERED":
                continue
            fs, _ = runner.parse_findings_json(r["text"])
            if not fs:
                continue
            for idx, f in enumerate(fs):
                rows.append({"model": m, "pr": pr, "finding_idx": idx, "finding": f, "meta": manifest[pr]})
    for pr in prs:
        slug = pr.replace("#", "__")
        rp = BENCH / "runs/p1_haiku_clean_16pr/run" / slug / "low" / "review.json"
        d = json.loads(rp.read_text())
        if d.get("status") != "OK" or not d.get("findings"):
            continue
        for idx, f in enumerate(d["findings"]):
            rows.append({"model": "claude-haiku-5-5", "pr": pr, "finding_idx": idx, "finding": f, "meta": manifest[pr]})
    assert len(rows) == 91, f"Expected 91 comments, got {len(rows)}"
    return rows


def main():
    all_rows = load_all_91()
    rng = random.Random(SEED)

    # Stratified sample: 8 comments per model (32 total), spreading across PRs where possible
    selected = []
    for m in ("gpt-6-luna", "gpt-6.2-sol", "claude-haiku-5-5", "claude-sonnet-5-5"):
        pool = [r for r in all_rows if r["model"] == m]
        rng.shuffle(pool)
        # Prefer PR diversity first
        by_pr: dict[str, list[dict]] = {}
        for r in pool:
            by_pr.setdefault(r["pr"], []).append(r)
        picked = []
        pr_order = list(by_pr.keys())
        while len(picked) < 8:
            for pr in pr_order:
                if by_pr[pr] and len(picked) < 8:
                    picked.append(by_pr[pr].pop(0))
        selected.extend(picked)

    assert len(selected) == 32
    rng.shuffle(selected)

    pub_items = []
    key_items = []
    for idx, r in enumerate(selected):
        oid = hashlib.sha256(f"{SEED}|Packet6_Clean_K2|RaterA|{idx}".encode()).hexdigest()[:8].upper()
        f = r["finding"]
        meta = r["meta"]
        pr = r["pr"]
        pack_dir = PACKS / pr.replace("#", "__")
        rel_path = f.get("path") or ""
        s_line = int(f.get("start_line") or 1)
        e_line = int(f.get("end_line") or s_line)
        repo = meta["clone_url"].replace("https://github.com/", "").replace(".git", "")
        sha_commit = (meta.get("github") or {}).get("pr_merge_commit_sha") or meta.get("base_commit") or ""
        pr_url = meta.get("pr_url") or ""
        code_url = f"https://github.com/{repo}/blob/{sha_commit}/{rel_path}#L{s_line}-L{e_line}" if (sha_commit and rel_path) else pr_url
        diff_url = f"{pr_url}/files" if pr_url else ""

        code_ex = bwp.extract_file_excerpt_from_pack(pack_dir, rel_path, s_line, e_line, pad=10)
        if not code_ex:
            code_ex = "(See diff excerpt and pinned GitHub link below)"
        diff_ex = bwp.extract_diff_excerpt_from_pack(pack_dir, rel_path, max_lines=90)

        pub_items.append({
            "id": oid,
            "repo": f"{repo} #{meta['pr_number']}",
            "language": meta.get("language", ""),
            "prTitle": meta.get("pr_title", ""),
            "file": f"{rel_path}:{s_line}-{e_line}",
            "observation": f.get("comment") or "",
            "codeUrl": code_url,
            "diffUrl": diff_url,
            "codeExcerpt": code_ex,
            "diffExcerpt": diff_ex,
        })
        key_items.append({
            "id": oid,
            "order": idx,
            "model": r["model"],
            "arm": "low",
            "cap": "K=2",
            "pr": pr,
            "finding_idx": r["finding_idx"],
            "path": rel_path,
            "start_line": s_line,
            "end_line": e_line,
            "model_category": f.get("category"),
            "model_severity": f.get("severity"),
        })

    # Render using Packet 2 template, updated cleanly to Packet 6 branding/IDs
    page = bwp.render_packet2_html(pub_items, "Rater A", "packet6_clean_k2_raterA_v1")
    page = (
        page
        .replace("Packet 2 · TraceCR Clean-PR Tax", "Packet 6 · K=2 Clean-PR False-Alarm Audit")
        .replace("Packet 2 · TraceCR-Bench Clean-PR Findings", "Packet 6 · K=2 Clean-PR False-Alarm Audit")
        .replace("Packet2_TraceCR_CleanTax", "Packet6_Clean_K2")
        .replace("(~30 min)", "(~15 min; 8 per model across 4 models, blinded)")
    )
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_KEY.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(page)
    OUT_KEY.write_text(json.dumps({
        "packet": "Packet6_Clean_K2",
        "seed": SEED,
        "count": len(key_items),
        "per_model": {m: sum(1 for k in key_items if k["model"] == m) for m in ("gpt-6-luna", "gpt-6.2-sol", "claude-haiku-5-5", "claude-sonnet-5-5")},
        "items": key_items,
    }, indent=2) + "\n")
    print(f"Wrote {OUT_HTML} ({len(pub_items)} items) and {OUT_KEY}")


if __name__ == "__main__":
    main()

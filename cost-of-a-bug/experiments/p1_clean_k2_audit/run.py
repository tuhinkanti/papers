"""P1-Clean-K2-Audit: Blinded Cross-Model False-Alarm Audit of All 91 Low-Effort K=2 Clean-PR Comments.

Models audited (blind): gpt-6-luna (14), gpt-6.2-sol (21), claude-haiku-5-5 (25), claude-sonnet-5-5 (31) = 91 comments across 16 clean PRs.
Independent blinded auditors: GPT-6.3 Astra (SIWC) and Claude Opus 5.5 (isolated tool-free CLI).
Taxonomy (identical to Packet 2 / Packet 6):
  TRUE_DEFECT (with priority P0/P1/P2/P3) | NITPICK (N/A) | FALSE_POSITIVE (N/A) | INSUFFICIENT_EVIDENCE (N/A)

Commands:
  lock      freeze manifest + code -> lock.json
  audit     run 16 Astra + 16 Opus blinded per-PR calls (resumable)
  analyze   compute per-model rates, inter-model agreement, Cohen's kappa -> RESULTS.json
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
ROOT = BENCH.parent
PACKS = BENCH / "data/packs"
RUN = HERE / "run"

sys.path.insert(0, str(ROOT))
from tracecr_bench import runner, transport  # noqa: E402

ASTRA = "gpt-6.3-astra"
OPUS = "claude-opus-5-5"
MODELS_AUDITED = ("gpt-6-luna", "gpt-6.2-sol", "claude-haiku-5-5", "claude-sonnet-5-5")
SEED = 20261214
CLASSES = ("TRUE_DEFECT", "NITPICK", "FALSE_POSITIVE", "INSUFFICIENT_EVIDENCE")
PRIOS = ("P0", "P1", "P2", "P3", "N/A")

SYSTEM = (
    "You are auditing AI code-review comments posted on a merged pull request (PR). "
    "For each numbered finding below, read the PR diff and surrounding context carefully and classify the finding into one of four categories:\n"
    "- TRUE_DEFECT: A credible trigger causes an observable bug, crash, data corruption, security flaw, or functional regression introduced or exposed by the PR. Assign priority P0 (data loss/security/crash on common path), P1 (wrong behavior in normal use), P2 (edge-case or minor functional bug), or P3 (trivial defect).\n"
    "- NITPICK: Valid readability, style, maintainability, defensive hardening, or test-coverage suggestion without a demonstrated behavioral defect (priority = N/A).\n"
    "- FALSE_POSITIVE: Incorrect, contradicted by the code/diff, speculative without basis in the shown code, or irrelevant to the change (priority = N/A).\n"
    "- INSUFFICIENT_EVIDENCE: The shown diff/context leaves a material fact unresolved so you cannot tell whether it is a defect or false positive (priority = N/A).\n"
    "Be strict and objective. Do not assume comments are valid just because they sound plausible; verify against the diff/context. "
    'Return ONLY a JSON array with one object per finding: '
    '[{"fid": "F0", "classification": "TRUE_DEFECT|NITPICK|FALSE_POSITIVE|INSUFFICIENT_EVIDENCE", "priority": "P0|P1|P2|P3|N/A", "reason": "<one sentence citing code>"}].'
)

sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
load = lambda p: json.loads(Path(p).read_text())
slug = lambda i: i.replace("#", "__")


def save(p: Path, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(x, indent=1) + "\n")
    os.replace(tmp, p)


PLAN = load(BENCH / "runs/clean_top2_16pr/plan.json")


def build_packet(pr: str) -> str:
    pack = PACKS / slug(pr)
    diff = (pack / "diff_only.txt").read_text()
    ctx = (pack / "repo_context.txt").read_text()
    assert ctx.startswith(diff)
    pkt = diff + ctx[len(diff):][:18000]
    assert sha(pkt) == PLAN["packet_sha256"][pr], f"hash mismatch: {pr}"
    return pkt


def build_items_by_pr():
    prs = sorted(PLAN["packet_sha256"])
    by_pr = {}
    for pr in prs:
        rows = []
        for m in ("gpt-6-luna", "gpt-6.2-sol", "claude-sonnet-5-5"):
            rp = BENCH / "runs/clean_top2_16pr" / slug(pr) / m / "low" / "result.json"
            if not rp.exists():
                continue
            r = load(rp)
            if r.get("status") != "DELIVERED":
                continue
            fs, _ = runner.parse_findings_json(r["text"])
            for idx, f in enumerate(fs or []):
                rows.append({"model": m, "pr": pr, "finding_idx": idx, "finding": f})
        hp = BENCH / "runs/p1_haiku_clean_16pr/run" / slug(pr) / "low" / "review.json"
        hd = load(hp)
        if hd.get("status") == "OK":
            for idx, f in enumerate(hd.get("findings") or []):
                rows.append({"model": "claude-haiku-5-5", "pr": pr, "finding_idx": idx, "finding": f})
        if rows:
            rng = random.Random(f"{SEED}|{pr}")
            rng.shuffle(rows)
            for k, r in enumerate(rows):
                r["fid"] = f"F{k}"
            by_pr[pr] = rows
    total = sum(len(v) for v in by_pr.values())
    assert total == 91, f"Expected 91 findings, got {total}"
    return by_pr


def build_prompt(pr: str, items: list[dict]) -> str:
    pkt = build_packet(pr)
    lines = ["## Findings to Audit (blinded order)"]
    for it in items:
        f = it["finding"]
        loc = f"{f.get('path','')}:{f.get('start_line','')}-{f.get('end_line','')}"
        lines.append(f"[{it['fid']}] ({loc}) {f.get('comment','')}")
    return pkt + "\n\n" + "\n".join(lines) + "\n\nReturn ONLY the JSON array."


def parse_audit_json(text: str, expected_fids: list[str]) -> dict[str, dict]:
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise ValueError("no json array")
    arr = json.loads(m.group(0))
    if not isinstance(arr, list):
        raise ValueError("not list")
    out = {}
    for row in arr:
        fid = str(row.get("fid", "")).strip()
        cls = str(row.get("classification", "")).strip().upper()
        prio = str(row.get("priority", "N/A")).strip().upper()
        if fid not in expected_fids or cls not in CLASSES:
            raise ValueError(f"bad row: {fid} {cls}")
        if cls != "TRUE_DEFECT":
            prio = "N/A"
        elif prio not in ("P0", "P1", "P2", "P3"):
            prio = "P2"
        out[fid] = {"classification": cls, "priority": prio, "reason": str(row.get("reason", ""))[:400]}
    if set(out.keys()) != set(expected_fids):
        raise ValueError(f"missing fids: {set(expected_fids) - set(out.keys())}")
    return out


_astra = None
def call_astra(dest: Path, prompt: str) -> str:
    global _astra
    if _astra is None:
        sys.path.insert(0, str(ROOT / "codemap_verification/study36/followup_h3/grading_c7/own_runner"))
        import astra_own, astra_transport  # noqa: E402
        astra_transport.SHELL[ASTRA] = "luna"
        if ASTRA not in astra_own.provider.MODELS:
            astra_own.provider.MODELS = tuple(astra_own.provider.MODELS) + (ASTRA,)
        _astra = astra_own
    raw = _astra.provider.call(
        ASTRA,
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        8192,
        dest,
    )
    if raw.get("status") == "blocked":
        raise RuntimeError(f"Astra blocked: {raw}")
    return raw.get("text") or ""


def call_opus(dest: Path, prompt: str) -> str:
    dest.mkdir(parents=True, exist_ok=True)
    transport.EMPTY_CWD.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_EFFORT")}
    cmd = [
        "claude", "-p", "--safe-mode", "--tools", "", "--model", OPUS,
        "--output-format", "json", "--system-prompt", SYSTEM, "--effort", "low",
    ]
    pr = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=420, cwd=transport.EMPTY_CWD, env=env)
    (dest / "stdout.json").write_text(pr.stdout)
    (dest / "stderr.txt").write_text(pr.stderr)
    o = json.loads(pr.stdout) if pr.stdout.strip() else {}
    if pr.returncode or o.get("is_error"):
        raise RuntimeError(f"Opus error: {(o.get('result') or pr.stderr)[:300]}")
    return o.get("result") or ""


def run_auditor(auditor: str, by_pr: dict):
    prs = sorted(by_pr)
    def one(pr):
        out = RUN / auditor / slug(pr) / "result.json"
        if out.exists():
            return
        items = by_pr[pr]
        fids = [x["fid"] for x in items]
        prompt = build_prompt(pr, items)
        parsed = None
        err = None
        for k in (1, 2):
            try:
                txt = call_astra(out.parent / f"try_{k}", prompt) if auditor == "astra" else call_opus(out.parent / f"try_{k}", prompt)
                parsed = parse_audit_json(txt, fids)
                break
            except Exception as e:
                err = repr(e)
        save(out, {"auditor": auditor, "pr": pr, "status": "OK" if parsed else "UNRESOLVED", "error": err if not parsed else None, "ratings": parsed})
        print(f"[{auditor}] {pr} -> {'OK' if parsed else 'UNRESOLVED'} ({len(fids)} items)", flush=True)

    workers = 1 if auditor == "astra" else 3
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, prs))
    print(f"=== AUDITOR COMPLETE: {auditor} ===", flush=True)


def audit():
    by_pr = build_items_by_pr()
    with ThreadPoolExecutor(2) as ex:
        f1 = ex.submit(run_auditor, "astra", by_pr)
        f2 = ex.submit(run_auditor, "opus", by_pr)
        f1.result()
        f2.result()


def cohens_kappa(a_list: list[str], b_list: list[str]) -> float:
    n = len(a_list)
    if not n:
        return 0.0
    po = sum(x == y for x, y in zip(a_list, b_list)) / n
    labs = sorted(set(a_list) | set(b_list))
    pe = sum((a_list.count(l) / n) * (b_list.count(l) / n) for l in labs)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def analyze():
    by_pr = build_items_by_pr()
    records = []
    for pr, items in sorted(by_pr.items()):
        ar = load(RUN / "astra" / slug(pr) / "result.json")
        op = load(RUN / "opus" / slug(pr) / "result.json")
        assert ar["status"] == "OK" and op["status"] == "OK", f"Unresolved on {pr}"
        for it in items:
            fid = it["fid"]
            records.append({
                "pr": pr,
                "model": it["model"],
                "finding_idx": it["finding_idx"],
                "fid": fid,
                "path": it["finding"].get("path"),
                "astra": ar["ratings"][fid],
                "opus": op["ratings"][fid],
            })

    def summarize(sub):
        out = {"n": len(sub)}
        for aud in ("astra", "opus"):
            cnt = {c: sum(r[aud]["classification"] == c for r in sub) for c in CLASSES}
            cnt["P0_P1"] = sum(r[aud]["classification"] == "TRUE_DEFECT" and r[aud]["priority"] in ("P0", "P1") for r in sub)
            out[aud] = cnt
        out["both_true_defect"] = sum(r["astra"]["classification"] == "TRUE_DEFECT" and r["opus"]["classification"] == "TRUE_DEFECT" for r in sub)
        out["both_false_positive"] = sum(r["astra"]["classification"] == "FALSE_POSITIVE" and r["opus"]["classification"] == "FALSE_POSITIVE" for r in sub)
        out["either_false_positive"] = sum(r["astra"]["classification"] == "FALSE_POSITIVE" or r["opus"]["classification"] == "FALSE_POSITIVE" for r in sub)
        out["both_nitpick"] = sum(r["astra"]["classification"] == "NITPICK" and r["opus"]["classification"] == "NITPICK" for r in sub)
        out["exact_agreement"] = sum(r["astra"]["classification"] == r["opus"]["classification"] for r in sub)
        return out

    a_cls = [r["astra"]["classification"] for r in records]
    o_cls = [r["opus"]["classification"] for r in records]
    a_fp = ["FP" if x == "FALSE_POSITIVE" else "NON_FP" for x in a_cls]
    o_fp = ["FP" if x == "FALSE_POSITIVE" else "NON_FP" for x in o_cls]
    a_def = ["DEF" if x == "TRUE_DEFECT" else "NON_DEF" for x in a_cls]
    o_def = ["DEF" if x == "TRUE_DEFECT" else "NON_DEF" for x in o_cls]

    res = {
        "total_comments": len(records),
        "prs_with_comments": len(by_pr),
        "overall": summarize(records),
        "agreement": {
            "exact_4class": round(sum(x == y for x, y in zip(a_cls, o_cls)) / len(records), 4),
            "kappa_4class": round(cohens_kappa(a_cls, o_cls), 4),
            "kappa_false_positive": round(cohens_kappa(a_fp, o_fp), 4),
            "kappa_true_defect": round(cohens_kappa(a_def, o_def), 4),
        },
        "by_model": {m: summarize([r for r in records if r["model"] == m]) for m in MODELS_AUDITED},
    }
    save(HERE / "RESULTS.json", res)
    save(HERE / "records.json", records)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "lock":
        by_pr = build_items_by_pr()
        save(HERE / "lock.json", {
            "seed": SEED,
            "total_comments": sum(len(v) for v in by_pr.values()),
            "prs": sorted(by_pr),
            "system_sha256": sha(SYSTEM),
            "code_sha256": sha(Path(__file__).read_bytes()),
        })
        print("LOCKED:", HERE / "lock.json")
    elif cmd == "audit":
        audit()
    elif cmd == "analyze":
        analyze()
    else:
        print(__doc__)
        sys.exit(1)

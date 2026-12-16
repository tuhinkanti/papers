"""P1-Haiku Clean K=2 Check: Claude Haiku 5.5 (low & high, 32 calls) on the 16 signed-off clean PRs.

Uses bit-for-bit identical 16 packets (verified against clean_top2_16pr/plan.json SHA-256 hashes)
and the exact locked K=2 system prompt. Never modifies clean_top2_16pr/.
"""
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
ROOT = BENCH.parent
PLAN = json.loads((BENCH / "runs/clean_top2_16pr/plan.json").read_text())
PACKS = BENCH / "data/packs"
RUN = HERE / "run"

sys.path.insert(0, str(ROOT))
from tracecr_bench import runner, transport  # noqa: E402

HAIKU = "claude-haiku-5-5"
SEED = 20261213
QUOTA = ("quota", "usage limit", "rate limit", "hit your limit", "resets", "exhausted", "not logged in", "/login", "429", "401", "403")
TRANSIENT = {"TIMEOUT", "PROVIDER_ERROR", "EMPTY_COMPLETION"}
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
load = lambda p: json.loads(Path(p).read_text())


def save(p: Path, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(x, indent=1) + "\n")
    os.replace(tmp, p)


def build_packet(pr: str) -> str:
    pack = PACKS / pr.replace("#", "__")
    diff = (pack / "diff_only.txt").read_text()
    ctx = (pack / "repo_context.txt").read_text()
    assert ctx.startswith(diff)
    pkt = diff + ctx[len(diff):][:18000]
    assert sha(pkt) == PLAN["packet_sha256"][pr], f"hash mismatch on {pr}"
    return pkt


def schedule():
    prs = sorted(PLAN["packet_sha256"])
    random.Random(SEED).shuffle(prs)
    out = []
    for idx, pr in enumerate(prs):
        effs = ["low", "high"]
        if idx % 2:
            effs.reverse()
        out.extend((pr, e) for e in effs)
    return out


def call_haiku(dest: Path, system: str, prompt: str, effort: str):
    dest.mkdir(parents=True, exist_ok=True)
    transport.EMPTY_CWD.mkdir(exist_ok=True)
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_EFFORT")
    }
    cmd = [
        "claude", "-p", "--safe-mode", "--tools", "", "--model", HAIKU,
        "--output-format", "json", "--system-prompt", system, "--effort", effort,
    ]
    t0 = time.time()
    try:
        pr = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=300, cwd=transport.EMPTY_CWD, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "seconds": round(time.time() - t0, 1)}
    (dest / "stdout.json").write_text(pr.stdout)
    (dest / "stderr.txt").write_text(pr.stderr)
    try:
        o = json.loads(pr.stdout)
    except ValueError:
        o = {}
    u = o.get("usage") or {}
    used = list(o.get("modelUsage") or {})
    r = {
        "text": o.get("result") or "",
        "seconds": round(time.time() - t0, 1),
        "stop": o.get("stop_reason"),
        "usage": u,
        "input_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
        "output_tokens": u.get("output_tokens"),
        "cost_usd_reported": o.get("total_cost_usd"),
        "models": used,
    }
    if o.get("stop_reason") == "refusal":
        st = "REFUSAL"
    elif pr.returncode or o.get("is_error"):
        st, r["reason"] = "PROVIDER_ERROR", (r["text"] or pr.stderr)[:400]
    elif used != [HAIKU]:
        st, r["reason"] = "MODEL_IDENTITY_FAILURE", f"got {used}"
    elif o.get("num_turns") != 1:
        st, r["reason"] = "TOOL_CONTRACT_FAILURE", f"num_turns={o.get('num_turns')}"
    elif not r["text"].strip():
        st = "EMPTY_COMPLETION"
    else:
        st = "DELIVERED"
    return {"status": st, **r}


def blocked(r):
    if r["status"] in ("BLOCKED", "QUOTA_BLOCKED"):
        return True
    if r["status"] == "PROVIDER_ERROR":
        return any(q in str(r.get("reason") or "").lower() for q in QUOTA)
    return False


def run_one(task):
    pr, eff = task
    cell = RUN / pr.replace("#", "__") / eff
    if (cell / "review.json").exists():
        return
    pkt = build_packet(pr)
    tries = sorted(cell.glob("try_*")) if cell.exists() else []
    spent = []
    for t in tries:
        if (t / "outcome.json").exists():
            oc = load(t / "outcome.json")
            if not blocked(oc):
                spent.append(oc)
    while True:
        if spent and (spent[-1]["status"] not in TRANSIENT or len(spent) == 2):
            r = spent[-1]
            break
        d = cell / f"try_{len(tries) + 1}"
        d.mkdir(parents=True, exist_ok=True)
        tries.append(d)
        r = call_haiku(d, PLAN["system"], pkt, eff)
        save(d / "outcome.json", r)
        if blocked(r):
            raise RuntimeError(f"Haiku blocked on {pr} {eff}: {r.get('reason')}")
        spent.append(r)
    f, err = runner.parse_findings_json(r["text"]) if r["status"] == "DELIVERED" else (None, r["status"])
    ok = f is not None and len(f) <= 2
    save(cell / "review.json", {
        "model": HAIKU,
        "instance_id": pr,
        "effort": eff,
        "status": "OK" if ok else (err or "TOO_MANY"),
        "findings": f if ok else None,
        "comments": len(f) if ok else None,
        "attempts": len(spent),
        "input_tokens": sum(s.get("input_tokens") or 0 for s in spent),
        "output_tokens": sum(s.get("output_tokens") or 0 for s in spent),
        "cost_usd_reported": sum(s.get("cost_usd_reported") or 0.0 for s in spent),
        "seconds": round(sum(s.get("seconds") or 0.0 for s in spent), 1),
    })
    print(f"[haiku-clean] {pr} {eff:4s} -> {'OK' if ok else err} ({len(f or [])} comments, {r.get('seconds')}s)", flush=True)


def main():
    sched = schedule()
    lock = {
        "model": HAIKU,
        "prompt_sha256": sha(PLAN["system"]),
        "clean_plan_sha256": sha((BENCH / "runs/clean_top2_16pr/plan.json").read_bytes()),
        "schedule_sha256": sha(json.dumps(sched)),
        "code_sha256": sha(Path(__file__).read_bytes()),
        "cells": len(sched),
        "seed": SEED,
    }
    lp = HERE / "lock.json"
    if not lp.exists():
        save(lp, lock)
    else:
        assert load(lp) == json.loads(json.dumps(lock)), "lock mismatch"

    # Keep pairs of one PR in sequence, 3 PRs in parallel
    by_pr = {}
    for pr, eff in sched:
        by_pr.setdefault(pr, []).append((pr, eff))
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda grp: [run_one(t) for t in grp], by_pr.values()))

    # Summarize results
    out = {"model": HAIKU, "prs": 16, "arms": {}}
    for eff in ("low", "high"):
        rows = [load(RUN / pr.replace("#", "__") / eff / "review.json") for pr in sorted(PLAN["packet_sha256"])]
        ok = [r for r in rows if r["status"] == "OK"]
        usd_unc = sum((r["input_tokens"] * 0.10 + r["output_tokens"] * 0.50) / 1e6 * (5 if r["input_tokens"] > 100_000 else 1) for r in rows)
        usd_cli = sum(r["cost_usd_reported"] for r in rows)
        c_list = [r["comments"] for r in ok]
        out["arms"][eff] = {
            "valid": len(ok),
            "total_comments": sum(c_list),
            "comments_per_pr": round(sum(c_list) / len(ok), 3) if ok else None,
            "silent_prs": sum(1 for c in c_list if c == 0),
            "one_comment_prs": sum(1 for c in c_list if c == 1),
            "two_comment_prs": sum(1 for c in c_list if c == 2),
            "uncached_usd": round(usd_unc, 5),
            "uncached_usd_per_pr": round(usd_unc / len(rows), 6),
            "cli_usd": round(usd_cli, 5),
            "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1),
        }
    # Paired high - low comments/PR
    diffs = []
    for pr in sorted(PLAN["packet_sha256"]):
        lo = load(RUN / pr.replace("#", "__") / "low/review.json")
        hi = load(RUN / pr.replace("#", "__") / "high/review.json")
        if lo["status"] == "OK" and hi["status"] == "OK":
            diffs.append(hi["comments"] - lo["comments"])
    rng = random.Random(SEED)
    bs = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(10000))
    out["paired_high_minus_low_comments_per_pr"] = {
        "n": len(diffs),
        "estimate": round(sum(diffs) / len(diffs), 4),
        "ci95": [round(bs[249], 4), round(bs[9749], 4)],
    }
    save(HERE / "RESULTS.json", out)
    print("=== HAIKU CLEAN K=2 RESULTS ===")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

"""P1-Frontier-75PR-Low2: Repeat low-effort pass (low2) for GPT-6.2 Sol and Claude Sonnet 5.5 on the locked 75-PR cohort (K=2).

Commands:
  lock      freeze prompt, packets, schedule, code, prereg -> lock.json (refuses overwrite)
  review    run 150 reviews (75 Sol low2 serial + 75 Sonnet low2 x3 parallel; resumable)
  grade     blind GLM-5.3 grading of all 150 reviews
  regrade   independent Astra re-grading of 30 non-empty reviews (15 Sol low2 + 15 Sonnet low2)
  analyze   single locked analysis after all 150 reviews and grades complete
"""
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # workspace root
P1H_DIR = ROOT / "codemap_verification/study36/followup_h3/p1_haiku"
P1E_DIR = ROOT / "codemap_verification/study36/followup_h3/p1_extend"
P1F_LOW_DIR = ROOT / "tracecr_bench/runs/p1_frontier_75pr"
P1F_HIGH_DIR = ROOT / "tracecr_bench/runs/p1_frontier_75pr_high"
PACKET5A_KEY = ROOT / "human_packets/ORGANIZER_PRIVATE/keys/Packet5A_Benchmark_P0P1_KEY.json"
PACKET5A_RAT = ROOT / "human_packets/ORGANIZER_PRIVATE/completed_ratings/Packet5A_Benchmark_P0P1_RaterA-final.json"
PACK = Path.home() / "Library/Caches/p1h-packets/packets"
TOP2 = Path.home() / "Documents/ChatGPT/photos/TraceCR-top2"
RUN = HERE / "run"

sys.path.insert(0, str(ROOT))
from tracecr_bench import runner, scorer, transport  # noqa: E402

SOL = "gpt-6.2-sol"
SONNET = "claude-sonnet-5-5"
MODELS = (SOL, SONNET)
ARM = "low2"
EFFORT = "low"
SEED = 20261215
# Standard API uncached list rates (USD per MTok) matching p1_frontier_75pr & p1_frontier_75pr_high
RATES = {SOL: (2.0, 10.0), SONNET: (2.0, 10.0)}
QUOTA = (
    "quota", "usage limit", "rate limit", "hit your limit", "resets",
    "exhausted", "not logged in", "/login", "429", "401", "403", "credit balance"
)
TRANSIENT = {
    "TIMEOUT", "PROVIDER_ERROR", "TRANSPORT_FAILURE", "PROTOCOL_FAILURE",
    "FAILED", "UNCERTAIN", "REJECTED", "INVALID_RESPONSE", "EMPTY_COMPLETION"
}

sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
load = lambda p: json.loads(Path(p).read_text())
slug = lambda i: i.replace("#", "__")


def save(p: Path, x) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(x, indent=1) + "\n")
    os.replace(tmp, p)


COHORT = {p["instance_id"]: p for p in load(P1H_DIR / "cohort.json")["prs"]}
PROMPT = load(TOP2 / "lock.json")["prompt"]


def packet(i: str) -> str:
    b = (PACK / slug(i) / "packet.txt").read_bytes()
    assert sha(b) == COHORT[i]["packet_sha256"], f"packet hash mismatch: {i}"
    return b.decode()


def schedule():
    ids = sorted(COHORT)
    random.Random(SEED).shuffle(ids)
    return [(m, i, ARM) for m in MODELS for i in ids]


def lock_doc():
    return {
        "prompt_sha256": sha(PROMPT),
        "grade_prompt_sha256": sha(scorer.JUDGE_SYSTEM),
        "cohort_sha256": sha((P1H_DIR / "cohort.json").read_bytes()),
        "p1h_lock_sha256": sha((P1H_DIR / "lock.json").read_bytes()),
        "p1e_results_sha256": sha((P1E_DIR / "RESULTS.json").read_bytes()),
        "p1f_low_lock_sha256": sha((P1F_LOW_DIR / "lock.json").read_bytes()),
        "p1f_low_results_sha256": sha((P1F_LOW_DIR / "RESULTS.json").read_bytes()),
        "p1f_high_lock_sha256": sha((P1F_HIGH_DIR / "lock.json").read_bytes()),
        "p1f_high_results_sha256": sha((P1F_HIGH_DIR / "RESULTS.json").read_bytes()),
        "schedule_sha256": sha(json.dumps(schedule())),
        "code_sha256": sha(Path(__file__).read_bytes()),
        "prereg_sha256": sha((HERE / "PREREGISTRATION.md").read_bytes()),
        "transport_sha256": sha(Path(transport.__file__).read_bytes()),
        "models": list(MODELS),
        "arm": ARM,
        "effort": EFFORT,
        "reviews": len(schedule()),
        "seed": SEED,
    }


def need_approval():
    assert (HERE / "lock.json").exists(), "run `lock` first"
    assert load(HERE / "lock.json") == json.loads(json.dumps(lock_doc())), "lock mismatch"
    assert (HERE / "APPROVED").exists(), "missing APPROVED file"


def call_sonnet(dest: Path, system: str, prompt: str, effort: str = EFFORT):
    dest.mkdir(parents=True, exist_ok=True)
    transport.EMPTY_CWD.mkdir(exist_ok=True)
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_EFFORT")
    }
    cmd = [
        "claude", "-p", "--safe-mode", "--tools", "", "--model", SONNET,
        "--output-format", "json", "--system-prompt", system, "--effort", effort,
    ]
    t0 = time.time()
    try:
        pr = subprocess.run(
            cmd, input=prompt, text=True, capture_output=True,
            timeout=600, cwd=transport.EMPTY_CWD, env=env,
        )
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
        "input_tokens": sum(
            u.get(k) or 0
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        ),
        "output_tokens": u.get("output_tokens"),
        "cost_usd_reported": o.get("total_cost_usd"),
        "models": used,
    }
    if o.get("stop_reason") == "refusal":
        st = "REFUSAL"
    elif pr.returncode or o.get("is_error"):
        st, r["reason"] = "PROVIDER_ERROR", (r["text"] or pr.stderr)[:400]
    elif used != [SONNET]:
        st, r["reason"] = "MODEL_IDENTITY_FAILURE", f"got {used}"
    elif o.get("num_turns") != 1:
        st, r["reason"] = "TOOL_CONTRACT_FAILURE", f"num_turns={o.get('num_turns')}"
    elif not r["text"].strip():
        st = "EMPTY_COMPLETION"
    else:
        st = "DELIVERED"
    return {"status": st, **r}


def call_sol(dest: Path, system: str, prompt: str, effort: str = EFFORT):
    r = transport.call_gpt_sol(dest, SOL, system, prompt, effort=effort, max_output_tokens=8192)
    return {
        "status": r["status"],
        "reason": r.get("reason"),
        "text": r["text"],
        "seconds": r["elapsed_seconds"],
        "input_tokens": r["input_tokens"],
        "output_tokens": r["output_tokens"],
        "reasoning_tokens": r.get("reasoning_tokens"),
        "response_id": r.get("response_id"),
        "usage": r["usage_raw"],
    }


def call_model(m: str, dest: Path, system: str, prompt: str):
    return call_sol(dest, system, prompt, EFFORT) if m == SOL else call_sonnet(dest, system, prompt, EFFORT)


def blocked(r: dict) -> bool:
    if r["status"] in ("BLOCKED", "QUOTA_BLOCKED"):
        return True
    if r["status"] == "PROVIDER_ERROR":
        msg = str(r.get("reason") or "").lower()
        return any(q in msg for q in QUOTA)
    return False


def rev(m: str, i: str) -> Path:
    return RUN / "reviews" / m / slug(i) / ARM / "review.json"


def review_one(m: str, i: str) -> None:
    cell = RUN / "reviews" / m / slug(i) / ARM
    if (cell / "review.json").exists():
        return
    tries = sorted(cell.glob("try_*")) if cell.exists() else []
    spent = []
    for t in tries:
        if not (t / "outcome.json").exists():
            spent.append({"status": "INTERRUPTED"})
        else:
            oc = load(t / "outcome.json")
            if not blocked(oc):
                spent.append(oc)
    while True:
        if spent and (spent[-1]["status"] not in TRANSIENT | {"INTERRUPTED"} or len(spent) == 2):
            r = spent[-1]
            break
        d = cell / f"try_{len(tries) + 1}"
        d.mkdir(parents=True, exist_ok=True)
        tries.append(d)
        try:
            r = call_model(m, d, PROMPT, packet(i))
        except Exception as e:
            r = {"status": "PROVIDER_ERROR", "reason": repr(e)[:300]}
        save(d / "outcome.json", r)
        if blocked(r):
            raise RuntimeError(f"{m} blocked on {i}: {r.get('reason')}")
        spent.append(r)
    f, err = runner.parse_findings_json(r["text"]) if r["status"] == "DELIVERED" else (None, r["status"])
    ok = f is not None and len(f) <= 2
    save(cell / "review.json", {
        "model": m,
        "instance_id": i,
        "arm": ARM,
        "effort": EFFORT,
        "status": "OK" if ok else (err or "TOO_MANY"),
        "findings": f if ok else None,
        "attempts": len(spent),
        "input_tokens": sum(s.get("input_tokens") or 0 for s in spent),
        "output_tokens": sum(s.get("output_tokens") or 0 for s in spent),
        "reasoning_tokens": sum(s.get("reasoning_tokens") or 0 for s in spent),
        "cost_usd_reported": sum(s.get("cost_usd_reported") or 0.0 for s in spent) if m == SONNET else None,
        "seconds": round(sum(s.get("seconds") or 0.0 for s in spent), 1),
        "missing_usage": any(s.get("input_tokens") is None or s.get("output_tokens") is None for s in spent),
    })
    print(f"[{m}] {i} -> {'OK' if ok else (err or 'TOO_MANY')} ({len(f or [])} findings, {r.get('seconds')}s)", flush=True)


def cells():
    return [(m, i) for m in MODELS for i in sorted(COHORT)]


def review():
    need_approval()
    def lane(m: str):
        ids = [i for mm, i, _ in schedule() if mm == m]
        workers = 1 if m == SOL else 3
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(lambda i: review_one(m, i), ids))
        print(f"=== LANE COMPLETE: {m} ===", flush=True)

    with ThreadPoolExecutor(2) as ex:
        futs = {m: ex.submit(lane, m) for m in MODELS}
        errors = []
        for m, f in futs.items():
            try:
                f.result()
            except Exception as e:
                print("LANE STOP", m, e, flush=True)
                errors.append((m, str(e)))
        if errors:
            sys.exit(2)


def gpath(m: str, i: str) -> Path:
    return RUN / "grades" / sha(f"{SEED}/{m}/{i}/{ARM}")[:20] / "grade.json"


def parse_pairs(text, refs, fs):
    pairs = scorer.parse_judge_matches(text)
    for field, n in (("ref_idx", len(refs)), ("finding_idx", len(fs))):
        ids = [v[field] for v in pairs]
        if len(set(ids)) != len(ids) or any(x < 0 or x >= n for x in ids):
            raise ValueError(field)
    return pairs


def grade():
    need_approval()
    missing = [c for c in cells() if not rev(*c).exists()]
    assert not missing, f"{len(missing)} reviews incomplete"

    def one(c):
        m, i = c
        out = gpath(m, i)
        if out.exists():
            return
        fs = load(rev(m, i))["findings"]
        refs = COHORT[i]["reference_comments"]
        if not fs:
            save(out, {"cell": [m, i, ARM], "status": "NO_DELIVERY" if fs is None else "OK", "pairs": []})
            return
        st, pairs = "UNRESOLVED", []
        for k in (1, 2):
            r = transport.call_deepseek_direct(
                out.parent / f"glm_{k}", "glm-5.3", scorer.JUDGE_SYSTEM,
                scorer.build_judge_prompt(i, refs, fs), effort="low",
            )
            if r["status"] == "QUOTA_BLOCKED":
                raise RuntimeError("GLM quota blocked")
            if r["status"] != "DELIVERED":
                continue
            try:
                pairs, st = parse_pairs(r["text"], refs, fs), "OK"
            except ValueError:
                pass
            break
        save(out, {"cell": [m, i, ARM], "status": st, "pairs": pairs})
        print(f"[GRADE] {out.parent.name} -> {st} ({len(pairs)} pairs)", flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, cells()))
    print("=== GRADING COMPLETE ===", flush=True)


def regrade():
    need_approval()
    missing = [c for c in cells() if not gpath(*c).exists()]
    assert not missing, f"{len(missing)} grades missing"
    sys.path.insert(0, str(ROOT / "codemap_verification/study36/followup_h3/grading_c7/own_runner"))
    import astra_own  # noqa: E402
    pool = []
    for m in MODELS:
        cand = [c for c in cells() if c[0] == m and load(rev(*c))["findings"]]
        cand.sort(key=lambda c: sha(f"{SEED}/regrade/{c}"))
        pool.extend(cand[:15])
    for c in pool:
        m, i = c
        k = sha(f"{SEED}/{m}/{i}/{ARM}")[:20]
        out = RUN / "regrades" / k / "grade.json"
        if out.exists():
            continue
        fs = load(rev(m, i))["findings"]
        refs = COHORT[i]["reference_comments"]
        raw = astra_own.provider.call(
            astra_own.ASTRA,
            [
                {"role": "system", "content": scorer.JUDGE_SYSTEM},
                {"role": "user", "content": scorer.build_judge_prompt(i, refs, fs)},
            ],
            4096,
            out.parent / "astra",
        )
        if raw.get("status") == "blocked":
            raise RuntimeError("Astra blocked")
        try:
            st, pairs = "OK", parse_pairs(raw.get("text") or "", refs, fs)
        except ValueError:
            st, pairs = "UNRESOLVED", []
        save(out, {"cell": [m, i, ARM], "status": st, "pairs": pairs})
        print(f"[REGRADE] {k} -> {st} ({len(pairs)} pairs)", flush=True)
    print("=== ASTRA REGRADE COMPLETE ===", flush=True)


def boot(d: dict, n: int = 10000):
    cl = {}
    for i, v in d.items():
        cl.setdefault(COHORT[i]["repo"], []).append(v)
    names = sorted(cl)
    rng = random.Random(SEED)
    N = len(d)
    est = sum(d.values()) / N
    bs = []
    for _ in range(n):
        x = rng.choices(names, k=len(names))
        bs.append(sum(sum(cl[k]) for k in x) / sum(len(cl[k]) for k in x))
    bs.sort()
    sums = [sum(v) for v in cl.values()]
    hits = sum(
        abs(sum(s if rng.random() < 0.5 else -s for s in sums)) >= abs(sum(sums)) - 1e-12
        for _ in range(n)
    )
    return {"estimate": est, "ci95": [bs[249], bs[9749]], "p": (hits + 1) / (n + 1), "prs": N, "repos": len(names)}


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def analyze():
    need_approval()
    assert all(gpath(*c).exists() for c in cells()), "grades incomplete"

    pe = _load_mod("pe_ro", P1E_DIR / "run.py")
    pf_low = _load_mod("pf_low_ro", P1F_LOW_DIR / "run.py")
    pf_high = _load_mod("pf_high_ro", P1F_HIGH_DIR / "run.py")

    G = {}
    R = {}
    for m in MODELS:
        for i in COHORT:
            G[(m, i, "low1")] = load(pf_low.gpath(m, i))
            R[(m, i, "low1")] = load(pf_low.rev(m, i))
            G[(m, i, "low2")] = load(gpath(m, i))
            R[(m, i, "low2")] = load(rev(m, i))
            G[(m, i, "high")] = load(pf_high.gpath(m, i))
            R[(m, i, "high")] = load(pf_high.rev(m, i))

    def hitset(m, i, p, keep=lambda _i, _k: True):
        return {
            v["ref_idx"]
            for v in G[(m, i, p)]["pairs"]
            if COHORT[i]["reference_comments"][v["ref_idx"]]["label"] == 1 and keep(i, v["ref_idx"])
        }

    def recall(m, i, p, keep=lambda _i, _k: True):
        den = [k for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1 and keep(i, k)]
        return len(hitset(m, i, p, keep) & set(den)) / len(den)

    def recall_two_low(m, i, keep=lambda _i, _k: True):
        den = [k for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1 and keep(i, k)]
        return len((hitset(m, i, "low1", keep) | hitset(m, i, "low2", keep)) & set(den)) / len(den)

    def uncached_usd(m, r):
        in_tok = r["input_tokens"] or 0
        out_tok = r["output_tokens"] or 0
        ri, ro = RATES[m]
        if m == SOL and in_tok > 272000:
            ri, ro = 2 * ri, 1.5 * ro
        return (in_tok * ri + out_tok * ro) / 1e6

    repeat_noise = {}
    high_robustness = {}
    two_low_contrasts = {}
    sens_drop = {}

    for m in MODELS:
        repeat_noise[f"{m}_low2_minus_low1"] = boot({i: recall(m, i, "low2") - recall(m, i, "low1") for i in COHORT})
        changed = sum(1 for i in COHORT if abs(recall(m, i, "low2") - recall(m, i, "low1")) > 1e-12)
        repeat_noise[f"{m}_low2_minus_low1"]["prs_changing_recall"] = changed
        repeat_noise[f"{m}_low2_minus_low1"]["pct_changing_recall"] = round(100.0 * changed / len(COHORT), 1)

        high_robustness[f"{m}_high_minus_low2"] = boot({i: recall(m, i, "high") - recall(m, i, "low2") for i in COHORT})
        high_robustness[f"{m}_high_minus_mean_low"] = boot({
            i: recall(m, i, "high") - 0.5 * (recall(m, i, "low1") + recall(m, i, "low2")) for i in COHORT
        })
        two_low_contrasts[f"{m}_two_low_minus_high"] = boot({i: recall_two_low(m, i) - recall(m, i, "high") for i in COHORT})
        two_low_contrasts[f"{m}_two_low_minus_low1"] = boot({i: recall_two_low(m, i) - recall(m, i, "low1") for i in COHORT})

        ok_l12 = [i for i in COHORT if "UNRESOLVED" not in (G[(m, i, "low1")]["status"], G[(m, i, "low2")]["status"])]
        sens_drop[f"{m}_low2_minus_low1"] = boot({i: recall(m, i, "low2") - recall(m, i, "low1") for i in ok_l12})
        ok_all = [
            i for i in COHORT
            if "UNRESOLVED" not in (G[(m, i, "low1")]["status"], G[(m, i, "low2")]["status"], G[(m, i, "high")]["status"])
        ]
        sens_drop[f"{m}_high_minus_mean_low"] = boot({
            i: recall(m, i, "high") - 0.5 * (recall(m, i, "low1") + recall(m, i, "low2")) for i in ok_all
        })
        ok_hl2 = [i for i in COHORT if "UNRESOLVED" not in (G[(m, i, "high")]["status"], G[(m, i, "low2")]["status"])]
        sens_drop[f"{m}_high_minus_low2"] = boot({i: recall(m, i, "high") - recall(m, i, "low2") for i in ok_hl2})

    arms_out = {}
    for m in MODELS:
        rows_l1 = [R[(m, i, "low1")] for i in COHORT]
        rows_l2 = [R[(m, i, "low2")] for i in COHORT]
        hits_l2 = sum(len(hitset(m, i, "low2")) for i in COHORT)
        hits_2l = sum(len(hitset(m, i, "low1") | hitset(m, i, "low2")) for i in COHORT)
        usd_l1 = sum(uncached_usd(m, r) for r in rows_l1)
        usd_l2 = sum(uncached_usd(m, r) for r in rows_l2)
        usd_2l = usd_l1 + usd_l2
        cli_l1 = sum(r.get("cost_usd_reported") or 0.0 for r in rows_l1) if m == SONNET else None
        cli_l2 = sum(r.get("cost_usd_reported") or 0.0 for r in rows_l2) if m == SONNET else None
        cli_2l = (cli_l1 + cli_l2) if m == SONNET else None
        arms_out[m] = {
            "low2": {
                "matches": hits_l2,
                "mean_recall": sum(recall(m, i, "low2") for i in COHORT) / len(COHORT),
                "comments_per_pr": sum(len(r["findings"] or []) for r in rows_l2) / len(COHORT),
                "uncached_usd": round(usd_l2, 4),
                "uncached_usd_per_pr": round(usd_l2 / len(COHORT), 5),
                "uncached_usd_per_match": round(usd_l2 / hits_l2, 5) if hits_l2 else None,
                "cli_cache_mix_usd": round(cli_l2, 4) if cli_l2 is not None else None,
                "cli_cache_mix_usd_per_match": round(cli_l2 / hits_l2, 5) if (cli_l2 is not None and hits_l2) else None,
                "mean_seconds": round(sum(r.get("seconds") or 0.0 for r in rows_l2) / len(rows_l2), 1),
                "statuses": {s: sum(r["status"] == s for r in rows_l2) for s in sorted({r["status"] for r in rows_l2})},
                "grades": {s: sum(G[(m, i, "low2")]["status"] == s for i in COHORT) for s in ("OK", "NO_DELIVERY", "UNRESOLVED")},
                "missing_usage_count": sum(1 for r in rows_l2 if r.get("missing_usage")),
            },
            "two_low": {
                "matches": hits_2l,
                "mean_recall": sum(recall_two_low(m, i) for i in COHORT) / len(COHORT),
                "comments_per_pr": sum(len(R[(m, i, "low1")]["findings"] or []) + len(R[(m, i, "low2")]["findings"] or []) for i in COHORT) / len(COHORT),
                "uncached_usd": round(usd_2l, 4),
                "uncached_usd_per_match": round(usd_2l / hits_2l, 5) if hits_2l else None,
                "cli_cache_mix_usd": round(cli_2l, 4) if cli_2l is not None else None,
                "cli_cache_mix_usd_per_match": round(cli_2l / hits_2l, 5) if (cli_2l is not None and hits_2l) else None,
            },
        }

    # Astra re-grade audit
    rg_files = sorted((RUN / "regrades").glob("*/grade.json"))
    astra_audit = None
    if rg_files:
        pos = lambda g: {
            (v["ref_idx"], v["finding_idx"])
            for v in g["pairs"]
            if COHORT[g["cell"][1]]["reference_comments"][v["ref_idx"]]["label"] == 1
        }
        rg = [load(p) for p in rg_files]
        by_m = {}
        for m in MODELS:
            sub = [g for g in rg if g["cell"][0] == m]
            by_m[m] = {
                "reviews": len(sub),
                "identical": sum(pos(g) == pos(G[tuple(g["cell"])]) for g in sub),
            }
        astra_audit = {
            "reviews": len(rg),
            "identical": sum(pos(g) == pos(G[tuple(g["cell"])]) for g in rg),
            "by_model": by_m,
        }

    # Serious bugs
    T = pe.sev_table()
    p5_key = load(PACKET5A_KEY)["items"]
    p5_ans = load(PACKET5A_RAT)["answers"]
    author_p0p1 = {
        (it["instance_id"], it["ref_idx"])
        for it in p5_key
        if p5_ans.get(it["id"], {}).get("severity") in ("P0", "P1")
    }
    serious_views = {}
    for vname, keep_fn in [
        ("primary_both_model_serious", lambda i, k: all(x in ("P0", "P1") for x in T[(i, k)].values()) and all(T[(i, k)].values())),
        ("sensitivity_either_model_serious", lambda i, k: any(x in ("P0", "P1") for x in T[(i, k)].values())),
        ("author_p0p1", lambda i, k: (i, k) in author_p0p1),
    ]:
        eligible = sorted(i for i in COHORT if any(keep_fn(i, k) for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1))
        refs_cnt = sum(1 for i in eligible for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1 and keep_fn(i, k))
        by_m = {}
        for m in MODELS:
            by_m[m] = {
                "low1_matches": sum(len(hitset(m, i, "low1", keep_fn)) for i in eligible),
                "low2_matches": sum(len(hitset(m, i, "low2", keep_fn)) for i in eligible),
                "low2_recall": sum(recall(m, i, "low2", keep_fn) for i in eligible) / len(eligible),
                "two_low_matches": sum(len(hitset(m, i, "low1", keep_fn) | hitset(m, i, "low2", keep_fn)) for i in eligible),
                "two_low_recall": sum(recall_two_low(m, i, keep_fn) for i in eligible) / len(eligible),
                "high_matches": sum(len(hitset(m, i, "high", keep_fn)) for i in eligible),
            }
        serious_views[vname] = {"serious_refs": refs_cnt, "prs_with_serious": len(eligible), "by_model": by_m}

    out = {
        "repeat_noise": repeat_noise,
        "high_robustness": high_robustness,
        "two_low_contrasts": two_low_contrasts,
        "sensitivity_drop_unresolved": sens_drop,
        "arms": arms_out,
        "astra_agreement": astra_audit,
        "serious_bugs": serious_views,
    }
    save(HERE / "RESULTS.json", out)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "lock":
        p = HERE / "lock.json"
        assert not p.exists(), "lock.json already exists"
        save(p, lock_doc())
        print("LOCKED:", p)
    elif cmd == "review":
        review()
    elif cmd == "grade":
        grade()
    elif cmd == "regrade":
        regrade()
    elif cmd == "analyze":
        analyze()
    else:
        print(__doc__)
        sys.exit(1)

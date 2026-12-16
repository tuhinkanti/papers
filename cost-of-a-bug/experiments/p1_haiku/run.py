"""P1-Haiku: Luna and Haiku on 75 new PRs, K=2. Order of commands:

  lock      hash prompt, packets, schedule, code -> lock.json (refuses to overwrite)
  smoke     Haiku low and high on ONE packet from the old 23-PR study (never the new cohort); checks token overhead
  review    the 450 reviews          (needs lock.json AND APPROVED; resumable)
  grade     GLM-5.3 grades           (needs all 450 reviews to have a disposition)
  regrade   Astra re-grades 60 non-empty reviews
  analyze   one analysis, after every grade exists
"""
import hashlib, itertools, json, os, random, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = Path.home() / "Library/Caches/p1h-packets/packets"
RUN = HERE / "run"
TOP2 = Path.home() / "Documents/ChatGPT/photos/TraceCR-top2"
sys.path.insert(0, str(HERE.parents[3]))
from tracecr_bench import runner, scorer, transport                         # noqa: E402

LUNA, HAIKU = "gpt-6-luna", "claude-haiku-5-5"
MODELS, PASSES = (LUNA, HAIKU), ("low1", "low2", "high")
SEED = 20261210
RATES = {LUNA: (0.10, 0.50), HAIKU: (0.10, 0.50)}                            # USD per million, uncached list price
QUOTA = ("quota", "usage limit", "rate limit", "hit your limit", "resets", "exhausted", "not logged in", "/login", "429", "401", "403")
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
load = lambda p: json.loads(Path(p).read_text())


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + ".tmp"); t.write_text(json.dumps(x, indent=1) + "\n"); os.replace(t, p)


slug = lambda i: i.replace("#", "__")
COHORT = {p["instance_id"]: p for p in load(HERE / "cohort.json")["prs"]}
PROMPT = load(TOP2 / "lock.json")["prompt"]


def packet(i):
    b = (PACK / slug(i) / "packet.txt").read_bytes()
    assert sha(b) == COHORT[i]["packet_sha256"], i
    return b.decode()


def schedule():
    ids = sorted(COHORT); random.Random(SEED).shuffle(ids)
    perms = list(itertools.permutations(PASSES))
    return [(m, i, p) for m_ix, m in enumerate(MODELS) for k, i in enumerate(ids) for p in perms[(k + 3 * m_ix) % 6]]


def lock_doc():
    return {"prompt_sha256": sha(PROMPT), "grade_prompt_sha256": sha(scorer.JUDGE_SYSTEM), "cohort_sha256": sha((HERE / "cohort.json").read_bytes()),
            "schedule_sha256": sha(json.dumps(schedule())), "code_sha256": sha(Path(__file__).read_bytes()),
            "prereg_sha256": sha((HERE.parent / "PREREGISTRATION_P1_HAIKU.md").read_bytes()),
            "transport_sha256": sha(Path(transport.__file__).read_bytes()), "models": MODELS, "reviews": len(schedule())}


def haiku(dest, system, prompt, effort, model=HAIKU):
    dest.mkdir(parents=True, exist_ok=True); transport.EMPTY_CWD.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_EFFORT")}
    cmd = ["claude", "-p", "--safe-mode", "--tools", "", "--model", model, "--output-format", "json",
           "--system-prompt", system, "--effort", effort]
    t = time.time()
    try: pr = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=420, cwd=transport.EMPTY_CWD, env=env)
    except subprocess.TimeoutExpired: return {"status": "TIMEOUT", "seconds": time.time() - t}
    (dest / "stdout.json").write_text(pr.stdout); (dest / "stderr.txt").write_text(pr.stderr)
    try: o = json.loads(pr.stdout)
    except ValueError: o = {}
    u = o.get("usage") or {}; used = list(o.get("modelUsage") or {})
    r = {"text": o.get("result") or "", "seconds": round(time.time() - t, 1), "stop": o.get("stop_reason"), "usage": u,
         "input_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
         "output_tokens": u.get("output_tokens"), "models": used}
    if o.get("stop_reason") == "refusal": st = "REFUSAL"
    elif pr.returncode or o.get("is_error"): st, r["reason"] = "PROVIDER_ERROR", (r["text"] or pr.stderr)[:400]
    elif used != [model]: st = "MODEL_IDENTITY_FAILURE"
    elif o.get("num_turns") != 1: st = "TOOL_CONTRACT_FAILURE"
    elif not r["text"].strip(): st = "EMPTY_COMPLETION"
    else: st = "DELIVERED"
    return {"status": st, **r}


def luna(dest, system, prompt, effort):
    r = transport.call_gpt_sol(dest, LUNA, system, prompt, effort=effort, max_output_tokens=8192)
    return {"status": r["status"], "reason": r.get("reason"), "text": r["text"], "seconds": r["elapsed_seconds"],
            "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"], "usage": r["usage_raw"]}


def call(model, dest, system, prompt, effort):
    return (luna if model == LUNA else haiku)(dest, system, prompt, effort)


def blocked(r):
    m = (str(r.get("reason") or "")).lower()
    return r["status"] == "BLOCKED" or (r["status"] == "PROVIDER_ERROR" and any(q in m for q in QUOTA))


TRANSIENT = {"TIMEOUT", "PROVIDER_ERROR", "TRANSPORT_FAILURE", "PROTOCOL_FAILURE", "FAILED", "UNCERTAIN", "REJECTED", "INVALID_RESPONSE", "EMPTY_COMPLETION"}


def review_one(m, i, p):
    """Final disposition in review.json. One retry on transport error; quota blocks stop the lane and cost no attempt."""
    cell = RUN / "reviews" / m / slug(i) / p
    if (cell / "review.json").exists(): return
    effort = "high" if p == "high" else "low"
    tries = sorted(cell.glob("try_*")) if cell.exists() else []
    spent = []
    for t in tries:
        if not (t / "outcome.json").exists(): spent.append({"status": "INTERRUPTED"})         # dispatched, outcome unknown
        elif not blocked(load(t / "outcome.json")): spent.append(load(t / "outcome.json"))
    while True:
        if spent and (spent[-1]["status"] not in TRANSIENT | {"INTERRUPTED"} or len(spent) == 2): r = spent[-1]; break
        d = cell / f"try_{len(tries) + 1}"; d.mkdir(parents=True); tries.append(d)
        try: r = call(m, d, PROMPT, packet(i), effort)
        except Exception as e: r = {"status": "PROVIDER_ERROR", "reason": repr(e)[:300]}
        save(d / "outcome.json", r)
        if blocked(r): raise RuntimeError(f"{m} blocked: {r.get('reason')}")
        spent.append(r)
    f, err = runner.parse_findings_json(r["text"]) if r["status"] == "DELIVERED" else (None, r["status"])
    ok = f is not None and len(f) <= 2
    save(cell / "review.json", {"status": "OK" if ok else (err or "TOO_MANY"), "findings": f if ok else None, "attempts": len(spent),
                                "input_tokens": sum(s.get("input_tokens") or 0 for s in spent), "output_tokens": sum(s.get("output_tokens") or 0 for s in spent)})
    print(m, i, p, "OK" if ok else err or "TOO_MANY", len(f or []), flush=True)


def need_approval():
    assert load(HERE / "lock.json") == json.loads(json.dumps(lock_doc())), "lock mismatch"
    assert (HERE / "APPROVED").exists(), "user has not approved launch"


def review():
    need_approval()
    def lane(m):
        rows = [(i, p) for mm, i, p in schedule() if mm == m]
        # Luna's signed-in route is serial. Haiku runs three at a time; the passes of one PR stay in order.
        by = [list(g) for _, g in itertools.groupby(rows, key=lambda x: x[0])]
        def pr(g):
            for i, p in g: review_one(m, i, p)
        with ThreadPoolExecutor(1 if m == LUNA else 3) as ex: list(ex.map(pr, by))
    with ThreadPoolExecutor(2) as ex:
        for m, f in [(m, ex.submit(lane, m)) for m in MODELS]:
            try: f.result()
            except Exception as e: print("LANE STOP", m, e, flush=True)


def cells(): return [(m, i, p) for m in MODELS for i in sorted(COHORT) for p in PASSES]
def rev(m, i, p): return RUN / "reviews" / m / slug(i) / p / "review.json"


def parse_pairs(text, refs, fs):
    pairs = scorer.parse_judge_matches(text)
    for field, n in (("ref_idx", len(refs)), ("finding_idx", len(fs))):
        ids = [v[field] for v in pairs]
        if len(set(ids)) != len(ids) or any(x < 0 or x >= n for x in ids): raise ValueError(field)
    return pairs


def grade():
    need_approval(); assert all(rev(*c).exists() for c in cells()), "reviews incomplete"
    def one(c):
        m, i, p = c; out = RUN / "grades" / sha(f"{SEED}/{m}/{i}/{p}")[:20] / "grade.json"       # opaque folder, no model or effort
        if out.exists(): return
        fs, refs = load(rev(*c))["findings"], COHORT[i]["reference_comments"]
        if not fs: return save(out, {"cell": c, "status": "NO_DELIVERY" if fs is None else "OK", "pairs": []})
        st, pairs = "UNRESOLVED", []
        for k in (1, 2):
            r = transport.call_deepseek_direct(out.parent / f"glm_{k}", "glm-5.3", scorer.JUDGE_SYSTEM, scorer.build_judge_prompt(i, refs, fs), effort="low")
            if r["status"] == "QUOTA_BLOCKED": raise RuntimeError("GLM quota")
            if r["status"] != "DELIVERED": continue
            try: pairs, st = parse_pairs(r["text"], refs, fs), "OK"
            except ValueError: pass
            break
        save(out, {"cell": c, "status": st, "pairs": pairs})
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, cells()))


def graded(c): return load(RUN / "grades" / sha(f"{SEED}/{c[0]}/{c[1]}/{c[2]}")[:20] / "grade.json")


def regrade():
    need_approval()
    sys.path.insert(0, str(HERE.parent / "grading_c7/own_runner")); import astra_own
    pool = sorted([c for c in cells() if load(rev(*c))["findings"]], key=lambda c: sha(f"{SEED}/regrade/{c}"))[:60]
    for c in pool:
        m, i, p = c; k = sha(f"{SEED}/{m}/{i}/{p}")[:20]; out = RUN / "regrades" / k / "grade.json"
        if out.exists(): continue
        fs, refs = load(rev(*c))["findings"], COHORT[i]["reference_comments"]
        raw = astra_own.provider.call(astra_own.ASTRA, [{"role": "system", "content": scorer.JUDGE_SYSTEM}, {"role": "user", "content": scorer.build_judge_prompt(i, refs, fs)}], 4096, out.parent / "astra")
        if raw.get("status") == "blocked": raise RuntimeError("Astra blocked")
        try: st, pairs = "OK", parse_pairs(raw.get("text") or "", refs, fs)
        except ValueError: st, pairs = "UNRESOLVED", []
        save(out, {"cell": c, "status": st, "pairs": pairs})


def boot(d, n=10000):
    """d: {pr: value}. Repository-clustered bootstrap and repository sign-flip p-value."""
    cl = {}
    for i, v in d.items(): cl.setdefault(COHORT[i]["repo"], []).append(v)
    names, rng, N = sorted(cl), random.Random(SEED), len(d)
    est = sum(d.values()) / N; bs = []
    for _ in range(n):
        x = rng.choices(names, k=len(names)); bs.append(sum(sum(cl[k]) for k in x) / sum(len(cl[k]) for k in x))
    bs.sort(); sums = [sum(v) for v in cl.values()]
    hits = sum(abs(sum(s if rng.random() < .5 else -s for s in sums)) >= abs(sum(sums)) - 1e-12 for _ in range(n))
    return {"estimate": est, "ci95": [bs[249], bs[9749]], "p": (hits + 1) / (n + 1), "prs": N, "repos": len(names)}


def rule(b, holm_ok):
    lo, hi = b["ci95"]
    if lo > 0 and holm_ok: return "replicated" if b["estimate"] >= .05 else "smaller gain"
    if hi < 0: return "reversed"
    if -.05 < lo <= 0 <= hi < .05: return "no meaningful gain"
    return "inconclusive"


def analyze(write=True):
    G = {c: graded(c) for c in cells()}
    R = {c: load(rev(*c)) for c in cells()}
    def recall(c, refset=None):
        refs = COHORT[c[1]]["reference_comments"]; den = [k for k, r in enumerate(refs) if r["label"] == 1]
        return len({v["ref_idx"] for v in G[c]["pairs"]} & set(den)) / len(den)
    diff = lambda m, a, b, drop=False: {i: recall((m, i, a)) - recall((m, i, b)) for i in COHORT
                                        if not drop or "UNRESOLVED" not in (G[(m, i, a)]["status"], G[(m, i, b)]["status"])}
    h = {m: diff(m, "high", "low1") for m in MODELS}
    H = {"H1_luna": boot(h[LUNA]), "H2_haiku": boot(h[HAIKU])}
    ps = sorted(H, key=lambda k: H[k]["p"]); ok1 = H[ps[0]]["p"] <= .025; ok2 = ok1 and H[ps[1]]["p"] <= .05
    for k, ok in zip(ps, (ok1, ok2)): H[k]["holm_significant"], H[k]["verdict"] = ok, rule(H[k], ok)
    h3 = boot({i: h[LUNA][i] - h[HAIKU][i] for i in COHORT}); h3["differs"] = h3["ci95"][0] > 0 or h3["ci95"][1] < 0
    out = {**H, "H3_difference": h3, "noise_low2_minus_low1": {m: boot(diff(m, "low2", "low1")) for m in MODELS},
           "sensitivity_drop_unresolved": {m: boot(diff(m, "high", "low1", True)) for m in MODELS}, "arms": {}}
    for m in MODELS:
        arms = {p: [p] for p in PASSES} | {"two_low (up to four comments)": ["low1", "low2"]}
        for a, ps_ in arms.items():
            hits = [len({v["ref_idx"] for p in ps_ for v in G[(m, i, p)]["pairs"] if COHORT[i]["reference_comments"][v["ref_idx"]]["label"] == 1}) for i in COHORT]
            cost = sum((R[(m, i, p)]["input_tokens"] * RATES[m][0] + R[(m, i, p)]["output_tokens"] * RATES[m][1]) / 1e6 * (5 if m == HAIKU and R[(m, i, p)]["input_tokens"] > 100_000 else 1) for i in COHORT for p in ps_)
            out["arms"][f"{m} {a}"] = {"matches": sum(hits), "usd": round(cost, 4), "usd_per_match": cost / sum(hits) if sum(hits) else None,
                "comments_per_pr": sum(len(R[(m, i, p)]["findings"] or []) for i in COHORT for p in ps_) / len(COHORT),
                "mean_recall": sum(h_ / sum(r["label"] == 1 for r in COHORT[i]["reference_comments"]) for i, h_ in zip(COHORT, hits)) / len(COHORT),
                "statuses": {s: sum(R[(m, i, p)]["status"] == s for i in COHORT for p in ps_) for s in {R[(m, i, p)]["status"] for i in COHORT for p in ps_}}}
    rg = [load(p) for p in sorted((RUN / "regrades").glob("*/grade.json"))]
    if rg:
        pos = lambda g: {(v["ref_idx"], v["finding_idx"]) for v in g["pairs"] if COHORT[g["cell"][1]]["reference_comments"][v["ref_idx"]]["label"] == 1}
        out["astra_agreement"] = {"reviews": len(rg), "identical_matches": sum(pos(g) == pos(G[tuple(g["cell"])]) for g in rg)}
    if write: save(HERE / "RESULTS.json", out)
    return out


def smoke():
    old = load(TOP2 / "lock.json")["prs"][0]; text = (TOP2 / "packets" / slug(old) / "packet.txt").read_text()
    for e in ("low", "high"):
        r = haiku(HERE / "smoke" / e, PROMPT, text, e); est = (len(PROMPT) + len(text)) / 3.2
        f, err = runner.parse_findings_json(r["text"])
        print(e, r["status"], "input", r["input_tokens"], "packet chars", len(text), "->~", int(est), "out", r["output_tokens"], "findings", None if f is None else len(f), r["seconds"], "s")


def synthetic():
    """Pipeline test on made-up reviews and grades; touches no model and no real run folder."""
    global RUN
    import tempfile
    RUN = Path(tempfile.mkdtemp()); rng = random.Random(1)
    for c in cells():
        m, i, p = c; k = rng.randint(0, 2); refs = COHORT[i]["reference_comments"]
        save(rev(*c), {"status": "OK", "findings": [{"path": "x", "comment": "y"}] * k, "attempts": 1, "input_tokens": 9000, "output_tokens": 500})
        prob = .5 if p == "high" and m == LUNA else .1
        pairs = [{"ref_idx": r, "finding_idx": f} for f, r in enumerate(rng.sample(range(len(refs)), min(k, len(refs)))) if rng.random() < prob]
        save(RUN / "grades" / sha(f"{SEED}/{m}/{i}/{p}")[:20] / "grade.json", {"cell": c, "status": "OK", "pairs": pairs})
    o = analyze(write=False); print(json.dumps({k: o[k] for k in ("H1_luna", "H2_haiku", "H3_difference")}, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "lock":
        assert not (HERE / "lock.json").exists(); save(HERE / "lock.json", lock_doc()); print(sha((HERE / "lock.json").read_bytes()))
    elif cmd == "show": print(json.dumps(lock_doc(), indent=1))
    else: {"smoke": smoke, "review": review, "grade": grade, "regrade": regrade, "analyze": analyze, "synthetic": synthetic}[cmd]()

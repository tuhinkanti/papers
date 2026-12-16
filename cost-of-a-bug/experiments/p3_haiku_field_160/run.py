"""Claude Haiku 5.5 replay of the 160 historical PRs. See PROTOCOL.md. Usage: run.py lock|review|judge|analyze"""
import hashlib, itertools, json, os, random, re, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
sys.path.insert(0, str(BENCH.parent))
from tracecr_bench import runner, transport  # noqa: E402

META = BENCH / "runs/tier2_metabase"
PHOTOS = BENCH.parent.parent / "ChatGPT/photos"
OF = PHOTOS / "TraceCR-production/openfeature"
HAIKU, GLM, SONNET = "claude-haiku-5-5", "glm-5.3", "claude-sonnet-5-5"
ARMS = ["low1", "high", "low2"]
QUOTA = ("quota", "usage limit", "rate limit", "hit your limit", "resets", "exhausted", "not logged in", "/login", "429", "401", "403")
load = lambda p: json.loads(Path(p).read_text())
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(x, indent=1) + "\n")
    os.replace(t, p)


PLAN = load(META / "plan.json")
PROMPT = PLAN["review_prompt"]


def cohort():
    rows = []
    for r in load(META / "intake.json"):
        d = META / str(r["number"])
        rows.append({"stream": "metabase", "pr": str(r["number"]), "opener": r["opener_type"],
                     "packet": str(d / "packet.txt"), "sha": load(d / "packet.json")["sha256"]})
    man = load(OF / "november-audit/replay/packet_manifest.json")["rows"]
    for pr, r in man.items():
        if r["status"] == "ready":
            rows.append({"stream": "openfeature", "pr": pr,
                         "packet": str(OF / "november-audit/replay" / r["packet"]), "sha": r["sha256"]})
    rows.sort(key=lambda r: sha("haiku-field-v1/" + r["stream"] + r["pr"]))
    assert Counter(r["stream"] for r in rows) == {"metabase": 80, "openfeature": 80}
    return rows


def name(r):
    return HERE / "run" / r["stream"] / r["pr"].replace("/", "__").replace("#", "__")


def packet(r):
    b = Path(r["packet"]).read_bytes()
    assert sha(b) == r["sha"], r["pr"]
    return b.decode()


def cli(dest, model, system, prompt, effort):
    dest.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_EFFORT")}
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"  # no side calls to other models
    cmd = ["claude", "-p", "--safe-mode", "--no-session-persistence", "--tools", "", "--model", model, "--output-format", "json", "--system-prompt", system, "--effort", effort]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=420, cwd=transport.EMPTY_CWD, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT"}
    (dest / "stdout.json").write_text(p.stdout)
    (dest / "stderr.txt").write_text(p.stderr)
    try:
        o = json.loads(p.stdout)
    except ValueError:
        o = {}
    u = o.get("usage") or {}
    r = {"text": o.get("result") or "", "seconds": round(time.time() - t0, 1), "models": list(o.get("modelUsage") or {}),
         "input_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
         "output_tokens": u.get("output_tokens") or 0, "reported_usd": o.get("total_cost_usd") or 0}
    if p.returncode or o.get("is_error"):
        r["status"], r["reason"] = "PROVIDER_ERROR", (r["text"] or p.stderr)[:400]
    elif o.get("stop_reason") == "refusal":
        r["status"] = "REFUSAL"
    elif r["models"] != [model]:
        r["status"] = "MODEL_IDENTITY_FAILURE"
    elif o.get("num_turns") != 1:
        r["status"] = "TOOL_CONTRACT_FAILURE"
    else:
        r["status"] = "DELIVERED" if r["text"].strip() else "EMPTY_COMPLETION"
    return r


def blocked(r):
    return r["status"] in ("QUOTA_BLOCKED", "BLOCKED") or (
        r["status"] == "PROVIDER_ERROR" and any(q in str(r.get("reason") or r.get("error") or "").lower() for q in QUOTA))


def attempts(folder, call, usable):
    """At most two charged attempts. Quota blocks stop the run and are not charged or counted."""
    n, spent = 0, []
    for f in sorted(folder.glob("try_*/outcome.json")):
        r = load(f)
        if not blocked(r):
            spent.append(r)
    n = len(list(folder.glob("try_*")))
    while not spent or (not usable(spent[-1]) and len(spent) < 2):
        n += 1
        d = folder / f"try_{n}"
        d.mkdir(parents=True)
        r = call(d)
        save(d / "outcome.json", r)
        if blocked(r):
            raise RuntimeError(f"blocked: {r.get('reason') or r.get('error')}")
        spent.append(r)
    return spent


def findings(text):
    f, err = runner.parse_findings_json(text)
    return f if not err and f is not None and len(f) <= 2 else None


def review(job):
    i, r = job
    txt = packet(r)
    for arm in list(itertools.permutations(ARMS))[i % 6]:
        out = name(r) / "reviews" / f"{arm}.json"
        if out.exists():
            continue
        spent = attempts(name(r) / "reviews" / arm, lambda d: cli(d, HAIKU, PROMPT, txt, "high" if arm == "high" else "low"),
                         lambda x: x["status"] not in ("TIMEOUT", "PROVIDER_ERROR", "EMPTY_COMPLETION"))
        last = spent[-1]
        f = findings(last["text"]) if last["status"] == "DELIVERED" else None
        ti, to = (sum(s.get(k) or 0 for s in spent) for k in ("input_tokens", "output_tokens"))
        save(out, {"status": last["status"] if f is not None or last["status"] != "DELIVERED" else "INVALID_JSON_OR_CAP",
                   "findings": f, "attempts": len(spent), "in": ti, "out": to,
                   "usd": (ti * .1 + to * .5) / 1e6, "reported_usd": sum(s.get("reported_usd") or 0 for s in spent)})
        print(r["stream"], r["pr"], arm, last["status"], None if f is None else len(f), flush=True)


def luna(r):
    """Existing Luna outputs and prices, read only."""
    out = {}
    for arm in ARMS:
        if r["stream"] == "metabase":
            d = META / r["pr"] / arm
            x = load(d / "result.json")
            f = findings(x["text"]) if x["status"] == "DELIVERED" else None
            t = sorted(d.glob("siwc_receipt/attempt_*/terminal.json"))
            u = load(t[0])["usage"] if len(t) == 1 else None
        else:
            g = list((OF / "field-ledger/cells").glob(f"november-2026-wave-*/{r['pr'].replace('/', '__').replace('#', '__')}/{arm}/record.json"))
            assert len(g) == 1, (r["pr"], arm, len(g))
            x = load(g[0])
            f, u = x["findings"], x["raw_usage"]
        c = None
        if u:
            det = u["input_tokens_details"]
            w = det.get("cache_write_tokens_details") or {}
            s, l, k = w.get("ttl_30m_tokens", 0), w.get("ttl_12h_tokens", 0), det["cached_tokens"]
            c = ((u["input_tokens"] - s - l - k) * .1 + k * .01 + s * .125 + l * .25 + u["output_tokens"] * .5) / 1e6
        out[arm] = {"findings": f, "usd": (u["input_tokens"] * .1 + u["output_tokens"] * .5) / 1e6 if u else None, "reported_usd": c}
    return out


def pooled(r):
    items, where = {}, {}
    for model, arms in (("luna", luna(r)), ("haiku", {a: load(name(r) / "reviews" / f"{a}.json") for a in ARMS})):
        for a, x in arms.items():
            keys = []
            for f in x["findings"] or []:
                k = "c" + sha(r["pr"] + json.dumps(f, sort_keys=True))[:16]
                items[k] = f
                keys.append(k)
            where[model, a] = keys
    return items, where


def panel(text, ids):
    """Parse a judge reply. None when unusable. Quote checks happen in scoring."""
    try:
        raw = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()))["items"]
        got = {v["id"]: v for v in raw}
        if set(got) != ids or len(raw) != len(ids):
            return None
        for v in got.values():
            if v["verdict"] not in ("supported", "insufficient", "suggestion", "contradicted"):
                return None
            v["same"] = [s for s in (v.get("same") or []) if s in ids]
        return got
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def judge_system(stream):
    s = PLAN["judge_prompt"]
    assert "pinned Metabase diff" in s
    return s if stream == "metabase" else s.replace("pinned Metabase diff", "pinned OpenFeature diff")


def judge(job):
    r, model = job
    items, _ = pooled(r)
    if not items:
        return
    prompt = json.dumps(dict(sorted(items.items()))) + "\n\nPinned diff\n" + packet(r)
    sysm = judge_system(r["stream"])
    if model == GLM:
        call = lambda d: transport.call_deepseek_direct(d, GLM, sysm, prompt, effort="low", max_output_tokens=16384)
    else:
        call = lambda d: cli(d, SONNET, sysm, prompt, "low")
    s = attempts(name(r) / "judges" / model, call, lambda x: x["status"] == "DELIVERED" and panel(x["text"], set(items)) is not None)
    print(r["stream"], r["pr"], model, s[-1]["status"], panel(s[-1].get("text") or "", set(items)) is not None, flush=True)


def quotes(txt):
    return [l[1:].strip() for l in txt.splitlines() if l.startswith((" ", "+")) and not l.startswith("+++")]


def ok(v, src):
    q = str(v.get("quote") or "").strip()
    return v["verdict"] == "supported" and bool(q) and any(q in l for l in src)


def score(r, rule):
    """(bugs per (model, arm), serious bugs) or None when unresolved."""
    items, where = pooled(r)
    ids = set(items)
    zero = {k: 0 for k in where} | {(m, "two_low"): 0 for m in ("luna", "haiku")}
    if not ids:
        return zero, dict(zero)
    js = []
    for m in (GLM, SONNET):
        outs = [load(p) for p in sorted((name(r) / "judges" / m).glob("try_*/outcome.json"))]
        outs = [x for x in outs if not blocked(x)]
        js.append(panel(outs[-1].get("text") or "", ids) if outs and outs[-1]["status"] == "DELIVERED" else None)
    use = {"primary": js, "strict": js, "glm_only": js[:1], "sonnet_only": js[1:]}[rule]
    if None in use:
        return None
    src = quotes(packet(r))
    if rule == "strict":
        for p in use:
            for k, v in p.items():
                if v["verdict"] == "supported":
                    g = set(v["same"])
                    if not ok(v, src) or k not in g or v.get("priority") not in ("P0", "P1", "P2", "P3") or \
                            any(set(p[x]["same"]) != g or p[x]["verdict"] != "supported" for x in g):
                        return None
    good = {k for k in ids if all(ok(p[k], src) for p in use)}
    if rule == "strict" and any(set(use[0][k]["same"]) != set(use[1][k]["same"]) for k in good):
        return None
    root = {k: k for k in good}

    def find(x):
        while root[x] != x:
            x = root[x]
        return x
    for p in use:
        for k in good:
            for s in p[k]["same"]:
                if s in good:
                    root[find(k)] = find(s)
    ser = {k for k in good if all(p[k].get("priority") in ("P0", "P1") for p in use)}
    w = dict(where)
    for m in ("luna", "haiku"):
        w[m, "two_low"] = where[m, "low1"] + where[m, "low2"]
    return ({c: len({find(k) for k in ks if k in good}) for c, ks in w.items()},
            {c: len({find(k) for k in ks if k in ser}) for c, ks in w.items()})


def boot(rows, f, n=10000):
    rng = random.Random(20261215)
    v = []
    for _ in range(n):
        x = f(rng.choices(rows, k=len(rows)))
        if x is not None:
            v.append(x)
    v.sort()
    return [v[int(.025 * len(v))], v[int(.975 * len(v)) - 1]] if v else None


def analyze():
    rows, res = cohort(), {}
    base = {}
    for r in rows:
        h = {a: load(name(r) / "reviews" / f"{a}.json") for a in ARMS}
        base[r["stream"], r["pr"]] = {"luna": luna(r), "haiku": h}
    for rule in ("primary", "strict", "glm_only", "sonnet_only"):
        for stream in ("openfeature", "metabase", "both"):
            data, unresolved = [], 0
            for r in rows:
                if stream not in (r["stream"], "both"):
                    continue
                s = score(r, rule)
                if s is None:
                    unresolved += 1
                    continue
                b = base[r["stream"], r["pr"]]
                rec = {}
                for m in ("luna", "haiku"):
                    for a in ARMS + ["two_low"]:
                        src = ["low1", "low2"] if a == "two_low" else [a]
                        rec[m, a] = (sum(b[m][x]["usd"] for x in src), s[0][m, a], s[1][m, a],
                                     sum(b[m][x]["reported_usd"] for x in src))
                data.append(rec)
            o = {"prs": len(data), "unresolved": unresolved}
            for m in ("luna", "haiku"):
                for a in ARMS + ["two_low"]:
                    usd, bugs, ser, rep = (sum(d[m, a][i] for d in data) for i in range(4))
                    o[f"{m}_{a}"] = {"usd": round(usd, 5), "bugs": bugs, "P0_P1": ser, "usd_per_bug": round(usd / bugs, 5) if bugs else None,
                                     "cache_or_cli_usd": round(rep, 5), "cache_or_cli_usd_per_bug": round(rep / bugs, 5) if bugs else None}
            if rule == "primary":
                def ratio(a, b):
                    def f(ds):
                        (ua, na), (ub, nb) = ((sum(d[c][0] for d in ds), sum(d[c][1] for d in ds)) for c in (a, b))
                        return (ua / na) / (ub / nb) if na and nb else None
                    return f
                def diff(a, b):
                    return lambda ds: sum(d[a][1] - d[b][1] for d in ds) / len(ds)
                c = {}
                for lab, a, b in (("haiku_high_vs_low1", ("haiku", "high"), ("haiku", "low1")), ("haiku_two_low_vs_low1", ("haiku", "two_low"), ("haiku", "low1")),
                                  ("haiku_high_vs_low2", ("haiku", "high"), ("haiku", "low2")), ("haiku_low1_vs_luna_low1", ("haiku", "low1"), ("luna", "low1")),
                                  ("luna_high_vs_low1", ("luna", "high"), ("luna", "low1"))):
                    c[lab] = {"cost_per_bug_ratio": ratio(a, b)(data), "ratio_ci95": boot(data, ratio(a, b)),
                              "bugs_per_pr_diff": diff(a, b)(data), "diff_ci95": boot(data, diff(a, b))}
                o["contrasts"] = c
            res[f"{rule}/{stream}"] = o
    st = Counter()
    silent = Counter()
    for (s, pr), b in base.items():
        for m in ("luna", "haiku"):
            silent[f"{s}/{m}"] += all(not b[m][a]["findings"] for a in ARMS)
        for a in ARMS:
            st[f"{s}/{a}/{b['haiku'][a]['status']}"] += 1
            st[f"{s}/{a}/comments"] += len(b["haiku"][a]["findings"] or [])
            st[f"{s}/{a}/retried"] += b["haiku"][a]["attempts"] > 1
    res["haiku_delivery"], res["silent_all_three_passes"] = dict(st), dict(silent)
    save(HERE / "RESULTS.json", res)
    print(json.dumps(res, indent=1))


def lanes(fn, jobs, n):
    bad = []

    def go(j):
        if bad:
            return
        try:
            fn(j)
        except RuntimeError as e:
            bad.append(str(e))
            print("STOP", e, flush=True)
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(go, jobs))
    if bad:
        raise SystemExit(1)


def main():
    rows = cohort()
    lock = {"protocol": sha((HERE / "PROTOCOL.md").read_bytes()), "code": sha(Path(__file__).read_bytes()),
            "prompt": sha(PROMPT), "judge_prompt": sha(PLAN["judge_prompt"]), "cohort": sha(json.dumps([[r["stream"], r["pr"], r["sha"]] for r in rows]))}
    lp = HERE / "lock.json"
    mode = sys.argv[1]
    if mode == "lock":
        assert not lp.exists()
        for r in rows:
            packet(r), luna(r)
        save(lp, lock | {"locked_at": transport.utc_now()})
        return print(load(lp))
    assert {k: v for k, v in load(lp).items() if k != "locked_at"} == lock, "lock mismatch"
    if mode == "review":
        lanes(review, list(enumerate(rows)), 6)
    elif mode == "judge":
        lanes(judge, [(r, m) for r in rows for m in (GLM, SONNET)], 6)
    elif mode == "analyze":
        analyze()


if __name__ == "__main__":
    main()

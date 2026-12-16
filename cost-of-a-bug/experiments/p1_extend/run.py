"""Paper 1 extension (PREREGISTRATION_P1_EXTEND.md). Commands, in order:

  build      silent user-opened field cohort -> silent.json
  probe      agy preamble size (no packet), for the cost estimate
  lock       hash prereg, code, cohorts, prompts -> lock.json (refuses to overwrite)
  hydrogen   225 Hydrogen reviews via agy                    (needs lock.json AND APPROVED; resumable)
  grade      GLM grades Hydrogen reviews; Astra re-grades 15
  severity   Astra + GLM rate the 493 label-1 references; Opus adjudicates serious/not disagreements
  audit      Astra + GLM audit the 56 silent PRs; Opus confirms per PR
  analyze    one analysis -> RESULTS.json
"""
import hashlib, importlib.util, json, os, random, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE / "run"
spec = importlib.util.spec_from_file_location("ph", HERE.parent / "p1_haiku/run.py"); ph = importlib.util.module_from_spec(spec); spec.loader.exec_module(ph)
from tracecr_bench import runner, scorer, transport                         # noqa: E402  (path set by ph)
sha, load, save, slug, COHORT = ph.sha, ph.load, ph.save, ph.slug, ph.COHORT
HYD = "gemini-4-hydrogen"; PASSES = ph.PASSES; SEED = ph.SEED
OPUS = "claude-opus-5-5-medium"
ASTRA = "gpt-6.3-astra"                                                     # user: "use astra 6.3"
OF = Path.home() / "Documents/ChatGPT/photos/TraceCR-production/openfeature"
MB = HERE.parents[3] / "tracecr_bench/runs/tier2_metabase"
ENV = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY")}
SCALE = ("P0 = data loss, security hole, crash or outage on a common path. P1 = wrong behaviour a user or caller will hit in normal use. "
         "P2 = wrong behaviour only in an edge case, or a minor functional issue. P3 = no functional impact (readability, naming, style, docs, log wording).")
SEV_SYSTEM = ("You rate the severity of known code-review findings on a pull request. For each numbered finding, judge the real-world impact of the "
              "problem it describes in this diff, on this scale. " + SCALE + " Rate the problem, not the quality of the wording. Return only JSON: "
              '[{"ref": <number>, "severity": "P0|P1|P2|P3", "reason": "<one sentence>"}], one entry per finding.')
AUDIT_SYSTEM = ("You audit a pull request diff for defects it introduces. List only concrete defects: a specific input or state that makes the changed "
                "code behave wrongly. No style, naming, docs, tests-only or speculative concerns. If you find none, return an empty list. Severity scale: "
                + SCALE + ' Return only JSON: {"defects": [{"path": "...", "lines": "...", "failure": "<input/state -> wrong result>", "severity": "P0|P1|P2|P3"}]}.')
VERIFY = ("Another reviewer proposed the defects below in this pull request diff. For each, decide whether the diff really introduces it: confirm only "
          "if you can state a concrete input or state that makes the changed code behave wrongly; reject anything speculative, stylistic, or already "
          "handled in the shown code. Severity scale: " + SCALE +
          ' Return only JSON: [{"candidate": <number>, "confirmed": true|false, "severity": "P0|P1|P2|P3", "reason": "<one sentence>"}], one entry per candidate.')


def js(text):
    """First JSON value in a reply (tolerates fences and prose)."""
    t = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    for i, ch in enumerate(t):
        if ch in "[{":
            try: return json.JSONDecoder().raw_decode(t[i:])[0]
            except ValueError: continue
    raise ValueError("no json")


# ---------------- transports ----------------
def agy(model, text, dest, timeout=900):
    dest.mkdir(parents=True, exist_ok=True); t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="p1x-agy-") as cwd:
        try: p = subprocess.run(["agy", "-p", text, "--model", model, "--sandbox", "--disable-slash-commands", "--output-format", "stream-json",
                                 "--print-timeout", f"{timeout - 30}s"], capture_output=True, text=True, cwd=cwd, env=ENV, timeout=timeout)
        except subprocess.TimeoutExpired: return {"status": "TIMEOUT", "seconds": round(time.time() - t0, 1)}
    (dest / "stdout.jsonl").write_text(p.stdout); (dest / "stderr.txt").write_text(p.stderr[-20000:])
    ev = []
    for l in p.stdout.splitlines():
        try: ev.append(json.loads(l))
        except ValueError: pass
    init = next((e.get("init") for e in ev if e.get("event") == "init"), {}) or {}
    res = next((e.get("result") for e in reversed(ev) if e.get("event") == "result"), {}) or {}
    steps = sorted({str(e.get("step_update", {}).get("step_type", "")) for e in ev if e.get("event") == "step_update"})
    u = res.get("usage") or {}
    r = {"text": res.get("response") or "", "seconds": round(time.time() - t0, 1), "model": init.get("model"), "turns": res.get("num_turns"),
         "steps": steps, "input_tokens": (u.get("input_tokens") or 0) + (u.get("cache_read_tokens") or 0),
         "output_tokens": (u.get("output_tokens") or 0) + (u.get("thinking_tokens") or 0), "usage": u}
    blob = (p.stderr + json.dumps({k: v for k, v in res.items() if k != "response"})).lower()     # never scan the model's own reply
    if any(q in blob for q in ("resource_exhausted", "quota", "rate limit", " 429")): st = "BLOCKED"
    elif res.get("status") != "SUCCESS": st, r["reason"] = "PROVIDER_ERROR", (p.stderr or json.dumps(res))[-400:]
    elif init.get("model") != model: st = "MODEL_IDENTITY_FAILURE"
    elif res.get("num_turns") != 1 or not set(steps) <= {"user_input", "agent_response", "thought", "planner_response", ""}: st = "TOOL_CONTRACT_FAILURE"
    elif not r["text"].strip(): st = "EMPTY_COMPLETION"
    else: st = "DELIVERED"
    return {"status": st, **r}


def quota_ok(floor=5, bucket="Gemini Models"):
    out = subprocess.run(["agy", "usage"], capture_output=True, text=True, env=ENV, timeout=120).stdout
    rows = [l.split("\t") for l in out.splitlines() if l.startswith(bucket)]
    left = [int(r[2].rstrip("%")) for r in rows if len(r) > 2 and r[2].rstrip("%").isdigit()]
    return bool(left) and min(left) > floor, out


def glm(dest, system, prompt, effort, max_out=8192):
    for k in (1, 2):
        r = transport.call_deepseek_direct(dest / f"try_{k}", "glm-5.3", system, prompt, effort=effort, max_output_tokens=max_out)
        if r["status"] == "QUOTA_BLOCKED": raise RuntimeError("GLM quota")
        if r["status"] == "DELIVERED": return r["text"]
    return None


_astra = None
def astra(dest, system, prompt):
    global _astra
    if _astra is None:
        sys.path.insert(0, str(HERE.parent / "grading_c7/own_runner")); import astra_own, astra_transport; _astra = astra_own
        astra_transport.SHELL[ASTRA] = "luna"; astra_own.provider.MODELS = tuple(astra_own.provider.MODELS) + (ASTRA,)
    for k in (1, 2):
        raw = _astra.provider.call(ASTRA, [{"role": "system", "content": system}, {"role": "user", "content": prompt}], 8192, dest / f"try_{k}")
        if raw.get("status") == "blocked": raise RuntimeError("Astra blocked")
        if raw.get("text"): return raw["text"]
    return None


def rated(dest, fn, check):
    """Run fn() -> text, parse with check(js(text)); one re-ask on unparseable output. Cached in dest/result.json."""
    out = dest / "result.json"
    if out.exists(): return load(out)
    res = {"status": "UNRESOLVED", "value": None}
    for k in (1, 2):
        text = fn(dest / f"ask_{k}")
        if text is None: continue
        try: res = {"status": "OK", "value": check(js(text))}; break
        except (ValueError, KeyError, TypeError, AssertionError): pass
    save(out, res); return res


# ---------------- cohorts ----------------
def build():
    rows = []
    nov, cov = OF / "november-audit", {r["id"]: r for r in load(OF / "november-audit/coverage.json")}
    for w in load(nov / "replay/assignment.json")["waves"]:
        for pr, rec in load((nov / "replay" / w["plan"]).parent / "audit/organizer.json")["roster"].items():
            if cov[pr]["opener"] == "User" and sum(len(r["items"]) for r in rec.values()) == 0:
                repo, n = pr.split("/")[1].split("#")
                rows.append({"id": pr, "stream": "openfeature_november", "packet": str(nov / f"replay/packets/{repo}-{n}.txt")})
    led = {r["id"]: r for r in load(OF / "prospective/ledger.json")}
    for pr, rec in load(OF / "prospective-panel/reviews.json")["prs"].items():
        cells = [c for m in rec["models"].values() for c in m.values()]
        if led[pr]["author_type"] == "User" and len(cells) == 6 and all(c.get("status") == "DELIVERED" for c in cells) and not sum(c["findings_count"] for c in cells):
            repo, n = pr.split("/")[1].split("#")
            rows.append({"id": pr, "stream": "openfeature_prospective", "packet": str(OF / f"prospective/review-queue/batches/{repo}-{n}/input/packets/{repo}-{n}.txt")})
    for r in load(MB / "intake.json"):
        d = MB / str(r["number"])
        if r["opener_type"] == "User" and (d / "reviews.json").exists():
            rv = load(d / "reviews.json")
            if set(rv) == set(PASSES) and not sum(len(v) for v in rv.values()):
                rows.append({"id": f"metabase/metabase#{r['number']}", "stream": "metabase", "packet": str(d / "packet.txt")})
    for r in rows: r["packet_sha256"] = sha(Path(r["packet"]).read_bytes())
    save(HERE / "silent.json", {"prs": rows}); print(len(rows), {s: sum(r["stream"] == s for r in rows) for s in {r["stream"] for r in rows}})


SILENT = {r["id"]: r for r in load(HERE / "silent.json")["prs"]} if (HERE / "silent.json").exists() else {}
def spacket(i):
    b = Path(SILENT[i]["packet"]).read_bytes(); assert sha(b) == SILENT[i]["packet_sha256"], i; return b.decode()


def clip(i, limit=120_000):
    """Packet clipped to limit chars, keeping the referenced files' diff sections first."""
    t = ph.packet(i)
    if len(t) <= limit: return t
    head, *secs = re.split(r"(?=^diff --git )", t, flags=re.M)
    paths = {r["path"] for r in COHORT[i]["reference_comments"] if r["label"] == 1}
    secs.sort(key=lambda s: not any(p in s.split("\n", 1)[0] for p in paths))
    out = head
    for s in secs:
        if len(out) + len(s) > limit: out += "\n[... remaining diff clipped ...]\n"; break
        out += s
    return out


def schedule():
    ids = sorted(COHORT); random.Random(SEED).shuffle(ids); perms = __import__("itertools").permutations
    pm = list(perms(PASSES)); return [(i, p) for k, i in enumerate(ids) for p in pm[(k + 6) % 6]]


def lock_doc():
    return {"prereg_sha256": sha((HERE.parent / "PREREGISTRATION_P1_EXTEND.md").read_bytes()), "code_sha256": sha(Path(__file__).read_bytes()),
            "p1h_lock_sha256": sha((HERE.parent / "p1_haiku/lock.json").read_bytes()), "silent_sha256": sha((HERE / "silent.json").read_bytes()),
            "prompts_sha256": sha(json.dumps([ph.PROMPT, SEV_SYSTEM, AUDIT_SYSTEM, VERIFY, scorer.JUDGE_SYSTEM])),
            "schedule_sha256": sha(json.dumps(schedule())), "probe": load(HERE / "probe.json") if (HERE / "probe.json").exists() else None}


def need_approval():
    assert load(HERE / "lock.json") == json.loads(json.dumps(lock_doc())), "lock mismatch"
    assert (HERE / "APPROVED").exists(), "user has not approved launch"


# ---------------- A: Hydrogen ----------------
def probe():
    r = [agy(f"{HYD}-{e}", 'Reply with {"findings":[]} and nothing else.', RUN / "probe" / f"{e}_{k}", 300) for e in ("low", "high") for k in (1, 2)]
    ins = sorted(x["input_tokens"] for x in r if x["status"] == "DELIVERED"); save(HERE / "probe.json", {"input_tokens": ins, "median": ins[len(ins) // 2]})
    print(load(HERE / "probe.json"))


def hrev(i, p): return RUN / "reviews" / slug(i) / p / "review.json"


def hydrogen():
    need_approval(); n = 0
    for i, p in schedule():
        cell = hrev(i, p).parent
        if hrev(i, p).exists(): continue
        if n % 5 == 0:
            ok, out = quota_ok()
            if not ok: print("QUOTA FLOOR, stopping\n" + out, flush=True); return
        n += 1
        spent = [load(t / "outcome.json") for t in sorted(cell.glob("try_*")) if (t / "outcome.json").exists() and load(t / "outcome.json")["status"] != "BLOCKED"]
        while not spent or (spent[-1]["status"] in ph.TRANSIENT and len(spent) < 2):
            d = cell / f"try_{len(list(cell.glob('try_*'))) + 1}"
            r = agy(f"{HYD}-{'high' if p == 'high' else 'low'}", ph.PROMPT + "\n\n----- REVIEW REQUEST -----\n" + ph.packet(i) +
                    "\n\nDo not use any tools or files. Answer from the text above only, returning only the required JSON object.", d)
            save(d / "outcome.json", {k: v for k, v in r.items() if k != "text"} | {"text": r.get("text", "")})
            if r["status"] == "BLOCKED": print("BLOCKED", i, p, flush=True); return
            spent.append(r)
        r = spent[-1]
        f, err = runner.parse_findings_json(r["text"]) if r["status"] == "DELIVERED" else (None, r["status"])
        ok = f is not None and len(f) <= 2
        save(hrev(i, p), {"status": "OK" if ok else (err or "TOO_MANY"), "findings": f if ok else None, "attempts": len(spent),
                          "input_tokens": sum(s.get("input_tokens") or 0 for s in spent), "output_tokens": sum(s.get("output_tokens") or 0 for s in spent)})
        print(i, p, "OK" if ok else err or "TOO_MANY", len(f or []), r.get("seconds"), flush=True)


def gkey(i, p): return RUN / "grades" / sha(f"{SEED}/{HYD}/{i}/{p}")[:20] / "grade.json"


def grade():
    need_approval(); cells = schedule(); assert all(hrev(*c).exists() for c in cells), "reviews incomplete"
    def one(c):
        i, p = c; out = gkey(i, p)
        if out.exists(): return
        fs, refs = load(hrev(i, p))["findings"], COHORT[i]["reference_comments"]
        if not fs: return save(out, {"cell": [HYD, i, p], "status": "NO_DELIVERY" if fs is None else "OK", "pairs": []})
        st, pairs = "UNRESOLVED", []
        for k in (1, 2):
            r = transport.call_deepseek_direct(out.parent / f"glm_{k}", "glm-5.3", scorer.JUDGE_SYSTEM, scorer.build_judge_prompt(i, refs, fs), effort="low")
            if r["status"] == "QUOTA_BLOCKED": raise RuntimeError("GLM quota")
            if r["status"] != "DELIVERED": continue
            try: pairs, st = ph.parse_pairs(r["text"], refs, fs), "OK"
            except ValueError: pass
            break
        save(out, {"cell": [HYD, i, p], "status": st, "pairs": pairs})
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, cells))
    pool = sorted([c for c in cells if load(hrev(*c))["findings"]], key=lambda c: sha(f"{SEED}/regrade-h/{c}"))[:15]
    for i, p in pool:
        out = RUN / "regrades" / sha(f"{SEED}/{HYD}/{i}/{p}")[:20] / "grade.json"
        if out.exists(): continue
        fs, refs = load(hrev(i, p))["findings"], COHORT[i]["reference_comments"]
        text = astra(out.parent / "astra", scorer.JUDGE_SYSTEM, scorer.build_judge_prompt(i, refs, fs))
        try: st, pairs = "OK", ph.parse_pairs(text or "", refs, fs)
        except ValueError: st, pairs = "UNRESOLVED", []
        save(out, {"cell": [HYD, i, p], "status": st, "pairs": pairs})


# ---------------- B: severity ----------------
LV = ("P0", "P1", "P2", "P3")
def serious(s): return s in ("P0", "P1")
def sev_prompt(i):
    refs = [(k, r) for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1]
    lst = "\n".join(f"[{k}] {r['path']}:{r['from_line']}-{r['to_line']} — {r['note']}" for k, r in refs)
    return clip(i) + "\n\n## Known findings to rate\n" + lst, {k for k, _ in refs}


_oc = [0]
import threading; _olock = threading.Lock()
OPUS_CLI = "claude-opus-5-5"
def opus(dest, system, prompt, timeout=900):
    """Opus 5.5 at medium effort via the Claude CLI (--safe-mode, no tools), user decision after agy's Claude quota ran low (DEVIATIONS 2)."""
    x = ph.haiku(dest, system, prompt + "\n\nAnswer from the text above only.", "medium", model=OPUS_CLI)
    save(dest / "outcome.json", {k: v for k, v in x.items() if k != "usage"})
    if ph.blocked(x): raise RuntimeError("Claude CLI Opus quota: " + str(x.get("reason"))[:200])
    return x["text"] if x["status"] == "DELIVERED" else None


RATERS = ("astra", "opus")
def ask(who, d, system, prompt): return astra(d, system, prompt) if who == "astra" else opus(d, system, prompt)


def severity():
    need_approval()
    def check_for(want):
        def c(v):
            d = {int(x["ref"]): x["severity"] for x in v}
            assert set(d) == want and all(s in LV for s in d.values()); return d
        return c
    def one(args):
        i, who = args; prompt, want = sev_prompt(i)
        return rated(RUN / "severity" / who / slug(i), lambda dd: ask(who, dd, SEV_SYSTEM, prompt), check_for(want))
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, [(i, w) for i in sorted(COHORT) for w in RATERS]))


def sev_table():
    """{(pr, ref): {"astra": level|None, "opus": level|None}}"""
    out = {}
    for i in COHORT:
        res = {w: load(RUN / "severity" / w / slug(i) / "result.json") for w in RATERS}
        for k, r in enumerate(COHORT[i]["reference_comments"]):
            if r["label"] == 1: out[(i, k)] = {w: (res[w]["value"] or {}).get(str(k)) if res[w]["status"] == "OK" else None for w in RATERS}
    return out


# ---------------- C: silent audit ----------------
def audit():
    need_approval()
    def check(v):
        assert isinstance(v["defects"], list) and all(isinstance(x, dict) for x in v["defects"]); return v["defects"]
    def one(args):
        i, who = args
        return rated(RUN / "audit" / who / slug(i), lambda dd: ask(who, dd, AUDIT_SYSTEM, "## Pull request\n" + spacket(i)), check)
    jobs = [(i, w) for i in sorted(SILENT) for w in RATERS]
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, jobs))
    def verify(args):                                               # proposer's candidates -> the other model
        i, prop = args; other = RATERS[1 - RATERS.index(prop)]
        cands = load(RUN / "audit" / prop / slug(i) / "result.json")["value"] or []
        d = RUN / "verify" / f"{prop}_by_{other}" / slug(i)
        if not cands: return save(d / "result.json", {"status": "OK", "value": [], "no_candidates": True}) if not (d / "result.json").exists() else None
        text = "## Pull request\n" + spacket(i) + "\n\n## Proposed defects\n" + "\n".join(
            f"[{n}] {c.get('path')}:{c.get('lines')} — {c.get('failure')}" for n, c in enumerate(cands))
        def chk(v, n=len(cands)):
            out = {int(x["candidate"]): {"confirmed": bool(x["confirmed"]), "severity": x.get("severity")} for x in v}
            assert set(out) == set(range(n)) and all(o["severity"] in LV for o in out.values() if o["confirmed"]); return [out[k] for k in range(n)]
        rated(d, lambda dd: ask(other, dd, VERIFY, text), chk)
    with ThreadPoolExecutor(4) as ex: list(ex.map(verify, jobs))


def confirmed(i):
    """Confirmed defects for a silent PR, or None if any step is unresolved."""
    out = []
    for prop in RATERS:
        other = RATERS[1 - RATERS.index(prop)]
        a = load(RUN / "audit" / prop / slug(i) / "result.json"); v = load(RUN / "verify" / f"{prop}_by_{other}" / slug(i) / "result.json")
        if a["status"] != "OK" or v["status"] != "OK": return None
        for c, j in zip(a["value"], v["value"]):
            if j["confirmed"]: out.append({**c, "proposer": prop, "severity": max(c.get("severity") if c.get("severity") in LV else "P3", j["severity"]),
                                           "proposer_severity": c.get("severity"), "verifier_severity": j["severity"]})
    return out


# ---------------- analysis ----------------
def wilson(k, n, z=1.96):
    if not n: return None
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / den
    return [k, n, round(c - h, 4), round(c + h, 4)]


def analyze():
    out = {}
    G = {}
    for m in ph.MODELS:
        for i in COHORT:
            for p in PASSES: G[(m, i, p)] = ph.graded((m, i, p))
    for i in COHORT:
        for p in PASSES: G[(HYD, i, p)] = load(gkey(i, p))
    R = {(m, i, p): load(ph.rev(m, i, p)) for m in ph.MODELS for i in COHORT for p in PASSES} | {(HYD, i, p): load(hrev(i, p)) for i in COHORT for p in PASSES}
    MODELS = (*ph.MODELS, HYD)
    def hitset(c, keep=lambda i, k: True): return {v["ref_idx"] for v in G[c]["pairs"] if COHORT[c[1]]["reference_comments"][v["ref_idx"]]["label"] == 1 and keep(c[1], v["ref_idx"])}
    def recall(c, keep=lambda i, k: True):
        den = [k for k, r in enumerate(COHORT[c[1]]["reference_comments"]) if r["label"] == 1 and keep(c[1], k)]
        return len(hitset(c, keep) & set(den)) / len(den)
    gain = {m: {i: recall((m, i, "high")) - recall((m, i, "low1")) for i in COHORT} for m in MODELS}
    h4 = ph.boot(gain[HYD]); h4["verdict"] = ph.rule(h4, h4["p"] <= .05)
    out["A_hydrogen"] = {"H4_high_minus_low1": h4, "noise_low2_minus_low1": ph.boot({i: recall((HYD, i, "low2")) - recall((HYD, i, "low1")) for i in COHORT}),
                         "minus_luna": ph.boot({i: gain[HYD][i] - gain[ph.LUNA][i] for i in COHORT}), "minus_haiku": ph.boot({i: gain[HYD][i] - gain[ph.HAIKU][i] for i in COHORT}),
                         "statuses": {s: sum(R[(HYD, i, p)]["status"] == s for i in COHORT for p in PASSES) for s in {R[(HYD, i, p)]["status"] for i in COHORT for p in PASSES}},
                         "grades": {s: sum(G[(HYD, i, p)]["status"] == s for i in COHORT for p in PASSES) for s in ("OK", "NO_DELIVERY", "UNRESOLVED")}}
    pre = (load(HERE / "probe.json")["median"] if (HERE / "probe.json").exists() else 0)
    def arms(m, keep=lambda i, k: True):
        res = {}
        for a, ps in {**{p: [p] for p in PASSES}, "two_low": ["low1", "low2"]}.items():
            hits = sum(len(set().union(*[hitset((m, i, p), keep) for p in ps])) for i in COHORT)
            rows = [R[(m, i, p)] for i in COHORT for p in ps]
            usd = sum(r["input_tokens"] * .10 + r["output_tokens"] * .50 for r in rows) / 1e6
            res[a] = {"matches": hits, "usd": round(usd, 4), "usd_per_match": round(usd / hits, 5) if hits else None,
                      "comments_per_pr": sum(len(r["findings"] or []) for r in rows) / len(COHORT)}
            if m == HYD: res[a]["usd_without_agy_preamble"] = round(sum(max(r["input_tokens"] - pre * r["attempts"], 0) * .10 + r["output_tokens"] * .50 for r in rows) / 1e6, 4)
        return res
    out["A_hydrogen"]["arms"] = arms(HYD)
    rg = [load(p) for p in sorted((RUN / "regrades").glob("*/grade.json"))]
    pos = lambda g: {(v["ref_idx"], v["finding_idx"]) for v in g["pairs"]}
    out["A_hydrogen"]["astra_agreement"] = {"reviews": len(rg), "identical": sum(pos(g) == pos(G[tuple(g["cell"])]) for g in rg)}
    # B
    T = sev_table(); both = [k for k, v in T.items() if all(v.values())]
    def kappa(pairs):
        n = len(pairs); po = sum(a == b for a, b in pairs) / n; pa = sum(a for a, _ in pairs) / n; pb = sum(b for _, b in pairs) / n
        pe = pa * pb + (1 - pa) * (1 - pb); return round((po - pe) / (1 - pe), 3) if pe < 1 else None
    out["B_severity"] = {"refs": len(T), "rated_by_both": len(both), "levels": {w: {l: sum(v[w] == l for v in T.values()) for l in (*LV, None)} for w in RATERS},
                         "agreement_serious": [sum(serious(T[k]["astra"]) == serious(T[k]["opus"]) for k in both), len(both)],
                         "kappa_serious": kappa([(serious(T[k]["astra"]), serious(T[k]["opus"])) for k in both]),
                         "agreement_exact": [sum(T[k]["astra"] == T[k]["opus"] for k in both), len(both)], "views": {}}
    for view, rule_ in (("primary_both_serious", all), ("sensitivity_either_serious", any)):
        ser = lambda i, k, rule_=rule_: rule_(serious(T[(i, k)][w]) for w in RATERS)
        eligible = [i for i in COHORT if any(ser(i, k) for k, r in enumerate(COHORT[i]["reference_comments"]) if r["label"] == 1)]
        V = {"serious_refs": sum(ser(*k) for k in T), "prs_with_serious": len(eligible), "repos": len({COHORT[i]["repo"] for i in eligible}), "by_model": {}}
        for m in MODELS:
            V["by_model"][m] = {"serious_high_minus_low1": ph.boot({i: recall((m, i, "high"), ser) - recall((m, i, "low1"), ser) for i in eligible}),
                                "serious_recall": {p: sum(recall((m, i, p), ser) for i in eligible) / len(eligible) for p in PASSES}, "arms_serious": arms(m, ser)}
        out["B_severity"]["views"][view] = V
    # C
    rows = [{"id": i, "stream": r["stream"], "confirmed": confirmed(i)} for i, r in SILENT.items()]
    ok = [x for x in rows if x["confirmed"] is not None]
    def share(sub): return {"prs": len(sub), "any_defect": wilson(sum(bool(x["confirmed"]) for x in sub), len(sub)),
                            "any_p0p1": wilson(sum(any(s["severity"] in ("P0", "P1") for s in x["confirmed"]) for x in sub), len(sub)),
                            "defects_by_severity": {l: sum(s["severity"] == l for x in sub for s in x["confirmed"]) for l in LV}}
    cand = {w: sum(len(load(RUN / "audit" / w / slug(i) / "result.json")["value"] or []) for i in SILENT) for w in RATERS}
    conf_by = {w: sum(c["proposer"] == w for x in ok for c in x["confirmed"]) for w in RATERS}
    out["C_silent_audit"] = {"prs": len(rows), "unresolved": len(rows) - len(ok), "all": share(ok),
                             "by_stream": {s: share([x for x in ok if x["stream"] == s]) for s in sorted({x["stream"] for x in ok})},
                             "candidates": cand, "confirmed_by_proposer": conf_by, "confirmed_list": [x for x in ok if x["confirmed"]]}
    save(HERE / "RESULTS.json", out); print(json.dumps({k: v for k, v in out.items() if k != "C_silent_audit"} | {"C": {k: v for k, v in out["C_silent_audit"].items() if k != "confirmed_list"}}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "lock":
        assert not (HERE / "lock.json").exists(); save(HERE / "lock.json", lock_doc()); print(sha((HERE / "lock.json").read_bytes()))
    elif cmd == "show": print(json.dumps(lock_doc(), indent=1))
    else: {"build": build, "probe": probe, "hydrogen": hydrogen, "grade": grade, "severity": severity, "audit": audit, "analyze": analyze}[cmd]()

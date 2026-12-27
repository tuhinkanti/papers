"""Offline verifier of TraceCR's review costs. Reads receipts and frozen pricing only."""
import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
FIELD = HERE.parents[1]
LUNA, SONNET = "gpt-6-luna", "claude-sonnet-5-5"
ARMS = ("low1", "high", "low2")
NANO = 10**9


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def expect(test, reason):
    if not test:
        raise ValueError(reason)


def checked(*counts):
    expect(all(type(v) is int and v >= 0 for v in counts), "invalid nonnegative token count")


def usd(value):
    return format(Decimal(value) / NANO, "f")


def price(model, usage, plan):
    """Partition input into regular, cache reads and two write TTLs; output includes reasoning."""
    if model == LUNA:
        rates = plan["pricing_nanousd_per_token"]
        d = usage["input_tokens_details"]
        c = d["cache_write_tokens_details"]
        total_in, output = usage["input_tokens"], usage["output_tokens"]
        reads, writes = d["cached_tokens"], d["cache_write_tokens"]
        w_short, w_long = c["ttl_30m_tokens"], c["ttl_12h_tokens"]
        checked(total_in, output, reads, writes, w_short, w_long, usage["total_tokens"])
        bare = total_in - reads - writes
        expect(writes == w_short + w_long and total_in + output == usage["total_tokens"], "inconsistent Luna totals")
        expect(total_in <= plan["context_window"] and output <= plan["output_cap"], "invalid Luna usage")
        ir, rr, sw, lw, ot = (rates[k] for k in ("input", "read", "write_30m", "write_12h", "output"))
        if total_in > plan["long_input_threshold"]:
            ir, rr, sw, lw, ot = 2*ir, 2*rr, 2*sw, 2*lw, 3*ot//2
    else:
        expect(model == SONNET, f"unsupported model {model}")
        r = plan["list_nanousd_per_token"]
        expect(usage.get("service_tier") == "standard" and usage.get("speed") in (None, "standard"), "nonstandard Sonnet tariff")
        bare, reads, output = usage["input_tokens"], usage["cache_read_input_tokens"], usage["output_tokens"]
        c = usage["cache_creation"]
        w_short, w_long = c["ephemeral_5m_input_tokens"], c["ephemeral_1h_input_tokens"]
        expect(w_short + w_long == usage["cache_creation_input_tokens"], "inconsistent Sonnet write totals")
        total_in = bare + reads + w_short + w_long
        ir, rr, sw, lw, ot = (r[k] for k in ("input_tokens", "cache_read_input_tokens", "ephemeral_5m_input_tokens",
                                              "ephemeral_1h_input_tokens", "output_tokens"))
    checked(bare, reads, w_short, w_long, output, ir, rr, sw, lw, ot)
    return dict(regular_input=bare, read_input=reads, short_write=w_short, long_write=w_long,
                input=total_in, output=output, adjusted=bare*ir + reads*rr + w_short*sw + w_long*lw + output*ot,
                uncached=total_in*ir + output*ot)


def to_time(stamp):
    if isinstance(stamp, (int, float)):
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat()
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()


def one_cell(field, model, pr, arm, plan, cell):
    rec_path = cell / "record.json"
    rec = load(rec_path) if rec_path.exists() else {}
    if rec:
        expected_sha = plan["packet_sha256"] if model == SONNET else plan["packets"][pr]["sha256"]
        expect((rec["pr"], rec["model"], rec["arm"], rec["packet_sha256"]) ==
               (pr, model, arm, expected_sha), f"record identity drift: {cell}")
    folder = cell if model == SONNET else cell / "attempt_1"
    if model == LUNA:
        expect(not any(x.name != "attempt_1" for x in cell.glob("attempt_*")), f"extra attempt needs pricing: {cell}")
    started, dispatch = folder / "started.json", folder / "dispatched.json"
    at, time_source = None, None
    if model == LUNA and dispatch.exists():
        at, time_source = to_time(load(dispatch)["time"] / 1000), "provider_dispatch"
    elif started.exists():
        sr = load(started)
        at, time_source = to_time(sr["started_at"] if model == SONNET else sr["time"]), "launcher_start"
    row = dict(pr=pr, model=model, arm=arm, status=rec.get("status", "PENDING" if started.exists() else "NO_RECEIPT"),
               started=at, time_source=time_source, receipt=str(rec_path.relative_to(field)) if rec else None,
               pricing=None)
    native_path = folder / ("stdout.json" if model == SONNET else "terminal.json")
    if not rec or not native_path.exists():
        if rec.get("priced_nanousd") == 0 and model == LUNA:
            expect(not rec.get("raw_usage"), f"zero charge with missing terminal but recorded usage: {cell}")
            row["pricing"] = {k:0 for k in ("regular_input","read_input","short_write","long_write","input","output","adjusted","uncached")}
            row["zero_source"] = "classified as uncharged by locked runner; no provider token receipt"
        else:
            expect(rec.get("priced_nanousd") is None, f"missing native metering for assigned price: {cell}")
        return row
    native = load(native_path)
    metering = native.get("usage")
    expect(rec.get("raw_usage") == metering, f"native usage differs from retained record: {cell}")
    row["native_sha256"] = digest(native_path)
    if rec.get("priced_nanousd") is None:
        # Record competing native meter readings without promoting either to the preregistered total.
        if model == SONNET and metering and set(native.get("modelUsage",{})) == {SONNET}:
            item = native["modelUsage"][SONNET]
            if (item.get("canonicalModel"),item.get("provider"),item.get("costBasis")) == (SONNET,"firstParty","list"):
                alternatives = {"reported_list_usd":native.get("total_cost_usd")}
                for source,usage in (("top_level_usage",metering),("model_usage",dict(metering,
                        input_tokens=item.get("inputTokens"),output_tokens=item.get("outputTokens"),
                        cache_read_input_tokens=item.get("cacheReadInputTokens"),
                        cache_creation_input_tokens=item.get("cacheCreationInputTokens"),
                        cache_creation={"ephemeral_5m_input_tokens":item.get("cacheCreationEphemeral5mInputTokens"),
                                        "ephemeral_1h_input_tokens":item.get("cacheCreationEphemeral1hInputTokens")}))):
                    try:
                        alternatives[source] = price(model,usage,plan)
                    except (ValueError,TypeError,KeyError):
                        continue
                row["unresolved_native_readings"] = alternatives
        return row
    if model == LUNA:
        expect(native["model"] == LUNA, f"unexpected terminal model: {cell}")
    else:
        model_usage = native["modelUsage"]
        expect(set(model_usage) == {SONNET}, f"unexpected Sonnet model set: {cell}")
        info = model_usage[SONNET]
        expect((info["canonicalModel"], info["provider"], info["costBasis"]) ==
               (SONNET, "firstParty", "list"), f"unexpected Sonnet billing basis: {cell}")
    costs = price(model, metering, plan)
    expect(costs["adjusted"] == rec["priced_nanousd"], f"native usage and priced record disagree: {cell}")
    if model == SONNET:
        by_model = (info["inputTokens"], info["cacheReadInputTokens"], info["cacheCreationEphemeral5mInputTokens"],
                    info["cacheCreationEphemeral1hInputTokens"], info["outputTokens"], info["cacheCreationInputTokens"])
        expect(by_model == (costs["regular_input"], costs["read_input"], costs["short_write"], costs["long_write"],
                            costs["output"], costs["short_write"] + costs["long_write"]), f"modelUsage and native usage disagree: {cell}")
        expect(all(abs(Decimal(str(v))*NANO - costs["adjusted"]) < 1
                   for v in (info["costUSD"], native["total_cost_usd"])), f"native list USD discrepancy: {cell}")
    row["pricing"]=costs
    return row


def by_position(rows):
    positions = {arm:Counter() for arm in ARMS}
    observed, mismatch, incomplete = {}, [], []
    for pr in sorted({r["pr"] for r in rows}):
        calls = [r for r in rows if r["pr"] == pr]
        known = sorted((r for r in calls if r["started"]),key=lambda r:r["started"])
        seq = [r["arm"] for r in known]
        if len({r["started"] for r in known}) != len(known):
            raise ValueError(f"tied timestamps at {pr}")
        plan = sorted(calls, key=lambda r:r["planned_position"])
        if len(known) != 3:
            incomplete.append(pr)
        elif seq != [r["arm"] for r in plan]:
            mismatch.append(pr)
        observed[pr] = seq
        if len(known) == 3:
            for position, r in enumerate(known, 1):
                positions[r["arm"]][position] += 1
    return dict(observed=observed, complete_mismatch=mismatch, incomplete_order=incomplete, positions=positions)


def summarize(rows):
    result = {}
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        metered = [r["pricing"] for r in subset if r["pricing"] is not None]
        ts = {key:sum(p[key] for p in metered) for key in
              ("regular_input","read_input","short_write","long_write","input","output","adjusted","uncached")}
        result[arm] = dict(cells=len(subset), delivered=sum(r["status"]=="DELIVERED" for r in subset),
                           statuses=dict(Counter(r["status"] for r in subset)),
                           known_prices=len(metered), missing_prices=len(subset)-len(metered), **ts)
    return result


def economic_table(rows, outcomes=None):
    """Only for complete paired price+delivery cohorts. Add combined low costs without adding bug counts."""
    costs = summarize(rows)
    for r in rows:
        expect(r["status"] == "DELIVERED" and r["pricing"] is not None, "incomplete matched pricing set")
    result = {arm:{k:costs[arm][k] for k in ("adjusted","uncached")} for arm in ARMS}
    result["low1+low2"] = {k:result["low1"][k]+result["low2"][k] for k in ("adjusted","uncached")}
    for arm, policy in result.items():
        if outcomes is None: continue
        bugs, severe, recorded = outcomes[arm]
        expect(Decimal(str(recorded))*NANO == policy["adjusted"], f"scored spend fails receipt reconciliation: {arm}")
        policy.update(bugs=bugs, p0p1=severe)
        for name,n in (("bug",bugs),("p0p1",severe)):
            for basis in ("adjusted","uncached"):
                policy[basis+"_usd_per_"+name] = format(Decimal(policy[basis])/NANO/n, ".9f") if n else None
    return result


def atomic(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(value)
        tmp = f.name
    os.replace(tmp,path)


def build(field):
    panel = field/"prospective-panel"
    inputs = [panel/"reviews.json", panel/"score.json",field/"prospective/review-queue/assignment.json",
              field/"november-audit/replay/assignment.json", field/"november-audit/llm-judging/summary.json"]
    hashes = {str(p.relative_to(field)):digest(p) for p in inputs}
    rosters, scorer, assignment, november, november_scores = (load(p) for p in inputs)
    design_file = panel / "design-lock.json"
    audit_file = panel / "first-wave-sonnet-transport-audit.json"
    design, audit = load(design_file), load(audit_file)
    locked_rates = {}
    for model, name, var, expected in [
            (LUNA, field/"field_run.py", "RATE_NANOUSD", design["sha256"]["TraceCR-production/openfeature/field_run.py"]),
            (SONNET, panel/"sonnet.py", "RATES", audit["sonnet_implementation_sha256"])]:
        expect(digest(name) == expected, f"tariff source hash drift: {name}")
        locks = [n.value for n in ast.parse(name.read_text()).body if isinstance(n,ast.Assign)
                 and any(isinstance(t,ast.Name) and t.id==var for t in n.targets)]
        expect(len(locks) == 1, f"ambiguous rate card: {name}")
        locked_rates[model] = ast.literal_eval(locks[0])
    for p in (design_file,audit_file,field/"field_run.py",panel/"sonnet.py"):
        hashes[str(p.relative_to(field))] = digest(p)
    sets, tariffs = {"november":[], "prospective":[]}, {}
    plan_hashes = {}

    def add_plan(study, pr, model, path, base, expected):
        plan = load(path) if path.exists() else None
        if plan is not None:
            plan_hashes[str(path.relative_to(field))] = digest(path)
            if model == LUNA:
                declared = [arm for case,arm in plan["schedule"] if case==pr]
            else:
                declared = plan["schedule"]
            expect(list(expected)==declared and sorted(declared)==sorted(ARMS), f"assignment differs at {path}")
            rates = plan["pricing_nanousd_per_token"] if model == LUNA else plan["list_nanousd_per_token"]
            expect(rates == locked_rates[model], f"cell tariff differs from dated implementation: {path}")
            terms = {"nanousd_per_token":rates, "sources":plan["price_sources"]}
            if model == LUNA:
                terms.update(long_input_threshold=plan["long_input_threshold"], long_input_multiplier=2, long_output_multiplier=1.5)
            expect(tariffs.setdefault(model,terms)==terms, f"tariff shift at {path}, stratify before pooling")
        for p,arm in enumerate(expected,1):
            row = one_cell(field, model, pr, arm, plan, base/arm)
            row["planned_position"] = p
            sets[study].append(row)

    for w in november["waves"]:
        p = field/"november-audit/replay"/w["plan"]
        expect(digest(p) == w["plan_sha256"], f"November plan hash drift: {p}")
        lp=load(p)
        for pr in w["prs"]:
            base = field/"field-ledger/cells"/w["cohort"]/pr.replace("/","__").replace("#","__")
            add_plan("november",pr,LUNA,p,base,[a for x,a in lp["schedule"] if x==pr])
    primary = {pr for pr,r in rosters["prs"].items() if r["stratum"] == "new_opening" and not r["prior_exposure"]}
    for pr in rosters["prs"]:
        slug=pr.split("/")[1].replace("#","-")
        cohort="prospective-"+slug
        seed=(assignment["arm_order_seed"]+pr).encode()
        order=list(permutations(assignment["arms"]))[int(sha256(seed).hexdigest(),16)%6]
        base=field/"field-ledger/cells"/cohort/pr.replace("/","__").replace("#","__")
        add_plan("prospective",pr,LUNA,field/"field-ledger/plans"/(cohort+".json"),base,order)
        base=panel/"reviews"/slug
        add_plan("prospective",pr,SONNET,base/"plan.json",base,order)
    by_model = {model:[r for r in sets["prospective"] if r["model"]==model] for model in (LUNA,SONNET)}
    common = {pr for pr in primary if all(r["pricing"] is not None and r["status"]=="DELIVERED"
                                          for rows in by_model.values() for r in rows if r["pr"]==pr)}
    output = dict(usage_as_of=rosters["as_of"], score_intake_as_of=scorer["intake_as_of"],
                  date_pricing_locked_utc=design["timestamp_utc"][:10], currency="nano-USD unless key names USD units",
                  input_sha256=hashes, plan_sha256=plan_hashes, tariffs=tariffs, cohorts={})
    nov_rows=sets["november"]
    nview=november_scores["cohorts"]["november"]
    expect(november["eligible_prs"]==len(nov_rows)//3 and nview["status"]=="complete","November input incomplete")
    outcomes={a:(r["bugs"]["count"],r["p0p1"]["count"],nview["review_costs"][a]["review_usd"])
              for a,r in nview["views"]["conservative"]["policies"].items()}
    output["cohorts"]["november"]={LUNA:dict(all=summarize(nov_rows),ordered=by_position(nov_rows),
                                             matched=economic_table(nov_rows,outcomes))}
    prospective = {}
    scorer_primary=set(scorer["primary_eligible"])
    for model,rows in by_model.items():
        matched=[r for r in rows if r["pr"] in common]
        all_prs={r["pr"] for r in rows}
        data=dict(all_verified_planned=summarize(rows),
                  all_delivered=summarize([r for r in rows if r["status"]=="DELIVERED"]),
                  statuses_by_cell={r["pr"]+"/"+r["arm"]:r["status"] for r in rows if r["status"]!="DELIVERED"},
                  complete_primary_six_arm_prs=sorted(common), complete_primary_six_arm_prices=economic_table(matched),
                  primary_n=len(primary), all_verified_n=len(all_prs), ordered_all=by_position(rows),
                  ordered_matched=by_position(matched), scored={})
        for profile in (["common","luna"] if model==LUNA else ["common"]):
            section=scorer["profiles"][profile]
            ids=scorer_primary-set(section["unscored_by_pr"])
            expect(ids<=all_prs and ids==set(section["complete_primary"]["complete_prs"]),"scorer roster mismatch")
            pol=section["complete_primary"]["policies"]
            outcomes={}
            for a in (*ARMS,"low1+low2"):
                if not ids: break
                one=pol[f"{model}/{a}"]
                outcomes[a]=(one["bugs"]["panel_count"],one["p0p1"]["panel_count"],one["review_usd"])
            data["scored"][profile]=dict(prs=sorted(ids), policies=economic_table(
                [r for r in rows if r["pr"] in ids], outcomes or None))
        prospective[model]=data
    output["cohorts"]["prospective"]=prospective
    output["cells"]=sets
    # A coordinator can run concurrently. Refuse to publish an internally mixed snapshot.
    expect(all(digest(field/p)==v for p,v in hashes.items()),"study reports changed during read; rerun")
    return output


def report(data):
    nov, pros = data["cohorts"]["november"][LUNA], data["cohorts"]["prospective"]
    son = pros[SONNET]
    matched = son["scored"]["common"]["policies"]
    diff = {b:matched["high"][b]-matched["low1"][b] for b in ("adjusted","uncached")}
    lines = [
        "# OpenFeature review cost under two pricing assumptions","",
        f"Review inventory as of {data['usage_as_of']}. The latest scoring inventory covers intake through {data['score_intake_as_of']}.",
        "",
        f"On the {len(son['scored']['common']['prs'])} shared, fully scored prospective PRs, replacing Sonnet's first low pass with high "
        f"changes list-equivalent spend by **{usd(diff['adjusted'])} USD** using the receipt's cache mix. "
        f"Pricing the same input and output tokens with caching disabled changes spend by **{usd(diff['uncached'])} USD**.",
        "",
        "Both columns use the token counts of the original run. The first applies each reported read and write tariff. The second charges ordinary input rates for every read and write token and retains the output tariff. This estimates price sensitivity for the same work. An isolated deployment can experience a different cache history. All dollar amounts below are estimated provider review costs. Research judging, human time and subscriptions are outside the review numerator.",
        "",
        "## Original November Luna replay","",
        "All 80 PRs completed all three reviews. Distinct behaviors require agreement from both original machine judges. A retry, human severity label or alternative panel is outside this calculation.",
        "",
        "| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    def policy_table(cells):
        for a,r in cells.items():
            lines.append(f"| {a} | {usd(r['adjusted'])} | {usd(r['uncached'])} | {r['bugs']} | "
                         f"{r['adjusted_usd_per_bug'] or 'undefined'} | {r['uncached_usd_per_bug'] or 'undefined'} | {r['p0p1']} |")
    policy_table(nov["matched"])
    lines.extend(["", "## Prospective matched costs and bug counts",""])
    for profile, models in (("common",(SONNET,LUNA)), ("luna",(LUNA,))):
        for m in models:
            d=pros[m]["scored"][profile]
            lines.extend([f"**{m}, {profile} panel, {len(d['prs'])} scored primary PRs**","",
                          "| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |",
                          "|---|---:|---:|---:|---:|---:|---:|"])
            if d["prs"]:
                policy_table(d["policies"])
            lines.append("")
    lines+=["Zero confirmed bugs leaves dollars per bug undefined. The two-low row pays for both passes and uses the manifest's deduplicated outcome. Raw counts and P0/P1 unit costs are in the JSON. Panel outcomes can lag receipt arrival.",
            "", "## Receipt coverage and spend","",
            "The next table includes every pinned PR, including baseline drafts. Known cost includes metered failures. Missing prices are excluded from sums. The delivered column excludes all failed attempts. A priced failure still consumed review budget.",
            "", "| Reviewer | Arm | Planned | Delivered | Known prices | Unpriced or unrun | Known USD | Known uncached USD | Delivered USD | Delivered uncached USD |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m,data_m in pros.items():
        for a,r in data_m["all_verified_planned"].items():
            d=data_m["all_delivered"][a]
            lines.append(f"| {m} | {a} | {r['cells']} | {d['cells']} | {r['known_prices']} | {r['missing_prices']} | "
                         f"{usd(r['adjusted'])} | {usd(r['uncached'])} | {usd(d['adjusted'])} | {usd(d['uncached'])} |")
    failure_rows=[r for r in data["cells"]["prospective"] if r["status"]!="DELIVERED" and r["pricing"]]
    if failure_rows:
        lines.extend(["","Non-delivering attempts with a known price include the following.",""])
        for r in failure_rows:
            lines.append(f"- {r['pr']}, {r['model']} {r['arm']}, {r['status']}. With cache {usd(r['pricing']['adjusted'])} USD, fully uncached {usd(r['pricing']['uncached'])} USD.")
    unresolved=[r for r in data["cells"]["prospective"] if r.get("unresolved_native_readings")]
    if unresolved:
        lines.extend(["","The frozen runner also left the following native meter readings unresolved. "
                      "The sensitivity values below are excluded from all preceding totals.","",
                      "| PR and arm | Native source | Output tokens | Cache-adjusted USD | Fully uncached USD |",
                      "|---|---|---:|---:|---:|"])
        for row in unresolved:
            readings=row["unresolved_native_readings"]
            for source in ("top_level_usage","model_usage"):
                if source in readings:
                    rr=readings[source]
                    lines.append(f"| {row['pr']} {row['model']} {row['arm']} | {source} | {rr['output']} | "
                                 f"{usd(rr['adjusted'])} | {usd(rr['uncached'])} |")
    nmatched = len(son["complete_primary_six_arm_prs"])
    lines += ["",f"Across {son['all_verified_n']} prospective pins, {son['primary_n']} belong to the primary frame. "
              f"{nmatched} primary PRs have all six calls delivered and priced before imposing panel completeness. "
              "Those records are distinct from the all-delivered set. Per-PR IDs and totals for every cohort are in the JSON.",
              "", "## Run order and cache influence","",
              "The original November plans rotate the order within each wave. The prospective assignment hashes each PR ID into one of six permutations and assigns both models that order. Observations use the Sonnet invocation start and the Luna dispatch receipt, with launcher start as the fallback. Only complete triples enter the position counts.",
              "", "| Scope | Full orders | Incomplete orders | Differ from plan | low1 first | high first | low2 first |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for group,o in [("November Luna",nov["ordered"]),("All prospective Luna",pros[LUNA]["ordered_all"]),
                    ("All prospective Sonnet",son["ordered_all"]),("Matched prospective Sonnet",son["ordered_matched"])]:
        first=[o["positions"][a][1] for a in ARMS]
        lines.append(f"| {group} | {sum(first)} | {len(o['incomplete_order'])} | {len(o['complete_mismatch'])} | "
                     + " | ".join(str(n) for n in first)+" |")
    lines.extend(["","Sonnet on the same common-panel scored PRs had the following disjoint input categories. Cache writes can cost more than ordinary input and reads can cost less. The earlier arm can pay to populate the cache and a later arm can reuse it. Shared system prompts, expiry and other PRs can also affect these counts, so the comparison cannot identify the causal effect of position.",
                  "","| Arm | Regular input | Cache reads | 5m writes | 1h writes | Output incl. reasoning |",
                  "|---|---:|---:|---:|---:|---:|"])
    scored_sonnet=set(son["scored"]["common"]["prs"])
    work=summarize([r for r in data["cells"]["prospective"] if r["model"]==SONNET and r["pr"] in scored_sonnet])
    for a,r in work.items():
        lines.append(f"| {a} | {r['regular_input']} | {r['read_input']} | {r['short_write']} | {r['long_write']} | {r['output']} |")
    lines.extend(["","## Price sources and planning","",
                  "The rate cards were frozen on December 4, 2026. The dated study lock identifies the Luna pricing implementation, and the first-wave transport audit identifies the Sonnet implementation. Frozen cell plans must agree with these files. The verifier checks Luna input partitions against native terminal usage and checks Sonnet usage, modelUsage and native USD within one nanodollar.",
                  "", "| Reviewer | Ordinary input | Read | Short write | Long write | Output |",
                  "|---|---:|---:|---:|---:|---:|"])
    keys={LUNA:("input","read","write_30m","write_12h","output"),
          SONNET:("input_tokens","cache_read_input_tokens","ephemeral_5m_input_tokens","ephemeral_1h_input_tokens","output_tokens")}
    for m,ks in keys.items():
        rate=data["tariffs"][m]["nanousd_per_token"]
        lines.append("| "+m+" | "+" | ".join(format(Decimal(rate[k])/1000,"f") for k in ks)+" |")
    lines+=["","Rates above are USD per million tokens. Luna write TTLs are 30 minutes and 12 hours. Sonnet write TTLs are 5 minutes and 1 hour. Luna's frozen long-input threshold applies its documented multipliers to both accounting bases. Output includes reasoning tokens once.",
            "", "For a planning illustration, the next rows scale the review-only mean of the six-arm complete primary PRs to 80 PRs with the same mix and three successful calls per model. These scenarios exclude failures, incomplete PRs, retries and judging. Small changes in the PR mix or cache behavior can move the total.",
            "", "| Model | Calibration PRs | With cache USD for 80 PRs | Fully uncached USD for 80 PRs |",
            "|---|---:|---:|---:|"]
    if nmatched:
        for m,d in pros.items():
            costs=d["complete_primary_six_arm_prices"]
            value=[Decimal(sum(costs[a][k] for a in ARMS))*80/(nmatched*NANO) for k in ("adjusted","uncached")]
            lines.append(f"| {m} | {nmatched} | {value[0]:.5f} | {value[1]:.5f} |")
    lines+=["","The original enrollment forecast included both judge panels and a separate high-usage scenario. The scenario above cannot serve as an upper bound or predict actual subscription charges. [Original forecast](../../prospective-panel/FORECAST.md)",
            "", "Reproduce offline from this directory with `python3 account.py` and `python3 -m unittest -v test_account`. The JSON stores cell status, native receipt digests, source hashes, native token categories, timestamps, planned positions, totals and exact roster IDs. [Machine-readable result](accounting.json) · [Frozen November plan](../../november-audit/replay/assignment.json) · [Prospective design lock](../../prospective-panel/design-lock.json) · [Sonnet receipt audit](../../prospective-panel/first-wave-sonnet-transport-audit.json)",""]
    return "\n".join(lines)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field",type=Path,default=FIELD)
    parser.add_argument("--out",type=Path,default=HERE)
    args=parser.parse_args()
    results=build(args.field.resolve())
    markdown=report(results)
    args.out.mkdir(parents=True,exist_ok=True)
    atomic(args.out/"accounting.json", json.dumps(results,indent=2,sort_keys=True)+"\n")
    atomic(args.out/"COST_ACCOUNTING.md",markdown)


if __name__ == "__main__":
    main()

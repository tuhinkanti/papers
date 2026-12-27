"""Price reviews for “What does it cost an AI reviewer to find a bug?” at standard API rates in USD per million tokens."""
import csv
import json
from collections import defaultdict
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
PHOTOS = BENCH.parent.parent / "ChatGPT/photos"
RATES = {"gpt-6-luna": (.1, .01, .5), "gpt-6.2-sol": (2, .1, 10),
         "gemini-4-neon": (3, .15, 15), "gemini-4-hydrogen": (1.5, .075, 7.5),
         "claude-sonnet-5-5": (2, .1, 10), "deepseek-v4.1-flash": (.15, .003, .60)}


def price(path, row):
    model = row["model"]
    i, c, o = RATES[model]
    u = row.get("usage_raw") or {}
    if model.startswith("gpt"):
        totals = sorted(path.parent.glob("siwc_receipt/attempt_*/terminal.json"))
        if len(totals) != 1:
            return None
        u = json.loads(totals[0].read_text())["usage"]
        n, out = u["input_tokens"], u["output_tokens"]
        d = u["input_tokens_details"]
        cached = d["cached_tokens"]
        writes = d["cache_write_tokens_details"]
        short, long = writes["ttl_30m_tokens"], writes["ttl_12h_tokens"]
        assert short + long == d["cache_write_tokens"] and cached + short + long <= n
        if n > 272000:
            i, c, o = 2*i, 2*c, 1.5*o
        adjusted = (n-cached-short-long)*i + cached*c + (1.25*short+2.5*long)*i + out*o
    elif model.startswith("gemini"):
        if not u.get("total_tokens"):
            return None
        cached = u.get("cache_read_tokens", 0)
        out = u["output_tokens"]
        assert u["input_tokens"] + out == u["total_tokens"]
        n = u["input_tokens"] + cached
        adjusted = u["input_tokens"]*i + cached*c + out*o
    elif model.startswith("deepseek"):
        if row.get("cost_usd_reported") is None or not u.get("total_tokens"):
            return None
        n, out = u["prompt_tokens"], u["completion_tokens"]
        adjusted = row["cost_usd_reported"] * 1e6
    else:
        if not u or not (u.get("output_tokens") or u.get("input_tokens")):
            return None
        n = u["input_tokens"] + u["cache_read_input_tokens"] + u["cache_creation_input_tokens"]
        out = u["output_tokens"]
        adjusted = row["cost_usd_reported"] * 1e6
    return adjusted/1e6, (n*i + out*o)/1e6


def main():
    groups = defaultdict(list)
    manifest = json.loads((BENCH/"data/manifests/first_study_clean_16_human_verified.json").read_text())
    clean = {r["instance_id"].replace("#", "__") for r in manifest["prs"]}
    for cohort, folder, pattern in [
        ("pilot defects", BENCH/"runs/first_study_20pr_defect/cells", "*/*/*/*/*/result.json"),
        ("uncapped clean", BENCH/"runs/first_study_20pr_clean/cells", "*/*/*/*/*/result.json"),
        ("Metabase", BENCH/"runs/tier2_metabase", "*/*/result.json"),
        ("cap extension", BENCH/"runs/tier2_caps", "*/*/*/*/result.json"),
        ("heldout", PHOTOS/"TraceCR-heldout/cells", "*/*/*/*/*/record.json"),
        ("defect K=2", PHOTOS/"TraceCR-top2/cells", "*/*/*/result.json"),
        ("clean K=2", BENCH/"runs/clean_top2_16pr", "*/*/*/result.json")]:
        for path in sorted(folder.glob(pattern)):
            if cohort == "uncapped clean" and path.relative_to(folder).parts[0] not in clean:
                continue
            row = json.loads(path.read_text())
            if row["model"] not in RATES:
                continue
            arm = row["effort"] if "K=2" not in cohort and cohort != "Metabase" else path.parent.name
            label = f"extension K={path.parents[1].name}" if cohort == "cap extension" else cohort
            groups[label, row["model"], arm].append(price(path, row))
    with (BENCH/"paper/standard_review_costs.csv").open("w", newline="") as dest:
        writer = csv.writer(dest)
        writer.writerow(["cohort","model","arm","records","priced","cache_mix_usd","uncached_usd"])
        for key, rows in sorted(groups.items()):
            priced = [r for r in rows if r is not None]
            writer.writerow([*key, len(rows), len(priced),
                             *(round(sum(r[k] for r in priced), 9) if priced else "" for k in (0,1))])


if __name__ == "__main__":
    main()

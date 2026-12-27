"""Refresh the descriptive OpenFeature field readout using recorded deliveries and existing grades."""
import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELD = HERE.parent
NOV = FIELD / "november-audit"
LIVE = FIELD / "prospective-panel"
ARMS = ("low1", "high", "low2")


def load(path):
    return json.loads(path.read_bytes())


def counts(ids, rows):
    # A positive comment count is known from one delivery. Calling a PR silent requires all arms.
    data = [rows[p] for p in ids]
    positive = sum(r["comments"] > 0 for r in data)
    zero = sum(r["complete"] and r["comments"] == 0 for r in data)
    complete = sum(r["complete"] for r in data)
    return dict(prs=len(data), complete=complete, any_comment_observed=positive,
                complete_no_comment=zero, incomplete_no_comment_yet=len(data)-positive-zero,
                comments_delivered=sum(r["comments"] for r in data),
                complete_commented=complete-zero)


def by_author(ids, rows):
    return {label: counts([p for p in ids if label == "all" or rows[p]["author"] == label], rows)
            for label in ("all", *sorted({rows[p]["author"] for p in ids}))}


def november():
    assignment = load(NOV/"replay/assignment.json")
    coverage = {r["id"]:r for r in load(NOV/"coverage.json")}
    grade = load(NOV/"llm-judging/summary.json")["cohorts"]["november"]
    rows, arms = {}, {}
    for wave in assignment["waves"]:
        registry = load((NOV/"replay"/wave["plan"]).parent/"audit/organizer.json")["roster"]
        assert set(wave["prs"]) == set(registry) and not (arms.keys() & registry.keys())
        for pr, records in registry.items():
            assert set(records) == set(ARMS) and all(r["status"] == "DELIVERED" for r in records.values())
            arms[pr] = records
            rows[pr] = dict(author=coverage[pr]["opener"], complete=True,
                            comments=sum(len(r["items"]) for r in records.values()))
    assert len(rows) == assignment["eligible_prs"] == grade["prs"]
    result = dict(coverage=by_author(rows,rows), policies={})
    assert result["coverage"]["all"]["complete_no_comment"] == grade["zero_comment_prs"]
    for policy, scores in grade["views"]["conservative"]["policies"].items():
        parts = policy.split("+")
        result["policies"][policy] = {}
        for author in ("all", *sorted({r["author"] for r in rows.values()})):
            prs = {p for p,r in rows.items() if author == "all" or r["author"] == author}
            spend = sum(Decimal(str(arms[p][a]["usd"])) for p in prs for a in parts)
            supported = {}
            for metric in ("bugs","p0p1"):
                supported[metric] = sum(b.rsplit("/",1)[0] in prs for b in scores[metric]["behaviors"])
            result["policies"][policy][author] = dict(prs=len(prs), review_usd=str(spend), **supported)
        assert len(rows) == result["policies"][policy]["all"]["prs"]
        assert Decimal(result["policies"][policy]["all"]["review_usd"]) == Decimal(grade["review_costs"][policy]["review_usd"])
    return result


def prospective():
    score = load(LIVE/"score.json")
    intake = load(FIELD/"prospective/status.json")
    ledger = {r["id"]:r for r in load(FIELD/"prospective/ledger.json")}
    reviews = load(LIVE/"reviews.json")["prs"]
    if intake["as_of"] != score["intake_as_of"] or set(score["primary_eligible"]) - reviews.keys():
        raise ValueError("Intake and saved report refer to different snapshots. Rerun after the scoring cycle.")
    common = score["profiles"]["common"]
    rows = {}
    for pr, record in reviews.items():
        cells = [record["models"].get(m,{}).get(a,{}) for m in common["generators"] for a in ARMS]
        delivered = [c for c in cells if c.get("status") == "DELIVERED"]
        rows[pr] = dict(author=ledger[pr]["author_type"], complete=len(delivered)==len(cells),
                        comments=sum(c["findings_count"] for c in delivered))
    expected_comments = set(score["prs_with_any_returned_comment"])
    assert {p for p,r in rows.items() if r["comments"]} == expected_comments
    assert sum(r["delivered_cells"] for r in score["review_spending_all_verified"].values()) == sum(
        c["status"] == "DELIVERED" for record in reviews.values() for a in record["models"].values() for c in a.values())
    primary = set(score["primary_eligible"])
    matched = common["complete_primary"]["complete_prs"]
    costs_by_author = {}
    for model in common["generators"]:
        arms = {}
        for arm in ARMS:
            spend = {}
            for author in ("all", *sorted({rows[p]["author"] for p in matched})):
                money = sum((Decimal(str(reviews[p]["models"][model][arm]["usd"])) for p in matched
                             if author == "all" or rows[p]["author"] == author), Decimal(0))
                spend[author] = str(money)
            if matched:
                assert Decimal(spend["all"]) == Decimal(common["complete_primary"]["policies"][model+"/"+arm]["review_usd"])
            arms[arm] = spend
        costs_by_author[model] = arms
    result = dict(as_of=score["intake_as_of"], openings=score["openings"], pins=score["verified_pins"],
                  all_pins=by_author(rows,rows), eligible_primary=by_author(primary,rows),
                  common_panel_complete=by_author(common["complete_primary"]["complete_prs"],rows),
                  supplemental=by_author(set(rows)-primary,rows),
                  policy_results=common["complete_primary"]["policies"],
                  common_panel_review_usd_by_author=costs_by_author)
    return result


def main():
    results = dict(november=november(), prospective=prospective())
    inputs = [LIVE/"score.json", FIELD/"prospective/status.json", NOV/"llm-judging/summary.json",
              NOV/"replay/assignment.json", NOV/"coverage.json"]
    results["source_sha256"] = {str(p.relative_to(FIELD)):sha256(p.read_bytes()).hexdigest() for p in inputs}
    path = HERE/"field_readout.json"
    path.write_text(json.dumps(results, indent=2, sort_keys=True)+"\n")
    print(path)


if __name__ == "__main__":
    main()

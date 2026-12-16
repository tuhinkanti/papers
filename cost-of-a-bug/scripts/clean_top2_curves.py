"""Combine measured clean and defect cohort means over assumed deployment prevalence."""
import csv
import json
from pathlib import Path

from reprice_review_receipts import BENCH, PHOTOS, price

CLEAN = BENCH / "runs/clean_top2_16pr"
DEFECT = PHOTOS / "TraceCR-top2"


def read(path):
    return json.loads(path.read_text())


def costs(paths):
    prices = [price(path, read(path)) for path in paths]
    known = [r for r in prices if r is not None]
    return len(known), [sum(r[i] for r in known) / len(paths) for i in range(2)]


def main():
    plan = read(CLEAN/"plan.json")
    defect = read(DEFECT/"results.json")
    output = []
    for model in defect:
        metrics = defect[model]["per_pr"]
        for effort in ("low","high"):
            arm = "one_" + effort
            defect_dir = "low1" if effort == "low" else "high"
            clean_dirs = [CLEAN/pr.replace("#","__")/m/e for pr,m,e in plan["cells"]
                          if (m,e) == (model,effort)]
            assert len(clean_dirs) == 16 and len(metrics) == 23
            if not all((d/"delivery.json").is_file() for d in clean_dirs):
                raise SystemExit("Waiting for all 96 clean dispositions.")
            deliveries = [read(d/"delivery.json") for d in clean_dirs]
            valid = sum(r["valid_capped_delivery"] for r in deliveries)
            clean_comments = sum(r["comments"] or 0 for r in deliveries) / 16
            clean_count, clean_cost = costs([d/"result.json" for d in clean_dirs])
            defect_count, defect_cost = costs([DEFECT/"cells"/pr.replace("#","__")/model/defect_dir/"result.json"
                                               for pr in metrics])
            hits = sum(len(r[arm]["hits"]) for r in metrics.values()) / 23
            defect_comments = sum(r[arm]["comments"] for r in metrics.values()) / 23
            for percent in range(1,101):
                p = percent/100
                matches = 100*p*hits
                for basis,c,d in zip(("cache_mix","uncached"),clean_cost,defect_cost):
                    amount = 100*((1-p)*c + p*d)
                    output.append(dict(model=model,effort=effort,prevalence_percent=percent,
                        cost_basis=basis,clean_valid=valid,clean_priced=clean_count,defect_priced=defect_count,
                        complete_cost=(clean_count==16 or percent==100) and defect_count==23,
                        known_usd_per_100=round(amount,8),known_matches_per_100=round(matches,8),
                        known_usd_per_observed_match=round(amount/matches,8) if matches else None,
                        delivered_comments_per_100=round(100*((1-p)*clean_comments+p*defect_comments),5)))
    with (BENCH/"paper/clean_top2_prevalence.csv").open("w",newline="") as dest:
        writer=csv.DictWriter(dest,fieldnames=output[0].keys())
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    main()

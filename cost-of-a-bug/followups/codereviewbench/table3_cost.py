"""Reproduce the CodeReviewBench Table 3 cost comparison from the saved summary.

Run with Python 3.11+ from this folder. The input is results.json. The cost
column in Zhang et al., Table 3, is treated as total cost in USD for each
50-PR run. A different judge changes the counts, not the original reviews.
https://arxiv.org/html/2611.26942v1#S5
"""

import csv
import json
import sys
from pathlib import Path

COST = {"mra-openai": 87, "mra-mix": 491, "mra-claude": 408}
SNAPSHOTS = {
    "anthropic_claude-opus-4-5-20251101": (137, 50),
    "anthropic_claude-opus-5-5": (173, 66),
    "anthropic_claude-sonnet-5-5": (173, 66),
    "openai_gpt-6.2-sol": (173, 66),
}


def cost_rows(results):
    if set(results) != set(SNAPSHOTS):
        raise ValueError("Expected the four published judge snapshots")
    for judge, (total, serious) in SNAPSHOTS.items():
        entry = results[judge]
        labels = entry["references"]
        if entry["prs"] != 50 or (labels["all"], labels["high_or_critical"]) != (total, serious):
            raise ValueError(f"Unexpected PR or reference set for {judge}")
        for tool, cost in COST.items():
            row = entry["tools"][tool]
            all_hits = row["matched"]["all"]
            high_hits = row["matched"]["high_or_critical"]
            if not 0 <= high_hits <= min(all_hits, serious) or all_hits > total:
                raise ValueError(f"Inconsistent match counts for {judge} / {tool}")
            yield {
                "evaluation": judge,
                "configuration": tool,
                "prs": entry["prs"],
                "reported_cost_usd": cost,
                "references": total,
                "matches": all_hits,
                "usd_per_match": f"{cost / all_hits:.2f}" if all_hits else "",
                "high_or_critical_references": serious,
                "high_or_critical_matches": high_hits,
                "usd_per_high_or_critical_match": f"{cost / high_hits:.2f}" if high_hits else "",
                "reviews_above_two_finding_groups": row["prs_over_two"],
            }


if __name__ == "__main__":
    source = Path(__file__).with_name("results.json")
    rows = list(cost_rows(json.loads(source.read_text(encoding="utf-8"))))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

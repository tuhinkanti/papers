"""Compare F1 under the two precision rules in the public Validation Bench v0.1 CSV."""
import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("leaderboard-2026-12-27.csv")
HALF = D("0.005")  # The public percentages are rounded to two decimal places.


@dataclass(frozen=True)
class Row:
    name: str
    published: D
    strict: D
    strict_bounds: tuple
    attempts: int
    graded: int
    unjudged: int


def f1(r, p):
    return 2 * r * p / (r + p) if r + p else D(0)


def bounds(r, p):
    # F1 increases with either input, so the two corner values bound every result.
    return (
        f1(max(r - HALF, 0), max(p - HALF, 0)),
        f1(min(r + HALF, 100), min(p + HALF, 100)),
    )


def load(path):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        for t in csv.DictReader(source):
            name = (t["Reviewer"] + " " + t["Configuration"]).strip()
            if t["Dataset revision"] != "v0.1.0":
                raise ValueError(f"Unexpected dataset revision for {name}")
            r = D(t["Recall (%)"])
            p = D(t["Precision (%)"])
            s = D(t["Strict precision (%)"])
            actual = D(t["F1 (%)"])
            if not all(0 <= x <= 100 for x in (r, p, s, actual)):
                raise ValueError(f"Invalid percentage for {name}")
            low, high = bounds(r, p)
            if actual + HALF < low or actual - HALF > high:
                raise ValueError(f"Published F1 inconsistent with recall and judged precision for {name}")
            rows.append(Row(
                name=name, published=actual, strict=f1(r, s), strict_bounds=bounds(r, s),
                attempts=int(t["Attempts per PR"]), graded=int(t["Graded attempts"]),
                unjudged=int(t["Unjudged comments"]),
            ))
    if len(rows) < 2 or len({x.name for x in rows}) != len(rows):
        raise ValueError("Expected at least two distinct configurations and no duplicates")
    return rows


def compare(rows):
    """Count a reversal only when both orderings hold throughout the rounding intervals."""
    flips = []
    uncertain = 0
    ordered = sorted(rows, key=lambda x: (-x.published, x.name))
    for a, b in combinations(ordered, 2):
        if a.published - HALF <= b.published + HALF:
            uncertain += 1
        elif a.strict_bounds[1] < b.strict_bounds[0]:
            flips.append((a, b))
        elif b.strict_bounds[1] >= a.strict_bounds[0]:
            uncertain += 1
    return flips, uncertain


def summarize(rows, label):
    flips, uncertain = compare(rows)
    n = len(rows)
    print(f"{label} ({n} rows): {len(flips)}/{n * (n - 1) // 2} reversals, "
          f"{uncertain} pairs unresolved by rounding or ties")
    return flips


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=SNAPSHOT)
    parser.add_argument("--pairs", type=Path, help="Write the pairs that reverse order to a CSV.")
    args = parser.parse_args()
    rows = load(args.csv)
    flips = summarize(rows, "All")
    full = [r for r in rows if r.attempts == 3 and r.graded == 504]
    summarize(full, "Three attempts per PR and 504 graded attempts")
    summarize([r for r in full if r.unjudged == 0], "Same group with zero unjudged comments")
    if args.pairs:
        if args.pairs.resolve() == args.csv.resolve():
            raise ValueError("The output must differ from the input")
        with args.pairs.open("w", newline="", encoding="utf-8") as out:
            w = csv.writer(out, lineterminator="\n")
            w.writerow(["A leads on published F1", "B leads on strict F1", "A published", "B published",
                        "A strict", "B strict", "A attempts per PR", "B attempts per PR",
                        "A unjudged comments", "B unjudged comments"])
            for a, b in flips:
                w.writerow([a.name, b.name, f"{a.published:.2f}", f"{b.published:.2f}",
                            f"{a.strict:.2f}", f"{b.strict:.2f}", a.attempts, b.attempts,
                            a.unjudged, b.unjudged])


if __name__ == "__main__":
    main()

"""Recompute both ten-pass analyses from the included numeric review records."""
import argparse
import csv
from decimal import Decimal
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PASSES = range(1, 11)
BLOCKS = [(1, 1), (2, 4), (5, 10)]


def load(folder):
    reviews = {}
    metadata = {}
    with (folder / "reviews.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            pr, k = int(row["pr"]), int(row["pass"])
            n, comments = int(row["labels"]), int(row["comments"])
            cost, flag = Decimal(row["review_usd"]), int(row["source_flag"])
            if (pr < 1 or k not in PASSES or (pr, k) in reviews or n < 0 or comments < 0
                    or not cost.is_finite() or cost < 0 or flag not in (0, 1)
                    or metadata.setdefault(pr, (n, flag)) != (n, flag)):
                raise ValueError(f"Invalid or duplicate review at {pr}, pass {k}")

            def decode(field):
                ids = [int(s) for s in row[field].split()]
                if len(set(ids)) != len(ids) or any(x < 1 or x > n for x in ids):
                    raise ValueError(f"Invalid labels at {pr}, pass {k}")
                return {(pr, x) for x in ids}

            hits, strict = decode("hits"), decode("strict_hits")
            if not strict <= hits or (hits and not comments):
                raise ValueError(f"Inconsistent matches at {pr}, pass {k}")
            reviews[pr, k] = (comments, cost, hits, strict)
    if not reviews or len(reviews) != 10 * len(metadata):
        raise ValueError("Each PR requires exactly ten passes")
    return metadata, reviews


def summarize(metadata, reviews, view):
    prs = {pr for pr, (_, flag) in metadata.items() if view != "unflagged" or not flag}
    labels = sum(metadata[pr][0] for pr in prs)
    by_pass = {}
    for k in PASSES:
        rows = [reviews[p, k] for p in prs]
        by_pass[k] = (sum(r[0] for r in rows), sum(r[1] for r in rows),
                      set().union(*(r[3 if view == "strict" else 2] for r in rows)))

    def union(passes):
        return set().union(*(by_pass[k][2] for k in passes))

    def measure(i, j):
        window = range(i, j + 1)
        hits = union(window)
        earlier = union(range(1, i))
        new = hits - earlier
        usd = sum(by_pass[k][1] for k in window)
        count = sum(by_pass[k][0] for k in window)
        return dict(view=view, start=i, end=j, prs=len(prs), labels=labels,
                    distinct=len(hits), new=len(new), cumulative=len(hits | earlier),
                    prs_with_new=len({p for p, _ in new}), comments=count,
                    review_usd=f"{usd:.8f}",
                    usd_per_new=f"{usd / len(new):.9f}" if new else "",
                    comments_per_new=f"{count / len(new):.6f}" if new else "")

    blocks = [measure(i, j) for i, j in BLOCKS]
    passes = [measure(i, i) for i in PASSES]
    # Hold pass 1 fixed. Assign the same three repeat numbers to the early
    # block on every PR. Compare workload only, without repricing calls.
    wins = 0
    for early in combinations(range(2, 11), 3):
        late = set(range(2, 11)) - set(early)
        first = union([1])
        b, c = union(early), union(late)
        eb = sum(by_pass[k][0] for k in early)
        ec = sum(by_pass[k][0] for k in late)
        wins += bool(eb and ec and len(b - first) * ec > len(c - first - b) * eb)
    return blocks, passes, wins


def compare(path, rows, write):
    if write:
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    with path.open(newline="") as stream:
        if list(csv.DictReader(stream)) != [{k: str(x) for k, x in row.items()} for row in rows]:
            raise ValueError(f"Summary differs from review data in {path}")


def main(write=False):
    for name, expected in [("validation-bench", (168, 227, 0)), ("martian", (50, 66, 5))]:
        folder = ROOT / name
        meta, reviews = load(folder)
        if (len(meta), sum(n for n, _ in meta.values()), sum(f for _, f in meta.values())) != expected:
            raise ValueError(f"Unexpected cohort for {name}")
        all_blocks = []
        for view in ["primary", "strict"] + (["unflagged"] if expected[2] else []):
            blocks, passes, wins = summarize(meta, reviews, view)
            all_blocks.extend(blocks)
            if view == "primary":
                compare(folder / "passes.csv", passes, write)
                early, late = blocks[1:]
                ratio = (Decimal(late["review_usd"]) * early["new"]
                         / (Decimal(early["review_usd"]) * late["new"]))
                print(f"{name}: {len(reviews)} reviews, {sum(r[0] == 0 for r in reviews.values())} silent,"
                      f" {sum(r[0] for r in reviews.values())} comments, USD {sum(r[1] for r in reviews.values()):.8f}")
                print(f"  Late / early cost per new match = {ratio:.2f}x")
                print(f"  Early block finds more new labels per comment in {wins}/84 groupings")
            print(f"  {view} additions: {[r['new'] for r in blocks]}")
        compare(folder / "blocks.csv", all_blocks, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the summary CSVs")
    main(parser.parse_args().write)

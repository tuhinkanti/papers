"""Offline regression checks. Run with python3 -m unittest -v."""
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from verify import ROOT, load, summarize


class TestCosts(unittest.TestCase):
    def test_published_results(self):
        cases = [
            ("validation-bench", [21, 22, 11], [141, 440, 845], "11.05124616", [18, 20, 11], 34),
            ("martian", [20, 13, 6], [114, 329, 655], "1.14144360", [20, 12, 7], 30),
        ]
        for name, additions, comments, usd, strict, repeated in cases:
            with self.subTest(name=name):
                meta, rows = load(ROOT / name)
                blocks, passes, wins = summarize(meta, rows, "primary")
                self.assertEqual([r["new"] for r in blocks], additions)
                self.assertEqual([r["comments"] for r in blocks], comments)
                self.assertEqual(sum(Decimal(r["review_usd"]) for r in blocks), Decimal(usd))
                self.assertEqual(sum(additions), passes[-1]["cumulative"])
                self.assertEqual(blocks[-1]["distinct"] - blocks[-1]["new"], repeated)
                self.assertEqual(wins, 84)
                checked = summarize(meta, rows, "strict")[0]
                self.assertEqual([r["new"] for r in checked], strict)

    def test_repeats_and_prs_without_labels(self):
        meta = {1: (1, 0), 2: (1, 1), 3: (0, 0)}
        rows = {}
        for pr in meta:
            for k in range(1, 11):
                hits = {(pr, 1)} if pr != 3 and k in (1, 5) else set()
                rows[pr, k] = (3 if hits else 0, Decimal("0.01"), hits, set())
        blocks, _, _ = summarize(meta, rows, "primary")
        self.assertEqual(blocks[0]["new"], 2)
        self.assertEqual(blocks[2]["comments"], 6)
        self.assertEqual(blocks[2]["review_usd"], "0.18000000")
        self.assertEqual(blocks[2]["new"], 0)
        self.assertEqual(blocks[2]["usd_per_new"], "")
        subset, _, _ = summarize(meta, rows, "unflagged")
        self.assertEqual(subset[0]["new"], 1)
        self.assertEqual(subset[2]["review_usd"], "0.12000000")

    def test_incomplete_duplicate_and_invalid_rows_fail(self):
        header = "pr,pass,labels,comments,review_usd,hits,strict_hits,source_flag\n"
        with TemporaryDirectory() as d:
            path = Path(d) / "reviews.csv"
            for rows in ["1,1,1,1,0.1,1,,0\n", "1,1,1,1,0.1,1,,0\n" * 10,
                         "1,1,1,0,0.1,1,,0\n", "1,1,1,1,0.1,2,,0\n"]:
                path.write_text(header + rows)
                with self.assertRaises(ValueError):
                    load(path.parent)


if __name__ == "__main__":
    unittest.main()

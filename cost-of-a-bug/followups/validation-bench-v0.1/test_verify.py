"""Regression checks for the public snapshot and the rounding rule."""
import csv
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

import verify


class PrecisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = verify.load(verify.SNAPSHOT)

    def test_groups(self):
        full = [r for r in self.rows if r.attempts == 3 and r.graded == 504]
        complete = [r for r in full if r.unjudged == 0]
        for group, n, count in [(self.rows, 33, 54), (full, 30, 48), (complete, 21, 21)]:
            pairs, uncertain = verify.compare(group)
            self.assertEqual((len(group), len(pairs), uncertain), (n, count, 0))

    def test_astra(self):
        rows = {r.name: r for r in self.rows}
        high = rows["Codex Astra 6.3 · high"]
        xhigh = rows["Codex Astra 6.3 · xhigh"]
        self.assertEqual(verify.compare([high, xhigh]), ([(xhigh, high)], 0))
        self.assertEqual(xhigh.published - high.published, D("1.95"))
        self.assertEqual((round(high.strict, 2), round(xhigh.strict, 2)), (D("66.88"), D("64.74")))

    def test_independent_recalculation(self):
        # Compute both rankings from the input columns using reciprocal F1.
        with verify.SNAPSHOT.open(encoding="utf-8", newline="") as f:
            source = list(csv.DictReader(f))

        def ranking(precision):
            def inverse(row):
                return 1 / D(row["Recall (%)"]) + 1 / D(row[precision])

            return [r["Reviewer"] + " " + r["Configuration"] for r in sorted(source, key=inverse)]

        judged = ranking("Precision (%)")
        strict = ranking("Strict precision (%)")
        expected = {(a, b) for i, a in enumerate(judged) for b in judged[i + 1:]
                    if strict.index(a) > strict.index(b)}
        pairs, _ = verify.compare(self.rows[::-1])
        self.assertEqual({(a.name, b.name) for a, b in pairs}, expected)

    def test_rounding_and_ties(self):
        a, b = self.rows[:2]
        for other in (replace(b, published=a.published),
                      replace(b, published=a.published - D("0.01")),
                      replace(b, strict=a.strict, strict_bounds=a.strict_bounds)):
            self.assertEqual(verify.compare([a, other]), ([], 1))

    def test_saved_pairs(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "pairs.csv"
            subprocess.run([sys.executable, verify.__file__, "--pairs", str(out)],
                           check=True, capture_output=True)
            self.assertEqual(out.read_bytes(), verify.SNAPSHOT.with_name("reversals.csv").read_bytes())


if __name__ == "__main__":
    unittest.main()

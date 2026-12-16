"""Contract tests for the standalone demo, using only the standard library."""

import csv
import tempfile
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path

from demo import Row, export, fixture, periods, rate, shortlist


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(fixture())

    def test_complete_reproducible_panel(self):
        self.assertEqual(self.rows, list(fixture()))
        self.assertEqual(len(self.rows), 320)
        self.assertEqual(len({(r.page, r.date, r.query) for r in self.rows}), 320)
        page_days = Counter((r.page, r.date) for r in self.rows)
        self.assertEqual(len(page_days), 240)
        self.assertEqual(set(Counter(p for p, _ in page_days).values()), {80})

    def test_query_rates_are_stable_while_page_rate_falls(self):
        rates = {(r.query, rate(r.clicks, r.impressions)) for r in self.rows
                 if r.page == "/guides/trail-shoes"}
        self.assertEqual(rates, {("trail shoes for rocky terrain", Decimal("0.05")),
                                 ("running shoes", Decimal("0.01"))})
        self.assertEqual(list(periods(self.rows)), [
            (Decimal("0.80"), Decimal("0.042")),
            (Decimal("0.20"), Decimal("0.018")),
        ])

    def test_review_order_and_scores(self):
        expected = [("/collections/trail-shoes", 78400), ("/guides/trail-shoes", 77600)]
        self.assertEqual(shortlist(reversed(self.rows)), expected)

    def test_strict_cutoff(self):
        def sample(n):
            return shortlist([Row("2025-01-01", "q", "/a", 0, n, 4)])
        self.assertEqual(sample(60000), [])
        self.assertEqual(sample(60001), [("/a", 60001)])

    def test_equal_weight_per_day_after_aggregating_queries(self):
        rows = [Row("2025-01-01", "a", "/p", 100, 1000, 1),
                Row("2025-01-01", "b", "/p", 0, 9000, 2),
                Row("2025-01-02", "a", "/p", 2100, 70000, 1)]
        self.assertEqual(shortlist(rows), [("/p", 78400)])

    def test_numeric_rounding_and_invalid_counts(self):
        self.assertEqual(rate(1, 20000), Decimal("0.0001"))
        for counts in [(0, 0), (2, 1), (-1, 8)]:
            with self.assertRaises(ValueError):
                rate(*counts)

    def test_csv_contract_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "synthetic_gsc.csv"
            export(self.rows, path)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                export([], path)
            self.assertEqual(before, path.read_bytes())
            with path.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(reader.fieldnames, [
                    "date", "query", "page", "clicks", "impressions", "ctr", "position"
                ])
                records = list(reader)
            self.assertEqual(len(records), 320)
            for record in records:
                self.assertEqual(Decimal(record["ctr"]),
                                 rate(int(record["clicks"]), int(record["impressions"])))


if __name__ == "__main__":
    unittest.main()

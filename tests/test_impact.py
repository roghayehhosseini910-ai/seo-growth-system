"""Regression tests for the guide impact demo."""
import json
import unittest
from pathlib import Path

from demo import (GUIDE, SPECIFIC, conversion_rate, demo_data, fixture,
                  impact, outcomes, pooled)


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(fixture())
        self.data = demo_data(self.rows)

    def test_period_totals(self):
        a, b = self.data["windows"]
        for key, counts in [("page", (40000, 40000, 1680, 720)),
                            ("specific", (32000, 8000, 1600, 400)),
                            ("broad", (8000, 32000, 80, 320))]:
            self.assertEqual((a[key]["impressions"], b[key]["impressions"],
                              a[key]["clicks"], b[key]["clicks"]), counts)
        self.assertEqual((a["page"]["position"], b["page"]["position"]), (4.2, 7.8))
        self.assertEqual(self.data["effects"], dict(volume=0, mix=-960, within=0))

    def test_changes_in_volume_and_rates(self):
        rows = [r for r in self.rows if r.page == GUIDE]
        last = rows[-1]
        rows[-1] = last._replace(impressions=last.impressions+100, clicks=last.clicks+6)
        effects = impact(rows)["effects"]
        self.assertAlmostEqual(effects["volume"], 4.2)
        self.assertAlmostEqual(effects["within"], 5)
        self.assertAlmostEqual(sum(effects.values()), -954)

    def test_missing_group(self):
        with self.assertRaises(ValueError):
            impact([r for r in self.rows if r.query != SPECIFIC])

    def test_outcomes(self):
        for name, result in [("unknown", [None, None]), ("steady", [30, 30]),
                             ("loss", [30, 20]), ("gain", [30, 39])]:
            self.assertEqual([x["conversions"] for x in outcomes(name)], result)
        a, b = outcomes("loss")
        self.assertGreater(b["cvr"], a["cvr"])
        self.assertEqual(b["broad"], [290, 4])

    def test_unavailable_vs_zero(self):
        for pair in [(None, None), (0, 0), (12, None), (None, 2)]:
            self.assertIsNone(conversion_rate(*pair))
        self.assertEqual(conversion_rate(12, 0), 0)
        for pair in [(5, 6), (-1, 0), (0, 1), (10, -1), (2, 0.5)]:
            with self.assertRaises(ValueError):
                conversion_rate(*pair)

    def test_segments_reconcile(self):
        for i, window in enumerate(self.data["windows"]):
            for q in ["specific", "broad"]:
                group = [r for r in self.data["segments"] if r["query"] == q]
                volume = sum(r["impressions"][i] for r in group)
                self.assertEqual(volume, window[q]["impressions"])
                total = sum(r["position"][i]*r["impressions"][i] for r in group)
                self.assertEqual(total / volume, window[q]["position"])
        self.assertAlmostEqual(pooled(self.rows[:2])["position"], 4.2)

    def test_browser_data_matches_python(self):
        html = (Path(__file__).resolve().parents[1] / "GrowPilot_Impact.html").read_text(
            encoding="utf-8")
        raw = html.split('id="fixture">', 1)[1].split('</script>', 1)[0]
        self.assertEqual(json.loads(raw), self.data)

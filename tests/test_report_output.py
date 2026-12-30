"""Check the text a reader sees in the synthetic CLI report.

These are regression checks for the demo's fixed wording and numbers.
They do not judge arbitrary prose or validate the effect of a title edit.
"""
import sys
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from demo import BROAD, DAYS, GUIDE, SPECIFIC, START, fixture, main


def render(*args):
    with patch.object(sys, "argv", ["demo.py", *args]), redirect_stdout(StringIO()) as output:
        main()
    return " ".join(output.getvalue().split())


class ReportOutputTests(unittest.TestCase):
    def test_periods_are_not_swapped(self):
        report = render()
        self.assertIn("Days 01-40 specific share 80% page CTR 4.2%", report)
        self.assertIn("Days 41-80 specific share 20% page CTR 1.8%", report)
        self.assertIn("clicks 1,680 -> 720 CTR 4.2% -> 1.8%", report)
        self.assertIn("volume +0, mix -960, within +0", report)

    def test_query_mix_warning_survives_numeric_edits(self):
        # Correct totals alone must not satisfy this check.
        for scenario in ("unknown", "steady", "loss", "gain"):
            with self.subTest(scenario=scenario):
                report = render("--scenario", scenario)
                self.assertIn("Both query CTRs held steady at 5% and 1%.", report)
                self.assertIn("Check the mix before editing.", report)

    def test_default_does_not_invent_conversions(self):
        report = render()
        self.assertIn("conversion rates: unknown in both periods.", report)
        self.assertIn("Check qualified inquiries before judging business impact.", report)
        self.assertNotIn("Change in converting sessions:", report)
        self.assertNotIn("SIMULATION ONLY", report)

    def test_simulations_label_their_limits(self):
        for scenario, delta in (("steady", 0), ("loss", -10), ("gain", 9)):
            with self.subTest(scenario=scenario):
                report = render("--scenario", scenario)
                self.assertIn(f"SIMULATION ONLY | {scenario} |", report)
                self.assertIn(f"Change in converting sessions: {delta:+d}.", report)
                self.assertIn("No causal attribution.", report)


def with_daily_changes(specific=0, broad=0):
    """Change only guide clicks in the second half of our synthetic panel."""
    start = (START + timedelta(days=DAYS // 2)).isoformat()
    adjustments = {SPECIFIC: specific, BROAD: broad}
    rows = [r._replace(clicks=r.clicks + adjustments[r.query])
            if r.page == GUIDE and r.date >= start else r for r in fixture()]
    with patch("demo.fixture", return_value=rows):
        return render()


class QueryReviewTests(unittest.TestCase):
    def test_unchanged_queries_explain_the_guide(self):
        report = render()
        self.assertIn("CTR at previous query rates: 1.80%", report)
        self.assertIn("mix -2.40 pp, within +0.00 pp", report)

    def test_falling_broad_rate_requires_review(self):
        # Four fewer clicks on each of 40 days, with the same impressions.
        report = with_daily_changes(broad=-4)
        self.assertNotIn("Both query CTRs held steady", report)
        self.assertIn("clicks 1,680 -> 560", report)
        self.assertIn("mix -2.40 pp, within -0.40 pp", report)
        self.assertIn("Review CTR changes for: broad.", report)
        self.assertIn("These figures cannot establish a title effect.", report)

    def test_offsetting_changes_do_not_look_stable(self):
        report = with_daily_changes(specific=1, broad=-1)
        self.assertNotIn("Both query CTRs held steady", report)
        self.assertIn("clicks 1,680 -> 720", report)
        self.assertIn("mix -2.40 pp, within +0.00 pp", report)
        self.assertIn("Review CTR changes for: specific, broad.", report)

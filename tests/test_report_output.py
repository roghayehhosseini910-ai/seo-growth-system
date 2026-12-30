"""Check the text a reader sees in the synthetic CLI report.

These are regression checks for the demo's fixed wording and numbers.
They do not judge arbitrary prose or validate the effect of a title edit.
"""
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from demo import main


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

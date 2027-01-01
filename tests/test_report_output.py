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

from demo import BROAD, DAYS, GUIDE, SPECIFIC, START, fixture, main, show_impact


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


def guide_report(rows, **options):
    with redirect_stdout(StringIO()) as output:
        show_impact(rows, "unknown", **options)
    return " ".join(output.getvalue().split())


class EvidenceBoundaryTests(unittest.TestCase):
    # Independent control totals for the two 40-day windows in fixture().
    totals = ((1680, 40000), (720, 40000))

    def setUp(self):
        self.rows = list(fixture())

    def test_fractional_rank_preserves_the_breakdown(self):
        rows = [r._replace(position=2.5) if r.query == SPECIFIC else r for r in self.rows]
        report = guide_report(rows, page_totals=self.totals, comparable=True)
        self.assertIn("position 2.5 -> 2.5", report)
        self.assertIn("volume +0, mix -960, within +0", report)
        self.assertIn("These figures cannot establish a title effect.", report)

    def test_bad_rank_blocks_advice_even_when_counts_match(self):
        for rank in (None, True, "3", 0, -1, 0.5, float("nan"), float("inf")):
            with self.subTest(rank=rank):
                rows = self.rows.copy()
                rows[0] = rows[0]._replace(position=rank)
                report = guide_report(rows, page_totals=self.totals, comparable=True)
                self.assertIn("Observed page clicks: 1,680 -> 720", report)
                self.assertIn("Breakdown withheld", report)
                self.assertIn("position", report)
                self.assertIn("Human review required", report)
                self.assertNotIn("Click change by component", report)
                self.assertNotIn("before editing", report)

    def test_cli_labels_the_observed_population(self):
        self.assertIn("Matched queries only", render())
        self.assertNotIn("Page breakdown", render())

    def test_complete_counts_allow_page_arithmetic(self):
        report = guide_report(self.rows, page_totals=self.totals, comparable=True)
        self.assertIn("Page breakdown", report)
        self.assertIn("volume +0, mix -960, within +0", report)
        self.assertIn("These figures cannot establish a title effect.", report)

    def test_one_missing_day_does_not_change_the_page_totals(self):
        last_day = (START + timedelta(days=DAYS - 1)).isoformat()
        rows = [r for r in self.rows if r.date != last_day]
        report = guide_report(rows, page_totals=self.totals, comparable=True)
        self.assertIn("Observed page clicks: 1,680 -> 720", report)
        self.assertIn("Matched queries only", report)
        self.assertIn("clicks 1,680 -> 702", report)
        self.assertIn("volume -42, mix -936, within +0", report)
        self.assertIn("Both query CTRs held steady", report)
        self.assertNotIn("Page breakdown", report)

    def test_each_count_in_each_window_is_required(self):
        for period in (0, 1):
            for field in (0, 1):
                totals = [list(pair) for pair in self.totals]
                totals[period][field] += 1
                with self.subTest(period=period, field=field):
                    report = guide_report(self.rows, page_totals=totals, comparable=True)
                    self.assertIn("Matched queries only", report)
                    self.assertNotIn("Page breakdown", report)

    def test_totals_do_not_prove_comparability_or_replace_missing_queries(self):
        subset = [r for r in self.rows if r.query != BROAD]
        for rows, comparable in ((self.rows, False), (subset, True)):
            with self.subTest(comparable=comparable):
                report = guide_report(rows, page_totals=self.totals, comparable=comparable)
                self.assertIn("Observed page clicks: 1,680 -> 720", report)
                self.assertIn("Breakdown withheld", report)
                self.assertNotIn("mix -960", report)
                self.assertNotIn("held steady", report)

    def test_experiment_is_a_proposal_only(self):
        action = "Compare two guide headings in a controlled test."
        report = guide_report(self.rows, comparable=True, recommendation=action)
        self.assertIn(action, report)
        self.assertIn("These figures cannot establish a title effect.", report)
        self.assertNotIn("Human review required", report)

    def test_correct_numbers_cannot_clear_unreviewed_copy(self):
        claim = "A new heading explains all the lost traffic."
        for draft in (claim, "Check the mix before editing. " + claim, "Maybe.", ""):
            with self.subTest(draft=draft):
                report = guide_report(self.rows, comparable=True, recommendation=draft)
                self.assertIn("clicks 1,680 -> 720", report)
                self.assertIn("These figures cannot establish a title effect.", report)
                self.assertIn("Human review required", report)
                self.assertNotIn(claim, report)

    def test_complete_panel_has_no_unmatched_traffic(self):
        report = guide_report(self.rows, page_totals=self.totals, comparable=True)
        self.assertIn("Matched impression coverage: 100.00% -> 100.00%", report)
        self.assertIn("Page breakdown", report)
        self.assertNotIn("Page attribution undetermined", report)

    def test_missing_blocks_leave_a_measurable_gap(self):
        # Omit the first five and last ten days from the query export only.
        first = (START + timedelta(days=5)).isoformat()
        stop = (START + timedelta(days=DAYS - 10)).isoformat()
        rows = [r for r in self.rows if first <= r.date < stop]
        report = guide_report(rows, page_totals=self.totals, comparable=True)
        self.assertIn("Matched impression coverage: 87.50% -> 75.00%", report)
        self.assertIn("Unmatched clicks: 210 -> 180", report)
        self.assertIn("unmatched impressions: 5,000 -> 10,000", report)
        self.assertIn("Page attribution undetermined", report)
        self.assertIn("Both query CTRs held steady", report)
        self.assertNotIn("Page breakdown", report)

    def test_impossible_remainders_stop_the_review(self):
        # Excess observed counts and two clicks on one remaining impression.
        for pair in ((719, 40000), (720, 39999), (722, 40001)):
            with self.subTest(pair=pair):
                report = guide_report(self.rows, page_totals=(self.totals[0], pair),
                                      comparable=True)
                self.assertIn("Breakdown withheld", report)
                self.assertIn("Human review required", report)
                self.assertNotIn("Matched impression coverage", report)
                self.assertNotIn("Click change by component", report)
                self.assertNotIn("Check the mix before editing", report)

    def test_one_extra_impression_cannot_round_to_full_coverage(self):
        controls = (self.totals[0], (720, 40001))
        report = guide_report(self.rows, page_totals=controls, comparable=True)
        self.assertIn("Matched impression coverage: 100.00% -> <100%", report)
        self.assertIn("Unmatched clicks: 0 -> 0", report)
        self.assertIn("Page attribution undetermined", report)
        self.assertNotIn("Page breakdown", report)

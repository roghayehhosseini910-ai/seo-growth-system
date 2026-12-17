"""Regression checks. Run with python -m unittest discover -s ml from the root."""

import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from validation import CTR, FEATURES, HORIZON, NUMERIC, POSITION, evaluate, read_panel, split_before

HERE = Path(__file__).parent
ENGINE = runpy.run_path(str(HERE / "decision-engine.py"))


def panel():
    dates = pd.date_range("2025-01-01", periods=80)
    data = pd.DataFrame(dict(page="/guide", date=dates, label_date=dates + HORIZON,
                             **{col: 0.1 for col in NUMERIC}))
    data[CTR] = data.index % 2
    data[POSITION] = 1 - data[CTR]
    return data


class ValidationTests(unittest.TestCase):
    def test_strict_boundary(self):
        df = panel()
        start = df.date.iloc[20]
        train = split_before(df, start)
        self.assertEqual(len(train), 6)
        self.assertLess(train.label_date.max(), start)

    def test_rolling_tests_are_disjoint_and_forward_only(self):
        reports, pred = evaluate(panel(), CTR)
        self.assertEqual(len(reports), 3)
        self.assertFalse(pred.duplicated(["page", "date"]).any())
        for report in reports:
            self.assertLess(report["last_label"], report["start"])
            self.assertEqual(report["purged"], 14)

    def test_corrupted_label_date_fails_closed(self):
        df = panel()
        df.loc[0, "label_date"] += pd.Timedelta(days=1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            df.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "14 calendar"):
                read_panel(path, CTR)

    def test_future_and_alternate_targets_cannot_be_features(self):
        df = panel().assign(ctr_t_plus_14=1, pos_t_plus_14=2, mystery_future=3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.csv"
            df.to_csv(path, index=False)
            for target in [CTR, POSITION]:
                selected = read_panel(path, target)
                self.assertEqual(set(selected), set(FEATURES + ["date", "label_date", target]))
                self.assertTrue(set(FEATURES).isdisjoint({CTR, POSITION, "label_date"}))

    def test_one_class_is_not_reported_as_perfect(self):
        df = panel()
        df[CTR] = 0
        with self.assertRaisesRegex(ValueError, "No valid"):
            evaluate(df, CTR)

    def test_signed_contributions_and_order(self):
        df = pd.DataFrame(dict(page=list("dcba"), date="2025-03-01", target=CTR,
                               prediction_proba=[0.1, 0.55, 0.75, 0.9],
                               shap__ctr_delta_7d=-1.2, shap__clicks=0.1))
        ranked = ENGINE["rank"](df)
        self.assertEqual([r["priority"] for r in ranked], ["HIGH", "HIGH", "MED", "LOW"])
        self.assertEqual([r["page"] for r in ranked], list("abcd"))
        self.assertEqual(ranked[0]["top_signals"][0]["shap"], -1.2)
        for value in [-0.1, 1.1, float("nan")]:
            with self.assertRaises(ValueError):
                ENGINE["priority"](value)

    @unittest.skipUnless(os.getenv("GP_INTEGRATION"), "Requires SHAP")
    def test_large_snapshot_has_no_500_row_limit(self):
        from validation import fit
        explain = runpy.run_path(str(HERE / "explain-model.py"))["explain"]
        history = panel()
        model = fit(history, CTR)
        model.gp_background_ = history[FEATURES]
        model.gp_as_of_ = "2026-01-01"
        model.gp_target_ = CTR
        batch = pd.concat([history.iloc[[0]]] * 507, ignore_index=True)
        batch["date"] = pd.Timestamp(model.gp_as_of_)
        batch["page"] = [f"/page/{i}" for i in range(len(batch))]
        result = explain(model, batch)
        self.assertEqual(result.page.tolist(), batch.page.tolist())

    @unittest.skipUnless(os.getenv("GP_INTEGRATION"), "Requires a completed demo run")
    def test_fixture_contract(self):
        root = Path(os.getenv("ARTIFACTS_DIR", "/data/artifacts"))
        report = json.loads((root / "metrics.json").read_text())
        self.assertEqual([f["test"] for f in report["folds"]], [24, 27, 36])
        self.assertEqual(report["folds"][-1]["train"], 99)
        for fold in report["folds"]:
            self.assertLess(fold["last_label"], fold["start"])
            self.assertEqual(fold["purged"], 42)
        self.assertLess(report["latest_training_label"], report["as_of"])
        self.assertEqual(report["n_test"], 87)
        out = pd.read_csv(root / "shap_predictions_sample.csv")
        self.assertEqual(out.page.nunique(), 3)
        self.assertEqual(out.date.unique().tolist(), ["2025-03-21"])

"""Evaluate past forecasts, then fit a separate model for the latest snapshot."""

import json
import os
from pathlib import Path

import joblib
from sklearn.metrics import brier_score_loss

from validation import CTR, FEATURES, day, evaluate, fit, read_panel, split_before


def main():
    source = Path(os.getenv("DATA_PATH", "/data/ml_training.csv"))
    root = Path(os.getenv("ARTIFACTS_DIR", source.parent / "artifacts"))
    current_path = Path(os.getenv("CURRENT_PATH", source.with_name("ml_current.csv")))
    target = os.getenv("TARGET_COL", CTR)
    df = read_panel(source, target)
    current = read_panel(current_path)
    as_of = current.date.iloc[0]
    if df.label_date.max() > as_of:
        raise ValueError("Current snapshot is older than the training export")
    reports, pred = evaluate(df, target)
    mature = split_before(df, as_of)
    model = fit(mature, target)
    # Uniform sample without replacement, independent of input CSV order.
    background = mature[FEATURES].sample(n=min(300, len(mature)), random_state=42)
    model.gp_background_ = background
    model.gp_as_of_ = day(as_of)
    model.gp_target_ = target
    metrics = dict(
        target_col=target, as_of=day(as_of), n_rows_total=len(df),
        production_train=len(mature), latest_training_label=day(mature.label_date.max()),
        n_current=len(current), n_test=len(pred), folds=reports,
        brier=float(brier_score_loss(pred.y_true, pred.y_proba)),
        baseline_brier=float(brier_score_loss(pred.y_true, pred.baseline)),
    )
    root.mkdir(exist_ok=True, parents=True)
    joblib.dump(model, root / "logistic_model.joblib")
    (root / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n")
    pred.to_csv(root / "walk_forward_predictions.csv", index=False)
    pred.tail(200).to_csv(root / "predictions_sample.csv", index=False)
    print(json.dumps(metrics, allow_nan=False))


if __name__ == "__main__":
    main()

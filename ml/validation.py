"""Calendar-based validation for page-level forecasts."""

from math import ceil

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

HORIZON = pd.Timedelta(days=14)
CTR = "label_ctr_uplift_14d"
POSITION = "label_pos_uplift_14d"
NUMERIC = """
clicks impressions ctr avg_position ctr_7d_ago pos_7d_ago impr_7d_ago clicks_7d_ago
ctr_delta_7d pos_improve_7d impr_delta_7d clicks_delta_7d ctr_ma_7d pos_ma_7d
impr_ma_7d clicks_ma_7d ctr_vol_7d pos_vol_7d
""".split()
FEATURES = ["page", *NUMERIC]


def read_panel(path, target=None):
    if target not in (None, CTR, POSITION):
        raise ValueError(f"Unknown target: {target}")
    df = pd.read_csv(path, dtype={"page": str})
    required = FEATURES + ["date"] + (["label_date", target] if target else [])
    missing = set(required) - set(df)
    if missing:
        raise ValueError(f"Regenerate SQL exports. Missing columns: {sorted(missing)}")
    df = df[required].copy()
    if df.empty or df.isna().any().any():
        raise ValueError(f"No complete panel in {path}. Check coverage and exact lags.")
    for key in (["date", "label_date"] if target else ["date"]):
        df[key] = pd.to_datetime(df[key], format="%Y-%m-%d", errors="raise")
    if df.duplicated(["page", "date"]).any():
        raise ValueError("Duplicate page and date")
    df[NUMERIC] = df[NUMERIC].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(df[NUMERIC]).all().all():
        raise ValueError("Non-finite features")
    if not df.ctr.between(0, 1, inclusive="right").all() or (df.impressions <= 0).any():
        raise ValueError("A positive CTR and impression count are required")
    if target:
        if not (df.label_date == df.date + HORIZON).all():
            raise ValueError("Labels must refer to exactly 14 calendar days later")
        if not df[target].isin([0, 1]).all():
            raise ValueError("Non-binary target")
    elif df.date.nunique() != 1:
        raise ValueError("Current scoring requires a single snapshot date")
    return df.sort_values(["date", "page"]).reset_index(drop=True)


def fit(train, target):
    if train[target].nunique() != 2:
        raise ValueError("Need both classes in mature history. Supply more observations.")
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), ["page"]),
        ("num", StandardScaler(), NUMERIC)
    ])
    # Retain empirical prevalence. Scores still require out-of-time calibration checks.
    pipe = make_pipeline(prep, LogisticRegression(max_iter=2000))
    return pipe.fit(train[FEATURES], train[target])


def split_before(df, start):
    """Exclude outcomes on the first forecast date as well as future outcomes."""
    return df[(df.date < start) & (df.label_date < start)]


def folds(df):
    # Split by distinct dates to keep every page on the same side of each boundary.
    dates = pd.DatetimeIndex(df.date.unique()).sort_values()
    n = len(dates)
    middle, last = ceil(n / 2), n - ceil(n / 5)
    boundaries = [middle, (middle + last) // 2, last, n]
    for left, right in zip(boundaries, boundaries[1:]):
        if left >= right:
            continue
        test = df[df.date.isin(dates[left:right])]
        yield split_before(df, dates[left]), test


def day(stamp):
    return stamp.date().isoformat()


def evaluate(df, target):
    reports, predictions = [], []
    for index, (train, test) in enumerate(folds(df), 1):
        start = test.date.min()
        report = dict(fold=index, start=day(start), end=day(test.date.max()),
                      train=len(train), test=len(test),
                      purged=int((df.date < start).sum()) - len(train))
        reports.append(report)
        if train[target].nunique() != 2:
            report["skipped"] = "Insufficient mature history or one training class"
            continue
        if train.label_date.max() >= start:
            raise ValueError("Training labels overlap evaluation")
        model = fit(train, target)
        y = test[target]
        score = model.predict_proba(test[FEATURES])[:, 1]
        base = np.full(len(test), train[target].mean())
        report.update(last_label=day(train.label_date.max()),
                      prevalence=float(y.mean()), brier=float(brier_score_loss(y, score)),
                      baseline_brier=float(brier_score_loss(y, base)),
                      roc_auc=float(roc_auc_score(y, score)) if y.nunique() == 2 else None,
                      average_precision=float(average_precision_score(y, score))
                      if y.nunique() == 2 else None)
        predictions.append(test[["page", "date"]].assign(
            fold=index, y_true=y, y_proba=score, y_pred=(score >= 0.5).astype(int),
            baseline=base))
    if not predictions:
        raise ValueError(f"No valid walk-forward folds: {reports}")
    return reports, pd.concat(predictions, ignore_index=True)

"""Explain every eligible page on the current date using a training-only baseline."""

import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
from scipy import sparse
from scipy.special import expit

from validation import FEATURES, day, read_panel


def dense(matrix):
    return matrix.toarray() if sparse.issparse(matrix) else np.asarray(matrix)


def explain(model, snapshot, batch_size=128):
    if day(snapshot.date.iloc[0]) != model.gp_as_of_:
        raise ValueError("Model and snapshot dates differ. Retrain before scoring.")
    prep, clf = model.steps[0][1], model.steps[1][1]
    reference = prep.transform(model.gp_background_)
    # Linear SHAP under feature independence needs only the reference mean.
    center = np.asarray(reference.mean(axis=0)).reshape(1, -1)
    explainer = shap.LinearExplainer(clf, center)
    names = list(prep.get_feature_names_out())
    # Group page indicators so the explanation table stays small as pages grow.
    n_page = len(prep.named_transformers_["cat"].categories_[0])
    columns = ["cat__page", *names[n_page:]]
    frames = []
    for left in range(0, len(snapshot), batch_size):
        batch = snapshot.iloc[left:left + batch_size]
        x = dense(prep.transform(batch[FEATURES]))
        result = explainer(x)
        values = np.column_stack((result.values[:, :n_page].sum(axis=1),
                                  result.values[:, n_page:]))
        prob = clf.predict_proba(x)[:, 1]
        recovered = expit(np.asarray(result.base_values).reshape(-1) + values.sum(axis=1))
        np.testing.assert_allclose(recovered, prob, atol=1e-8, rtol=1e-7)
        frame = batch[["page", "date"]].reset_index(drop=True).copy()
        frame["prediction_proba"] = prob
        frame["target"] = model.gp_target_
        frame["base_log_odds"] = np.asarray(result.base_values).reshape(-1)
        for i, feature in enumerate(columns):
            frame["shap__" + feature] = values[:, i]
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def main():
    source = Path(os.getenv("DATA_PATH", "/data/ml_training.csv"))
    root = Path(os.getenv("ARTIFACTS_DIR", source.parent / "artifacts"))
    current = read_panel(os.getenv("CURRENT_PATH", source.with_name("ml_current.csv")))
    model = joblib.load(root / "logistic_model.joblib")
    out = explain(model, current)
    importance = out.filter(regex="^shap__").abs().mean().sort_values(ascending=False)
    importance.index = importance.index.str.removeprefix("shap__")
    importance.rename_axis("feature").to_csv(root / "shap_feature_importance.csv",
                                            header=["mean_abs_shap"])
    out.to_csv(root / "shap_predictions_sample.csv", index=False)
    print(f"Verified SHAP additivity for {len(out)} current pages on {model.gp_as_of_}")


if __name__ == "__main__":
    main()

"""Rank model scores for review. A forecast is not an intervention effect."""

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

ORDER = {"HIGH": 0, "MED": 1, "LOW": 2}


def priority(score):
    if not 0 <= score <= 1:
        raise ValueError("Expected a finite score between 0 and 1")
    return "HIGH" if score >= 0.75 else "MED" if score >= 0.55 else "LOW"


def review(feature):
    if "ctr" in feature:
        return "Compare CTR within stable query, position and device segments."
    if "position" in feature or "pos_" in feature:
        return "Check ranking changes by query and competing URLs."
    if "impr" in feature:
        return "Check query mix, search demand and indexing coverage."
    if "click" in feature:
        return "Separate changes in impressions from changes in CTR."
    return "Inspect the page baseline and search intent before suggesting an edit."


def rank(df):
    cols = sorted(c for c in df if c.startswith("shap__"))
    if df.empty or not cols or not np.isfinite(df[cols].to_numpy(dtype=float)).all():
        raise ValueError("Missing or non-finite SHAP values")
    if df.duplicated(["page", "date"]).any() or df.date.nunique() != 1:
        raise ValueError("Expected one snapshot and one row per page")
    records = []
    for row in df.to_dict("records"):
        score = float(row["prediction_proba"])
        strongest = sorted(cols, key=lambda c: -abs(row[c]))[:3]
        signals = [{"feature": c.removeprefix("shap__"), "shap": float(row[c])}
                   for c in strongest if row[c] != 0]
        actions = list(dict.fromkeys(review(s["feature"]) for s in signals))
        records.append(dict(page=row["page"], date=row["date"], target=row["target"],
                            prediction_proba=score, priority=priority(score),
                            recommended_actions=actions or [review("")], top_signals=signals))
    return sorted(records, key=lambda r: (ORDER[r["priority"]], -r["prediction_proba"],
                                          r["page"]))


def flatten(record):
    flat = {k: record[k] for k in ("page", "date", "prediction_proba", "priority")}
    for i in range(3):
        actions = record["recommended_actions"]
        flat[f"action_{i+1}"] = actions[i] if i < len(actions) else None
    for i in range(3):
        signals = record["top_signals"]
        signal = signals[i] if i < len(signals) else {}
        flat[f"signal_{i+1}_feature"] = signal.get("feature")
        flat[f"signal_{i+1}_shap"] = signal.get("shap")
    return flat


def main():
    data = Path(os.getenv("DATA_PATH", "/data/ml_training.csv")).parent
    root = Path(os.getenv("ARTIFACTS_DIR", data / "artifacts"))
    dest = Path(os.getenv("DECISIONS_DIR", data / "decisions"))
    rows = rank(pd.read_csv(root / "shap_predictions_sample.csv", dtype={"page": str}))
    dest.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(map(flatten, rows)).to_csv(dest / "seo_actions_summary.csv", index=False)
    with (dest / "seo_actions_details.jsonl").open("w", encoding="utf-8") as stream:
        for record in rows:
            print(json.dumps(record, ensure_ascii=False, allow_nan=False), file=stream)
    print(f"Ranked {len(rows)} pages for review")


if __name__ == "__main__":
    main()

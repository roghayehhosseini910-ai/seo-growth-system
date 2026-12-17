# Forecast validation

The default question is whether a page’s click-through rate (CTR) will be at least 1.05 times its current value on the date exactly 14 calendar days later. This is a relative increase. The model cannot estimate the causal effect of a specific edit.

## Data contract

Run the SQL steps before training. The [features](../sql/11-feature-engineering.sql) require a complete seven-day window and a measurement exactly seven days earlier. The [exports](../sql/10-ml-training-dataset.sql) exclude zero baselines, where relative CTR uplift is undefined. They use the daily view's four-decimal CTR.

- `ml_training.csv` contains labeled history with explicit outcome dates. A missing target day removes that example. The allowlist in [validation.py](validation.py) excludes outcomes, keys other than page, and both labels from the predictors.
- `ml_current.csv` contains eligible pages on the newest date in the source. It needs no future data. Check that the source date is complete before acting on the output. The code does not infer Search Console freshness.
- Rebuild older CSVs and model artifacts before running the new scripts. Keep exported data and fitted models private. Only load models from a trusted local training run.

## Evaluation

Three expanding training windows precede disjoint evaluation periods when there is sufficient history. Windows are based on unique dates, so every page from the same date stays together. Each fit learns its own preprocessing. Training requires both classes and **label date strictly before the first test date**. Unusable folds are recorded. The run stops if none are valid.

For each fold, the baseline predicts the positive rate of its mature training set. Compare Brier scores on the same held-out observations. Lower is better. ROC AUC and average precision are omitted as numeric scores for single-class test periods. The combined Brier score weights each evaluated page-day equally. Adjacent forecasts can be correlated.

| Synthetic example | Training rows after purge | Excluded rows | Held-out rows |
| --- | ---: | ---: | ---: |
| Feb 7–14, 2025 | 48 | 42 | 24 |
| Feb 15–23, 2025 | 72 | 42 | 27 |
| Feb 24–Mar 7, 2025 | 99 | 42 | 36 |

The original last split used 141 training rows. Of those, 42 required outcomes unavailable at the forecast boundary. The revised split keeps the same 36 test rows. The example tests the method only. It cannot establish performance on a live site.

## Current scoring

After evaluation a separate, unweighted logistic regression is fitted with mature history preceding the scoring date. For the demo, 174 rows qualify for the March 21 fit. All three current pages are explained. The training sample supplies the linear SHAP reference mean, with a fixed seed and at most 300 background rows. The scoring batch size limits memory, never the number of pages.

Contributions are signed changes in log odds under an independent-feature assumption. One-hot page contributions are combined. Every row must reconstruct the model score after applying the sigmoid. Related features can share attribution. A large contribution is a prompt for investigation.

The CSV and JSONL rank HIGH (at least 0.75), MED (at least 0.55) and LOW in that order, then by descending score and page. These are review bands for the predicted event. They are not calibrated business thresholds or estimates of incremental clicks.

## Audit files

- `artifacts/metrics.json` contains boundaries, excluded counts, prevalence and per-period scores.
- `artifacts/walk_forward_predictions.csv` contains all out-of-time predictions and their baselines.
- `artifacts/shap_predictions_sample.csv` retains its earlier name and now contains all eligible pages on the scoring date.
- `decisions/seo_actions_summary.csv` and `decisions/seo_actions_details.jsonl` contain the same ordered set of current pages.

Run `python -m unittest discover -s ml -v` with the ML dependencies installed. The [integration workflow](../.github/workflows/smoke.yml) also runs the database gap checks and sets `GP_INTEGRATION=1` after the demo pipeline completes.

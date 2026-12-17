# GrowPilot AI validation

Run these commands from the repository root with Python 3.10 or later. They need no account, network access or third-party packages.

```sh
python demo.py
python -m unittest discover -s tests -v
```

[The tests](test_demo.py) cover the synthetic panel, per-query rates, page scores, the strict impression cutoff, aggregation order, rounding and CSV safety. They exercise a small Python reference implementation. The database check below tests the SQL separately.

## Expected results

| Check | Expected value |
| --- | --- |
| Synthetic input | 320 rows, 3 pages, 80 dates |
| Aggregated page history | 240 page-days |
| Page review rule | 78,400 for the collection and 77,600 for the guide |
| Boundary case | The sizing page has exactly 60,000 impressions and is excluded |
| Training dataset | 177 rows with complete history and exact 14-day outcomes |
| Forward validation | 87 held-out page-days over three periods, with zero training labels dated on or after each period starts |
| Latest snapshot | 3 eligible pages, scored separately from the historical examples |

## Integration checks

The GitHub Actions smoke test uses a disposable PostgreSQL 15 container. It loads the synthetic input, executes the SQL pipeline and checks the deterministic page rule twice. It filters by reason code because the separate training-action generator adds randomized rows. It runs the model, SHAP and decision scripts and checks output counts and probability ranges.

This checks that the stages work together. Synthetic examples cannot establish predictive accuracy or the effect of SEO interventions. PowerShell failure handling uses a simulated Docker command on Linux. A full Windows run, Google authorization and live Search Console properties remain outside this test.

## Forecast checks

Run `python -m unittest discover -s ml -v` with the ML dependencies. The [model checks](../ml/test_validation.py) cover missing labels, strict time boundaries, forecast order, invalid probabilities, alternate targets and single-class history. Two integration checks require the completed fixture and SHAP. CI runs all eight, including a 507-page explanation test. The [SQL check](../sql/test-calendar.sql) removes an observation and sets a starting CTR to zero inside a transaction that rolls back.

[Read the validation protocol](../ml/README.md) for the distinction between historical predictions, scoring and causal effects.

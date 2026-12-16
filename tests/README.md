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
| Training dataset | 177 rows after a 7-row lookback and 14-row lookahead per page |

## Integration checks

The GitHub Actions smoke test uses a disposable PostgreSQL 15 container. It loads the synthetic input, executes the SQL pipeline and checks the deterministic page rule twice. It filters by reason code because the separate training-action generator adds randomized rows. It runs the model, SHAP and decision scripts and checks output counts and probability ranges.

This checks that the stages work together. Synthetic examples cannot establish predictive accuracy or the effect of SEO interventions. Windows PowerShell, Google authorization and live Search Console properties are outside this test.

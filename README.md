# GrowPilot AI

**SEO Growth System** · Technical SEO · Python · PostgreSQL · scikit-learn · SHAP

**Which page should I investigate first, and why?** I built GrowPilot AI to help answer that question when a Google Search Console export contains more pages than I can review in a day.

The prototype takes two approaches. A SQL rule flags high-visibility pages for review. A separate model estimates whether a page’s click-through rate (CTR) will rise. Both produce leads for an SEO specialist to investigate.

[Run the demo](#try-the-demo) · [Review a decision](#a-page-worth-reviewing) · [Explore the code](#inside-the-pipeline) · [Set up locally](#local-development) · [Connect on LinkedIn](https://www.linkedin.com/in/roghayeh-hosseini-30b33b2a9/)

## Try the demo

![GrowPilot AI query mix example. The broad query grows from 20% to 80% of impressions. Page CTR falls from 4.2% to 1.8% with both query CTRs unchanged.](query-mix.png)

**Would you rewrite the title?** I would hold off. The specific query still earns 5% CTR and the broad query still earns 1%. The page lost 960 clicks as the impression mix shifted. Did it also lose qualified inquiries?

| Guide metric | Days 1–40 | Days 41–80 | Change |
| --- | ---: | ---: | ---: |
| Impressions | 40,000 | 40,000 | 0 |
| Specific clicks | 1,600 | 400 | −1,200 |
| Broad clicks | 80 | 320 | +240 |
| Total clicks | 1,680 | 720 | −960 |
| Page CTR | 4.2% | 1.8% | −2.4 pp |
| Converting sessions in source | Unknown | Unknown | Unknown |
| Converting sessions in simulated loss case | 30 | 20 | −10 |

**[Try the interactive comparison](GrowPilot_Impact.html)** · Download the HTML file from GitHub and open it in a browser. It works offline. Switch between stable, falling and rising conversions, or enter your own counts. In the simulated loss case, organic sessions fall from 1,500 to 650. The conversion rate rises from 2.00% to 3.08% even as 10 fewer sessions produce a qualified inquiry.

**Check visibility and intent.** The page’s average position moves from 4.2 to 7.8 while the specific and broad queries stay at 3 and 9. Compare each query by device and country. The simulated breakdown shows how opposing movements can cancel out. Its segments and intent labels are fictional. Use landing-page analytics to check qualified outcomes. Page totals alone cannot tell which individual search converted.

Run the [standalone example](demo.py) from a checkout with Python 3.10+ and the standard library. It generates 320 synthetic rows in memory and reproduces the page rule without a database or Google account.

```sh
python demo.py
python demo.py --scenario loss
python -m unittest discover -s tests -v
```

| Page | Impressions | Mean daily CTR | Review score |
| --- | ---: | ---: | ---: |
| `/collections/trail-shoes` | 80,000 | 2.0% | 78,400 |
| `/guides/trail-shoes` | 80,000 | 3.0% | 77,600 |
| `/guides/sizing` | 60,000 | 2.0% | Excluded at cutoff |

The collection ranks first. The guide illustrates why a change in CTR deserves investigation before a rewrite. [See the checks and expected results](tests/README.md).

## A page worth reviewing

Here is how the collection in the demo earns its score.

| Step | What happens |
| --- | --- |
| Select | The [SQL rule](sql/07-decision-opportunities.sql) selects pages with more than 60,000 total impressions. |
| Score | The priority score is `80,000 × (1 − 0.02) = 78,400`. Use it to rank pages. It does not estimate additional clicks. |
| Review | I would compare queries, positions and search intent before rewriting the title or description. |

The rule uses the unweighted mean of daily CTR values. A quiet day counts as much as a busy one. It also has no low-CTR threshold, so a page can qualify on volume alone. I would check whether a shift in the query mix explains the apparent opportunity.

## Inside the pipeline

| Stage | Implementation |
| --- | --- |
| Prepare data | [PostgreSQL views](sql/03-create-views.sql) aggregate clicks, impressions, CTR and position by day, query and page. |
| Record candidates | The [action log](sql/09-create-actions-log.sql) stores the page, reason, score and suggested changes. The page rule skips duplicate hashes on repeated runs. |
| Build a training set | [Features](sql/11-feature-engineering.sql) and [labels](sql/10-ml-training-dataset.sql) feed the training CSV. |
| Fit a baseline | [Logistic regression](ml/train-model.py) uses expanding time windows. Each fit excludes outcomes unavailable before the first forecast date. |
| Explain predictions | [SHAP](ml/explain-model.py) highlights features behind a prediction. The [decision script](ml/decision-engine.py) maps signals to review suggestions and writes CSV and JSONL files. |
| Track outcomes | [Outcome records](sql/13-create-action-outcomes.sql) feed a [daily KPI view](sql/15-kpi-daily.sql) when evaluation data is available. |

### What the model predicts

For a positive starting CTR, the default target, `label_ctr_uplift_14d`, checks whether future CTR is at least **1.05 times** the current CTR. For example, 2.00% to 2.10% meets the threshold. The target date is exactly 14 calendar days later. A missing target day leaves that example out of training. Pages with a zero starting CTR are excluded because relative growth is undefined.

A high score indicates a stronger forecast of the defined event. It cannot tell us how much a proposed edit would contribute. SHAP explains the prediction, and a separate evaluation is needed to measure the effect of an intervention.

### How forecasts are checked

The [validation guide](ml/README.md) traces the synthetic example through three forward tests. Each period is compared with a baseline that uses the positive rate in the available training history. Inspect each period separately. The demo has 177 labeled rows, 87 out-of-time predictions and 3 current pages. These counts describe the fixture, not a live site.

A separate fit uses the mature history available before the latest snapshot. SHAP explains every eligible current page using a training-only reference. The CSV and JSONL rank the same pages in HIGH, MED, LOW order. Check that the source date is complete before using the suggestions.

## Local development

For a fresh local run, use `python demo.py --csv data/synthetic_gsc.csv`. The command refuses to overwrite an existing file. The full pipeline requires additional setup.

1. Use Docker Compose and PowerShell from the repository root. Start with a fresh, disposable development database. The [bootstrap script](sql/run-bootstrap.sql) calls a [table setup script](sql/01-create-table.sql) that drops the existing performance table.
2. If you prefer your own synthetic data, prepare `data/synthetic_gsc.csv` using `date,query,page,clicks,impressions,ctr,position` as the header and column order. Include multiple dates per page, enough history for the feature and label windows, and examples of both target classes in training.
3. Review the [Compose configuration](docker-compose.yaml) and [CSV import](sql/02-import-csv.sql) before starting. Keep private exports and credentials out of version control.

```powershell
docker compose up -d
# Wait for PostgreSQL to accept connections before running bootstrap.
docker compose exec db psql -U seo -d seodb -f /sql/run-bootstrap.sql
.\ops\run_daily.ps1
```

Regenerate both CSV exports and retrain when upgrading from the previous single-export pipeline. The [daily script](ops/run_daily.ps1) runs SQL, training, explanations and action generation. Inspect each stage’s output. Look for `data/decisions/seo_actions_summary.csv` and `data/decisions/seo_actions_details.jsonl`.

The [health check](ops/check_system.ps1) also queries `action_outcomes` and `v_kpi_daily`. For a fresh database, initialize the [outcome table](sql/13-create-action-outcomes.sql) and then the [KPI view](sql/15-kpi-daily.sql) before running that check. See the [runbook](RUNBOOK.md) for individual commands. Row counts depend on the input and which evaluation tables have been initialized.

## Next steps

The prototype has no verified production traffic gains to report. My next priorities are to make the workflow easier to reproduce and the predictions easier to evaluate.

- Test additional scenarios with missing dates and uneven daily impressions.
- Validate calibration and score thresholds across properties, query types and seasons.
- Record which recommendations were implemented and compare outcomes against a baseline before reporting any traffic impact.

---

**[Roghayeh Hosseini](https://www.linkedin.com/in/roghayeh-hosseini-30b33b2a9/)** · SEO specialist building tools for search analysis and decision support.

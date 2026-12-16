# GrowPilot AI

**SEO Growth System** · Technical SEO · Python · PostgreSQL · scikit-learn · SHAP

**Which page should I investigate first, and why?** I built GrowPilot AI to help answer that question when a Google Search Console export contains more pages than I can review in a day.

The prototype takes two approaches. A SQL rule flags high-visibility pages for review. A separate model estimates whether a page’s click-through rate (CTR) will rise. Both produce leads for an SEO specialist to investigate.

[Review a decision](#a-page-worth-reviewing) · [Explore the code](#inside-the-pipeline) · [Set up locally](#local-development) · [Connect on LinkedIn](https://www.linkedin.com/in/roghayeh-hosseini-30b33b2a9/)

## A page worth reviewing

Imagine a category page with **80,000 impressions** and a **2% mean daily CTR** over the available dates. These numbers are illustrative.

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
| Fit a baseline | [Logistic regression](ml/train-model.py) uses a date-based train/test split. |
| Explain predictions | [SHAP](ml/explain-model.py) highlights features behind a prediction. The [decision script](ml/decision-engine.py) maps signals to review suggestions and writes CSV and JSONL files. |
| Track outcomes | [Outcome records](sql/13-create-action-outcomes.sql) feed a [daily KPI view](sql/15-kpi-daily.sql) when evaluation data is available. |

### What the model predicts

The default target, `label_ctr_uplift_14d`, checks whether future CTR is at least **1.05 times** the current CTR. For example, 2.00% to 2.10% meets the threshold. SQL looks 14 observations ahead for each page. That corresponds to 14 calendar days only with complete daily coverage.

A high probability means the model expects CTR to rise. It cannot tell us how much a proposed edit would contribute. SHAP explains the prediction, and a separate evaluation is needed to measure the effect of an intervention.

## Local development

This repository contains the pipeline code. Bring your own synthetic input for a local run. A previous development import included 498 Search Console rows. That figure describes the input size only.

1. Use Docker Compose and PowerShell from the repository root. Start with a fresh, disposable development database. The [bootstrap script](sql/run-bootstrap.sql) calls a [table setup script](sql/01-create-table.sql) that drops the existing performance table.
2. Prepare `data/synthetic_gsc.csv` using `date,query,page,clicks,impressions,ctr,position` as the header and column order. Include multiple dates per page, enough history for the feature and label windows, and examples of both target classes in training.
3. Review the [Compose configuration](docker-compose.yaml) and [CSV import](sql/02-import-csv.sql) before starting. Keep private exports and credentials out of version control.

```powershell
docker compose up -d
docker compose exec db psql -U seo -d seodb -f /sql/run-bootstrap.sql
.\ops\run_daily.ps1
```

The [daily script](ops/run_daily.ps1) runs SQL, training, explanations and action generation. Inspect each stage’s output. Look for `data/decisions/seo_actions_summary.csv` and `data/decisions/seo_actions_details.jsonl`.

The [health check](ops/check_system.ps1) also queries `action_outcomes` and `v_kpi_daily`. For a fresh database, initialize the [outcome table](sql/13-create-action-outcomes.sql) and then the [KPI view](sql/15-kpi-daily.sql) before running that check. See the [runbook](RUNBOOK.md) for individual commands. Row counts depend on the input and which evaluation tables have been initialized.

## Next steps

The prototype has no verified production traffic gains to report. My next priorities are to make the workflow easier to reproduce and the predictions easier to evaluate.

- Add a reproducible synthetic fixture and a smoke test for a clean checkout.
- Check for gaps in page histories and keep the label window clear of the test period.
- Record which recommendations were implemented and compare outcomes against a baseline before reporting any traffic impact.

---

**[Roghayeh Hosseini](https://www.linkedin.com/in/roghayeh-hosseini-30b33b2a9/)** · SEO specialist building tools for search analysis and decision support.

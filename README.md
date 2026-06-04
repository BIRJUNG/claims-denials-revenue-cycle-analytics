# Claims Denials, Appeals & Revenue Cycle Intelligence Platform

End-to-end healthcare analytics portfolio project for claims denials, appeals, revenue leakage, payer scorecards, and operational work queues.

This project demonstrates how a healthcare data analyst or revenue cycle analyst can move from raw claims-style data into governed marts, machine-learning scores, Power BI-ready exports, and a publishable executive dashboard.

**Portfolio owner:** BIRJUNG  
**Status:** GitHub-ready MVP  
**Data:** Synthetic demo data only; no PHI, no real patient records, and no real payer adjudication records.

> Claim-level denial events are simulated from synthetic claims using transparent business rules and calibrated against public aggregate denial benchmark concepts. They are not real patient or payer adjudication records.

## Business Question

Where are claims being denied, appealed, delayed, underpaid, or lost, and what operational actions can reduce avoidable revenue leakage and administrative burden?

## What This Builds

- DuckDB warehouse at `data/processed/revenue_cycle.duckdb`
- Bronze, silver, gold, mart, ML, and data-quality schemas
- Denial and appeal simulation with deterministic rules and benchmark calibration
- Revenue leakage, denial work queue, payer scorecard, service-line denial, appeal, and underpayment marts
- Denial risk and appeal success scoring models
- Named SQL analytics in `sql/07_analytics/revenue_cycle_portfolio_queries.sql`
- CSV exports for Power BI in `powerbi/exports/`
- Static HTML dashboard in `dist/index.html`
- Release manifest in `reports/release_manifest.json`
- Portfolio documentation, data dictionary, KPI dictionary, model cards, and case study
- GitHub Actions workflow for testing and GitHub Pages deployment

## Project Structure

```text
config/                 Project configuration
src/claims_denials_rcm/  Python pipeline package
scripts/                One-command pipeline and dashboard scripts
sql/                    SQL logic and analytics examples
docs/                   Portfolio documentation and interview notes
powerbi/exports/        Generated CSV exports for BI tools
dist/                   Generated static dashboard
tests/                  Pipeline smoke tests
.github/workflows/      GitHub Pages deployment workflow
```

## Setup

```bash
python -m pip install -e ".[dev]"
```

Alternative:

```bash
python -m pip install -r requirements.txt
```

## Run the Full Pipeline

```bash
python scripts/run_pipeline.py
```

This runs:

```bash
python -m claims_denials_rcm.ingest --config config/project.yml
python -m claims_denials_rcm.build_warehouse --config config/project.yml
python -m claims_denials_rcm.simulate_denials --config config/project.yml
python -m claims_denials_rcm.train_models --config config/project.yml
python -m claims_denials_rcm.export_powerbi --config config/project.yml
```

## Build the Static Dashboard

```bash
python scripts/build_static_dashboard.py --output-dir dist
```

Open:

```text
dist/index.html
```

## Run Tests

```bash
pytest -q
```

Validated result:

```text
1 passed
```

## Key Outputs

- `mart.mart_denial_rate`
- `mart.mart_appeal_performance`
- `mart.mart_revenue_leakage`
- `mart.mart_payer_scorecard`
- `mart.mart_service_line_denials`
- `mart.mart_denial_work_queue`
- `mart.mart_underpayment_opportunity`
- `ml.claim_denial_scores`
- `ml.appeal_success_scores`
- `ml.model_metrics`
- `dq.quality_results`
- `reports/release_manifest.json`

Power BI and dashboard CSV exports are written to `powerbi/exports/`.
The release manifest records output paths, row counts, quality status, model metrics, and the expected GitHub Pages URL.
The SQL analytics pack runs against the DuckDB warehouse and writes query outputs to `reports/sql_analytics/`.

## GitHub Pages Deployment

The included workflow `.github/workflows/deploy-pages.yml` will:

1. Install the project
2. Run tests
3. Rebuild pipeline outputs
4. Build the static dashboard
5. Publish the dashboard to GitHub Pages

After pushing, go to **GitHub -> Settings -> Pages -> Build and deployment -> GitHub Actions**.

## Source Strategy

The blueprint is included at `docs/Claims_Denials_Revenue_Cycle_Analytics_Blueprint.md`.

Primary reference anchors:

- [CMS PY2026 Transparency in Coverage PUF](https://catalog.data.gov/dataset/transparency-in-coverage-puf-py2026)
- [TC-PUF Data Dictionary](https://www.cms.gov/files/document/transparency-coverage-puf-datadictionary-py26.pdf)
- [CMS Hospital Price Transparency](https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/hospitals)
- [CMS Hospital Price Transparency GitHub](https://github.com/CMSgov/hospital-price-transparency)
- [HHS HIPAA De-identification Guidance](https://www.hhs.gov/hipaa/for-professionals/special-topics/de-identification/index.html)
- [HFMA Denial Metrics Guidance](https://www.hfma.org/guidance/standardizing-denial-metrics-revenue-cycle-benchmarking-process-improvement/)
- [KFF 2024 ACA Claims Denials Analysis](https://www.kff.org/patient-consumer-protections/claims-denials-and-appeals-in-aca-marketplace-plans-in-2024/)

## Interview Talking Point

I built an end-to-end revenue cycle analytics platform that simulates claims, denials, appeals, and underpayment signals; loads them into a DuckDB warehouse; creates analytics marts; trains denial and appeal scoring models; exports BI-ready tables; and publishes an executive dashboard through GitHub Pages. The project shows healthcare analytics, SQL/data modeling, Python pipeline development, machine learning, dashboarding, and data governance awareness.

## Limitations

This is a portfolio MVP. The included demo data is synthetic and intentionally transparent. For production use, replace bronze demo generation with governed ingestion of CMS public files, provider reference files, selected hospital machine-readable files, and approved organizational data sources.

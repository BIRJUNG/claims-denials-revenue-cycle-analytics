# Project Status

## Current completion status

This repository is GitHub-ready as a portfolio MVP.

Completed components:

- Python package under `src/claims_denials_rcm/`
- Synthetic claims, members, provider, plan, service, and contract-rate demo data generator
- DuckDB warehouse build for bronze, silver, gold, mart, ML, and data-quality schemas
- Denial and appeal simulation rules
- Revenue leakage, payer scorecard, service-line denial, work queue, appeal, and underpayment marts
- Denial risk and appeal-success model scoring
- Power BI-ready CSV exports
- Static HTML dashboard for GitHub Pages
- Smoke test covering ingest, warehouse build, denial simulation, export, and dashboard generation
- GitHub Actions workflow for automated tests and GitHub Pages deployment

## Validation performed

Local commands run successfully:

```bash
python scripts/run_pipeline.py
python scripts/build_static_dashboard.py --output-dir dist
python -m pytest -q
```

Test result:

```text
1 passed
```

## Important portfolio note

The project uses synthetic demo data. It does not contain PHI, real patient records, or real payer adjudication data. This is intentional and should be mentioned during interviews.

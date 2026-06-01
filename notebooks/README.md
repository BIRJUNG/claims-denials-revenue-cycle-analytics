# Notebooks

The portfolio MVP keeps transformation logic in runnable Python modules so the pipeline can be tested and reproduced from the command line.

Suggested notebook sequence for narrative exploration:

1. `01_benchmark_data_profile.ipynb`
2. `02_claim_simulation_validation.ipynb`
3. `03_denial_eda.ipynb`
4. `04_appeal_recovery_analysis.ipynb`
5. `05_payer_scorecard_analysis.ipynb`
6. `06_denial_risk_model.ipynb`
7. `07_price_transparency_analysis.ipynb`

Each notebook should read from `data/processed/revenue_cycle.duckdb` and avoid duplicating production logic.

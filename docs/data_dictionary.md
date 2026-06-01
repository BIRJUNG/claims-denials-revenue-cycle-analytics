# Data Dictionary

The DuckDB database is written to `data/processed/revenue_cycle.duckdb`.

## Schemas

- `raw`: source registry and file audit metadata
- `bronze`: source-shaped demo/public tables
- `silver`: standardized issuer, plan, provider, service, claim, benchmark, and rate tables
- `gold`: star schema facts and dimensions
- `sim`: simulation audit outputs
- `mart`: analytics-ready marts
- `ml`: model features, metrics, and scores
- `dq`: data quality results

## Core Gold Tables

- `gold.dim_issuer`: one row per issuer
- `gold.dim_plan`: one row per plan per year
- `gold.dim_member_simulated`: one row per synthetic member
- `gold.dim_provider`: one row per provider/facility
- `gold.dim_service`: one row per service/procedure group
- `gold.dim_denial_reason`: denial taxonomy with owner, preventable, appealable flags
- `gold.fact_claim`: one row per synthetic claim
- `gold.fact_denial`: one row per denied claim
- `gold.fact_appeal`: one row per appeal event
- `gold.fact_denial_benchmark`: issuer/plan benchmark metrics
- `gold.fact_contract_rate`: focused price transparency rates
- `gold.fact_revenue_leakage`: claim/denial recovery and underpayment calculations

## Analytics Marts

- `mart.mart_denial_rate`
- `mart.mart_appeal_performance`
- `mart.mart_revenue_leakage`
- `mart.mart_payer_scorecard`
- `mart.mart_service_line_denials`
- `mart.mart_denial_work_queue`
- `mart.mart_underpayment_opportunity`

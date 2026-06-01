# Power BI Dashboard Specification

## Pages

1. Executive Denials Overview: claims received, denial rate, denied amount, recoverable amount, appeal success, expected recovery, payer friction.
2. Payer and Plan Scorecard: payer ranking, plan denial rates, appeal outcomes, network comparison, underpayment.
3. Service Line Denials: service-line heatmap, denial reason mix, authorization and medical necessity exposure.
4. Appeal and Recovery Operations: appeal funnel, recovery by payer, aging, top opportunities.
5. Denial Work Queue: claim ID, payer, plan, provider, service line, denial reason, denied amount, expected recovery, priority, action.
6. Price Transparency and Underpayment: matched contract-rate claims, underpayment amount, rate variance, high-variance services.
7. Denial Risk Model: scored claims, high-risk claims, model metrics, feature drivers.
8. Data Quality and Simulation Governance: row counts, calibration error, missingness, source registry, limitations.

## Export Tables

Power BI can load CSVs from `powerbi/exports/`. Each mart and ML score table is exported with stable column names.

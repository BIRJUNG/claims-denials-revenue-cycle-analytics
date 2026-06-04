-- Named SQL analytics used by the Python pipeline after the DuckDB warehouse is built.
-- Each query must begin with "-- name:" so src/claims_denials_rcm/sql_analytics.py can execute it.

-- name: payer_friction_leaders
SELECT
    issuer_name,
    plan_name,
    claim_count,
    denial_count,
    ROUND(denial_rate, 4) AS denial_rate,
    ROUND(underpayment_rate, 4) AS underpayment_rate,
    ROUND(expected_recovery_value, 2) AS expected_recovery_value,
    ROUND(payer_friction_score, 4) AS payer_friction_score,
    friction_tier
FROM mart.mart_payer_scorecard
ORDER BY payer_friction_score DESC
LIMIT 25;

-- name: denial_recovery_work_queue
SELECT
    claim_id,
    issuer_name,
    plan_name,
    provider_name,
    service_line,
    denial_reason_category,
    ROUND(denied_amount, 2) AS denied_amount,
    ROUND(expected_recovery_value, 2) AS expected_recovery_value,
    ROUND(priority_score, 4) AS priority_score,
    recommended_action
FROM mart.mart_denial_work_queue
ORDER BY priority_score DESC
LIMIT 40;

-- name: service_line_revenue_leakage
SELECT
    service_line,
    issuer_name,
    plan_name,
    claim_count,
    denied_claim_count,
    ROUND(denial_rate, 4) AS denial_rate,
    ROUND(recoverable_amount, 2) AS recoverable_amount,
    top_denial_reason
FROM mart.mart_service_line_denials
ORDER BY recoverable_amount DESC
LIMIT 30;

-- name: model_risk_segments
SELECT
    s.risk_tier,
    COUNT(*) AS scored_claims,
    ROUND(AVG(s.denial_risk_probability), 4) AS avg_denial_risk_probability
FROM ml.claim_denial_scores s
GROUP BY s.risk_tier
ORDER BY avg_denial_risk_probability DESC;

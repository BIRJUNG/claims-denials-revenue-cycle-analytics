from __future__ import annotations

import argparse

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas, table_exists


def run(config_path: str) -> None:
    cfg = load_config(config_path)
    con = connect(cfg.database_path)
    create_schemas(con)

    if not table_exists(con, "gold", "fact_claim"):
        raise RuntimeError("Missing gold tables. Run claims_denials_rcm.build_warehouse first.")

    tolerance = float(cfg.simulation.get("calibration_tolerance_pct_points", 2.0)) / 100.0
    high_confidence = float(cfg.simulation.get("high_confidence_rate_threshold", 0.75))

    con.execute(
        """
        CREATE OR REPLACE TABLE sim.claim_denial_candidates AS
        WITH claim_context AS (
            SELECT
                c.*,
                m.coverage_status,
                p.closed_network_flag,
                s.service_line,
                s.medical_necessity_review_flag,
                b.denial_rate AS benchmark_denial_rate,
                COALESCE(b.denial_rate, AVG(b.denial_rate) OVER (), 0.19) AS target_denial_rate,
                ABS(HASH(c.claim_id || '|deny') % 1000000) / 1000000.0 AS deny_random,
                ABS(HASH(c.claim_id || '|reason') % 1000000) / 1000000.0 AS reason_random,
                CASE
                    WHEN m.coverage_status = 'Inactive' THEN 'ELIG'
                    WHEN c.duplicate_claim_flag THEN 'DUP'
                    WHEN NOT c.timely_filing_flag THEN 'TIMELY'
                    WHEN c.prior_auth_required_flag AND NOT c.prior_auth_present_flag THEN 'AUTH'
                    WHEN c.documentation_required_flag AND NOT c.documentation_present_flag THEN 'DOC'
                    WHEN c.network_status = 'Out-of-network' AND p.closed_network_flag THEN 'OON'
                    WHEN s.medical_necessity_review_flag AND c.diagnosis_procedure_mismatch_flag THEN 'MEDNEC'
                    ELSE NULL
                END AS deterministic_reason_code
            FROM gold.fact_claim c
            JOIN gold.dim_member_simulated m ON c.member_key = m.member_key
            JOIN gold.dim_plan p ON c.plan_key = p.plan_key
            JOIN gold.dim_service s ON c.service_key = s.service_key
            LEFT JOIN gold.fact_denial_benchmark b
                ON c.plan_key = b.plan_key
                AND c.network_status = b.network_status
        ),
        calibrated AS (
            SELECT
                *,
                COUNT(*) OVER (PARTITION BY plan_key, network_status) AS group_claim_count,
                SUM(CASE WHEN deterministic_reason_code IS NOT NULL THEN 1 ELSE 0 END)
                    OVER (PARTITION BY plan_key, network_status) AS deterministic_denial_count
            FROM claim_context
        ),
        residuals AS (
            SELECT
                *,
                GREATEST(
                    (target_denial_rate * group_claim_count - deterministic_denial_count)
                    / NULLIF(group_claim_count - deterministic_denial_count, 0),
                    0
                ) AS residual_denial_probability
            FROM calibrated
        )
        SELECT
            *,
            CASE
                WHEN deterministic_reason_code IS NOT NULL THEN deterministic_reason_code
                WHEN deny_random < residual_denial_probability THEN
                    CASE
                        WHEN reason_random < 0.20 THEN 'CODING'
                        WHEN reason_random < 0.36 THEN 'NONCOV'
                        WHEN reason_random < 0.50 THEN 'MEDNEC'
                        WHEN reason_random < 0.62 THEN 'COB'
                        WHEN reason_random < 0.74 THEN 'BUNDLE'
                        WHEN reason_random < 0.84 THEN 'NPI'
                        WHEN reason_random < 0.92 THEN 'BENMAX'
                        ELSE 'INVEST'
                    END
                ELSE NULL
            END AS final_denial_reason_code,
            deterministic_reason_code IS NOT NULL AS deterministic_denial_flag,
            CASE
                WHEN deterministic_reason_code IS NOT NULL THEN TRUE
                WHEN deny_random < residual_denial_probability THEN TRUE
                ELSE FALSE
            END AS denied_flag
        FROM residuals
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE sim.calibration_report AS
        SELECT
            p.plan_id,
            i.issuer_name,
            p.state_code,
            c.network_status,
            COUNT(*) AS simulated_claims,
            SUM(CASE WHEN c.denied_flag THEN 1 ELSE 0 END) AS simulated_denials,
            SUM(CASE WHEN c.deterministic_denial_flag THEN 1 ELSE 0 END) AS deterministic_denials,
            AVG(c.target_denial_rate) AS benchmark_denial_rate,
            SUM(CASE WHEN c.denied_flag THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS simulated_denial_rate,
            ABS(SUM(CASE WHEN c.denied_flag THEN 1 ELSE 0 END) * 1.0 / COUNT(*) - AVG(c.target_denial_rate)) AS calibration_error
        FROM sim.claim_denial_candidates c
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        GROUP BY p.plan_id, i.issuer_name, p.state_code, c.network_status
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_claim AS
        SELECT
            c.claim_key,
            c.claim_id,
            c.member_key,
            c.plan_key,
            c.issuer_key,
            c.provider_key,
            c.service_key,
            c.claim_received_date_key,
            c.service_from_date_key,
            c.service_thru_date_key,
            c.adjudication_date_key,
            c.claim_type,
            CASE WHEN s.denied_flag THEN 'Denied' ELSE 'Paid' END AS claim_status,
            c.submitted_amount,
            c.allowed_amount,
            c.expected_payment_amount,
            CASE WHEN s.denied_flag THEN 0.0 ELSE ROUND(c.expected_payment_amount * (0.97 + (ABS(HASH(c.claim_id || '|pay') % 60000) / 1000000.0)), 2) END AS paid_amount,
            CASE WHEN s.denied_flag THEN 0.0 ELSE ROUND(c.allowed_amount - c.expected_payment_amount, 2) END AS member_responsibility_amount,
            c.network_status,
            c.prior_auth_required_flag,
            c.prior_auth_present_flag,
            c.documentation_required_flag,
            c.documentation_present_flag,
            c.timely_filing_flag,
            c.duplicate_claim_flag,
            c.diagnosis_procedure_mismatch_flag,
            c.simulated_flag
        FROM gold.fact_claim c
        JOIN sim.claim_denial_candidates s ON c.claim_key = s.claim_key
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_denial AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY c.claim_key) AS denial_key,
            c.claim_key,
            dr.denial_reason_key,
            c.adjudication_date_key AS denial_date_key,
            ROUND(c.expected_payment_amount, 2) AS denied_amount,
            dr.preventable_flag,
            dr.appealable_flag,
            dr.typical_owner AS denial_owner,
            CASE
                WHEN dr.denial_reason_category IN ('Prior authorization missing', 'Referral missing') THEN 'Authorization workflow gap'
                WHEN dr.denial_reason_category IN ('Missing documentation', 'Medical necessity') THEN 'Clinical documentation or review gap'
                WHEN dr.denial_reason_category IN ('Coding error', 'Bundling or modifier issue') THEN 'Coding or charge capture gap'
                WHEN dr.denial_reason_category = 'Eligibility or coverage terminated' THEN 'Front-end eligibility gap'
                WHEN dr.denial_reason_category = 'Out-of-network service' THEN 'Network or contracting issue'
                ELSE 'Payer or administrative policy issue'
            END AS root_cause,
            DATE_DIFF('day', received.full_date, adjudicated.full_date) AS days_to_denial,
            CASE WHEN dr.appealable_flag THEN 'Appealable' ELSE 'Open' END AS denial_status
        FROM sim.claim_denial_candidates s
        JOIN gold.fact_claim c ON s.claim_key = c.claim_key
        JOIN gold.dim_denial_reason dr ON s.final_denial_reason_code = dr.denial_reason_code
        JOIN gold.dim_date received ON c.claim_received_date_key = received.date_key
        JOIN gold.dim_date adjudicated ON c.adjudication_date_key = adjudicated.date_key
        WHERE s.denied_flag
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE sim.appeal_candidates AS
        SELECT
            d.*,
            c.issuer_key,
            c.plan_key,
            c.service_key,
            c.claim_id,
            dr.denial_reason_category,
            dr.base_recovery_probability,
            ABS(HASH(c.claim_id || '|appeal') % 1000000) / 1000000.0 AS appeal_random,
            ABS(HASH(c.claim_id || '|success') % 1000000) / 1000000.0 AS success_random,
            ABS(HASH(c.claim_id || '|days') % 1000000) / 1000000.0 AS days_random,
            LEAST(
                0.92,
                GREATEST(
                    0.01,
                    CASE WHEN dr.appealable_flag THEN 0.17 ELSE 0.02 END
                    + CASE WHEN d.denied_amount >= 3000 THEN 0.20 WHEN d.denied_amount >= 1000 THEN 0.10 ELSE 0.00 END
                    + CASE WHEN dr.preventable_flag THEN 0.08 ELSE 0.00 END
                    + CASE WHEN dr.denial_reason_category IN ('Missing documentation', 'Prior authorization missing', 'Medical necessity') THEN 0.11 ELSE 0.00 END
                    - CASE WHEN dr.denial_reason_category IN ('Eligibility or coverage terminated', 'Non-covered service', 'Benefit maximum exceeded') THEN 0.10 ELSE 0.00 END
                )
            ) AS appeal_probability,
            LEAST(
                0.86,
                GREATEST(
                    0.03,
                    dr.base_recovery_probability
                    + CASE WHEN dr.denial_reason_category = 'Missing documentation' THEN 0.12 ELSE 0.00 END
                    + CASE WHEN dr.denial_reason_category = 'Coding error' THEN 0.08 ELSE 0.00 END
                    + CASE WHEN d.denied_amount >= 2500 THEN 0.03 ELSE 0.00 END
                    - CASE WHEN dr.denial_reason_category IN ('Eligibility or coverage terminated', 'Non-covered service', 'Timely filing') THEN 0.07 ELSE 0.00 END
                )
            ) AS appeal_success_probability
        FROM gold.fact_denial d
        JOIN gold.fact_claim c ON d.claim_key = c.claim_key
        JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_appeal AS
        WITH appealed AS (
            SELECT
                *,
                3 + CAST(FLOOR(days_random * 19) AS INTEGER) AS days_to_appeal,
                14 + CAST(FLOOR(success_random * 53) AS INTEGER) AS days_to_decision
            FROM sim.appeal_candidates
            WHERE appeal_random < appeal_probability
        ),
        dated AS (
            SELECT
                a.*,
                CAST(denial_date.full_date AS DATE) + CAST(a.days_to_appeal AS INTEGER) AS appeal_submitted_date,
                CAST(denial_date.full_date AS DATE) + CAST(a.days_to_appeal AS INTEGER) + CAST(a.days_to_decision AS INTEGER) AS appeal_decision_date
            FROM appealed a
            JOIN gold.dim_date denial_date ON a.denial_date_key = denial_date.date_key
        )
        SELECT
            ROW_NUMBER() OVER (ORDER BY denial_key) AS appeal_key,
            denial_key,
            submitted_date.date_key AS appeal_created_date_key,
            submitted_date.date_key AS appeal_submitted_date_key,
            decision_date.date_key AS appeal_decision_date_key,
            1 AS appeal_level,
            CASE WHEN success_random < appeal_success_probability THEN 'Closed' ELSE 'Closed' END AS appeal_status,
            CASE
                WHEN success_random < appeal_success_probability * 0.72 THEN 'Appeal overturned'
                WHEN success_random < appeal_success_probability THEN 'Appeal partially overturned'
                WHEN success_random < appeal_success_probability + 0.05 THEN 'Appeal dismissed'
                ELSE 'Appeal upheld'
            END AS appeal_outcome,
            denied_amount AS appealed_amount,
            CASE
                WHEN success_random < appeal_success_probability * 0.72 THEN ROUND(denied_amount * 0.92, 2)
                WHEN success_random < appeal_success_probability THEN ROUND(denied_amount * 0.47, 2)
                ELSE 0.0
            END AS recovered_amount,
            days_to_appeal,
            days_to_decision,
            success_random < appeal_success_probability AS appeal_success_flag
        FROM dated d
        JOIN gold.dim_date submitted_date ON d.appeal_submitted_date = submitted_date.full_date
        JOIN gold.dim_date decision_date ON d.appeal_decision_date = decision_date.full_date
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE gold.fact_revenue_leakage AS
        SELECT
            c.claim_key,
            d.denial_key,
            c.submitted_amount,
            c.expected_payment_amount,
            c.paid_amount,
            COALESCE(d.denied_amount, 0.0) AS denied_amount,
            CASE
                WHEN cr.rate_confidence_score >= {high_confidence}
                    THEN GREATEST(cr.payer_negotiated_rate - c.paid_amount, 0.0)
                ELSE GREATEST(c.expected_payment_amount - c.paid_amount, 0.0)
            END AS underpaid_amount,
            CASE
                WHEN d.denial_key IS NOT NULL AND dr.appealable_flag THEN ROUND(d.denied_amount * 0.82, 2)
                WHEN d.denial_key IS NOT NULL THEN ROUND(d.denied_amount * 0.18, 2)
                ELSE 0.0
            END AS recoverable_amount,
            CASE
                WHEN d.denial_key IS NOT NULL THEN
                    LEAST(0.90, GREATEST(0.02, dr.base_recovery_probability + CASE WHEN dr.preventable_flag THEN 0.05 ELSE -0.02 END))
                ELSE 0.0
            END AS expected_recovery_probability,
            CASE
                WHEN d.denial_key IS NOT NULL THEN
                    ROUND(d.denied_amount * LEAST(0.90, GREATEST(0.02, dr.base_recovery_probability + CASE WHEN dr.preventable_flag THEN 0.05 ELSE -0.02 END)) * 0.82, 2)
                ELSE 0.0
            END AS expected_recovery_value,
            CASE
                WHEN d.denial_key IS NOT NULL THEN 0.0
                WHEN cr.rate_confidence_score >= {high_confidence} THEN GREATEST(cr.payer_negotiated_rate - c.paid_amount, 0.0)
                ELSE 0.0
            END AS writeoff_amount,
            CASE
                WHEN d.denial_key IS NOT NULL THEN
                    ROUND(
                        0.45 * (d.denied_amount * LEAST(0.90, GREATEST(0.02, dr.base_recovery_probability + CASE WHEN dr.preventable_flag THEN 0.05 ELSE -0.02 END)) * 0.82)
                        + 0.25 * LEAST(0.90, GREATEST(0.02, dr.base_recovery_probability + CASE WHEN dr.preventable_flag THEN 0.05 ELSE -0.02 END)) * 1000
                        + 0.15 * CASE WHEN dr.preventable_flag THEN 100 ELSE 0 END
                        + 0.15 * CASE WHEN dr.appealable_flag THEN 100 ELSE 0 END,
                        2
                    )
                ELSE 0.0
            END AS priority_score,
            cr.contract_rate_key,
            cr.payer_negotiated_rate AS contract_rate_amount,
            cr.rate_confidence_score
        FROM gold.fact_claim c
        LEFT JOIN gold.fact_denial d ON c.claim_key = d.claim_key
        LEFT JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
        LEFT JOIN gold.fact_contract_rate cr
            ON c.provider_key = cr.provider_key
            AND c.issuer_key = cr.issuer_key
            AND c.plan_key = cr.plan_key
            AND c.service_key = cr.service_key
        """
    )

    _build_marts(con)
    _build_quality_results(con, tolerance)
    print(f"Simulation, marts, and quality checks complete: {cfg.database_path}")
    con.close()


def _build_marts(con) -> None:
    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_denial_rate AS
        WITH base AS (
            SELECT
                b.plan_year,
                b.benchmark_year,
                i.issuer_id,
                i.issuer_name,
                p.plan_id,
                p.plan_name,
                p.state_code,
                b.network_status,
                SUM(b.claims_received) AS claims_received,
                SUM(b.claims_denied) AS claims_denied,
                SUM(b.appeals_filed) AS appeals_filed,
                SUM(b.appeals_upheld) AS appeals_upheld,
                SUM(b.appeals_overturned) AS appeals_overturned
            FROM gold.fact_denial_benchmark b
            JOIN gold.dim_issuer i ON b.issuer_key = i.issuer_key
            JOIN gold.dim_plan p ON b.plan_key = p.plan_key
            GROUP BY b.plan_year, b.benchmark_year, i.issuer_id, i.issuer_name, p.plan_id, p.plan_name, p.state_code, b.network_status
        )
        SELECT
            *,
            claims_denied * 1.0 / NULLIF(claims_received, 0) AS denial_rate,
            appeals_filed * 1.0 / NULLIF(claims_denied, 0) AS appeal_rate,
            appeals_upheld * 1.0 / NULLIF(appeals_filed, 0) AS appeal_upheld_rate,
            appeals_overturned * 1.0 / NULLIF(appeals_filed, 0) AS appeal_overturn_rate,
            PERCENT_RANK() OVER (
                PARTITION BY benchmark_year, state_code
                ORDER BY claims_denied * 1.0 / NULLIF(claims_received, 0)
            ) AS denial_rate_percentile
        FROM base
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_appeal_performance AS
        SELECT
            dr.denial_reason_category,
            i.issuer_name,
            s.service_line,
            COUNT(a.appeal_key) AS appeals_filed,
            SUM(CASE WHEN a.appeal_outcome = 'Appeal overturned' THEN 1 ELSE 0 END) AS appeals_overturned,
            SUM(CASE WHEN a.appeal_outcome = 'Appeal upheld' THEN 1 ELSE 0 END) AS appeals_upheld,
            SUM(CASE WHEN a.appeal_success_flag THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(a.appeal_key), 0) AS appeal_success_rate,
            AVG(a.days_to_decision) AS average_days_to_decision,
            SUM(a.appealed_amount) AS appealed_amount,
            SUM(a.recovered_amount) AS recovered_amount,
            SUM(a.recovered_amount) * 1.0 / NULLIF(SUM(a.appealed_amount), 0) AS recovery_rate
        FROM gold.fact_appeal a
        JOIN gold.fact_denial d ON a.denial_key = d.denial_key
        JOIN gold.fact_claim c ON d.claim_key = c.claim_key
        JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_service s ON c.service_key = s.service_key
        GROUP BY dr.denial_reason_category, i.issuer_name, s.service_line
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_revenue_leakage AS
        SELECT
            i.issuer_name,
            p.plan_name,
            s.service_line,
            COUNT(*) AS claim_count,
            SUM(CASE WHEN d.denial_key IS NOT NULL THEN 1 ELSE 0 END) AS denied_claim_count,
            SUM(rl.submitted_amount) AS submitted_amount,
            SUM(rl.expected_payment_amount) AS expected_payment_amount,
            SUM(rl.paid_amount) AS paid_amount,
            SUM(rl.denied_amount) AS denied_amount,
            SUM(rl.underpaid_amount) AS underpaid_amount,
            SUM(rl.recoverable_amount) AS recoverable_amount,
            SUM(rl.expected_recovery_value) AS expected_recovery_value
        FROM gold.fact_revenue_leakage rl
        JOIN gold.fact_claim c ON rl.claim_key = c.claim_key
        LEFT JOIN gold.fact_denial d ON rl.denial_key = d.denial_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        JOIN gold.dim_service s ON c.service_key = s.service_key
        GROUP BY i.issuer_name, p.plan_name, s.service_line
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_service_line_denials AS
        WITH reason_counts AS (
            SELECT
                s.service_line,
                i.issuer_name,
                p.plan_name,
                dr.denial_reason_category,
                COUNT(*) AS reason_count,
                ROW_NUMBER() OVER (
                    PARTITION BY s.service_line, i.issuer_name, p.plan_name
                    ORDER BY COUNT(*) DESC
                ) AS reason_rank
            FROM gold.fact_denial d
            JOIN gold.fact_claim c ON d.claim_key = c.claim_key
            JOIN gold.dim_service s ON c.service_key = s.service_key
            JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
            JOIN gold.dim_plan p ON c.plan_key = p.plan_key
            JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
            GROUP BY s.service_line, i.issuer_name, p.plan_name, dr.denial_reason_category
        )
        SELECT
            s.service_line,
            i.issuer_name,
            p.plan_name,
            COUNT(DISTINCT c.claim_key) AS claim_count,
            COUNT(DISTINCT d.denial_key) AS denied_claim_count,
            COUNT(DISTINCT d.denial_key) * 1.0 / NULLIF(COUNT(DISTINCT c.claim_key), 0) AS denial_rate,
            SUM(c.submitted_amount) AS submitted_amount,
            SUM(COALESCE(d.denied_amount, 0)) AS denied_amount,
            SUM(COALESCE(rl.recoverable_amount, 0)) AS recoverable_amount,
            MAX(CASE WHEN rc.reason_rank = 1 THEN rc.denial_reason_category END) AS top_denial_reason
        FROM gold.fact_claim c
        JOIN gold.dim_service s ON c.service_key = s.service_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        LEFT JOIN gold.fact_denial d ON c.claim_key = d.claim_key
        LEFT JOIN gold.fact_revenue_leakage rl ON c.claim_key = rl.claim_key
        LEFT JOIN reason_counts rc
            ON s.service_line = rc.service_line
            AND i.issuer_name = rc.issuer_name
            AND p.plan_name = rc.plan_name
            AND rc.reason_rank = 1
        GROUP BY s.service_line, i.issuer_name, p.plan_name
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_denial_work_queue AS
        SELECT
            c.claim_id,
            i.issuer_name,
            p.plan_name,
            pr.provider_name,
            s.service_line,
            dr.denial_reason_category,
            d.denied_amount,
            rl.recoverable_amount,
            rl.expected_recovery_probability,
            rl.expected_recovery_value,
            DATE_DIFF('day', dd.full_date, CURRENT_DATE) AS days_since_denial,
            ROUND(
                rl.priority_score
                + 0.04 * GREATEST(DATE_DIFF('day', dd.full_date, CURRENT_DATE), 0),
                2
            ) AS priority_score,
            CASE
                WHEN dr.denial_reason_category = 'Missing documentation' THEN 'Request documentation'
                WHEN dr.denial_reason_category = 'Prior authorization missing' THEN 'Check authorization'
                WHEN dr.denial_reason_category = 'Coding error' THEN 'Correct and resubmit'
                WHEN dr.denial_reason_category = 'Medical necessity' THEN 'Appeal immediately'
                WHEN dr.denial_reason_category = 'Eligibility or coverage terminated' THEN 'Verify eligibility'
                WHEN dr.denial_reason_category = 'Out-of-network service' THEN 'Contracting review'
                WHEN dr.denial_reason_category IN ('Non-covered service', 'Benefit maximum exceeded') THEN 'Write off'
                WHEN dr.preventable_flag THEN 'Prevent future denial through front-end edit'
                ELSE 'Monitor payer pattern'
            END AS recommended_action
        FROM gold.fact_denial d
        JOIN gold.fact_claim c ON d.claim_key = c.claim_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        JOIN gold.dim_provider pr ON c.provider_key = pr.provider_key
        JOIN gold.dim_service s ON c.service_key = s.service_key
        JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
        JOIN gold.dim_date dd ON d.denial_date_key = dd.date_key
        LEFT JOIN gold.fact_revenue_leakage rl ON d.denial_key = rl.denial_key
        WHERE d.denial_status IN ('Open', 'Appealable', 'Pending review')
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_underpayment_opportunity AS
        SELECT
            c.claim_id,
            pr.provider_name,
            i.issuer_name,
            p.plan_name,
            s.service_line,
            c.expected_payment_amount,
            c.paid_amount,
            rl.contract_rate_amount,
            rl.underpaid_amount,
            rl.underpaid_amount > 0 AS underpayment_flag,
            rl.contract_rate_key IS NOT NULL AND rl.underpaid_amount > 0 AS contract_review_flag,
            rl.rate_confidence_score
        FROM gold.fact_revenue_leakage rl
        JOIN gold.fact_claim c ON rl.claim_key = c.claim_key
        JOIN gold.dim_provider pr ON c.provider_key = pr.provider_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        JOIN gold.dim_service s ON c.service_key = s.service_key
        WHERE rl.contract_rate_key IS NOT NULL
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE mart.mart_payer_scorecard AS
        WITH payer_base AS (
            SELECT
                i.issuer_name,
                p.plan_name,
                COUNT(DISTINCT c.claim_key) AS claim_count,
                COUNT(DISTINCT d.denial_key) AS denial_count,
                COUNT(DISTINCT a.appeal_key) AS appeals_filed,
                AVG(a.days_to_decision) AS average_days_to_decision,
                SUM(CASE WHEN a.appeal_outcome = 'Appeal upheld' THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(a.appeal_key), 0) AS appeal_upheld_rate,
                SUM(rl.underpaid_amount) * 1.0 / NULLIF(SUM(c.expected_payment_amount), 0) AS underpayment_rate,
                SUM(CASE WHEN dr.denial_reason_category = 'Missing documentation' THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(DISTINCT d.denial_key), 0) AS documentation_denial_share,
                SUM(rl.expected_recovery_value) AS expected_recovery_value
            FROM gold.fact_claim c
            JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
            JOIN gold.dim_plan p ON c.plan_key = p.plan_key
            LEFT JOIN gold.fact_denial d ON c.claim_key = d.claim_key
            LEFT JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
            LEFT JOIN gold.fact_appeal a ON d.denial_key = a.denial_key
            LEFT JOIN gold.fact_revenue_leakage rl ON c.claim_key = rl.claim_key
            GROUP BY i.issuer_name, p.plan_name
        ),
        ranked AS (
            SELECT
                *,
                denial_count * 1.0 / NULLIF(claim_count, 0) AS denial_rate,
                PERCENT_RANK() OVER (ORDER BY denial_count * 1.0 / NULLIF(claim_count, 0)) AS denial_rate_percentile,
                PERCENT_RANK() OVER (ORDER BY COALESCE(appeal_upheld_rate, 0)) AS appeal_upheld_rate_percentile,
                PERCENT_RANK() OVER (ORDER BY COALESCE(average_days_to_decision, 0)) AS average_days_to_decision_percentile,
                PERCENT_RANK() OVER (ORDER BY COALESCE(underpayment_rate, 0)) AS underpayment_rate_percentile,
                PERCENT_RANK() OVER (ORDER BY COALESCE(documentation_denial_share, 0)) AS documentation_denial_share_percentile
            FROM payer_base
        )
        SELECT
            *,
            ROUND(
                100 * (
                    0.35 * denial_rate_percentile
                    + 0.20 * appeal_upheld_rate_percentile
                    + 0.20 * average_days_to_decision_percentile
                    + 0.15 * underpayment_rate_percentile
                    + 0.10 * documentation_denial_share_percentile
                ),
                2
            ) AS payer_friction_score,
            CASE
                WHEN 100 * (
                    0.35 * denial_rate_percentile
                    + 0.20 * appeal_upheld_rate_percentile
                    + 0.20 * average_days_to_decision_percentile
                    + 0.15 * underpayment_rate_percentile
                    + 0.10 * documentation_denial_share_percentile
                ) >= 75 THEN 'Contracting review required'
                WHEN 100 * (
                    0.35 * denial_rate_percentile
                    + 0.20 * appeal_upheld_rate_percentile
                    + 0.20 * average_days_to_decision_percentile
                    + 0.15 * underpayment_rate_percentile
                    + 0.10 * documentation_denial_share_percentile
                ) >= 50 THEN 'High friction'
                WHEN 100 * (
                    0.35 * denial_rate_percentile
                    + 0.20 * appeal_upheld_rate_percentile
                    + 0.20 * average_days_to_decision_percentile
                    + 0.15 * underpayment_rate_percentile
                    + 0.10 * documentation_denial_share_percentile
                ) >= 25 THEN 'Moderate friction'
                ELSE 'Low friction'
            END AS friction_tier
        FROM ranked
        """
    )


def _build_quality_results(con, tolerance: float) -> None:
    checks = [
        (
            "benchmark_claims_received_gte_denied",
            "SELECT COUNT(*) = 0 FROM gold.fact_denial_benchmark WHERE claims_received < claims_denied",
        ),
        (
            "denial_rates_between_zero_and_one",
            "SELECT COUNT(*) = 0 FROM mart.mart_denial_rate WHERE denial_rate < 0 OR denial_rate > 1",
        ),
        (
            "every_denied_claim_has_one_reason",
            "SELECT COUNT(*) = 0 FROM (SELECT claim_key, COUNT(*) AS reason_count FROM gold.fact_denial GROUP BY claim_key HAVING reason_count <> 1)",
        ),
        (
            "every_appeal_maps_to_denial",
            "SELECT COUNT(*) = 0 FROM gold.fact_appeal a LEFT JOIN gold.fact_denial d ON a.denial_key = d.denial_key WHERE d.denial_key IS NULL",
        ),
        (
            "work_queue_priority_not_null",
            "SELECT COUNT(*) = 0 FROM mart.mart_denial_work_queue WHERE priority_score IS NULL OR recommended_action IS NULL",
        ),
        (
            "closed_denials_excluded_from_open_queue",
            "SELECT COUNT(*) = 0 FROM mart.mart_denial_work_queue w JOIN gold.fact_claim c ON w.claim_id = c.claim_id JOIN gold.fact_denial d ON c.claim_key = d.claim_key WHERE d.denial_status = 'Closed'",
        ),
        (
            "price_rates_numeric_and_sourced",
            "SELECT COUNT(*) = 0 FROM gold.fact_contract_rate WHERE payer_negotiated_rate IS NULL OR rate_source_file IS NULL OR rate_confidence_score IS NULL",
        ),
        (
            "high_confidence_underpayment_only",
            "SELECT COUNT(*) = 0 FROM mart.mart_underpayment_opportunity WHERE contract_review_flag AND COALESCE(rate_confidence_score, 0) < 0.75",
        ),
        (
            "simulation_calibration_within_tolerance",
            f"""
            SELECT COUNT(*) = 0
            FROM sim.calibration_report
            WHERE simulated_claims >= 30
              AND deterministic_denials * 1.0 / simulated_claims <= benchmark_denial_rate + {tolerance}
              AND calibration_error > {tolerance}
            """,
        ),
        (
            "no_phi_flagged_in_source_registry",
            "SELECT COUNT(*) = 0 FROM raw.source_registry WHERE contains_phi",
        ),
    ]

    con.execute(
        """
        CREATE OR REPLACE TABLE dq.quality_results (
            check_name VARCHAR,
            passed BOOLEAN,
            checked_at TIMESTAMP,
            severity VARCHAR
        )
        """
    )
    for name, sql in checks:
        passed = bool(con.execute(sql).fetchone()[0])
        con.execute(
            "INSERT INTO dq.quality_results VALUES (?, ?, CURRENT_TIMESTAMP, ?)",
            [name, passed, "error" if not passed else "info"],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate denials, appeals, revenue leakage, and marts.")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()

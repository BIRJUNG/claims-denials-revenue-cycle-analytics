from __future__ import annotations

import argparse

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas, table_exists


def run(config_path: str) -> None:
    cfg = load_config(config_path)
    con = connect(cfg.database_path)
    create_schemas(con)

    if not table_exists(con, "bronze", "synthetic_claims"):
        raise RuntimeError("Missing bronze tables. Run claims_denials_rcm.ingest first.")

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.issuer AS
        SELECT DISTINCT
            issuer_id,
            issuer_name,
            state_code,
            market_type,
            source_year
        FROM bronze.exchange_plan_puf
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.plan AS
        SELECT DISTINCT
            plan_id,
            issuer_id,
            plan_year,
            plan_name,
            metal_level,
            market_type,
            network_type,
            state_code,
            service_area_id,
            qhp_flag,
            closed_network_flag
        FROM bronze.exchange_plan_puf
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.member_simulated AS
        SELECT DISTINCT
            member_id,
            age_band,
            sex,
            state_code,
            risk_segment,
            coverage_status,
            plan_id
        FROM bronze.synthetic_members
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.provider AS
        SELECT DISTINCT
            npi,
            provider_name,
            provider_type,
            specialty_group,
            state_code,
            taxonomy_code,
            network_status
        FROM bronze.nppes_provider
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.service AS
        SELECT DISTINCT
            service_code,
            service_description,
            service_type,
            service_line,
            revenue_center,
            requires_prior_auth_flag,
            high_documentation_risk_flag,
            medical_necessity_review_flag
        FROM bronze.service_reference
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.denial_reason AS
        SELECT
            denial_reason_code,
            denial_reason_category,
            denial_reason_description,
            preventable_flag,
            front_end_edit_flag,
            appealable_flag,
            typical_owner,
            base_recovery_probability
        FROM bronze.denial_reason_taxonomy
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.claim AS
        SELECT
            c.claim_id,
            c.member_id,
            c.plan_id,
            p.issuer_id,
            c.npi,
            c.service_code,
            CAST(c.claim_received_date AS DATE) AS claim_received_date,
            CAST(c.service_from_date AS DATE) AS service_from_date,
            CAST(c.service_thru_date AS DATE) AS service_thru_date,
            CAST(c.adjudication_date AS DATE) AS adjudication_date,
            c.claim_type,
            c.submitted_amount,
            c.allowed_amount,
            c.expected_payment_amount,
            c.network_status,
            c.prior_auth_required_flag,
            c.prior_auth_present_flag,
            c.documentation_required_flag,
            c.documentation_present_flag,
            c.timely_filing_flag,
            c.duplicate_claim_flag,
            c.diagnosis_procedure_mismatch_flag,
            c.simulated_flag
        FROM bronze.synthetic_claims c
        JOIN silver.plan p ON c.plan_id = p.plan_id
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.denial_benchmark AS
        WITH base AS (
            SELECT
                *,
                claims_denied_in_network + claims_denied_out_of_network AS total_denied
            FROM bronze.transparency_coverage_puf
        ),
        network_rows AS (
            SELECT
                issuer_id,
                plan_id,
                plan_year,
                benchmark_year,
                state_code,
                'In-network' AS network_status,
                claims_received_in_network AS claims_received,
                claims_denied_in_network AS claims_denied,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_filed * claims_denied_in_network * 1.0 / total_denied END AS appeals_filed,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_upheld * claims_denied_in_network * 1.0 / total_denied END AS appeals_upheld,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_overturned * claims_denied_in_network * 1.0 / total_denied END AS appeals_overturned,
                denied_prior_auth_or_referral,
                denied_services_excluded,
                denied_medical_necessity,
                denied_benefit_limit,
                denied_member_not_covered,
                denied_investigational,
                denied_administrative,
                denied_other
            FROM base
            UNION ALL
            SELECT
                issuer_id,
                plan_id,
                plan_year,
                benchmark_year,
                state_code,
                'Out-of-network' AS network_status,
                claims_received_out_of_network AS claims_received,
                claims_denied_out_of_network AS claims_denied,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_filed * claims_denied_out_of_network * 1.0 / total_denied END AS appeals_filed,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_upheld * claims_denied_out_of_network * 1.0 / total_denied END AS appeals_upheld,
                CASE WHEN total_denied = 0 THEN 0 ELSE appeals_overturned * claims_denied_out_of_network * 1.0 / total_denied END AS appeals_overturned,
                0 AS denied_prior_auth_or_referral,
                denied_out_of_network AS denied_services_excluded,
                0 AS denied_medical_necessity,
                0 AS denied_benefit_limit,
                0 AS denied_member_not_covered,
                0 AS denied_investigational,
                0 AS denied_administrative,
                0 AS denied_other
            FROM base
        )
        SELECT
            *,
            claims_denied * 1.0 / NULLIF(claims_received, 0) AS denial_rate,
            appeals_filed * 1.0 / NULLIF(claims_denied, 0) AS appeal_rate,
            appeals_upheld * 1.0 / NULLIF(appeals_filed, 0) AS appeal_upheld_rate,
            appeals_overturned * 1.0 / NULLIF(appeals_filed, 0) AS appeal_overturn_rate
        FROM network_rows
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE silver.contract_rate AS
        SELECT
            npi,
            issuer_id,
            plan_id,
            service_code,
            CAST(rate_effective_date AS DATE) AS rate_effective_date,
            gross_charge,
            discounted_cash_price,
            payer_negotiated_rate,
            deidentified_min_rate,
            deidentified_max_rate,
            rate_source_file,
            rate_confidence_score
        FROM bronze.price_transparency_rates
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_date AS
        SELECT
            CAST(STRFTIME(d, '%Y%m%d') AS INTEGER) AS date_key,
            CAST(d AS DATE) AS full_date,
            YEAR(d) AS calendar_year,
            QUARTER(d) AS calendar_quarter,
            MONTH(d) AS calendar_month,
            STRFTIME(d, '%Y-%m') AS year_month,
            DAYOFWEEK(d) AS day_of_week
        FROM generate_series(DATE '2023-01-01', DATE '2027-12-31', INTERVAL 1 DAY) AS t(d)
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_issuer AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY issuer_id) AS issuer_key,
            issuer_id,
            issuer_name,
            state_code,
            market_type,
            source_year
        FROM silver.issuer
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_plan AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY plan_id) AS plan_key,
            p.plan_id,
            i.issuer_key,
            p.plan_year,
            p.plan_name,
            p.metal_level,
            p.market_type,
            p.network_type,
            p.state_code,
            p.service_area_id,
            p.qhp_flag,
            p.closed_network_flag
        FROM silver.plan p
        JOIN gold.dim_issuer i ON p.issuer_id = i.issuer_id
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_member_simulated AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY m.member_id) AS member_key,
            m.member_id,
            m.age_band,
            m.sex,
            m.state_code,
            m.risk_segment,
            m.coverage_status,
            p.plan_key
        FROM silver.member_simulated m
        JOIN gold.dim_plan p ON m.plan_id = p.plan_id
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_provider AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY npi) AS provider_key,
            npi,
            provider_name,
            provider_type,
            specialty_group,
            state_code,
            taxonomy_code,
            network_status
        FROM silver.provider
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_service AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY service_code) AS service_key,
            service_code,
            service_description,
            service_type,
            service_line,
            revenue_center,
            requires_prior_auth_flag,
            high_documentation_risk_flag,
            medical_necessity_review_flag
        FROM silver.service
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.dim_denial_reason AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY denial_reason_code) AS denial_reason_key,
            denial_reason_code,
            denial_reason_category,
            denial_reason_description,
            preventable_flag,
            front_end_edit_flag,
            appealable_flag,
            typical_owner,
            base_recovery_probability
        FROM silver.denial_reason
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_claim AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY c.claim_id) AS claim_key,
            c.claim_id,
            m.member_key,
            p.plan_key,
            i.issuer_key,
            pr.provider_key,
            s.service_key,
            r.date_key AS claim_received_date_key,
            sf.date_key AS service_from_date_key,
            st.date_key AS service_thru_date_key,
            a.date_key AS adjudication_date_key,
            c.claim_type,
            'Unsimulated' AS claim_status,
            c.submitted_amount,
            c.allowed_amount,
            c.expected_payment_amount,
            0.0 AS paid_amount,
            0.0 AS member_responsibility_amount,
            c.network_status,
            c.prior_auth_required_flag,
            c.prior_auth_present_flag,
            c.documentation_required_flag,
            c.documentation_present_flag,
            c.timely_filing_flag,
            c.duplicate_claim_flag,
            c.diagnosis_procedure_mismatch_flag,
            c.simulated_flag
        FROM silver.claim c
        JOIN gold.dim_member_simulated m ON c.member_id = m.member_id
        JOIN gold.dim_plan p ON c.plan_id = p.plan_id
        JOIN gold.dim_issuer i ON c.issuer_id = i.issuer_id
        JOIN gold.dim_provider pr ON c.npi = pr.npi
        JOIN gold.dim_service s ON c.service_code = s.service_code
        JOIN gold.dim_date r ON c.claim_received_date = r.full_date
        JOIN gold.dim_date sf ON c.service_from_date = sf.full_date
        JOIN gold.dim_date st ON c.service_thru_date = st.full_date
        JOIN gold.dim_date a ON c.adjudication_date = a.full_date
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_denial_benchmark AS
        SELECT
            i.issuer_key,
            p.plan_key,
            b.plan_year,
            b.benchmark_year,
            b.network_status,
            CAST(b.claims_received AS BIGINT) AS claims_received,
            CAST(b.claims_denied AS BIGINT) AS claims_denied,
            CAST(ROUND(b.appeals_filed) AS BIGINT) AS appeals_filed,
            CAST(ROUND(b.appeals_upheld) AS BIGINT) AS appeals_upheld,
            CAST(ROUND(b.appeals_overturned) AS BIGINT) AS appeals_overturned,
            b.denial_rate,
            b.appeal_rate,
            b.appeal_upheld_rate,
            b.appeal_overturn_rate,
            b.denied_prior_auth_or_referral,
            b.denied_services_excluded,
            b.denied_medical_necessity,
            b.denied_benefit_limit,
            b.denied_member_not_covered,
            b.denied_investigational,
            b.denied_administrative,
            b.denied_other
        FROM silver.denial_benchmark b
        JOIN gold.dim_issuer i ON b.issuer_id = i.issuer_id
        JOIN gold.dim_plan p ON b.plan_id = p.plan_id
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gold.fact_contract_rate AS
        SELECT
            ROW_NUMBER() OVER (ORDER BY pr.provider_key, i.issuer_key, p.plan_key, s.service_key) AS contract_rate_key,
            pr.provider_key,
            i.issuer_key,
            p.plan_key,
            s.service_key,
            cr.rate_effective_date,
            cr.gross_charge,
            cr.discounted_cash_price,
            cr.payer_negotiated_rate,
            cr.deidentified_min_rate,
            cr.deidentified_max_rate,
            cr.rate_source_file,
            cr.rate_confidence_score
        FROM silver.contract_rate cr
        JOIN gold.dim_provider pr ON cr.npi = pr.npi
        JOIN gold.dim_issuer i ON cr.issuer_id = i.issuer_id
        JOIN gold.dim_plan p ON cr.plan_id = p.plan_id
        JOIN gold.dim_service s ON cr.service_code = s.service_code
        """
    )

    print(f"Warehouse build complete: {cfg.database_path}")
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build silver and gold warehouse tables.")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()

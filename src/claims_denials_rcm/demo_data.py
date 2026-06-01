from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

DENIAL_REASON_ROWS = [
    ("ELIG", "Eligibility or coverage terminated", "Member inactive on date of service", True, True, False, "Eligibility", 0.12),
    ("AUTH", "Prior authorization missing", "Required authorization was missing or invalid", True, True, True, "Authorization", 0.45),
    ("MEDNEC", "Medical necessity", "Service did not meet payer medical necessity criteria", False, False, True, "Clinical documentation", 0.38),
    ("CODING", "Coding error", "Procedure, modifier, or diagnosis coding issue", True, True, True, "Coding", 0.52),
    ("DOC", "Missing documentation", "Medical record or attachment missing", True, True, True, "Clinical documentation", 0.62),
    ("DUP", "Duplicate claim", "Claim appears to duplicate an earlier submission", True, True, False, "Billing", 0.08),
    ("TIMELY", "Timely filing", "Claim filed outside contractual timely filing limit", True, True, True, "Billing", 0.18),
    ("COB", "Coordination of benefits", "Other coverage or primary payer issue", True, True, True, "Billing", 0.35),
    ("NONCOV", "Non-covered service", "Service excluded from benefit design", False, False, False, "Payer policy", 0.10),
    ("OON", "Out-of-network service", "Provider not contracted with closed network plan", False, False, True, "Contracting", 0.28),
    ("BENMAX", "Benefit maximum exceeded", "Member benefit limit reached", False, False, False, "Payer policy", 0.08),
    ("NPI", "Invalid provider identifier", "Billing or rendering provider identifier invalid", True, True, True, "Registration", 0.48),
    ("BUNDLE", "Bundling or modifier issue", "Bundling edit or missing modifier", True, True, True, "Coding", 0.42),
    ("INVEST", "Experimental/investigational", "Service considered experimental or cosmetic", False, False, True, "Payer policy", 0.16),
    ("REF", "Referral missing", "Referral required but missing", True, True, True, "Authorization", 0.40),
]

SERVICE_LINES = [
    ("INP", "Inpatient", "Facility", True, True, True),
    ("OPS", "Outpatient surgery", "Facility", True, True, True),
    ("ED", "Emergency department", "Facility", False, True, True),
    ("IMG", "Imaging", "Ancillary", True, True, True),
    ("LAB", "Lab", "Ancillary", False, False, False),
    ("DME", "Durable medical equipment", "Ancillary", True, True, False),
    ("EM", "Professional E/M", "Professional", False, False, False),
    ("BH", "Behavioral health", "Professional", True, True, True),
    ("RX", "Pharmacy", "Pharmacy", True, False, False),
    ("THER", "Therapy", "Professional", True, True, True),
]


@dataclass(frozen=True)
class DemoFrames:
    issuers: pd.DataFrame
    plans: pd.DataFrame
    members: pd.DataFrame
    providers: pd.DataFrame
    services: pd.DataFrame
    claims: pd.DataFrame
    benchmarks: pd.DataFrame
    contract_rates: pd.DataFrame
    denial_reasons: pd.DataFrame


def generate_demo_frames(
    *,
    seed: int = 42,
    benchmark_year: int = 2024,
    plan_year: int = 2026,
    claim_count: int = 3500,
    member_count: int = 700,
    provider_count: int = 120,
) -> DemoFrames:
    rng = np.random.default_rng(seed)

    states = ["CA", "TX", "FL", "NY", "PA", "IL"]
    issuer_names = [
        "Apex Health",
        "Blue Valley Health",
        "Canyon Care",
        "Evergreen Mutual",
        "Harbor Choice",
        "Summit Assurance",
    ]
    issuers = pd.DataFrame(
        {
            "issuer_id": [f"ISS{i + 1:03d}" for i in range(len(issuer_names))],
            "issuer_name": issuer_names,
            "state_code": states,
            "market_type": ["Individual"] * len(issuer_names),
            "source_year": [benchmark_year] * len(issuer_names),
        }
    )

    metal_levels = ["Bronze", "Silver", "Gold"]
    network_types = ["HMO", "PPO", "EPO"]
    plan_rows = []
    for issuer_idx, issuer in issuers.iterrows():
        for plan_num in range(1, 4):
            plan_rows.append(
                {
                    "plan_id": f"{issuer.issuer_id}-P{plan_num}",
                    "issuer_id": issuer.issuer_id,
                    "plan_year": plan_year,
                    "plan_name": f"{issuer.issuer_name} {metal_levels[plan_num - 1]} {network_types[(issuer_idx + plan_num) % 3]}",
                    "metal_level": metal_levels[plan_num - 1],
                    "market_type": "Individual",
                    "network_type": network_types[(issuer_idx + plan_num) % 3],
                    "state_code": issuer.state_code,
                    "service_area_id": f"SA-{issuer.state_code}-{plan_num}",
                    "qhp_flag": True,
                    "closed_network_flag": network_types[(issuer_idx + plan_num) % 3] in {"HMO", "EPO"},
                }
            )
    plans = pd.DataFrame(plan_rows)

    members = pd.DataFrame(
        {
            "member_id": [f"MBR{i + 1:06d}" for i in range(member_count)],
            "age_band": rng.choice(["0-17", "18-34", "35-49", "50-64", "65+"], member_count, p=[0.11, 0.24, 0.27, 0.30, 0.08]),
            "sex": rng.choice(["F", "M"], member_count),
            "risk_segment": rng.choice(["Low", "Moderate", "High"], member_count, p=[0.48, 0.37, 0.15]),
            "coverage_status": rng.choice(["Active", "Inactive"], member_count, p=[0.96, 0.04]),
            "plan_id": rng.choice(plans["plan_id"], member_count),
        }
    )
    members = members.merge(plans[["plan_id", "state_code"]], on="plan_id", how="left")

    provider_types = ["Facility", "Professional", "Ancillary"]
    specialty_groups = ["Hospital", "Primary care", "Surgery", "Radiology", "Lab", "Behavioral health", "Therapy", "DME"]
    providers = pd.DataFrame(
        {
            "npi": [f"1{rng.integers(100000000, 999999999)}" for _ in range(provider_count)],
            "provider_name": [f"Provider Group {i + 1:03d}" for i in range(provider_count)],
            "provider_type": rng.choice(provider_types, provider_count, p=[0.22, 0.58, 0.20]),
            "specialty_group": rng.choice(specialty_groups, provider_count),
            "state_code": rng.choice(states, provider_count),
            "taxonomy_code": [f"20{rng.integers(1000, 9999)}X" for _ in range(provider_count)],
            "network_status": rng.choice(["In-network", "Out-of-network"], provider_count, p=[0.84, 0.16]),
        }
    )

    service_rows = []
    for idx, (prefix, line, service_type, auth, doc, med) in enumerate(SERVICE_LINES, start=1):
        for variant in range(1, 4):
            service_rows.append(
                {
                    "service_code": f"{prefix}{variant:03d}",
                    "service_description": f"{line} service {variant}",
                    "service_type": service_type,
                    "service_line": line,
                    "revenue_center": f"{idx:03d}",
                    "requires_prior_auth_flag": auth if variant != 1 else auth and rng.random() > 0.25,
                    "high_documentation_risk_flag": doc if variant != 3 else doc and rng.random() > 0.20,
                    "medical_necessity_review_flag": med if variant != 2 else med and rng.random() > 0.20,
                }
            )
    services = pd.DataFrame(service_rows)

    denial_reasons = pd.DataFrame(
        DENIAL_REASON_ROWS,
        columns=[
            "denial_reason_code",
            "denial_reason_category",
            "denial_reason_description",
            "preventable_flag",
            "front_end_edit_flag",
            "appealable_flag",
            "typical_owner",
            "base_recovery_probability",
        ],
    )

    benchmark_rows = []
    for _, plan in plans.iterrows():
        base_rate = float(rng.uniform(0.115, 0.255))
        claims_received_in = int(rng.integers(8500, 34000))
        claims_received_oon = int(rng.integers(450, 3400))
        denied_in = int(round(claims_received_in * base_rate))
        denied_oon = int(round(claims_received_oon * min(base_rate + rng.uniform(0.08, 0.18), 0.58)))
        appeals = int(round((denied_in + denied_oon) * rng.uniform(0.006, 0.022)))
        overturned = int(round(appeals * rng.uniform(0.28, 0.47)))
        upheld = max(appeals - overturned - int(round(appeals * 0.05)), 0)
        admin = int(round(denied_in * rng.uniform(0.22, 0.34)))
        other = int(round(denied_in * rng.uniform(0.22, 0.38)))
        auth = int(round(denied_in * rng.uniform(0.07, 0.13)))
        oon_reason = int(round(denied_oon * rng.uniform(0.72, 0.91)))
        excluded = int(round(denied_in * rng.uniform(0.10, 0.18)))
        mednec = int(round(denied_in * rng.uniform(0.03, 0.09)))
        benefit = int(round(denied_in * rng.uniform(0.01, 0.04)))
        member_not_covered = int(round(denied_in * rng.uniform(0.03, 0.08)))
        investigational = int(round(denied_in * rng.uniform(0.01, 0.03)))
        benchmark_rows.append(
            {
                "issuer_id": plan.issuer_id,
                "plan_id": plan.plan_id,
                "plan_year": plan.plan_year,
                "benchmark_year": benchmark_year,
                "state_code": plan.state_code,
                "network_type": plan.network_type,
                "claims_received_in_network": claims_received_in,
                "claims_denied_in_network": denied_in,
                "claims_received_out_of_network": claims_received_oon,
                "claims_denied_out_of_network": denied_oon,
                "appeals_filed": appeals,
                "appeals_upheld": upheld,
                "appeals_overturned": overturned,
                "denied_prior_auth_or_referral": auth,
                "denied_out_of_network": oon_reason,
                "denied_services_excluded": excluded,
                "denied_medical_necessity": mednec,
                "denied_benefit_limit": benefit,
                "denied_member_not_covered": member_not_covered,
                "denied_investigational": investigational,
                "denied_administrative": admin,
                "denied_other": other,
            }
        )
    benchmarks = pd.DataFrame(benchmark_rows)

    start = date(2024, 1, 1)
    claim_member_idx = rng.integers(0, len(members), claim_count)
    claim_service_idx = rng.integers(0, len(services), claim_count)
    claim_provider_idx = rng.integers(0, len(providers), claim_count)
    claim_members = members.iloc[claim_member_idx].reset_index(drop=True)
    claim_services = services.iloc[claim_service_idx].reset_index(drop=True)
    claim_providers = providers.iloc[claim_provider_idx].reset_index(drop=True)
    submitted = np.round(rng.lognormal(mean=7.35, sigma=0.78, size=claim_count), 2)
    allowed = np.round(submitted * rng.uniform(0.32, 0.72, claim_count), 2)
    service_offsets = rng.integers(0, 330, claim_count)
    received_lag = rng.integers(3, 35, claim_count)
    adjudication_lag = rng.integers(5, 48, claim_count)
    claims = pd.DataFrame(
        {
            "claim_id": [f"CLM{i + 1:08d}" for i in range(claim_count)],
            "member_id": claim_members["member_id"],
            "plan_id": claim_members["plan_id"],
            "npi": claim_providers["npi"],
            "service_code": claim_services["service_code"],
            "service_from_date": [start + timedelta(days=int(x)) for x in service_offsets],
            "service_thru_date": [start + timedelta(days=int(x + rng.integers(0, 3))) for x in service_offsets],
            "claim_received_date": [start + timedelta(days=int(service_offsets[i] + received_lag[i])) for i in range(claim_count)],
            "adjudication_date": [start + timedelta(days=int(service_offsets[i] + received_lag[i] + adjudication_lag[i])) for i in range(claim_count)],
            "claim_type": np.where(claim_services["service_type"].eq("Facility"), "Institutional", "Professional"),
            "submitted_amount": submitted,
            "allowed_amount": allowed,
            "expected_payment_amount": np.round(allowed * rng.uniform(0.72, 0.92, claim_count), 2),
            "network_status": claim_providers["network_status"],
            "prior_auth_required_flag": claim_services["requires_prior_auth_flag"].astype(bool),
            "prior_auth_present_flag": rng.choice([True, False], claim_count, p=[0.89, 0.11]),
            "documentation_required_flag": claim_services["high_documentation_risk_flag"].astype(bool),
            "documentation_present_flag": rng.choice([True, False], claim_count, p=[0.88, 0.12]),
            "timely_filing_flag": rng.choice([True, False], claim_count, p=[0.965, 0.035]),
            "duplicate_claim_flag": rng.choice([True, False], claim_count, p=[0.022, 0.978]),
            "diagnosis_procedure_mismatch_flag": rng.choice([True, False], claim_count, p=[0.06, 0.94]),
            "simulated_flag": True,
        }
    )

    rate_rows = []
    sample_facilities = providers[providers["provider_type"].eq("Facility")].head(5)
    sample_services = services[services["service_line"].isin(["Outpatient surgery", "Imaging", "Lab", "Emergency department"])].head(12)
    for _, provider in sample_facilities.iterrows():
        for _, plan in plans.head(10).iterrows():
            for _, service in sample_services.iterrows():
                gross = float(rng.uniform(650, 18000))
                negotiated = gross * float(rng.uniform(0.24, 0.56))
                rate_rows.append(
                    {
                        "npi": provider.npi,
                        "issuer_id": plan.issuer_id,
                        "plan_id": plan.plan_id,
                        "service_code": service.service_code,
                        "rate_effective_date": date(plan_year, 1, 1),
                        "gross_charge": round(gross, 2),
                        "discounted_cash_price": round(gross * float(rng.uniform(0.35, 0.65)), 2),
                        "payer_negotiated_rate": round(negotiated, 2),
                        "deidentified_min_rate": round(negotiated * 0.82, 2),
                        "deidentified_max_rate": round(negotiated * 1.26, 2),
                        "rate_source_file": f"demo_hpt_{provider.state_code.lower()}_{provider.name if hasattr(provider, 'name') else 'facility'}.csv",
                        "rate_confidence_score": round(float(rng.uniform(0.76, 0.96)), 3),
                    }
                )
    contract_rates = pd.DataFrame(rate_rows)

    return DemoFrames(
        issuers=issuers,
        plans=plans,
        members=members,
        providers=providers,
        services=services,
        claims=claims,
        benchmarks=benchmarks,
        contract_rates=contract_rates,
        denial_reasons=denial_reasons,
    )

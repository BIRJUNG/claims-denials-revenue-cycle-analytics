from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone

import pandas as pd

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas
from claims_denials_rcm.demo_data import generate_demo_frames


def _write_df(con, qualified_name: str, df: pd.DataFrame) -> None:
    view_name = qualified_name.replace(".", "_") + "_df"
    con.register(view_name, df)
    con.execute(f"CREATE OR REPLACE TABLE {qualified_name} AS SELECT * FROM {view_name}")
    con.unregister(view_name)


def _checksum_frame(df: pd.DataFrame) -> str:
    payload = pd.util.hash_pandas_object(df, index=True).values.tobytes()
    return hashlib.sha256(payload).hexdigest()


def run(config_path: str) -> None:
    cfg = load_config(config_path)
    con = connect(cfg.database_path)
    create_schemas(con)

    sim = cfg.simulation
    frames = generate_demo_frames(
        seed=cfg.random_seed,
        benchmark_year=int(sim.get("benchmark_year", 2024)),
        plan_year=int(sim.get("plan_year", 2026)),
        claim_count=int(sim.get("claim_count", 3500)),
        member_count=int(sim.get("member_count", 700)),
        provider_count=int(sim.get("provider_count", 120)),
    )

    bronze_tables = {
        "bronze.exchange_plan_puf": frames.plans.merge(frames.issuers, on=["issuer_id", "state_code", "market_type"], how="left"),
        "bronze.transparency_coverage_puf": frames.benchmarks,
        "bronze.synthetic_members": frames.members,
        "bronze.synthetic_claims": frames.claims,
        "bronze.nppes_provider": frames.providers,
        "bronze.service_reference": frames.services,
        "bronze.price_transparency_rates": frames.contract_rates,
        "bronze.denial_reason_taxonomy": frames.denial_reasons,
    }

    registry_rows = []
    loaded_at = datetime.now(timezone.utc).isoformat()
    for qualified_name, df in bronze_tables.items():
        _write_df(con, qualified_name, df)
        registry_rows.append(
            {
                "source_name": qualified_name,
                "source_kind": "demo_generated",
                "source_url": "See docs/data_sources.md",
                "row_count": len(df),
                "checksum_sha256": _checksum_frame(df),
                "loaded_at_utc": loaded_at,
                "contains_phi": False,
                "limitation": "Generated synthetic/demo data for portfolio MVP; replace with governed public source ingestion for production.",
            }
        )

    _write_df(con, "raw.source_registry", pd.DataFrame(registry_rows))
    print(f"Ingest complete: {cfg.database_path}")
    for row in registry_rows:
        print(f"  {row['source_name']}: {row['row_count']} rows")
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Create bronze demo/source tables.")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas, table_exists

EXPORT_TABLES = [
    "mart.mart_denial_rate",
    "mart.mart_appeal_performance",
    "mart.mart_revenue_leakage",
    "mart.mart_payer_scorecard",
    "mart.mart_service_line_denials",
    "mart.mart_denial_work_queue",
    "mart.mart_underpayment_opportunity",
    "ml.claim_denial_scores",
    "ml.appeal_success_scores",
    "ml.model_metrics",
    "ml.model_feature_importance",
    "dq.quality_results",
    "raw.source_registry",
    "sim.calibration_report",
]


def run(config_path: str) -> None:
    cfg = load_config(config_path)
    con = connect(cfg.database_path)
    create_schemas(con)
    cfg.powerbi_exports_path.mkdir(parents=True, exist_ok=True)

    exported = []
    for qualified_name in EXPORT_TABLES:
        schema, table = qualified_name.split(".")
        if not table_exists(con, schema, table):
            continue
        out_path = cfg.powerbi_exports_path / f"{schema}_{table}.csv"
        con.execute(f"COPY {qualified_name} TO ? (HEADER, DELIMITER ',')", [str(out_path)])
        exported.append(out_path)

    print(f"Exported {len(exported)} tables to {cfg.powerbi_exports_path}")
    for path in exported:
        print(f"  {path}")
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Export marts and ML tables for Power BI.")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()

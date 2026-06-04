from __future__ import annotations

from pathlib import Path
import json

import duckdb
import pandas as pd
import yaml

from claims_denials_rcm import build_warehouse, export_powerbi, ingest, release, simulate_denials, sql_analytics, train_models
from claims_denials_rcm.train_models import _preprocessor
from scripts import build_static_dashboard


def _test_config(tmp_path: Path) -> Path:
    values = {
        "project": {"name": "test", "mode": "portfolio_mvp", "random_seed": 42},
        "paths": {
            "database": str(tmp_path / "revenue_cycle.duckdb"),
            "raw_dir": str(tmp_path / "raw"),
            "interim_dir": str(tmp_path / "interim"),
            "processed_dir": str(tmp_path),
            "powerbi_exports": str(tmp_path / "exports"),
            "reports_dir": str(tmp_path / "reports"),
            "blueprint": "docs/Claims_Denials_Revenue_Cycle_Analytics_Blueprint.md",
        },
        "simulation": {
            "benchmark_year": 2024,
            "plan_year": 2026,
            "claim_count": 3500,
            "member_count": 700,
            "provider_count": 120,
            "calibration_tolerance_pct_points": 2.0,
            "high_confidence_rate_threshold": 0.75,
        },
        "models": {"test_size": 0.25, "top_k_share": 0.10},
        "exports": {"csv": True, "parquet": False},
    }
    path = tmp_path / "project.yml"
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    return path


def test_warehouse_simulation_and_export_smoke(tmp_path: Path) -> None:
    config = _test_config(tmp_path)

    ingest.run(str(config))
    build_warehouse.run(str(config))
    simulate_denials.run(str(config))
    train_models.run(str(config))
    export_powerbi.run(str(config))

    con = duckdb.connect(str(tmp_path / "revenue_cycle.duckdb"))
    try:
        assert con.execute("SELECT COUNT(*) FROM gold.fact_claim").fetchone()[0] == 3500
        assert con.execute("SELECT COUNT(*) FROM gold.fact_denial").fetchone()[0] > 0
        assert con.execute("SELECT COUNT(*) FROM gold.fact_appeal").fetchone()[0] > 0
        assert con.execute("SELECT COUNT(*) FROM mart.mart_denial_work_queue").fetchone()[0] > 0
        assert con.execute("SELECT COUNT(*) FROM dq.quality_results WHERE NOT passed").fetchone()[0] == 0
    finally:
        con.close()

    assert (tmp_path / "exports" / "mart_mart_denial_work_queue.csv").exists()
    sql_summary_path = sql_analytics.run(str(config))
    sql_summary = json.loads(sql_summary_path.read_text(encoding="utf-8"))
    assert {item["name"] for item in sql_summary} >= {"payer_friction_leaders", "denial_recovery_work_queue"}
    manifest_path = release.run(str(config))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["quality"]["status"] == "PASS"
    assert manifest["record_counts"]["mart.mart_denial_work_queue"] > 0
    dashboard_path = build_static_dashboard.build(str(config), tmp_path / "dist")
    assert dashboard_path.exists()
    assert "Denial Recovery Work Queue" in dashboard_path.read_text(encoding="utf-8")


def test_model_preprocessor_treats_pandas_string_dtype_as_categorical() -> None:
    df = pd.DataFrame(
        {
            "claim_type": pd.Series(["Professional", "Institutional"], dtype="string"),
            "allowed_amount": [100.0, 250.0],
            "denied_flag": [0, 1],
        }
    )

    _, _, ordered_columns = _preprocessor(df, "denied_flag")

    assert ordered_columns == ["claim_type", "allowed_amount"]

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas, table_exists
from claims_denials_rcm.export_powerbi import EXPORT_TABLES


def run(config_path: str) -> Path:
    cfg = load_config(config_path)
    reports_dir = cfg.resolve(cfg.values["paths"]["reports_dir"])
    manifest_path = reports_dir / "release_manifest.json"
    reports_dir.mkdir(parents=True, exist_ok=True)
    con = connect(cfg.database_path)
    create_schemas(con)
    try:
        row_counts = {}
        for qualified_name in EXPORT_TABLES:
            schema, table = qualified_name.split(".")
            if table_exists(con, schema, table):
                row_counts[qualified_name] = int(con.execute(f"SELECT COUNT(*) FROM {qualified_name}").fetchone()[0])
        quality = _quality_summary(con)
        metrics = _model_metrics(con)
    finally:
        con.close()

    manifest = {
        "project": "Claims Denials, Appeals & Revenue Cycle Intelligence",
        "portfolio_owner": "Birjung Thapa",
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "data_policy": "Synthetic demo data only; no PHI, patient identifiers, or real payer adjudication records.",
        "deployment": {
            "github_pages_url": "https://birjung.github.io/claims-denials-revenue-cycle-analytics/",
            "static_site_artifact": "dist/index.html",
            "workflow": ".github/workflows/deploy-pages.yml",
        },
        "outputs": {
            "duckdb_warehouse": _relative(cfg.database_path, cfg.root),
            "powerbi_export_dir": _relative(cfg.powerbi_exports_path, cfg.root),
            "release_manifest": _relative(manifest_path, cfg.root),
            "sql_analytics_summary": _relative(reports_dir / "sql_analytics_summary.json", cfg.root),
            "sql_analytics_dir": _relative(reports_dir / "sql_analytics", cfg.root),
        },
        "quality": quality,
        "record_counts": row_counts,
        "model_metrics": metrics,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest_path


def _quality_summary(con: Any) -> dict[str, Any]:
    if not table_exists(con, "dq", "quality_results"):
        return {"status": "UNKNOWN", "checks": 0, "failures": 0}
    checks, failures = con.execute(
        """
        SELECT COUNT(*) AS checks, SUM(CASE WHEN passed THEN 0 ELSE 1 END) AS failures
        FROM dq.quality_results
        """
    ).fetchone()
    failures = int(failures or 0)
    return {"status": "PASS" if failures == 0 else "FAIL", "checks": int(checks), "failures": failures}


def _model_metrics(con: Any) -> dict[str, dict[str, float]]:
    if not table_exists(con, "ml", "model_metrics"):
        return {}
    rows = con.execute(
        """
        SELECT model_name, metric_name, metric_value
        FROM ml.model_metrics
        ORDER BY model_name, metric_name
        """
    ).fetchall()
    metrics: dict[str, dict[str, float]] = {}
    for model_name, metric_name, metric_value in rows:
        metrics.setdefault(str(model_name), {})[str(metric_name)] = float(metric_value)
    return metrics


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()

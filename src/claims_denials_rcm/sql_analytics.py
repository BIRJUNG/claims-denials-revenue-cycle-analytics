from __future__ import annotations

import json
from pathlib import Path

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas


DEFAULT_SQL_PATH = Path("sql") / "07_analytics" / "revenue_cycle_portfolio_queries.sql"


def run(config_path: str, sql_path: str | Path = DEFAULT_SQL_PATH) -> Path:
    cfg = load_config(config_path)
    query_path = _resolve_sql_path(cfg.root, Path(sql_path))
    output_dir = cfg.resolve(cfg.values["paths"]["reports_dir"]) / "sql_analytics"
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    con = connect(cfg.database_path)
    create_schemas(con)
    try:
        for name, query in _load_named_queries(query_path).items():
            frame = con.execute(query).df()
            csv_path = output_dir / f"{name}.csv"
            frame.to_csv(csv_path, index=False)
            summary.append(
                {
                    "name": name,
                    "sql_file": _relative(query_path, cfg.root),
                    "csv_path": _relative(csv_path, cfg.root),
                    "rows": int(len(frame)),
                    "columns": list(frame.columns),
                }
            )
    finally:
        con.close()
    summary_path = cfg.resolve(cfg.values["paths"]["reports_dir"]) / "sql_analytics_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary_path


def _load_named_queries(path: Path) -> dict[str, str]:
    queries: dict[str, str] = {}
    current_name: str | None = None
    current_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("-- name:"):
            _store_query(queries, current_name, current_lines)
            current_name = stripped.split(":", 1)[1].strip()
            current_lines = []
        elif current_name:
            current_lines.append(line)
    _store_query(queries, current_name, current_lines)
    if not queries:
        raise ValueError(f"No named SQL queries found in {path}")
    return queries


def _resolve_sql_path(project_root: Path, sql_path: Path) -> Path:
    candidate = project_root / sql_path
    if candidate.exists():
        return candidate
    package_root = Path(__file__).resolve().parents[2]
    fallback = package_root / sql_path
    if fallback.exists():
        return fallback
    raise FileNotFoundError(f"SQL analytics file not found at {candidate} or {fallback}")


def _store_query(queries: dict[str, str], name: str | None, lines: list[str]) -> None:
    if not name:
        return
    query = "\n".join(lines).strip().rstrip(";")
    if query:
        queries[name] = query


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse

from claims_denials_rcm import build_warehouse, export_powerbi, ingest, release, simulate_denials, sql_analytics, train_models


DEFAULT_CONFIG = "config/project.yml"


def run(config_path: str = DEFAULT_CONFIG) -> None:
    steps = [
        ("ingest", ingest.run),
        ("warehouse", build_warehouse.run),
        ("simulation", simulate_denials.run),
        ("models", train_models.run),
        ("exports", export_powerbi.run),
        ("SQL analytics", sql_analytics.run),
        ("release manifest", release.run),
    ]
    for name, step in steps:
        print(f"Running {name}...")
        step(config_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the full revenue cycle analytics pipeline.")
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()

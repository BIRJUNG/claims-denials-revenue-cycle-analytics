from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ProjectConfig:
    root: Path
    values: dict[str, Any]

    @property
    def database_path(self) -> Path:
        return self.resolve(self.values["paths"]["database"])

    @property
    def random_seed(self) -> int:
        return int(self.values["project"].get("random_seed", 42))

    @property
    def simulation(self) -> dict[str, Any]:
        return self.values.get("simulation", {})

    @property
    def models(self) -> dict[str, Any]:
        return self.values.get("models", {})

    @property
    def powerbi_exports_path(self) -> Path:
        return self.resolve(self.values["paths"]["powerbi_exports"])

    def resolve(self, value: str | Path) -> Path:
        path = Path(value)
        if path.is_absolute():
            return path
        return self.root / path


def load_config(config_path: str | Path) -> ProjectConfig:
    config_file = Path(config_path).expanduser().resolve()
    with config_file.open("r", encoding="utf-8") as handle:
        values = yaml.safe_load(handle)
    root = config_file.parent.parent
    return ProjectConfig(root=root, values=values)

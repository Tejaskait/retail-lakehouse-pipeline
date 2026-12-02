from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Config:
    root: Path
    raw: Path
    lake: Path
    warehouse: Path
    generator: dict
    fail_on_critical: bool

    @property
    def bronze(self) -> Path:
        return self.lake / "bronze"

    @property
    def silver(self) -> Path:
        return self.lake / "silver"

    @property
    def gold(self) -> Path:
        return self.lake / "gold"

    @property
    def quarantine(self) -> Path:
        return self.lake / "quarantine"


def load_config(path: str | Path = "config/pipeline.yaml", root: str | Path | None = None) -> Config:
    path = Path(path)
    base = Path(root) if root else Path.cwd()
    with open(path if path.is_absolute() or root is None else base / path) as fh:
        data = yaml.safe_load(fh)
    paths = data["paths"]
    cfg = Config(
        root=base,
        raw=base / paths["raw"],
        lake=base / paths["lake"],
        warehouse=base / paths["warehouse"],
        generator=data["generator"],
        fail_on_critical=data.get("quality", {}).get("fail_on_critical", True),
    )
    cfg.warehouse.parent.mkdir(parents=True, exist_ok=True)
    return cfg

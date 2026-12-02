import pytest

from pipeline.config import Config
from pipeline.generate import generate
from pipeline.state import connect


@pytest.fixture()
def cfg(tmp_path):
    return Config(
        root=tmp_path,
        raw=tmp_path / "raw",
        lake=tmp_path / "lake",
        warehouse=tmp_path / "wh" / "test.duckdb",
        generator={"seed": 7, "start_date": "2026-10-01", "days": 4, "customers": 60, "products": 25, "orders_per_day": 80},
        fail_on_critical=True,
    )


@pytest.fixture()
def con(cfg):
    cfg.warehouse.parent.mkdir(parents=True, exist_ok=True)
    generate(cfg)
    connection = connect(cfg)
    yield connection
    connection.close()

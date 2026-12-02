from __future__ import annotations

from pathlib import Path

import duckdb

from .config import Config
from .logging_utils import get_logger

log = get_logger("gold")
SQL_FILE = Path(__file__).parent / "sql" / "gold.sql"
TABLES = [
    "dim_customer", "dim_product", "dim_date", "fact_order_items",
    "mart_daily_revenue", "mart_customer_ltv", "mart_product_performance",
]


def build_gold(cfg: Config, con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    con.execute(SQL_FILE.read_text().format(silver=cfg.silver.as_posix()))
    counts = {}
    for table in TABLES:
        target = cfg.gold / f"{table}.parquet"
        target.parent.mkdir(parents=True, exist_ok=True)
        con.execute(f"COPY gold.{table} TO '{target.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        counts[table] = con.execute(f"SELECT count(*) FROM gold.{table}").fetchone()[0]
        log.info("gold.%s: %d rows", table, counts[table])
    return counts

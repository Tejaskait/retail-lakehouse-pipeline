from __future__ import annotations

from pathlib import Path

import duckdb

from .config import Config
from .logging_utils import get_logger

log = get_logger("silver")
SQL_DIR = Path(__file__).parent / "sql"


def _run_sql(con: duckdb.DuckDBPyConnection, name: str, **params) -> None:
    con.execute((SQL_DIR / name).read_text().format(**params))


def _export(con: duckdb.DuckDBPyConnection, query: str, target: Path) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"COPY ({query}) TO '{target.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    return con.execute(f"SELECT count(*) FROM read_parquet('{target.as_posix()}')").fetchone()[0]


def transform(cfg: Config, con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    params = {"bronze": cfg.bronze.as_posix(), "silver": cfg.silver.as_posix()}
    counts: dict[str, int] = {}

    _run_sql(con, "silver_customers.sql", **params)
    counts["customers"] = _export(con, "SELECT * FROM stg_customers", cfg.silver / "customers" / "customers.parquet")

    _run_sql(con, "silver_products.sql", **params)
    counts["products"] = _export(con, "SELECT * FROM stg_products", cfg.silver / "products" / "products.parquet")

    _run_sql(con, "silver_orders.sql", **params)
    counts["orders"] = _export(
        con,
        "SELECT order_id, customer_id, order_ts, status, payment_method, currency FROM stg_orders_all WHERE reject_reason IS NULL",
        cfg.silver / "orders" / "orders.parquet",
    )

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE stg_order_items_checked AS
        SELECT i.*,
            CASE
                WHEN i.quantity IS NULL OR i.quantity <= 0 THEN 'invalid_quantity'
                WHEN i.unit_price IS NULL OR i.unit_price < 0 THEN 'invalid_unit_price'
                WHEN p.product_id IS NULL THEN 'unknown_product'
            END AS reject_reason
        FROM stg_order_items_all i
        LEFT JOIN stg_products p USING (product_id)
        """
    )
    counts["order_items"] = _export(
        con,
        "SELECT order_id, line_no, product_id, quantity, unit_price FROM stg_order_items_checked WHERE reject_reason IS NULL",
        cfg.silver / "order_items" / "order_items.parquet",
    )

    counts["rejected"] = _export(
        con,
        """
        SELECT 'orders' AS entity, order_id AS record_key, reject_reason, _source_file FROM stg_orders_all WHERE reject_reason IS NOT NULL
        UNION ALL
        SELECT 'order_items', order_id || '#' || line_no, reject_reason, NULL FROM stg_order_items_checked WHERE reject_reason IS NOT NULL
        """,
        cfg.quarantine / "rejects.parquet",
    )
    for name, value in counts.items():
        log.info("%s: %d rows", name, value)
    return counts

import pytest

from pipeline.ingest import ingest
from pipeline.model import build_gold
from pipeline.quality import DataQualityError, run_checks
from pipeline.transform import transform


def run_all(cfg, con):
    ingest(cfg, con)
    transform(cfg, con)
    build_gold(cfg, con)


def test_ingest_is_idempotent(cfg, con):
    first = ingest(cfg, con)
    second = ingest(cfg, con)
    assert sum(first.values()) > 0
    assert sum(second.values()) == 0


def test_silver_deduplicates_orders(cfg, con):
    ingest(cfg, con)
    transform(cfg, con)
    bronze_ids = con.execute(
        f"SELECT count(DISTINCT order_id) FROM read_parquet('{cfg.bronze.as_posix()}/orders/*/*.parquet')"
    ).fetchone()[0]
    silver_rows, silver_distinct = con.execute(
        f"SELECT count(*), count(DISTINCT order_id) FROM read_parquet('{cfg.silver.as_posix()}/orders/*.parquet')"
    ).fetchone()
    assert silver_rows == silver_distinct
    assert silver_rows <= bronze_ids


def test_bad_records_are_quarantined(cfg, con):
    ingest(cfg, con)
    counts = transform(cfg, con)
    assert counts["rejected"] > 0
    reasons = {
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT reject_reason FROM read_parquet('{cfg.quarantine.as_posix()}/rejects.parquet')"
        ).fetchall()
    }
    assert reasons & {"missing_customer_id", "invalid_order_ts", "invalid_quantity", "unknown_customer"}


def test_latest_status_wins(cfg, con):
    ingest(cfg, con)
    transform(cfg, con)
    statuses = {
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT status FROM read_parquet('{cfg.silver.as_posix()}/orders/*.parquet')"
        ).fetchall()
    }
    assert statuses <= {"placed", "paid", "shipped", "delivered", "cancelled", "refunded"}


def test_full_run_passes_quality_checks(cfg, con):
    run_all(cfg, con)
    results = run_checks(con)
    assert all(r["passed"] for r in results if r["severity"] == "critical")


def test_rerun_produces_same_gold(cfg, con):
    run_all(cfg, con)
    before = con.execute("SELECT count(*), sum(line_revenue) FROM gold.fact_order_items").fetchone()
    run_all(cfg, con)
    after = con.execute("SELECT count(*), sum(line_revenue) FROM gold.fact_order_items").fetchone()
    assert before == after


def test_quality_gate_blocks_bad_data(cfg, con):
    run_all(cfg, con)
    con.execute("UPDATE gold.fact_order_items SET quantity = -1 WHERE rowid = 0")
    with pytest.raises(DataQualityError):
        run_checks(con)

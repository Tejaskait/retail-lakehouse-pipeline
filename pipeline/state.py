from __future__ import annotations

import time
import uuid
from contextlib import contextmanager

import duckdb

from .config import Config

DDL = """
CREATE SCHEMA IF NOT EXISTS meta;
CREATE TABLE IF NOT EXISTS meta.ingestion_log (
    entity VARCHAR, source_file VARCHAR, sha256 VARCHAR, row_count BIGINT, ingested_at TIMESTAMP,
    PRIMARY KEY (sha256)
);
CREATE TABLE IF NOT EXISTS meta.pipeline_runs (
    run_id VARCHAR, stage VARCHAR, status VARCHAR, started_at TIMESTAMP, duration_s DOUBLE, detail VARCHAR
);
CREATE TABLE IF NOT EXISTS meta.dq_results (
    run_id VARCHAR, checked_at TIMESTAMP, check_name VARCHAR, severity VARCHAR,
    failed_rows BIGINT, passed BOOLEAN
);
"""


def connect(cfg: Config) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(cfg.warehouse))
    con.execute(DDL)
    return con


RUN_ID = uuid.uuid4().hex[:12]


@contextmanager
def tracked(con: duckdb.DuckDBPyConnection, stage: str):
    started = time.time()
    detail = {"value": ""}
    try:
        yield detail
    except Exception as exc:
        con.execute(
            "INSERT INTO meta.pipeline_runs VALUES (?, ?, 'failed', now(), ?, ?)",
            [RUN_ID, stage, time.time() - started, str(exc)[:500]],
        )
        raise
    else:
        con.execute(
            "INSERT INTO meta.pipeline_runs VALUES (?, ?, 'success', now(), ?, ?)",
            [RUN_ID, stage, time.time() - started, detail["value"]],
        )

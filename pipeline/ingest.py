from __future__ import annotations

import hashlib
from datetime import date

import duckdb

from .config import Config
from .logging_utils import get_logger

log = get_logger("bronze")

ENTITIES = {
    "customers": ("*.csv", "read_csv('{f}', header=true, all_varchar=true)"),
    "products": ("*.csv", "read_csv('{f}', header=true, all_varchar=true)"),
    "orders": (
        "*.jsonl",
        "read_json('{f}', format='newline_delimited', columns={{"
        "order_id:'VARCHAR', customer_id:'VARCHAR', order_ts:'VARCHAR', status:'VARCHAR', "
        "payment_method:'VARCHAR', currency:'VARCHAR', items:'JSON'}})",
    ),
}


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest(cfg: Config, con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    loaded: dict[str, int] = {}
    partition = f"ingest_date={date.today().isoformat()}"
    for entity, (pattern, reader) in ENTITIES.items():
        out_dir = cfg.bronze / entity / partition
        out_dir.mkdir(parents=True, exist_ok=True)
        files = sorted((cfg.raw / entity).glob(pattern))
        count = 0
        for file in files:
            digest = _sha256(file)
            if con.execute("SELECT 1 FROM meta.ingestion_log WHERE sha256 = ?", [digest]).fetchone():
                continue
            target = out_dir / f"{file.stem}.parquet"
            source = reader.format(f=file.as_posix())
            con.execute(
                f"""
                COPY (
                    SELECT *, '{file.name}' AS _source_file, now() AS _ingested_at
                    FROM {source}
                ) TO '{target.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
                """
            )
            rows = con.execute(f"SELECT count(*) FROM read_parquet('{target.as_posix()}')").fetchone()[0]
            con.execute(
                "INSERT INTO meta.ingestion_log VALUES (?, ?, ?, ?, now())",
                [entity, file.name, digest, rows],
            )
            count += rows
            log.info("%s: %s -> %d rows", entity, file.name, rows)
        loaded[entity] = count
    return loaded

# Retail Lakehouse Pipeline

Batch ELT pipeline implementing a medallion (bronze / silver / gold) architecture over e-commerce data, with idempotent ingestion, a quarantine layer for rejected records, a star-schema warehouse, and automated data quality gates.

**Stack:** Python 3.12, DuckDB, Parquet (ZSTD), SQL, pytest, Docker, GitHub Actions, Airflow (DAG definition included).

## Architecture

```mermaid
flowchart LR
    A[Raw files<br/>CSV + JSONL] --> B[Bronze<br/>Parquet, typed as text<br/>+ lineage columns]
    B --> C[Silver<br/>cleaned, deduplicated,<br/>validated]
    C --> D[Gold<br/>star schema + marts]
    C -. rejects .-> Q[Quarantine<br/>rejects.parquet]
    D --> E[Quality gate<br/>11 checks]
    B & C & D --> M[(meta schema<br/>runs, ingestion log, DQ results)]
```

| Layer | Contents | Behaviour |
|-------|----------|-----------|
| Bronze | Raw data as Parquet with `_source_file`, `_ingested_at` | Append-only; files are SHA-256 hashed so re-runs never double-load |
| Silver | `customers`, `products`, `orders`, `order_items` | Type casting, normalisation, latest-record-wins deduplication, validation |
| Quarantine | `rejects.parquet` | Every rejected row with a machine-readable reason |
| Gold | `dim_customer`, `dim_product`, `dim_date`, `fact_order_items`, three marts | Surrogate keys, revenue and margin measures |
| Meta | `meta.pipeline_runs`, `meta.ingestion_log`, `meta.dq_results` | Run history, ingestion audit, quality history |

## Engineering decisions

- **Idempotency.** Ingestion is keyed on file content hash; silver and gold are rebuilt deterministically from bronze, so any stage can be re-run safely.
- **Late-arriving updates.** Orders are re-sent with changed status in later files. Silver keeps the most recent version per `order_id`.
- **Bad data is isolated, not dropped.** Invalid timestamps, missing keys, negative quantities, unknown customers and unknown products are written to quarantine with a reason.
- **Quality gate.** Primary-key uniqueness, null keys, referential integrity, accepted values, and a revenue reconciliation between fact and mart. Critical failures abort the run.
- **Observability.** Each stage logs duration and status to `meta.pipeline_runs`.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

make all                         # generate data, run pipeline, print report
make test
```

Without `make`:

```bash
python -m pipeline generate
python -m pipeline run
python -m pipeline report
pytest -q
```

Stages can be run individually: `ingest`, `transform`, `model`, `quality`.

### Docker

```bash
docker build -t retail-pipeline .
docker run --rm retail-pipeline
```

## Querying the warehouse

```python
import duckdb
con = duckdb.connect("data/warehouse/retail.duckdb")
con.sql("SELECT * FROM gold.mart_daily_revenue ORDER BY full_date").show()
con.sql("SELECT * FROM meta.pipeline_runs ORDER BY started_at DESC").show()
```

## Project layout

```
config/pipeline.yaml        paths and generator settings
pipeline/
  generate.py               synthetic raw data with injected defects
  ingest.py                 bronze loader
  transform.py              silver transforms + quarantine
  model.py                  gold build and Parquet export
  quality.py                data quality checks
  state.py                  run tracking and ingestion log
  sql/                      transformation SQL
dags/retail_pipeline_dag.py Airflow DAG
tests/                      pytest suite
.github/workflows/ci.yml    CI
```

## Sample output (14 days, ~5.6k orders)

- 9,285 order lines in the fact table
- 187 records quarantined: invalid quantity, invalid timestamp, missing customer, unknown customer
- 11/11 quality checks passing

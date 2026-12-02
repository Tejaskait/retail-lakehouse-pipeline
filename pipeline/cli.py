from __future__ import annotations

import argparse
import sys

from .config import load_config
from .generate import generate
from .ingest import ingest
from .logging_utils import get_logger
from .model import build_gold
from .quality import run_checks
from .state import connect, tracked
from .transform import transform

log = get_logger("cli")


def run_stage(stage: str, cfg, con) -> None:
    with tracked(con, stage) as info:
        if stage == "ingest":
            info["value"] = str(ingest(cfg, con))
        elif stage == "transform":
            info["value"] = str(transform(cfg, con))
        elif stage == "model":
            info["value"] = str(build_gold(cfg, con))
        elif stage == "quality":
            results = run_checks(con, cfg.fail_on_critical)
            info["value"] = f"{sum(r['passed'] for r in results)}/{len(results)} passed"


def report(con) -> None:
    queries = {
        "Daily revenue (first 5 days)": "SELECT full_date, orders, round(revenue, 2) AS revenue, round(avg_order_value, 2) AS aov FROM gold.mart_daily_revenue LIMIT 5",
        "Top customers": "SELECT customer_id, country, orders, round(lifetime_revenue, 2) AS revenue FROM gold.mart_customer_ltv ORDER BY lifetime_revenue DESC LIMIT 5",
        "Top product per category": "SELECT category, product_name, round(revenue, 2) AS revenue FROM gold.mart_product_performance WHERE category_rank = 1 ORDER BY revenue DESC",
        "Rejected records by reason": "SELECT reject_reason, count(*) AS rows FROM read_parquet('data/lake/quarantine/rejects.parquet') GROUP BY 1 ORDER BY 2 DESC",
    }
    for title, sql in queries.items():
        print(f"\n== {title} ==")
        rel = con.execute(sql)
        cols = [c[0] for c in rel.description]
        print(" | ".join(cols))
        for row in rel.fetchall():
            print(" | ".join(str(v) for v in row))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline")
    parser.add_argument("command", choices=["generate", "ingest", "transform", "model", "quality", "run", "report"])
    parser.add_argument("--config", default="config/pipeline.yaml")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    if args.command == "generate":
        generate(cfg)
        return 0
    con = connect(cfg)
    try:
        if args.command == "run":
            for stage in ("ingest", "transform", "model", "quality"):
                run_stage(stage, cfg, con)
        elif args.command == "report":
            report(con)
        else:
            run_stage(args.command, cfg, con)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

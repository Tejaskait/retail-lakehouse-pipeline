from __future__ import annotations

from dataclasses import dataclass

import duckdb

from .logging_utils import get_logger
from .state import RUN_ID

log = get_logger("quality")


@dataclass(frozen=True)
class Check:
    name: str
    severity: str
    sql: str


CHECKS = [
    Check("fact_order_items.pk_unique", "critical",
          "SELECT count(*) FROM (SELECT order_id, line_no FROM gold.fact_order_items GROUP BY ALL HAVING count(*) > 1)"),
    Check("fact_order_items.no_null_keys", "critical",
          "SELECT count(*) FROM gold.fact_order_items WHERE customer_key IS NULL OR product_key IS NULL OR date_key IS NULL"),
    Check("fact_order_items.positive_quantity", "critical",
          "SELECT count(*) FROM gold.fact_order_items WHERE quantity <= 0"),
    Check("fact_order_items.non_negative_price", "critical",
          "SELECT count(*) FROM gold.fact_order_items WHERE unit_price < 0"),
    Check("fact_order_items.fk_date", "critical",
          "SELECT count(*) FROM gold.fact_order_items f LEFT JOIN gold.dim_date d USING (date_key) WHERE d.date_key IS NULL"),
    Check("fact_order_items.accepted_status", "critical",
          "SELECT count(*) FROM gold.fact_order_items WHERE status NOT IN ('placed','paid','shipped','delivered','cancelled','refunded')"),
    Check("dim_customer.unique_business_key", "critical",
          "SELECT count(*) FROM (SELECT customer_id FROM gold.dim_customer GROUP BY 1 HAVING count(*) > 1)"),
    Check("dim_product.unique_business_key", "critical",
          "SELECT count(*) FROM (SELECT product_id FROM gold.dim_product GROUP BY 1 HAVING count(*) > 1)"),
    Check("dim_customer.valid_email_ratio", "warning",
          "SELECT CASE WHEN avg((email IS NOT NULL)::INT) < 0.95 THEN 1 ELSE 0 END FROM gold.dim_customer"),
    Check("mart_daily_revenue.revenue_reconciles", "critical",
          """SELECT CASE WHEN abs(
                (SELECT sum(revenue) FROM gold.mart_daily_revenue) -
                (SELECT sum(line_revenue) FROM gold.fact_order_items WHERE status NOT IN ('cancelled','refunded'))
             ) < 0.01 THEN 0 ELSE 1 END"""),
    Check("fact_order_items.not_empty", "critical",
          "SELECT CASE WHEN count(*) > 0 THEN 0 ELSE 1 END FROM gold.fact_order_items"),
]


class DataQualityError(RuntimeError):
    pass


def run_checks(con: duckdb.DuckDBPyConnection, fail_on_critical: bool = True) -> list[dict]:
    results = []
    for check in CHECKS:
        failed = con.execute(check.sql).fetchone()[0]
        passed = failed == 0
        con.execute(
            "INSERT INTO meta.dq_results VALUES (?, now(), ?, ?, ?, ?)",
            [RUN_ID, check.name, check.severity, failed, passed],
        )
        results.append({"check": check.name, "severity": check.severity, "failed": failed, "passed": passed})
        (log.info if passed else log.warning)("%s [%s] failed_rows=%d", check.name, check.severity, failed)
    critical_failures = [r for r in results if not r["passed"] and r["severity"] == "critical"]
    if critical_failures and fail_on_critical:
        raise DataQualityError(f"{len(critical_failures)} critical checks failed: " + ", ".join(r["check"] for r in critical_failures))
    return results

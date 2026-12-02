CREATE OR REPLACE TEMP TABLE stg_products AS
WITH ranked AS (
    SELECT *, row_number() OVER (PARTITION BY product_id ORDER BY _source_file DESC) AS rn
    FROM read_parquet('{bronze}/products/*/*.parquet', union_by_name = true)
    WHERE product_id IS NOT NULL
)
SELECT
    trim(product_id) AS product_id,
    trim(product_name) AS product_name,
    lower(trim(category)) AS category,
    try_cast(list_price AS DECIMAL(12, 2)) AS list_price,
    try_cast(unit_cost AS DECIMAL(12, 2)) AS unit_cost
FROM ranked
WHERE rn = 1 AND try_cast(list_price AS DECIMAL(12, 2)) > 0;

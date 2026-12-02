CREATE OR REPLACE TEMP TABLE stg_customers AS
WITH ranked AS (
    SELECT *, row_number() OVER (PARTITION BY customer_id ORDER BY _source_file DESC) AS rn
    FROM read_parquet('{bronze}/customers/*/*.parquet', union_by_name = true)
    WHERE customer_id IS NOT NULL
)
SELECT
    trim(customer_id) AS customer_id,
    trim(full_name) AS full_name,
    CASE WHEN regexp_matches(lower(trim(email)), '^[^@\s]+@[^@\s]+\.[^@\s]+$') THEN lower(trim(email)) END AS email,
    upper(trim(country)) AS country,
    try_cast(signup_date AS DATE) AS signup_date,
    _source_file
FROM ranked
WHERE rn = 1;

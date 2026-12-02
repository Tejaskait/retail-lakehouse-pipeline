CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT
    row_number() OVER (ORDER BY customer_id) AS customer_key,
    customer_id, full_name, email, country, signup_date
FROM read_parquet('{silver}/customers/*.parquet');

CREATE OR REPLACE TABLE gold.dim_product AS
SELECT
    row_number() OVER (ORDER BY product_id) AS product_key,
    product_id, product_name, category, list_price, unit_cost
FROM read_parquet('{silver}/products/*.parquet');

CREATE OR REPLACE TABLE gold.dim_date AS
WITH bounds AS (
    SELECT min(order_ts)::DATE AS d0, max(order_ts)::DATE AS d1 FROM read_parquet('{silver}/orders/*.parquet')
)
SELECT
    strftime(d, '%Y%m%d')::INTEGER AS date_key,
    d::DATE AS full_date,
    year(d) AS year,
    quarter(d) AS quarter,
    month(d) AS month,
    dayname(d) AS day_name,
    isodow(d) IN (6, 7) AS is_weekend
FROM bounds, generate_series(d0, d1, INTERVAL 1 DAY) AS s(d);

CREATE OR REPLACE TABLE gold.fact_order_items AS
SELECT
    o.order_id,
    i.line_no,
    c.customer_key,
    p.product_key,
    strftime(o.order_ts, '%Y%m%d')::INTEGER AS date_key,
    o.order_ts,
    o.status,
    o.payment_method,
    i.quantity,
    i.unit_price,
    i.quantity * i.unit_price AS line_revenue,
    i.quantity * (i.unit_price - p.unit_cost) AS line_margin
FROM read_parquet('{silver}/order_items/*.parquet') i
JOIN read_parquet('{silver}/orders/*.parquet') o USING (order_id)
JOIN gold.dim_customer c ON c.customer_id = o.customer_id
JOIN gold.dim_product p ON p.product_id = i.product_id;

CREATE OR REPLACE TABLE gold.mart_daily_revenue AS
SELECT
    d.full_date,
    count(DISTINCT f.order_id) AS orders,
    sum(f.quantity) AS units,
    sum(f.line_revenue) AS revenue,
    sum(f.line_margin) AS margin,
    sum(f.line_revenue) / count(DISTINCT f.order_id) AS avg_order_value
FROM gold.fact_order_items f
JOIN gold.dim_date d USING (date_key)
WHERE f.status NOT IN ('cancelled', 'refunded')
GROUP BY d.full_date
ORDER BY d.full_date;

CREATE OR REPLACE TABLE gold.mart_customer_ltv AS
SELECT
    c.customer_id,
    c.country,
    count(DISTINCT f.order_id) AS orders,
    sum(f.line_revenue) AS lifetime_revenue,
    min(f.order_ts) AS first_order_ts,
    max(f.order_ts) AS last_order_ts,
    ntile(10) OVER (ORDER BY sum(f.line_revenue) DESC) AS revenue_decile
FROM gold.fact_order_items f
JOIN gold.dim_customer c USING (customer_key)
WHERE f.status NOT IN ('cancelled', 'refunded')
GROUP BY c.customer_id, c.country;

CREATE OR REPLACE TABLE gold.mart_product_performance AS
SELECT
    p.product_id,
    p.product_name,
    p.category,
    sum(f.quantity) AS units_sold,
    sum(f.line_revenue) AS revenue,
    sum(f.line_margin) AS margin,
    rank() OVER (PARTITION BY p.category ORDER BY sum(f.line_revenue) DESC) AS category_rank
FROM gold.fact_order_items f
JOIN gold.dim_product p USING (product_key)
WHERE f.status NOT IN ('cancelled', 'refunded')
GROUP BY p.product_id, p.product_name, p.category;

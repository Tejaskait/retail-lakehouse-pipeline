CREATE OR REPLACE TEMP TABLE stg_orders_all AS
WITH ranked AS (
    SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY _source_file DESC) AS rn
    FROM read_parquet('{bronze}/orders/*/*.parquet', union_by_name = true)
    WHERE order_id IS NOT NULL
),
typed AS (
    SELECT
        order_id,
        customer_id,
        try_cast(order_ts AS TIMESTAMP) AS order_ts,
        lower(trim(status)) AS status,
        lower(trim(payment_method)) AS payment_method,
        upper(trim(currency)) AS currency,
        items,
        _source_file
    FROM ranked
    WHERE rn = 1
)
SELECT
    t.*,
    CASE
        WHEN t.customer_id IS NULL THEN 'missing_customer_id'
        WHEN t.order_ts IS NULL THEN 'invalid_order_ts'
        WHEN t.status NOT IN ('placed', 'paid', 'shipped', 'delivered', 'cancelled', 'refunded') THEN 'invalid_status'
        WHEN c.customer_id IS NULL THEN 'unknown_customer'
    END AS reject_reason
FROM typed t
LEFT JOIN read_parquet('{silver}/customers/*.parquet') c ON c.customer_id = t.customer_id;

CREATE OR REPLACE TEMP TABLE stg_order_items_all AS
SELECT
    o.order_id,
    row_number() OVER (PARTITION BY o.order_id) AS line_no,
    u.item.product_id::VARCHAR AS product_id,
    try_cast(u.item.quantity AS INTEGER) AS quantity,
    try_cast(u.item.unit_price AS DECIMAL(12, 2)) AS unit_price
FROM stg_orders_all o,
     unnest(from_json(o.items, '[{{"product_id":"VARCHAR","quantity":"VARCHAR","unit_price":"VARCHAR"}}]')) AS u(item)
WHERE o.reject_reason IS NULL;

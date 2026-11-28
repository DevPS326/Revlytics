-- ============================================================================
-- REVLYTICS — 03 Analytics model (star schema)
--
-- Builds the analytics schema from raw.* using SQL only. This is an
-- independent implementation of src/data_pipeline.py + src/build_star_schema.py;
-- src/validate_kpis.py --sql reconciles the two to the cent.
--
--   analytics.fact_orders    grain: one delivered order        (96,478)
--   analytics.dim_customer   grain: one customer_unique_id     (93,358)
--   analytics.dim_category   grain: one product category       (74)
--   analytics.dim_geography  grain: one Brazilian state        (27)
--   analytics.dim_date       grain: one calendar day           (1,096)
--
-- Business rules (see docs/kpi_dictionary.md):
--   revenue        = SUM(item price + freight) per order
--   late           = delivered on a calendar day after the estimated date
--   high value     = revenue > Q3 + 1.5 * IQR of order revenue (Tukey fence)
--   active         = last order within 180 days of the snapshot date
-- ============================================================================

-- Source files are UTF-8; psql on Windows otherwise uses the console code page.
\encoding UTF8

SET search_path = analytics, raw, public;

-- ── dim_geography ───────────────────────────────────────────────────────────
CREATE TABLE analytics.dim_geography (
    state_code    CHAR(2) PRIMARY KEY,
    state_name    TEXT NOT NULL,
    region        TEXT NOT NULL
);
INSERT INTO analytics.dim_geography (state_code, state_name, region)
SELECT code, name, region
FROM (VALUES ('AC', 'Acre', 'North'), ('AL', 'Alagoas', 'Northeast'), ('AM', 'Amazonas', 'North'),
       ('AP', 'Amapá', 'North'), ('BA', 'Bahia', 'Northeast'), ('CE', 'Ceará', 'Northeast'),
       ('DF', 'Distrito Federal', 'Central-West'), ('ES', 'Espírito Santo', 'Southeast'),
       ('GO', 'Goiás', 'Central-West'), ('MA', 'Maranhão', 'Northeast'),
       ('MG', 'Minas Gerais', 'Southeast'), ('MS', 'Mato Grosso do Sul', 'Central-West'),
       ('MT', 'Mato Grosso', 'Central-West'), ('PA', 'Pará', 'North'), ('PB', 'Paraíba', 'Northeast'),
       ('PE', 'Pernambuco', 'Northeast'), ('PI', 'Piauí', 'Northeast'), ('PR', 'Paraná', 'South'),
       ('RJ', 'Rio de Janeiro', 'Southeast'), ('RN', 'Rio Grande do Norte', 'Northeast'),
       ('RO', 'Rondônia', 'North'), ('RR', 'Roraima', 'North'), ('RS', 'Rio Grande do Sul', 'South'),
       ('SC', 'Santa Catarina', 'South'), ('SE', 'Sergipe', 'Northeast'), ('SP', 'São Paulo', 'Southeast'),
       ('TO', 'Tocantins', 'North')) AS states (code, name, region);

-- ── dim_date ────────────────────────────────────────────────────────────────
CREATE TABLE analytics.dim_date AS
SELECT d::date                                                    AS date,
       EXTRACT(YEAR FROM d)::int                                  AS year,
       'Q' || EXTRACT(QUARTER FROM d)::int                        AS quarter,
       EXTRACT(MONTH FROM d)::int                                 AS month_num,
       TO_CHAR(d, 'Mon')                                          AS month_name,
       DATE_TRUNC('month', d)::date                               AS month_start,
       TO_CHAR(d, 'Mon YYYY')                                     AS month_label,
       (EXTRACT(YEAR FROM d) * 100 + EXTRACT(MONTH FROM d))::int  AS month_sort,
       TO_CHAR(d, 'Dy')                                           AS day_of_week,
       EXTRACT(ISODOW FROM d)::int                                AS day_of_week_num,
       (EXTRACT(ISODOW FROM d) >= 6)::int                         AS is_weekend,
       (d BETWEEN DATE '2017-01-01' AND DATE '2018-08-31')::int   AS in_reporting_window
FROM generate_series(DATE '2016-01-01', DATE '2018-12-31', INTERVAL '1 day') AS d;
ALTER TABLE analytics.dim_date ADD PRIMARY KEY (date);

-- ── fact_orders ─────────────────────────────────────────────────────────────
CREATE TABLE analytics.fact_orders AS
WITH items AS (          -- order grain; primary product = first line item
    SELECT order_id,
           MAX(order_item_id)                                   AS items,
           SUM(price)                                           AS item_value,
           SUM(freight_value)                                   AS freight_value,
           SUM(price + freight_value)                           AS revenue,
           (ARRAY_AGG(product_id ORDER BY order_item_id))[1]    AS primary_product_id
    FROM raw.order_items
    GROUP BY order_id
),
payments AS (            -- dominant type = method that paid the largest amount
    SELECT order_id,
           SUM(payment_value)                                                    AS payment_value,
           MAX(payment_installments)                                             AS payment_installments,
           (ARRAY_AGG(payment_type ORDER BY payment_value DESC, payment_sequential))[1] AS payment_type
    FROM raw.order_payments
    GROUP BY order_id
),
reviews AS (             -- latest review per order, deterministic tie-break
    SELECT DISTINCT ON (order_id) order_id, review_score
    FROM raw.order_reviews
    ORDER BY order_id, review_creation_date DESC NULLS LAST,
             review_answer_timestamp DESC NULLS LAST, review_id COLLATE "C"
),
categories AS (
    SELECT p.product_id,
           COALESCE(t.product_category_name_english,
                    CASE p.product_category_name
                        WHEN 'pc_gamer' THEN 'pc_gamer'
                        WHEN 'portateis_cozinha_e_preparadores_de_alimentos'
                            THEN 'portable_kitchen_food_processors'
                    END) AS category
    FROM raw.products p
    LEFT JOIN raw.product_category_name_translation t USING (product_category_name)
),
base AS (
    SELECT o.order_id,
           c.customer_unique_id                      AS customer_key,
           o.order_purchase_timestamp                AS purchase_ts,
           COALESCE(cat.category, 'unknown')         AS category,
           c.customer_state                          AS state_code,
           p.payment_type, p.payment_installments, p.payment_value,
           i.items, i.item_value, i.freight_value, i.revenue,
           o.order_delivered_customer_date           AS delivered_ts,
           o.order_estimated_delivery_date           AS estimated_ts,
           r.review_score
    FROM raw.orders o
    JOIN items i                USING (order_id)
    LEFT JOIN payments p        USING (order_id)
    LEFT JOIN reviews r         USING (order_id)
    LEFT JOIN raw.customers c   USING (customer_id)
    LEFT JOIN categories cat    ON cat.product_id = i.primary_product_id
    WHERE o.order_status = 'delivered'
),
sequenced AS (
    SELECT b.*,
           ROW_NUMBER() OVER (PARTITION BY customer_key
                              ORDER BY purchase_ts, order_id COLLATE "C")        AS customer_order_seq,
           MIN(DATE_TRUNC('month', purchase_ts)) OVER (PARTITION BY customer_key) AS cohort_month
    FROM base b
),
threshold AS (
    SELECT q3 + 1.5 * (q3 - q1) AS value
    FROM (SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY revenue) AS q1,
                 PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY revenue) AS q3
          FROM base) q
),
enriched AS (
    SELECT s.*,
           ROUND(EXTRACT(EPOCH FROM (s.delivered_ts - s.purchase_ts)) / 86400, 1) AS delivery_days,
           s.delivered_ts::date - s.estimated_ts::date                           AS days_late,
           t.value                                                               AS hv_threshold
    FROM sequenced s CROSS JOIN threshold t
)
SELECT order_id,
       customer_key,
       purchase_ts::date                                             AS order_date,
       category,
       state_code,
       payment_type,
       payment_installments,
       payment_value,
       items,
       item_value,
       freight_value,
       revenue,
       delivered_ts::date                                            AS delivered_date,
       estimated_ts::date                                            AS estimated_date,
       delivery_days,
       estimated_ts::date - purchase_ts::date                        AS promised_days,
       review_score,
       customer_order_seq,
       ((EXTRACT(YEAR FROM purchase_ts) - EXTRACT(YEAR FROM cohort_month)) * 12
        + EXTRACT(MONTH FROM purchase_ts) - EXTRACT(MONTH FROM cohort_month))::int AS months_since_first,
       days_late,
       CASE WHEN days_late IS NULL THEN NULL WHEN days_late > 0 THEN 1 ELSE 0 END AS is_late,
       CASE WHEN days_late IS NULL THEN 'No delivery date' WHEN days_late > 0 THEN 'Late'
            ELSE 'On time' END                                       AS delivery_status,
       CASE WHEN days_late IS NULL THEN 3 WHEN days_late > 0 THEN 2 ELSE 1 END AS delivery_status_order,
       CASE WHEN delivery_days IS NULL THEN NULL
            WHEN delivery_days <= 7  THEN '0-7 days'
            WHEN delivery_days <= 14 THEN '8-14 days'
            WHEN delivery_days <= 21 THEN '15-21 days'
            WHEN delivery_days <= 30 THEN '22-30 days'
            ELSE '31+ days' END                                      AS delivery_bucket,
       CASE WHEN delivery_days IS NULL THEN NULL
            WHEN delivery_days <= 7  THEN 1 WHEN delivery_days <= 14 THEN 2
            WHEN delivery_days <= 21 THEN 3 WHEN delivery_days <= 30 THEN 4
            ELSE 5 END                                               AS delivery_bucket_order,
       (revenue > hv_threshold)::int                                 AS is_high_value,
       CASE WHEN revenue <= 50  THEN '≤ R$50'
            WHEN revenue <= 100 THEN 'R$50–100'
            WHEN revenue <= 200 THEN 'R$100–200'
            WHEN revenue <= hv_threshold THEN 'R$200–' || ROUND(hv_threshold::numeric)
            ELSE '> R$' || ROUND(hv_threshold::numeric) END            AS value_band,
       CASE WHEN revenue <= 50 THEN 1 WHEN revenue <= 100 THEN 2 WHEN revenue <= 200 THEN 3
            WHEN revenue <= hv_threshold THEN 4 ELSE 5 END           AS value_band_order,
       (customer_order_seq = 1)::int                                 AS is_first_order
FROM enriched;

ALTER TABLE analytics.fact_orders ADD PRIMARY KEY (order_id);
CREATE INDEX ix_fact_orders_customer ON analytics.fact_orders (customer_key);
CREATE INDEX ix_fact_orders_date     ON analytics.fact_orders (order_date);
CREATE INDEX ix_fact_orders_category ON analytics.fact_orders (category);
CREATE INDEX ix_fact_orders_state    ON analytics.fact_orders (state_code);

-- ── dim_customer (RFM v2) ───────────────────────────────────────────────────
CREATE TABLE analytics.dim_customer AS
WITH snapshot AS (       -- day after the last purchase in the data
    SELECT MAX(order_date) + 1 AS as_of FROM analytics.fact_orders
),
agg AS (
    SELECT customer_key,
           MIN(order_date)                                        AS first_order_date,
           MAX(order_date)                                        AS last_order_date,
           COUNT(*)                                               AS orders,
           SUM(revenue)                                           AS lifetime_revenue,
           COUNT(DISTINCT order_date)                             AS purchase_days
    FROM analytics.fact_orders
    GROUP BY customer_key
),
base AS (
    SELECT a.*, s.as_of - a.last_order_date AS recency_days
    FROM agg a CROSS JOIN snapshot s
),
cutoffs AS (             -- PERCENTILE_CONT = pandas quantile (linear interpolation)
    SELECT PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75]) WITHIN GROUP (ORDER BY recency_days)     AS r,
           PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75]) WITHIN GROUP (ORDER BY lifetime_revenue) AS m
    FROM base
),
scored AS (
    SELECT b.*,
           CASE WHEN recency_days <= c.r[1] THEN 4 WHEN recency_days <= c.r[2] THEN 3
                WHEN recency_days <= c.r[3] THEN 2 ELSE 1 END                  AS r_score,
           LEAST(orders, 3)                                                    AS f_score,
           CASE WHEN lifetime_revenue <= c.m[1] THEN 1 WHEN lifetime_revenue <= c.m[2] THEN 2
                WHEN lifetime_revenue <= c.m[3] THEN 3 ELSE 4 END              AS m_score
    FROM base b CROSS JOIN cutoffs c
),
segmented AS (
    SELECT s.*,
           CASE WHEN orders >= 2 AND recency_days <= 180 THEN 'Champions'
                WHEN orders >= 2                         THEN 'At-Risk Repeaters'
                WHEN m_score = 4 AND recency_days <= 180 THEN 'High-Value New'
                WHEN m_score = 4                         THEN 'High-Value At Risk'
                WHEN recency_days <= 180                 THEN 'Standard New'
                ELSE 'Hibernating' END AS rfm_segment
    FROM scored s
)
SELECT customer_key,
       first_order_date,
       last_order_date,
       DATE_TRUNC('month', first_order_date)::date                 AS cohort_month,
       orders,
       lifetime_revenue,
       recency_days,
       CASE WHEN orders = 1 THEN 'One-time' WHEN orders = 2 THEN 'Repeat (2 orders)'
            ELSE 'Loyal (3+ orders)' END                            AS customer_type,
       LEAST(orders, 3)                                             AS customer_type_order,
       (orders >= 2)::int                                           AS is_repeat,
       purchase_days,
       (purchase_days >= 2)::int                                    AS is_return_visitor,
       (recency_days <= 180)::int                                   AS is_active,
       r_score, f_score, m_score,
       rfm_segment,
       CASE rfm_segment WHEN 'Champions' THEN 1 WHEN 'At-Risk Repeaters' THEN 2
            WHEN 'High-Value New' THEN 3 WHEN 'High-Value At Risk' THEN 4
            WHEN 'Standard New' THEN 5 ELSE 6 END                   AS rfm_segment_order,
       NTILE(10) OVER (ORDER BY lifetime_revenue DESC, customer_key COLLATE "C") AS value_decile
FROM segmented;

ALTER TABLE analytics.dim_customer ADD PRIMARY KEY (customer_key);

-- ── dim_category ────────────────────────────────────────────────────────────
CREATE TABLE analytics.dim_category AS
WITH revenue AS (
    SELECT category, SUM(revenue) AS revenue FROM analytics.fact_orders GROUP BY category
),
ranked AS (              -- Pareto over categorised revenue ('unknown' excluded)
    SELECT category,
           ROW_NUMBER() OVER (ORDER BY revenue DESC, category)                       AS revenue_rank,
           (SUM(revenue) OVER (ORDER BY revenue DESC, category ROWS UNBOUNDED PRECEDING) - revenue)
               / SUM(revenue) OVER ()                                                AS share_before
    FROM revenue
    WHERE category <> 'unknown'
)
SELECT r.category,
       CASE r.category
           WHEN 'health_beauty' THEN 'Health & Beauty'
           WHEN 'watches_gifts' THEN 'Watches & Gifts'
           WHEN 'bed_bath_table' THEN 'Bed, Bath & Table'
           WHEN 'sports_leisure' THEN 'Sports & Leisure'
           WHEN 'computers_accessories' THEN 'Computer Accessories'
           WHEN 'furniture_decor' THEN 'Furniture & Decor'
           WHEN 'fashion_bags_accessories' THEN 'Fashion Bags & Accessories'
           WHEN 'unknown' THEN 'Uncategorised'
           ELSE INITCAP(REPLACE(r.category, '_', ' '))
       END                                                           AS category_name,
       k.revenue_rank,
       CASE WHEN r.category = 'unknown' THEN 'Uncategorised'
            WHEN k.share_before < 0.80 THEN 'Core (top 80% of revenue)'
            ELSE 'Long tail' END                                     AS pareto_class
FROM revenue r
LEFT JOIN ranked k USING (category);

ALTER TABLE analytics.dim_category ADD PRIMARY KEY (category);

-- ── Relationships (documented as foreign keys) ──────────────────────────────
ALTER TABLE analytics.fact_orders
    ADD CONSTRAINT fk_fact_customer  FOREIGN KEY (customer_key) REFERENCES analytics.dim_customer (customer_key),
    ADD CONSTRAINT fk_fact_category  FOREIGN KEY (category)     REFERENCES analytics.dim_category (category),
    ADD CONSTRAINT fk_fact_geography FOREIGN KEY (state_code)   REFERENCES analytics.dim_geography (state_code),
    ADD CONSTRAINT fk_fact_date      FOREIGN KEY (order_date)   REFERENCES analytics.dim_date (date);

ANALYZE analytics.fact_orders, analytics.dim_customer, analytics.dim_category,
        analytics.dim_geography, analytics.dim_date;

SELECT 'fact_orders' AS table_name, COUNT(*) AS rows FROM analytics.fact_orders
UNION ALL SELECT 'dim_customer', COUNT(*) FROM analytics.dim_customer
UNION ALL SELECT 'dim_category', COUNT(*) FROM analytics.dim_category
UNION ALL SELECT 'dim_geography', COUNT(*) FROM analytics.dim_geography
UNION ALL SELECT 'dim_date', COUNT(*) FROM analytics.dim_date;

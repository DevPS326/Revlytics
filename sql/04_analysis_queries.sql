-- ============================================================================
-- REVLYTICS — 04 SQL analysis layer
-- Revenue Intelligence & Retention Analytics System · PostgreSQL 14+
--
-- Business questions answered on the analytics star schema
-- (built by 03_analytics_model.sql). Queries are independent: run any one.
--   psql -d revlytics -f sql/04_analysis_queries.sql
-- ============================================================================

-- Source files are UTF-8; psql on Windows otherwise uses the console code page.
\encoding UTF8

SET search_path = analytics, public;


-- ============================================================================
-- 1. MONTHLY REVENUE TREND
-- Business Q: How has revenue evolved month-over-month?
-- ============================================================================
SELECT
    d.month_start                                                  AS month,
    COUNT(*)                                                       AS total_orders,
    COUNT(DISTINCT f.customer_key)                                 AS unique_customers,
    SUM(f.revenue)                                                 AS total_revenue,
    ROUND(AVG(f.revenue), 2)                                       AS avg_order_value,
    -- Month-over-month growth using the LAG window function
    ROUND((SUM(f.revenue) - LAG(SUM(f.revenue)) OVER (ORDER BY d.month_start))
          / NULLIF(LAG(SUM(f.revenue)) OVER (ORDER BY d.month_start), 0) * 100, 2) AS mom_growth_pct
FROM fact_orders f
JOIN dim_date d ON d.date = f.order_date
WHERE d.in_reporting_window = 1          -- Sep–Dec 2016 hold only 267 orders
GROUP BY d.month_start
ORDER BY month;


-- ============================================================================
-- 2. TOP CUSTOMERS — PARETO ANALYSIS
-- Business Q: Do 20% of customers drive 80% of revenue?
-- ============================================================================
WITH ranked AS (
    SELECT customer_key, orders, lifetime_revenue, first_order_date, last_order_date,
           RANK() OVER (ORDER BY lifetime_revenue DESC)                               AS spend_rank,
           SUM(lifetime_revenue) OVER (ORDER BY lifetime_revenue DESC, customer_key
                                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_revenue,
           SUM(lifetime_revenue) OVER ()                                              AS grand_total,
           ROW_NUMBER() OVER (ORDER BY lifetime_revenue DESC, customer_key)::numeric
               / COUNT(*) OVER ()                                                     AS customer_pct
    FROM dim_customer
)
SELECT spend_rank, customer_key, orders, lifetime_revenue, first_order_date, last_order_date,
       ROUND(cumulative_revenue / grand_total * 100, 2)  AS cumulative_revenue_pct,
       ROUND(customer_pct * 100, 3)                      AS cumulative_customer_pct
FROM ranked
ORDER BY spend_rank
LIMIT 100;

-- 2b. Answer to the question: revenue share of the top 10% / 20% of customers
SELECT value_decile,
       COUNT(*)                                                         AS customers,
       SUM(lifetime_revenue)                                            AS revenue,
       ROUND(SUM(lifetime_revenue) * 100 / SUM(SUM(lifetime_revenue)) OVER (), 2) AS revenue_share_pct,
       ROUND(SUM(SUM(lifetime_revenue)) OVER (ORDER BY value_decile) * 100
             / SUM(SUM(lifetime_revenue)) OVER (), 2)                   AS cumulative_share_pct
FROM dim_customer
GROUP BY value_decile
ORDER BY value_decile;


-- ============================================================================
-- 3. CATEGORY CONTRIBUTION — Revenue Share + Ranking
-- Business Q: Which product categories drive the most revenue?
-- ============================================================================
SELECT
    c.category_name,
    COUNT(*)                                          AS order_count,
    SUM(f.revenue)                                    AS category_revenue,
    ROUND(AVG(f.revenue), 2)                          AS avg_order_value,
    ROUND(AVG(f.review_score), 2)                     AS avg_review,
    ROUND(AVG(f.delivery_days), 1)                    AS avg_delivery_days,
    ROUND(SUM(f.revenue) / SUM(SUM(f.revenue)) OVER () * 100, 2) AS revenue_share_pct,
    ROUND(SUM(SUM(f.revenue)) OVER (ORDER BY SUM(f.revenue) DESC
                                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          / SUM(SUM(f.revenue)) OVER () * 100, 2)     AS cumulative_share_pct,
    RANK() OVER (ORDER BY SUM(f.revenue) DESC)        AS revenue_rank
FROM fact_orders f
JOIN dim_category c USING (category)
WHERE f.category <> 'unknown'
GROUP BY c.category_name
ORDER BY category_revenue DESC;


-- ============================================================================
-- 4. REPEAT CUSTOMER ANALYSIS
-- Business Q: What is the repeat purchase rate? How do repeaters behave?
-- ============================================================================
SELECT
    customer_type,
    COUNT(*)                                                         AS customer_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)               AS pct_of_customers,
    SUM(lifetime_revenue)                                            AS total_revenue,
    ROUND(SUM(lifetime_revenue) * 100.0 / SUM(SUM(lifetime_revenue)) OVER (), 2) AS pct_of_revenue,
    ROUND(SUM(lifetime_revenue) / SUM(orders), 2)                    AS avg_order_value,
    SUM(is_return_visitor)                                           AS ordered_on_2plus_days
FROM dim_customer
GROUP BY customer_type, customer_type_order
ORDER BY customer_type_order;


-- ============================================================================
-- 5. AVERAGE ORDER VALUE (AOV) — Monthly Trend
-- Business Q: Is AOV growing or compressing over time?
-- ============================================================================
SELECT
    d.month_start                                                     AS month,
    COUNT(*)                                                          AS orders,
    SUM(f.revenue)                                                    AS revenue,
    ROUND(AVG(f.revenue), 2)                                          AS aov,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.revenue)::numeric, 2) AS median_order_value,
    -- Rolling 3-month average for trend smoothing
    ROUND(AVG(AVG(f.revenue)) OVER (ORDER BY d.month_start
                                    ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS rolling_3m_aov
FROM fact_orders f
JOIN dim_date d ON d.date = f.order_date
WHERE d.in_reporting_window = 1
GROUP BY d.month_start
ORDER BY month;


-- ============================================================================
-- 6. DELIVERY PERFORMANCE vs CUSTOMER SATISFACTION
-- Business Q: Does delivery speed affect customer ratings?
-- Late = delivered on a calendar day after the estimated delivery date.
-- ============================================================================
SELECT
    delivery_bucket,
    COUNT(*)                                                          AS order_count,
    ROUND(AVG(review_score), 2)                                       AS avg_review,
    ROUND(AVG(delivery_days), 1)                                      AS avg_delivery_days,
    ROUND(AVG(is_late) * 100, 1)                                      AS late_delivery_pct,
    ROUND(AVG(revenue), 2)                                            AS avg_revenue,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1)                AS pct_of_orders
FROM fact_orders
WHERE delivery_days IS NOT NULL
GROUP BY delivery_bucket, delivery_bucket_order
ORDER BY delivery_bucket_order;


-- ============================================================================
-- 7. STATE-LEVEL REVENUE & CUSTOMER DENSITY
-- Business Q: Where are our highest-value geographies?
-- ============================================================================
SELECT
    g.state_code,
    g.state_name,
    g.region,
    COUNT(DISTINCT f.customer_key)                                    AS unique_customers,
    COUNT(*)                                                          AS total_orders,
    SUM(f.revenue)                                                    AS total_revenue,
    ROUND(SUM(f.revenue) * 100 / SUM(SUM(f.revenue)) OVER (), 2)      AS revenue_share_pct,
    ROUND(AVG(f.revenue), 2)                                          AS avg_order_value,
    ROUND(AVG(f.delivery_days), 1)                                    AS avg_delivery_days,
    ROUND(AVG(f.is_late) * 100, 1)                                    AS late_delivery_pct,
    ROUND(AVG(f.review_score), 2)                                     AS avg_review,
    RANK() OVER (ORDER BY SUM(f.revenue) DESC)                        AS revenue_rank
FROM fact_orders f
JOIN dim_geography g USING (state_code)
GROUP BY g.state_code, g.state_name, g.region
ORDER BY total_revenue DESC;


-- ============================================================================
-- 8. COHORT RETENTION — Monthly Cohorts
-- Business Q: How well do we retain customers over time?
-- ============================================================================
WITH cohort_activity AS (
    SELECT c.cohort_month, f.months_since_first, COUNT(DISTINCT f.customer_key) AS active_customers
    FROM fact_orders f
    JOIN dim_customer c USING (customer_key)
    WHERE f.months_since_first <= 12
    GROUP BY c.cohort_month, f.months_since_first
)
SELECT cohort_month,
       months_since_first,
       active_customers,
       ROUND(active_customers * 100.0
             / FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_month ORDER BY months_since_first), 2)
                                                                      AS retention_rate
FROM cohort_activity
ORDER BY cohort_month, months_since_first;

-- 8b. Customer-weighted Month-1 retention across cohorts where month 1 is observable
--     (an unweighted mean of cohort rates is distorted by 1-customer cohorts)
SELECT ROUND(COUNT(DISTINCT f.customer_key) FILTER (WHERE f.months_since_first = 1) * 100.0
             / COUNT(DISTINCT c.customer_key), 3) AS m1_retention_pct
FROM dim_customer c
LEFT JOIN fact_orders f USING (customer_key)
WHERE c.cohort_month < (SELECT DATE_TRUNC('month', MAX(order_date)) FROM fact_orders);


-- ============================================================================
-- 9. PAYMENT METHOD ANALYSIS
-- Business Q: Which payment methods yield highest AOV?
-- ============================================================================
SELECT
    payment_type,
    COUNT(*)                                                          AS orders,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1)                AS pct_of_orders,
    SUM(revenue)                                                      AS total_revenue,
    ROUND(AVG(revenue), 2)                                            AS avg_order_value,
    ROUND(AVG(payment_installments), 1)                               AS avg_installments,
    ROUND(AVG(review_score), 2)                                       AS avg_review
FROM fact_orders
GROUP BY payment_type
ORDER BY total_revenue DESC;


-- ============================================================================
-- 10. REVENUE CONCENTRATION — Categories Driving 80% of Revenue
-- Business Q: How concentrated is our revenue across categories?
-- ============================================================================
WITH cat_rev AS (
    SELECT category, SUM(revenue) AS cat_revenue
    FROM fact_orders
    WHERE category <> 'unknown'
    GROUP BY category
),
ranked AS (
    SELECT *,
           SUM(cat_revenue) OVER (ORDER BY cat_revenue DESC
                                  ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cum_revenue,
           SUM(cat_revenue) OVER ()                                                 AS total_revenue,
           ROW_NUMBER() OVER (ORDER BY cat_revenue DESC)                            AS rn
    FROM cat_rev
)
SELECT rn AS rank,
       category,
       cat_revenue,
       ROUND(cat_revenue / total_revenue * 100, 2)                       AS pct_revenue,
       ROUND(cum_revenue / total_revenue * 100, 2)                       AS cum_pct,
       -- a category is "core" if the cumulative share before it is still below 80%
       CASE WHEN (cum_revenue - cat_revenue) / total_revenue < 0.80 THEN 'Core (80%)' ELSE 'Tail' END AS segment
FROM ranked
ORDER BY rn;


-- ============================================================================
-- 11. BROKEN PROMISE vs SLOW DELIVERY
-- Business Q: Is satisfaction driven by delivery speed or by missing the promised date?
-- Compares late vs on-time orders within the same delivery-time bucket.
-- ============================================================================
SELECT
    delivery_bucket,
    ROUND(AVG(review_score) FILTER (WHERE is_late = 0), 2)            AS avg_review_on_time,
    ROUND(AVG(review_score) FILTER (WHERE is_late = 1), 2)            AS avg_review_late,
    COUNT(*) FILTER (WHERE is_late = 0)                               AS on_time_orders,
    COUNT(*) FILTER (WHERE is_late = 1)                               AS late_orders,
    ROUND(AVG((review_score <= 2)::int) FILTER (WHERE is_late = 1) * 100, 1) AS late_negative_review_pct
FROM fact_orders
WHERE delivery_days IS NOT NULL
GROUP BY delivery_bucket, delivery_bucket_order
ORDER BY delivery_bucket_order;


-- ============================================================================
-- 12. HIGH-VALUE ORDER CONCENTRATION
-- Business Q: How much revenue depends on orders above the high-value threshold?
-- ============================================================================
SELECT
    value_band,
    COUNT(*)                                                          AS orders,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)                AS pct_of_orders,
    SUM(revenue)                                                      AS revenue,
    ROUND(SUM(revenue) * 100 / SUM(SUM(revenue)) OVER (), 2)          AS pct_of_revenue,
    ROUND(AVG(review_score), 2)                                       AS avg_review,
    ROUND(AVG(is_late) * 100, 1)                                      AS late_delivery_pct
FROM fact_orders
GROUP BY value_band, value_band_order
ORDER BY value_band_order;


-- ============================================================================
-- 13. RFM SEGMENTS
-- Business Q: Which customer groups hold the value, and which ones are lapsing?
-- ============================================================================
SELECT
    rfm_segment,
    COUNT(*)                                                          AS customers,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)                AS pct_of_customers,
    SUM(lifetime_revenue)                                             AS revenue,
    ROUND(SUM(lifetime_revenue) * 100 / SUM(SUM(lifetime_revenue)) OVER (), 2) AS pct_of_revenue,
    ROUND(AVG(lifetime_revenue), 2)                                   AS avg_lifetime_revenue,
    ROUND(AVG(recency_days))                                          AS avg_recency_days
FROM dim_customer
GROUP BY rfm_segment, rfm_segment_order
ORDER BY rfm_segment_order;


-- ============================================================================
-- 14. LATE DELIVERY BY REGION
-- Business Q: Where are delivery promises broken most often?
-- ============================================================================
SELECT
    g.region,
    COUNT(*)                                                          AS orders,
    ROUND(AVG(f.delivery_days), 1)                                    AS avg_delivery_days,
    ROUND(AVG(f.promised_days), 1)                                    AS avg_promised_days,
    ROUND(AVG(f.is_late) * 100, 1)                                    AS late_delivery_pct,
    ROUND(AVG(f.review_score), 2)                                     AS avg_review,
    ROUND(SUM(f.freight_value) * 100 / SUM(f.revenue), 1)             AS freight_share_pct
FROM fact_orders f
JOIN dim_geography g USING (state_code)
GROUP BY g.region
ORDER BY late_delivery_pct DESC;

-- ============================================================================
-- REVLYTICS — 05 KPI checks
-- Every dashboard KPI as one (kpi, value) row, using the same KPI ids and
-- definitions as src/validate_kpis.py and the Power BI measures.
-- Consumed by: python src/validate_kpis.py --sql   (psql --csv output)
-- ============================================================================

-- Source files are UTF-8; psql on Windows otherwise uses the console code page.
\encoding UTF8

SET search_path = analytics, public;

WITH f AS (SELECT * FROM analytics.fact_orders),
c AS (SELECT * FROM analytics.dim_customer),
totals AS (
    SELECT SUM(revenue) AS revenue, COUNT(*) AS orders, COUNT(DISTINCT customer_key) AS customers,
           SUM(freight_value) AS freight,
           DATE_TRUNC('month', MAX(order_date))::date AS last_month
    FROM f
),
monthly AS (
    SELECT DATE_TRUNC('month', order_date)::date AS month, SUM(revenue) AS revenue
    FROM f GROUP BY 1
),
retention AS (           -- customer-weighted, cohorts where month k is observable
    SELECT k.m AS k,
           (SELECT COUNT(DISTINCT f.customer_key)
              FROM f JOIN c USING (customer_key)
             WHERE f.months_since_first = k.m
               AND c.cohort_month + make_interval(months => k.m) <= t.last_month)::float8
         / (SELECT COUNT(*) FROM c
             WHERE c.cohort_month + make_interval(months => k.m) <= t.last_month) AS rate
    FROM (VALUES (1), (3)) AS k (m) CROSS JOIN totals t
),
top_categories AS (
    SELECT SUM(revenue) AS revenue
    FROM (SELECT category, SUM(revenue) AS revenue FROM f
          WHERE category <> 'unknown' GROUP BY category
          ORDER BY revenue DESC LIMIT 10) top10
),
quartiles AS (
    SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY revenue) AS q1,
           PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY revenue) AS q3
    FROM f
)
SELECT kpi, value FROM (
          SELECT 1 AS ord, 'total_revenue' AS kpi, revenue::float8 AS value FROM totals
UNION ALL SELECT 2, 'total_orders', orders FROM totals
UNION ALL SELECT 3, 'unique_customers', customers FROM totals
UNION ALL SELECT 4, 'aov', (revenue / orders)::float8 FROM totals
UNION ALL SELECT 5, 'revenue_per_customer', (revenue / customers)::float8 FROM totals
UNION ALL SELECT 6, 'repeat_customers', COUNT(*) FILTER (WHERE orders >= 2) FROM c
UNION ALL SELECT 7, 'repeat_customer_rate', AVG(is_repeat)::float8 FROM c
UNION ALL SELECT 8, 'return_visit_repeat_rate', AVG(is_return_visitor)::float8 FROM c
UNION ALL SELECT 9, 'repeat_order_revenue_share',
                 (SUM(revenue) FILTER (WHERE customer_order_seq >= 2) / SUM(revenue))::float8 FROM f
UNION ALL SELECT 10, 'm1_retention', rate FROM retention WHERE k = 1
UNION ALL SELECT 11, 'm3_retention', rate FROM retention WHERE k = 3
UNION ALL SELECT 12, 'high_value_threshold', q3 + 1.5 * (q3 - q1) FROM quartiles
UNION ALL SELECT 13, 'high_value_order_share', AVG(is_high_value)::float8 FROM f
UNION ALL SELECT 14, 'high_value_revenue_share',
                 (SUM(revenue) FILTER (WHERE is_high_value = 1) / SUM(revenue))::float8 FROM f
UNION ALL SELECT 15, 'top10pct_customer_revenue_share',
                 (SUM(lifetime_revenue) FILTER (WHERE value_decile = 1) / SUM(lifetime_revenue))::float8 FROM c
UNION ALL SELECT 16, 'top10_category_revenue_share', (tc.revenue / t.revenue)::float8
          FROM top_categories tc CROSS JOIN totals t
UNION ALL SELECT 17, 'core_category_count', COUNT(*) FROM analytics.dim_category
          WHERE pareto_class = 'Core (top 80% of revenue)'
UNION ALL SELECT 18, 'sp_revenue_share',
                 (SUM(revenue) FILTER (WHERE state_code = 'SP') / SUM(revenue))::float8 FROM f
UNION ALL SELECT 19, 'avg_review_score', AVG(review_score)::float8 FROM f
UNION ALL SELECT 20, 'negative_review_rate',
                 AVG((review_score <= 2)::int) FILTER (WHERE review_score IS NOT NULL)::float8 FROM f
UNION ALL SELECT 21, 'avg_delivery_days', AVG(delivery_days)::float8 FROM f
UNION ALL SELECT 22, 'median_delivery_days',
                 PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delivery_days) FROM f
UNION ALL SELECT 23, 'on_time_rate', AVG(1 - is_late)::float8 FROM f
UNION ALL SELECT 24, 'late_rate', AVG(is_late)::float8 FROM f
UNION ALL SELECT 25, 'avg_review_on_time', AVG(review_score) FILTER (WHERE is_late = 0)::float8 FROM f
UNION ALL SELECT 26, 'avg_review_late', AVG(review_score) FILTER (WHERE is_late = 1)::float8 FROM f
UNION ALL SELECT 27, 'negative_review_rate_on_time',
                 AVG((review_score <= 2)::int) FILTER (WHERE is_late = 0 AND review_score IS NOT NULL)::float8 FROM f
UNION ALL SELECT 28, 'negative_review_rate_late',
                 AVG((review_score <= 2)::int) FILTER (WHERE is_late = 1 AND review_score IS NOT NULL)::float8 FROM f
UNION ALL SELECT 29, 'avg_promised_days', AVG(promised_days)::float8 FROM f
UNION ALL SELECT 30, 'freight_share', (freight / revenue)::float8 FROM totals
UNION ALL SELECT 31, 'mom_revenue_growth_aug_2018',
                 (MAX(revenue) FILTER (WHERE month = DATE '2018-08-01')
                  / MAX(revenue) FILTER (WHERE month = DATE '2018-07-01') - 1)::float8 FROM monthly
UNION ALL SELECT 32, 'yoy_revenue_growth_jan_aug',
                 (SUM(revenue) FILTER (WHERE month BETWEEN DATE '2018-01-01' AND DATE '2018-08-01')
                  / SUM(revenue) FILTER (WHERE month BETWEEN DATE '2017-01-01' AND DATE '2017-08-01') - 1)::float8
          FROM monthly
UNION ALL SELECT 33, 'seg_champions', COUNT(*) FILTER (WHERE rfm_segment = 'Champions') FROM c
UNION ALL SELECT 34, 'seg_at_risk_repeaters', COUNT(*) FILTER (WHERE rfm_segment = 'At-Risk Repeaters') FROM c
UNION ALL SELECT 35, 'seg_high_value_new', COUNT(*) FILTER (WHERE rfm_segment = 'High-Value New') FROM c
UNION ALL SELECT 36, 'seg_high_value_at_risk', COUNT(*) FILTER (WHERE rfm_segment = 'High-Value At Risk') FROM c
UNION ALL SELECT 37, 'seg_standard_new', COUNT(*) FILTER (WHERE rfm_segment = 'Standard New') FROM c
UNION ALL SELECT 38, 'seg_hibernating', COUNT(*) FILTER (WHERE rfm_segment = 'Hibernating') FROM c
) kpis
ORDER BY ord;

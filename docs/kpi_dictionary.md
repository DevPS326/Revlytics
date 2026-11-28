# KPI Dictionary

One definition per KPI, implemented three times. pandas and DAX are reconciled with 0 mismatches
([`docs/validation/kpi_reconciliation.md`](validation/kpi_reconciliation.md)); the PostgreSQL column fills in after
`python src/warehouse.py` and `python src/validate_kpis.py --sql`:

- **pandas** — [`src/validate_kpis.py`](../src/validate_kpis.py), from the star schema in `data/powerbi/`
- **PostgreSQL** — [`sql/05_kpi_checks.sql`](../sql/05_kpi_checks.sql), from the `analytics` schema built in SQL
- **DAX** — the Power BI measures ([`docs/dax_measures.md`](dax_measures.md)), exported with
  [`scripts/powerbi/export_dax_kpis.ps1`](../scripts/powerbi/export_dax_kpis.ps1)

**Scope for every KPI:** delivered orders only (96,478 of 99,441 orders), purchased 15 Sep 2016 – 29 Aug 2018.
Revenue is in Brazilian reais (R$).

## Revenue & growth

| KPI | Business definition | Formula | Source | Full-period value |
|---|---|---|---|---:|
| Total Revenue | Money customers paid for items and shipping | Σ (item price + freight) | `order_items` → `fact_orders.revenue` | R$15,419,773.75 |
| Delivered Orders | Orders that reached the customer | count of orders with status `delivered` | `orders` | 96,478 |
| Unique Customers | Distinct people who bought | count distinct `customer_unique_id` | `customers` | 93,358 |
| Average Order Value (AOV) | Revenue per order | Total Revenue ÷ Delivered Orders | fact_orders | R$159.83 |
| Revenue per Customer | Revenue per buyer over the period | Total Revenue ÷ Unique Customers | fact_orders | R$165.17 |
| Revenue Growth YTD vs PY | Growth of the latest year-to-date | Rev(Jan–Aug 2018) ÷ Rev(Jan–Aug 2017) − 1 | fact_orders + dim_date | +143.4% |
| MoM Revenue Growth | Month-over-month change | Rev(month) ÷ Rev(prior month) − 1 | fact_orders + dim_date | Aug 2018: −4.1% |
| Freight Share | Shipping as a share of what customers pay | Σ freight ÷ Total Revenue | fact_orders | 14.3% |

*Why item price + freight, not `payment_value`:* payments include installment interest and vouchers and exist for
one fewer order; item-level revenue ties to what was sold. The two differ by 0.02% in total.

## Revenue concentration

| KPI | Business definition | Formula | Value |
|---|---|---|---:|
| High-Value Order Threshold | Order size above which an order is an outlier | Q3 + 1.5 × (Q3 − Q1) of order revenue, full period | R$347.88 |
| High-Value Order Share | Share of orders above the threshold | orders with revenue > threshold ÷ orders | 7.9% |
| High-Value Revenue Share | Revenue carried by those orders | their revenue ÷ Total Revenue | 33.7% |
| Top 10% Customers Revenue Share | Dependence on the best customers | revenue of top lifetime-revenue decile ÷ Total Revenue | 38.3% |
| Top 10 Categories Revenue Share | Dependence on the largest categories | revenue of 10 largest categories ÷ Total Revenue | 62.4% |
| Categories to 80% of Revenue | Breadth of the core assortment | smallest number of categories (ranked by revenue) whose cumulative share reaches 80% of categorised revenue | 17 of 73 |

## Customers & retention

| KPI | Business definition | Formula | Value |
|---|---|---|---:|
| Repeat Customer Rate | Customers who bought more than once | customers with ≥ 2 delivered orders ÷ customers | 3.00% |
| Return-Visit Rate | Customers who came back on a different day | customers with orders on ≥ 2 distinct dates ÷ customers | 2.16% |
| Repeat Order Revenue Share | Revenue from repeat purchases | revenue of each customer's 2nd and later orders ÷ Total Revenue | 2.95% |
| Month-1 Retention | Share of new customers who order again the next calendar month | customers ordering in month *first-order month + 1* ÷ customers in all cohorts where that month is observable (customer-weighted) | 0.48% |
| Month-3 Retention | Same, three months later | as above with + 3 | 0.25% |
| RFM segment counts | Customers per RFM v2 segment (as of 30 Aug 2018) | rules below | see below |

*Why customer-weighted retention:* the original analysis averaged cohort percentages, which let a one-customer
cohort (Dec 2016, 100%) inflate Month-1 retention to 5.45%. Weighting by customers gives 0.48%.

*Why a return-visit rate:* 29.6% of second orders were placed on the same day as the first (split baskets), which
is not a return visit.

**RFM v2 segmentation** (`src/features.py`, mirrored in SQL). Recency = days from last order to 30 Aug 2018; R and M
are quartiles (PERCENTILE_CONT cut-offs); F = order count capped at 3; *active* = last order within 180 days (83% of
observed second orders happen within 180 days).

| Segment | Rule | Customers | % customers | % revenue |
|---|---|---:|---:|---:|
| Champions | 2+ orders, active | 1,230 | 1.3% | 2.6% |
| At-Risk Repeaters | 2+ orders, not active | 1,571 | 1.7% | 3.0% |
| High-Value New | 1 order, top-25% spend, active | 8,960 | 9.6% | 23.0% |
| High-Value At Risk | 1 order, top-25% spend, not active | 12,607 | 13.5% | 31.7% |
| Standard New | 1 order, lower spend, active | 27,787 | 29.8% | 16.2% |
| Hibernating | 1 order, lower spend, not active | 41,203 | 44.1% | 23.6% |

## Delivery & customer experience

| KPI | Business definition | Formula | Value |
|---|---|---|---:|
| On-Time Delivery Rate | Promise kept | orders delivered on or before the estimated date ÷ orders with a delivery date | 93.2% |
| Late Delivery Rate | Promise broken | delivered calendar date > estimated date, ÷ orders with a delivery date | 6.8% |
| Average / Median Delivery Days | Speed | (delivered timestamp − purchase timestamp) in days | 12.6 / 10.2 |
| Average Promised Days | How long customers are told to wait | estimated date − purchase date | 24.4 |
| Average Review Score | Satisfaction | mean of the latest review per order (orders without a review excluded) | 4.16 |
| Negative Review Rate | Dissatisfaction | 1–2 star reviews ÷ reviewed orders | 12.8% |
| Negative Review Rate — Late / On-time | Dissatisfaction by delivery outcome | as above, filtered | 62.4% / 9.3% |
| Late Share of Negative Reviews | Share of 1–2★ reviews that come from late orders | 1–2★ reviews on late orders ÷ all 1–2★ reviews | 32.4% |

*Why calendar dates for "late":* the estimated date has no time of day. Comparing timestamps marks a delivery at
10:00 on the promised day as late and gives 8.1% instead of 6.8%.

## Implementations

| KPI | SQL (`analytics` schema) | DAX measure |
|---|---|---|
| Total Revenue | `SUM(revenue)` | `[Total Revenue] = SUM(fact_orders[revenue])` |
| Delivered Orders | `COUNT(*)` | `[Total Orders] = COUNTROWS(fact_orders)` |
| Unique Customers | `COUNT(DISTINCT customer_key)` | `[Unique Customers] = DISTINCTCOUNT(fact_orders[customer_key])` |
| AOV | `SUM(revenue) / COUNT(*)` | `[Average Order Value] = DIVIDE([Total Revenue], [Total Orders])` |
| Revenue Growth YTD vs PY | `SUM(revenue) FILTER (Jan–Aug 2018) / SUM(revenue) FILTER (Jan–Aug 2017) - 1` | `[Revenue Growth YTD vs PY %]` (`DATESBETWEEN` on `dim_date`) |
| MoM Revenue Growth | `LAG(SUM(revenue)) OVER (ORDER BY month)` | `[MoM Revenue Growth %]` (`DATEADD(dim_date[date], -1, MONTH)`); card: `[Latest Month MoM Growth %]` |
| High-Value Threshold | `PERCENTILE_CONT(0.75) … + 1.5 * (q3 - q1)` | `[High-Value Order Threshold]` (`PERCENTILE.INC`, `REMOVEFILTERS()`) |
| High-Value Revenue Share | `SUM(revenue) FILTER (WHERE is_high_value = 1) / SUM(revenue)` | `[High-Value Revenue Share %]` |
| Categories to 80% | `SUM(...) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)` | `[Categories to 80% of Revenue]` (`ADDCOLUMNS` + running total) |
| Repeat Customer Rate | `AVG(is_repeat)` on `dim_customer` | `[Repeat Customer Rate %]` (`FILTER(VALUES(customer), COUNTROWS ≥ 2)`) |
| Month-1 Retention | eligible cohorts via `cohort_month + INTERVAL 'k months' <= last month` | `[Month-1 Retention %]` → `[Retention % (Customer-Weighted)]` |
| Late Delivery Rate | `AVG(is_late)` (NULL for undelivered) | `[Late Delivery Rate %]` (`is_late == 1`, strict equality) |
| Average Review Score | `AVG(review_score)` (NULLs ignored) | `[Average Review Score] = AVERAGE(fact_orders[review_score])` |
| Negative Review Rate | `AVG((review_score <= 2)::int) FILTER (WHERE review_score IS NOT NULL)` | `[Negative Review Rate %]` |

Full SQL: [`sql/05_kpi_checks.sql`](../sql/05_kpi_checks.sql) · Full DAX: [`docs/dax_measures.md`](dax_measures.md)

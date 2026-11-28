# DAX Measure Library

All 57 measures live in the `_Measures` table of the Power BI model (source of truth: [`dashboard/Revlytics.SemanticModel/definition/tables/_Measures.tmdl`](../dashboard/Revlytics.SemanticModel/definition/tables/_Measures.tmdl)). The model sets `discourageImplicitMeasures`, so every number on the dashboard comes from one of these definitions.

Conventions:

- `DIVIDE` for every ratio (no divide-by-zero errors).
- Filters on flag columns use `==` (strict equality). In DAX `BLANK() = 0` is **true**, so `is_late = 0` would count the 8 orders without a delivery date as on time; the KPI reconciliation caught exactly this bug.
- Time intelligence runs on `dim_date`, which is marked as the model's date table.
- Measures in `5. Formatting` return colours for conditional formatting; they are not KPIs.

| Folder | Measures |
|---|---|
| 1. Revenue | 12 |
| 2. Concentration | 11 |
| 3. Customers | 15 |
| 4. Delivery & Experience | 18 |
| 5. Formatting | 1 |

## 1. Revenue

### Total Revenue

Item price + freight across delivered orders.

Format: `"R$"#,0`

```dax
Total Revenue =
SUM ( fact_orders[revenue] )
```

### Total Orders

Delivered orders.

Format: `#,0`

```dax
Total Orders =
COUNTROWS ( fact_orders )
```

### Average Order Value

Revenue per delivered order.

Format: `"R$"#,0.00`

```dax
Average Order Value =
DIVIDE ( [Total Revenue], [Total Orders] )
```

### Revenue per Customer

Revenue per unique customer.

Format: `"R$"#,0.00`

```dax
Revenue per Customer =
DIVIDE ( [Total Revenue], [Unique Customers] )
```

### Revenue Previous Month

Revenue in the prior month.

Format: `"R$"#,0`

```dax
Revenue Previous Month =
CALCULATE ( [Total Revenue], DATEADD ( dim_date[date], -1, MONTH ) )
```

### MoM Revenue Growth %

Month-over-month revenue growth; use with a month axis.

Format: `+0.0%;-0.0%;0.0%`

```dax
MoM Revenue Growth % =
VAR CurrentRevenue = [Total Revenue]
VAR PreviousRevenue = [Revenue Previous Month]
RETURN
    IF (
        NOT ISBLANK ( CurrentRevenue ) && NOT ISBLANK ( PreviousRevenue ),
        DIVIDE ( CurrentRevenue - PreviousRevenue, PreviousRevenue )
    )
```

### Latest Month MoM Growth %

Latest month in the data (Aug 2018) vs the prior month, for KPI cards.

Format: `+0.0%;-0.0%;0.0%`

```dax
Latest Month MoM Growth % =
VAR LastOrderDate = MAX ( fact_orders[order_date] )
VAR LastMonth = EOMONTH ( LastOrderDate, -1 ) + 1
VAR CurrentRevenue = CALCULATE ( [Total Revenue], dim_date[month_start] = LastMonth )
VAR PreviousRevenue = CALCULATE ( [Total Revenue], dim_date[month_start] = EDATE ( LastMonth, -1 ) )
RETURN
    DIVIDE ( CurrentRevenue - PreviousRevenue, PreviousRevenue )
```

### Revenue Growth YTD vs PY %

Jan-Aug 2018 revenue vs Jan-Aug 2017 (latest year-to-date vs same period last year).

Format: `+0.0%;-0.0%;0.0%`

```dax
Revenue Growth YTD vs PY % =
VAR LastOrderDate = CALCULATE ( MAX ( fact_orders[order_date] ), REMOVEFILTERS ( dim_date ) )
VAR YearStart = DATE ( YEAR ( LastOrderDate ), 1, 1 )
VAR PeriodEnd = EOMONTH ( LastOrderDate, 0 )
VAR CurrentYTD = CALCULATE ( [Total Revenue], DATESBETWEEN ( dim_date[date], YearStart, PeriodEnd ) )
VAR PriorYTD =
    CALCULATE ( [Total Revenue], DATESBETWEEN ( dim_date[date], EDATE ( YearStart, -12 ), EOMONTH ( PeriodEnd, -12 ) ) )
RETURN
    DIVIDE ( CurrentYTD - PriorYTD, PriorYTD )
```

### Freight Revenue

Freight charged to customers.

Format: `"R$"#,0`

```dax
Freight Revenue =
SUM ( fact_orders[freight_value] )
```

### Freight Share %

Freight as a share of revenue.

Format: `0.0%`

```dax
Freight Share % =
DIVIDE ( [Freight Revenue], [Total Revenue] )
```

### Revenue Share %

Share of the revenue shown in the visual.

Format: `0.0%`

```dax
Revenue Share % =
DIVIDE ( [Total Revenue], CALCULATE ( [Total Revenue], ALLSELECTED () ) )
```

### Order Share %

Share of the orders shown in the visual.

Format: `0.0%`

```dax
Order Share % =
DIVIDE ( [Total Orders], CALCULATE ( [Total Orders], ALLSELECTED () ) )
```


## 2. Concentration

### High-Value Order Threshold

Tukey upper fence of order revenue (Q3 + 1.5 IQR), full period.

Format: `"R$"#,0.00`

```dax
High-Value Order Threshold =
VAR Q1 = CALCULATE ( PERCENTILE.INC ( fact_orders[revenue], 0.25 ), REMOVEFILTERS () )
VAR Q3 = CALCULATE ( PERCENTILE.INC ( fact_orders[revenue], 0.75 ), REMOVEFILTERS () )
RETURN
    Q3 + 1.5 * ( Q3 - Q1 )
```

### High-Value Orders

Orders above the threshold.

Format: `#,0`

```dax
High-Value Orders =
CALCULATE ( [Total Orders], fact_orders[is_high_value] = 1 )
```

### High-Value Revenue

Revenue from high-value orders.

Format: `"R$"#,0`

```dax
High-Value Revenue =
CALCULATE ( [Total Revenue], fact_orders[is_high_value] = 1 )
```

### High-Value Order Share %

Share of orders above the threshold.

Format: `0.0%`

```dax
High-Value Order Share % =
DIVIDE ( [High-Value Orders], [Total Orders] )
```

### High-Value Revenue Share %

Share of revenue from high-value orders.

Format: `0.0%`

```dax
High-Value Revenue Share % =
DIVIDE ( [High-Value Revenue], [Total Revenue] )
```

### Top 10% Customers Revenue Share %

Revenue share of the top lifetime-revenue decile of customers.

Format: `0.0%`

```dax
Top 10% Customers Revenue Share % =
DIVIDE ( CALCULATE ( [Total Revenue], dim_customer[value_decile] = 1 ), [Total Revenue] )
```

### Product Categories

Categories with orders (excludes Uncategorised).

Format: `#,0`

```dax
Product Categories =
CALCULATE ( DISTINCTCOUNT ( fact_orders[category] ), fact_orders[category] <> "unknown" )
```

### Top 10 Categories Revenue Share %

Share of revenue from the ten largest categories.

Format: `0.0%`

```dax
Top 10 Categories Revenue Share % =
VAR Top10 =
    TOPN ( 10, FILTER ( ALL ( dim_category ), dim_category[category] <> "unknown" ), [Total Revenue], DESC )
RETURN
    DIVIDE ( CALCULATE ( [Total Revenue], Top10 ), [Total Revenue] )
```

### Categories to 80% of Revenue

Number of largest categories needed to reach 80% of categorised revenue.

Format: `#,0`

```dax
Categories to 80% of Revenue =
VAR Categories =
    ADDCOLUMNS (
        FILTER ( ALL ( dim_category ), dim_category[category] <> "unknown" ),
        "@Revenue", [Total Revenue]
    )
VAR TotalRevenue = SUMX ( Categories, [@Revenue] )
VAR WithShareBefore =
    ADDCOLUMNS (
        Categories,
        "@Before",
            VAR ThisRevenue = [@Revenue]
            RETURN SUMX ( FILTER ( Categories, [@Revenue] > ThisRevenue ), [@Revenue] )
    )
RETURN
    COUNTROWS ( FILTER ( WithShareBefore, [@Revenue] > 0 && DIVIDE ( [@Before], TotalRevenue ) < 0.8 ) )
```

### Category Revenue Share %

Category share of total revenue.

Format: `0.0%`

```dax
Category Revenue Share % =
DIVIDE ( [Total Revenue], CALCULATE ( [Total Revenue], REMOVEFILTERS ( dim_category ) ) )
```

### Cumulative Revenue Share %

Pareto: cumulative share of categorised revenue up to this category (ranked by revenue).

Format: `0.0%`

```dax
Cumulative Revenue Share % =
VAR CurrentRevenue = [Total Revenue]
VAR Categories =
    ADDCOLUMNS (
        FILTER ( ALL ( dim_category ), dim_category[category] <> "unknown" ),
        "@Revenue", [Total Revenue]
    )
VAR TotalRevenue = SUMX ( Categories, [@Revenue] )
VAR Cumulative = SUMX ( FILTER ( Categories, [@Revenue] >= CurrentRevenue ), [@Revenue] )
RETURN
    IF ( HASONEVALUE ( dim_category[category] ) && NOT ISBLANK ( CurrentRevenue ), DIVIDE ( Cumulative, TotalRevenue ) )
```


## 3. Customers

### Unique Customers

Distinct customer_unique_id.

Format: `#,0`

```dax
Unique Customers =
DISTINCTCOUNT ( fact_orders[customer_key] )
```

### Repeat Customers

Customers with 2+ delivered orders in the current context.

Format: `#,0`

```dax
Repeat Customers =
COUNTROWS (
    FILTER ( VALUES ( fact_orders[customer_key] ), CALCULATE ( COUNTROWS ( fact_orders ) ) >= 2 )
)
```

### Repeat Customer Rate %

Repeat customers / unique customers.

Format: `0.00%`

```dax
Repeat Customer Rate % =
DIVIDE ( [Repeat Customers], [Unique Customers] )
```

### Return-Visit Customers

Customers who ordered on 2+ different days (excludes same-day split baskets).

Format: `#,0`

```dax
Return-Visit Customers =
COUNTROWS (
    FILTER ( VALUES ( fact_orders[customer_key] ), CALCULATE ( DISTINCTCOUNT ( fact_orders[order_date] ) ) >= 2 )
)
```

### Return-Visit Rate %

Share of customers who came back on a later day.

Format: `0.00%`

```dax
Return-Visit Rate % =
DIVIDE ( [Return-Visit Customers], [Unique Customers] )
```

### New Customers

Customers whose first-ever order falls in the current context.

Format: `#,0`

```dax
New Customers =
CALCULATE ( [Unique Customers], fact_orders[is_first_order] = 1 )
```

### Repeat Order Revenue Share %

Share of revenue from customers' 2nd and later orders.

Format: `0.00%`

```dax
Repeat Order Revenue Share % =
DIVIDE ( CALCULATE ( [Total Revenue], fact_orders[customer_order_seq] >= 2 ), [Total Revenue] )
```

### Customer Share %

Share of customers (use with dim_customer attributes).

Format: `0.0%`

```dax
Customer Share % =
DIVIDE ( [Unique Customers], CALCULATE ( [Unique Customers], REMOVEFILTERS ( dim_customer ) ) )
```

### Customer Revenue Share %

Share of revenue (use with dim_customer attributes).

Format: `0.0%`

```dax
Customer Revenue Share % =
DIVIDE ( [Total Revenue], CALCULATE ( [Total Revenue], REMOVEFILTERS ( dim_customer ) ) )
```

### Last Data Month

First day of the last month with orders.

Format: `mmm yyyy`

```dax
Last Data Month =
CALCULATE ( EOMONTH ( MAX ( fact_orders[order_date] ), -1 ) + 1, REMOVEFILTERS () )
```

### Cohort Size

Customers whose first order was in the cohort month.

Format: `#,0`

```dax
Cohort Size =
CALCULATE ( [Unique Customers], fact_orders[months_since_first] = 0 )
```

### Cohort Retention %

Share of a cohort ordering again N months after its first-order month (cohort matrix).

Format: `0.00%`

```dax
Cohort Retention % =
VAR MonthsAfter = SELECTEDVALUE ( fact_orders[months_since_first] )
VAR CohortMonth = SELECTEDVALUE ( dim_customer[cohort_month] )
VAR CohortCustomers = [Cohort Size]
VAR IsObservable =
    NOT ISBLANK ( MonthsAfter ) && NOT ISBLANK ( CohortMonth )
        && EDATE ( CohortMonth, MonthsAfter ) <= [Last Data Month]
RETURN
    IF ( IsObservable && CohortCustomers > 0, DIVIDE ( [Unique Customers] + 0, CohortCustomers ) )
```

### Retention % (Customer-Weighted)

Retained customers / customers in all cohorts where that month is observable.

Format: `0.00%`

```dax
Retention % (Customer-Weighted) =
VAR MonthsAfter = SELECTEDVALUE ( fact_orders[months_since_first] )
VAR LastEligibleCohort = EDATE ( [Last Data Month], -MonthsAfter )
VAR EligibleCohorts =
    FILTER ( VALUES ( dim_customer[cohort_month] ), dim_customer[cohort_month] <= LastEligibleCohort )
VAR Retained = CALCULATE ( [Unique Customers], EligibleCohorts )
VAR Eligible = CALCULATE ( [Unique Customers], EligibleCohorts, fact_orders[months_since_first] = 0 )
RETURN
    IF ( NOT ISBLANK ( MonthsAfter ), DIVIDE ( Retained, Eligible ) )
```

### Month-1 Retention %

Customer-weighted share ordering again in the calendar month after their first.

Format: `0.00%`

```dax
Month-1 Retention % =
CALCULATE ( [Retention % (Customer-Weighted)], fact_orders[months_since_first] = 1 )
```

### Month-3 Retention %

Customer-weighted share ordering in the third month after their first.

Format: `0.00%`

```dax
Month-3 Retention % =
CALCULATE ( [Retention % (Customer-Weighted)], fact_orders[months_since_first] = 3 )
```


## 4. Delivery & Experience

### Late Orders

Delivered after the promised date.

Format: `#,0`

```dax
Late Orders =
CALCULATE ( [Total Orders], fact_orders[is_late] == 1 )
```

### On-Time Orders

Delivered on or before the promised date.

Format: `#,0`

```dax
On-Time Orders =
CALCULATE ( [Total Orders], fact_orders[is_late] == 0 )
```

### Late Delivery Rate %

Late / orders with a delivery date. Uses == so orders without a delivery date (BLANK) are not counted as on time.

Format: `0.0%`

```dax
Late Delivery Rate % =
DIVIDE ( [Late Orders] + 0, [Late Orders] + [On-Time Orders] )
```

### On-Time Delivery Rate %

On time / orders with a delivery date.

Format: `0.0%`

```dax
On-Time Delivery Rate % =
DIVIDE ( [On-Time Orders] + 0, [Late Orders] + [On-Time Orders] )
```

### Average Delivery Days

Mean days from purchase to delivery.

Format: `0.0`

```dax
Average Delivery Days =
AVERAGE ( fact_orders[delivery_days] )
```

### Median Delivery Days

Median days from purchase to delivery.

Format: `0.0`

```dax
Median Delivery Days =
MEDIAN ( fact_orders[delivery_days] )
```

### Average Promised Days

Mean days from purchase to the promised date.

Format: `0.0`

```dax
Average Promised Days =
AVERAGE ( fact_orders[promised_days] )
```

### Avg Days Delivered Early

Mean days between delivery and the promised date (positive = early).

Format: `0.0`

```dax
Avg Days Delivered Early =
- AVERAGE ( fact_orders[days_late] )
```

### Average Review Score

Mean review score of reviewed orders.

Format: `0.00`

```dax
Average Review Score =
AVERAGE ( fact_orders[review_score] )
```

### Reviewed Orders

Orders with a review.

Format: `#,0`

```dax
Reviewed Orders =
COUNT ( fact_orders[review_score] )
```

### Negative Reviews

1-2 star reviews (blank scores excluded explicitly: in DAX, BLANK <= 2 is true).

Format: `#,0`

```dax
Negative Reviews =
CALCULATE ( [Reviewed Orders], fact_orders[review_score] <= 2 && NOT ISBLANK ( fact_orders[review_score] ) )
```

### Negative Review Rate %

1-2 star reviews / reviewed orders.

Format: `0.0%`

```dax
Negative Review Rate % =
DIVIDE ( [Negative Reviews] + 0, [Reviewed Orders] )
```

### Avg Review (On Time)

Format: `0.00`

```dax
Avg Review (On Time) =
CALCULATE ( [Average Review Score], fact_orders[is_late] == 0 )
```

### Avg Review (Late)

Format: `0.00`

```dax
Avg Review (Late) =
CALCULATE ( [Average Review Score], fact_orders[is_late] == 1 )
```

### Negative Review Rate (On Time) %

Format: `0.0%`

```dax
Negative Review Rate (On Time) % =
CALCULATE ( [Negative Review Rate %], fact_orders[is_late] == 0 )
```

### Negative Review Rate (Late) %

Format: `0.0%`

```dax
Negative Review Rate (Late) % =
CALCULATE ( [Negative Review Rate %], fact_orders[is_late] == 1 )
```

### Late Share of Negative Reviews %

Share of all 1-2 star reviews that come from late orders.

Format: `0.0%`

```dax
Late Share of Negative Reviews % =
DIVIDE ( CALCULATE ( [Negative Reviews], fact_orders[is_late] == 1 ), [Negative Reviews] )
```

### Avg Freight per Order

Format: `"R$"#,0.00`

```dax
Avg Freight per Order =
DIVIDE ( [Freight Revenue], [Total Orders] )
```


## 5. Formatting

### Color Delivery Status

Bar colour: amber for late, blue otherwise.

```dax
Color Delivery Status =
SWITCH ( SELECTEDVALUE ( fact_orders[delivery_status] ), "Late", "#E8710A", "#1D4E89" )
```

# Data Model

One star schema, implemented twice — by pandas ([`src/build_star_schema.py`](../src/build_star_schema.py) →
`data/powerbi/*.csv`) and by PostgreSQL ([`sql/03_analytics_model.sql`](../sql/03_analytics_model.sql) → `analytics.*`).
Power BI imports the CSVs by default; it can read the PostgreSQL tables instead without any model change.

```mermaid
erDiagram
    dim_date      ||--o{ fact_orders : "date = order_date"
    dim_customer  ||--o{ fact_orders : "customer_key"
    dim_category  ||--o{ fact_orders : "category"
    dim_geography ||--o{ fact_orders : "state_code"

    fact_orders {
        string order_id PK
        string customer_key FK
        date   order_date FK
        string category FK
        string state_code FK
        double revenue
        double freight_value
        double delivery_days
        int    promised_days
        int    is_late
        int    review_score
        int    is_high_value
        int    customer_order_seq
        int    months_since_first
    }
    dim_customer {
        string customer_key PK
        date   cohort_month
        int    orders
        double lifetime_revenue
        int    recency_days
        string rfm_segment
        int    value_decile
    }
    dim_category {
        string category PK
        string category_name
        int    revenue_rank
        string pareto_class
    }
    dim_geography {
        string state_code PK
        string state_name
        string region
    }
    dim_date {
        date   date PK
        date   month_start
        int    year
        int    in_reporting_window
    }
```

## Tables

| Table | Grain | Rows | Key | Notes |
|---|---|---:|---|---|
| `fact_orders` | one delivered order | 96,478 | `order_id` | revenue, delivery, review and cohort attributes; degenerate dimensions `payment_type`, `delivery_status`, `delivery_bucket`, `value_band` |
| `dim_customer` | one real customer (`customer_unique_id`) | 93,358 | `customer_key` | RFM v2 scores and segment, cohort month, lifetime revenue and decile (snapshot 30 Aug 2018) |
| `dim_category` | one product category | 74 | `category` | 73 categories + Uncategorised; readable name, revenue rank, Pareto class |
| `dim_geography` | one Brazilian state | 27 | `state_code` | state name and IBGE macro-region |
| `dim_date` | one calendar day, 2016–2018 | 1,096 | `date` | marked as the model's date table; `in_reporting_window` = Jan 2017 – Aug 2018 |
| `_Measures` | — | 0 | — | holds the 57 DAX measures; no data |

Why these choices:

- **Order grain.** Every business question here is about orders or customers, and order-level revenue already
  aggregates items, payments and reviews without double counting. An item-grain fact would add rows, not answers.
- **Customer key = `customer_unique_id`.** Olist's `customer_id` is issued per order, so using it would make every
  customer look new (repeat rate 0%).
- **State on the fact, not the customer.** 37 customers ordered to more than one state; delivery analysis needs the
  destination of each order.
- **Flags computed upstream** (`is_late`, `is_high_value`, buckets, segments). Power BI measures, SQL and pandas then
  share one definition instead of three calculated-column variants.

## Relationships

| From (many) | To (one) | Cardinality | Cross-filter | Active |
|---|---|---|---|---|
| `fact_orders[customer_key]` | `dim_customer[customer_key]` | many-to-one | single (dimension → fact) | yes |
| `fact_orders[category]` | `dim_category[category]` | many-to-one | single | yes |
| `fact_orders[state_code]` | `dim_geography[state_code]` | many-to-one | single | yes |
| `fact_orders[order_date]` | `dim_date[date]` | many-to-one | single | yes |

All relationships are single-direction, so filters flow from dimensions to the fact only. The one place that needs
dimension-to-dimension logic, cohort retention, is handled inside the measures.
Auto date/time is off (`__PBI_TimeIntelligenceEnabled = 0`), so no hidden date tables are created.

In PostgreSQL the same relationships are declared as foreign keys (`fk_fact_customer`, `fk_fact_category`,
`fk_fact_geography`, `fk_fact_date`).

## Connecting Power BI to the data

### Option A — CSV import (default, no database needed)

1. `python scripts/powerbi/set_data_folder.py` — writes this checkout's `data/powerbi\` path into the `DataFolder`
   Power Query parameter (`dashboard/Revlytics.SemanticModel/definition/expressions.tmdl`).
2. Open `dashboard/Revlytics.pbip` in Power BI Desktop → **Refresh**.

`dashboard/powerbi.pbix` already contains the imported data and opens without either step.

### Option B — PostgreSQL warehouse

After `python src/warehouse.py` has built the `analytics` schema, replace the source step of each table's partition
(Power BI Desktop: **Transform data** → select the table → **Advanced Editor**) with, for example:

```powerquery
let
    Source = PostgreSQL.Database("localhost:5432", "revlytics"),
    fact_orders = Source{[Schema = "analytics", Item = "fact_orders"]}[Data]
in
    fact_orders
```

Column names and types are identical to the CSVs, so every relationship and measure keeps working. Power BI Desktop
ships with the Npgsql driver; it asks for the database user and password the first time and stores them in its own
credential store (**File → Options and settings → Data source settings**), never in the project files. Import mode is
recommended; the model is ~10 MB and DirectQuery adds no value at this size.

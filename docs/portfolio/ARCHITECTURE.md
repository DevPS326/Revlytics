# Revlytics architecture

Revlytics turns the nine Olist CSV tables into a four-page Power BI business review. Every headline number is computed three times by three separately written implementations (pandas, PostgreSQL and DAX), and the validation script exits non-zero if any of them disagree.

```mermaid
flowchart LR
  raw["data/raw<br/>9 Olist CSVs<br/>(downloaded, never committed)"]
  subgraph py["Python path"]
    pipe["src/data_pipeline.py<br/>clean, aggregate to order grain"]
    star["src/build_star_schema.py<br/>fact_orders + 4 dimensions"]
  end
  subgraph sqlp["SQL path (independent)"]
    load["sql/01–02<br/>raw schema, \copy load"]
    model_sql["sql/03_analytics_model.sql<br/>star schema rebuilt in SQL"]
    kpi_sql["sql/05_kpi_checks.sql"]
  end
  subgraph pbi["Power BI path"]
    tmdl["Semantic model (TMDL)<br/>5 tables, 57 measures"]
    report["Report (PBIR)<br/>4 pages, 53 visuals"]
  end
  raw --> pipe --> star --> csv["data/powerbi CSVs"]
  raw --> load --> model_sql --> kpi_sql
  csv -->|Power Query refresh| tmdl --> report
  csv --> kpi_py["src/validate_kpis.py<br/>pandas KPIs"]
  kpi_sql --> recon["docs/validation/kpi_reconciliation.md<br/>38 KPIs × 3 engines"]
  tmdl -->|"kpi_checks.dax via the local<br/>Analysis Services engine"| recon
  kpi_py --> recon
  raw --> trace["src/trace_kpi.py<br/>tests/test_data_quality.py"]
  csv --> trace
  raw --> exp["src/order_risk_experiment.py<br/>daily top-K risk ranking"]
```

## The three KPI paths

| Path | Input | Transformations written in | KPI logic written in |
|---|---|---|---|
| pandas | `data/raw` | Python (`data_pipeline.py`, `build_star_schema.py`) | Python (`validate_kpis.py`) |
| PostgreSQL | `data/raw` (loaded with `\copy`) | SQL (`sql/03_analytics_model.sql`) | SQL (`sql/05_kpi_checks.sql`) |
| DAX | `data/powerbi` (the pandas star schema) | Power Query (type and load only) | DAX measures (`_Measures.tmdl`, `kpi_checks.dax`) |

The SQL path rebuilds the order grain, review deduplication, customer identity and high-value threshold from the raw tables without reusing any Python output, so a grain or deduplication bug in one implementation shows up as a mismatch. The DAX path shares the pandas star schema as input, so it independently checks the measure logic (filters, denominators, time intelligence) but not the upstream cleaning.

## Grain rules every path implements

- **Scope:** orders whose final status is `delivered` (96,478).
- **No fan-out:** items and payments are aggregated to one row per order *before* any join. A naive orders × items × payments join inflates revenue (a test proves the inflation exists in this data).
- **One review per order:** the latest by creation date, then answer timestamp, then `review_id`. Orders without a review stay `NULL`; scores are never imputed.
- **Customer identity:** `customer_unique_id` (the person), not `customer_id` (one per order).
- **Missing delivery dates** are kept and excluded from on-time/late classification, not imputed.
- **High-value threshold:** Q3 + 1.5 × IQR of order revenue (R$347.88).

## Verification layers

| Layer | What it proves | Command |
|---|---|---|
| Three-engine reconciliation | 38 dashboard KPIs agree across pandas, PostgreSQL and DAX within rounding tolerance | `python src/validate_kpis.py --sql` |
| Fresh DAX execution | The DAX values come from refreshing the committed model in Power BI Desktop's engine, not from a saved file | `scripts/powerbi/refresh_and_export_dax.ps1` |
| Data-quality tests | Grain, fan-out, duplicate, missing-data and referential-integrity rules, recomputed from `data/raw` | `python -m unittest discover -s tests -v` |
| KPI traceability | Six headline KPIs recomputed from raw tables and from the fact table, plus order-level drill-down | `python src/trace_kpi.py --all` |
| Prioritisation experiment | A leakage-safe daily ranking benchmark with paired bootstrap intervals | `python src/order_risk_experiment.py` |

## What is not here

- No live data feed or scheduled refresh: the dataset is a historical public snapshot (September 2016 to August 2018).
- No Power BI Service deployment. The model and report are validated in Power BI Desktop 2.153 (April 2026).
- No cost or margin data, so revenue findings say nothing about profitability.

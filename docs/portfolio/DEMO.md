# Revlytics demo and reproduction

## Five-minute walkthrough

1. **The question.** Should a marketplace focus on retention, high-value orders, categories or delivery reliability? Start with the [executive overview](../../dashboard/screenshots/01_executive_overview.png).
2. **Retention.** The [customer page](../../dashboard/screenshots/02_customer_retention.png) shows 3.00% repeat customers versus 2.16% on a later day, a customer-weighted cohort heatmap, and the 12,607 high-value at-risk buyers.
3. **Concentration.** On the [product page](../../dashboard/screenshots/03_product_revenue.png), 17 of 73 categories reach 80% of categorized revenue, and orders above R$347.88 carry 33.7% of revenue.
4. **Operations.** The [operations page](../../dashboard/screenshots/04_operations_experience.png) shows a 6.8% late rate: 62.4% of reviewed late orders got 1–2 stars, against 9.3% of on-time orders.
5. **Why the numbers can be trusted.** Open [kpi_reconciliation.md](../validation/kpi_reconciliation.md): 38 KPIs from pandas, PostgreSQL and DAX, all ✅. Then run `python src/trace_kpi.py total_revenue` to trace a KPI from the dashboard back to raw rows.
6. **The experiment.** In [order_risk_experiment.md](../validation/order_risk_experiment.md), the model ties a one-line rule, so the recommendation is the rule.

The screenshots are static renders of `dashboard/Revlytics.pbip`. The executive overview's KPI cards show the reconciled values: R$15.42M, 96,478 orders, 93,358 customers, R$159.83 AOV, +143.4% year-to-date and −4.1% month-on-month.

## Reproduce

You need Python 3.11, PostgreSQL (tested with 18) and Power BI Desktop. Power BI Desktop is Windows-only and is needed for the DAX step alone.

1. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Download the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and put the nine CSVs in `data/raw/`. They are git-ignored.

3. Build the outputs:

   ```bash
   python src/data_pipeline.py                 # data/processed (order grain, RFM, cohorts)
   python src/build_star_schema.py             # data/powerbi (fact + 4 dimensions)
   ```

4. Run the guards:

   ```bash
   python -m unittest discover -s tests -v     # 11 grain, fan-out, duplicate, missing-data, integrity, trace tests
   python src/trace_kpi.py --all               # 6 headline KPIs: fact table vs raw recomputation
   python src/trace_kpi.py --order <order_id>  # one order's fact row and raw rows
   ```

5. Build the PostgreSQL warehouse and reconcile. Copy `.env.example` to `.env` and set `PG*` (or use pgpass), then:

   ```bash
   python src/warehouse.py                     # raw schema, \copy load, analytics star schema in SQL
   python src/validate_kpis.py --sql           # pandas vs PostgreSQL vs DAX; exits 1 on any mismatch
   ```

6. Freshly execute DAX (Windows, Power BI Desktop installed), then rerun the reconciliation:

   ```bash
   powershell -ExecutionPolicy Bypass -File scripts/powerbi/refresh_and_export_dax.ps1
   python src/validate_kpis.py --sql
   ```

7. Run the experiment:

   ```bash
   python src/order_risk_experiment.py         # docs/validation/order_risk_experiment.{json,md}
   ```

Recorded wall-clock times on a Windows laptop (single runs):

| Step | Time |
|---|---:|
| Pipeline | 13 s |
| Star schema | 40 s |
| Warehouse build | 20 s |
| Three-engine validation | 21–39 s |
| Tests | 15 s |
| Experiment | 57 s |
| Desktop refresh and DAX export | about 1 minute |

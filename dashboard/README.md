# Revlytics Power BI Dashboard

Four pages, one story: **marketplace scale → revenue concentration → retention problem → customer segments →
operational drivers → actions.**

| File | What it is |
|---|---|
| `powerbi.pbix` | The finished report with data embedded (10.5 MB). It is not committed, because it embeds data derived from the Olist dataset. Build it locally from the PBIP. |
| [`Revlytics.pbip`](Revlytics.pbip) | The same report as a Power BI Project, the source of truth, in plain text. |
| [`Revlytics.SemanticModel/`](Revlytics.SemanticModel/definition/) | Semantic model in TMDL: 5 tables, 4 relationships, 57 measures |
| [`Revlytics.Report/`](Revlytics.Report/definition/) | Report in PBIR: 4 pages, 53 visuals, one theme |
| [`screenshots/`](screenshots/) | Page renders used in the main README |

## Opening it

- **Just look:** the four page renders are in [`screenshots/`](screenshots/). The data-embedding `powerbi.pbix` is kept out of the repository.
- **Work from source:** run `python scripts/powerbi/set_data_folder.py` to point the `DataFolder` parameter at your
  checkout's `data/powerbi\`, then open `Revlytics.pbip` and click **Refresh**. The project was authored in Power BI
  Desktop 2.153 (April 2026). It uses the PBIR report format, which is in preview in that version.

## Model

Star schema (details in [`docs/data_model.md`](../docs/data_model.md)):

- `fact_orders`, one row per delivered order, plus `dim_customer`, `dim_category`, `dim_geography` and `dim_date`.
- All relationships are many-to-one, single direction.
- `dim_date` is marked as the date table.

Every number on the canvas comes from a measure in `_Measures`, documented in
[`docs/dax_measures.md`](../docs/dax_measures.md). Implicit measures are disabled.

## Pages

### 1 · Executive Overview — *How is the marketplace performing?*

| Visual | Fields | Answers |
|---|---|---|
| 6 KPI cards | Total Revenue · Total Orders · Unique Customers · Average Order Value · Revenue Growth YTD vs PY % · Latest Month MoM Growth % | Scale and momentum |
| Combo chart | `dim_date[month_start]` · columns Total Revenue · line Average Order Value (secondary axis from 0) | Growth came from volume; basket size stayed flat |
| Bar chart | `dim_category[category_name]` (rank 1–10) · Total Revenue | Which categories drive revenue |
| Bar chart | `dim_geography[region]` · Revenue Share % | Where revenue comes from |
| 3 cards | High-Value Revenue Share % · Top 10% Customers Revenue Share % · Categories to 80% of Revenue | How concentrated revenue is |
| Findings panel | static text | Measured findings and priority actions |

### 2 · Customer & Retention — *Who are the valuable customers, and why is repeat behaviour weak?*

| Visual | Fields | Answers |
|---|---|---|
| 6 KPI cards | Repeat Customer Rate % · Return-Visit Rate % · Month-1 / Month-3 Retention % · Repeat Order Revenue Share % · Revenue per Customer | How weak retention is |
| Clustered bar | `dim_customer[rfm_segment]` · Customer Share % vs Customer Revenue Share % | Which segments hold the value |
| Column chart | `dim_customer[value_decile_label]` · Customer Revenue Share % | Customer value distribution |
| Cohort matrix | `dim_customer[cohort_month]` × `fact_orders[months_since_first]` (1–6) · Cohort Retention %, gradient | Retention by cohort over time |
| Findings panel | static text | Why repeat is weak; action with a labelled scenario estimate |

### 3 · Product & Revenue Intelligence — *Where does revenue come from?*

| Visual | Fields | Answers |
|---|---|---|
| 6 KPI cards | Product Categories · Categories to 80% of Revenue · Top 10 Categories Revenue Share % · High-Value Order Threshold · High-Value Order / Revenue Share % | Assortment breadth and concentration |
| Pareto combo | top 20 categories · Total Revenue columns · Cumulative Revenue Share % line | How few categories carry 80% |
| Scatter | top 12 categories · Total Orders (x) · Average Order Value (y) · Total Revenue (size) | Volume vs basket size |
| Clustered column | `fact_orders[value_band]` · Order Share % vs Revenue Share % | Dependence on high-value orders |
| Table | top 10 categories · Revenue, Orders, AOV, High-value %, Avg review, Late % (shaded) | Value, experience and fulfilment per category |

### 4 · Operations & Customer Experience — *How does fulfilment affect customer experience?*

| Visual | Fields | Answers |
|---|---|---|
| 6 KPI cards | On-Time / Late Delivery Rate % · Average Delivery Days · Average Promised Days · Average Review Score · Late Share of Negative Reviews % | Fulfilment and satisfaction |
| Clustered column | `fact_orders[delivery_bucket]` × `delivery_status` · Average Review Score | Broken promise vs slow delivery |
| Combo chart | month · Late Delivery Rate % columns · Average Review Score line | When promises break, reviews drop |
| Table | `dim_geography[region]` · Orders, Late %, Avg / Promised days, Freight %, Avg review | Regional patterns |
| Column chart | `delivery_status` · Negative Review Rate % | Cost of a late delivery in reviews |

## Design system

- **Canvas:** 1280 × 720. Light grey page `#F3F5F8`, white cards with a 1 px `#E3E8EF` border and 6 px radius.
- **Colour:** one primary accent, navy `#1D4E89`, for the measure in focus. One highlight, amber `#E8710A`, only for
  problems (late orders, lines that carry the story). Light blue `#9DB7D5` for comparison series.
- **Type:** Segoe UI throughout. Page title 17 pt, visual titles 11 pt semibold, subtitles 8.5 pt grey. The title
  states the finding; the subtitle states what is plotted.
- **Layout:** header → KPI row → two analysis rows. No pie charts, no 3D, no decorative visuals, no slicers. The
  filter pane stays available, collapsed.
- **Scenario numbers** appear only in grey, explicitly labelled "Scenario estimate · modeled" or "Sensitivity · not
  a forecast". The theme lives in
  [`Revlytics.Report/StaticResources/RegisteredResources/RevlyticsTheme.json`](Revlytics.Report/StaticResources/RegisteredResources/RevlyticsTheme.json).

KPI cards and charts respond to filters. The findings panels are static text describing the full period.

## How the report was built and checked

1. The model (TMDL) and report (PBIR) are plain-text files. Every JSON file validates against Microsoft's
   published schemas.
2. Power BI Desktop opened the project; the model was refreshed and every page reviewed on the canvas.
3. All 38 KPIs shown on the dashboard were queried from the running model with
   [`scripts/powerbi/export_dax_kpis.ps1`](../scripts/powerbi/export_dax_kpis.ps1) and reconciled with pandas
   ([`docs/validation/kpi_reconciliation.md`](../docs/validation/kpi_reconciliation.md)): 0 mismatches, on both
   the PBIP and the saved PBIX.
4. `powerbi.pbix` was saved from Power BI Desktop (**File → Save as → Power BI file**).
5. Screenshots: **File → Export → Export to PDF**; each page was rendered at 2,507 × 1,410 px and cropped to the
   canvas.

To re-check after changing the model, run the end-to-end script. It opens the PBIP, runs a full refresh in Desktop's local engine, exports the 38 KPI measures and closes Desktop without saving. Then reconcile:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/powerbi/refresh_and_export_dax.ps1
python src/validate_kpis.py --sql
```

This was last run on November 29, 2026 with Power BI Desktop 2.153. All 38 KPIs matched pandas and PostgreSQL, and the export was byte-identical to the committed `kpis_dax.csv`.

# Revlytics
### Revenue Intelligence & Customer Retention Analytics

An e-commerce analytics case study connecting revenue concentration, repeat purchasing and delivery performance to practical business decisions.

**96,478 delivered orders · 93,358 customers · R$15.42M analyzed · 4 Power BI dashboard pages**

Brazilian Olist marketplace data, September 2016–August 2018. Project stack: Python, pandas, PostgreSQL, Power BI and DAX.

> **Publication status:** The repository contains the Python pipeline, the PostgreSQL warehouse SQL, the Power BI project (`dashboard/Revlytics.pbip`, TMDL and PBIR), the validation outputs, data-quality tests and a prioritisation experiment. All 38 comparable dashboard KPIs match across pandas, PostgreSQL and DAX. PostgreSQL and DAX were both freshly executed in November 2026. The Olist data and the data-embedding `.pbix` are not committed.

> **Meesho Business Management evidence:** [Verified KPI definitions, reproducible findings, decision recommendations and limitations](docs/RECRUITER_VERIFICATION.md). The submitted-resume claims (96,478 orders, 3.00% repeat purchasing, 12,607 at-risk buyers, 33.7% of revenue from high-value orders, 32.4% negative reviews from late deliveries) have been independently rechecked against the project's source. That includes the fresh three-engine reconciliation. No realized business uplift is claimed.

## Portfolio release (verification proof)

**Live web dashboard:** [revlytics-one.vercel.app](https://revlytics-one.vercel.app). It offers filterable executive, retention, product and delivery views, the order-risk experiment, and the 38-KPI lineage table. It is computed in the browser from aggregates that `web/scripts/build_data.py` checks against the reconciled KPIs before every build, and `web/tests/smoke.mjs` verifies it in a real browser. It is a web edition of the analysis, not a hosted Power BI report: the native report is `dashboard/Revlytics.pbip`.

| What | Evidence |
|---|---|
| 38 dashboard KPIs computed by three separately written engines (pandas, PostgreSQL, DAX): 0 mismatches | [KPI reconciliation](docs/validation/kpi_reconciliation.md) · [Architecture](docs/portfolio/ARCHITECTURE.md) |
| DAX freshly executed: the committed model was refreshed in Power BI Desktop's local engine (96,478 fact rows). The export was byte-identical to the committed one | [`refresh_and_export_dax.ps1`](scripts/powerbi/refresh_and_export_dax.ps1) |
| Grain, join fan-out, duplicate-review, missing-data and referential-integrity tests, recomputed from raw tables | [`tests/test_data_quality.py`](tests/test_data_quality.py) |
| KPI traceability from a dashboard number to raw rows, down to a single order | [`src/trace_kpi.py`](src/trace_kpi.py) |
| Leakage-safe daily late-delivery ranking over 212 days: the model beat oldest-first (+0.28 precision@10) but tied a closest-promise rule, so the rule is recommended | [Experiment](docs/validation/order_risk_experiment.md) |
| Live, filterable web dashboard whose full-scope figures equal the reconciled KPIs (smoke-tested in a browser) | [revlytics-one.vercel.app](https://revlytics-one.vercel.app) · [`web/`](web/) |
| Walkthrough, reproduction steps and interview preparation | [Demo](docs/portfolio/DEMO.md) · [Interview defense](docs/portfolio/INTERVIEW_DEFENSE.md) · [Resume evidence](docs/portfolio/RESUME_EVIDENCE.md) |

**Attribution.** Revlytics is designed and owned by its author (DevPS326). The November 2026 verification work was carried out with an AI coding assistant (Claude Code) under the author's direction and review: the fresh PostgreSQL and DAX reconciliation, tests, KPI traceability and the prioritisation experiment. Each claim above is tied to a script and a recorded run.

## Executive overview

![Executive overview — marketplace revenue, order trends, category concentration and business priorities](dashboard/screenshots/01_executive_overview.png)

## The business question

Where should a marketplace focus its next improvement effort: customer retention, high-value orders, category selection or delivery reliability?

Revlytics brings these questions into one four-page business review. It examines the scale of each issue, identifies customer and operational segments worth investigating, and turns the findings into testable recommendations.

## Three findings that shape the priorities

| Finding | Evidence shown in the dashboard | Proposed decision |
|---|---|---|
| Revenue is concentrated in a small share of orders | Orders above approximately R$348 represent **7.9% of orders and 33.7% of revenue** | Pilot proactive tracking and exception handling for high-value orders; measure the cost of service against results |
| Repeat purchasing is limited within the observation window | **3.00%** of customers placed at least two orders; **2.16%** ordered again on a later day | Test follow-up journeys for high-value first-time buyers and win-back offers for lapsed customers |
| Late deliveries are disproportionately associated with poor reviews | **6.8%** late-delivery rate; late orders account for **32.4% of 1–2-star reviews** | Investigate regional and peak-period delay hotspots, then test targeted delivery improvements |

These are observational findings. They do not establish that a proposed intervention caused, or will cause, a revenue or review-score improvement.

## Explore the dashboard

### 1. Executive overview

The opening page combines revenue, orders, customers, average order value, growth, geographic mix and concentration. It gives a decision-maker a short list of areas to investigate next.

### 2. Customer & retention

![Customer and retention — repeat behavior, RFM segmentation, customer value and cohort heatmap](dashboard/screenshots/02_customer_retention.png)

- Separates customers with multiple orders from customers who returned on a later day.
- Compares RFM segment shares of customers and revenue.
- Shows monthly cohorts and customer-value concentration.
- Identifies **12,607 high-value at-risk buyers**, with approximately **R$4.9M in historical revenue**, who had not ordered in at least 180 days at the analysis snapshot.

Historical revenue describes the segment's past value; it is not an amount guaranteed to be recovered.

### 3. Product & revenue intelligence

![Product and revenue intelligence — category Pareto, order value, high-value orders and category performance](dashboard/screenshots/03_product_revenue.png)

- **17 of 73 categories** reach 80% of categorized revenue.
- The top 10 categories contribute **62.4%** of revenue.
- Category comparisons combine order volume, average order value, review scores and late-delivery rates.
- High-value orders are shown separately to support service-priority decisions.

### 4. Operations & customer experience

![Operations and customer experience — delivery promises, review scores, regional delays and monthly patterns](dashboard/screenshots/04_operations_experience.png)

- Compares late and on-time orders within delivery-duration bands.
- Tracks monthly late-delivery rates alongside average review scores.
- Shows regional differences: the Northeast has a **12.7%** late rate versus **6.1%** in the Southeast.
- **62.4% of reviewed late orders** received 1–2 stars, compared with **9.3% of reviewed on-time orders**.

## KPI reference

| KPI | Reported value | Reading the metric |
|---|---:|---|
| Revenue analyzed | R$15,419,773.75 | Project revenue measure for the delivered-order scope; not marketplace profit or platform commission revenue |
| Delivered orders | 96,478 | Order-level scope of the analysis |
| Unique customers | 93,358 | Distinct customer identities across the delivered orders |
| Average order value | R$159.83 | Revenue analyzed divided by delivered orders |
| Repeat-customer rate | 3.00% | Customers with at least two orders divided by unique customers; same-day orders are included |
| Later-day repeat-customer rate | 2.16% | Customers who ordered on more than one calendar day divided by unique customers |
| High-value order threshold | Approximately R$348 | Display-rounded threshold; the project handover reports R$347.88 |
| High-value share of revenue | 33.7% | Revenue from orders above the high-value threshold divided by total analyzed revenue |
| Late-delivery rate | 6.8% | Deliveries after the estimated delivery date; missing delivery dates are excluded from timing classification |
| Late share of negative reviews | 32.4% | Late orders with 1–2-star reviews as a share of all 1–2-star reviews |
| Average review score | 4.16 / 5 | Based on available reviews; missing reviews are not imputed |

The customer dashboard displays corrected Month-1 retention of **0.48%** and Month-3 retention of **0.25%**. Both are customer-weighted over eligible cohorts, as defined in [the KPI dictionary](docs/kpi_dictionary.md), and both reconcile across all three engines. The older 5.45% Month-1 figure averaged cohort percentages, which let a one-customer cohort inflate it. It is withdrawn.

## From findings to experiments

| Priority | Proposed test | Primary measure | Guardrail |
|---|---|---|---|
| 1 — Delivery reliability | Target delay hotspots by region and peak period; calibrate delivery promises and capacity | Late-delivery rate | Shipping cost, delivery time and conversion |
| 2 — Second purchase | Test Day-7/Day-30 follow-up journeys for high-value first-time buyers | Incremental later-day repeat rate against a control group | Discount cost, unsubscribes and contribution margin |
| 3 — High-value service | Pilot proactive tracking and faster exception handling | Delivery reliability and review outcomes for high-value orders | Incremental service cost |
| 4 — Win-back | Test outreach to high-value customers inactive for 180+ days | Incremental reactivation against a control group | Incentive cost and margin |

These are proposed experiments, not completed business interventions. No realized revenue uplift is claimed.

Scenario callouts in the screenshots are explicitly modeled. For example, approximately R$0.46M from doubling the repeat rate is a hypothetical estimate over 23 months, not annual recurring revenue or achieved impact. The R$0.52M high-value revenue sensitivity is likewise a what-if calculation.

## Analytical workflow

1. Integrate nine Olist CSV datasets with Python and pandas (`src/data_pipeline.py`).
2. Build an order-grain analytical table and a star schema for reporting (`src/build_star_schema.py`).
3. Analyze cohorts, customer RFM segments, category Pareto concentration and fulfillment patterns (`notebooks/`, `insights.md`).
4. Implement Power BI measures in DAX (`dashboard/Revlytics.SemanticModel`) and compare outputs with pandas.
5. Present findings across four dashboard pages and prioritize experiments.
6. Rebuild the star schema independently in PostgreSQL (`sql/`, `src/warehouse.py`) and reconcile SQL, pandas and DAX (`src/validate_kpis.py --sql`). All 38 comparable KPIs match.

Reported data-quality corrections include deterministic review selection, preserving missing delivery dates and reviews, and fixing frequency scoring that had incorrectly classified one-time buyers as loyal customers.

## Available files and validation status

| Artifact or check | Status in this publication |
|---|---|
| Four dashboard screenshots | Included under `dashboard/screenshots/` |
| Python pipeline, SQL warehouse, notebooks | Included (`src/`, `sql/`, `notebooks/`) |
| Power BI source project (PBIP: TMDL model and PBIR report) | Included under `dashboard/`. The `.pbix` embeds the derived data and is not committed |
| Three-way reconciliation (pandas, PostgreSQL, DAX) | 38 of 38 KPIs match. PostgreSQL and DAX were freshly executed in November 2026 ([report](docs/validation/kpi_reconciliation.md)) |
| Data-quality tests and KPI traceability | Included (`tests/`, `src/trace_kpi.py`) |
| Order-risk prioritisation experiment | Included ([results](docs/validation/order_risk_experiment.md)) |
| Olist source data and processed outputs | Not committed. Download the dataset and regenerate the outputs ([steps](docs/portfolio/DEMO.md#reproduce)) |

The screenshots are static previews. To use interactive filtering, refresh `dashboard/Revlytics.pbip` in Power BI Desktop after running the pipeline.

## Scope and limitations

- This is an independent portfolio analysis of a historical public dataset, not a live deployment at Olist or Meesho.
- The delivered-order scope does not describe the complete cancellation, return or acquisition funnel.
- Repeat behavior is limited to observable purchases in this dataset; it does not capture every purchase a customer made elsewhere.
- Later cohorts have shorter follow-up periods, so retention comparisons require consistent eligibility rules.
- Same-day additional orders are not treated as evidence of a later-day return.
- Delivery and review relationships are associations, not causal estimates. Missing reviews and dates need explicit denominator handling.
- Costs and margins are not established here. Revenue concentration alone cannot demonstrate profitability or ROI.

## Data attribution

Source: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

Dataset attribution and license reference supplied with the project: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The source dataset is not redistributed in this package.

Project author: [Dev Pratap Singh](https://github.com/DevPS326).

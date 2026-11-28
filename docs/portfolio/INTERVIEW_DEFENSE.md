# Revlytics interview defense

Short answers to the questions this project invites, each tied to a file or a recorded run. Numbers come from `docs/validation/` and are reproducible with the commands in [DEMO.md](DEMO.md).

## The 60-second version

Revlytics is a four-page Power BI business review of 96,478 delivered orders from the public Olist marketplace dataset (September 2016 to August 2018). The interesting part is not the charts but how much I can trust the numbers on them. Every dashboard KPI is computed by three separately written implementations: a pandas pipeline, a PostgreSQL warehouse that rebuilds the star schema from the raw CSVs in SQL, and the DAX measures in the Power BI model. All 38 comparable KPIs agree. The DAX side was freshly executed by refreshing the committed model in Power BI Desktop's own engine, not read from a saved export. On top of that I ran a leakage-safe prioritisation experiment. It showed that my logistic-regression risk model was no better than a one-line "closest promise date first" rule, so I recommend the rule.

## Data and grain

**What is one row of `fact_orders`?** One delivered order. Items and payments are aggregated to the order before any join. `tests/test_data_quality.py` proves both that the data contains multi-item and multi-payment orders and that a naive orders × items × payments join would inflate revenue by more than 1%.

**Why `customer_unique_id`?** In Olist, `customer_id` is issued per order, so counting it would make every buyer look new and erase repeat purchasing. The test `test_customer_identity_uses_unique_id_not_per_order_id` pins this.

**Orders with several reviews?** The latest review wins: creation date, then answer timestamp, then `review_id` as a tiebreaker. The rule is deterministic, so all three engines pick the same review. Orders without a review stay `NULL` and are excluded from averages, never imputed.

**Missing delivery dates?** They are kept and excluded from on-time/late classification. The late rate's denominator is orders with a delivery date.

## Metric definitions people push back on

**Two repeat rates (3.00% and 2.16%)?** 3.00% counts customers with two or more orders, including two orders on the same day. 2.16% counts only customers who came back on a later calendar day, which is closer to retention. I show both so nobody mistakes a split basket for loyalty.

**Month-1 retention of 0.48% looks tiny.** It is customer-weighted across eligible monthly cohorts, and Olist buyers rarely return within the window. An earlier 5.45% figure averaged the cohort percentages. That let a one-customer cohort (December 2016, 100%) inflate the result, so the figure was withdrawn. The definition is in `docs/kpi_dictionary.md`, and the withdrawn claims are listed in `docs/validation_report.md`.

**Another correction worth telling.** The first RFM version scored frequency by row order, so 99% of its "Loyal" segment were one-time buyers. The fix scores frequency by the actual order count. Its consequence is the real finding: high-value one-time buyers are 23% of customers and 55% of revenue (`insights.md`).

**Why Q3 + 1.5 × IQR for "high value"?** It is a transparent statistical fence (R$347.88), not a business rule. It flags 7.86% of orders that carry 33.69% of revenue. With margin data I would replace it with a cost-to-serve threshold.

## Why three engines

**Isn't one well-tested pipeline enough?** Each engine catches a different class of bug. The SQL path re-implements grain, review deduplication, customer identity and the threshold from raw tables, so a transformation bug in pandas becomes a mismatch. The DAX path checks measure logic: filter context, denominators and time intelligence. Its blind spot is that DAX reads the pandas star schema, so DAX alone does not validate the upstream cleaning. SQL covers that.

**How do you know the DAX values were not just copied from pandas?** `scripts/powerbi/refresh_and_export_dax.ps1` opens the committed `dashboard/Revlytics.pbip` in Power BI Desktop 2.153 and waits for Desktop's local Analysis Services engine. It runs a full TMSL refresh from the CSVs, checks `COUNTROWS(fact_orders) = 96,478`, and evaluates `kpi_checks.dax` over ADOMD. The fresh export was byte-identical to the previously committed `kpis_dax.csv`. Limitation: it ran on one Windows machine with one Desktop version.

**What happens on a mismatch?** `src/validate_kpis.py --sql` marks the KPI ❌ in `kpi_reconciliation.md` and exits 1.

## The experiment

**What did you test?** I asked which open orders a support team should check each day to catch late deliveries early. On each of 212 decision days (January to July 2018), I ranked the open orders that had been bought and not yet delivered, and whose promised date had not passed. I compared three rankings: a logistic-regression risk model, oldest-open-first, and closest-promise-first. The metric is precision@K: of the K orders flagged, how many arrived late.

**Result.**

| Ranking | Precision@10 |
|---|---:|
| Risk model | 0.806 |
| Closest promise first | 0.815 |
| Oldest open first | 0.525 |

Model minus oldest-first: +0.281 (95% paired bootstrap CI +0.254 to +0.307). Model minus closest-promise: −0.009 (CI −0.028 to +0.012), which is no measurable difference. I recommend the simple rule, because the model adds complexity without adding precision.

**How did you prevent leakage?**
- Features use only information timestamped before the decision day.
- Seller, category and state late rates count deliveries strictly before that day.
- The model is trained once, on deliveries before 2018-01-01.
- Every strategy ranks the identical open-order population.

**Failure story.** The first version scored precision@10 = 1.0 for every strategy. That was too good to be true. Orders already past their promised date on day d have a known outcome: they are late by definition. They were sitting in the candidate set. Excluding them dropped precision to realistic levels and is now listed as a leakage control.

**Why is the late rate 16% in the experiment but 6.8% overall?** On any given day the open orders over-represent slow deliveries, because a slow order stays open across many days. This is length-biased sampling, which is also why oldest-first beats random.

## Limits I state up front

- These are observational associations. No intervention was run, and no revenue uplift is claimed. The R$0.46M repeat-rate scenario is a hypothetical what-if.
- There is no cost or margin data, so the findings say nothing about profitability.
- This is a historical public dataset. It is not live, not deployed to Power BI Service and not tied to any employer.
- The Olist data (CC BY-NC-SA 4.0) is downloaded locally and never committed.

## What I would do next

- Run the validation and tests in CI against a pinned dataset checksum.
- Move the SQL path to dbt models with tests.
- Deploy to Power BI Service with incremental refresh and row-level security.
- Pair the closest-promise rule with an actual intervention test.

# Revlytics — Business Insights Report

> **Scope:** 96,478 delivered orders · 93,358 customers · R$15.42M revenue · Olist marketplace, Sep 2016 – Aug 2018
> **Dashboard:** [`dashboard/`](dashboard/) · **KPI definitions:** [`docs/kpi_dictionary.md`](docs/kpi_dictionary.md) ·
> **Reconciliation:** [`docs/validation/kpi_reconciliation.md`](docs/validation/kpi_reconciliation.md)

## How to read this report

Every statement carries one of three labels:

| Label | Meaning |
|---|---|
| **Measured** | Computed from the data, reproducible (`python src/validate_kpis.py`), and reconciled between pandas and DAX (PostgreSQL implements the same checks) |
| **Interpretation** | A likely explanation of a measured pattern. The dataset cannot prove it. |
| **Scenario** | A modeled what-if with a stated assumption ([`docs/validation/scenario_estimates.md`](docs/validation/scenario_estimates.md)). **Not an observed result.** |

---

## Executive summary

**Measured.** The marketplace more than doubled revenue year over year: revenue grew 143% (Jan–Aug 2018 vs Jan–Aug
2017), and order volume grew 140%. That growth rests on three weak points:

1. **Concentration.** 7.9% of orders (those above R$348) carry 33.7% of revenue, and the top 10% of customers carry
   38.3%.
2. **No retention.** 97% of customers bought once. Only 0.48% order again in the month after their first purchase,
   and repeat orders are 2.95% of revenue.
3. **Broken delivery promises.** 6.8% of orders arrive after the promised date, and those late orders account for 32.4%
   of all 1–2 star reviews. Lateness clusters in the Northeast and in demand peaks.

**What to do (prioritised below):**
1. Fix delivery promises where they break.
2. Win a second order from high-value first-time buyers.
3. Protect high-value orders, which today are served worse than average.

---

## Insight 1 — Growth came from order volume, not bigger baskets

**Measured**
- Revenue: R$3.47M (Jan–Aug 2017) → R$8.45M (Jan–Aug 2018), **+143%**. Orders: 21,998 → 52,783, **+140%**.
- Average order value held between R$146 and R$170 in every month from Jan 2017 to Aug 2018
  (R$157.87 in Jan–Aug 2017 vs R$160.12 in Jan–Aug 2018).
- The largest month-over-month jump was November 2017 (+53.6%, Black Friday), followed by a 26.9% drop in December.

**Interpretation.** Growth was driven by acquiring new buyers, not by spending more per order. That makes the
retention gap (Insight 3) the main constraint on sustainable growth.

---

## Insight 2 — One-third of revenue rides on 7.9% of orders, and those orders are served worse

**Measured**
- Orders above **R$347.88** (Q3 + 1.5 × IQR) are **7,579 orders (7.9%)** but carry **R$5.19M (33.7%) of revenue**.
  Order revenue is heavily right-skewed (skewness 9.4; median R$105 vs mean R$160).
- The top 10% of customers by lifetime revenue generate **38.3%** of revenue. 17 of 73 categories generate 80%.
  Watches & Gifts, Health & Beauty and Computer Accessories lead high-value revenue.
- High-value orders have a worse experience than other orders:

  | | High-value orders | Other orders |
  |---|---:|---:|
  | Late rate | 8.1% | 6.7% |
  | Average delivery time | 14.3 days | 12.4 days |
  | 1–2★ review rate | 17.1% | 12.4% |

**Interpretation.** The orders that matter most take longer to deliver and show no sign of priority treatment.
Product size and weight, which this analysis does not examine, may explain part of the gap.

**Scenario (sensitivity, not a forecast).** Each 10% of high-value revenue lost ≈ **R$0.52M** over the period.

---

## Insight 3 — Customers do not come back

**Measured**
- **97.0%** of customers bought once. **3.00%** placed two or more orders.
- **29.6%** of those second orders were placed the same day as the first (split baskets). Only **2.16%** of customers
  ordered on two different days.
- Customer-weighted cohort retention is **0.48%** in month 1, **0.25%** in month 3 and **0.17%** in month 12. It is
  flat and near zero for every cohort from Jan 2017 to Jul 2018.
- Repeat orders produce **2.95%** of revenue. Of the second orders that do happen, 83% come within 180 days.

**Interpretation.** Nothing in the data suggests a post-purchase re-engagement mechanism: the customer lifecycle ends
at delivery. The data does not record marketing activity, so this cannot be confirmed.

**Scenario (modeled).** If the repeat rate doubled from 3.0% to 6.0%, and the new repeaters behaved like today's
(R$163 of additional revenue each), revenue would rise by **≈ R$0.46M over a 23-month period (+3%)**.

> *Correction:* earlier versions reported a 3.4% repeat rate and **5.45%** Month-1 retention. The 5.45% was an
> unweighted mean of cohort percentages, inflated by a one-customer cohort (Dec 2016) with 100% retention.
> See [`docs/validation_report.md`](docs/validation_report.md).

---

## Insight 4 — The most valuable customers are one-time buyers going dormant

**Measured** — RFM v2 segmentation, as of 30 Aug 2018; *active* = ordered in the last 180 days:

| Segment | Customers | % of customers | % of revenue |
|---|---:|---:|---:|
| Champions (2+ orders, active) | 1,230 | 1.3% | 2.6% |
| At-Risk Repeaters (2+ orders, inactive) | 1,571 | 1.7% | 3.0% |
| High-Value New (1 order, top-25% spend, active) | 8,960 | 9.6% | 23.0% |
| **High-Value At Risk** (1 order, top-25% spend, inactive) | **12,607** | **13.5%** | **31.7%** |
| Standard New | 27,787 | 29.8% | 16.2% |
| Hibernating | 41,203 | 44.1% | 23.6% |

High-value one-time buyers are **23% of customers and 55% of revenue**. The 12,607 High-Value At Risk buyers
represent R$4.9M of lifetime revenue (average R$388) and have not ordered for 180+ days.

**Scenario (modeled).** Winning back 5% of High-Value At Risk buyers (630 customers) with one more order each would
add **≈ R$0.10M–0.24M**. The low end prices that order at the observed repeat-order value, the high end at their own
first-order value.

> *Correction:* RFM v1 scored frequency by row order, so 99% of its "Loyal" segment were one-time buyers.
> v2 scores frequency on real order counts.

---

## Insight 5 — Broken promises, not slow deliveries, drive bad reviews

**Measured**
- **6.8%** of delivered orders arrive after the promised date. Late orders average **2.27★** vs **4.29★** for
  on-time orders, and **62.4%** of late orders get 1–2 stars vs **9.3%** of on-time orders.
- Late orders are 6.8% of orders but **32.4% of all 1–2★ reviews**.
- Within every delivery-time band, late orders score **0.5–1.8 points lower** than on-time orders of the same speed:

  | Delivery time | On time | Late | Gap |
  |---|---:|---:|---:|
  | 0–7 days | 4.42 | 3.95 | 0.47 |
  | 8–14 days | 4.32 | 3.35 | 0.97 |
  | 15–21 days | 4.17 | 2.91 | 1.26 |
  | 22–30 days | 3.95 | 2.59 | 1.36 |
  | 31+ days | 3.66 | 1.86 | 1.80 |

- Estimates are already cautious on average: **24.4 days promised vs 12.6 days actual**, and 79% of orders arrive a
  week or more early. Delivery time and review score correlate at r = −0.33.

**Interpretation.** Satisfaction tracks the gap between promise and reality more than raw speed. Padding every
estimate would not help much, because estimates are already about 12 days longer than actual delivery on average.
The problem is concentrated (Insight 6).

**Scenario (upper bound, modeled).** If late orders were reviewed like on-time orders, 1–2★ reviews would fall by
**at most ~28%** (≈3,400 reviews) and the average score would rise from 4.16 to **4.29**. This assumes lateness is
the only difference between the two groups, which overstates the effect.

---

## Insight 6 — Late deliveries cluster by region and season

**Measured**

| Region | Orders | Late rate | Avg delivery days | Freight % of revenue | Avg review |
|---|---:|---:|---:|---:|---:|
| Northeast | 9,044 | **12.7%** | 20.0 | 17.9% | 3.97 |
| North | 1,796 | 8.6% | 22.6 | 18.5% | 4.03 |
| Central-West | 5,624 | 6.5% | 15.0 | 15.0% | 4.13 |
| Southeast | 66,200 | 6.1% | 10.8 | 13.2% | 4.18 |
| South | 13,814 | 5.9% | 14.0 | 15.0% | 4.19 |

- The worst states are Alagoas (21.4% late), Maranhão (17.4%) and Sergipe (15.2%).
- By month, the late rate peaked at **12.4% in Nov 2017**, **14.1% in Feb 2018** and **19.0% in Mar 2018**, against
  1–8% in every other month. The average review fell to 3.81–3.99 in exactly those months.
- Revenue is geographically concentrated: São Paulo state is 37.4% of revenue and 42.0% of orders, and the Southeast
  region is 64.6% of revenue.

**Interpretation.** November coincides with Black Friday volume (7,289 orders, the highest month to that point).
The cause of the Feb–Mar 2018 spike cannot be identified from this data.

> *Correction:* earlier versions stated São Paulo was 42% of revenue (that figure is its share of orders). They also
> sized a northeastern fulfilment hub at R$0.5M–1M; nothing in the data supports that estimate.

---

## Insight 7 — Smaller patterns (context, not priorities)

**Measured**
- **Payments.** Credit cards pay for 75.5% of orders, at an average of 3.5 installments. Orders paid in 6+ installments
  have 2.5× the AOV of single-payment orders (R$304 vs R$120) and slightly lower reviews (4.09 vs 4.19). Boleto and
  credit-card orders have the same average review (4.16).
- **Weekends.** Weekend order volume is 25% below the weekday average, with the same basket size.
- **Seasonality.** Sep–Nov looks weak in raw totals only because the data contains one Spring (2017) but two Winters.
  In 2017 alone, Spring had the most orders of any season (15,917).

> *Correction:* earlier versions claimed R$1.2M+ from weekend and Spring demand gaps. The Spring gap is a
> data-coverage artifact, and the data cannot show whether weekend demand is suppressed. Both claims are withdrawn.

---

## Recommendations (prioritised)

| # | Action | Evidence (measured) | Scenario estimate (modeled, not observed) | How to prove it |
|---|---|---|---|---|
| **1** | **Fix delivery promises where they break.** Calibrate estimates by region and season; add carrier capacity before Black Friday; watch late rate weekly in the Northeast. | 32.4% of 1–2★ reviews come from 6.8% of orders. Northeast late rate is 2× the Southeast. Peaks of 12–19% late. | 1–2★ reviews −28% at most; average review 4.16 → 4.29 (upper bound) | Pilot calibrated estimates in the Northeast; compare late rate and 1–2★ share against other regions |
| **2** | **Win a second order from high-value first-time buyers.** Day-7 / day-30 post-purchase journeys for High-Value New (8,960) customers. | 97% one-time buyers; Month-1 retention 0.48%; high-value one-timers = 55% of revenue | Doubling the repeat rate ≈ +R$0.46M over 23 months | Randomised holdout: repeat rate and revenue per customer, treated vs control |
| **3** | **Win back High-Value At Risk buyers** with category-specific offers. | 12,607 customers, R$4.9M lifetime revenue, 180+ days inactive | 5% reactivation ≈ +R$0.10M–0.24M | A/B test with a no-offer control group; net of discount cost |
| **4** | **Protect high-value orders** (> R$348): priority handling, proactive tracking, carrier choice. | 33.7% of revenue; late 8.1% vs 6.7%; 1–2★ 17.1% vs 12.4% | Sensitivity: each 10% of this revenue ≈ R$0.52M | Track late rate and 1–2★ rate of high-value orders before vs after |
| 5 | **Investigate before investing:** northeastern fulfilment capacity, weekend seller response times. | Northeast freight 17.9% of revenue; weekend volume −25% | Not sized; the data cannot support an estimate | Seller-level lead-time data; controlled weekend SLA pilot |

Scenario estimates overlap and are **not additive**. All revenue figures cover the 23-month dataset, not a year.

---

## SQL → business question mapping

| # | Query ([`sql/04_analysis_queries.sql`](sql/04_analysis_queries.sql)) | Business question | Decision it informs |
|---|---|---|---|
| 1 | Monthly revenue trend (LAG MoM growth) | Is the business growing? | Budget, capacity planning |
| 2 | Customer Pareto + revenue by value decile | Do few customers drive most revenue? | VIP / account programmes |
| 3 | Category contribution + cumulative share | Which categories drive the business? | Seller recruitment, assortment |
| 4 | Repeat customer analysis | How many customers repeat, and are they worth more? | Retention programme ROI |
| 5 | Monthly AOV with rolling 3-month average | Is basket size growing? | Pricing, upsell |
| 6 | Delivery time bands vs reviews | Does delivery speed affect ratings? | Logistics SLAs |
| 7 | State revenue, delivery and reviews | Where are the valuable and underserved geographies? | Regional operations |
| 8 | Cohort retention (+ customer-weighted M1) | Do customers come back? | Lifecycle marketing |
| 9 | Payment methods | Which methods drive AOV and satisfaction? | Checkout, installments |
| 10 | Categories to 80% of revenue | How concentrated is the assortment? | Category management |
| 11 | Late vs on-time within delivery bands | Promise or speed? | Estimate calibration |
| 12 | Order value bands | How dependent is revenue on large orders? | High-value order handling |
| 13 | RFM v2 segments | Who is valuable, who is lapsing? | CRM targeting |
| 14 | Late delivery by region | Where are promises broken? | Carrier / hub decisions |

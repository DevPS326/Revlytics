# Validation Report

What was checked before the dashboard was built, what was wrong, and what changed. Every corrected figure below is
reproducible with `python src/validate_kpis.py`.

## 1. Reconciliation of dashboard KPIs

| Engine | Implementation | Status |
|---|---|---|
| pandas | `src/validate_kpis.py` on `data/powerbi/` | 40 KPIs computed |
| DAX (Power BI) | 57 measures, exported from the open model with `scripts/powerbi/export_dax_kpis.ps1` | **38 / 38 shared KPIs match pandas**, checked both on the live PBIP model and on the saved `powerbi.pbix` |
| PostgreSQL | `sql/03_analytics_model.sql` + `sql/05_kpi_checks.sql` | Written against the same definitions and desk-checked, **not yet executed** (the local server needs credentials). Run `python src/warehouse.py`, then `python src/validate_kpis.py --sql`, to add the third column |

Tolerances: counts exact; currency ±R$0.005; rates ±0.0005 percentage points. Result table:
[`validation/kpi_reconciliation.md`](validation/kpi_reconciliation.md).

The reconciliation caught one DAX defect during the build. `fact_orders[is_late] = 0` is also true for BLANK, so the
8 orders with no delivery date were counted as on time (on-time rate 93.2275% instead of 93.2269%: invisible at one
decimal, caught by the tolerance check). All flag filters now use strict equality (`==`).

## 2. Corrections to previously published figures

| Claim (README / insights, before) | Previously | Validated | Cause |
|---|---|---|---|
| Repeat purchase rate | 3.4% | **3.00%** (2,801 of 93,358) | Not reproducible from the data |
| One-time customers | 90,194 (96.6%) | **90,557 (97.0%)** | Same |
| Month-1 cohort retention | 5.45% | **0.48%** (customer-weighted) | Unweighted mean of cohort rates, inflated by a 1-customer cohort at 100% |
| RFM segments | High Value 15,248 · Loyal 11,272 · At Risk 33,209 · Low Value 33,629 | 6 segments, see [`kpi_dictionary.md`](kpi_dictionary.md) | F-score assigned by row order: 99% of "Loyal" had one order |
| Review by delivery band (≤7 / 8–14 / 15–21 / 22–30 / >30 days) | 4.49 / 4.30 / 3.82 / 3.10 / 2.39 | **4.42 / 4.31 / 4.13 / 3.60 / 2.25** | Not reproducible from the data |
| Review "collapse", fastest vs slowest band | 44% (README) and 47% (insights) | **49%** | Inconsistent statements |
| São Paulo share of revenue | 42% | **37.4%** (42.0% is its share of *orders*) | Order share reported as revenue share |
| High-value orders | 7,623 | **7,579** (7.9% of orders, 33.7% of revenue — unchanged) | Count not reproducible |
| Top 10 categories' share of high-value revenue | > 60% | **59.2%** | Rounded up |
| Weekend vs weekday orders | Sat −18%, Sun −28%, weekend −23% | **Sat −29.0%, Sun −21.7%, weekend −25.3%** | Days swapped |
| Credit card share / average installments | 74% / 3.7 | **75.5% / 3.5** | Not reproducible |
| 6+ installment orders vs single payment | AOV 2.3×, review −0.08 | **AOV 2.5×, review −0.10** | Not reproducible |
| Boleto vs credit card review | 4.22 vs 4.14 | **4.16 vs 4.16** (no difference) | Not reproducible |
| Delivery time vs review correlation (EDA notebook) | r = −0.35 | **r = −0.33** | Misaligned arrays in `pearsonr` |
| Revenue share of IQR outliers (EDA notebook) | ~25% | **33.7%** | Inconsistent with the README |
| Late delivery rate (build guide) | ~7–8% | **6.8%** (calendar-date definition; timestamps give 8.1%) | Definition was never fixed |

Confirmed unchanged: R$15,419,773.75 revenue · 96,478 orders · 93,358 customers · AOV R$159.83 · median delivery
10.2 days · average review 4.16 · skewness 9.37 · high-value threshold R$347.88 · 5.2% of orders over 29 days.

## 3. Pipeline and code fixes

| Area | Problem | Fix |
|---|---|---|
| `data_pipeline.py` | 646 missing reviews imputed with the median (5★) | Kept as NULL; excluded from review averages |
| `data_pipeline.py` | 8 missing delivery dates imputed with the median | Kept as NULL; excluded from delivery KPIs |
| `data_pipeline.py` | Review de-duplication not deterministic (31 orders with tied reviews of different scores) | Tie-break by answer timestamp, then `review_id` |
| `data_pipeline.py` | "Dominant payment type" took the first row | Method with the largest payment value (1,083 orders changed) |
| `data_pipeline.py` | 2 categories missing from the translation table | Mapped explicitly |
| Notebooks | Every markdown cell stored as a code cell starting `[markdown]`, so the notebooks failed on cell 1 with `NameError`; no saved outputs | Rebuilt as real markdown and code cells that call `src/`; executed with outputs |
| Notebook 03 | Exported an unused `orders_time_features.csv` | Removed; time attributes live in `dim_date` |
| SQL | One wide table, no loader, never run end to end | 5 numbered scripts: raw load of all 9 tables → star schema → analysis → KPI checks |
| DAX | Flag filters counted BLANK as 0 | Strict equality (`==`) |

## 4. Claims withdrawn — do not reuse

These appeared in earlier versions of the README or insights and are **not supported** by the data:

| Claim | Why it is withdrawn |
|---|---|
| "R$2.5M–R$4M of identified, recoverable annual revenue (16–26% topline lift)" | Sum of overlapping scenario guesses, including withdrawn ones. It counts "protected" revenue as a gain, and computes the percentage on a 23-month base while calling it annual. |
| "+R$500K/yr from lifting repeat rate 3.4% → 7%" | Wrong baseline, not annual. Replaced by scenario S1: doubling 3.0% → 6.0% ≈ +R$0.46M over 23 months, labelled as modeled. |
| "Pad estimates by 2–3 days → −35–40% negative reviews, +0.15 review score" | No evidence for the effect size. Estimates are already about 12 days longer than actual delivery on average. The upper bound, if *no* order were late, is −28% and +0.13. |
| "+R$1.2M from weekend SLAs and Spring promotions" | The Spring "trough" is a data-coverage artifact, and nothing shows weekend demand is suppressed. |
| "+R$0.5M–1M from a northeastern fulfilment hub" | No demand or cost data supports an estimate. |
| "+R$200K–400K from At Risk win-back" | Based on the invalid v1 segment. Replaced by scenario S2: R$0.10M–0.24M, modeled. |
| "~R$5M revenue protected by tiered fulfilment" | Protection of existing revenue is not new revenue; no effect size is observed. |
| "Equivalent to acquiring 3,250 new customers", "acquire ~29 customers to match one retained 3× customer", "CAC is the dominant cost line", "every 1% of repeat uplift adds ~R$140K at zero CAC" | No cost or acquisition data in the dataset; the arithmetic is not grounded. The measured sensitivity is ≈ R$152K per percentage point of repeat rate over 23 months, before any campaign cost. |
| "Globally, e-commerce weekend conversion is higher" | External claim, not sourced or tested. |
| "13 DAX measures, conditional formatting, cross-page slicer sync" (old README) | Described a dashboard that did not exist yet. |

## 5. Limitations

- **One category per order.** Each order is attributed to the category of its first line item. 10.0% of orders have
  more than one item, but only 0.75% span more than one category.
- **Reviews.** One review per order, the latest. 646 delivered orders (0.7%) have none.
- **Snapshot segmentation.** RFM segments are as of 30 Aug 2018, the day after the last order, and do not change with
  report filters.
- **Coverage.** Sep–Dec 2016 contains only 267 orders, so trend visuals start in Jan 2017. Orders placed in Sep–Oct
  2018 that were not yet delivered are outside the scope.
- **Correlation, not causation.** Delivery, region and review relationships are observational; the scenario
  estimates assume effects that would have to be proven by experiments.
- **Static commentary.** The findings panels on the dashboard describe the full period and do not change with
  filters. The KPI cards and charts do.

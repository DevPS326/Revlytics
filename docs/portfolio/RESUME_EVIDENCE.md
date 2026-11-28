# Revlytics resume evidence

Two bullets, each backed by a recorded run on the public Olist dataset. They are portfolio analyses of historical data, not results from a live business.

- **Built an e-commerce analytics pipeline and a four-page Power BI business review over 96,478 delivered orders (Python/pandas, PostgreSQL, DAX).** All 38 dashboard KPIs reconcile across three separately written engines with 0 mismatches, and the DAX values were freshly executed by refreshing the model in Power BI Desktop's local engine. Data-quality tests guard grain, join fan-out, duplicate reviews and missing data. [Reconciliation](../validation/kpi_reconciliation.md) · [Architecture](ARCHITECTURE.md) · [evidence](evidence/revlytics-release.json)
- **Benchmarked a leakage-safe late-delivery risk ranking over 212 decision days and recommended the simpler rule.** A logistic-regression model beat oldest-first triage by +0.28 precision@10 (95% CI +0.25 to +0.31). It did not beat a closest-promise-first rule (−0.01, CI −0.03 to +0.01). [Experiment](../validation/order_risk_experiment.md) · [evidence](evidence/revlytics-release.json)

Business findings you can quote (rounded as in the README):
- 7.9% of orders carry 33.7% of revenue.
- 3.0% of customers ordered twice or more (2.2% on a later day).
- Late deliveries are 6.8% of orders but 32.4% of 1–2-star reviews.

These are observational associations, and no realized uplift is claimed. See [RECRUITER_VERIFICATION.md](../RECRUITER_VERIFICATION.md).

Describe only what you can explain line by line. The November 2026 verification work (fresh PostgreSQL and DAX reconciliation, tests, traceability and the experiment) was AI-assisted (Claude Code) under the author's direction. See the README attribution.

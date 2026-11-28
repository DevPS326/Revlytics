"""
Revlytics — KPI validation and three-way reconciliation.

Computes every dashboard KPI from the Power BI star schema (pandas), then
optionally compares it with:
  --sql   the same KPIs computed by PostgreSQL (sql/05_kpi_checks.sql, run via psql)
  DAX     the Power BI measures, if docs/validation/kpis_dax.csv exists
          (exported from an open Power BI Desktop model by
           scripts/powerbi/export_dax_kpis.ps1)

Writes docs/validation/kpi_values.csv and docs/validation/kpi_reconciliation.md.

Usage:
  python src/validate_kpis.py            # pandas only (+ DAX file if present)
  python src/validate_kpis.py --sql      # also query PostgreSQL (see .env.example)
"""

import argparse
import csv
import io
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy import stats

from config import POWERBI_DIR, ROOT, VALIDATION_DIR
from warehouse import psql_command, load_env

# (kpi_id, label, unit) — unit drives formatting and comparison tolerance
KPI_META = [
    ("total_revenue", "Total revenue", "brl"),
    ("total_orders", "Delivered orders", "int"),
    ("unique_customers", "Unique customers", "int"),
    ("aov", "Average order value", "brl"),
    ("revenue_per_customer", "Revenue per customer", "brl"),
    ("repeat_customers", "Repeat customers (2+ orders)", "int"),
    ("repeat_customer_rate", "Repeat customer rate", "pct"),
    ("return_visit_repeat_rate", "Customers who ordered on 2+ different days", "pct"),
    ("repeat_order_revenue_share", "Revenue from 2nd+ orders", "pct"),
    ("m1_retention", "Month-1 cohort retention (customer-weighted)", "pct"),
    ("m3_retention", "Month-3 cohort retention (customer-weighted)", "pct"),
    ("high_value_threshold", "High-value order threshold (Q3 + 1.5 IQR)", "brl"),
    ("high_value_order_share", "High-value orders, share of orders", "pct"),
    ("high_value_revenue_share", "High-value orders, share of revenue", "pct"),
    ("top10pct_customer_revenue_share", "Top 10% customers, share of revenue", "pct"),
    ("top10_category_revenue_share", "Top 10 categories, share of revenue", "pct"),
    ("core_category_count", "Categories that make up 80% of revenue", "int"),
    ("sp_revenue_share", "Sao Paulo state, share of revenue", "pct"),
    ("avg_review_score", "Average review score", "dec"),
    ("negative_review_rate", "1-2 star review rate", "pct"),
    ("avg_delivery_days", "Average delivery days", "dec"),
    ("median_delivery_days", "Median delivery days", "dec"),
    ("on_time_rate", "On-time delivery rate", "pct"),
    ("late_rate", "Late delivery rate", "pct"),
    ("avg_review_on_time", "Average review, on-time orders", "dec"),
    ("avg_review_late", "Average review, late orders", "dec"),
    ("negative_review_rate_on_time", "1-2 star rate, on-time orders", "pct"),
    ("negative_review_rate_late", "1-2 star rate, late orders", "pct"),
    ("avg_promised_days", "Average promised delivery days", "dec"),
    ("freight_share", "Freight, share of revenue", "pct"),
    ("mom_revenue_growth_aug_2018", "MoM revenue growth, Aug 2018 vs Jul 2018", "pct"),
    ("yoy_revenue_growth_jan_aug", "Revenue growth, Jan-Aug 2018 vs Jan-Aug 2017", "pct"),
    ("seg_champions", "RFM: Champions", "int"),
    ("seg_at_risk_repeaters", "RFM: At-Risk Repeaters", "int"),
    ("seg_high_value_new", "RFM: High-Value New", "int"),
    ("seg_high_value_at_risk", "RFM: High-Value At Risk", "int"),
    ("seg_standard_new", "RFM: Standard New", "int"),
    ("seg_hibernating", "RFM: Hibernating", "int"),
    ("revenue_skewness", "Order revenue skewness (pandas only)", "dec"),
    ("delivery_review_correlation", "Pearson r, delivery days vs review (pandas only)", "dec"),
]
LABELS = {k: (label, unit) for k, label, unit in KPI_META}


def load_star():
    fact = pd.read_csv(POWERBI_DIR / "fact_orders.csv", parse_dates=["order_date"])
    cust = pd.read_csv(POWERBI_DIR / "dim_customer.csv", parse_dates=["cohort_month"])
    cat = pd.read_csv(POWERBI_DIR / "dim_category.csv")
    return fact, cust, cat


def month_retention(fact, cust, k):
    last_month = fact["order_date"].max().to_period("M")
    cohort = cust.set_index("customer_key")["cohort_month"].dt.to_period("M")
    eligible = cohort[cohort + k <= last_month].index
    retained = fact[(fact["months_since_first"] == k) & fact["customer_key"].isin(eligible)]
    return retained["customer_key"].nunique() / len(eligible)


def python_kpis():
    fact, cust, cat = load_star()
    rev = fact["revenue"].sum()
    n = len(fact)
    customers = fact["customer_key"].nunique()
    delivered = fact[fact["is_late"].notna()]
    reviewed = fact[fact["review_score"].notna()]
    late, on_time = delivered[delivered["is_late"] == 1], delivered[delivered["is_late"] == 0]
    monthly = fact.set_index("order_date")["revenue"].resample("MS").sum()
    cat_rev = fact.groupby("category")["revenue"].sum().sort_values(ascending=False)
    top10_cats = cat_rev.drop("unknown").head(10).sum()
    seg = cust["rfm_segment"].value_counts()
    both = fact.dropna(subset=["review_score", "delivery_days"])
    k = {
        "total_revenue": rev,
        "total_orders": n,
        "unique_customers": customers,
        "aov": rev / n,
        "revenue_per_customer": rev / customers,
        "repeat_customers": int((cust["orders"] >= 2).sum()),
        "repeat_customer_rate": (cust["orders"] >= 2).mean(),
        "return_visit_repeat_rate": cust["is_return_visitor"].mean(),
        "repeat_order_revenue_share": fact.loc[fact["customer_order_seq"] >= 2, "revenue"].sum() / rev,
        "m1_retention": month_retention(fact, cust, 1),
        "m3_retention": month_retention(fact, cust, 3),
        "high_value_threshold": float(fact["revenue"].quantile(0.75) + 1.5 * (
            fact["revenue"].quantile(0.75) - fact["revenue"].quantile(0.25))),
        "high_value_order_share": fact["is_high_value"].mean(),
        "high_value_revenue_share": fact.loc[fact["is_high_value"] == 1, "revenue"].sum() / rev,
        "top10pct_customer_revenue_share": cust.loc[cust["value_decile"] == 1, "lifetime_revenue"].sum()
        / cust["lifetime_revenue"].sum(),
        "top10_category_revenue_share": top10_cats / rev,
        "core_category_count": int((cat["pareto_class"] == "Core (top 80% of revenue)").sum()),
        "sp_revenue_share": fact.loc[fact["state_code"] == "SP", "revenue"].sum() / rev,
        "avg_review_score": reviewed["review_score"].mean(),
        "negative_review_rate": (reviewed["review_score"] <= 2).mean(),
        "avg_delivery_days": fact["delivery_days"].mean(),
        "median_delivery_days": fact["delivery_days"].median(),
        "on_time_rate": len(on_time) / len(delivered),
        "late_rate": len(late) / len(delivered),
        "avg_review_on_time": on_time["review_score"].mean(),
        "avg_review_late": late["review_score"].mean(),
        "negative_review_rate_on_time": (on_time["review_score"].dropna() <= 2).mean(),
        "negative_review_rate_late": (late["review_score"].dropna() <= 2).mean(),
        "avg_promised_days": fact["promised_days"].mean(),
        "freight_share": fact["freight_value"].sum() / rev,
        "mom_revenue_growth_aug_2018": monthly["2018-08-01"] / monthly["2018-07-01"] - 1,
        "yoy_revenue_growth_jan_aug": monthly["2018-01":"2018-08"].sum()
        / monthly["2017-01":"2017-08"].sum() - 1,
        "seg_champions": int(seg.get("Champions", 0)),
        "seg_at_risk_repeaters": int(seg.get("At-Risk Repeaters", 0)),
        "seg_high_value_new": int(seg.get("High-Value New", 0)),
        "seg_high_value_at_risk": int(seg.get("High-Value At Risk", 0)),
        "seg_standard_new": int(seg.get("Standard New", 0)),
        "seg_hibernating": int(seg.get("Hibernating", 0)),
        "revenue_skewness": fact["revenue"].skew(),
        "delivery_review_correlation": stats.pearsonr(both["delivery_days"], both["review_score"])[0],
    }
    return {key: float(v) for key, v in k.items()}


def sql_kpis():
    """Run sql/05_kpi_checks.sql through psql and parse its (kpi, value) CSV output."""
    load_env()
    cmd = psql_command() + ["--csv", "-f", str(ROOT / "sql" / "05_kpi_checks.sql")]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if out.returncode != 0:
        sys.exit(f"psql failed:\n{out.stderr}")
    rows = list(csv.DictReader(io.StringIO(out.stdout)))
    return {r["kpi"]: float(r["value"]) for r in rows if r["value"] not in ("", None)}


def dax_kpis():
    path = VALIDATION_DIR / "kpis_dax.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path)
    return dict(zip(df["kpi"], df["value"].astype(float)))


def fmt(value, unit):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "–"
    if unit == "brl":
        return f"R${value:,.2f}"
    if unit == "int":
        return f"{value:,.0f}"
    if unit == "pct":
        return f"{value * 100:.2f}%"
    return f"{value:.3f}"


def matches(a, b, unit):
    if a is None or b is None:
        return None
    tol = {"int": 0.5, "brl": 0.005, "pct": 5e-6, "dec": 5e-4}[unit]
    return abs(a - b) <= tol


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sql", action="store_true", help="also compute KPIs in PostgreSQL")
    args = parser.parse_args()

    py = python_kpis()
    sq = sql_kpis() if args.sql else {}
    dx = dax_kpis()

    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"kpi": k, "label": LABELS[k][0], "value": v} for k, v in py.items()]).to_csv(
        VALIDATION_DIR / "kpi_values.csv", index=False)

    lines = ["# KPI Reconciliation", "",
             "Generated by `python src/validate_kpis.py" + (" --sql" if args.sql else "") + "`. "
             "Each KPI is computed independently in pandas (from `data/powerbi/`), "
             "PostgreSQL (`sql/05_kpi_checks.sql`) and DAX (the Power BI measures). "
             "✅ = matches pandas within rounding tolerance.", "",
             "| KPI | pandas | PostgreSQL | DAX | Status |", "|---|---:|---:|---:|:---:|"]
    failures = 0
    for key, label, unit in KPI_META:
        p, s, d = py.get(key), sq.get(key), dx.get(key)
        checks = [m for m in (matches(p, s, unit), matches(p, d, unit)) if m is not None]
        status = "✅" if checks and all(checks) else ("❌" if checks else "pandas only")
        failures += checks.count(False)
        lines.append(f"| {label} | {fmt(p, unit)} | {fmt(s, unit)} | {fmt(d, unit)} | {status} |")
    lines += ["", f"Compared engines: pandas{', PostgreSQL' if sq else ''}{', DAX' if dx else ''}. "
              f"Mismatches: {failures}."]
    (VALIDATION_DIR / "kpi_reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for key, label, unit in KPI_META:
        print(f"{label:52s} {fmt(py[key], unit):>16s}"
              + (f"  sql={fmt(sq.get(key), unit)}" if sq else "")
              + (f"  dax={fmt(dx.get(key), unit)}" if dx else ""))
    print(f"\n[OK] docs/validation/kpi_reconciliation.md  (mismatches: {failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

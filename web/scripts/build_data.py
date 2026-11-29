"""Build the web dashboard's data files from the validated pipeline outputs, and check them.

    python web/scripts/build_data.py

Inputs (run the pipeline first): data/powerbi/*.csv, data/processed/cohort_retention_matrix.csv,
docs/validation/{kpi_values.csv, kpi_reconciliation.md, order_risk_experiment.json}, docs/kpi_dictionary.md.

Outputs (aggregates only; no order- or customer-level rows) in web/data/:
  cube.json        month x state x category sums - everything the filters recompute
  customers.json   full-scope customer KPIs, RFM segments, cohort retention matrix
  experiment.json  order-risk prioritisation results
  kpis.json        38-KPI three-engine reconciliation table and the KPI dictionary

Before writing, every filter-recomputable KPI is recomputed from the cube and compared with
docs/validation/kpi_values.csv (the reconciled pandas values). Any mismatch aborts the build.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "data"
P = ROOT / "data" / "powerbi"


def build_cube(fact: pd.DataFrame) -> dict:
    f = fact.copy()
    f["month"] = f["order_date"].str[:7]
    f["has_date"] = f["delivered_date"].notna().astype(int)
    f["late"] = ((f["is_late"] == 1) & (f["has_date"] == 1)).astype(int)
    f["has_review"] = f["review_score"].notna().astype(int)
    f["review_sum"] = f["review_score"].fillna(0)
    f["neg"] = (f["review_score"] <= 2).astype(int)
    f["neg_late"] = (f["neg"] & f["late"]).astype(int)
    f["rev_ontime"] = ((f["has_review"] == 1) & (f["has_date"] == 1) & (f["late"] == 0)).astype(int)
    f["rev_late"] = ((f["has_review"] == 1) & (f["late"] == 1)).astype(int)
    f["review_sum_ontime"] = f["review_sum"] * f["rev_ontime"]
    f["review_sum_late"] = f["review_sum"] * f["rev_late"]
    f["neg_ontime"] = f["neg"] * f["rev_ontime"]
    f["neg_late_rev"] = f["neg"] * f["rev_late"]
    f["hv"] = f["is_high_value"].astype(int)
    f["hv_revenue"] = f["revenue"] * f["hv"]
    f["ddays"] = f["delivery_days"].fillna(0)
    f["pdays"] = f["promised_days"].fillna(0)
    f["has_promise"] = f["promised_days"].notna().astype(int)
    f["category"] = f["category"].fillna("(uncategorised)")
    measures = {"orders": ("order_id", "count"), "revenue": ("revenue", "sum"), "freight": ("freight_value", "sum"),
                "with_date": ("has_date", "sum"), "late": ("late", "sum"), "reviews": ("has_review", "sum"),
                "review_sum": ("review_sum", "sum"), "neg": ("neg", "sum"), "neg_late": ("neg_late", "sum"),
                "rev_ontime": ("rev_ontime", "sum"), "rev_late": ("rev_late", "sum"),
                "review_sum_ontime": ("review_sum_ontime", "sum"), "review_sum_late": ("review_sum_late", "sum"),
                "neg_ontime": ("neg_ontime", "sum"), "neg_late_rev": ("neg_late_rev", "sum"),
                "hv_orders": ("hv", "sum"), "hv_revenue": ("hv_revenue", "sum"), "delivery_days": ("ddays", "sum"),
                "promised_days": ("pdays", "sum"), "with_promise": ("has_promise", "sum")}
    g = f.groupby(["month", "state_code", "category"], dropna=False).agg(**measures).reset_index()
    months = sorted(g["month"].unique())
    states = sorted(g["state_code"].unique())
    cats = sorted(g["category"].unique())
    mi, si, ci = ({v: i for i, v in enumerate(x)} for x in (months, states, cats))
    cols = list(measures)
    rows = [[mi[r.month], si[r.state_code], ci[r.category]] + [round(float(getattr(r, c)), 2) for c in cols]
            for r in g.itertuples(index=False)]
    return {"months": months, "states": states, "categories": cats, "measures": cols, "rows": rows}, g


def check_cube(g: pd.DataFrame, kpi: dict, geo: pd.DataFrame) -> dict:
    s = g.sum(numeric_only=True)
    by_month = g.groupby("month")["revenue"].sum()
    rev_cat = g[~g["category"].isin(["(uncategorised)", "unknown"])].groupby("category")["revenue"].sum().sort_values(ascending=False)
    rev_state = g.groupby("state_code")["revenue"].sum()
    ytd18 = by_month[(by_month.index >= "2018-01") & (by_month.index <= "2018-08")].sum()
    ytd17 = by_month[(by_month.index >= "2017-01") & (by_month.index <= "2017-08")].sum()
    got = {
        "total_revenue": s["revenue"], "total_orders": s["orders"], "aov": s["revenue"] / s["orders"],
        "freight_share": s["freight"] / s["revenue"], "late_rate": s["late"] / s["with_date"],
        "on_time_rate": 1 - s["late"] / s["with_date"], "avg_review_score": s["review_sum"] / s["reviews"],
        "negative_review_rate": s["neg"] / s["reviews"], "high_value_order_share": s["hv_orders"] / s["orders"],
        "high_value_revenue_share": s["hv_revenue"] / s["revenue"],
        "avg_review_on_time": s["review_sum_ontime"] / s["rev_ontime"], "avg_review_late": s["review_sum_late"] / s["rev_late"],
        "negative_review_rate_on_time": s["neg_ontime"] / s["rev_ontime"], "negative_review_rate_late": s["neg_late_rev"] / s["rev_late"],
        "avg_delivery_days": s["delivery_days"] / s["with_date"], "avg_promised_days": s["promised_days"] / s["with_promise"],
        "top10_category_revenue_share": rev_cat.head(10).sum() / s["revenue"],
        "core_category_count": int((((rev_cat.cumsum() - rev_cat) / rev_cat.sum()) < 0.8).sum()),  # as in build_dim_category
        "sp_revenue_share": rev_state.get("SP", 0) / s["revenue"],
        "mom_revenue_growth_aug_2018": by_month["2018-08"] / by_month["2018-07"] - 1, "yoy_revenue_growth_jan_aug": ytd18 / ytd17 - 1,
    }
    checked, problems = {}, []
    for key, value in got.items():
        if key not in kpi:
            problems.append(f"{key}: not in kpi_values.csv")
            continue
        ref = kpi[key]
        ok = abs(value - ref) <= 1e-6 * max(1.0, abs(ref))
        checked[key] = {"cube": float(value), "validated": ref, "match": bool(ok)}
        if not ok:
            problems.append(f"{key}: cube {value} vs validated {ref}")
    if problems:
        raise SystemExit("Cube does not reproduce the validated KPIs:\n  " + "\n  ".join(problems))
    return checked


def md_tables(text: str) -> list[dict]:
    sections, current = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            current = {"section": line[3:].strip(), "columns": None, "rows": []}
            sections.append(current)
        elif current is not None and line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if current["columns"] is None:
                current["columns"] = cells
            elif not re.fullmatch(r"[-: ]+", "".join(cells)):
                current["rows"].append(cells)
    return [s for s in sections if s["rows"]]


def main() -> int:
    fact = pd.read_csv(P / "fact_orders.csv")
    geo = pd.read_csv(P / "dim_geography.csv")
    cat = pd.read_csv(P / "dim_category.csv")
    cust = pd.read_csv(P / "dim_customer.csv")
    kpi = pd.read_csv(ROOT / "docs/validation/kpi_values.csv").set_index("kpi")["value"].astype(float).to_dict()
    cube, g = build_cube(fact)
    checked = check_cube(g, kpi, geo)
    cube["state_meta"] = {r.state_code: {"name": r.state_name, "region": r.region} for r in geo.itertuples()}
    cube["category_meta"] = {r.category: {"name": r.category_name, "pareto": r.pareto_class} for r in cat.itertuples()}
    cube["category_meta"]["(uncategorised)"] = {"name": "(uncategorised)", "pareto": "n/a"}
    cube["checked_against_validated_kpis"] = checked

    seg = cust.groupby(["rfm_segment", "rfm_segment_order"]).agg(customers=("customer_key", "count"),
                                                                 revenue=("lifetime_revenue", "sum")).reset_index()
    seg = seg.sort_values("rfm_segment_order")
    for name, col in (("seg_champions", "Champions"), ("seg_high_value_at_risk", "High-Value At Risk")):
        n = int(seg[seg["rfm_segment"] == col]["customers"].iloc[0])
        if name in kpi and n != int(kpi[name]):
            raise SystemExit(f"RFM {col}: {n} vs validated {kpi[name]}")
    cohort = pd.read_csv(ROOT / "data/processed/cohort_retention_matrix.csv")
    customers = {
        "kpis": {k: kpi[k] for k in kpi if k in ("unique_customers", "revenue_per_customer", "repeat_customers",
                                                  "repeat_customer_rate", "return_visit_repeat_rate", "repeat_order_revenue_share",
                                                  "m1_retention", "m3_retention", "top10pct_customer_revenue_share", "high_value_threshold")},
        "rfm": [{"segment": r.rfm_segment, "customers": int(r.customers), "revenue": round(float(r.revenue), 2)} for r in seg.itertuples()],
        "cohorts": {"columns": [c for c in cohort.columns if c not in ("cohort", "cohort_size")],
                    "rows": [{"cohort": r["cohort"], "size": int(r["cohort_size"]),
                              "values": [None if pd.isna(r[c]) else round(float(r[c]), 3) for c in cohort.columns[2:]]}
                             for _, r in cohort.iterrows()]},
    }
    exp = json.loads((ROOT / "docs/validation/order_risk_experiment.json").read_text(encoding="utf-8"))
    recon_rows = []
    for line in (ROOT / "docs/validation/kpi_reconciliation.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 5 and cells[0] not in ("KPI",) and not set(cells[0]) <= set("-: "):
            recon_rows.append(dict(zip(("kpi", "pandas", "postgresql", "dax", "status"), cells)))
    kpis = {"reconciliation": recon_rows,
            "dictionary": md_tables((ROOT / "docs/kpi_dictionary.md").read_text(encoding="utf-8")),
            "provenance": {"engines": ["pandas (src/validate_kpis.py)", "PostgreSQL 18 (sql/05_kpi_checks.sql)",
                                       "DAX, freshly executed in Power BI Desktop 2.153 after a full TMSL refresh"],
                           "mismatches": sum(1 for r in recon_rows if "❌" in r["status"])}}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in (("cube", cube), ("customers", customers), ("experiment", exp), ("kpis", kpis)):
        (OUT / f"{name}.json").write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"[OK] {len(cube['rows'])} cube cells; {len(checked)} KPIs recomputed from the cube match the validated values; "
          f"{len(recon_rows)} reconciliation rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""
Revlytics — build the Power BI / warehouse star schema.

Input : data/processed/orders_master.csv  (from data_pipeline.py)
Output: data/powerbi/
          fact_orders.csv    one row per delivered order        (96,478)
          dim_customer.csv   one row per customer_id_unique     (93,358)
          dim_category.csv   one row per product category       (74)
          dim_geography.csv  one row per Brazilian state        (27)
          dim_date.csv       one row per calendar day 2016–2018 (1,096)

Every derived flag (late delivery, high-value order, segment, …) is computed
here once, so Power BI measures, SQL and pandas share one definition.
The same logic is implemented independently in sql/03_analytics_model.sql
and reconciled by src/validate_kpis.py.
"""

import numpy as np
import pandas as pd

from config import (DELIVERY_BUCKETS, IQR_MULTIPLIER, ORDER_VALUE_BAND_EDGES, POWERBI_DIR,
                    PROCESSED_DIR, REPORTING_START, STATES)
from features import add_order_sequence, compute_customers

# Readable names for the largest categories; the rest are title-cased.
CATEGORY_DISPLAY_NAMES = {
    "health_beauty": "Health & Beauty", "watches_gifts": "Watches & Gifts",
    "bed_bath_table": "Bed, Bath & Table", "sports_leisure": "Sports & Leisure",
    "computers_accessories": "Computer Accessories", "furniture_decor": "Furniture & Decor",
    "cool_stuff": "Cool Stuff", "garden_tools": "Garden Tools", "office_furniture": "Office Furniture",
    "fashion_bags_accessories": "Fashion Bags & Accessories", "unknown": "Uncategorised",
}


def high_value_threshold(revenue: pd.Series) -> float:
    q1, q3 = revenue.quantile([0.25, 0.75])
    return float(q3 + IQR_MULTIPLIER * (q3 - q1))


def build_fact(orders: pd.DataFrame, threshold: float) -> pd.DataFrame:
    o = add_order_sequence(orders)
    purchase = o["order_date"]
    delivered = o["order_delivered_customer_date"]
    estimated = o["order_estimated_delivery_date"]

    fact = pd.DataFrame({
        "order_id": o["order_id"],
        "customer_key": o["customer_id_unique"],
        "order_date": purchase.dt.normalize(),
        "category": o["category"],
        "state_code": o["customer_state"],
        "payment_type": o["payment_type"],
        "payment_installments": o["payment_installments"].astype("Int64"),
        "payment_value": o["payment_value"],
        "items": o["total_items"].astype("Int64"),
        "item_value": o["price"],
        "freight_value": o["freight_value"],
        "revenue": o["revenue"],
        "delivered_date": delivered.dt.normalize(),
        "estimated_date": estimated.dt.normalize(),
        "delivery_days": o["delivery_time"],
        "promised_days": (estimated.dt.normalize() - purchase.dt.normalize()).dt.days,
        "review_score": o["review_score"].astype("Int64"),
        "customer_order_seq": o["customer_order_seq"],
        "months_since_first": o["months_since_first"],
    })
    # Late = delivered on a calendar day after the estimated delivery date.
    # (Comparing timestamps instead would flag same-day deliveries as late: 8.1% vs 6.8%.)
    fact["days_late"] = (fact["delivered_date"] - fact["estimated_date"]).dt.days.astype("Int64")
    fact["is_late"] = (fact["days_late"] > 0).astype("Int64").where(fact["days_late"].notna())
    late_flag = fact["is_late"].astype("float")
    fact["delivery_status"] = np.select([late_flag == 0, late_flag == 1],
                                        ["On time", "Late"], default="No delivery date")
    fact["delivery_status_order"] = fact["delivery_status"].map(
        {"On time": 1, "Late": 2, "No delivery date": 3})

    bucket_edges = [-np.inf] + [b for b, _ in DELIVERY_BUCKETS]
    labels = [label for _, label in DELIVERY_BUCKETS]
    bucket = pd.cut(fact["delivery_days"], bins=bucket_edges, labels=labels, right=True)
    fact["delivery_bucket"] = bucket.astype("string")
    fact["delivery_bucket_order"] = bucket.cat.codes.replace(-1, np.nan).add(1).astype("Int64")

    fact["is_high_value"] = (fact["revenue"] > threshold).astype(int)
    edges = [-np.inf, *ORDER_VALUE_BAND_EDGES, threshold, np.inf]
    band_labels = ["≤ R$50", "R$50–100", "R$100–200", f"R$200–{threshold:.0f}", f"> R${threshold:.0f}"]
    band = pd.cut(fact["revenue"], bins=edges, labels=band_labels, right=True)
    fact["value_band"] = band.astype("string")
    fact["value_band_order"] = band.cat.codes + 1
    fact["is_first_order"] = (fact["customer_order_seq"] == 1).astype(int)
    return fact.sort_values(["order_date", "order_id"]).reset_index(drop=True)


def build_dim_customer(orders: pd.DataFrame) -> pd.DataFrame:
    c = compute_customers(orders)
    type_order = {"One-time": 1, "Repeat (2 orders)": 2, "Loyal (3+ orders)": 3}
    # Distinct purchase days: 30% of 2nd orders are placed the same day as the 1st
    # (split baskets), so "returned on another day" is tracked separately.
    purchase_days = orders.groupby("customer_id_unique")["order_date"].apply(
        lambda s: s.dt.normalize().nunique())
    decile_label = {1: "Top 10%"} | {d: f"{(d - 1) * 10}-{d * 10}%" for d in range(2, 11)}
    return pd.DataFrame({
        "customer_key": c["customer_id_unique"],
        "first_order_date": c["first_order_date"].dt.normalize(),
        "last_order_date": c["last_order_date"].dt.normalize(),
        "cohort_month": c["cohort_month"],
        "orders": c["orders"],
        "lifetime_revenue": c["lifetime_revenue"].round(2),
        "recency_days": c["recency_days"],
        "customer_type": c["customer_type"],
        "customer_type_order": c["customer_type"].map(type_order),
        "is_repeat": c["is_repeat"],
        "purchase_days": c["customer_id_unique"].map(purchase_days),
        "is_return_visitor": (c["customer_id_unique"].map(purchase_days) >= 2).astype(int),
        "is_active": c["is_active"],
        "r_score": c["r_score"],
        "f_score": c["f_score"],
        "m_score": c["m_score"],
        "rfm_segment": c["rfm_segment"],
        "rfm_segment_order": c["rfm_segment_order"],
        "value_decile": c["value_decile"],
        "value_decile_label": c["value_decile"].map(decile_label),
    })


def build_dim_category(fact: pd.DataFrame) -> pd.DataFrame:
    rev = fact.groupby("category")["revenue"].sum().sort_values(ascending=False)
    known = rev.drop("unknown", errors="ignore")
    share_before = (known.cumsum() - known) / known.sum()
    core = set(share_before[share_before < 0.80].index)   # categories needed to reach 80%
    dim = pd.DataFrame({"category": rev.index})
    dim["category_name"] = (dim["category"].map(CATEGORY_DISPLAY_NAMES)
                            .fillna(dim["category"].str.replace("_", " ").str.title()))
    dim["revenue_rank"] = dim["category"].map(known.rank(ascending=False, method="first")).astype("Int64")
    dim["pareto_class"] = np.where(dim["category"].isin(core), "Core (top 80% of revenue)",
                                   np.where(dim["category"] == "unknown", "Uncategorised", "Long tail"))
    return dim


def build_dim_geography() -> pd.DataFrame:
    return pd.DataFrame([(code, name, region) for code, (name, region) in sorted(STATES.items())],
                        columns=["state_code", "state_name", "region"])


def build_dim_date() -> pd.DataFrame:
    d = pd.DataFrame({"date": pd.date_range("2016-01-01", "2018-12-31", freq="D")})
    d["year"] = d["date"].dt.year
    d["quarter"] = "Q" + d["date"].dt.quarter.astype(str)
    d["month_num"] = d["date"].dt.month
    d["month_name"] = d["date"].dt.strftime("%b")
    d["month_start"] = d["date"].dt.to_period("M").dt.to_timestamp()
    d["month_label"] = d["date"].dt.strftime("%b %Y")
    d["month_sort"] = d["year"] * 100 + d["month_num"]
    d["day_of_week"] = d["date"].dt.strftime("%a")
    d["day_of_week_num"] = d["date"].dt.dayofweek + 1          # 1 = Monday
    d["is_weekend"] = (d["day_of_week_num"] >= 6).astype(int)
    d["in_reporting_window"] = ((d["date"] >= REPORTING_START) & (d["date"] <= "2018-08-31")).astype(int)
    return d


def main():
    orders = pd.read_csv(PROCESSED_DIR / "orders_master.csv",
                         parse_dates=["order_date", "order_delivered_customer_date",
                                      "order_estimated_delivery_date"])
    threshold = high_value_threshold(orders["revenue"])
    fact = build_fact(orders, threshold)
    tables = {
        "fact_orders": fact,
        "dim_customer": build_dim_customer(orders),
        "dim_category": build_dim_category(fact),
        "dim_geography": build_dim_geography(),
        "dim_date": build_dim_date(),
    }
    # Referential integrity checks (every fact key must exist in its dimension)
    assert fact["customer_key"].isin(tables["dim_customer"]["customer_key"]).all()
    assert fact["category"].isin(tables["dim_category"]["category"]).all()
    assert fact["state_code"].isin(tables["dim_geography"]["state_code"]).all()
    assert fact["order_date"].isin(tables["dim_date"]["date"]).all()
    assert fact["order_id"].is_unique and tables["dim_customer"]["customer_key"].is_unique

    POWERBI_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(POWERBI_DIR / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        print(f"[OK] {name:14s} {len(df):>7,} rows x {df.shape[1]:>2} cols")
    print(f"High-value order threshold (Q3 + 1.5 IQR): R${threshold:,.2f}")


if __name__ == "__main__":
    main()

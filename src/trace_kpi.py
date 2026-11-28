"""Trace a dashboard KPI back to the raw Olist records it comes from.

    python src/trace_kpi.py total_revenue           # lineage + raw recomputation + top orders
    python src/trace_kpi.py --order <order_id>      # one order: fact row and its raw rows
    python src/trace_kpi.py --all                   # check every traceable KPI, exit 1 on mismatch

Each traced KPI is recomputed twice: from data/powerbi/fact_orders.csv (what the
dashboard reads) and directly from data/raw/*.csv (the source tables), using the
documented grain rules: delivered orders only; items and payments aggregated to
one row per order before any join; one review per order (latest by creation
date, then answer timestamp, then review_id); missing reviews stay NULL.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
FACT = ROOT / "data" / "powerbi" / "fact_orders.csv"
KPI_VALUES = ROOT / "docs" / "validation" / "kpi_values.csv"


def raw_tables():
    orders = pd.read_csv(RAW / "olist_orders_dataset.csv", parse_dates=[
        "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"])
    items = pd.read_csv(RAW / "olist_order_items_dataset.csv")
    customers = pd.read_csv(RAW / "olist_customers_dataset.csv")
    reviews = pd.read_csv(RAW / "olist_order_reviews_dataset.csv",
                          parse_dates=["review_creation_date", "review_answer_timestamp"])
    payments = pd.read_csv(RAW / "olist_order_payments_dataset.csv")
    return orders, items, customers, reviews, payments


def raw_order_frame():
    """Order-grain frame built from raw tables with the documented rules."""
    orders, items, customers, reviews, payments = raw_tables()
    delivered = orders[orders["order_status"] == "delivered"]
    item_agg = items.groupby("order_id").agg(item_value=("price", "sum"), freight_value=("freight_value", "sum"),
                                             items=("order_item_id", "count")).reset_index()
    pay_agg = payments.groupby("order_id").agg(payment_value=("payment_value", "sum")).reset_index()
    latest = (reviews.sort_values(["order_id", "review_creation_date", "review_answer_timestamp", "review_id"],
                                  ascending=[True, False, False, True])
              .drop_duplicates("order_id")[["order_id", "review_score"]])
    frame = (delivered.merge(item_agg, on="order_id", how="left").merge(pay_agg, on="order_id", how="left")
             .merge(latest, on="order_id", how="left").merge(customers, on="customer_id", how="left"))
    frame["revenue"] = frame["item_value"] + frame["freight_value"]
    frame["is_late"] = frame["order_delivered_customer_date"] > frame["order_estimated_delivery_date"]
    return frame


# KPI -> (lineage text, from fact, from raw)
TRACES = {
    "total_revenue": ("SUM(fact_orders.revenue); revenue = SUM(order_items.price) + SUM(order_items.freight_value) per delivered order",
                      lambda f: f["revenue"].sum(), lambda r: r["revenue"].sum()),
    "total_orders": ("COUNT(fact_orders.order_id); one row per order with order_status = 'delivered'",
                     lambda f: len(f), lambda r: r["order_id"].nunique()),
    "unique_customers": ("COUNT(DISTINCT fact_orders.customer_key); customer_key = customers.customer_unique_id",
                         lambda f: f["customer_key"].nunique(), lambda r: r["customer_unique_id"].nunique()),
    "aov": ("total_revenue / total_orders", lambda f: f["revenue"].sum() / len(f), lambda r: r["revenue"].sum() / len(r)),
    "freight_share": ("SUM(freight_value) / SUM(revenue)", lambda f: f["freight_value"].sum() / f["revenue"].sum(),
                      lambda r: r["freight_value"].sum() / r["revenue"].sum()),
    "avg_review_score": ("AVG(review_score) over delivered orders with a review (missing reviews excluded, not imputed)",
                         lambda f: f["review_score"].mean(), lambda r: r["review_score"].mean()),
}


def dictionary_value(kpi):
    values = pd.read_csv(KPI_VALUES)
    row = values[values["kpi"] == kpi]
    return float(row["value"].iloc[0]) if len(row) else None


def trace(kpi, fact, raw, quiet=False):
    lineage, from_fact, from_raw = TRACES[kpi]
    a, b, published = float(from_fact(fact)), float(from_raw(raw)), dictionary_value(kpi)
    ok = abs(a - b) <= 1e-6 * max(1.0, abs(b)) and (published is None or abs(a - published) <= 1e-4 * max(1.0, abs(published)))
    result = {"kpi": kpi, "lineage": lineage, "from_fact": a, "from_raw": b, "published": published, "match": ok}
    if not quiet:
        print(json.dumps(result, indent=2))
        if kpi in ("total_revenue", "aov"):
            top = fact.nlargest(3, "revenue")[["order_id", "revenue", "item_value", "freight_value"]]
            print("Top contributing orders (drill down with --order):")
            print(top.to_string(index=False))
    return result


def trace_order(order_id, fact):
    orders, items, customers, reviews, payments = raw_tables()
    print("fact_orders row:")
    print(fact[fact["order_id"] == order_id].T.to_string())
    for name, table in (("orders", orders), ("order_items", items), ("payments", payments), ("reviews", reviews)):
        rows = table[table["order_id"] == order_id]
        print(f"\nraw {name} ({len(rows)} rows):")
        print(rows.to_string(index=False) if len(rows) else "(none)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kpi", nargs="?")
    parser.add_argument("--order")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    fact = pd.read_csv(FACT)
    if args.order:
        trace_order(args.order, fact)
        return
    raw = raw_order_frame()
    if args.all:
        results = [trace(k, fact, raw, quiet=True) for k in TRACES]
        print("EVIDENCE_JSON " + json.dumps({"kind": "kpi-traceability", "results": results}))
        sys.exit(0 if all(r["match"] for r in results) else 1)
    if args.kpi not in TRACES:
        sys.exit(f"Traceable KPIs: {', '.join(TRACES)}")
    trace(args.kpi, fact, raw)


if __name__ == "__main__":
    main()

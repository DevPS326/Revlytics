"""
Revlytics — Data Pipeline
Transforms raw Olist e-commerce data into analysis-ready orders_master.csv

Pipeline Steps:
  1. Load the 7 raw tables needed at order grain
     (sellers and geolocation are loaded into the SQL warehouse only)
  2. Merge orders → items → payments → reviews → customers → products
  3. Translate category names to English
  4. Handle missing values, duplicates, type conversions
  5. Compute derived columns (revenue, delivery_time)
  6. Export final fact table to data/processed/orders_master.csv

Revenue definition: item price + freight, summed per order (order_items).
Missing reviews (646 orders) and missing delivery dates (8 orders) are kept
as NULL — they are excluded from review / delivery averages, not imputed.
"""

import os
import warnings

import pandas as pd

from config import CATEGORY_TRANSLATION_FIXES, PROCESSED_DIR, RAW_DIR

warnings.filterwarnings("ignore")
os.makedirs(PROCESSED_DIR, exist_ok=True)


def load_raw_tables():
    """Load all raw CSV tables into DataFrames."""
    tables = {}
    tables["orders"] = pd.read_csv(os.path.join(RAW_DIR, "olist_orders_dataset.csv"))
    tables["items"] = pd.read_csv(os.path.join(RAW_DIR, "olist_order_items_dataset.csv"))
    tables["payments"] = pd.read_csv(os.path.join(RAW_DIR, "olist_order_payments_dataset.csv"))
    tables["reviews"] = pd.read_csv(os.path.join(RAW_DIR, "olist_order_reviews_dataset.csv"))
    tables["customers"] = pd.read_csv(os.path.join(RAW_DIR, "olist_customers_dataset.csv"))
    tables["products"] = pd.read_csv(os.path.join(RAW_DIR, "olist_products_dataset.csv"))
    tables["category_translation"] = pd.read_csv(
        os.path.join(RAW_DIR, "product_category_name_translation.csv")
    )
    print("[LOAD] All 7 tables loaded successfully.")
    for name, df in tables.items():
        print(f"  {name:>22s}: {df.shape[0]:>7,} rows x {df.shape[1]} cols")
    return tables


def aggregate_payments(payments_df):
    """Aggregate payments to order level — one row per order_id."""
    pay_agg = (
        payments_df.groupby("order_id")
        .agg(
            payment_value=("payment_value", "sum"),
            payment_installments=("payment_installments", "max"),
        )
        .reset_index()
    )
    # Dominant payment type = the method that paid the largest share of the order
    dominant = (
        payments_df.sort_values(["order_id", "payment_value", "payment_sequential"],
                                ascending=[True, False, True])
        .drop_duplicates("order_id")[["order_id", "payment_type"]]
    )
    return pay_agg.merge(dominant, on="order_id", how="left")


def aggregate_items(items_df):
    """Aggregate order items to order level with revenue and product details."""
    item_agg = (
        items_df.groupby("order_id")
        .agg(
            total_items=("order_item_id", "max"),
            price=("price", "sum"),
            freight_value=("freight_value", "sum"),
            product_id=("product_id", "first"),  # primary product
        )
        .reset_index()
    )
    for col in ["price", "freight_value"]:
        item_agg[col] = item_agg[col].round(2)
    item_agg["revenue"] = (item_agg["price"] + item_agg["freight_value"]).round(2)
    return item_agg


def deduplicate_reviews(reviews_df):
    """Keep one review per order — most recent by creation date.

    156 orders have several reviews created on the same latest date (31 with
    different scores), so ties are broken by answer timestamp, then review_id,
    to make the choice deterministic (the SQL layer uses the same ordering).
    """
    reviews_df = reviews_df.copy()
    for col in ["review_creation_date", "review_answer_timestamp"]:
        reviews_df[col] = pd.to_datetime(reviews_df[col], errors="coerce")
    reviews_dedup = (
        reviews_df.sort_values(
            ["order_id", "review_creation_date", "review_answer_timestamp", "review_id"],
            ascending=[True, False, False, True], kind="mergesort")
        .drop_duplicates(subset=["order_id"], keep="first")
        [["order_id", "review_score"]]
    )
    return reviews_dedup


def merge_all(tables):
    """
    Merge strategy:
      orders (base)
        LEFT JOIN items_agg   ON order_id
        LEFT JOIN payments_agg ON order_id
        LEFT JOIN reviews      ON order_id
        LEFT JOIN customers    ON customer_id
        LEFT JOIN products     ON product_id
        LEFT JOIN categories   ON product_category_name
    """
    orders = tables["orders"].copy()
    items_agg = aggregate_items(tables["items"])
    pay_agg = aggregate_payments(tables["payments"])
    reviews = deduplicate_reviews(tables["reviews"])
    customers = tables["customers"][["customer_id", "customer_unique_id", "customer_city", "customer_state"]].copy()
    products = tables["products"][["product_id", "product_category_name"]].copy()
    cat_trans = tables["category_translation"].copy()

    # Translate category names (2 categories are missing from the translation table)
    products = products.merge(cat_trans, on="product_category_name", how="left")
    products["category"] = products["product_category_name_english"].fillna(
        products["product_category_name"].map(CATEGORY_TRANSLATION_FIXES)
    )
    products = products[["product_id", "category"]]

    # Sequential merges
    master = orders.merge(items_agg, on="order_id", how="left")
    master = master.merge(pay_agg, on="order_id", how="left")
    master = master.merge(reviews, on="order_id", how="left")
    master = master.merge(customers, on="customer_id", how="left")
    master = master.merge(products, on="product_id", how="left")

    print(f"[MERGE] Master table shape after all joins: {master.shape}")
    return master


def clean_and_engineer(df):
    """Type conversions, missing value handling, derived columns."""
    # ── Timestamp conversions ──
    date_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    # ── Filter to delivered orders only (for reliable analytics) ──
    delivered_mask = df["order_status"] == "delivered"
    cancelled_count = (~delivered_mask).sum()
    df = df[delivered_mask].copy()
    print(f"[FILTER] Removed {cancelled_count:,} non-delivered orders. Remaining: {len(df):,}")

    # ── Delivery time (days) ──
    df["delivery_time"] = (
        df["order_delivered_customer_date"] - df["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400
    df["delivery_time"] = df["delivery_time"].round(1)

    # ── Drop rows with null revenue (no items data) ──
    before = len(df)
    df = df.dropna(subset=["revenue"])
    print(f"[CLEAN] Dropped {before - len(df)} rows with null revenue.")

    # ── Missing values ──
    # Products without a category are labelled "unknown". Missing reviews and
    # missing delivery dates stay NULL so they cannot bias review/delivery KPIs.
    df["category"] = df["category"].fillna("unknown")
    print(f"[CLEAN] Orders without review: {df['review_score'].isna().sum():,} | "
          f"without delivery date: {df['delivery_time'].isna().sum():,} (kept as NULL)")

    # ── Rename for clean output schema ──
    df = df.rename(columns={
        "order_purchase_timestamp": "order_date",
        "customer_unique_id": "customer_id_unique",
    })

    # ── Select final columns ──
    output_cols = [
        "order_id",
        "customer_id",
        "customer_id_unique",
        "order_date",
        "revenue",
        "price",
        "freight_value",
        "total_items",
        "category",
        "delivery_time",
        "review_score",
        "payment_type",
        "payment_installments",
        "payment_value",
        "customer_city",
        "customer_state",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    # Keep only columns that exist
    output_cols = [c for c in output_cols if c in df.columns]
    df = df[output_cols]

    # ── Remove duplicates ──
    dup_count = df.duplicated(subset=["order_id"]).sum()
    df = df.drop_duplicates(subset=["order_id"], keep="first")
    print(f"[DEDUP] Removed {dup_count} duplicate order_ids.")

    # ── Sort by date ──
    df = df.sort_values("order_date").reset_index(drop=True)

    return df


def compute_summary_stats(df):
    """Print key summary stats for validation."""
    print("\n" + "=" * 60)
    print("  PIPELINE SUMMARY - orders_master.csv")
    print("=" * 60)
    print(f"  Total orders:          {len(df):>10,}")
    print(f"  Unique customers:      {df['customer_id_unique'].nunique():>10,}")
    print(f"  Date range:            {df['order_date'].min().date()} to {df['order_date'].max().date()}")
    print(f"  Total revenue:         R${df['revenue'].sum():>12,.2f}")
    print(f"  Avg order value:       R${df['revenue'].mean():>12,.2f}")
    print(f"  Median delivery (d):   {df['delivery_time'].median():>10.1f}")
    print(f"  Avg review score:      {df['review_score'].mean():>10.2f}")
    print(f"  Categories:            {df['category'].nunique():>10}")
    print(f"  Null cells:            {df.isnull().sum().sum():>10}  (reviews / delivery dates / 1 unpaid order)")
    print("=" * 60 + "\n")


def run_pipeline():
    """Execute the full data pipeline."""
    print("\n[*] REVLYTICS DATA PIPELINE -- Starting...\n")

    tables = load_raw_tables()
    master = merge_all(tables)
    master = clean_and_engineer(master)
    compute_summary_stats(master)

    # Export
    output_path = os.path.join(PROCESSED_DIR, "orders_master.csv")
    master.to_csv(output_path, index=False)
    print(f"[OK] Exported: {output_path}")
    print(f"   File size: {os.path.getsize(output_path) / 1024 / 1024:.1f} MB\n")

    return master


if __name__ == "__main__":
    run_pipeline()

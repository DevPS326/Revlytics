"""
Revlytics — customer features: RFM segmentation and cohort retention.

Single source of truth for customer-level logic. Used by
build_star_schema.py (Power BI model), notebooks/03_feature_engineering.ipynb,
and mirrored in sql/03_analytics_model.sql.

Run directly to export:
  data/processed/rfm_segments.csv
  data/processed/cohort_retention_matrix.csv

RFM method (v2)
---------------
The original notebook scored Frequency with quartiles of rank(method="first").
Because 97% of customers have exactly one order, that assigned one-time buyers
to F-scores 1–4 by row order, so 99% of the "Loyal" segment were one-time buyers.
v2 scores Frequency on actual order counts and uses explicit percentile cut-offs
that SQL can reproduce exactly (PERCENTILE_CONT = pandas linear interpolation).
"""

import numpy as np
import pandas as pd

from config import ACTIVE_WINDOW_DAYS, HIGH_VALUE_CUSTOMER_PERCENTILE, PROCESSED_DIR

SEGMENTS = [
    # (order, name, rule description)
    (1, "Champions", "2+ orders, last order within 180 days"),
    (2, "At-Risk Repeaters", "2+ orders, no order in the last 180 days"),
    (3, "High-Value New", "1 order, top-25% spend, ordered within 180 days"),
    (4, "High-Value At Risk", "1 order, top-25% spend, no order in 180+ days"),
    (5, "Standard New", "1 order, lower spend, ordered within 180 days"),
    (6, "Hibernating", "1 order, lower spend, no order in 180+ days"),
]
SEGMENT_ORDER = {name: order for order, name, _ in SEGMENTS}


def snapshot_date(orders: pd.DataFrame) -> pd.Timestamp:
    """Day after the last purchase in the data — the 'as of' date for recency."""
    return orders["order_date"].max().normalize() + pd.Timedelta(days=1)


def ntile(sorted_len: int, n: int) -> np.ndarray:
    """Replicates SQL NTILE(n) bucket sizes for rows already sorted."""
    base, extra = divmod(sorted_len, n)
    sizes = [base + (1 if i < extra else 0) for i in range(n)]
    return np.repeat(np.arange(1, n + 1), sizes)


def score_by_cutoffs(values: pd.Series, cutoffs, labels) -> pd.Series:
    """Bucket values with right-inclusive cut-offs: v <= c1 → labels[0], …"""
    bins = [-np.inf, *cutoffs, np.inf]
    return pd.cut(values, bins=bins, labels=labels, right=True).astype(int)


def compute_customers(orders: pd.DataFrame) -> pd.DataFrame:
    """One row per customer_id_unique with RFM scores and segment."""
    snap = snapshot_date(orders)
    cust = (
        orders.groupby("customer_id_unique")
        .agg(
            first_order_date=("order_date", "min"),
            last_order_date=("order_date", "max"),
            orders=("order_id", "nunique"),
            lifetime_revenue=("revenue", "sum"),
        )
        .reset_index()
    )
    cust["lifetime_revenue"] = cust["lifetime_revenue"].round(2)   # cents, as in SQL numeric
    cust["recency_days"] = (snap - cust["last_order_date"].dt.normalize()).dt.days
    cust["cohort_month"] = cust["first_order_date"].dt.to_period("M").dt.to_timestamp()

    # Recency: quartiles of days since last order (4 = most recent)
    r_cut = cust["recency_days"].quantile([0.25, 0.5, 0.75]).tolist()
    cust["r_score"] = score_by_cutoffs(cust["recency_days"], r_cut, [4, 3, 2, 1])
    # Frequency: actual order count (1, 2, 3+)
    cust["f_score"] = cust["orders"].clip(upper=3).astype(int)
    # Monetary: quartiles of lifetime revenue (4 = top 25%)
    m_cut = cust["lifetime_revenue"].quantile([0.25, 0.5, HIGH_VALUE_CUSTOMER_PERCENTILE]).tolist()
    cust["m_score"] = score_by_cutoffs(cust["lifetime_revenue"], m_cut, [1, 2, 3, 4])

    repeat = cust["orders"] >= 2
    active = cust["recency_days"] <= ACTIVE_WINDOW_DAYS
    high_value = cust["m_score"] == 4
    cust["is_repeat"] = repeat.astype(int)
    cust["is_active"] = active.astype(int)
    cust["rfm_segment"] = np.select(
        [repeat & active, repeat & ~active,
         ~repeat & high_value & active, ~repeat & high_value & ~active,
         ~repeat & ~high_value & active],
        ["Champions", "At-Risk Repeaters", "High-Value New", "High-Value At Risk", "Standard New"],
        default="Hibernating",
    )
    cust["rfm_segment_order"] = cust["rfm_segment"].map(SEGMENT_ORDER)
    cust["customer_type"] = np.select(
        [cust["orders"] == 1, cust["orders"] == 2], ["One-time", "Repeat (2 orders)"],
        default="Loyal (3+ orders)")

    # Value decile by lifetime revenue (1 = top 10%), NTILE-compatible
    cust = cust.sort_values(["lifetime_revenue", "customer_id_unique"], ascending=[False, True])
    cust["value_decile"] = ntile(len(cust), 10)
    return cust.sort_values("customer_id_unique").reset_index(drop=True)


def add_order_sequence(orders: pd.DataFrame) -> pd.DataFrame:
    """Adds customer_order_seq (1 = first order) and months_since_first."""
    o = orders.sort_values(["customer_id_unique", "order_date", "order_id"]).copy()
    o["customer_order_seq"] = o.groupby("customer_id_unique").cumcount() + 1
    order_month = o["order_date"].dt.to_period("M")
    cohort = order_month.groupby(o["customer_id_unique"]).transform("min")
    o["months_since_first"] = (order_month - cohort).apply(lambda d: d.n).astype(int)
    return o


def cohort_matrix(orders: pd.DataFrame, max_months: int = 12) -> pd.DataFrame:
    """Retention % by cohort month (rows) × months since first order (cols)."""
    o = add_order_sequence(orders)
    o["cohort"] = o["order_date"].dt.to_period("M").groupby(o["customer_id_unique"]).transform("min")
    counts = (o.groupby(["cohort", "months_since_first"])["customer_id_unique"]
              .nunique().unstack(fill_value=0))
    size = counts[0]
    matrix = counts.div(size, axis=0) * 100
    # Months after the end of the data are not observable: blank, not 0%
    last_month = o["order_date"].dt.to_period("M").max()
    for c in matrix.index:
        matrix.loc[c, matrix.columns > (last_month - c).n] = np.nan
    matrix = matrix[[c for c in matrix.columns if c <= max_months]]
    matrix.index = matrix.index.astype(str)
    matrix.insert(0, "cohort_size", size.values)
    return matrix


def weighted_retention(orders: pd.DataFrame, months=(1, 2, 3, 6, 12)) -> dict:
    """Customer-weighted month-k retention across all cohorts where month k is observable."""
    o = add_order_sequence(orders)
    cohort = o["order_date"].dt.to_period("M").groupby(o["customer_id_unique"]).transform("min")
    last_month = o["order_date"].dt.to_period("M").max()
    sizes = o[o["months_since_first"] == 0].groupby(cohort)["customer_id_unique"].nunique()
    out = {}
    for k in months:
        eligible = [c for c in sizes.index if (c + k) <= last_month]
        retained = o[(o["months_since_first"] == k) & cohort.isin(eligible)]["customer_id_unique"].nunique()
        out[k] = retained / sizes.loc[eligible].sum()
    return out


def main():
    orders = pd.read_csv(PROCESSED_DIR / "orders_master.csv", parse_dates=["order_date"])
    cust = compute_customers(orders)
    rfm_cols = ["customer_id_unique", "recency_days", "orders", "lifetime_revenue",
                "r_score", "f_score", "m_score", "rfm_segment", "customer_type", "value_decile"]
    cust[rfm_cols].rename(columns={"orders": "frequency", "lifetime_revenue": "monetary",
                                   "recency_days": "recency"}).to_csv(
        PROCESSED_DIR / "rfm_segments.csv", index=False)
    cm = cohort_matrix(orders)
    cm.round(3).to_csv(PROCESSED_DIR / "cohort_retention_matrix.csv", index_label="cohort")

    seg = (cust.groupby(["rfm_segment_order", "rfm_segment"])
           .agg(customers=("customer_id_unique", "count"), revenue=("lifetime_revenue", "sum"),
                avg_orders=("orders", "mean"), avg_revenue=("lifetime_revenue", "mean"))
           .reset_index())
    seg["pct_customers"] = seg["customers"] / seg["customers"].sum() * 100
    seg["pct_revenue"] = seg["revenue"] / seg["revenue"].sum() * 100
    print(seg.round(2).to_string(index=False))
    wr = weighted_retention(orders)
    print("Weighted retention:", {f"M{k}": f"{v:.3%}" for k, v in wr.items()})
    print(f"[OK] rfm_segments.csv ({len(cust):,}) | cohort_retention_matrix.csv {cm.shape}")


if __name__ == "__main__":
    main()

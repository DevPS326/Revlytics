"""Retrospective daily top-K order-risk prioritisation, without future information.

    python src/order_risk_experiment.py            # writes docs/validation/order_risk_experiment.{json,md}

Decision: every morning an operations analyst can follow up on K open orders.
Does ranking open orders by a risk model surface more orders that will end up
delivered late than oldest-open-first?

Design (fixed before looking at test results):
- Population: delivered Olist orders (the only ones with a known outcome),
  identical for every strategy. An order is eligible on day d if it was
  purchased before d, delivered on or after d, and its promised date is on or
  after d (orders already overdue are known to be late and are excluded).
- Label: delivered after its estimated (promised) delivery date.
- Features known on day d: order age, days left to the promise, promised
  window, shipped-to-carrier before d, approval delay (if approved before d),
  item value, freight, item count, seller and customer in the same state, and
  smoothed late rates of the seller, category and customer state computed from
  deliveries strictly before d.
- Training: decision days 2017-03-01..2017-12-31, using only (order, day)
  pairs whose delivery happened before 2018-01-01. Test: decision days
  2018-01-01..2018-07-31. One model, trained once at the cutoff.
- Model: L2-regularised logistic regression (NumPy gradient descent) on
  standardised features. Baselines: oldest-open-first, closest-promise-first
  and the random-ranking expectation (the daily base rate).
- Metrics: mean daily Precision@K and the share of each day's late orders
  caught (Recall@K), for K in 10, 25, 50; paired bootstrap (2,000 resamples
  of test days) for the model-minus-oldest difference.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT_JSON = ROOT / "docs" / "validation" / "order_risk_experiment.json"
OUT_MD = ROOT / "docs" / "validation" / "order_risk_experiment.md"
TRAIN_DAYS = pd.date_range("2017-03-01", "2017-12-31", freq="D")
TEST_DAYS = pd.date_range("2018-01-01", "2018-07-31", freq="D")
CUTOFF = pd.Timestamp("2018-01-01")
KS = (10, 25, 50)
FEATURES = ["age_days", "days_to_promise", "promised_days", "shipped", "approval_hours", "approved_known",
            "item_value_log", "freight_log", "n_items", "same_state",
            "seller_late_prior", "seller_orders_prior_log", "category_late_prior", "state_late_prior"]


def load_orders():
    orders = pd.read_csv(RAW / "olist_orders_dataset.csv", parse_dates=[
        "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date"])
    items = pd.read_csv(RAW / "olist_order_items_dataset.csv")
    products = pd.read_csv(RAW / "olist_products_dataset.csv")[["product_id", "product_category_name"]]
    sellers = pd.read_csv(RAW / "olist_sellers_dataset.csv")[["seller_id", "seller_state"]]
    customers = pd.read_csv(RAW / "olist_customers_dataset.csv")[["customer_id", "customer_state"]]
    first_item = items.sort_values(["order_id", "order_item_id"]).drop_duplicates("order_id")[["order_id", "seller_id", "product_id"]]
    agg = items.groupby("order_id").agg(item_value=("price", "sum"), freight=("freight_value", "sum"), n_items=("order_item_id", "count")).reset_index()
    df = (orders[orders["order_status"] == "delivered"].dropna(subset=["order_delivered_customer_date"])
          .merge(first_item, on="order_id").merge(agg, on="order_id").merge(products, on="product_id", how="left")
          .merge(sellers, on="seller_id", how="left").merge(customers, on="customer_id", how="left"))
    df["category"] = df["product_category_name"].fillna("unknown")
    df["purchase_day"] = df["order_purchase_timestamp"].dt.normalize()
    df["delivered_day"] = df["order_delivered_customer_date"].dt.normalize()
    df["promise_day"] = df["order_estimated_delivery_date"].dt.normalize()
    df["late"] = (df["delivered_day"] > df["promise_day"]).astype(int)
    return df


def prior_rate(df, key, decision_pairs, alpha=20):
    """Smoothed late rate of `key` from deliveries strictly before each decision day."""
    events = (df.groupby([key, "delivered_day"]).agg(late=("late", "sum"), n=("late", "size")).reset_index()
              .sort_values([key, "delivered_day"]))
    events["cum_late"] = events.groupby(key)["late"].cumsum()
    events["cum_n"] = events.groupby(key)["n"].cumsum()
    # value valid from the day AFTER the delivery day (strictly before d)
    events["valid_from"] = events["delivered_day"] + pd.Timedelta(days=1)
    left = decision_pairs[["pair_id", key, "day"]].sort_values("day")
    right = events[[key, "valid_from", "cum_late", "cum_n"]].sort_values("valid_from")
    merged = pd.merge_asof(left, right, left_on="day", right_on="valid_from", by=key, direction="backward")
    global_rate = 0.08
    merged["cum_late"] = merged["cum_late"].fillna(0)
    merged["cum_n"] = merged["cum_n"].fillna(0)
    merged["rate"] = (merged["cum_late"] + alpha * global_rate) / (merged["cum_n"] + alpha)
    return merged.set_index("pair_id")[["rate", "cum_n"]]


def build_pairs(df, days):
    rows = []
    for day in days:
        # Only orders still inside their promise window: an order already past its
        # promised date is known to be late on day d, so ranking it is not prediction.
        open_mask = (df["purchase_day"] < day) & (df["delivered_day"] >= day) & (df["promise_day"] >= day)
        part = df.loc[open_mask, ["order_id"]].copy()
        part["day"] = day
        rows.append(part)
    pairs = pd.concat(rows, ignore_index=True).merge(df, on="order_id")
    pairs["pair_id"] = np.arange(len(pairs))
    return pairs


def features(df, pairs):
    p = pairs
    p["age_days"] = (p["day"] - p["order_purchase_timestamp"]).dt.total_seconds() / 86400
    p["days_to_promise"] = (p["promise_day"] - p["day"]).dt.days
    p["promised_days"] = (p["promise_day"] - p["purchase_day"]).dt.days
    p["shipped"] = (p["order_delivered_carrier_date"] < p["day"]).astype(float)
    approved = p["order_approved_at"] < p["day"]
    p["approved_known"] = approved.astype(float)
    p["approval_hours"] = np.where(approved, (p["order_approved_at"] - p["order_purchase_timestamp"]).dt.total_seconds() / 3600, 0.0)
    p["item_value_log"] = np.log1p(p["item_value"])
    p["freight_log"] = np.log1p(p["freight"])
    p["same_state"] = (p["seller_state"] == p["customer_state"]).astype(float)
    seller = prior_rate(df, "seller_id", p)
    p["seller_late_prior"] = seller["rate"].reindex(p["pair_id"]).to_numpy()
    p["seller_orders_prior_log"] = np.log1p(seller["cum_n"].reindex(p["pair_id"]).to_numpy())
    p["category_late_prior"] = prior_rate(df, "category", p)["rate"].reindex(p["pair_id"]).to_numpy()
    p["state_late_prior"] = prior_rate(df, "customer_state", p)["rate"].reindex(p["pair_id"]).to_numpy()
    return p


def fit_logistic(x, y, l2=1e-3, steps=600, lr=0.5):
    w = np.zeros(x.shape[1])
    b = 0.0
    for _ in range(steps):
        z = x @ w + b
        p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
        grad_w = x.T @ (p - y) / len(y) + l2 * w
        grad_b = float(np.mean(p - y))
        w -= lr * grad_w
        b -= lr * grad_b
    return w, b


def daily_metrics(test, score_col, ascending):
    out = {k: [] for k in KS}
    recall = {k: [] for k in KS}
    base = []
    for _, day in test.groupby("day"):
        if len(day) < max(KS) or day["late"].sum() == 0:
            continue
        ranked = day.sort_values([score_col, "order_id"], ascending=[ascending, True])
        base.append(day["late"].mean())
        for k in KS:
            hits = ranked["late"].iloc[:k].sum()
            out[k].append(hits / k)
            recall[k].append(hits / day["late"].sum())
    return out, recall, base


def main():
    df = load_orders()
    train = features(df, build_pairs(df, TRAIN_DAYS))
    train = train[train["delivered_day"] < CUTOFF]  # labels known at the cutoff only
    test = features(df, build_pairs(df, TEST_DAYS))
    mu, sd = train[FEATURES].mean(), train[FEATURES].std().replace(0, 1)
    w, b = fit_logistic(((train[FEATURES] - mu) / sd).to_numpy(), train["late"].to_numpy())
    test["risk"] = ((test[FEATURES] - mu) / sd).to_numpy() @ w + b
    test["oldest"] = test["order_purchase_timestamp"].astype("int64")
    test["closest_promise"] = test["days_to_promise"]

    strategies = {"risk_model": ("risk", False), "oldest_open_first": ("oldest", True), "closest_promise_first": ("closest_promise", True)}
    results, per_day = {}, {}
    for name, (col, asc) in strategies.items():
        prec, rec, base = daily_metrics(test, col, asc)
        per_day[name] = prec
        results[name] = {f"precision_at_{k}": round(float(np.mean(prec[k])), 4) for k in KS}
        results[name].update({f"recall_at_{k}": round(float(np.mean(rec[k])), 4) for k in KS})
    results["random_expectation"] = {f"precision_at_{k}": round(float(np.mean(base)), 4) for k in KS}

    rng = np.random.default_rng(20261129)
    ci = {}
    for baseline, label in (("oldest_open_first", "oldest"), ("closest_promise_first", "closest_promise")):
        for k in KS:
            diff = np.array(per_day["risk_model"][k]) - np.array(per_day[baseline][k])
            boots = [rng.choice(diff, size=len(diff), replace=True).mean() for _ in range(2000)]
            ci[f"risk_minus_{label}_precision_at_{k}"] = {"mean": round(float(diff.mean()), 4),
                                                         "ci95": [round(float(np.percentile(boots, 2.5)), 4), round(float(np.percentile(boots, 97.5)), 4)]}
    report = {
        "kind": "order-risk-experiment",
        "train_pairs": int(len(train)), "train_late_rate": round(float(train["late"].mean()), 4),
        "test_pairs": int(len(test)), "test_days": int(test["day"].nunique()),
        "test_late_rate": round(float(test["late"].mean()), 4),
        "mean_open_orders_per_day": round(float(test.groupby("day").size().mean()), 1),
        "results": results, "paired_bootstrap": ci,
        "coefficients": {f: round(float(c), 3) for f, c in zip(FEATURES, w)},
        "leakage_controls": ["features use only information timestamped before the decision day",
                             "seller/category/state late rates use deliveries strictly before the decision day",
                             "training pairs limited to deliveries before 2018-01-01; model fit once at the cutoff",
                             "identical open-order population for every strategy", "orders already past their promised date on day d are excluded (their outcome is already known)"],
    }
    OUT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = ["# Order-risk prioritisation experiment", "",
             f"Test: {report['test_days']} decision days (Jan–Jul 2018), {report['mean_open_orders_per_day']} open delivered orders per day on average, late rate {report['test_late_rate']:.1%}.", "",
             "| Strategy | P@10 | P@25 | P@50 | R@10 | R@25 | R@50 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, r in results.items():
        lines.append(f"| {name} | " + " | ".join(f"{r.get(m, float('nan')):.3f}" if m in r else "–" for m in
                     ["precision_at_10", "precision_at_25", "precision_at_50", "recall_at_10", "recall_at_25", "recall_at_50"]) + " |")
    lines += ["", "Paired bootstrap over test days (risk model minus each baseline, precision):", ""]
    for k, v in ci.items():
        lines.append(f"- {k}: {v['mean']:+.3f} (95% CI {v['ci95'][0]:+.3f} to {v['ci95'][1]:+.3f})")
    lines += ["", "Leakage controls: " + "; ".join(report["leakage_controls"]) + "."]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("EVIDENCE_JSON " + json.dumps(report))


if __name__ == "__main__":
    main()

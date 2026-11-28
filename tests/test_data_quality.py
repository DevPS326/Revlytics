"""Data-quality and grain tests (standard library unittest; run after the pipeline).

    python -m unittest discover -s tests -v

Each test recomputes a property from data/raw independently of the pipeline
code and compares it with the published outputs in data/processed and
data/powerbi.
"""
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from trace_kpi import TRACES, raw_order_frame, raw_tables  # noqa: E402

FACT = pd.read_csv(ROOT / "data" / "powerbi" / "fact_orders.csv")
MASTER = pd.read_csv(ROOT / "data" / "processed" / "orders_master.csv")
DIM_CUSTOMER = pd.read_csv(ROOT / "data" / "powerbi" / "dim_customer.csv")
DIM_CATEGORY = pd.read_csv(ROOT / "data" / "powerbi" / "dim_category.csv")
DIM_DATE = pd.read_csv(ROOT / "data" / "powerbi" / "dim_date.csv")
ORDERS, ITEMS, CUSTOMERS, REVIEWS, PAYMENTS = raw_tables()
DELIVERED = ORDERS[ORDERS["order_status"] == "delivered"]
RAW_FRAME = raw_order_frame()


class Grain(unittest.TestCase):
    def test_fact_has_one_row_per_delivered_order(self):
        self.assertTrue(FACT["order_id"].is_unique)
        self.assertEqual(len(FACT), DELIVERED["order_id"].nunique())
        self.assertEqual(set(FACT["order_id"]), set(DELIVERED["order_id"]))

    def test_master_has_one_row_per_delivered_order(self):
        self.assertTrue(MASTER["order_id"].is_unique)
        self.assertEqual(len(MASTER), len(FACT))

    def test_dimensions_are_unique_at_their_grain(self):
        self.assertTrue(DIM_CUSTOMER["customer_key"].is_unique)
        self.assertTrue(DIM_CATEGORY["category"].is_unique)
        self.assertTrue(DIM_DATE["date"].is_unique)


class FanOut(unittest.TestCase):
    def test_items_and_payments_are_aggregated_before_joining(self):
        multi_item = ITEMS.groupby("order_id").size()
        multi_pay = PAYMENTS.groupby("order_id").size()
        self.assertGreater((multi_item > 1).sum(), 0)  # the hazard exists in the data
        self.assertGreater((multi_pay > 1).sum(), 0)
        merged = FACT.merge(RAW_FRAME[["order_id", "revenue", "payment_value"]], on="order_id", suffixes=("", "_raw"))
        self.assertEqual(len(merged), len(FACT))
        self.assertLess((merged["revenue"] - merged["revenue_raw"]).abs().max(), 0.005)
        self.assertLess((merged["payment_value"] - merged["payment_value_raw"]).abs().max(), 0.005)

    def test_a_naive_row_level_join_would_inflate_revenue(self):
        # orders x items x payments at row level: every item repeats per payment row.
        naive = DELIVERED.merge(ITEMS, on="order_id").merge(PAYMENTS, on="order_id")
        naive_revenue = (naive["price"] + naive["freight_value"]).sum()
        true_revenue = FACT["revenue"].sum()
        self.assertGreater(naive_revenue, true_revenue * 1.01)
        self.assertAlmostEqual(true_revenue, RAW_FRAME["revenue"].sum(), places=2)


class Duplicates(unittest.TestCase):
    def test_multiple_reviews_resolve_to_the_latest_one_deterministically(self):
        counts = REVIEWS.groupby("order_id").size()
        multi = counts[counts > 1].index
        self.assertGreater(len(multi), 0)
        sample = FACT[FACT["order_id"].isin(multi)][["order_id", "review_score"]]
        expected = RAW_FRAME[RAW_FRAME["order_id"].isin(multi)][["order_id", "review_score"]]
        merged = sample.merge(expected, on="order_id", suffixes=("", "_expected"))
        both = merged.dropna()
        self.assertGreater(len(both), 0)
        self.assertTrue((both["review_score"] == both["review_score_expected"]).all())

    def test_customer_identity_uses_unique_id_not_per_order_id(self):
        # customer_id is per order in Olist; customer_unique_id is the person.
        self.assertGreater(CUSTOMERS["customer_id"].nunique(), CUSTOMERS["customer_unique_id"].nunique())
        self.assertEqual(FACT["customer_key"].nunique(), RAW_FRAME["customer_unique_id"].nunique())


class MissingData(unittest.TestCase):
    def test_orders_without_reviews_are_kept_and_null(self):
        reviewed = set(REVIEWS["order_id"])
        no_review = DELIVERED[~DELIVERED["order_id"].isin(reviewed)]
        self.assertEqual(FACT["review_score"].isna().sum(), len(no_review))
        self.assertTrue(set(no_review["order_id"]).issubset(set(FACT["order_id"])))

    def test_missing_delivery_dates_are_not_imputed(self):
        missing = DELIVERED["order_delivered_customer_date"].isna().sum()
        self.assertEqual(FACT["delivered_date"].isna().sum(), missing)


class ReferentialIntegrity(unittest.TestCase):
    def test_every_fact_key_exists_in_its_dimension(self):
        self.assertTrue(set(FACT["customer_key"]).issubset(set(DIM_CUSTOMER["customer_key"])))
        self.assertTrue(set(FACT["category"]).issubset(set(DIM_CATEGORY["category"])))
        self.assertTrue(set(FACT["order_date"].str[:10]).issubset(set(DIM_DATE["date"].astype(str).str[:10])))


class Traceability(unittest.TestCase):
    def test_traceable_kpis_match_raw_recomputation_and_dictionary(self):
        published = pd.read_csv(ROOT / "docs" / "validation" / "kpi_values.csv").set_index("kpi")["value"]
        for kpi, (_, from_fact, from_raw) in TRACES.items():
            with self.subTest(kpi=kpi):
                a, b = float(from_fact(FACT)), float(from_raw(RAW_FRAME))
                self.assertAlmostEqual(a, b, delta=1e-6 * max(1.0, abs(b)))
                self.assertAlmostEqual(a, float(published[kpi]), delta=1e-4 * max(1.0, abs(a)))


if __name__ == "__main__":
    unittest.main()

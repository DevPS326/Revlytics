"""
Revlytics — shared configuration.

Every script imports paths and business-rule constants from here so that
Python, SQL and Power BI use one definition of each KPI.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
POWERBI_DIR = ROOT / "data" / "powerbi"
FIGURES_DIR = ROOT / "docs" / "figures"
VALIDATION_DIR = ROOT / "docs" / "validation"

# ── Business rules (documented in docs/kpi_dictionary.md) ──────────────────
# Recency is measured from the day after the last purchase in the dataset.
# A customer is "active" if their last order falls inside this window;
# 83% of observed second purchases happen within 180 days of the first.
ACTIVE_WINDOW_DAYS = 180

# High-value order threshold = Q3 + 1.5 × IQR of order revenue (Tukey fence),
# computed on the full delivered-order population (≈ R$347.88).
IQR_MULTIPLIER = 1.5

# Customers at or above this lifetime-revenue percentile are "high value".
HIGH_VALUE_CUSTOMER_PERCENTILE = 0.75

# Months shown on trend visuals: Sep–Dec 2016 contain only 267 orders
# (the platform was ramping up), so trends start in Jan 2017.
REPORTING_START = "2017-01-01"

# Delivery buckets (days from purchase to delivery), upper bounds inclusive.
DELIVERY_BUCKETS = [
    (7, "0-7 days"),
    (14, "8-14 days"),
    (21, "15-21 days"),
    (30, "22-30 days"),
    (float("inf"), "31+ days"),
]

# Order-value band edges (R$); the last band starts at the high-value threshold.
ORDER_VALUE_BAND_EDGES = [50, 100, 200]

# Two categories have no English name in the Olist translation table.
CATEGORY_TRANSLATION_FIXES = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_processors",
}

# Brazilian states → name and IBGE macro-region.
STATES = {
    "AC": ("Acre", "North"), "AL": ("Alagoas", "Northeast"), "AM": ("Amazonas", "North"),
    "AP": ("Amapá", "North"), "BA": ("Bahia", "Northeast"), "CE": ("Ceará", "Northeast"),
    "DF": ("Distrito Federal", "Central-West"), "ES": ("Espírito Santo", "Southeast"),
    "GO": ("Goiás", "Central-West"), "MA": ("Maranhão", "Northeast"),
    "MG": ("Minas Gerais", "Southeast"), "MS": ("Mato Grosso do Sul", "Central-West"),
    "MT": ("Mato Grosso", "Central-West"), "PA": ("Pará", "North"),
    "PB": ("Paraíba", "Northeast"), "PE": ("Pernambuco", "Northeast"),
    "PI": ("Piauí", "Northeast"), "PR": ("Paraná", "South"),
    "RJ": ("Rio de Janeiro", "Southeast"), "RN": ("Rio Grande do Norte", "Northeast"),
    "RO": ("Rondônia", "North"), "RR": ("Roraima", "North"),
    "RS": ("Rio Grande do Sul", "South"), "SC": ("Santa Catarina", "South"),
    "SE": ("Sergipe", "Northeast"), "SP": ("São Paulo", "Southeast"),
    "TO": ("Tocantins", "North"),
}

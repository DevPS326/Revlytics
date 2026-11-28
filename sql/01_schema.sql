-- ============================================================================
-- REVLYTICS — 01 Raw schema
-- Revenue Intelligence & Retention Analytics System · PostgreSQL 14+
--
-- One table per Olist source file, loaded as-is by 02_load_raw.sql.
-- The analytics star schema is built from these tables in 03_analytics_model.sql.
-- Run through `python src/warehouse.py` (or: psql -f sql/01_schema.sql).
-- ============================================================================

-- Source files are UTF-8; psql on Windows otherwise uses the console code page.
\encoding UTF8

DROP SCHEMA IF EXISTS analytics CASCADE;
DROP SCHEMA IF EXISTS raw CASCADE;
CREATE SCHEMA raw;
CREATE SCHEMA analytics;

CREATE TABLE raw.customers (
    customer_id               VARCHAR(32) PRIMARY KEY,   -- one per order
    customer_unique_id        VARCHAR(32) NOT NULL,      -- the real customer
    customer_zip_code_prefix  VARCHAR(5),
    customer_city             TEXT,
    customer_state            CHAR(2)
);

CREATE TABLE raw.geolocation (
    geolocation_zip_code_prefix VARCHAR(5),
    geolocation_lat             DOUBLE PRECISION,
    geolocation_lng             DOUBLE PRECISION,
    geolocation_city            TEXT,
    geolocation_state           CHAR(2)
);

CREATE TABLE raw.orders (
    order_id                       VARCHAR(32) PRIMARY KEY,
    customer_id                    VARCHAR(32) NOT NULL,
    order_status                   VARCHAR(16) NOT NULL,
    order_purchase_timestamp       TIMESTAMP NOT NULL,
    order_approved_at              TIMESTAMP,
    order_delivered_carrier_date   TIMESTAMP,
    order_delivered_customer_date  TIMESTAMP,
    order_estimated_delivery_date  TIMESTAMP
);

CREATE TABLE raw.order_items (
    order_id             VARCHAR(32) NOT NULL,
    order_item_id        INTEGER NOT NULL,
    product_id           VARCHAR(32) NOT NULL,
    seller_id            VARCHAR(32) NOT NULL,
    shipping_limit_date  TIMESTAMP,
    price                NUMERIC(10, 2) NOT NULL,
    freight_value        NUMERIC(10, 2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE raw.order_payments (
    order_id              VARCHAR(32) NOT NULL,
    payment_sequential    INTEGER NOT NULL,
    payment_type          VARCHAR(16),
    payment_installments  INTEGER,
    payment_value         NUMERIC(10, 2),
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE raw.order_reviews (
    review_id                VARCHAR(32) NOT NULL,   -- not unique in the source data
    order_id                 VARCHAR(32) NOT NULL,
    review_score             SMALLINT,
    review_comment_title     TEXT,
    review_comment_message   TEXT,
    review_creation_date     TIMESTAMP,
    review_answer_timestamp  TIMESTAMP
);

CREATE TABLE raw.products (
    product_id                  VARCHAR(32) PRIMARY KEY,
    product_category_name       TEXT,
    product_name_lenght         INTEGER,   -- (sic) source column names
    product_description_lenght  INTEGER,
    product_photos_qty          INTEGER,
    product_weight_g            INTEGER,
    product_length_cm           INTEGER,
    product_height_cm           INTEGER,
    product_width_cm            INTEGER
);

CREATE TABLE raw.sellers (
    seller_id               VARCHAR(32) PRIMARY KEY,
    seller_zip_code_prefix  VARCHAR(5),
    seller_city             TEXT,
    seller_state            CHAR(2)
);

CREATE TABLE raw.product_category_name_translation (
    product_category_name          TEXT PRIMARY KEY,
    product_category_name_english  TEXT NOT NULL
);

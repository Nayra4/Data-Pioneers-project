-- =====================================================================
-- AI-Enhanced Customer Feedback Data Pipeline - shared schema
-- Safe to re-run (IF NOT EXISTS everywhere).
--
-- raw_reviews / clean_reviews : Team 1  (types match ingestion/load_raw.py
--                                        and processing/cleaning_pipeline.py)
-- enriched_reviews / failed_inference : Team 2
-- sentiment_summary : Team 3
--
-- Table/column names are the shared contract: announce any change first.
-- src_db_reviews (Team 1's database source) is created by
-- `python -m ingestion.db_source` and is not part of the contract.
-- =====================================================================

-- raw data is kept as is (duplicates allowed, so no primary key)
CREATE TABLE IF NOT EXISTS raw_reviews (
    review_id    TEXT,
    source       TEXT,          -- csv | api | db
    product_id   TEXT,
    category     TEXT,
    review_text  TEXT,
    rating       NUMERIC,
    review_date  TIMESTAMP,
    ingested_at  TIMESTAMP
);

-- rebuilt by Team 1's cleaning on every run (pandas if_exists="replace"),
-- so nothing else may hold a foreign key to this table
CREATE TABLE IF NOT EXISTS clean_reviews (
    review_id    TEXT PRIMARY KEY,
    product_id   TEXT,
    category     TEXT,
    clean_text   TEXT,
    review_date  TIMESTAMP,
    is_valid     BOOLEAN
);

-- model output, one row per review (kept across runs)
CREATE TABLE IF NOT EXISTS enriched_reviews (
    review_id     TEXT          PRIMARY KEY,
    sentiment     TEXT          NOT NULL CHECK (sentiment IN ('positive', 'negative', 'neutral')),
    confidence    NUMERIC(5,4)  NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    model_name    TEXT          NOT NULL,
    processed_at  TIMESTAMP     NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_enriched_sentiment ON enriched_reviews (sentiment);

-- reviews the model failed on after all retries
CREATE TABLE IF NOT EXISTS failed_inference (
    review_id      TEXT       NOT NULL,
    error_message  TEXT,
    attempts       INTEGER    NOT NULL DEFAULT 1 CHECK (attempts >= 1),
    failed_at      TIMESTAMP  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_failed_inference_review ON failed_inference (review_id);

-- daily aggregates for the dashboard, rebuilt on every DAG run
CREATE TABLE IF NOT EXISTS sentiment_summary (
    product_id      TEXT          NOT NULL,
    category        TEXT          NOT NULL DEFAULT 'unknown',
    date            DATE          NOT NULL,
    sentiment       TEXT          NOT NULL CHECK (sentiment IN ('positive', 'negative', 'neutral')),
    review_count    INTEGER       NOT NULL CHECK (review_count >= 0),
    avg_confidence  NUMERIC(5,4),
    PRIMARY KEY (product_id, category, date, sentiment)
);
CREATE INDEX IF NOT EXISTS ix_summary_date ON sentiment_summary (date);

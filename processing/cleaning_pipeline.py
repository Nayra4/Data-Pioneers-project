
import pandas as pd
from sqlalchemy import text

from ingestion.db_source import get_engine
from processing.text_cleaning import clean_reviews

# Same definition as sql/schema.sql (the shared contract). Keeping the PRIMARY KEY
# here means a fresh database created by the cleaning step is identical to the
# one created by sql/schema.sql.
CLEAN_DDL = """
CREATE TABLE IF NOT EXISTS clean_reviews (
    review_id    TEXT PRIMARY KEY,
    product_id   TEXT,
    category     TEXT,
    clean_text   TEXT,
    review_date  TIMESTAMP,
    is_valid     BOOLEAN
)
"""

# Is there a primary key on clean_reviews right now?
HAS_PK_SQL = """
SELECT 1
FROM pg_constraint c
JOIN pg_class t ON t.oid = c.conrelid
WHERE t.relname = 'clean_reviews'
  AND c.contype = 'p'
LIMIT 1
"""


def read_raw_reviews():
    engine = get_engine()

    query = "SELECT * FROM raw_reviews"

    return pd.read_sql(query, engine)


def process_reviews(df):
    df = df.copy()

    # Clean review text
    df = clean_reviews(df)

    # Rename review_text to clean_text
    df = df.rename(columns={"review_text": "clean_text"})

    # Validate data
    df["review_date"] = pd.to_datetime(
        df["review_date"], errors="coerce"
    )

    df["is_valid"] = (
        df["clean_text"].notna()
        & (df["clean_text"].str.strip() != "")
        & df["clean_text"].str.len().between(3, 5000)
        & df["rating"].between(1, 5)
        & df["review_date"].notna()
        & (df["review_date"] <= pd.Timestamp.now())
    )

    # Remove duplicate review IDs
    df = df.drop_duplicates(subset=["review_id"], keep="first")

    # Remove duplicate texts: same text for the SAME product only.
    # The same text under a different product is a real, separate review
    # ("good product", "love it", ...), so it must stay.
    non_empty = df["clean_text"].str.strip() != ""

    duplicates = (
        non_empty
        & df.duplicated(subset=["product_id", "clean_text"], keep="first")
    )

    df = df[~duplicates]

    # Keep only the clean_reviews table columns
    df = df[
        [
            "review_id",
            "product_id",
            "category",
            "clean_text",
            "review_date",
            "is_valid"
        ]
    ]

    return df


def save_clean_reviews(df):
    engine = get_engine()

    with engine.begin() as conn:
        # Truncate + append instead of if_exists="replace": the table is not
        # dropped, so the PRIMARY KEY (and any index or grant on it) survives.
        conn.execute(text(CLEAN_DDL))
        conn.execute(text("TRUNCATE TABLE clean_reviews"))
        if conn.execute(text(HAS_PK_SQL)).first() is None:
            conn.execute(text(
                "ALTER TABLE clean_reviews "
                "ADD CONSTRAINT clean_reviews_pkey PRIMARY KEY (review_id)"
            ))
        df.to_sql("clean_reviews", conn, if_exists="append", index=False)

    return len(df)


def run_cleaning():
    raw_df = read_raw_reviews()

    print("Raw rows:", len(raw_df))

    clean_df = process_reviews(raw_df)

    print("Valid rows:", clean_df["is_valid"].sum())
    print("Invalid rows:", (~clean_df["is_valid"]).sum())

    saved_rows = save_clean_reviews(clean_df)

    print("Saved rows:", saved_rows)


if __name__ == "__main__":
    run_cleaning()

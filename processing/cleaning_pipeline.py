
import pandas as pd
from ingestion.db_source import get_engine
from ingestion.db_source import get_engine
from processing.text_cleaning import clean_reviews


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

    # Remove duplicate non-empty review texts
    non_empty = df["clean_text"].str.strip() != ""

    duplicates = (
        non_empty
        & df["clean_text"].duplicated(keep="first")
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

    df.to_sql(
        "clean_reviews",
        engine,
        if_exists="replace",
        index=False
    )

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

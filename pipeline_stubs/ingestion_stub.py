"""STUB for Team 1 ingestion: loads the sample CSV into raw_reviews."""
from __future__ import annotations

import os

import pandas as pd
from sqlalchemy import text

from common.db import PROJECT_ROOT

COLS = ["review_id", "product_id", "category", "review_text", "rating", "review_date"]


def run_ingestion(engine) -> int:
    path = PROJECT_ROOT / os.getenv("SAMPLE_CSV_PATH", "data/sources/csv_reviews.csv")
    df = pd.read_csv(path, dtype={"review_id": str, "product_id": str, "review_date": str})
    df = df[COLS + (["source"] if "source" in df.columns else [])]
    if "source" not in df.columns:
        df["source"] = "csv"

    # idempotent: skip if this file was already ingested
    with engine.connect() as conn:
        already = conn.execute(text("SELECT COUNT(*) FROM raw_reviews")).scalar_one()
    if already:
        return 0
    df.to_sql("raw_reviews", engine, if_exists="append", index=False, method="multi", chunksize=1000)
    return len(df)

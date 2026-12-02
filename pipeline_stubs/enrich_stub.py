"""STUB for Team 2 enrichment: FAKE sentiment from rating (no model)."""
from __future__ import annotations

import hashlib

import pandas as pd
from sqlalchemy import text

MODEL_NAME = "stub-rating-heuristic"


def _fake(row) -> tuple[str, float]:
    r = row["rating"]
    label = "positive" if r >= 4 else "negative" if r <= 2 else "neutral"
    # deterministic pseudo confidence 0.60-0.99
    h = int(hashlib.md5(row["review_id"].encode()).hexdigest()[:6], 16)
    return label, round(0.60 + (h % 40) / 100, 4)


def run_enrichment(engine) -> dict:
    with engine.connect() as conn:
        df = pd.read_sql(text("""
            SELECT c.review_id, MAX(r.rating) AS rating
            FROM clean_reviews c
            JOIN raw_reviews r ON r.review_id = c.review_id
            WHERE c.is_valid
              AND NOT EXISTS (SELECT 1 FROM enriched_reviews e WHERE e.review_id = c.review_id)
            GROUP BY c.review_id
        """), conn)
    if df.empty:
        return {"enriched": 0, "failed": 0}
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df[["sentiment", "confidence"]] = df.apply(lambda r: pd.Series(_fake(r)), axis=1)
    df["model_name"] = MODEL_NAME
    df["processed_at"] = pd.Timestamp.now(tz="UTC")
    df.drop(columns="rating").to_sql("enriched_reviews", engine, if_exists="append",
                                     index=False, method="multi", chunksize=1000)
    return {"enriched": len(df), "failed": 0}

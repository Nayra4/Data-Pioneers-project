"""STUB for Team 1 cleaning: raw_reviews -> clean_reviews (basic rules only)."""
from __future__ import annotations

import re

import pandas as pd
from sqlalchemy import text

_HTML = re.compile(r"<[^>]+>")
_URL = re.compile(r"https?://\S+|www\.\S+")
_SPACE = re.compile(r"\s+")


def _normalize(t) -> str | None:
    if t is None or (isinstance(t, float) and pd.isna(t)):
        return None
    t = _URL.sub(" ", _HTML.sub(" ", str(t))).lower()
    t = _SPACE.sub(" ", t).strip()
    return t or None


def run_cleaning(engine) -> int:
    with engine.connect() as conn:
        raw = pd.read_sql(text("""
            SELECT r.* FROM raw_reviews r
            WHERE r.review_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM clean_reviews c WHERE c.review_id = r.review_id)
            ORDER BY r.review_date, r.review_id
        """), conn)
    if raw.empty:
        return 0

    raw["clean_text"] = raw["review_text"].map(_normalize)
    raw = raw.drop_duplicates(subset="review_id", keep="first")
    # same text for the same product under a new id = duplicate; keep it but mark invalid
    text_dupe = raw["clean_text"].notna() & raw.duplicated(subset=["product_id", "clean_text"], keep="first")

    raw["review_date"] = pd.to_datetime(raw["review_date"], errors="coerce").dt.date
    rating = pd.to_numeric(raw["rating"], errors="coerce")
    text_len = raw["clean_text"].fillna("").str.len()
    raw["is_valid"] = (
        raw["clean_text"].notna() & text_len.between(3, 5000)
        & rating.between(1, 5) & raw["review_date"].notna() & ~text_dupe
    )
    out = raw[["review_id", "product_id", "category", "clean_text", "review_date", "is_valid"]]
    out.to_sql("clean_reviews", engine, if_exists="append", index=False, method="multi", chunksize=1000)
    return len(out)

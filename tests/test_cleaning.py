"""Team 1 cleaning tests: text cleaning, validation, dedup. No DB, no torch, no Airflow.

    pytest tests/test_cleaning.py
"""
import pandas as pd
import pytest

from processing.cleaning_pipeline import process_reviews
from processing.text_cleaning import clean_text

COLUMNS = ["review_id", "product_id", "category", "clean_text", "review_date", "is_valid"]


def raw(rows):
    """rows = (review_id, product_id, text, rating, date)"""
    return pd.DataFrame(
        [
            {
                "review_id": rid,
                "source": "csv",
                "product_id": pid,
                "category": "All Beauty",
                "review_text": text,
                "rating": rating,
                "review_date": date,
            }
            for rid, pid, text, rating, date in rows
        ]
    )


# ------------------------------------------------------------------ clean_text
def test_clean_text_removes_html_urls_emoji_and_lowercases():
    assert clean_text("  <b>LOVE</b> this &amp; that https://x.co/1 😍  ") == "love this & that"


def test_clean_text_handles_non_text():
    assert clean_text(None) == ""
    assert clean_text(float("nan")) == ""


# ------------------------------------------------------------------ dedup
def test_same_text_on_different_products_is_kept():
    """The regression test: a generic review must not disappear because another
    product has the same words."""
    df = process_reviews(raw([
        ("r1", "P1", "good product", 5, "2026-01-01"),
        ("r2", "P2", "good product", 4, "2026-01-02"),
        ("r3", "P3", "good product", 1, "2026-01-03"),
    ]))
    assert sorted(df["review_id"]) == ["r1", "r2", "r3"]


def test_same_text_on_the_same_product_is_removed():
    df = process_reviews(raw([
        ("r1", "P1", "good product", 5, "2026-01-01"),
        ("r2", "P1", "GOOD product", 5, "2026-01-02"),   # same after cleaning
        ("r3", "P1", "something else", 5, "2026-01-03"),
    ]))
    assert sorted(df["review_id"]) == ["r1", "r3"]


def test_duplicate_review_id_keeps_one_row():
    df = process_reviews(raw([
        ("r1", "P1", "first copy of the text", 5, "2026-01-01"),
        ("r1", "P1", "second copy of the text", 5, "2026-01-01"),
    ]))
    assert len(df) == 1


def test_empty_texts_are_kept_but_flagged_invalid():
    df = process_reviews(raw([
        ("r1", "P1", "   ", 5, "2026-01-01"),
        ("r2", "P2", "a real review here", 5, "2026-01-02"),
    ]))
    assert len(df) == 2
    assert df.set_index("review_id").loc["r1", "is_valid"] == False  # noqa: E712


# ------------------------------------------------------------------ is_valid
@pytest.mark.parametrize("text,rating,date,valid", [
    ("a good long enough review", 5, "2026-01-01", True),
    ("ok", 5, "2026-01-01", False),                       # too short
    ("a good long enough review", 9, "2026-01-01", False),  # rating outside 1-5
    ("a good long enough review", 5, "not a date", False),  # unreadable date
    ("a good long enough review", 5, "2999-01-01", False),  # future date
])
def test_is_valid_flags(text, rating, date, valid):
    df = process_reviews(raw([("r1", "P1", text, rating, date)]))
    assert bool(df.iloc[0]["is_valid"]) is valid


def test_output_has_exactly_the_contract_columns():
    df = process_reviews(raw([("r1", "P1", "a good long enough review", 5, "2026-01-01")]))
    assert list(df.columns) == COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(df["review_date"])

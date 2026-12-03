"""Cleaning writes clean_reviews AND keeps its PRIMARY KEY (needs PostgreSQL).

Reads the database from DB_URL (same as Team 1's code) and is skipped
automatically when no database is reachable.

    python -m pytest tests/test_cleaning_db.py
"""
import os

import pandas as pd
import pytest
from sqlalchemy import create_engine, text

from ingestion.load_raw import DDL as RAW_DDL
from processing.cleaning_pipeline import CLEAN_DDL, process_reviews, save_clean_reviews

RAW_COLUMNS = ["review_id", "source", "product_id", "category",
               "review_text", "rating", "review_date", "ingested_at"]


@pytest.fixture
def engine():
    url = os.getenv("DB_URL")
    if not url:
        pytest.skip("DB_URL is not set (copy .env.example to .env)")
    eng = create_engine(url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"no PostgreSQL at DB_URL: {exc}")

    with eng.begin() as conn:
        conn.execute(text(RAW_DDL))
        conn.execute(text(CLEAN_DDL))
        conn.execute(text("TRUNCATE raw_reviews"))
        conn.execute(text("TRUNCATE clean_reviews"))
    yield eng

    with eng.begin() as conn:
        conn.execute(text(CLEAN_DDL))
        conn.execute(text("TRUNCATE raw_reviews"))
        conn.execute(text("TRUNCATE clean_reviews"))


def _raw():
    rows = [
        ("r1", "P1", "good product", 5, "2026-01-01"),
        ("r2", "P2", "good product", 4, "2026-01-02"),   # other product -> must survive
        ("r3", "P1", "good product", 3, "2026-01-03"),   # same product + text -> removed
        ("r4", "P3", "x", 5, "2026-01-04"),              # too short -> invalid
    ]
    return pd.DataFrame(
        [
            {"review_id": rid, "source": "csv", "product_id": pid, "category": "All Beauty",
             "review_text": txt, "rating": rating, "review_date": pd.Timestamp(date),
             "ingested_at": pd.Timestamp("2026-01-05")}
            for rid, pid, txt, rating, date in rows
        ],
        columns=RAW_COLUMNS,
    )


def _has_primary_key(engine) -> bool:
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT 1 FROM pg_constraint c
            JOIN pg_class t ON t.oid = c.conrelid
            WHERE t.relname = 'clean_reviews' AND c.contype = 'p'
        """)).first() is not None


def _load_raw(engine):
    with engine.begin() as conn:
        _raw().to_sql("raw_reviews", conn, if_exists="append", index=False)


def test_clean_reviews_keeps_its_primary_key(engine):
    _load_raw(engine)
    clean = process_reviews(_raw())

    assert save_clean_reviews(clean) == 3
    assert _has_primary_key(engine), "clean_reviews lost its PRIMARY KEY"

    with engine.connect() as conn:
        ids = [r[0] for r in conn.execute(text("SELECT review_id FROM clean_reviews ORDER BY 1"))]
    assert ids == ["r1", "r2", "r4"]


def test_primary_key_is_really_enforced(engine):
    _load_raw(engine)
    save_clean_reviews(process_reviews(_raw()))
    with pytest.raises(Exception):
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO clean_reviews (review_id) VALUES ('r1')"))


def test_running_cleaning_twice_gives_the_same_table(engine):
    _load_raw(engine)
    first = save_clean_reviews(process_reviews(_raw()))
    second = save_clean_reviews(process_reviews(_raw()))
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM clean_reviews")).scalar_one()
    assert first == second == count == 3
    assert _has_primary_key(engine)


def test_cleaning_creates_the_table_with_its_key_when_it_is_missing(engine):
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE clean_reviews"))
    _load_raw(engine)
    save_clean_reviews(process_reviews(_raw()))
    assert _has_primary_key(engine)

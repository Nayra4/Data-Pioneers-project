"""Team 1 data-quality tests: the report, and the fail-the-run validation. No DB needed.

    pytest tests/test_checks.py
"""
import pandas as pd
import pytest

from quality.checks import DataQualityError, run_quality_checks, validate_quality


def frame(n=3, ratings=None, dates=None, texts=None):
    n = n if ratings is None else len(ratings)
    return pd.DataFrame({
        "review_id": [f"r{i}" for i in range(n)],
        "product_id": ["P1"] * n,
        "review_text": list(texts) if texts is not None else ["a review"] * n,
        "rating": list(ratings) if ratings is not None else [5] * n,
        "review_date": pd.to_datetime(list(dates) if dates is not None else ["2026-01-01"] * n),
    })


def test_report_counts_problems():
    df = frame(texts=["same", "same", "other"], ratings=[5, 9, 3])
    report = run_quality_checks(df)
    assert report["row_count"] == 3
    assert report["invalid_ratings"] == 1
    assert report["duplicates"]["duplicate_text"] == 2


def test_good_data_passes_and_returns_the_report():
    report = validate_quality(
        frame(n=10),
        clean={"clean_rows": 10, "valid_rows": 9, "empty_valid_text": 0, "duplicate_ids": 0},
    )
    assert report["row_count"] == 10
    assert report["valid_ratio"] == 0.9


def test_empty_raw_table_stops_the_run():
    with pytest.raises(DataQualityError) as err:
        validate_quality(frame(n=0), clean={"clean_rows": 0, "valid_rows": 0})
    assert "raw_reviews has 0 rows" in str(err.value)


def test_too_many_bad_ratings_stops_the_run():
    df = frame(ratings=[5, 5, 9, 9, 9])
    with pytest.raises(DataQualityError) as err:
        validate_quality(df, max_bad_rating_ratio=0.10)
    assert any("rating outside 1-5" in p for p in err.value.problems)


def test_low_valid_ratio_stops_the_run():
    with pytest.raises(DataQualityError) as err:
        validate_quality(
            frame(n=10),
            clean={"clean_rows": 10, "valid_rows": 3, "empty_valid_text": 0, "duplicate_ids": 0},
        )
    assert any("valid" in p for p in err.value.problems)


def test_valid_row_with_empty_text_stops_the_run():
    with pytest.raises(DataQualityError) as err:
        validate_quality(
            frame(n=10),
            clean={"clean_rows": 10, "valid_rows": 10, "empty_valid_text": 2, "duplicate_ids": 0},
        )
    assert any("empty clean_text" in p for p in err.value.problems)


def test_duplicate_ids_in_clean_reviews_stop_the_run():
    with pytest.raises(DataQualityError) as err:
        validate_quality(
            frame(n=10),
            clean={"clean_rows": 10, "valid_rows": 10, "empty_valid_text": 0, "duplicate_ids": 3},
        )
    assert any("duplicate review_id" in p for p in err.value.problems)


def test_exception_carries_the_full_report():
    with pytest.raises(DataQualityError) as err:
        validate_quality(frame(n=0))
    assert err.value.report["row_count"] == 0

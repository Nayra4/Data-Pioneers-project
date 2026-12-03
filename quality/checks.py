"""Data-quality checks for raw_reviews (Team 1).

Two ways to use it:

    run_quality_checks(df)     -> a report dict, never raises
    validate_quality(df, ...)  -> the same report, but raises DataQualityError
                                  when the data is not usable

The Airflow DAG's `quality_check` task calls validate_quality() through
common/team1_adapter.py, so bad data stops the run before enrichment.
Thresholds can be changed from .env (QC_* variables below).
"""

import os

import pandas as pd


class DataQualityError(Exception):
    """Bad data: the pipeline must not continue. `.problems` and `.report` say why."""

    def __init__(self, problems, report=None):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        self.report = report or {}
        super().__init__("; ".join(self.problems))


# thresholds (override from .env)
DEFAULT_MIN_RAW_ROWS = int(os.getenv("QC_MIN_RAW_ROWS", 1))
DEFAULT_MIN_VALID_RATIO = float(os.getenv("QC_MIN_VALID_RATIO", 0.5))
DEFAULT_MAX_BAD_RATING_RATIO = float(os.getenv("QC_MAX_BAD_RATING_RATIO", 0.10))
DEFAULT_MAX_BAD_DATE_RATIO = float(os.getenv("QC_MAX_BAD_DATE_RATIO", 0.10))


def check_row_count(df):
    return len(df)


def check_nulls(df):
    return df.isnull().sum()


def check_rating(df):
    return df[
        ~df["rating"].between(1, 5)
    ]


def check_dates(df):
    dates = pd.to_datetime(
        df["review_date"],
        errors="coerce"
    )

    return df[dates.isna()]


def check_duplicates(df):
    duplicate_ids = df["review_id"].duplicated(keep=False)

    duplicate_text = (
        df["review_text"]
        .astype("string")
        .fillna("")
        .str.strip()
        .duplicated(keep=False)
    )

    return {
        "duplicate_ids": int(duplicate_ids.sum()),
        "duplicate_text": int(duplicate_text.sum())
    }


def run_quality_checks(df):
    results = {
        "row_count": check_row_count(df),
        "nulls": check_nulls(df).to_dict(),
        "invalid_ratings": len(check_rating(df)),
        "invalid_dates": len(check_dates(df)),
        "duplicates": check_duplicates(df)
    }

    return results


def validate_quality(
    df,
    clean=None,
    min_raw_rows=None,
    min_valid_ratio=None,
    max_bad_rating_ratio=None,
    max_bad_date_ratio=None,
):
    """Run the checks and raise DataQualityError if the data cannot be used.

    df     : raw_reviews as a DataFrame (rating numeric)
    clean  : optional counts from clean_reviews, for example
             {"clean_rows": 10000, "valid_rows": 9788,
              "empty_valid_text": 0, "duplicate_ids": 0}
             Pass it when the cleaning step already ran; leave it out to
             check raw_reviews only.
    Returns the report (the same dict is attached to the exception as .report).
    """
    min_raw_rows = DEFAULT_MIN_RAW_ROWS if min_raw_rows is None else min_raw_rows
    min_valid_ratio = DEFAULT_MIN_VALID_RATIO if min_valid_ratio is None else min_valid_ratio
    max_bad_rating_ratio = (
        DEFAULT_MAX_BAD_RATING_RATIO if max_bad_rating_ratio is None else max_bad_rating_ratio
    )
    max_bad_date_ratio = (
        DEFAULT_MAX_BAD_DATE_RATIO if max_bad_date_ratio is None else max_bad_date_ratio
    )

    report = run_quality_checks(df)
    rows = report["row_count"]
    report["invalid_rating_ratio"] = round(report["invalid_ratings"] / rows, 4) if rows else 0.0
    report["invalid_date_ratio"] = round(report["invalid_dates"] / rows, 4) if rows else 0.0

    clean_rows = valid_rows = 0
    if clean:
        clean_rows = int(clean.get("clean_rows", 0))
        valid_rows = int(clean.get("valid_rows", 0))
        report["clean_rows"] = clean_rows
        report["valid_rows"] = valid_rows
        report["valid_ratio"] = round(valid_rows / clean_rows, 4) if clean_rows else 0.0

    problems = []
    if rows < min_raw_rows:
        problems.append(f"raw_reviews has {rows} rows (minimum {min_raw_rows})")
    if rows and report["invalid_rating_ratio"] > max_bad_rating_ratio:
        problems.append(
            f"{report['invalid_ratings']} raw rows have a rating outside 1-5 "
            f"({report['invalid_rating_ratio']:.1%} > {max_bad_rating_ratio:.0%})"
        )
    if rows and report["invalid_date_ratio"] > max_bad_date_ratio:
        problems.append(
            f"{report['invalid_dates']} raw rows have an unreadable review_date "
            f"({report['invalid_date_ratio']:.1%} > {max_bad_date_ratio:.0%})"
        )
    if clean:
        if clean_rows == 0:
            problems.append("clean_reviews is empty")
        elif valid_rows == 0:
            problems.append("clean_reviews has no valid rows")
        elif report["valid_ratio"] < min_valid_ratio:
            problems.append(
                f"only {report['valid_ratio']:.1%} of clean rows are valid "
                f"(minimum {min_valid_ratio:.0%})"
            )
        empty_valid_text = int(clean.get("empty_valid_text", 0))
        if empty_valid_text:
            problems.append(f"{empty_valid_text} valid rows have empty clean_text")
        duplicate_ids = int(clean.get("duplicate_ids", 0))
        if duplicate_ids:
            problems.append(f"{duplicate_ids} duplicate review_id values in clean_reviews")

    if problems:
        raise DataQualityError(problems, report)

    return report

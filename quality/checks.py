
import pandas as pd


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

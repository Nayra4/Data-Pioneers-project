"""STUB for Team 1 quality checks: raises if the data is not usable."""
from __future__ import annotations

from sqlalchemy import text


class DataQualityError(Exception):
    pass


def run_quality_checks(engine) -> dict:
    q = {
        "raw_rows":        "SELECT COUNT(*) FROM raw_reviews",
        "clean_rows":      "SELECT COUNT(*) FROM clean_reviews",
        "valid_rows":      "SELECT COUNT(*) FROM clean_reviews WHERE is_valid",
        "null_text_valid": "SELECT COUNT(*) FROM clean_reviews WHERE is_valid AND clean_text IS NULL",
    }
    with engine.connect() as conn:
        r = {k: int(conn.execute(text(v)).scalar_one()) for k, v in q.items()}

    problems = []
    if r["raw_rows"] == 0:
        problems.append("raw_reviews is empty")
    if r["valid_rows"] == 0:
        problems.append("no valid rows in clean_reviews")
    if r["null_text_valid"] > 0:
        problems.append(f"{r['null_text_valid']} valid rows have empty text")
    if r["clean_rows"] and r["valid_rows"] / r["clean_rows"] < 0.5:
        problems.append("less than 50% of clean rows are valid")
    if problems:
        raise DataQualityError("; ".join(problems))
    r["valid_ratio"] = round(r["valid_rows"] / r["clean_rows"], 3) if r["clean_rows"] else 0
    return r

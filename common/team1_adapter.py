"""
Adapter between the Airflow DAG and Team 1's code (owner: Team 3).

Team 1's functions are used as they are; this file only wraps them so they
fit the DAG contract (engine in, JSON-serializable result out, quality
problems raise). Team 1 code is NOT modified.

    ingest        -> ingestion.run.run_ingestion()
    clean         -> processing.cleaning_pipeline.run_cleaning()
    quality_check -> quality.checks.run_quality_checks(df)  + thresholds below
"""
from __future__ import annotations

import json
import logging
import os

import pandas as pd
from sqlalchemy import inspect, text

log = logging.getLogger(__name__)

# quality thresholds (override from .env)
MIN_RAW_ROWS = int(os.getenv("QC_MIN_RAW_ROWS", 1))
MIN_VALID_RATIO = float(os.getenv("QC_MIN_VALID_RATIO", 0.5))


def _jsonable(obj):
    """numpy / Decimal -> plain Python, so Airflow can store it in XCom."""
    return json.loads(json.dumps(obj, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def _share_engine(engine) -> None:
    """Team 1 code connects through DB_URL; point it at the DAG's database."""
    os.environ.setdefault("DB_URL", engine.url.render_as_string(hide_password=False))


def run_ingestion(engine) -> int:
    _share_engine(engine)
    from ingestion.db_source import load_db_source
    from ingestion.run import run_ingestion as team1_ingest

    # Team 1's DB source table must exist before ingestion reads it (one-time setup)
    if not inspect(engine).has_table("src_db_reviews"):
        log.info("src_db_reviews missing -> loading it once with ingestion.db_source.load_db_source()")
        load_db_source()
    return int(team1_ingest())


def run_cleaning(engine) -> int:
    _share_engine(engine)
    from processing.cleaning_pipeline import run_cleaning as team1_clean

    team1_clean()  # prints its own summary, returns None
    with engine.connect() as conn:
        return int(conn.execute(text("SELECT COUNT(*) FROM clean_reviews")).scalar_one())


class DataQualityError(Exception):
    pass


def run_quality_checks(engine) -> dict:
    from quality.checks import run_quality_checks as team1_checks

    with engine.connect() as conn:
        raw = pd.read_sql(text("SELECT * FROM raw_reviews"), conn)
        counts = conn.execute(text(
            "SELECT COUNT(*), COUNT(*) FILTER (WHERE is_valid) FROM clean_reviews")).one()

    raw["rating"] = pd.to_numeric(raw["rating"], errors="coerce")
    report = _jsonable(team1_checks(raw))
    clean_rows, valid_rows = int(counts[0]), int(counts[1])
    report["clean_rows"] = clean_rows
    report["valid_rows"] = valid_rows
    report["valid_ratio"] = round(valid_rows / clean_rows, 3) if clean_rows else 0.0

    problems = []
    if report["row_count"] < MIN_RAW_ROWS:
        problems.append(f"raw_reviews has {report['row_count']} rows")
    if valid_rows == 0:
        problems.append("no valid rows in clean_reviews")
    elif report["valid_ratio"] < MIN_VALID_RATIO:
        problems.append(f"only {report['valid_ratio']:.0%} of clean rows are valid")
    if problems:
        raise DataQualityError("; ".join(problems) + f" | report: {report}")
    return report

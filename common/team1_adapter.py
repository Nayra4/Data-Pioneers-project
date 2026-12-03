"""
Adapter between the Airflow DAG and Team 1's code (owner: Team 3).

Team 1's functions are used as they are; this file only wraps them so they
fit the DAG contract (engine in, JSON-serializable result out, quality
problems raise). Team 1 code is NOT modified.

    ingest        -> ingestion.run.run_ingestion()
    clean         -> processing.cleaning_pipeline.run_cleaning()
    quality_check -> quality.checks.validate_quality(...)  <- raises DataQualityError
"""
from __future__ import annotations

import json
import logging
import os

import pandas as pd
from sqlalchemy import inspect, text

from quality.checks import DataQualityError, validate_quality  # noqa: F401  (DataQualityError re-exported)

log = logging.getLogger(__name__)

# quality thresholds (override from .env)
MIN_RAW_ROWS = int(os.getenv("QC_MIN_RAW_ROWS", 1))
MIN_VALID_RATIO = float(os.getenv("QC_MIN_VALID_RATIO", 0.5))

# counts from clean_reviews that the checks need
CLEAN_STATS_SQL = """
SELECT COUNT(*)                                                              AS clean_rows,
       COUNT(*) FILTER (WHERE is_valid)                                      AS valid_rows,
       COUNT(*) FILTER (WHERE is_valid
                        AND (clean_text IS NULL OR btrim(clean_text) = ''))  AS empty_valid_text,
       COUNT(*) - COUNT(DISTINCT review_id)                                  AS duplicate_ids
FROM clean_reviews
"""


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


def run_quality_checks(engine) -> dict:
    """Run Team 1's checks; raise DataQualityError if the data is not usable."""
    with engine.connect() as conn:
        raw = pd.read_sql(text("SELECT * FROM raw_reviews"), conn)
        clean = dict(conn.execute(text(CLEAN_STATS_SQL)).mappings().one())

    raw["rating"] = pd.to_numeric(raw["rating"], errors="coerce")

    report = validate_quality(
        raw,
        clean=clean,
        min_raw_rows=MIN_RAW_ROWS,
        min_valid_ratio=MIN_VALID_RATIO,
    )
    log.info("quality ok: %s", report)
    return _jsonable(report)

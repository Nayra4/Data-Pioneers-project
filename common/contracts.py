"""
Function contract between the teams and the Airflow DAG (Team 3).

Every team exposes ONE entry function. The DAG imports it by the path
below and passes a SQLAlchemy Engine. Team 1's functions have their own
signatures, so common/team1_adapter.py wraps them into this contract. Until a team's real function
exists, the DAG falls back to the matching stub in pipeline_stubs/,
so the whole pipeline can run end-to-end from day one.

| Step          | Team | Import path                                | Must do                                         | Returns                           |
|---------------|------|--------------------------------------------|-------------------------------------------------|-----------------------------------|
| ingest        | 1    | ingestion.run.run_ingestion()              | CSV + API + DB  ->  raw_reviews                 | int  rows inserted                |
| clean         | 1    | processing.cleaning_pipeline.run_cleaning()| raw_reviews  ->  clean_reviews                  | (count read from the table)       |
| quality_check | 1    | quality.checks.run_quality_checks(df)      | report; the adapter RAISES on bad data          | dict check results                |
| enrich        | 2    | ai.enrich.run_enrichment                   | clean_reviews -> enriched_reviews / failed_inf. | dict {"enriched": n, "failed": m} |
| aggregate     | 3    | analytics.aggregate.build_sentiment_summary| enriched + clean -> sentiment_summary           | int  summary rows                 |

Rules: functions must be idempotent (safe to re-run), must not hard-code
credentials, and must only process rows not already processed.
"""
from __future__ import annotations

import importlib
import logging
import os
from typing import Callable

log = logging.getLogger(__name__)

STEPS: dict[str, tuple[str, str]] = {
    # Team 1 code is called through common/team1_adapter.py (wraps it, no changes to it)
    "ingest":        ("common.team1_adapter",     "run_ingestion"),
    "clean":         ("common.team1_adapter",     "run_cleaning"),
    "quality_check": ("common.team1_adapter",     "run_quality_checks"),
    "enrich":        ("ai.enrich",                "run_enrichment"),
    "aggregate":     ("analytics.aggregate",      "build_sentiment_summary"),
}

STUBS: dict[str, tuple[str, str]] = {
    "ingest":        ("pipeline_stubs.ingestion_stub", "run_ingestion"),
    "clean":         ("pipeline_stubs.cleaning_stub",  "run_cleaning"),
    "quality_check": ("pipeline_stubs.quality_stub",   "run_quality_checks"),
    "enrich":        ("pipeline_stubs.enrich_stub",    "run_enrichment"),
}


def _import(module: str, func: str) -> Callable:
    return getattr(importlib.import_module(module), func)


def resolve(step: str) -> Callable:
    """Return the real team function for a step, or its stub (see USE_STUBS)."""
    mode = os.getenv("USE_STUBS", "auto").lower()
    module, func = STEPS[step]

    if mode == "true" and step in STUBS:
        log.warning("USE_STUBS=true -> step '%s' uses stub", step)
        return _import(*STUBS[step])

    try:
        fn = _import(module, func)
        log.info("step '%s' -> %s.%s", step, module, func)
        return fn
    except (ImportError, AttributeError) as exc:
        if mode == "false" or step not in STUBS:
            raise
        log.warning("step '%s': %s.%s not available (%s) -> using stub", step, module, func, exc)
        return _import(*STUBS[step])

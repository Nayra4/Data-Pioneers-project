"""
Function contract between the teams and the Airflow DAG (Team 3).

Every team exposes ONE entry function. The DAG imports it by the path
below and passes a SQLAlchemy Engine. Team 1's functions have their own
signatures, so common/team1_adapter.py wraps them into this contract.

| Step          | Team | Import path                                | Must do                                         | Returns                           |
|---------------|------|--------------------------------------------|-------------------------------------------------|-----------------------------------|
| ingest        | 1    | ingestion.run.run_ingestion()              | CSV + API + DB  ->  raw_reviews                 | int  rows inserted                |
| clean         | 1    | processing.cleaning_pipeline.run_cleaning()| raw_reviews  ->  clean_reviews                  | (count read from the table)       |
| quality_check | 1    | quality.checks.validate_quality(...)       | report; RAISES DataQualityError on bad data     | dict check results                |
| enrich        | 2    | ai.enrich.run_enrichment                   | clean_reviews -> enriched_reviews / failed_inf. | dict {"enriched": n, "failed": m} |
| aggregate     | 3    | analytics.aggregate.build_sentiment_summary| enriched + clean -> sentiment_summary           | int  summary rows                 |

Rules: functions must be idempotent (safe to re-run), must not hard-code
credentials, and must only process rows not already processed.

Stubs: pipeline_stubs/ holds fake versions of some steps, for a demo run
without the real code. They are NEVER used automatically. If a real module
cannot be imported the step fails with a clear error; using a stub takes an
explicit `USE_STUBS=true`, and the fake output is logged and marked
(enrich stub: model_name = 'stub-rating-heuristic').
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

STUB_BANNER = (
    "\n" + "!" * 78 +
    "\n!! USE_STUBS=true -> step '%s' runs the FAKE stub %s.%s"
    "\n!! Its output is NOT model output (enrich writes model_name='stub-rating-heuristic')."
    "\n" + "!" * 78
)


def _import(module: str, func: str) -> Callable:
    return getattr(importlib.import_module(module), func)


def resolve(step: str) -> Callable:
    """Return the real team function for a step, or its stub if USE_STUBS=true.

    USE_STUBS=auto (default): real code only. If the module can't be imported
    the step fails with a message saying what to install - it never falls back
    to fake data silently.
    USE_STUBS=false: same as auto.
    USE_STUBS=true : stubs for the steps that have one (loud warning); a step
                     with no stub (aggregate) runs its real code.
    """
    mode = os.getenv("USE_STUBS", "auto").strip().lower()
    if mode not in ("auto", "false", "true"):
        raise ValueError(f"USE_STUBS={mode!r} is not valid; use auto, true or false")

    module, func = STEPS[step]

    if mode == "true":
        if step in STUBS:
            stub = STUBS[step]
            log.error(STUB_BANNER, step, stub[0], stub[1])
            return _import(*stub)
        log.warning(
            "USE_STUBS=true but step '%s' has no stub: running the real %s.%s", step, module, func
        )

    try:
        fn = _import(module, func)
    except (ImportError, AttributeError) as exc:
        raise RuntimeError(
            f"step '{step}': cannot load the real code {module}.{func} ({type(exc).__name__}: {exc}). "
            "Install what it needs (for enrich: CPU torch + requirements/ai.txt), or run with fake "
            "data on purpose by setting USE_STUBS=true."
        ) from exc

    log.info("step '%s' -> %s.%s", step, module, func)
    return fn

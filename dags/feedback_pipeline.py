"""
feedback_pipeline  -  Project 7, AI-Enhanced Customer Feedback Data Pipeline
Owner: Team 3 (orchestration)

    ingest -> clean -> quality_check -> enrich -> aggregate

Each task calls ONE function owned by a team (see common/contracts.py).
If a team's module isn't merged yet, the matching stub is used, so the
DAG always runs end-to-end. quality_check raises on bad data, which
stops enrich/aggregate from running on broken input.

Runs daily at 02:00 Cairo time, and can be triggered manually from the UI.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

import pendulum
from airflow.decorators import dag, task

log = logging.getLogger("feedback_pipeline")

DEFAULT_ARGS = {
    "owner": "team3",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=10),
    "execution_timeout": timedelta(minutes=60),
}


def _run_step(step: str):
    """Resolve the team function, run it with the shared engine, log timing + result."""
    # imported inside the task so the scheduler parses the DAG fast
    from common.contracts import resolve
    from common.db import get_engine

    fn = resolve(step)
    log.info("[%s] running %s.%s", step, fn.__module__, fn.__name__)
    started = time.monotonic()
    result = fn(get_engine())
    log.info("[%s] done in %.1fs -> %s", step, time.monotonic() - started, result)
    return {"step": step, "function": f"{fn.__module__}.{fn.__name__}", "result": result}


@dag(
    dag_id="feedback_pipeline",
    description="Customer feedback ETL + Hugging Face sentiment enrichment",
    schedule="0 2 * * *",
    start_date=pendulum.datetime(2026, 11, 1, tz="Africa/Cairo"),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["project7", "etl", "sentiment"],
    doc_md=__doc__,
)
def feedback_pipeline():

    @task(task_id="ingest")
    def ingest():
        """Team 1: CSV + API + DB -> raw_reviews"""
        return _run_step("ingest")

    @task(task_id="clean")
    def clean():
        """Team 1: validate, dedup, normalize -> clean_reviews"""
        return _run_step("clean")

    @task(task_id="quality_check", retries=0)
    def quality_check():
        """Team 1: fail the run if data is bad (no retries: bad data won't fix itself)"""
        return _run_step("quality_check")

    @task(task_id="enrich", retries=1, execution_timeout=timedelta(hours=2))
    def enrich():
        """Team 2: sentiment + confidence -> enriched_reviews / failed_inference"""
        return _run_step("enrich")

    @task(task_id="aggregate")
    def aggregate():
        """Team 3: rebuild sentiment_summary for the dashboard"""
        return _run_step("aggregate")

    ingest() >> clean() >> quality_check() >> enrich() >> aggregate()


feedback_pipeline()

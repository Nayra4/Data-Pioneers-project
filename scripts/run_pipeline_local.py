"""
Run the same 5 steps as the Airflow DAG, in order, without Airflow.
Handy for quick tests against the Docker PostgreSQL (localhost:5432).

    Needs the mock API running for Team 1's ingestion:
        uvicorn mock_api.main:app --port 8000

    python scripts/run_pipeline_local.py            # all steps
    python scripts/run_pipeline_local.py --reset    # truncate tables first
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from common.contracts import resolve  # noqa: E402
from common.db import apply_schema, get_engine  # noqa: E402

ORDER = ["ingest", "clean", "quality_check", "enrich", "aggregate"]
TABLES = "sentiment_summary, failed_inference, enriched_reviews, clean_reviews, raw_reviews"

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()

    engine = get_engine()
    apply_schema(engine)
    if args.reset:
        with engine.begin() as c:
            c.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        print("tables truncated")

    for step in ORDER:
        fn = resolve(step)
        t = time.monotonic()
        out = fn(engine)
        print(f"{step:<14} {fn.__module__:<35} {time.monotonic() - t:6.2f}s  -> {out}")

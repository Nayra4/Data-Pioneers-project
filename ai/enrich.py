"""
Team 2 — the ONE function the Airflow DAG calls (task `enrich`).

    from ai.enrich import run_enrichment
    run_enrichment(engine)  ->  {"enriched": 1200, "failed": 3, ...}

Reads   clean_reviews (is_valid, not yet in enriched_reviews)
Writes  enriched_reviews  (review_id, sentiment, confidence, model_name, processed_at)
        failed_inference  (review_id, error_message, attempts, failed_at)

- Idempotent: only pending reviews are processed; inserts use ON CONFLICT DO NOTHING.
- Commits every ENRICH_CHUNK_SIZE rows, so a crash mid-run keeps finished work.
- A review that fails after all retries goes to failed_inference and does NOT
  fail the task. Next run retries it (RETRY_FAILED=true); on success its
  failed_inference row is removed, on failure its attempts are accumulated
  (given up after INFERENCE_MAX_TOTAL_ATTEMPTS).
- The task itself fails only if the model can't load or the DB is down
  (then Airflow's task retries kick in). A missing torch/transformers is a
  hard failure with a message - it never turns into fake sentiment.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text

from ai.config import AIConfig, get_config

log = logging.getLogger(__name__)

PENDING_SQL = """
SELECT c.review_id, c.clean_text,
       COALESCE(f.attempts, 0) AS prev_attempts
FROM clean_reviews c
LEFT JOIN (SELECT review_id, MAX(attempts) AS attempts
           FROM failed_inference GROUP BY review_id) f ON f.review_id = c.review_id
WHERE c.is_valid
  AND NOT EXISTS (SELECT 1 FROM enriched_reviews e WHERE e.review_id = c.review_id)
  {failed_filter}
ORDER BY c.review_id
{limit}
"""

INSERT_ENRICHED = text("""
INSERT INTO enriched_reviews (review_id, sentiment, confidence, model_name, processed_at)
VALUES (:review_id, :sentiment, :confidence, :model_name, :processed_at)
ON CONFLICT (review_id) DO NOTHING
""")
DELETE_FAILED = text("DELETE FROM failed_inference WHERE review_id = :review_id")
INSERT_FAILED = text("""
INSERT INTO failed_inference (review_id, error_message, attempts, failed_at)
VALUES (:review_id, :error_message, :attempts, :failed_at)
""")


def _load_model(cfg: AIConfig):
    """Load the HF model. Fails loudly: a missing torch must never become fake data."""
    try:
        from ai.sentiment import SentimentModel
    except ImportError as exc:
        raise RuntimeError(
            "The sentiment model needs torch + transformers: "
            "pip install torch --index-url https://download.pytorch.org/whl/cpu "
            "&& pip install -r requirements/ai.txt "
            "For a demo run with fake sentiment on purpose, set USE_STUBS=true "
            "(the stub writes model_name='stub-rating-heuristic')."
        ) from exc
    return SentimentModel.load(cfg=cfg)


def load_pending(engine, cfg: AIConfig) -> pd.DataFrame:
    sql = PENDING_SQL.format(
        failed_filter=(f"AND COALESCE(f.attempts, 0) < {int(cfg.max_total_attempts)}"
                       if cfg.retry_failed else "AND f.review_id IS NULL"),
        limit=f"LIMIT {int(cfg.run_limit)}" if cfg.run_limit > 0 else "",
    )
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn)


def run_enrichment(engine, model: "SentimentModel | None" = None, cfg: AIConfig | None = None) -> dict:
    cfg = cfg or get_config()
    started = time.monotonic()
    pending = load_pending(engine, cfg)
    if pending.empty:
        log.info("nothing to enrich")
        return {"enriched": 0, "failed": 0, "model": model.model_name if model else cfg.model_name,
                "seconds": 0.0}

    model = model or _load_model(cfg)
    model_name = model.model_name
    enriched = failed = 0
    log.info("enriching %d reviews with %s", len(pending), model_name)

    for start in range(0, len(pending), cfg.chunk_size):
        chunk = pending.iloc[start:start + cfg.chunk_size]
        preds = model.predict(chunk["clean_text"].tolist())
        now = datetime.now(timezone.utc)

        ok_rows, fail_rows, cleared = [], [], []
        for (_, row), p in zip(chunk.iterrows(), preds):
            if p.ok:
                ok_rows.append({"review_id": row.review_id, "sentiment": p.sentiment,
                                "confidence": p.confidence, "model_name": model_name,
                                "processed_at": now})
                if row.prev_attempts:
                    cleared.append({"review_id": row.review_id})
            else:
                fail_rows.append({"review_id": row.review_id, "error_message": p.error,
                                  "attempts": int(row.prev_attempts) + cfg.max_attempts,
                                  "failed_at": now})

        with engine.begin() as conn:  # one transaction per chunk
            if ok_rows:
                conn.execute(INSERT_ENRICHED, ok_rows)
            if cleared:
                conn.execute(DELETE_FAILED, cleared)
            if fail_rows:
                conn.execute(DELETE_FAILED, [{"review_id": r["review_id"]} for r in fail_rows])
                conn.execute(INSERT_FAILED, fail_rows)

        enriched += len(ok_rows)
        failed += len(fail_rows)
        log.info("chunk %d-%d: %d ok, %d failed", start, start + len(chunk), len(ok_rows), len(fail_rows))

    secs = round(time.monotonic() - started, 2)
    return {
        "enriched": enriched,
        "failed": failed,
        "model": model_name,
        "seconds": secs,
        "reviews_per_sec": round(len(pending) / secs, 1) if secs else None,
    }

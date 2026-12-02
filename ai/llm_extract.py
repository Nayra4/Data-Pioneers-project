"""
Team 2 — OPTIONAL extension: structured extraction with a local LLM.

For each review, a free local model (Ollama, via LangChain) returns:
    product, issue_type, complaint, requested_action

Not part of the main DAG. Run it on its own when you want it:

    ollama pull llama3.2:3b                     # once, on the machine running Ollama
    pip install langchain langchain-ollama
    python -m ai.llm_extract --limit 50         # from the project root

Results go to the table review_insights (Team 2 owned, created here, outside
the shared contract). Only negative reviews are processed by default: they're
the ones that carry complaints.
"""
from __future__ import annotations

import argparse
import logging
import os
from datetime import datetime, timezone
from typing import Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import text

log = logging.getLogger(__name__)

IssueType = Literal["quality", "delivery", "size_fit", "price", "customer_service",
                    "not_as_described", "missing_parts", "other", "none"]


class ReviewInsight(BaseModel):
    product: Optional[str] = Field(None, description="Product mentioned, short (e.g. 'headphones')")
    issue_type: IssueType = Field("none", description="Main problem category; 'none' if no problem")
    complaint: Optional[str] = Field(None, description="The complaint in max 15 words, or null")
    requested_action: Optional[str] = Field(
        None, description="What the customer wants (refund, replacement, ...), or null if not stated")


PROMPT = (
    "You extract structured data from one customer review. "
    "Use only what the review says; use null when something is not stated.\n\n"
    "Review: {review}"
)

DDL = """
CREATE TABLE IF NOT EXISTS review_insights (
    review_id         TEXT PRIMARY KEY,
    product           TEXT,
    issue_type        TEXT,
    complaint         TEXT,
    requested_action  TEXT,
    llm_model         TEXT NOT NULL,
    extracted_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

UPSERT = text("""
INSERT INTO review_insights (review_id, product, issue_type, complaint, requested_action, llm_model, extracted_at)
VALUES (:review_id, :product, :issue_type, :complaint, :requested_action, :llm_model, :extracted_at)
ON CONFLICT (review_id) DO UPDATE SET
    product = EXCLUDED.product, issue_type = EXCLUDED.issue_type, complaint = EXCLUDED.complaint,
    requested_action = EXCLUDED.requested_action, llm_model = EXCLUDED.llm_model,
    extracted_at = EXCLUDED.extracted_at
""")


def build_llm(model: str | None = None, base_url: str | None = None):
    """LangChain runnable that returns a ReviewInsight. Imports are lazy (optional deps)."""
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_ollama import ChatOllama

    llm = ChatOllama(model=model or os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
                     base_url=base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
                     temperature=0)
    return ChatPromptTemplate.from_template(PROMPT) | llm.with_structured_output(ReviewInsight)


def extract_one(chain, review: str) -> ReviewInsight:
    result = chain.invoke({"review": review})
    return result if isinstance(result, ReviewInsight) else ReviewInsight.model_validate(result)


def run_extraction(engine, chain=None, limit: int = 100, sentiment: str | None = "negative",
                   llm_model: str | None = None) -> dict:
    chain = chain or build_llm(llm_model)
    llm_model = llm_model or os.getenv("OLLAMA_MODEL", "llama3.2:3b")
    with engine.begin() as conn:
        conn.exec_driver_sql(DDL)
    where = "AND e.sentiment = :sentiment" if sentiment else ""
    with engine.connect() as conn:
        df = pd.read_sql(text(f"""
            SELECT c.review_id, c.clean_text
            FROM clean_reviews c JOIN enriched_reviews e USING (review_id)
            WHERE NOT EXISTS (SELECT 1 FROM review_insights i WHERE i.review_id = c.review_id) {where}
            ORDER BY e.processed_at DESC LIMIT :limit"""), conn,
            params={"limit": limit, "sentiment": sentiment})

    rows, failed = [], 0
    for r in df.itertuples():
        try:
            ins = extract_one(chain, r.clean_text)
            rows.append({"review_id": r.review_id, **ins.model_dump(), "llm_model": llm_model,
                         "extracted_at": datetime.now(timezone.utc)})
        except Exception as exc:  # optional feature: log and move on
            failed += 1
            log.warning("extraction failed for %s: %s", r.review_id, exc)
    if rows:
        with engine.begin() as conn:
            conn.execute(UPSERT, rows)
    return {"extracted": len(rows), "failed": failed}


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from common.db import get_engine

    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--all-sentiments", action="store_true")
    a = ap.parse_args()
    print(run_extraction(get_engine(), limit=a.limit, sentiment=None if a.all_sentiments else "negative"))

"""Team 2 settings — everything can be overridden from .env (no code changes)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def _float_or_none(name: str) -> float | None:
    v = os.getenv(name, "").strip()
    return float(v) if v else None


@dataclass(frozen=True)
class AIConfig:
    # Chosen model (see notebooks/model_eval.ipynb). 3 classes -> matches the schema.
    model_name: str = field(default_factory=lambda: os.getenv(
        "SENTIMENT_MODEL", "cardiffnlp/twitter-roberta-base-sentiment-latest"))
    max_length: int = field(default_factory=lambda: _int("MAX_TOKENS", 512))       # truncation
    batch_size: int = field(default_factory=lambda: _int("INFERENCE_BATCH_SIZE", 32))
    chunk_size: int = field(default_factory=lambda: _int("ENRICH_CHUNK_SIZE", 512))  # rows per DB commit
    max_attempts: int = field(default_factory=lambda: _int("INFERENCE_MAX_ATTEMPTS", 3))
    retry_wait_seconds: float = field(default_factory=lambda: float(os.getenv("INFERENCE_RETRY_WAIT", 1)))
    # rows per DAG run; 0 = everything pending
    run_limit: int = field(default_factory=lambda: _int("ENRICH_RUN_LIMIT", 0))
    # retry reviews that already sit in failed_inference
    retry_failed: bool = field(default_factory=lambda: os.getenv("RETRY_FAILED", "true").lower() == "true")
    # stop retrying a review once its total attempts across runs reach this
    max_total_attempts: int = field(default_factory=lambda: _int("INFERENCE_MAX_TOTAL_ATTEMPTS", 9))
    # 2-class models only: if top score < threshold -> "neutral". Empty = disabled.
    neutral_threshold: float | None = field(default_factory=lambda: _float_or_none("NEUTRAL_THRESHOLD"))
    torch_threads: int = field(default_factory=lambda: _int("TORCH_THREADS", 0))   # 0 = torch default


def get_config() -> AIConfig:
    return AIConfig()

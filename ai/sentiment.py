"""
Team 2 — model loading, tokenization and batch inference.

    from ai.sentiment import SentimentModel
    model = SentimentModel.load()                     # cached, loads once per process
    model.predict(["great product", "broke after a day"])
    -> [Prediction(sentiment='positive', confidence=0.97, error=None), ...]

- Tokenization: truncation to MAX_TOKENS (512), padding per batch.
- Inference: batches of INFERENCE_BATCH_SIZE on CPU, torch.inference_mode().
- Labels from any model are mapped to: positive / negative / neutral.
- Failures: a failing batch is retried (tenacity). If it still fails, each
  text in it is retried on its own, so one bad review can't sink 31 good
  ones. Texts that still fail come back with .error set (never raised).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Iterable, Sequence

import torch
from tenacity import Retrying, stop_after_attempt, wait_exponential
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ai.config import AIConfig, get_config

log = logging.getLogger(__name__)

# label names used by common HF sentiment models -> our 3 classes
_LABEL_MAP = {
    "positive": "positive", "pos": "positive", "label_2": "positive",
    "negative": "negative", "neg": "negative", "label_0": "negative",
    "neutral": "neutral", "neu": "neutral", "label_1": "neutral",
    # nlptown 1-5 stars
    "1 star": "negative", "2 stars": "negative", "3 stars": "neutral",
    "4 stars": "positive", "5 stars": "positive",
}
VALID = {"positive", "negative", "neutral"}


@dataclass
class Prediction:
    sentiment: str | None
    confidence: float | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def normalize_label(raw: str) -> str:
    key = str(raw).strip().lower()
    if key not in _LABEL_MAP:
        raise ValueError(f"unknown model label '{raw}' — add it to _LABEL_MAP")
    return _LABEL_MAP[key]


def batched(items: Sequence, size: int) -> Iterable[Sequence]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


class SentimentModel:
    _cache: dict[str, "SentimentModel"] = {}

    def __init__(self, model_name: str, cfg: AIConfig):
        self.cfg = cfg
        self.model_name = model_name
        t = time.monotonic()
        if cfg.torch_threads:
            torch.set_num_threads(cfg.torch_threads)
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
        self.model.eval()
        self.id2label = {int(k): normalize_label(v) for k, v in self.model.config.id2label.items()}
        self.n_classes = len(set(self.id2label.values()))
        # never exceed what the model itself supports
        model_max = getattr(self.tokenizer, "model_max_length", cfg.max_length) or cfg.max_length
        self.max_length = min(cfg.max_length, model_max if model_max < 100_000 else cfg.max_length)
        log.info("loaded %s (%d classes, max_length=%d) in %.1fs",
                 model_name, self.n_classes, self.max_length, time.monotonic() - t)

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, model_name: str | None = None, cfg: AIConfig | None = None) -> "SentimentModel":
        cfg = cfg or get_config()
        name = model_name or cfg.model_name
        if name not in cls._cache:
            cls._cache[name] = cls(name, cfg)
        return cls._cache[name]

    # ------------------------------------------------------------- inference
    def _infer(self, texts: Sequence[str]) -> list[Prediction]:
        enc = self.tokenizer(list(texts), truncation=True, max_length=self.max_length,
                             padding=True, return_tensors="pt")
        with torch.inference_mode():
            probs = torch.softmax(self.model(**enc).logits, dim=-1)
        conf, idx = probs.max(dim=-1)
        out = []
        for c, i in zip(conf.tolist(), idx.tolist()):
            label = self.id2label[i]
            if self.n_classes == 2 and self.cfg.neutral_threshold and c < self.cfg.neutral_threshold:
                label = "neutral"
            out.append(Prediction(label, round(float(c), 4)))
        return out

    def _retrying(self) -> Retrying:
        w = self.cfg.retry_wait_seconds
        return Retrying(stop=stop_after_attempt(self.cfg.max_attempts),
                        wait=wait_exponential(multiplier=w, min=0, max=max(w * 8, 0)),
                        reraise=True)

    def _infer_with_retry(self, texts: Sequence[str]) -> list[Prediction]:
        return self._retrying()(self._infer, texts)

    def predict(self, texts: Sequence[str | None]) -> list[Prediction]:
        """Predict every text. Never raises for a single bad text."""
        results: list[Prediction] = [None] * len(texts)  # type: ignore[list-item]
        good_idx = []
        for i, t in enumerate(texts):
            if t is None or not str(t).strip():
                results[i] = Prediction(None, None, "empty text")
            else:
                good_idx.append(i)

        for chunk in batched(good_idx, self.cfg.batch_size):
            batch = [str(texts[i]) for i in chunk]
            try:
                for i, p in zip(chunk, self._infer_with_retry(batch)):
                    results[i] = p
            except Exception as exc:  # whole batch failed -> isolate the bad text(s)
                log.warning("batch of %d failed after %d attempts (%s); retrying one by one",
                            len(batch), self.cfg.max_attempts, exc)
                for i in chunk:
                    try:
                        results[i] = self._infer_with_retry([str(texts[i])])[0]
                    except Exception as one_exc:
                        results[i] = Prediction(None, None, f"{type(one_exc).__name__}: {one_exc}"[:1000])
        return results

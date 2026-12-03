"""Team 2 tests. Run: pytest tests/test_ai.py   (DB tests skip if Postgres isn't reachable)"""
import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from ai.config import AIConfig  # noqa: E402
from ai.enrich import run_enrichment  # noqa: E402
from ai.sentiment import Prediction, batched, normalize_label  # noqa: E402


@pytest.mark.parametrize("raw,expected", [
    ("POSITIVE", "positive"), ("Negative", "negative"), ("neutral", "neutral"),
    ("LABEL_0", "negative"), ("5 stars", "positive"), ("1 star", "negative"), ("3 stars", "neutral"),
])
def test_normalize_label(raw, expected):
    assert normalize_label(raw) == expected


def test_unknown_label_is_loud():
    with pytest.raises(ValueError):
        normalize_label("joy")


def test_batched():
    assert [list(b) for b in batched([1, 2, 3, 4, 5], 2)] == [[1, 2], [3, 4], [5]]


class FakeModel:
    """Same interface as SentimentModel; fails on texts containing 'boom'."""
    model_name = "fake-model"

    def predict(self, texts):
        return [Prediction(None, None, "RuntimeError: boom") if "boom" in (t or "")
                else Prediction("positive", 0.9) for t in texts]


@pytest.fixture
def engine():
    from sqlalchemy import text
    from common.db import apply_schema, get_engine
    eng = get_engine()
    try:
        apply_schema(eng)
    except Exception as exc:
        pytest.skip(f"no database: {exc}")
    with eng.begin() as c:
        c.execute(text("DELETE FROM enriched_reviews WHERE review_id LIKE 'TEST_%'"))
        c.execute(text("DELETE FROM failed_inference WHERE review_id LIKE 'TEST_%'"))
        c.execute(text("DELETE FROM clean_reviews WHERE review_id LIKE 'TEST_%'"))
        c.execute(text("""INSERT INTO clean_reviews (review_id, product_id, category, clean_text, review_date, is_valid)
                          VALUES ('TEST_1','P','C','great','2026-11-01',true),
                                 ('TEST_2','P','C','boom text','2026-11-01',true),
                                 ('TEST_3','P','C','invalid row','2026-11-01',false)"""))
    yield eng
    with eng.begin() as c:
        c.execute(text("DELETE FROM failed_inference WHERE review_id LIKE 'TEST_%'"))
        c.execute(text("DELETE FROM clean_reviews WHERE review_id LIKE 'TEST_%'"))


def test_enrich_writes_ok_and_failed_rows(engine):
    from sqlalchemy import text
    cfg = AIConfig(max_attempts=3, retry_wait_seconds=0)
    run_enrichment(engine, model=FakeModel(), cfg=cfg)
    with engine.connect() as c:
        ok = c.execute(text("SELECT sentiment, model_name FROM enriched_reviews WHERE review_id='TEST_1'")).fetchone()
        bad = c.execute(text("SELECT attempts FROM failed_inference WHERE review_id='TEST_2'")).scalar()
        invalid = c.execute(text("SELECT COUNT(*) FROM enriched_reviews WHERE review_id='TEST_3'")).scalar()
    assert tuple(ok) == ("positive", "fake-model")
    assert bad == 3
    assert invalid == 0
    # second run: TEST_1 not redone, TEST_2 retried -> attempts accumulate
    run_enrichment(engine, model=FakeModel(), cfg=cfg)
    with engine.connect() as c:
        assert c.execute(text("SELECT attempts FROM failed_inference WHERE review_id='TEST_2'")).scalar() == 6

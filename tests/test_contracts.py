"""The DAG must never get fake data by accident. No Airflow, no torch needed.

    pytest tests/test_contracts.py
"""
import pytest

from common import contracts


def test_bad_use_stubs_value_is_rejected(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "yes")
    with pytest.raises(ValueError):
        contracts.resolve("enrich")


def test_auto_uses_the_real_enrich_function(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "auto")
    fn = contracts.resolve("enrich")
    assert fn.__module__ == "ai.enrich"


def test_missing_real_module_fails_instead_of_falling_back(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "auto")
    monkeypatch.setitem(contracts.STEPS, "enrich", ("ai.does_not_exist", "run_enrichment"))
    with pytest.raises(RuntimeError) as err:
        contracts.resolve("enrich")
    assert "USE_STUBS=true" in str(err.value)


def test_stub_needs_an_explicit_use_stubs_true(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "true")
    fn = contracts.resolve("enrich")
    assert fn.__module__ == "pipeline_stubs.enrich_stub"


def test_stub_output_is_marked(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "true")
    assert contracts.resolve("enrich").__module__.startswith("pipeline_stubs")
    from pipeline_stubs.enrich_stub import MODEL_NAME
    assert MODEL_NAME == "stub-rating-heuristic"


def test_step_without_a_stub_runs_the_real_code(monkeypatch):
    """USE_STUBS=true must still complete a run: aggregate has no stub."""
    monkeypatch.setenv("USE_STUBS", "true")
    fn = contracts.resolve("aggregate")
    assert fn.__module__ == "analytics.aggregate"
    assert fn.__name__ == "build_sentiment_summary"


def test_every_step_resolves_with_stubs_on(monkeypatch):
    monkeypatch.setenv("USE_STUBS", "true")
    for step in contracts.STEPS:
        fn = contracts.resolve(step)
        assert callable(fn)

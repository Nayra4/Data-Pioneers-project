"""DAG integrity test (needs apache-airflow installed): pytest tests/"""
import pytest

airflow = pytest.importorskip("airflow")
from airflow.models import DagBag  # noqa: E402


def test_dag_loads_with_correct_order():
    bag = DagBag(dag_folder="dags", include_examples=False)
    assert not bag.import_errors, bag.import_errors
    dag = bag.get_dag("feedback_pipeline")
    order = ["ingest", "clean", "quality_check", "enrich", "aggregate"]
    assert [t.task_id for t in dag.topological_sort()] == order
    for up, down in zip(order, order[1:]):
        assert down in dag.get_task(up).downstream_task_ids

"""Integridad de los DAGs. Requiere Airflow, así que corre en Docker y en CI (no en Windows)."""

from pathlib import Path

import pytest

pytest.importorskip("airflow", reason="Airflow no está instalado en este entorno")

from airflow.dag_processing.dagbag import DagBag

DAGS_DIR = Path(__file__).resolve().parents[1] / "dags"


@pytest.fixture(scope="module")
def dagbag():
    # En Airflow 3.3 DagBag ya no carga los DAGs de ejemplo (no existe include_examples)
    return DagBag(dag_folder=str(DAGS_DIR))


def test_sin_errores_de_importacion(dagbag):
    assert dagbag.import_errors == {}


def test_dags_esperados(dagbag):
    assert set(dagbag.dag_ids) == {"indicadores_diarios", "backfill_indicadores"}


@pytest.mark.parametrize("dag_id", ["indicadores_diarios", "backfill_indicadores"])
def test_reintentos_y_alertas(dagbag, dag_id):
    dag = dagbag.dags[dag_id]
    for t in dag.tasks:
        assert t.retries >= 1, f"{t.task_id} sin reintentos"
        assert t.on_failure_callback, f"{t.task_id} sin alerta de fallo"


def test_orden_de_tareas_diario(dagbag):
    dag = dagbag.dags["indicadores_diarios"]
    assert dag.get_task("cargar_raw").upstream_task_ids == {"extraer_y_validar"}
    assert dag.get_task("dbt_build").upstream_task_ids == {"cargar_raw"}
    assert dag.deadline, "el DAG diario debe tener una Deadline Alert"

"""Tareas compartidas por el DAG diario y el de backfill."""

import os
import re
from datetime import UTC, date, datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import task

from include.alertas import notificar_fallo

ARGS_POR_DEFECTO = {
    "owner": "datos",
    "retries": 3,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "on_failure_callback": notificar_fallo,
}

DBT_DIR = "/opt/airflow/dbt"
DBT_BIN = "/opt/dbt-venv/bin/dbt"


def fuentes_activas() -> list[str]:
    valor = os.environ.get("FUENTES_ACTIVAS", "mindicador")
    return [f.strip() for f in valor.split(",") if f.strip()]


def _config_gcp() -> dict[str, str]:
    return {
        "proyecto": os.environ["GCP_PROJECT_ID"],
        "bucket": os.environ["GCS_BUCKET"],
        "dataset": os.environ.get("BQ_DATASET_RAW", "raw"),
        "ubicacion": os.environ.get("GCP_REGION", "southamerica-west1"),
    }


@task
def extraer_y_validar(fuente: str, ventana: dict, dag_run=None) -> dict:
    """Extrae una fuente, valida el lote y lo deja como Parquet en GCS.

    La ruta depende de la corrida, así que un reintento sobrescribe el mismo archivo.
    """
    from include.calidad import validar_lote
    from include.extractors import extraer_fuente
    from include.gcp import a_parquet, subir_a_gcs

    desde, hasta = date.fromisoformat(ventana["desde"]), date.fromisoformat(ventana["hasta"])
    obs = extraer_fuente(fuente, desde, hasta)
    conteo = validar_lote(obs, [fuente])

    cfg = _config_gcp()
    corrida = re.sub(r"[^A-Za-z0-9_.-]", "_", dag_run.run_id)
    ruta = f"raw/fuente={fuente}/dag={dag_run.dag_id}/{corrida}.parquet"
    uri = subir_a_gcs(a_parquet(obs, datetime.now(UTC)), cfg["bucket"], ruta, cfg["proyecto"])
    return {"fuente": fuente, "uri": uri, "observaciones": conteo[fuente]}


@task
def cargar_raw(resultados: list[dict]) -> int:
    """MERGE de todos los Parquet de la corrida en raw.observaciones."""
    from include.gcp import cargar_a_raw

    cfg = _config_gcp()
    return cargar_a_raw(
        [r["uri"] for r in resultados], cfg["proyecto"], cfg["dataset"], cfg["ubicacion"]
    )


def dbt_build(task_id: str = "dbt_build") -> BashOperator:
    """`dbt build` (seeds, modelos y tests) seguido de la revisión de frescura de la fuente."""
    return BashOperator(
        task_id=task_id,
        bash_command=(
            f"cd {DBT_DIR} && "
            f"{DBT_BIN} build --target prod --profiles-dir . && "
            f"{DBT_BIN} source freshness --target prod --profiles-dir ."
        ),
        env={
            "DBT_TARGET_PATH": "/tmp/dbt/target",
            "DBT_LOG_PATH": "/tmp/dbt/logs",
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        },
        append_env=True,
        retries=1,
    )

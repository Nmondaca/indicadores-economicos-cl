"""Carga diaria de indicadores económicos: extraer → validar → GCS → BigQuery raw → dbt build.

Cada corrida vuelve a pedir una ventana de días hacia atrás (y hacia adelante, porque la UF
se publica por adelantado). Así se recogen las revisiones de las fuentes y los indicadores
mensuales, que se publican con rezago. El MERGE en raw evita duplicados.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pendulum
from airflow.sdk import AsyncCallback, DeadlineAlert, DeadlineReference, Param, dag, task

from include.tareas import (
    ARGS_POR_DEFECTO,
    cargar_raw,
    dbt_build,
    extraer_y_validar,
    fuentes_activas,
)

PLAZO = timedelta(minutes=30)


@dag(
    dag_id="indicadores_diarios",
    schedule="0 20 * * *",
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Santiago"),
    catchup=False,
    max_active_runs=1,
    default_args=ARGS_POR_DEFECTO,
    params={
        "dias_atras": Param(45, type="integer", minimum=1, maximum=400),
        "dias_adelante": Param(40, type="integer", minimum=0, maximum=60),
    },
    deadline=DeadlineAlert(
        reference=DeadlineReference.DAGRUN_QUEUED_AT,
        interval=PLAZO,
        callback=AsyncCallback(
            "include.alertas.alerta_deadline",
            kwargs={"dag_id": "indicadores_diarios", "plazo": str(PLAZO)},
        ),
    ),
    tags=["indicadores", "diario"],
    doc_md=__doc__,
)
def indicadores_diarios():
    @task
    def calcular_ventana(params=None, dag_run=None) -> dict:
        # run_after es un datetime estándar (en UTC), no un objeto de pendulum
        hoy = dag_run.run_after.astimezone(ZoneInfo("America/Santiago")).date()
        return {
            "desde": (hoy - timedelta(days=params["dias_atras"])).isoformat(),
            "hasta": (hoy + timedelta(days=params["dias_adelante"])).isoformat(),
        }

    ventana = calcular_ventana()
    resultados = extraer_y_validar.partial(ventana=ventana).expand(fuente=fuentes_activas())
    cargar_raw(resultados) >> dbt_build()


indicadores_diarios()

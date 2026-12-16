"""Carga histórica de indicadores para un rango de fechas (se ejecuta a mano).

Divide el rango en años para no pedir demasiado en una sola llamada. Como la carga a raw es un
MERGE, se puede volver a ejecutar sobre un rango ya cargado sin duplicar datos.
"""

from datetime import date

import pendulum
from airflow.sdk import Param, dag, task

from include.tareas import (
    ARGS_POR_DEFECTO,
    cargar_raw,
    dbt_build,
    extraer_y_validar,
    fuentes_activas,
)


@dag(
    dag_id="backfill_indicadores",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="America/Santiago"),
    catchup=False,
    max_active_runs=1,
    default_args=ARGS_POR_DEFECTO,
    params={
        "fecha_inicio": Param("2026-01-01", type="string", format="date"),
        "fecha_fin": Param(
            pendulum.today("America/Santiago").to_date_string(), type="string", format="date"
        ),
    },
    tags=["indicadores", "backfill"],
    doc_md=__doc__,
)
def backfill_indicadores():
    @task
    def dividir_en_anios(params=None) -> list[dict]:
        inicio = date.fromisoformat(params["fecha_inicio"])
        fin = date.fromisoformat(params["fecha_fin"])
        if inicio > fin:
            raise ValueError("fecha_inicio debe ser anterior o igual a fecha_fin")
        return [
            {
                "desde": max(inicio, date(anio, 1, 1)).isoformat(),
                "hasta": min(fin, date(anio, 12, 31)).isoformat(),
            }
            for anio in range(inicio.year, fin.year + 1)
        ]

    ventanas = dividir_en_anios()
    # Producto cruzado: una tarea por fuente y año. Se ejecutan de a una para respetar
    # el límite de consultas por segundo del BDE (ver include/extractors/bde.py).
    resultados = extraer_y_validar.override(max_active_tis_per_dagrun=1).expand(
        fuente=fuentes_activas(), ventana=ventanas
    )
    cargar_raw(resultados) >> dbt_build()


backfill_indicadores()

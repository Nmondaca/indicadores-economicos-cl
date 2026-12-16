"""Ejecuta el pipeline sin Airflow: extraer → validar → GCS → MERGE en raw.observaciones.

Usa las mismas funciones que las tareas del DAG. Sirve para probar la carga desde el equipo
y para recargar un rango a mano.

    uv run --env-file .env python scripts/cargar_local.py --desde 2026-01-01
"""

import argparse
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from include.calidad import validar_lote
from include.extractors import extraer_fuente
from include.gcp import a_parquet, cargar_a_raw, subir_a_gcs


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuentes", default=os.environ.get("FUENTES_ACTIVAS", "mindicador"))
    parser.add_argument("--desde", type=date.fromisoformat, default=date(2026, 1, 1))
    parser.add_argument(
        "--hasta", type=date.fromisoformat, default=date.today() + timedelta(days=40)
    )
    args = parser.parse_args()

    proyecto, bucket = os.environ["GCP_PROJECT_ID"], os.environ["GCS_BUCKET"]
    dataset = os.environ.get("BQ_DATASET_RAW", "raw")
    ubicacion = os.environ.get("GCP_REGION", "southamerica-west1")
    corrida = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")

    uris = []
    for fuente in [f.strip() for f in args.fuentes.split(",")]:
        obs = extraer_fuente(fuente, args.desde, args.hasta)
        validar_lote(obs, [fuente])
        ruta = f"raw/fuente={fuente}/dag=cargar_local/{corrida}.parquet"
        uris.append(subir_a_gcs(a_parquet(obs, datetime.now(UTC)), bucket, ruta, proyecto))
        print(f"{fuente:<11} {len(obs):>5} observaciones → {uris[-1]}")

    filas = cargar_a_raw(uris, proyecto, dataset, ubicacion)
    print(f"\nMERGE en {dataset}.observaciones: {filas} filas insertadas o actualizadas")


if __name__ == "__main__":
    main()

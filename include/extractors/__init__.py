"""Extractores de las APIs de indicadores económicos y catálogo de series."""

import csv
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from include.extractors.bde import ClienteBDE
from include.extractors.cmf import ClienteCMF
from include.extractors.mindicador import ClienteMindicador
from include.extractors.modelos import ErrorFuente, Fuente, Observacion

# El catálogo vive en un seed de dbt para que Python y dbt usen la misma fuente de verdad
RUTA_MAPEO = Path(__file__).resolve().parents[2] / "dbt" / "seeds" / "mapeo_series.csv"

__all__ = ["ErrorFuente", "Fuente", "Observacion", "Serie", "cargar_mapeo", "extraer_fuente"]


@dataclass(frozen=True)
class Serie:
    fuente: Fuente
    codigo_origen: str
    indicador_id: str


def cargar_mapeo(ruta: Path = RUTA_MAPEO) -> list[Serie]:
    with ruta.open(encoding="utf-8") as f:
        return [
            Serie(fila["fuente"], fila["codigo_origen"], fila["indicador_id"])
            for fila in csv.DictReader(f)
        ]


def _cliente(fuente: Fuente):
    if fuente == "bde":
        return ClienteBDE(os.environ.get("BDE_TOKEN", ""))
    if fuente == "cmf":
        return ClienteCMF(os.environ.get("CMF_API_KEY", ""))
    return ClienteMindicador()


def extraer_fuente(fuente: Fuente, desde: date, hasta: date, cliente=None) -> list[Observacion]:
    """Extrae todas las series del catálogo para una fuente en el rango [desde, hasta]."""
    cliente = cliente or _cliente(fuente)
    codigos = [s.codigo_origen for s in cargar_mapeo() if s.fuente == fuente]
    obs: list[Observacion] = []
    for codigo in codigos:
        obs.extend(cliente.obtener_serie(codigo, desde, hasta))
    return obs

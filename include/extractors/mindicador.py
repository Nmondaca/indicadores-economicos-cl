"""Cliente de mindicador.cl, API pública sin registro. Se usa como respaldo."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from include.extractors.http import get_json, nuevo_cliente
from include.extractors.modelos import Observacion, en_rango

URL = "https://mindicador.cl/api"
ZONA_CL = ZoneInfo("America/Santiago")


class ClienteMindicador:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client or nuevo_cliente()

    def obtener_serie(self, codigo: str, desde: date, hasta: date) -> list[Observacion]:
        obs: list[Observacion] = []
        for anio in range(desde.year, hasta.year + 1):
            data = get_json(self._client, f"{URL}/{codigo}/{anio}")
            obs.extend(parsear_respuesta(codigo, data))
        return en_rango(obs, desde, hasta)


def parsear_fecha(texto: str) -> date:
    """Las fechas vienen en UTC a medianoche de Chile ('2026-10-27T03:00:00.000Z')."""
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(ZONA_CL).date()


def parsear_respuesta(codigo: str, data: dict) -> list[Observacion]:
    return [
        Observacion(
            fuente="mindicador",
            codigo=codigo,
            fecha=parsear_fecha(item["fecha"]),
            valor=float(item["valor"]),
        )
        for item in data.get("serie", [])
    ]

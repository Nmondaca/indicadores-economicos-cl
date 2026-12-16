"""Cliente de la API de la CMF (api-sbifv3).

Documentación: https://api.cmfchile.cl/documentacion/index.html
"""

from datetime import date

import httpx

from include.extractors.http import get_json, nuevo_cliente
from include.extractors.modelos import ErrorFuente, Observacion, en_rango

URL = "https://api.cmfchile.cl/api-sbifv3/recursos_api"


class ClienteCMF:
    def __init__(self, api_key: str, client: httpx.Client | None = None):
        if not api_key:
            raise ValueError("falta CMF_API_KEY")
        self._api_key = api_key
        self._client = client or nuevo_cliente()

    def obtener_serie(self, recurso: str, desde: date, hasta: date) -> list[Observacion]:
        """`recurso` es el nombre del recurso en la API: uf, dolar, euro, utm, ipc."""
        obs: list[Observacion] = []
        for anio in range(desde.year, hasta.year + 1):
            data = get_json(
                self._client,
                f"{URL}/{recurso}/{anio}",
                params={"apikey": self._api_key, "formato": "json"},
            )
            obs.extend(parsear_respuesta(recurso, data))
        return en_rango(obs, desde, hasta)


def parsear_valor(texto: str) -> float:
    """La CMF usa formato chileno: '39.485,65' → 39485.65."""
    return float(texto.replace(".", "").replace(",", "."))


def parsear_respuesta(recurso: str, data: dict) -> list[Observacion]:
    if "CodigoError" in data:
        # 404: sin datos para el período (p. ej., IPC de un año que aún no se publica)
        if data.get("CodigoHTTP") == 404:
            return []
        raise ErrorFuente(f"CMF {data['CodigoError']}: {data.get('Mensaje')}")
    # La lista viene bajo una llave que depende del recurso: UFs, Dolares, Euros, UTMs, IPCs
    listas = [v for v in data.values() if isinstance(v, list)]
    if len(listas) != 1:
        raise ErrorFuente(f"CMF: respuesta inesperada para {recurso}: {list(data)}")
    return [
        Observacion(
            fuente="cmf",
            codigo=recurso,
            fecha=date.fromisoformat(item["Fecha"]),
            valor=parsear_valor(item["Valor"]),
        )
        for item in listas[0]
    ]

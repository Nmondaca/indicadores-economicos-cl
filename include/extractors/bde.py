"""Cliente de la API BDE del Banco Central de Chile (SieteRestWS).

Documentación: https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/documentacion.html
Términos: máximo 5 consultas por segundo por cuenta; si se excede, el Banco puede suspender
el acceso. El cliente espera `pausa` segundos entre llamadas para quedar bajo ese límite
aunque corran dos DAGs a la vez.
"""

import time
from datetime import date, datetime

import httpx

from include.extractors.http import get_json, nuevo_cliente
from include.extractors.modelos import ErrorFuente, Observacion

URL = "https://si3.bcentral.cl/SieteRestWS/SieteRestWS.ashx"
PAUSA_ENTRE_LLAMADAS = 0.5  # 2 consultas por segundo como máximo


class ClienteBDE:
    def __init__(
        self,
        token: str,
        client: httpx.Client | None = None,
        pausa: float = PAUSA_ENTRE_LLAMADAS,
    ):
        if not token:
            raise ValueError("falta BDE_TOKEN")
        self._token = token
        self._client = client or nuevo_cliente()
        self._pausa = pausa
        self._ultima_llamada = float("-inf")

    def _llamar(self, **params) -> dict:
        espera = self._ultima_llamada + self._pausa - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        self._ultima_llamada = time.monotonic()

        data = get_json(self._client, URL, params={"token": self._token, **params})
        if data.get("Codigo") != 0:
            raise ErrorFuente(f"BDE {data.get('Codigo')}: {data.get('Descripcion')}")
        return data

    def obtener_serie(self, codigo: str, desde: date, hasta: date) -> list[Observacion]:
        data = self._llamar(
            function="GetSeries",
            timeseries=codigo,
            firstdate=desde.isoformat(),
            lastdate=hasta.isoformat(),
        )
        return parsear_serie(codigo, data)

    def buscar_series(self, frecuencia: str) -> list[dict]:
        """Catálogo de series de una frecuencia (DAILY, MONTHLY, QUARTERLY, ANNUAL)."""
        return self._llamar(function="SearchSeries", frequency=frecuencia)["SeriesInfos"]


def parsear_serie(codigo: str, data: dict) -> list[Observacion]:
    obs = (data.get("Series") or {}).get("Obs") or []
    resultado = []
    for o in obs:
        # Los días sin dato vienen con statusCode "ND" y value "NaN"
        if o.get("statusCode") != "OK" or o.get("value") in (None, "", "NaN"):
            continue
        resultado.append(
            Observacion(
                fuente="bde",
                codigo=codigo,
                fecha=datetime.strptime(o["indexDateString"], "%d-%m-%Y").date(),
                valor=float(o["value"]),
            )
        )
    return resultado

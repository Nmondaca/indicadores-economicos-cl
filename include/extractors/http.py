"""Cliente HTTP compartido, con reintentos ante errores transitorios."""

import json
import logging
import time

import httpx

TIMEOUT = httpx.Timeout(30.0, connect=10.0)
ESTADOS_REINTENTABLES = {429, 500, 502, 503, 504}

# httpx registra la URL completa en INFO, y ahí viajan el token del BDE y la API key de la CMF
logging.getLogger("httpx").setLevel(logging.WARNING)


def get_json(
    client: httpx.Client,
    url: str,
    params: dict | None = None,
    intentos: int = 3,
    espera_base: float = 2.0,
) -> dict:
    """GET que devuelve el JSON; reintenta con espera exponencial ante fallos de red o 5xx/429.

    No reintenta otros 4xx: suelen ser errores de credenciales o de parámetros.
    """
    for intento in range(1, intentos + 1):
        try:
            resp = client.get(url, params=params)
            if resp.status_code in ESTADOS_REINTENTABLES and intento < intentos:
                time.sleep(espera_base**intento)
                continue
            # `.text` respeta el charset declarado (el BDE responde en ISO-8859-1)
            return json.loads(resp.text)
        except (httpx.TransportError, ValueError):
            if intento == intentos:
                raise
            time.sleep(espera_base**intento)
    raise RuntimeError("inalcanzable")


def nuevo_cliente() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "indicadores-economicos-cl"})

"""Cliente HTTP compartido, con reintentos ante errores transitorios."""

import contextlib
import json
import logging
import time

import httpx

TIMEOUT = httpx.Timeout(30.0, connect=10.0)
ESTADOS_REINTENTABLES = {429, 500, 502, 503, 504}
ESPERA_MAXIMA = 60.0  # tope para Retry-After y para la espera exponencial

# httpx registra la URL completa en INFO, y ahí viajan el token del BDE y la API key de la CMF
logging.getLogger("httpx").setLevel(logging.WARNING)


class ErrorHTTP(RuntimeError):
    """La fuente respondió con un error HTTP sin cuerpo JSON interpretable.

    El mensaje omite la query string de la URL para no filtrar credenciales en los logs
    (a diferencia de `httpx.HTTPStatusError`, que muestra la URL completa).
    """

    def __init__(self, resp: httpx.Response):
        self.status_code = resp.status_code
        url = resp.request.url.copy_with(query=None)
        super().__init__(f"HTTP {resp.status_code} en {url}")


def _espera(resp: httpx.Response | None, intento: int, espera_base: float) -> float:
    """Espera exponencial; si la fuente envía Retry-After (en segundos), se respeta."""
    espera = espera_base**intento
    # Si falta o viene en formato fecha HTTP, se usa solo la espera exponencial
    if resp is not None:
        with contextlib.suppress(ValueError):
            espera = max(espera, float(resp.headers.get("Retry-After", "")))
    return min(espera, ESPERA_MAXIMA)


def _decodificar(resp: httpx.Response) -> dict:
    # `.text` respeta el charset declarado (el BDE responde en ISO-8859-1)
    try:
        return json.loads(resp.text)
    except ValueError:
        # Una página de error HTML o un cuerpo vacío: mejor un error HTTP claro que uno de JSON
        if resp.is_error:
            raise ErrorHTTP(resp) from None
        raise


def get_json(
    client: httpx.Client,
    url: str,
    params: dict | None = None,
    intentos: int = 3,
    espera_base: float = 2.0,
) -> dict:
    """GET que devuelve el JSON; reintenta con espera exponencial ante fallos de red o 5xx/429.

    No reintenta otros 4xx: suelen ser errores de credenciales o de parámetros, y las APIs
    los informan en el cuerpo JSON (que se devuelve para que cada cliente lo interprete).
    """
    for intento in range(1, intentos + 1):
        resp = None
        try:
            resp = client.get(url, params=params)
            if resp.status_code in ESTADOS_REINTENTABLES and intento < intentos:
                time.sleep(_espera(resp, intento, espera_base))
                continue
            return _decodificar(resp)
        except (httpx.TransportError, ValueError):
            if intento == intentos:
                raise
            time.sleep(_espera(resp, intento, espera_base))
    raise RuntimeError("inalcanzable")


def nuevo_cliente() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "indicadores-economicos-cl"})


class ClienteHTTP:
    """Base de los clientes de las fuentes: cierra la conexión HTTP si la creó él mismo.

    Se puede usar como context manager (`with ClienteBDE(token) as c: ...`).
    """

    def __init__(self, client: httpx.Client | None = None):
        self._propio = client is None
        self._client = client or nuevo_cliente()

    def close(self) -> None:
        if self._propio:
            self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

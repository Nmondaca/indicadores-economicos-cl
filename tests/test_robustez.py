"""Manejo de errores HTTP, cierre de conexiones y alertas que no rompen los callbacks."""

import asyncio
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
import respx

import include.extractors as extractores
from include import alertas
from include.extractors import bde, extraer_fuente, mindicador
from include.extractors.bde import ClienteBDE
from include.extractors.http import ESPERA_MAXIMA, ErrorHTTP
from include.extractors.mindicador import ClienteMindicador

OCT_1, OCT_31 = date(2026, 10, 1), date(2026, 10, 31)


@pytest.fixture
def esperas(monkeypatch):
    registro: list[float] = []
    monkeypatch.setattr("include.extractors.http.time.sleep", registro.append)
    return registro


class TestErroresHTTP:
    @respx.mock
    def test_error_sin_json_no_filtra_el_token(self, esperas):
        ruta = respx.get(bde.URL).respond(status_code=403, text="<html>Forbidden</html>")

        with pytest.raises(ErrorHTTP) as exc:
            ClienteBDE("secreto", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)

        assert exc.value.status_code == 403
        assert "secreto" not in str(exc.value)
        assert ruta.call_count == 1  # un 4xx no se reintenta
        assert esperas == []

    @respx.mock
    def test_5xx_persistente_termina_en_error_http(self, esperas):
        ruta = respx.get(f"{mindicador.URL}/uf/2026").respond(status_code=503, text="")

        with pytest.raises(ErrorHTTP, match="HTTP 503"):
            ClienteMindicador().obtener_serie("uf", OCT_1, OCT_31)

        assert ruta.call_count == 3
        assert len(esperas) == 2

    @respx.mock
    def test_respeta_retry_after_con_tope(self, esperas, fixture_json):
        respx.get(bde.URL).mock(
            side_effect=[
                httpx.Response(429, headers={"Retry-After": "7"}),
                httpx.Response(429, headers={"Retry-After": "3600"}),
                httpx.Response(200, json=fixture_json("bde_dolar.json")),
            ]
        )

        obs = ClienteBDE("tok", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)

        assert len(obs) == 3
        assert esperas == [7.0, ESPERA_MAXIMA]


class TestCierreDeConexiones:
    @respx.mock
    def test_extraer_fuente_cierra_el_cliente_que_crea(self, monkeypatch):
        respx.get(url__startswith=mindicador.URL).respond(json={"serie": []})
        creados: list[ClienteMindicador] = []

        def crear(_fuente):
            creados.append(ClienteMindicador())
            return creados[-1]

        monkeypatch.setattr(extractores, "_cliente", crear)

        extraer_fuente("mindicador", OCT_1, OCT_31)

        assert creados[0]._client.is_closed

    def test_no_cierra_un_cliente_http_ajeno(self):
        with httpx.Client() as http:
            with ClienteMindicador(client=http):
                pass
            assert not http.is_closed


CONTEXTO = {"ti": SimpleNamespace(dag_id="d", task_id="t", try_number=1), "run_id": "r"}


class TestAlertas:
    @respx.mock
    def test_slack_caido_no_rompe_el_callback_de_fallo(self, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.test/x")
        ruta = respx.post("https://hooks.slack.test/x").respond(status_code=500)

        alertas.notificar_fallo(CONTEXTO)

        assert ruta.called

    @respx.mock
    def test_slack_caido_no_rompe_la_alerta_de_plazo(self, monkeypatch):
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.test/x")
        respx.post("https://hooks.slack.test/x").mock(side_effect=httpx.ConnectError("caída"))

        asyncio.run(alertas.alerta_deadline(dag_id="d", plazo="1h"))

    def test_sin_webhook_solo_registra(self, monkeypatch):
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        alertas.notificar_fallo(CONTEXTO)

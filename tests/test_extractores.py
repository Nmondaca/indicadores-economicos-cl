import json
from datetime import date

import httpx
import pytest
import respx

from include.extractors import bde, cmf, mindicador
from include.extractors.bde import ClienteBDE
from include.extractors.cmf import ClienteCMF
from include.extractors.mindicador import ClienteMindicador
from include.extractors.modelos import ErrorFuente

OCT_1, OCT_31 = date(2026, 10, 1), date(2026, 10, 31)


class TestBDE:
    @respx.mock
    def test_parsea_y_descarta_dias_sin_dato(self, fixture_json):
        ruta = respx.get(bde.URL).respond(json=fixture_json("bde_dolar.json"))

        obs = ClienteBDE("tok", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)

        assert [(o.fecha, o.valor) for o in obs] == [
            (date(2026, 10, 1), 985.32),
            (date(2026, 10, 2), 990.10),
            (date(2026, 10, 5), 992.45),
        ]
        assert {o.fuente for o in obs} == {"bde"}
        params = ruta.calls.last.request.url.params
        assert params["token"] == "tok"
        assert params["firstdate"] == "2026-10-01"
        assert params["function"] == "GetSeries"

    @respx.mock
    def test_error_de_credenciales(self, fixture_json):
        respx.get(bde.URL).respond(json=fixture_json("bde_error.json"))
        with pytest.raises(ErrorFuente, match="Invalid username"):
            ClienteBDE("malo", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)

    def test_exige_token(self):
        with pytest.raises(ValueError, match="BDE_TOKEN"):
            ClienteBDE("")

    @respx.mock
    def test_respeta_la_pausa_entre_llamadas(self, fixture_json, monkeypatch):
        esperas = []
        monkeypatch.setattr("include.extractors.bde.time.sleep", esperas.append)
        respx.get(bde.URL).respond(json=fixture_json("bde_dolar.json"))

        cliente = ClienteBDE("tok", pausa=0.5)
        cliente.obtener_serie("A", OCT_1, OCT_31)
        cliente.obtener_serie("B", OCT_1, OCT_31)

        assert len(esperas) == 1
        assert 0 < esperas[0] <= 0.5

    @respx.mock
    def test_lee_respuesta_en_iso_8859_1(self, fixture_json):
        # El BDE declara charset=ISO-8859-1 y manda tildes en ese formato
        cuerpo = json.dumps(fixture_json("bde_dolar.json"), ensure_ascii=False).encode("latin-1")
        respx.get(bde.URL).respond(
            content=cuerpo, headers={"content-type": "application/json; charset=ISO-8859-1"}
        )
        obs = ClienteBDE("tok", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)
        assert len(obs) == 3


class TestCMF:
    @pytest.mark.parametrize(
        ("texto", "esperado"),
        [
            ("41.226,39", 41226.39),
            ("994,29", 994.29),
            ("0,4", 0.4),
            ("-0,2", -0.2),
            ("72.151", 72151),
        ],
    )
    def test_formato_numerico_chileno(self, texto, esperado):
        assert cmf.parsear_valor(texto) == pytest.approx(esperado)

    @respx.mock
    def test_filtra_por_rango(self, fixture_json):
        respx.get(f"{cmf.URL}/uf/2026").respond(json=fixture_json("cmf_uf.json"))

        obs = ClienteCMF("clave").obtener_serie("uf", OCT_1, OCT_31)

        assert [(o.fecha, o.valor) for o in obs] == [
            (date(2026, 10, 27), 41226.39),
            (date(2026, 10, 28), 41231.70),
        ]

    @respx.mock
    def test_api_key_invalida(self, fixture_json):
        respx.get(f"{cmf.URL}/uf/2026").respond(
            status_code=421, json=fixture_json("cmf_error.json")
        )
        with pytest.raises(ErrorFuente, match="API key"):
            ClienteCMF("mala").obtener_serie("uf", OCT_1, OCT_31)

    @respx.mock
    def test_sin_datos_devuelve_vacio(self):
        respx.get(f"{cmf.URL}/ipc/2026").respond(
            status_code=404, json={"CodigoHTTP": 404, "CodigoError": 81, "Mensaje": "Sin datos"}
        )
        assert ClienteCMF("clave").obtener_serie("ipc", OCT_1, OCT_31) == []


class TestMindicador:
    @pytest.mark.parametrize(
        ("texto", "esperado"),
        [
            ("2026-10-27T03:00:00.000Z", date(2026, 10, 27)),  # horario de verano (UTC-3)
            ("2026-08-01T04:00:00.000Z", date(2026, 8, 1)),  # horario de invierno (UTC-4)
        ],
    )
    def test_fecha_en_hora_chilena(self, texto, esperado):
        assert mindicador.parsear_fecha(texto) == esperado

    @respx.mock
    def test_incluye_uf_futura_dentro_del_rango(self, fixture_json):
        respx.get(f"{mindicador.URL}/uf/2026").respond(json=fixture_json("mindicador_uf.json"))

        obs = ClienteMindicador().obtener_serie("uf", OCT_1, date(2026, 11, 30))

        assert [o.fecha for o in obs] == [date(2026, 11, 9), date(2026, 10, 27)]

    @respx.mock
    def test_pide_cada_anio_del_rango(self):
        r25 = respx.get(f"{mindicador.URL}/uf/2025").respond(json={"serie": []})
        r26 = respx.get(f"{mindicador.URL}/uf/2026").respond(json={"serie": []})

        ClienteMindicador().obtener_serie("uf", date(2025, 12, 1), date(2026, 1, 31))

        assert r25.called and r26.called


class TestReintentos:
    @respx.mock
    def test_reintenta_ante_5xx(self, fixture_json):
        respx.get(bde.URL).mock(
            side_effect=[
                httpx.Response(503),
                httpx.ConnectError("caída"),
                httpx.Response(200, json=fixture_json("bde_dolar.json")),
            ]
        )
        obs = ClienteBDE("tok", pausa=0).obtener_serie("F073.TCO.PRE.Z.D", OCT_1, OCT_31)
        assert len(obs) == 3

    @respx.mock
    def test_se_rinde_tras_los_intentos(self):
        respx.get(f"{mindicador.URL}/uf/2026").mock(side_effect=httpx.ConnectError("caída"))
        with pytest.raises(httpx.ConnectError):
            ClienteMindicador().obtener_serie("uf", OCT_1, OCT_31)

import csv
from datetime import UTC, date, datetime

import pyarrow.parquet as pq
import pytest

from include.calidad import LoteInvalido, validar_lote
from include.extractors import RUTA_MAPEO, Observacion, cargar_mapeo, extraer_fuente
from include.gcp import a_parquet

RUTA_INDICADORES = RUTA_MAPEO.parent / "indicadores.csv"


def obs(fuente="mindicador", codigo="uf", dia=1, valor=40000.0):
    return Observacion(fuente=fuente, codigo=codigo, fecha=date(2026, 10, dia), valor=valor)


class TestValidarLote:
    def test_lote_valido_devuelve_conteo(self):
        lote = [obs(dia=1), obs(dia=2), obs(fuente="cmf", dia=1)]
        assert validar_lote(lote, ["mindicador", "cmf"]) == {"mindicador": 2, "cmf": 1}

    def test_falla_si_una_fuente_viene_vacia(self):
        with pytest.raises(LoteInvalido, match="bde"):
            validar_lote([obs()], ["mindicador", "bde"])

    def test_falla_con_duplicados(self):
        with pytest.raises(LoteInvalido, match="duplicadas"):
            validar_lote([obs(valor=1), obs(valor=2)], ["mindicador"])

    def test_rechaza_valores_no_finitos(self):
        with pytest.raises(ValueError, match="finito"):
            obs(valor=float("nan"))


class TestCatalogo:
    def test_mapeo_apunta_a_indicadores_existentes(self):
        with RUTA_INDICADORES.open(encoding="utf-8") as f:
            ids = {fila["indicador_id"] for fila in csv.DictReader(f)}
        assert {s.indicador_id for s in cargar_mapeo()} <= ids

    def test_cada_indicador_tiene_una_sola_serie_por_fuente(self):
        claves = [(s.fuente, s.indicador_id) for s in cargar_mapeo()]
        assert len(claves) == len(set(claves))

    def test_extraer_fuente_pide_todas_las_series_del_catalogo(self):
        pedidas = []

        class ClienteFalso:
            def obtener_serie(self, codigo, desde, hasta):
                pedidas.append(codigo)
                return [obs(codigo=codigo)]

        resultado = extraer_fuente("cmf", date(2026, 10, 1), date(2026, 10, 31), ClienteFalso())

        esperadas = [s.codigo_origen for s in cargar_mapeo() if s.fuente == "cmf"]
        assert pedidas == esperadas
        assert len(resultado) == len(esperadas)


def test_parquet_conserva_tipos(tmp_path):
    ahora = datetime(2026, 10, 27, 23, 0, tzinfo=UTC)
    archivo = tmp_path / "lote.parquet"
    archivo.write_bytes(a_parquet([obs(dia=27, valor=41226.39)], ahora))

    tabla = pq.read_table(archivo)

    assert str(tabla.schema.field("fecha").type) == "date32[day]"
    assert tabla.to_pylist() == [
        {
            "fuente": "mindicador",
            "codigo": "uf",
            "fecha": date(2026, 10, 27),
            "valor": 41226.39,
            "ingestado_en": ahora,
        }
    ]

"""Escritura del lote crudo en Cloud Storage y carga idempotente a BigQuery (raw)."""

import io
import uuid
from datetime import UTC, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
from google.cloud import bigquery, storage

from include.extractors import Observacion

TABLA_RAW = "observaciones"

ESQUEMA_ARROW = pa.schema(
    [
        ("fuente", pa.string()),
        ("codigo", pa.string()),
        ("fecha", pa.date32()),
        ("valor", pa.float64()),
        ("ingestado_en", pa.timestamp("us", tz="UTC")),
    ]
)

MERGE_SQL = """
MERGE `{destino}` AS t
USING `{temporal}` AS s
ON t.fuente = s.fuente AND t.codigo = s.codigo AND t.fecha = s.fecha
WHEN MATCHED AND t.valor != s.valor THEN
  UPDATE SET valor = s.valor, ingestado_en = s.ingestado_en
WHEN NOT MATCHED THEN
  INSERT (fuente, codigo, fecha, valor, ingestado_en)
  VALUES (s.fuente, s.codigo, s.fecha, s.valor, s.ingestado_en)
"""


def a_parquet(obs: list[Observacion], ingestado_en: datetime) -> bytes:
    tabla = pa.Table.from_pylist(
        [{**o.model_dump(), "ingestado_en": ingestado_en} for o in obs], schema=ESQUEMA_ARROW
    )
    buffer = io.BytesIO()
    pq.write_table(tabla, buffer)
    return buffer.getvalue()


def subir_a_gcs(contenido: bytes, bucket: str, ruta: str, proyecto: str) -> str:
    """Sube el archivo y devuelve su URI. Volver a subir a la misma ruta lo reemplaza."""
    blob = storage.Client(project=proyecto).bucket(bucket).blob(ruta)
    blob.upload_from_string(contenido, content_type="application/vnd.apache.parquet")
    return f"gs://{bucket}/{ruta}"


def cargar_a_raw(uris: list[str], proyecto: str, dataset: str, ubicacion: str) -> int:
    """Carga los Parquet a una tabla temporal y hace MERGE en raw.observaciones.

    El MERGE por (fuente, codigo, fecha) hace que reprocesar un día o un rango no duplique
    filas: solo actualiza los valores que cambiaron (revisiones de la fuente).
    Devuelve el número de filas insertadas o actualizadas.
    """
    client = bigquery.Client(project=proyecto, location=ubicacion)
    destino = f"{proyecto}.{dataset}.{TABLA_RAW}"
    temporal = f"{proyecto}.{dataset}._carga_{uuid.uuid4().hex[:12]}"

    client.load_table_from_uri(
        uris,
        temporal,
        job_config=bigquery.LoadJobConfig(source_format=bigquery.SourceFormat.PARQUET),
    ).result()
    try:
        # Si el proceso muere antes del DROP, la tabla expira sola
        tabla = client.get_table(temporal)
        tabla.expires = datetime.now(UTC) + timedelta(hours=6)
        client.update_table(tabla, ["expires"])

        job = client.query(MERGE_SQL.format(destino=destino, temporal=temporal))
        job.result()
        return job.num_dml_affected_rows or 0
    finally:
        client.delete_table(temporal, not_found_ok=True)

# Pipeline de indicadores económicos de Chile

Pipeline ELT diario que consolida en BigQuery los principales indicadores económicos de Chile (dólar observado, euro, UF, UTM, IPC, TPM, Imacec y precio del cobre) desde tres fuentes públicas, con historia, tests de calidad y un dashboard.

**Stack:** Airflow 3.3 · dbt 1.12 · BigQuery · Cloud Storage · Terraform · Docker · GitHub Actions · Python 3.12

---

## Problema

Los indicadores económicos chilenos están repartidos en varias fuentes, cada una con su formato: el Banco Central (API BDE), la CMF y servicios no oficiales como mindicador.cl. Para analizarlos hay que juntarlos, normalizarlos, decidir qué fuente manda cuando difieren y mantener la historia al día, incluidas las **revisiones** que publican las fuentes después.

## Arquitectura

```mermaid
flowchart LR
    subgraph Fuentes
        BDE[API BDE<br/>Banco Central]
        CMF[API CMF]
        MIN[mindicador.cl]
    end
    subgraph Airflow["Airflow 3 (Docker)"]
        EXT[extraer_y_validar<br/>una tarea por fuente]
        LOAD[cargar_raw<br/>MERGE]
        DBT[dbt build<br/>+ source freshness]
    end
    BDE & CMF & MIN --> EXT
    EXT -->|Parquet| GCS[(Cloud Storage<br/>raw)]
    GCS --> LOAD --> RAW[(BigQuery<br/>raw)]
    RAW --> DBT --> MARTS[(BigQuery<br/>marts)]
    MARTS --> LS[Looker Studio]
```

- **Infraestructura** (bucket, datasets, tabla raw, cuentas de servicio e IAM): Terraform, en [`terraform/`](terraform/).
- **Calidad del código**: Ruff, pytest, integridad de DAGs, `terraform validate` y `dbt build` en [GitHub Actions](.github/workflows/ci.yml), con caché de uv y cancelación de corridas obsoletas de la misma rama.

### Flujo diario

1. A las 20:00 (hora de Chile) el DAG `indicadores_diarios` calcula una **ventana móvil**: 45 días hacia atrás y 40 hacia adelante, porque la UF se publica por adelantado.
2. `extraer_y_validar` se ejecuta una vez por fuente (mapeo dinámico). Valida cada dato con Pydantic, revisa duplicados y que la fuente haya respondido, y sube un Parquet a GCS.
3. `cargar_raw` carga los Parquet a una tabla temporal y hace `MERGE` en `raw.observaciones` por (fuente, código, fecha).
4. `dbt_build` construye staging → intermediate → marts, corre los tests y revisa la frescura de la fuente.

El DAG `backfill_indicadores` carga un rango histórico, dividido por año.

## Decisiones técnicas

| Decisión | Por qué | Alternativa descartada |
|---|---|---|
| **ELT**: crudo a GCS y BigQuery, transformaciones en dbt | SQL versionado y testeado; se puede reprocesar desde el dato crudo sin volver a llamar a las APIs | Transformar en Python antes de cargar |
| **Idempotencia** con `MERGE` + ruta fija por corrida + modelo incremental con clave única | Reintentos y re-ejecuciones no duplican datos (verificado: segunda carga = 0 filas nuevas) | `WRITE_APPEND` y deduplicar después |
| **Ventana móvil** en vez de "solo hoy" | Recoge revisiones de las fuentes e indicadores mensuales publicados con rezago | Cargar solo el día de ejecución |
| **Tres fuentes con prioridad** (BDE > CMF > mindicador) | Respaldo ante caídas y control cruzado; el BDE incluye las revisiones del Imacec | Una sola fuente |
| **Un catálogo único** (seed de dbt leído también por Python) | Agregar un indicador = agregar filas a un CSV | Listas separadas en Python y SQL |
| **Sin llaves JSON**: impersonación en local y Workload Identity Federation en CI | Las llaves de cuentas de servicio se filtran con facilidad | Llave JSON en un secreto |
| **LocalExecutor** | Para este volumen, Celery y Redis solo suman RAM | CeleryExecutor del compose oficial |
| **dbt en un entorno virtual propio** dentro de la imagen | Evita conflictos de dependencias con Airflow | Instalar todo en el mismo entorno |
| **Respeto al límite del BDE** (5 consultas/s por cuenta) | Pausa de 0,5 s entre llamadas y backfill sin paralelismo | Llamadas en paralelo |
| **Reintentos solo ante fallos transitorios** (red, 5xx, 429) con espera exponencial y respeto de `Retry-After` (tope 60 s) | Es lo que piden las APIs que limitan tasa; un 4xx (credenciales, parámetros) no se arregla reintentando | Reintentar todo, o ignorar `Retry-After` |
| **Errores HTTP sin credenciales en el mensaje** (`ErrorHTTP` omite la query string) | El token del BDE y la API key de la CMF viajan en la URL; `httpx.HTTPStatusError` la mostraría completa en los logs de Airflow | `raise_for_status()` de httpx |
| **Conexiones HTTP cerradas explícitamente** (clientes como context manager) | Evita sockets abiertos en workers de larga vida; si se inyecta un `httpx.Client` externo, no se cierra | Dejar el cierre al recolector de basura |
| **Alertas que nunca hacen fallar el callback** | Si Slack está caído, el error original de la tarea debe seguir visible; el fallo de notificación queda como advertencia sin la URL del webhook | Propagar la excepción del webhook |

## Modelo de datos

```
raw.observaciones  →  stg_bde__series ┐
                      stg_cmf__indicadores ├→ int_observaciones_mapeadas → int_indicadores_unificados
                      stg_mindicador__indicadores ┘            │                     │
                                                    (comparación de fuentes)  fct_indicadores_diarios
                                                                                      │
                                       fct_indicadores_mensuales  ←───────────────────┤
                                       rpt_indicadores_dashboard  ←───────────────────┘
dim_indicador · dim_fecha (con feriados de Chile)
```

| Tabla | Grano / contenido |
|---|---|
| `fct_indicadores_diarios` | Un indicador por día: valor, fuente elegida, n.º de fuentes que lo informaron. Incremental, particionada por mes |
| `fct_indicadores_mensuales` | Indicador × mes: promedio, mínimo, máximo, último valor, variación mensual e interanual (% en niveles, puntos en tasas) |
| `rpt_indicadores_dashboard` | Fuente del dashboard: nombres legibles, IPC acumulado en el año y marca del último valor |
| `dim_indicador` | Nombre, unidad, frecuencia, tipo (nivel/tasa), rango aceptado y fuentes |
| `dim_fecha` | Calendario con fin de semana, feriados y días hábiles |

Documentación completa de dbt (modelos, columnas y linaje): [`docs/dbt_docs.html`](docs/dbt_docs.html). Descárgala y ábrela en el navegador.

## Calidad y tests

- **Extracción:** modelo Pydantic (tipos, fechas y valores finitos) y validación del lote (fuentes vacías, duplicados).
- **dbt:** 36 tests de datos y 2 unit tests:
  - `unique`, `not_null`, `relationships` y `accepted_values`
  - `valores_dentro_de_rango`: cada indicador dentro de su rango aceptado
  - `fuentes_concuerdan` (aviso): diferencias entre fuentes por sobre el redondeo
  - unit tests de las variaciones (% vs. puntos) y del IPC acumulado
  - frescura de la fuente: aviso a los 2 días y error a los 4
- **Python:** 40 tests con pytest (35 fuera de Airflow + 5 de integridad de DAGs, que corren en la imagen de Airflow). Cubren los extractores con respuestas simuladas copiadas del formato real (errores, reintentos, `Retry-After`, codificación ISO-8859-1), que los errores no filtren credenciales, el cierre de conexiones, las alertas, el catálogo y el Parquet.

## Cómo ejecutarlo

**Requisitos:** Docker Desktop (4 GB de RAM o más), [uv](https://docs.astral.sh/uv/), Terraform ≥ 1.6, Google Cloud SDK, un proyecto de GCP, un token de la [API BDE](https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/index.htm) y una API key de la [CMF](https://api.cmfchile.cl/).

```bash
# 1. Entorno local y credenciales
uv sync
cp .env.example .env            # completar; el token del BDE va entre comillas simples
gcloud auth login

# 2. Infraestructura
cd terraform && cp terraform.tfvars.example terraform.tfvars   # completar
terraform init && terraform plan && terraform apply
cd ..
gcloud auth application-default login \
  --impersonate-service-account=$(terraform -chdir=terraform output -raw sa_pipeline)

# 3. Probar las fuentes sin GCP, y cargar sin Airflow
uv run --env-file .env python scripts/extraer_local.py --fuentes bde,cmf,mindicador
uv run --env-file .env python scripts/cargar_local.py

# 4. Airflow
docker compose up -d --build    # UI en http://localhost:8080 (airflow / airflow)
```

Tests y calidad:

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest                                            # extractores, calidad y catálogo
docker compose run --rm airflow-cli python -m pytest tests   # incluye integridad de DAGs
cd dbt && uv run --env-file ../.env dbt build --profiles-dir .
```

## Resultados

Primera carga de 2026: **3.083 observaciones** de 3 fuentes en `raw`, que se consolidan en **1.173 filas** de `fct_indicadores_diarios` (8 indicadores). El BDE y la CMF coinciden en el 100% de los días comparables. mindicador va un día atrasado y no recoge las revisiones del Imacec, que el test `fuentes_concuerdan` detecta como aviso.

**Dashboard:** *(enlace pendiente; ver [`docs/dashboard.md`](docs/dashboard.md))*

## Próximos pasos

- Alertas reales a Slack o correo (los callbacks ya existen; falta el webhook).
- Detección de anomalías (z-score sobre la historia) con alerta.
- Historial de revisiones con un snapshot de dbt.
- Más indicadores (TIP/TMC, otras monedas) y años anteriores a 2026.
- Ejecución sin servidor local (Cloud Run Jobs o Cloud Composer) con comparación de costos.
- Estado de Terraform en GCS y secretos en Secret Manager.
- Exportar precios diarios para backtesting.

## Fuentes de datos y atribución

Fuente: **Banco Central de Chile** (Base de Datos Estadísticos) y **Comisión para el Mercado Financiero** (CMF). Elaboración propia; la adaptación es responsabilidad del autor. Respaldo: [mindicador.cl](https://mindicador.cl). Uso sujeto a los [términos del BDE](https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/terminos_condiciones.html) y a los [de la CMF](https://api.cmfchile.cl/terminos-de-uso.html).

| Indicador | BDE | CMF | mindicador |
|---|---|---|---|
| Dólar observado | `F073.TCO.PRE.Z.D` | `dolar` | `dolar` |
| Euro | `F072.CLP.EUR.N.O.D` | `euro` | `euro` |
| UF | `F073.UFF.PRE.Z.D` | `uf` | `uf` |
| UTM | `F073.UTR.PRE.Z.M` | `utm` | `utm` |
| IPC (var. mensual) | `G073.IPC.VAR.2023.M` | `ipc` | `ipc` |
| TPM | `F022.TPM.TIN.D001.NO.Z.D` | — | `tpm` |
| Imacec (var. anual) | `F032.IMC.V12.Z.Z.2018.Z.Z.0.M` | — | `imacec` |
| Cobre BML (USD/lb) | `F019.PPB.PRE.100.D` | — | `libra_cobre` |

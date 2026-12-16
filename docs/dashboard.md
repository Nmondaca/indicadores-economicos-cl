# Dashboard en Looker Studio

El dashboard lee una sola tabla: `marts.rpt_indicadores_dashboard` (una fila por indicador y fecha, con nombre, unidad, fuente y la marca `es_ultimo`). Se arma una vez a mano en Looker Studio; después se actualiza solo cada vez que corre el DAG.

## 1. Crear el reporte ya conectado a BigQuery

Abre este enlace con la cuenta de Google del proyecto. Crea un reporte en blanco con la tabla ya conectada:

<https://lookerstudio.google.com/reporting/create?c.mode=edit&r.reportName=Indicadores+econ%C3%B3micos+de+Chile&ds.%2A.connector=bigQuery&ds.%2A.type=TABLE&ds.%2A.projectId=p1-indicadores-economicos&ds.%2A.datasetId=marts&ds.%2A.tableId=rpt_indicadores_dashboard&ds.%2A.datasourceName=rpt_indicadores_dashboard>

Si Looker Studio pide autorización para acceder a BigQuery, acéptala. Luego, en **Recurso → Administrar fuentes de datos → Editar**, revisa que `fecha` sea de tipo *Fecha* y `valor` de tipo *Número*.

## 2. Gráficos sugeridos

En todos los gráficos de una sola serie se agrega un **filtro** (*Agregar filtro → Incluir → indicador_id → Igual a → …*).

| # | Gráfico | Dimensión | Métrica | Filtro |
|---|---|---|---|---|
| 1 | **Tabla** "Último valor" | `indicador`, `fecha`, `unidad` | `valor` (Máx.) | `es_ultimo` = true |
| 2 | **Serie temporal** "Dólar observado" | `fecha` | `valor` (Promedio) | `indicador_id` = `dolar_observado` |
| 3 | **Serie temporal** "Unidad de Fomento" | `fecha` | `valor` (Promedio) | `indicador_id` = `uf` |
| 4 | **Columnas** "IPC mensual" + línea "IPC acumulado" | `fecha` (Año y mes) | `valor` desglosado por `indicador` | `indicador_id` en (`ipc_variacion_mensual`, `ipc_acumulado_anio`) |
| 5 | **Serie temporal escalonada** "TPM" | `fecha` | `valor` (Promedio) | `indicador_id` = `tpm` |
| 6 | **Serie temporal** "Cobre (USD/lb)" | `fecha` | `valor` (Promedio) | `indicador_id` = `cobre` |

Controles útiles: un **control de período** (*Agregar un control → Período*) y una **lista desplegable** de `indicador`.

## 3. Atribución (obligatoria por los términos de uso)

Agrega un **cuadro de texto** al pie:

> Fuente: Banco Central de Chile (Base de Datos Estadísticos) y Comisión para el Mercado Financiero (CMF). Elaboración propia; la adaptación es responsabilidad del autor. Datos actualizados a diario.

## 4. Publicar

1. **Compartir → Administrar el acceso → Cualquier persona con el vínculo → Lector**.
2. En la fuente de datos, deja **Credenciales del propietario**, para que los visitantes vean los datos sin tener acceso a GCP. Las consultas se cobran al proyecto; con este volumen el costo es de centavos.
3. Copia el enlace del reporte y pégalo en la sección **Resultados** del `README.md`, junto con una captura (`docs/dashboard.png`).

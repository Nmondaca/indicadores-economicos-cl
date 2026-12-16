{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key=['indicador_id', 'fecha'],
        partition_by={'field': 'fecha', 'data_type': 'date', 'granularity': 'month'},
        cluster_by=['indicador_id'],
        on_schema_change='fail'
    )
}}

select
    concat(indicador_id, '|', cast(fecha as string)) as indicador_fecha_id,
    fecha,
    indicador_id,
    valor,
    fuente,
    n_fuentes,
    ingestado_en as cargado_en
from {{ ref('int_indicadores_unificados') }}

{% if is_incremental() %}
-- Solo lo que entró o cambió en raw desde la última carga (con margen por si hubo atrasos)
where ingestado_en > (
    select timestamp_sub(max(cargado_en), interval 1 day) from {{ this }}
)
{% endif %}

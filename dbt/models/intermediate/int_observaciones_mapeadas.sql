-- Todas las observaciones de todas las fuentes, traducidas al indicador canónico.
with observaciones as (
    select 'bde' as fuente, * from {{ ref('stg_bde__series') }}
    union all
    select 'cmf' as fuente, * from {{ ref('stg_cmf__indicadores') }}
    union all
    select 'mindicador' as fuente, * from {{ ref('stg_mindicador__indicadores') }}
)

select
    m.indicador_id,
    o.fecha,
    o.valor * m.factor as valor,
    o.fuente,
    m.prioridad,
    o.ingestado_en
from observaciones as o
inner join {{ ref('mapeo_series') }} as m
    on o.fuente = m.fuente
    and o.codigo_origen = m.codigo_origen

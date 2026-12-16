with fuentes as (
    select
        indicador_id,
        string_agg(fuente, ', ' order by prioridad) as fuentes
    from {{ ref('mapeo_series') }}
    group by indicador_id
)

select
    i.indicador_id,
    i.nombre,
    i.unidad,
    i.frecuencia,
    i.tipo_valor,
    i.valor_min,
    i.valor_max,
    f.fuentes
from {{ ref('indicadores') }} as i
left join fuentes as f on i.indicador_id = f.indicador_id

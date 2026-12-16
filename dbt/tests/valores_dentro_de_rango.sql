-- Falla si algún valor queda fuera del rango aceptado del indicador (seed `indicadores`).
select
    d.indicador_id,
    d.fecha,
    d.valor,
    i.valor_min,
    i.valor_max
from {{ ref('fct_indicadores_diarios') }} as d
inner join {{ ref('indicadores') }} as i
    on d.indicador_id = i.indicador_id
where d.valor not between i.valor_min and i.valor_max

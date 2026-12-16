{{ config(severity='warn') }}

-- Avisa cuando dos fuentes informan valores distintos para el mismo indicador y día.
-- Tolerancia: 0,1% para niveles (mindicador redondea el cobre a 2 decimales: 6,56 vs. 6,5644);
-- 0,05 puntos para tasas, que algunas fuentes redondean a un decimal (IPC 0,387 en el BDE
-- vs. 0,4 en la CMF). Las diferencias mayores suelen ser
-- revisiones: el BDE corrige el Imacec y mindicador conserva el primer valor publicado.
select
    a.indicador_id,
    a.fecha,
    a.fuente as fuente_a,
    a.valor as valor_a,
    b.fuente as fuente_b,
    b.valor as valor_b
from {{ ref('int_observaciones_mapeadas') }} as a
inner join {{ ref('int_observaciones_mapeadas') }} as b
    on a.indicador_id = b.indicador_id
    and a.fecha = b.fecha
    and a.prioridad < b.prioridad
inner join {{ ref('indicadores') }} as i
    on a.indicador_id = i.indicador_id
where abs(a.valor - b.valor) > case
    when i.tipo_valor = 'tasa' then 0.05
    else abs(a.valor) * 0.001
end

-- Tabla única para Looker Studio: una fila por indicador y fecha, con nombre y unidad legibles.
-- Agrega una serie calculada, el IPC acumulado en el año: compone las variaciones mensuales,
-- (1 + v1) * (1 + v2) * ... - 1, usando exp(sum(ln(...))) como producto acumulado.
with diarios as (
    select
        d.fecha,
        d.indicador_id,
        i.nombre as indicador,
        i.unidad,
        i.frecuencia,
        d.valor,
        d.fuente
    from {{ ref('fct_indicadores_diarios') }} as d
    inner join {{ ref('dim_indicador') }} as i
        on d.indicador_id = i.indicador_id
    where d.fecha <= current_date('America/Santiago')
),

ipc_acumulado as (
    select
        fecha,
        'ipc_acumulado_anio' as indicador_id,
        'IPC (acumulado en el año)' as indicador,
        '%' as unidad,
        'mensual' as frecuencia,
        round(
            (exp(sum(ln(1 + valor / 100)) over (
                partition by extract(year from fecha) order by fecha
            )) - 1) * 100,
            4
        ) as valor,
        'calculado' as fuente
    from diarios
    where indicador_id = 'ipc_variacion_mensual'
),

unidas as (
    select * from diarios
    union all
    select * from ipc_acumulado
)

-- `es_ultimo` marca el valor más reciente de cada indicador (Looker Studio no tiene una
-- agregación de "último valor"; basta filtrar es_ultimo = true)
select
    *,
    row_number() over (partition by indicador_id order by fecha desc) = 1 as es_ultimo
from unidas

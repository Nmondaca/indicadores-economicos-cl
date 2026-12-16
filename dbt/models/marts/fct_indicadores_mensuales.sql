-- Resumen mensual por indicador. Excluye fechas futuras (p. ej., la UF ya publicada del mes siguiente).
with diarios as (
    select
        d.indicador_id,
        date_trunc(d.fecha, month) as mes,
        d.fecha,
        d.valor
    from {{ ref('fct_indicadores_diarios') }} as d
    where d.fecha <= current_date('America/Santiago')
),

por_mes as (
    select
        indicador_id,
        mes,
        avg(valor) as promedio,
        min(valor) as minimo,
        max(valor) as maximo,
        array_agg(valor order by fecha desc limit 1)[offset(0)] as ultimo_valor,
        count(*) as n_observaciones
    from diarios
    group by indicador_id, mes
)

-- Variación: % para niveles (dólar, UF) y diferencia en puntos para tasas (TPM, IPC)
select
    actual.indicador_id,
    actual.mes,
    actual.promedio,
    actual.minimo,
    actual.maximo,
    actual.ultimo_valor,
    actual.n_observaciones,
    case
        when ind.tipo_valor = 'nivel'
            then safe_divide(actual.ultimo_valor - anterior.ultimo_valor, anterior.ultimo_valor) * 100
        else actual.ultimo_valor - anterior.ultimo_valor
    end as variacion_mensual,
    case
        when ind.tipo_valor = 'nivel'
            then safe_divide(actual.ultimo_valor - hace_un_anio.ultimo_valor, hace_un_anio.ultimo_valor) * 100
        else actual.ultimo_valor - hace_un_anio.ultimo_valor
    end as variacion_interanual
from por_mes as actual
inner join {{ ref('indicadores') }} as ind
    on actual.indicador_id = ind.indicador_id
left join por_mes as anterior
    on actual.indicador_id = anterior.indicador_id
    and anterior.mes = date_sub(actual.mes, interval 1 month)
left join por_mes as hace_un_anio
    on actual.indicador_id = hace_un_anio.indicador_id
    and hace_un_anio.mes = date_sub(actual.mes, interval 12 month)

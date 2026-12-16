-- Calendario desde `fecha_inicio` hasta unos días en el futuro: la UF se publica por adelantado.
with fechas as (
    select fecha
    from unnest(generate_date_array(
        date '{{ var("fecha_inicio") }}',
        date_add(current_date('America/Santiago'), interval {{ var("dias_futuro_dim_fecha") }} day)
    )) as fecha
)

select
    f.fecha,
    extract(year from f.fecha) as anio,
    extract(quarter from f.fecha) as trimestre,
    extract(month from f.fecha) as mes,
    date_trunc(f.fecha, month) as primer_dia_mes,
    extract(dayofweek from f.fecha) in (1, 7) as es_fin_de_semana,
    fer.fecha is not null as es_feriado,
    fer.nombre as nombre_feriado,
    extract(dayofweek from f.fecha) not in (1, 7) and fer.fecha is null as es_dia_habil
from fechas as f
left join {{ ref('feriados') }} as fer on f.fecha = fer.fecha

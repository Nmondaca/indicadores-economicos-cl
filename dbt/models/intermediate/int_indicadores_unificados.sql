-- Un valor por indicador y fecha: gana la fuente con mejor prioridad (BDE > CMF > mindicador).
select
    indicador_id,
    fecha,
    valor,
    fuente,
    count(*) over (partition by indicador_id, fecha) as n_fuentes,
    ingestado_en
from {{ ref('int_observaciones_mapeadas') }}
qualify row_number() over (partition by indicador_id, fecha order by prioridad) = 1

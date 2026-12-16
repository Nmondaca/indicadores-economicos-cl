select
    codigo as codigo_origen,
    fecha,
    valor,
    ingestado_en
from {{ source('raw', 'observaciones') }}
where fuente = 'mindicador'

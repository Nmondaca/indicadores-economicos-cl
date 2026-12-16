"""Validaciones del lote extraído, antes de cargarlo a BigQuery."""

from collections import Counter

from include.extractors import Observacion


class LoteInvalido(ValueError):
    pass


def validar_lote(obs: list[Observacion], fuentes_esperadas: list[str]) -> dict[str, int]:
    """Falla si una fuente no trajo datos o si hay observaciones duplicadas.

    Devuelve el conteo de observaciones por fuente (queda en el log y en XCom).
    """
    por_fuente = Counter(o.fuente for o in obs)
    vacias = [f for f in fuentes_esperadas if por_fuente[f] == 0]
    if vacias:
        raise LoteInvalido(f"fuentes sin datos: {vacias}")

    claves = Counter((o.fuente, o.codigo, o.fecha) for o in obs)
    duplicadas = [k for k, n in claves.items() if n > 1]
    if duplicadas:
        raise LoteInvalido(f"{len(duplicadas)} observaciones duplicadas, p. ej. {duplicadas[0]}")

    return dict(por_fuente)

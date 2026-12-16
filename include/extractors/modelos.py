"""Modelo común a todas las fuentes: una observación de una serie en una fecha."""

import math
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

Fuente = Literal["bde", "cmf", "mindicador"]


class ErrorFuente(RuntimeError):
    """La API respondió, pero con un error de negocio (credenciales, serie inexistente, etc.)."""


class Observacion(BaseModel):
    model_config = ConfigDict(frozen=True)

    fuente: Fuente
    codigo: str  # código de la serie tal como lo nombra la fuente
    fecha: date
    valor: float

    @field_validator("valor")
    @classmethod
    def _finito(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("el valor debe ser un número finito")
        return v


def en_rango(obs: list[Observacion], desde: date, hasta: date) -> list[Observacion]:
    return [o for o in obs if desde <= o.fecha <= hasta]

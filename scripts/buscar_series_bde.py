"""Busca series en el catálogo del BDE para confirmar los códigos de `mapeo_series.csv`.

Requiere BDE_TOKEN en el entorno (o en .env).

    uv run --env-file .env python scripts/buscar_series_bde.py --frecuencia DAILY dólar
    uv run --env-file .env python scripts/buscar_series_bde.py --frecuencia MONTHLY imacec
"""

import argparse
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from include.extractors.bde import ClienteBDE


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("texto", nargs="+", help="palabras que deben aparecer en el título")
    parser.add_argument(
        "--frecuencia", default="DAILY", choices=["DAILY", "MONTHLY", "QUARTERLY", "ANNUAL"]
    )
    args = parser.parse_args()

    cliente = ClienteBDE(os.environ.get("BDE_TOKEN", ""))
    palabras = [_normalizar(p) for p in args.texto]
    for serie in cliente.buscar_series(args.frecuencia):
        titulo = serie.get("spanishTitle", "")
        if all(p in _normalizar(titulo) for p in palabras):
            print(f"{serie['seriesId']:<40} {titulo}")


if __name__ == "__main__":
    main()

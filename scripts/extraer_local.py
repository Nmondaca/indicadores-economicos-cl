"""Extrae una o más fuentes y guarda el lote en data/ como Parquet, sin tocar GCP.

Sirve para probar las credenciales de las APIs y revisar los datos antes de cargarlos.

    uv run python scripts/extraer_local.py --fuentes mindicador --desde 2026-01-01
"""

import argparse
import sys
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from include.calidad import validar_lote
from include.extractors import extraer_fuente
from include.gcp import a_parquet

SALIDA = Path(__file__).resolve().parents[1] / "data"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows usa cp1252 por defecto
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuentes", default="mindicador", help="separadas por coma")
    parser.add_argument("--desde", type=date.fromisoformat, default=date(2026, 1, 1))
    parser.add_argument("--hasta", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    fuentes = [f.strip() for f in args.fuentes.split(",")]
    obs = [o for f in fuentes for o in extraer_fuente(f, args.desde, args.hasta)]
    validar_lote(obs, fuentes)

    for (fuente, codigo), n in sorted(Counter((o.fuente, o.codigo) for o in obs).items()):
        serie = [o for o in obs if o.fuente == fuente and o.codigo == codigo]
        ultima = max(serie, key=lambda o: o.fecha)
        print(f"{fuente:<11} {codigo:<26} {n:>4} obs · último {ultima.fecha} = {ultima.valor}")

    SALIDA.mkdir(exist_ok=True)
    archivo = SALIDA / f"lote_{'_'.join(fuentes)}_{args.desde}_{args.hasta}.parquet"
    archivo.write_bytes(a_parquet(obs, datetime.now(UTC)))
    print(f"\n{len(obs)} observaciones → {archivo}")


if __name__ == "__main__":
    main()

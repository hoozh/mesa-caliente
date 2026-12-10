"""Aviso del mismo día cuando el barrido redacta sin los estándares de SEI (pedido de Hoozh, 10 dic 2026).

Sin modelo. Mira solo las entradas de data/costos.json que agregó esta corrida (las posteriores a la posición
--desde): si una redacción quedó con documentos_sei distinto de «completos», imprime el texto del aviso. El flujo
del barrido usa ese texto para abrir un issue «Estándares de SEI: falló la descarga» o, si ya hay uno abierto,
para agregarle un comentario. Si no hubo falla (o la corrida se omitió), no imprime nada.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from .util import RAIZ, leer_json

TITULO_ISSUE = "Estándares de SEI: falló la descarga"


def cantidad(raiz: Path = RAIZ) -> int:
    return len((leer_json(Path(raiz) / "data" / "costos.json", {}) or {}).get("corridas", []))


def aviso(raiz: Path = RAIZ, desde: int = 0) -> str:
    nuevas = (leer_json(Path(raiz) / "data" / "costos.json", {}) or {}).get("corridas", [])[desde:]
    fallas = [x for x in nuevas if x.get("tipo") == "redaccion" and x.get("documentos_sei") not in (None, "completos")]
    if not fallas:
        return ""
    x = fallas[-1]
    faltan = re.findall(r"[\w-]+\.md", x.get("aviso") or "")
    if x.get("documentos_sei") == "sin_secreto" or not faltan:
        que = "falta el secreto SEI_LECTURA_TOKEN en el repositorio"
    else:
        que = "no se descargó: " + ", ".join(faltan)
    return (f"Barrido del {x.get('fecha', '')} (corrida {x.get('id', '')}): la redacción se hizo sin todos los estándares de SEI; "
            f"{que}.\n\nQué revisar: que la clave SEI_LECTURA_TOKEN siga vigente (solo lectura de hoozh/SEO-Articles) y que "
            "los archivos sigan en docs/estandares. Cuando el barrido vuelva a descargarlos, este issue se puede cerrar a mano.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Aviso de estándares de SEI que no se descargaron en esta corrida.")
    ap.add_argument("--contar", action="store_true", help="Imprime cuántas entradas tiene data/costos.json y sale.")
    ap.add_argument("--desde", type=int, default=0, help="Mirar solo las entradas a partir de esta posición.")
    a = ap.parse_args()
    print(cantidad() if a.contar else aviso(desde=a.desde), end="")


if __name__ == "__main__":
    main()

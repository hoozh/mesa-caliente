"""Antes y después de los controles sin modelo sobre tarjetas ya publicadas (31 dic 2026).

No cambia nada: lee docs/datos/tarjetas.json, aplica los controles a una copia y escribe un informe.
    python -m mesa.antes_despues --desde 2026-12-01 --hasta 2026-12-31 --salida informe.md
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

from . import estilo, faltantes, pagina
from .util import RAIZ, leer_json

CAMPO = {"titulo": "título", "resumen": "bajada", "cuerpo": "texto"}


def tarjetas_del_periodo(raiz: Path, desde: str, hasta: str) -> list[dict]:
    todas = (leer_json(Path(raiz) / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", [])
    return sorted((t for t in todas if desde <= t.get("dia", "") <= hasta and t.get("seccion") != "tema"),
                  key=lambda t: (t["dia"], t["id"]))


def simular(tarjetas: list[dict], ctx: dict | None = None, base: dict | None = None) -> list[dict]:
    """Una fila por tarjeta: correcciones de estilo, datos faltantes que salen del texto y motivos nuevos para «revisar»."""
    filas = []
    for t in tarjetas:
        copia = copy.deepcopy(t)
        antes = list(copia.get("revisar") or [])
        # Dato faltante: primero lo que la base ya sabe («Nombre (País)»); lo que quede sale del texto y va a «revisar».
        previo = {(v, c): (copia if v == "tarjeta" else copia.get("version_notas") or {}).get(c) for v in ("tarjeta", "notas") for c in estilo.CAMPOS}
        pagina.publicar_sin_faltantes(pagina.aplicar_base(copia, (base or {}).get(t["id"])))
        copia.pop("datos_base", None)
        quitados = [{"version": v, "campo": c, "regla": "faltante", "antes": m.group(0).strip(), "despues": "(sale del texto; va a «revisar»)"}
                    for (v, c), texto in previo.items() if texto and texto != (copia if v == "tarjeta" else copia.get("version_notas") or {}).get(c)
                    for m in [faltantes._NACIONALIDAD.search(texto) or faltantes._MONEDA.search(texto) or faltantes._CORCHETE.search(texto)] if m]
        cambios = quitados + estilo.corregir(copia, {**(ctx or {}), "fecha": t["dia"]})
        nuevos = [m for m in copia.get("revisar") or [] if m not in antes]
        en_pagina = "notas" if t.get("version_mostrada") == "notas" else "tarjeta"
        filas.append({"id": t["id"], "dia": t["dia"], "titulo": (t.get("version_notas") or {}).get("titulo") if en_pagina == "notas" else t["titulo"],
                      "en_pagina": en_pagina, "oculta": bool(t.get("oculta")), "cambios": cambios, "revisar": nuevos, "despues": copia})
    return filas


def informe(filas: list[dict], desde: str, hasta: str) -> str:
    visibles = [f for f in filas if any(c["version"] == f["en_pagina"] for c in f["cambios"])]
    por_regla: dict[str, list[int]] = {}
    for f in filas:
        for regla in {c["regla"] for c in f["cambios"] if c["version"] == f["en_pagina"]}:
            por_regla.setdefault(regla, [0, 0])[0] += 1
        for c in f["cambios"]:
            if c["version"] == f["en_pagina"]:
                por_regla.setdefault(c["regla"], [0, 0])[1] += 1
    l = [f"# Antes y después de los controles sin modelo ({desde} a {hasta})", "",
         f"Tarjetas del período: {len(filas)}. Con alguna corrección en el texto que muestra la página: {len(visibles)}.", "",
         "## Correcciones por regla (texto que muestra la página)", ""]
    l += [f"- {estilo.NOMBRES.get(k, k)}: {v[0]} tarjetas, {v[1]} correcciones" for k, v in sorted(por_regla.items())] or ["- Ninguna."]
    l += ["", "## Detalle por tarjeta", ""]
    for f in filas:
        cambios = [c for c in f["cambios"] if c["version"] == f["en_pagina"]]
        if not cambios and not f["revisar"]:
            continue
        l.append(f"**{f['id']}** · {f['titulo']}")
        l += [f"- {CAMPO[c['campo']]}, {estilo.NOMBRES.get(c['regla'], c['regla'])}: `{c['antes']}` → `{c['despues']}`" for c in cambios]
        l += [f"- revisar: {m}" for m in f["revisar"]]
        l.append("")
    return "\n".join(l)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desde", required=True)
    p.add_argument("--hasta", required=True)
    p.add_argument("--salida")
    a = p.parse_args(argv)
    from datetime import date
    ctx = estilo.contexto(RAIZ, date.today())
    texto = informe(simular(tarjetas_del_periodo(RAIZ, a.desde, a.hasta), ctx, pagina.cargar_base(RAIZ)), a.desde, a.hasta)
    tc = ctx.get("tipo_cambio")
    if tc:
        texto += f"\n\nTipo de cambio usado: {tc['fecha']}, {tc['fuente']}.\n"
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

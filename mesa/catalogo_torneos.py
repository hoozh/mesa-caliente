"""Torneo normalizado: «WSOPC Panamá 2026», «WSOP Circuit Panamá» y «WSOPC Panama» cuentan como un solo torneo.

Catálogo en config/torneos.json (nombre, serie y alias). Para un texto nuevo:
1. Si su forma plana (sin tildes, sin año, minúsculas) es un nombre o un alias del catálogo, vale ese torneo.
2. Si no, se arma la forma canónica: sin años y con la sigla de la serie reemplazada por su nombre (config/series.json),
   y las ciudades traducidas según «ciudades» del catálogo. Si esa forma está en el catálogo, vale; si no, queda como
   propuesta para sumarla a mano (data/base/auditoria.json → torneos_propuestos).

Método portable: no nombra a ningún sitio; el catálogo es de la instalación.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .calidad import sin_tildes
from .util import leer_json

_ANIO = re.compile(r"\b(19|20)\d{2}\b")


def plano(t: str) -> str:
    return re.sub(r"\s+", " ", sin_tildes(t or "").lower().replace("’", "'")).strip()


class Catalogo:
    def __init__(self, raiz: Path):
        datos = leer_json(Path(raiz) / "config" / "torneos.json", {}) or {}
        series = (leer_json(Path(raiz) / "config" / "series.json", {}) or {}).get("series", [])
        self.ciudades = {plano(k): v for k, v in (datos.get("ciudades") or {}).items()}
        self.alias: dict[str, dict] = {}
        for t in datos.get("torneos", []):
            for n in [t["nombre"], *t.get("alias", [])]:
                self.alias[plano(_ANIO.sub("", n))] = t
        # sigla o alias de serie → nombre de la serie (los más largos primero)
        pares = [(plano(a), s["nombre"]) for s in series for a in [s["nombre"], *s.get("alias", [])]]
        self.series = sorted(pares, key=lambda p: -len(p[0]))

    def canonico(self, texto: str) -> str:
        t = re.sub(r"\s+", " ", _ANIO.sub("", texto or "")).strip(" -–,")
        p = plano(t)
        for alias, nombre in self.series:
            if p == alias:
                # El texto entero es un alias de serie: solo se expande una sigla («WSOPC» → «WSOP Circuit»);
                # «BSOP Millions» o «PGT PLO Series» quedan como están (son torneos de la serie, no la serie).
                if re.fullmatch(r"[A-Z0-9$]{2,7}", t):
                    t = nombre
                break
            if p.startswith(alias + " "):
                t = nombre + t[len(alias):]
                break
        for ciudad, es in self.ciudades.items():
            t = re.sub(rf"(?i)\b{re.escape(ciudad)}\b", es, t)
        return re.sub(r"\s+", " ", t).strip()

    def normalizar(self, texto: str) -> tuple[str, str, str]:
        """(nombre del torneo, serie, propuesta). Si no está en el catálogo: ("", "", forma canónica)."""
        if not (texto or "").strip():
            return "", "", ""
        t = self.alias.get(plano(_ANIO.sub("", texto)))
        if not t:
            can = self.canonico(texto)
            t = self.alias.get(plano(can))
            if not t:
                return "", "", can
        return t["nombre"], t.get("serie", ""), ""


def sembrar(textos: list[str], cat: Catalogo, minimo: int = 2) -> list[dict]:
    """Propuesta de catálogo: agrupa por forma canónica y se queda con las que aparecen al menos «minimo» veces."""
    grupos: dict[str, Counter] = {}
    for x in textos:
        if not x:
            continue
        can = cat.canonico(x)
        grupos.setdefault(can, Counter())[re.sub(r"\s+", " ", _ANIO.sub("", x)).strip()] += 1
    salida = []
    for can, c in sorted(grupos.items(), key=lambda g: -sum(g[1].values())):
        if sum(c.values()) < minimo or len(can) < 3:
            continue
        serie = next((n for a, n in cat.series if plano(can).startswith(plano(n))), "")
        salida.append({"nombre": can, "serie": serie, "alias": sorted({a for a in c if plano(a) != plano(can)})})
    return salida

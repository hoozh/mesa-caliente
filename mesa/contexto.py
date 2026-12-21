"""Contexto para redactar una tarjeta sin volver a investigar (20 dic 2026). Sin modelo y sin costo.

Junta lo que Mesa Caliente ya sabe y el redactor hoy no ve:
- antecedentes de la base propia (data/base/noticias.json): qué pasó antes con el mismo jugador, el mismo torneo o la
  misma serie (y, en noticias de industria o de salas, con la misma sala), con fecha y fuente;
- hilo: las tarjetas anteriores del mismo torneo (Día 1 → mesa final), para contar qué hay de nuevo y no repetir;
- perfiles de Personalidades (config/personalidades.json): quién es el protagonista;
- notas del propio sitio (índice de URLs de la instalación) que nombran al protagonista, para enlazarlas.

Método portable: la base, Personalidades y el índice son de cada instalación.
"""

from __future__ import annotations

import glob
import re
from datetime import date, timedelta
from pathlib import Path

from .calidad import sin_tildes
from .util import leer_json


def _plano(t: str) -> str:
    return re.sub(r"\s+", " ", sin_tildes(t or "").lower()).strip()


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _plano(t)).strip("-")


_GENERICAS = {"nacionalidad", "confirmar", "final", "finales", "torneo", "evento", "campeon", "premio", "premios",
              "lidera", "titulo", "jugador", "jugadores", "poker", "mesas", "gano", "ganador", "series", "serie"}


def mismo_evento(a: str, b: str, torneo: str = "") -> bool:
    """¿Dos titulares hablan del mismo evento? Comparten al menos 2 palabras propias (nombres, evento), sin contar
    las del nombre del torneo ni las genéricas («final», «lidera», la marca de nacionalidad)."""
    fuera = _GENERICAS | set(re.findall(r"[a-z0-9]+", _plano(torneo)))

    def pal(t: str) -> set:
        return {w for w in re.findall(r"[a-z0-9]+", _plano(t)) if len(w) > 4 and w not in fuera}
    return len(pal(a) & pal(b)) >= 2


class Contexto:
    def __init__(self, raiz: Path, dir_sei: Path | None = None, indice_rel: str = "Herramientas/tool/datos"):
        self.noticias = [n for n in (leer_json(Path(raiz) / "data" / "base" / "noticias.json", {}) or {}).get("noticias", [])
                         if not n.get("duplicado_de")]
        self.personas = (leer_json(Path(raiz) / "config" / "personalidades.json", {}) or {}).get("personalidades", [])
        self.urls_notas: list[str] = []
        if dir_sei:
            archivos = sorted(glob.glob(str(Path(dir_sei) / indice_rel / "indice_urls_*.json")))
            if archivos:
                self.urls_notas = [u for u in (leer_json(Path(archivos[-1]), {}) or {}).get("urls", []) if "/news/" in u]

    def _persona(self, nombre: str) -> dict | None:
        p = _plano(nombre)
        return next((x for x in self.personas if p in {_plano(x["nombre"]), *map(_plano, x.get("alias", []))}), None)

    def para(self, nid: str, hoy: date, jugadores: list[str], torneo: str, serie: str, salas: list[str], tipo_nota: str,
             dias_atras: int = 120, maximo: int = 6, max_notas_sitio: int = 3, titulo: str = "") -> dict:
        desde = (hoy - timedelta(days=dias_atras)).isoformat()
        previas = [n for n in self.noticias if n.get("id") != nid and desde <= n.get("fecha", "") < hoy.isoformat()]
        jug = {_plano(j) for j in jugadores if j}
        if titulo:  # protagonistas de la tarjeta: los que aparecen en su titular (si hay alguno)
            prot = {j for j in jug if j.split() and j.split()[-1] in _plano(titulo)}
            jug = prot or jug
        torneo_p, serie_p = _plano(torneo), _plano(serie)
        antecedentes, hilo, vistos = [], [], set()

        def sumar(destino, n, motivo):
            if n["id"] in vistos:
                return
            vistos.add(n["id"])
            f = (n.get("fuentes") or [{}])[0]
            destino.append({"fecha": n["fecha"], "titulo": n["titulo"], "motivo": motivo,
                            "fuente": f.get("nombre", ""), "url": f.get("url", "")})

        mismo_festival = []
        for n in sorted(previas, key=lambda x: x["fecha"], reverse=True):
            tn = _plano(n.get("torneo_normalizado") or "")
            crudo = _plano(re.sub(r"\b(19|20)\d{2}\b", "", n.get("torneo") or ""))
            if torneo_p and torneo_p in {tn, crudo} - {""} and n.get("tipo_nota") in ("B", "C", "D"):
                # Hilo: el mismo evento (Día 1 → final), no cualquier noticia de un festival grande.
                if titulo and mismo_evento(n["titulo"], titulo, torneo):
                    sumar(hilo, n, f"mismo torneo ({n.get('torneo_normalizado') or n.get('torneo')})")
                else:
                    mismo_festival.append(n)
        for n in sorted(previas, key=lambda x: x["fecha"], reverse=True):
            # Solo cuenta si el jugador es protagonista de esa noticia: su apellido está en el titular.
            tit = _plano(n["titulo"])
            nombres = {_plano(j.get("nombre", "")) for j in n.get("jugadores") or []
                       if _plano(j.get("nombre", "")).split() and _plano(j.get("nombre", "")).split()[-1] in tit}
            comunes = jug & nombres
            if comunes:
                quien = next(j.get("nombre") for j in n["jugadores"] if _plano(j.get("nombre", "")) in comunes)
                sumar(antecedentes, n, f"mismo jugador ({quien})")
        for n in mismo_festival[:2]:
            sumar(antecedentes, n, f"mismo festival ({n.get('torneo_normalizado') or n.get('torneo')})")
        if serie_p:
            for n in sorted(previas, key=lambda x: x["fecha"], reverse=True):
                if _plano(n.get("serie", "")) == serie_p:
                    sumar(antecedentes, n, f"misma serie ({n['serie']})")
        if tipo_nota in ("A", "I") and salas:
            sal = {_plano(s) for s in salas}
            for n in sorted(previas, key=lambda x: x["fecha"], reverse=True):
                if n.get("tipo_nota") in ("A", "I") and sal & {_plano(s) for s in n.get("salas") or []}:
                    sumar(antecedentes, n, "misma sala")

        perfiles = []
        for j in jugadores:
            p = self._persona(j)
            if p:
                previas_j = sum(1 for n in self.noticias if _plano(j) in {_plano(x.get("nombre", "")) for x in n.get("jugadores") or []})
                perfiles.append({"nombre": p["nombre"], "resumen": p.get("resumen", ""), "historica": bool(p.get("historica")),
                                 "noticias_en_la_base": previas_j})
        notas_sitio = []
        for j in jugadores:
            s = _slug(j)
            if s.count("-") >= 1:
                notas_sitio += [("https://" + u if not u.startswith("http") else u) for u in self.urls_notas if s in u]
        return {"hilo": hilo[:4], "antecedentes": antecedentes[:maximo], "perfiles": perfiles,
                "notas_sitio": list(dict.fromkeys(notas_sitio))[-max_notas_sitio:]}


def lineas(ctx: dict) -> list[str]:
    """Texto para el pedido de redacción. Vacío si no hay nada."""
    out = []
    if ctx.get("hilo"):
        out += ["", "Tarjetas anteriores del mismo torneo (cuenten lo nuevo, sin repetir lo ya publicado):",
                *[f"- {a['fecha']}: {a['titulo']} [{a['fuente']}: {a['url']}]" for a in ctx["hilo"]]]
    if ctx.get("antecedentes"):
        out += ["", "Antecedentes de la base propia (úsenlos solo si aportan contexto real, con su fecha; se pueden enlazar con su URL):",
                *[f"- {a['fecha']} ({a['motivo']}): {a['titulo']} [{a['fuente']}: {a['url']}]" for a in ctx["antecedentes"]]]
    perfiles = [p for p in ctx.get("perfiles") or [] if p.get("resumen") or p.get("historica")]
    if perfiles:
        out += ["", "Perfiles de Personalidades (antecedentes ya verificados del protagonista):",
                *[f"- {p['nombre']}" + (" (figura histórica)" if p["historica"] else "") + f": {p['resumen'] or 'sin resumen'}"
                  for p in perfiles]]
    if ctx.get("notas_sitio"):
        out += ["", "Notas del sitio sobre el protagonista (se pueden enlazar como antecedente):", *[f"- {u}" for u in ctx["notas_sitio"]]]
    return out

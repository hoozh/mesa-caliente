"""La misma noticia en días distintos, sin modelo (pedido de Hoozh, 31 dic 2026).

El redactor ya recibe los títulos de los últimos días y hay un control por nombres propios, pero dejaban pasar
repeticiones (bloque de MULTI, 29 dic): el mismo título dos días después, o el mismo anuncio contado otra vez a la
semana. Este control compara cada tarjeta nueva con las publicadas en los últimos días (título y bajada de las dos
versiones, la del barrido y la de NOTAS):
- **Repetida** (no se publica; queda en los controles de la corrida): el título es casi el mismo y no trae cifras nuevas.
- **Posible repetición** (se publica y queda para revisar, con el id de la anterior en «repite»): comparte los nombres
  propios y buena parte de las ideas, no cambia de protagonista ni de etapa (liderar no es ganar) y no trae cifras nuevas.
Corre antes del flujo de NOTAS, así que una tarjeta repetida no gasta.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from . import calidad, control, registro
from .dias import cargar_dias

_GANA = re.compile(r"\b(gan[aó]|campe[oó]n|campeona|conquist[aó]|se impone|se impuso|se proclam[aó]|se corona|coron[aó]|triunf[aó]|vence|venci[oó]|se lleva|se llev[oó])\b", re.I)
_ETAPA = re.compile(r"\b(lidera|lider[oó]|avanza|avanz[oó]|mesa final|define|d[ií]a\s?[1-5][a-d]?\b|finalistas|chip leader|encabeza|comienza|arranca|clasific)", re.I)


def _jaccard(a: str, b: str) -> float:
    x, y = calidad._raices(a), calidad._raices(b)
    return len(x & y) / len(x | y) if x | y else 0.0


def _versiones(t: dict) -> list[tuple[str, str]]:
    v = [(t.get("titulo") or "", t.get("resumen") or "")]
    n = t.get("version_notas") or {}
    if n.get("titulo"):
        v.append((n["titulo"], n.get("resumen") or ""))
    return v


def _todo(t: dict) -> str:
    n = t.get("version_notas") or {}
    return " ".join(str(x.get(k) or "") for x in (t, n) for k in ("titulo", "resumen", "cuerpo"))


def comparar(nueva: dict, previa: dict) -> tuple[str | None, float]:
    """'repetida', 'posible' o None, con el parecido de los títulos."""
    vn, vp = _versiones(nueva), _versiones(previa)
    jt = max(_jaccard(a[0], b[0]) for a in vn for b in vp)
    jf = max(_jaccard(" ".join(a), " ".join(b)) for a in vn for b in vp)
    comunes = max(len(control._claves(a[0]) & control._claves(b[0])) for a in vn for b in vp)
    previo = _todo(previa)
    nuevos = {n for a in vn for n in calidad._numeros(a[0]) - calidad._numeros(previo) if not re.fullmatch(r"(19|20)\d\d", n)}
    if jt >= 0.85 and not nuevos:
        return "repetida", jt
    if max(jt, jf) < 0.4 or nuevos or (comunes < 2 and jt < 0.6):
        return None, jt
    plano = calidad.sin_tildes(previo)
    titulo = vn[0][0]
    protagonistas = calidad.personas(titulo)
    cabeza = calidad.sin_tildes(" ".join(" ".join(b) for b in vp))  # título y bajada de la anterior
    if protagonistas and calidad.sin_tildes(protagonistas[0]) not in cabeza:
        return None, jt  # otro protagonista: otra noticia
    if not protagonistas:
        claves = re.findall(r"[A-ZÁÉÍÓÚÑ0-9][\wÁÉÍÓÚÑáéíóúñ$'.-]+", titulo)
        if claves and calidad.sin_tildes(claves[0]).strip(".,'") not in plano:
            return None, jt  # otro sujeto
    titulos_previos = " ".join(b[0] for b in vp)
    if _GANA.search(titulo) and _ETAPA.search(titulos_previos) and not _GANA.search(titulos_previos):
        return None, jt  # la anterior contaba una etapa; esta, el resultado
    return "posible", jt


def publicadas(raiz: Path, hoy: date, dias: int = 10) -> list[dict]:
    """Tarjetas publicadas en los días anteriores (no las de hoy), con su id y su día."""
    desde, salida = (hoy - timedelta(days=dias)).isoformat(), []
    for d in cargar_dias(raiz):
        if not desde <= d["fecha"] < hoy.isoformat():
            continue
        for c in d.get("corridas", []):
            for t in c.get("tarjetas", []) + ((c.get("escena_latam") or {}).get("tarjetas") or []):
                if t.get("titulo"):
                    salida.append({**t, "id": registro.id_hecho(d["fecha"], c.get("id", ""), t["titulo"]), "dia": d["fecha"]})
    return salida


def buscar(nueva: dict, previas: list[dict]) -> dict | None:
    """La publicación anterior que más se parece, si la hay: {nivel, id, dia, titulo, parecido}."""
    mejor = None
    for p in previas:
        nivel, parecido = comparar(nueva, p)
        if nivel and (mejor is None or (nivel == "repetida", parecido) > (mejor["nivel"] == "repetida", mejor["parecido"])):
            mejor = {"nivel": nivel, "id": p.get("id", ""), "dia": p.get("dia", ""), "titulo": _versiones(p)[-1][0], "parecido": round(parecido, 2)}
    return mejor


def filtrar(tarjetas: list[dict], previas: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa las repetidas (no se publican) y marca las posibles. Devuelve (las que siguen, controles)."""
    siguen, controles = [], []
    for t in tarjetas:
        r = buscar(t, previas)
        if r and r["nivel"] == "repetida":
            controles.append({"titulo": t.get("titulo", ""), "motivo": f"repetida: ya se publicó el {r['dia']} («{r['titulo'][:90]}», {r['id']})", "repetida": r})
            continue
        if r:
            t["repite"] = {"id": r["id"], "dia": r["dia"], "titulo": r["titulo"]}
            t["revisar"] = list(dict.fromkeys([*(t.get("revisar") or []), f"posible repetición de la tarjeta del {r['dia']}: «{r['titulo'][:90]}» ({r['id']})"]))
            controles.append({"titulo": t.get("titulo", ""), "motivo": f"para revisar: posible repetición de {r['id']}"})
        siguen.append(t)
    return siguen, controles

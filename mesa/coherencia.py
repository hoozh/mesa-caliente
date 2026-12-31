"""Tarjetas cuyos datos no cierran, sin modelo (pedido de Hoozh, 31 dic 2026).

En enero se publican piezas automáticas desde las tarjetas: una tarjeta con un dato que no cierra queda marcada en
«revisar» para que no salga sola. Se mira el texto que muestra la página (la versión de NOTAS si quedó lista):
- el monto del título no aparece en la bajada ni en el texto;
- el monto del título aparece junto al subcampeón;
- dos nombres distintos para el subcampeón o el rival del mano a mano;
- la tarjeta no tiene texto propio, o tiene menos de tres oraciones.
No corrige nada: sólo marca. Casos de origen: bloque de MULTI del 29 dic, §3.
"""

from __future__ import annotations

import re

from .calidad import sin_tildes
from .estilo import CODIGO, MULT, NUM, SIMBOLO, _zonas, _fuera
from .monedas import _valor
from .pagina import sin_enlaces

_MONTO = re.compile(rf"(?<![A-Za-z])({SIMBOLO}\s?|{CODIGO}\s)({NUM})({MULT})")
_NOMBRE = r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü'’.-]+(?:\s(?:(?:de|da|dos|del|van|von|di)\s)?[A-ZÁÉÍÓÚÑ][\wáéíóúñü'’.-]+){0,3}|[“\"'‘][^”\"'’\n]{2,25}[”\"'’]"
_SUB = r"(?i:subcampe[oó]n|subcampeona|vicecampe[oó]n|vicecampeona|segundo puesto|segundo lugar|runner-up)"
_RIVALES = [
    re.compile(rf"\b(?i:venci[oó]|derrot[oó]|super[oó]|bati[oó]|se impuso|doblegó)\s(?:en\s(?:el|la)\s(?:heads-up|mano a mano|duelo final|final)\s)?(?:a|ante|sobre|frente a)\s({_NOMBRE})"),
    re.compile(rf"\b(?i:heads-up|mano a mano)\s(?:final\s)?(?:contra|ante|frente a|con)\s({_NOMBRE})"),
    re.compile(rf"\b{_SUB}(?:\sfue|\sresultó|\sterminó|,|:)?\s({_NOMBRE})"),
    re.compile(rf"({_NOMBRE})(?:,[^,.]{{0,40}},)?\s(?:fue|terminó|quedó|finalizó|resultó)\s(?:como\s)?(?:el\s|la\s)?{_SUB}"),
]
_CAMPEON = re.compile(r"\b(campe[oó]n(?!\w)|campeona|ganador|ganadora|vencedor|mientras que|y el título)", re.I)
_VENCE = re.compile(r"\b(venci[oó]|derrot[oó]|super[oó]|se impuso|le gan[oó])\b", re.I)
_PREMIO_EN_TITULO = re.compile(r"\b(gan[aóo]|se llev[aó]|cobr[aó]|por|con|premio de|embols[aó])\s(?:\w+\s){0,2}$", re.I)
_RESULTADO = re.compile(r"\b(gan[aó]|campe[oó]n|campeona|conquist[aó]|se impone|se impuso|título|subcampe[oó]n)\b", re.I)
_NO_NOMBRE = {"el", "la", "los", "las", "su", "un", "una", "main", "event", "high", "roller", "día", "dia"}


def _montos(texto: str) -> list[tuple[str, float, int]]:
    """(moneda, valor, posición) de cada monto fuera de paréntesis y de direcciones."""
    salida, zonas = [], _zonas(texto)
    for m in _MONTO.finditer(texto):
        if not _fuera(zonas, *m.span()) or texto[max(0, m.start() - 1):m.start()] == "(":
            continue
        valor = _valor(m.group(2), m.group(3))
        if valor:
            salida.append((re.sub(r"\s", "", m.group(1)), valor, m.start()))
    return salida


def _igual(a: float, b: float) -> bool:
    return abs(a - b) <= 0.02 * max(a, b)


def _clave_nombre(n: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9]+", sin_tildes(n)) if len(p) > 2 and p not in _NO_NOMBRE}


def mostrada(t: dict) -> dict:
    v = t.get("version_notas") or {}
    if v.get("estado") == "lista" and v.get("titulo") and v.get("resumen"):
        return v
    return t


def motivos(t: dict) -> list[str]:
    v = mostrada(t)
    titulo, resumen, cuerpo = (sin_enlaces(str(v.get(k) or "")) for k in ("titulo", "resumen", "cuerpo"))
    salida, texto = [], f"{resumen}\n{cuerpo}"
    oraciones = [o for o in re.split(r"(?<=[.!?])\s+", cuerpo.replace("\n", " ")) if len(o.strip()) > 15]
    if not cuerpo.strip():
        salida.append("la tarjeta no tiene texto propio: sólo título y bajada")
    elif len(oraciones) < 3:
        salida.append(f"texto muy corto: {len(oraciones)} {'oración' if len(oraciones) == 1 else 'oraciones'}")
    en_texto = _montos(texto)
    for moneda, valor, pos in _montos(titulo):
        escrito = _MONTO.search(titulo, pos).group(0)
        if cuerpo.strip() and not any(m == moneda and _igual(valor, x) for m, x, _ in en_texto):
            salida.append(f"el monto del título ({escrito}) no aparece en la bajada ni en el texto")
        if not _PREMIO_EN_TITULO.search(titulo[max(0, pos - 30):pos]):
            continue  # el monto del título es un buy-in o una garantía, no el premio
        for o in re.split(r"(?<=[.!?])\s+", texto.replace("\n", " ")):
            sub = re.search(_SUB, o, re.I)
            if not sub:
                continue
            for m, x, p in _montos(o):
                if (m == moneda and _igual(valor, x) and p > sub.end() and p - sub.end() < 140
                        and not _CAMPEON.search(o[sub.end():p]) and not _VENCE.search(o[:sub.start()])):
                    salida.append(f"el monto del título ({escrito}) aparece junto al subcampeón: revise a quién corresponde")
    rivales = []
    principal = f"{resumen}\n{cuerpo.strip().split(chr(10))[0]}"  # bajada y primer párrafo: el evento del título
    for patron in _RIVALES:
        for m in patron.finditer(principal):
            clave = _clave_nombre(m.group(1))
            if clave and not any(clave & c for _, c in rivales):
                rivales.append((m.group(1).strip("“”\"'‘’ "), clave))
    if not _RESULTADO.search(titulo):
        rivales = []  # sólo en resultados: en otras notas «vencer a» no nombra a un subcampeón
    protagonista = _clave_nombre(" ".join(titulo.split()[:3]))
    rivales = [(n, c) for n, c in rivales if not c & protagonista]
    if len(rivales) > 1:
        salida.append("dos nombres para el subcampeón o el rival final: " + " y ".join(n for n, _ in rivales[:3]))
    return list(dict.fromkeys(salida))


def marcar(tarjetas: list[dict]) -> list[dict]:
    """Agrega los motivos a «revisar». Devuelve los controles para el registro de la corrida."""
    controles = []
    for t in tarjetas:
        m = motivos(t)
        if m:
            t["revisar"] = list(dict.fromkeys([*(t.get("revisar") or []), *m]))
            controles += [{"titulo": t.get("titulo", ""), "motivo": f"para revisar: {x}"} for x in m]
    return controles

"""Formato de dólares (pedido de Hoozh, 4 dic 2026; reglas comunes §2).

Control sin modelo que corre después de la redacción (barrido y «Crear tarjeta»): "US$ N" y "USD N" (también
"N USD") pasan a "$N".
- Montos completos: coma de miles y punto decimal ("US$ 1.516.801" → "$1,516,801"; "USD 5.50" → "$5.50").
- Montos abreviados: coma decimal ("US$ 1.4M" → "$1,4M"; "US$ 1,2 millones" → "$1,2 millones"; "USD 54.5k" → "$54,5k").
Otras monedas (€, £, R$, MXN, ARS…) y el "$" ya escrito no se tocan. Cada corrección queda en
data/registro/correcciones_dolares.jsonl (fecha, tarjeta, campo, antes, después).
"""

from __future__ import annotations

import re
from pathlib import Path

CAMPOS = ("titulo", "resumen", "cuerpo")
RUTA = Path("data") / "registro" / "correcciones_dolares.jsonl"

_NUM = r"\d[\d.,]*\d|\d"
_MULT = r"(?:\s?(?:millones|millón|mil millones|mil|M|K|k|B)\b)?"
_ANTES = re.compile(rf"(?<![A-Za-z])(?:US\$|U\$S|USD)\s?({_NUM})({_MULT})")
_DESPUES = re.compile(rf"(?<![\w$.,])({_NUM})({_MULT})\s?USD\b")


def _cifra(numero: str, abreviado: bool) -> str:
    """Normaliza los separadores. Un separador seguido de exactamente 3 dígitos es de miles; si no, es decimal."""
    partes = re.split(r"([.,])", numero)
    digitos, seps = partes[0::2], partes[1::2]
    if not seps:
        entero, decimal = digitos[0], ""
    elif len(digitos[-1]) == 3:
        entero, decimal = "".join(digitos), ""
    else:
        entero, decimal = "".join(digitos[:-1]), digitos[-1]
    if abreviado:
        return entero + ("," + decimal if decimal else "")
    miles = f"{int(entero):,}" if entero.isdigit() else entero
    return miles + ("." + decimal if decimal else "")


def _reemplazo(m: re.Match) -> str:
    numero, mult = m.group(1), m.group(2) or ""
    return "$" + _cifra(numero, bool(mult.strip())) + mult


def normalizar(texto: str) -> str:
    if not texto or not re.search(r"US\$|U\$S|USD", texto):
        return texto
    return _DESPUES.sub(_reemplazo, _ANTES.sub(_reemplazo, texto))


def corregir(tarjeta: dict) -> list[dict]:
    """Corrige la tarjeta en su lugar y devuelve las correcciones (campo, antes, después)."""
    cambios = []
    for campo in CAMPOS:
        texto = tarjeta.get(campo)
        if not isinstance(texto, str):
            continue
        nuevo = normalizar(texto)
        if nuevo != texto:
            tarjeta[campo] = nuevo
            cambios.append({"campo": campo, "antes": texto, "despues": nuevo})
    return cambios


def corregir_y_anotar(raiz: Path, fecha: str, corrida_id: str, tarjetas: list[dict]) -> int:
    """Corrige todas las tarjetas y anota cada corrección en el registro. Devuelve cuántas tarjetas cambiaron."""
    import json
    lineas = []
    for t in tarjetas:
        for c in corregir(t):
            lineas.append({"fecha": fecha, "corrida": corrida_id, "titulo": t.get("titulo", ""), **c})
    if lineas:
        ruta = Path(raiz) / RUTA
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as f:
            for l in lineas:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    return len({l["titulo"] for l in lineas})

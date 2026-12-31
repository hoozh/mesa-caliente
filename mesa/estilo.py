"""Correcciones de estilo sin modelo, después de redactar y antes de publicar (pedido de Hoozh, 31 dic 2026).

Sale del bloque de MULTI del 29 dic: el control de textos de MULTI frenaba estos defectos en la pieza, pero el origen
estaba en la tarjeta. Reglas comunes de SEI §3 y §4:
- «póker» → «poker» (salvo el título de una obra entre comillas).
- Dinero con coma de miles y punto decimal, en cualquier moneda: «$81.645» → «$81,645»; «€1.500.000» → «€1,500,000».
  Los montos abreviados llevan coma decimal: «€1.8M» → «€1,8M».
- Cantidades que no son dinero, con punto de miles: «54,000 fichas» → «54.000 fichas».
- Comillas rectas y « » → “ ”; el apodo dentro de un nombre, con comillas simples: Alejandro 'Papo MC' Lococo.
- Otras monedas con su conversión a dólares (mesa/monedas.py) y horarios en UTC-3 (mesa/horarios.py).

Se corrigen el título, la bajada y el cuerpo de la tarjeta y de su versión de NOTAS. Nada se toca dentro de una
dirección web. Cada corrección queda en data/registro/correcciones_estilo.jsonl (fecha, corrida, tarjeta, versión,
campo, regla, antes, después). No usa el modelo ni cuesta nada.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .dolares import _cifra

CAMPOS = ("titulo", "resumen", "cuerpo")
RUTA = Path("data") / "registro" / "correcciones_estilo.jsonl"
NOMBRES = {"poker": "«poker» sin tilde", "miles_dinero": "miles en montos", "miles_cantidad": "miles en cantidades",
           "comillas": "comillas", "conversion": "conversión a dólares", "horario": "horario a UTC-3",
           "faltante": "dato faltante fuera del texto"}

_PROTEGIDO = re.compile(r"\]\([^)\s]*\)|https?://[^\s)\]]+|www\.[^\s)\]]+")

NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?"
MULT = r"(?:\s?(?:mil\smillones|millones|millón|mil|M|MM|K|k|B)\b)?"
SIMBOLO = r"(?:US\$|U\$S|R\$|AR\$|MX\$|CL\$|COL\$|HK\$|C\$|A\$|S/|\$|€|£|¥|₩|₹)"
CODIGO = r"(?:USDT|USD|EUR|GBP|BRL|MXN|ARS|CLP|COP|PEN|UYU|CAD|AUD|KRW|JPY|CZK|CHF|CNY|HKD|INR)"
PALABRA_MONEDA = (r"(?:euros?|d[oó]lares|libras(?:\sesterlinas)?|reales|pesos|wones|soles|yenes|coronas|francos|rupias|"
                  r"yuanes)")
UNIDAD = (r"(?:fichas|jugador(?:es|as)?|entradas|inscripciones|inscrip?tos|participantes|manos|torneos|mesas|puntos|"
          r"personas|asistentes|espectadores|usuarios|ciegas(?:\sgrandes)?|bb|eventos|seguidores|suscriptores|vistas|"
          r"visualizaciones|reentradas|registros|asientos|cuentas|boletos|paquetes|premios|pagos|lugares|cobros)")

_DINERO_ANTES = re.compile(rf"(?<![A-Za-z])({SIMBOLO}\s?|{CODIGO}\s)({NUM})({MULT})")
_DINERO_DESPUES = re.compile(rf"(?<![\w$€£¥₩₹.,/])({NUM})({MULT})(\s?(?:€|{CODIGO})\b|\s?€|\s(?:de\s)?{PALABRA_MONEDA}\b)")
_CANTIDAD = re.compile(rf"(?<![\w$€£¥₩₹.,/])(\d{{1,3}}(?:,\d{{3}})+)(?![\d.,]*\d)(?=\s{UNIDAD}\b)")
_POKER = re.compile(r"\b([Pp])[óÓ]([Kk][Ee][Rr])\b|\bPÓKER\b")
_OBRA = re.compile(r"[“\"«]\s?Póker\b[^”\"»\n]{0,40}[”\"»]")
_APODO = re.compile(r"(\b[A-ZÁÉÍÓÚÑ][\wáéíóúñü.-]+\s)[\"“«]([^\"“”«»\n]{1,28})[\"”»](\s[A-ZÁÉÍÓÚÑ][\wáéíóúñü-]+)")


def _zonas(texto: str) -> list[tuple[int, int]]:
    return [m.span() for m in _PROTEGIDO.finditer(texto)]


def _fuera(zonas: list[tuple[int, int]], ini: int, fin: int) -> bool:
    return not any(a < fin and ini < b for a, b in zonas)


def _sub(patron: re.Pattern, reemplazo, texto: str, regla: str, cambios: list, saltar=None) -> str:
    """Como re.sub, pero no toca direcciones web y anota cada cambio con unas palabras de contexto."""
    zonas, saltos = _zonas(texto), ([m.span() for m in saltar.finditer(texto)] if saltar else [])
    partes, ultimo = [], 0
    for m in patron.finditer(texto):
        if not _fuera(zonas, *m.span()) or not _fuera(saltos, *m.span()):
            continue
        nuevo = reemplazo(m)
        if nuevo == m.group(0):
            continue
        cambios.append({"regla": regla, "antes": m.group(0), "despues": nuevo})
        partes += [texto[ultimo:m.start()], nuevo]
        ultimo = m.end()
    return "".join(partes) + texto[ultimo:] if partes else texto


def _monto(numero: str, mult: str) -> str:
    """Miles con coma y centavos con punto; abreviado, coma decimal. Un monto sin abreviatura con un solo decimal
    («entre $1,3 y $1,4 millones») es ambiguo y no se toca."""
    if not mult.strip() and re.fullmatch(r"\d+[.,]\d", numero):
        return numero
    if mult.strip() and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", numero):  # «3.600 millones» → «3,600 millones»
        return f"{int(re.sub(r'[.,]', '', numero)):,}"
    return _cifra(numero, bool(mult.strip()))


def _dinero_antes(m: re.Match) -> str:
    return m.group(1) + _monto(m.group(2), m.group(3)) + m.group(3)


def _dinero_despues(m: re.Match) -> str:
    return _monto(m.group(1), m.group(2)) + m.group(2) + m.group(3)


def _poker(m: re.Match) -> str:
    return "POKER" if m.group(0) == "PÓKER" else f"{m.group(1)}o{m.group(2)}"


def _comillas(texto: str, cambios: list, motivos: list) -> str:
    """Rectas y angulares a curvas, párrafo por párrafo. Si en un párrafo sobra una comilla recta, no se toca y se avisa."""
    texto = _sub(_APODO, lambda m: f"{m.group(1)}'{m.group(2)}'{m.group(3)}", texto, "comillas", cambios)
    salida = []
    for parrafo in texto.split("\n"):
        zonas = _zonas(parrafo)
        rectas = [i for i, c in enumerate(parrafo) if c == '"' and _fuera(zonas, i, i + 1)]
        letras = list(parrafo)
        if len(rectas) % 2:
            motivos.append("comillas rectas sin cerrar: no se corrigieron solas")
        else:
            for n, i in enumerate(rectas):
                letras[i] = "“" if n % 2 == 0 else "”"
        for i, c in enumerate(letras):
            if c in "«»" and _fuera(zonas, i, i + 1):
                letras[i] = "“" if c == "«" else "”"
        nuevo = "".join(letras)
        if nuevo != parrafo:
            n = sum(1 for a, b in zip(parrafo, nuevo) if a != b)
            cambios.append({"regla": "comillas", "antes": f"{n} comillas rectas o angulares", "despues": "comillas curvas “ ”"})
        salida.append(nuevo)
    return "\n".join(salida)


def paso_estilo(texto: str, ctx: dict) -> tuple[str, list[dict], list[str]]:
    cambios, motivos = [], []
    texto = _sub(_POKER, _poker, texto, "poker", cambios, saltar=_OBRA)
    texto = _sub(_DINERO_ANTES, _dinero_antes, texto, "miles_dinero", cambios)
    texto = _sub(_DINERO_DESPUES, _dinero_despues, texto, "miles_dinero", cambios)
    texto = _sub(_CANTIDAD, lambda m: m.group(1).replace(",", "."), texto, "miles_cantidad", cambios)
    texto = _comillas(texto, cambios, motivos)
    return texto, cambios, motivos


def pasos() -> list:
    """Cada paso recibe el texto de un campo y devuelve (texto, correcciones, motivos para «revisar»)."""
    from . import horarios, monedas
    return [paso_estilo, monedas.paso_monedas, horarios.paso_horarios]


def corregir_texto(texto: str, ctx: dict | None = None) -> tuple[str, list[dict], list[str]]:
    cambios, motivos = [], []
    for paso in pasos():
        texto, c, m = paso(texto, ctx or {})
        cambios += c
        motivos += m
    return texto, cambios, motivos


def _versiones(tarjeta: dict, cuales: tuple[str, ...]):
    if "tarjeta" in cuales:
        yield "tarjeta", tarjeta
    if "notas" in cuales and isinstance(tarjeta.get("version_notas"), dict):
        yield "notas", tarjeta["version_notas"]


def agregar_revisar(tarjeta: dict, motivos: list[str]) -> None:
    if motivos:
        tarjeta["revisar"] = list(dict.fromkeys([*(tarjeta.get("revisar") or []), *motivos]))


def corregir(tarjeta: dict, ctx: dict | None = None, cuales: tuple[str, ...] = ("tarjeta", "notas")) -> list[dict]:
    """Corrige la tarjeta en su lugar. Devuelve las correcciones (versión, campo, regla, antes, después)."""
    salida = []
    for nombre, v in _versiones(tarjeta, cuales):
        for campo in CAMPOS:
            if not isinstance(v.get(campo), str) or not v[campo]:
                continue
            nuevo, cambios, motivos = corregir_texto(v[campo], {**(ctx or {}), "campo": campo, "version": nombre, "tarjeta": tarjeta})
            v[campo] = nuevo
            salida += [{"version": nombre, "campo": campo, **c} for c in cambios]
            agregar_revisar(tarjeta, [f"{m} ({'título' if campo == 'titulo' else 'bajada' if campo == 'resumen' else 'texto'})" for m in motivos])
    return salida


def contexto(raiz: Path, hoy, descargar=None) -> dict:
    """Lo que necesitan los pasos: el tipo de cambio vigente (se consulta una vez por día si hay con qué descargar)."""
    from . import monedas
    cfg = monedas.configuracion(raiz)
    guardado = monedas.actualizar(raiz, hoy, descargar, cfg) if descargar else None
    return {"monedas_config": cfg, "tipo_cambio": monedas.vigentes(raiz, hoy, cfg, guardado)}


def aplicar(raiz: Path, fecha: str, corrida_id: str, tarjetas: list[dict], ctx: dict | None = None,
            cuales: tuple[str, ...] = ("tarjeta", "notas")) -> dict:
    """Corrige todas las tarjetas y anota cada corrección. Devuelve {tarjetas corregidas, correcciones por regla}."""
    lineas, por_regla, tocadas = [], {}, 0
    for t in tarjetas:
        cambios = corregir(t, {**(ctx or {}), "fecha": fecha}, cuales)
        tocadas += bool(cambios)
        for c in cambios:
            por_regla[c["regla"]] = por_regla.get(c["regla"], 0) + 1
            lineas.append({"fecha": fecha, "corrida": corrida_id, "titulo": t.get("titulo", ""), **c})
    if lineas:
        ruta = Path(raiz) / RUTA
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as f:
            for l in lineas:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    return {"tarjetas": tocadas, "reglas": por_regla}


def control(resumen: dict) -> dict | None:
    """Línea para los controles de la corrida."""
    if not resumen["tarjetas"]:
        return None
    detalle = ", ".join(f"{NOMBRES.get(k, k)}: {n}" for k, n in sorted(resumen["reglas"].items()))
    return {"motivo": f"estilo corregido sin modelo en {resumen['tarjetas']} tarjeta(s) ({detalle})"}

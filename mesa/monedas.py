"""Otras monedas con su conversión a dólares, sin modelo (pedido de Hoozh, 29 y 31 dic 2026).

Estándar de notas §1.4: «€1,5M ($1,7M)». Cuando un monto está en euros, libras, reales u otra moneda de
config/monedas.json, la tarjeta suma la conversión entre paréntesis, con la misma forma del monto (abreviado o completo).
- El tipo de cambio se consulta una vez por día, sin clave ni costo (fuente y respaldo en config/monedas.json), y queda
  en data/tipo_cambio.json con su fecha y su fuente. Si la consulta falla, vale el último guardado por unos días.
- No se convierte lo que ya trae la conversión, los límites («€5/€10») ni los «pesos» sin país.
- Cada conversión queda en el registro de estilo con el tipo, la fecha y la fuente.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .estilo import CODIGO, MULT, NUM
from .util import escribir_json, leer_json

RUTA_TIPOS = Path("data") / "tipo_cambio.json"
RUTA_CONFIG = Path("config") / "monedas.json"
NOMBRE = {"EUR": "euros", "GBP": "libras", "BRL": "reales", "MXN": "pesos mexicanos", "ARS": "pesos argentinos",
          "CLP": "pesos chilenos", "COP": "pesos colombianos", "UYU": "pesos uruguayos", "PEN": "soles",
          "CAD": "dólares canadienses", "AUD": "dólares australianos", "HKD": "dólares de Hong Kong", "KRW": "wones",
          "JPY": "yenes", "CNY": "yuanes", "INR": "rupias", "CZK": "coronas checas", "CHF": "francos suizos"}
_UNIDAD = {"mil millones": 1e9, "b": 1e9, "millones": 1e6, "millón": 1e6, "m": 1e6, "mm": 1e6, "mil": 1e3, "k": 1e3}


def configuracion(raiz: Path) -> dict:
    return leer_json(Path(raiz) / RUTA_CONFIG, {}) or {}


# ---------------------------------------------------------------- tipo de cambio

def _de_frankfurter(texto: str) -> tuple[dict, str]:
    filas = json.loads(texto)
    tipos = {f["quote"].upper(): float(f["rate"]) for f in filas if f.get("base", "").upper() == "USD" and f.get("rate")}
    return tipos, max((f.get("date", "") for f in filas), default="")


def _de_respaldo(texto: str) -> tuple[dict, str]:
    d = json.loads(texto)
    if d.get("result") != "success":
        raise ValueError("sin resultado")
    fecha = datetime.fromtimestamp(int(d.get("time_last_update_unix", 0)), timezone.utc).date().isoformat()
    return {k.upper(): float(v) for k, v in d["rates"].items()}, fecha


def actualizar(raiz: Path, hoy: date, descargar, cfg: dict | None = None) -> dict:
    """Consulta el tipo de cambio del día (una vez) y lo guarda. Nunca lanza: si falla, devuelve lo guardado."""
    raiz, cfg = Path(raiz), cfg or configuracion(raiz)
    guardado = leer_json(raiz / RUTA_TIPOS, {}) or {}
    if guardado.get("consultado", "")[:10] == hoy.isoformat() or not cfg.get("activa", True):
        return guardado
    codigos = sorted(cfg.get("monedas") or {})
    for origen, lector in ((cfg.get("fuente"), _de_frankfurter), (cfg.get("respaldo"), _de_respaldo)):
        if not origen or not origen.get("url"):
            continue
        try:
            r = descargar(origen["url"].replace("{monedas}", ",".join(c.lower() for c in codigos)))
            if r.estado != 200:
                continue
            tipos, fecha = lector(r.texto)
            tipos = {c: tipos[c] for c in codigos if tipos.get(c, 0) > 0}
            if len(tipos) < max(1, len(codigos) // 2):
                continue
            nuevo = {"fecha": fecha or hoy.isoformat(), "consultado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "fuente": origen.get("nombre", ""), "base": "USD", "tipos": {**(guardado.get("tipos") or {}), **tipos}}
            escribir_json(raiz / RUTA_TIPOS, nuevo)
            return nuevo
        except Exception:
            continue
    return guardado


def vigentes(raiz: Path, hoy: date, cfg: dict | None = None, guardado: dict | None = None) -> dict | None:
    """Los tipos guardados, si no pasaron los días de validez. None si no hay o están vencidos."""
    cfg = cfg or configuracion(raiz)
    g = guardado if guardado is not None else (leer_json(Path(raiz) / RUTA_TIPOS, {}) or {})
    if not cfg.get("activa", True) or not g.get("tipos") or not g.get("consultado"):
        return None
    try:
        dias = (hoy - date.fromisoformat(g["consultado"][:10])).days
    except ValueError:
        return None
    return {**g, "config": cfg} if dias <= int(cfg.get("dias_validez", 7)) else None


# ---------------------------------------------------------------- conversión

def _valor(numero: str, mult: str) -> float | None:
    partes = re.split(r"[.,]", numero)
    unidad = _UNIDAD.get(re.sub(r"\s+", " ", mult.strip()).lower() if mult.strip() not in ("M", "MM", "K", "k", "B") else mult.strip().lower())
    if mult.strip() and not unidad:
        return None
    if len(partes) == 1:
        base = float(partes[0])
    elif all(len(p) == 3 for p in partes[1:]):
        base = float("".join(partes))                      # miles: 1,500,000 o 3,600 millones
    elif len(partes) == 2:
        base = float(partes[0] + "." + partes[1])          # decimal: 1,5 (abreviado) o 5.50
    elif all(len(p) == 3 for p in partes[1:-1]) and len(partes[-1]) <= 2:
        base = float("".join(partes[:-1]) + "." + partes[-1])
    else:
        return None
    return base * (unidad or 1)


def _tres_cifras(x: float) -> int:
    if x < 1000:
        return round(x)
    cifras = len(str(int(x)))
    return int(round(x, 3 - cifras))


def en_dolares(usd: float, mult: str) -> str:
    """El monto en dólares con la forma del original: abreviado con coma decimal o completo con coma de miles."""
    m = mult.strip()
    if m:
        palabra = m.lower() in ("millones", "millón", "mil millones", "mil")
        for unidad, corta, larga in ((1e6, "M", "millones"), (1e3, "K" if m != "k" else "k", "mil")):
            if usd >= unidad * 0.95:
                n = usd / unidad
                cifra = f"{n:.1f}".replace(".", ",") if n < 100 else f"{_tres_cifras(n):,}"  # «$1,060 millones»
                cifra = cifra[:-2] if cifra.endswith(",0") else cifra
                if palabra and unidad == 1e3 and m.lower() != "mil":
                    break  # «CL$100 millones» son miles de dólares: va completo, «$97,500»
                if palabra:
                    return f"${cifra} {'millón' if larga == 'millones' and cifra == '1' else larga}"
                return f"${cifra}{corta}"
    if usd < 10:
        return f"${usd:.2f}"
    return f"${_tres_cifras(usd):,}"


def _patrones(cfg: dict) -> tuple[re.Pattern, re.Pattern, dict]:
    de_simbolo, de_palabra = {}, {}
    for codigo, m in (cfg.get("monedas") or {}).items():
        for s in m.get("simbolos") or []:
            de_simbolo[s] = codigo
        for p in m.get("palabras") or []:
            de_palabra[p.lower()] = codigo
    simbolos = "|".join(re.escape(s) for s in sorted(de_simbolo, key=len, reverse=True)) or r"(?!x)x"
    palabras = "|".join(re.escape(p).replace(r"\ ", r"\s") for p in sorted(de_palabra, key=len, reverse=True)) or r"(?!x)x"
    codigos = "|".join(sorted(cfg.get("monedas") or {})) or r"(?!x)x"
    antes = re.compile(rf"(?<![A-Za-z$/(])((?:{simbolos})\s?|(?:{codigos})\s)({NUM})({MULT})(?![\d/])")
    despues = re.compile(rf"(?<![\w$€£¥₩₹.,/(])({NUM})({MULT})(\s?(?:{simbolos})(?![\w$])|\s(?:{codigos})\b|\s(?:de\s)?(?:{palabras})\b)(?!/)", re.I)
    return antes, despues, {"simbolo": de_simbolo, "palabra": de_palabra}


_YA = re.compile(r"\s?\((?:unos\s|cerca\sde\s|aproximadamente\s|aprox\.\s)?(?:US)?\$")


def paso_monedas(texto: str, ctx: dict):
    tc = ctx.get("tipo_cambio")
    cfg = (tc or {}).get("config") or ctx.get("monedas_config") or {}
    if not cfg.get("monedas"):
        return texto, [], []
    from .estilo import _fuera, _zonas
    antes, despues, mapa = _patrones(cfg)
    zonas, cambios, motivos, hechos, cortes, hallados = _zonas(texto), [], [], set(), [], []
    for patron, orden in ((antes, "antes"), (despues, "despues")):
        for m in patron.finditer(texto):
            if not _fuera(zonas, *m.span()) or texto[max(0, m.start() - 1):m.start()] == "(":
                continue
            if orden == "antes":
                marca, numero, mult = m.group(1).strip(), m.group(2), m.group(3)
                codigo = mapa["simbolo"].get(marca) or (marca if marca in cfg["monedas"] else None)
            else:
                numero, mult, marca = m.group(1), m.group(2), re.sub(r"^de\s", "", m.group(3).strip(), flags=re.I)
                codigo = mapa["simbolo"].get(marca) or mapa["palabra"].get(re.sub(r"\s+", " ", marca.lower())) or (marca.upper() if marca.upper() in cfg["monedas"] else None)
            valor = _valor(numero, mult)
            if not codigo or valor is None:
                continue
            if _YA.match(texto[m.end():]):
                hechos.add((codigo, valor))  # ya trae la conversión: ese monto no se vuelve a convertir en este campo
            else:
                hallados.append((m, codigo, valor, mult))
    for m, codigo, valor, mult in sorted(hallados, key=lambda h: h[0].start()):
        if (codigo, valor) in hechos:
            continue
        hechos.add((codigo, valor))
        tipo = ((tc or {}).get("tipos") or {}).get(codigo)
        if not tipo:
            motivos.append(f"monto en {NOMBRE.get(codigo, codigo)} sin conversión a dólares: no hay tipo de cambio vigente")
            continue
        dolares = en_dolares(valor / tipo, mult)
        cortes.append((m.end(), f" ({dolares})"))
        cambios.append({"regla": "conversion", "antes": m.group(0), "despues": f"{m.group(0)} ({dolares})", "moneda": codigo,
                        "tipo": tipo, "fecha_tipo": tc.get("fecha"), "fuente_tipo": tc.get("fuente")})
        if codigo in (cfg.get("revisar") or {}):
            motivos.append(f"{cfg['revisar'][codigo]} ({tipo:,.0f} por dólar, {tc.get('fecha')})")
    for pos, agregado in sorted(cortes, reverse=True):
        texto = texto[:pos] + agregado + texto[pos:]
    return texto, cambios, list(dict.fromkeys(motivos))

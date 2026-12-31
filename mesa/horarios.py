"""Horarios en UTC-3, sin modelo (reglas comunes de SEI §4; pedido de Hoozh, 31 dic 2026).

«20:00 GMT» → «17:00 (UTC-3)»; «02:00 CET» → «22:00 (UTC-3)». Sólo actúa cuando el texto nombra el huso.
- Husos con horario fijo (GMT, UTC, CET, CEST, EST, EDT, PST, PDT, BST, MSK, UTC+N): se convierten solos.
- «ET», «PT» y las horas «de Londres», «de España» o «europea» cambian con el horario de verano: se convierten con la
  fecha de la tarjeta.
- Si la conversión cruza la medianoche, la hora se convierte y la tarjeta queda para revisar, porque la fecha del
  texto puede cambiar.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DESTINO = timezone(timedelta(hours=-3))
FIJOS = {"GMT": 0, "UTC": 0, "WET": 0, "BST": 1, "CET": 1, "CEST": 2, "EET": 2, "EEST": 3, "MSK": 3, "EST": -5, "EDT": -4,
         "PST": -8, "PDT": -7, "BRT": -3, "ART": -3}
VARIABLES = {"ET": "America/New_York", "PT": "America/Los_Angeles",
             "hora del este": "America/New_York", "hora del pacífico": "America/Los_Angeles",
             "hora de londres": "Europe/London", "hora del reino unido": "Europe/London", "hora británica": "Europe/London",
             "hora de españa": "Europe/Madrid", "hora peninsular": "Europe/Madrid", "hora española": "Europe/Madrid",
             "hora europea": "Europe/Berlin", "hora central europea": "Europe/Berlin", "hora de europa central": "Europe/Berlin",
             "hora de las vegas": "America/Los_Angeles", "hora de nueva york": "America/New_York",
             "hora de moscú": "Europe/Moscow", "hora de brasilia": "America/Sao_Paulo", "hora de argentina": "America/Argentina/Buenos_Aires",
             "hora argentina": "America/Argentina/Buenos_Aires", "hora de brasil": "America/Sao_Paulo"}

_HORA = r"(\d{1,2})(?:[:.h](\d{2}))?\s?(a\.?\s?m\.?|p\.?\s?m\.?|AM|PM|h|hs|horas)?"
_HUSO = (r"(?:UTC|GMT)\s?[+−-]\s?\d{1,2}(?::\d{2})?|" + "|".join(sorted(FIJOS, key=len, reverse=True)) + r"|ET|PT|"
         + "|".join(k.replace(" ", r"\s") for k in sorted(VARIABLES, key=len, reverse=True) if " " in k))
_RANGO = re.compile(rf"(?<![\d$€£.,:]){_HORA}(\s(?:a|y|hasta)\s(?:las\s)?|\s?[-–]\s?){_HORA}\s?\(?(?:de\s|del\s)?({_HUSO})\b\)?", re.I)
_UNA = re.compile(rf"(?<![\d$€£.,:]){_HORA}\s?\(?(?:de\s|del\s)?({_HUSO})\b\)?", re.I)
_YA = re.compile(r"UTC\s?[-−]\s?0?3\b", re.I)


def _desfase(huso: str, dia: date) -> timedelta | None:
    h = re.sub(r"\s+", " ", huso.strip())
    if h.upper() in FIJOS:
        return timedelta(hours=FIJOS[h.upper()])
    m = re.fullmatch(r"(?:UTC|GMT)\s?([+−-])\s?(\d{1,2})(?::(\d{2}))?", h, re.I)
    if m:
        d = timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        return d if m.group(1) == "+" else -d
    zona = VARIABLES.get(h if h in ("ET", "PT") else h.lower())
    if zona:
        return datetime(dia.year, dia.month, dia.day, 12, tzinfo=ZoneInfo(zona)).utcoffset()
    return None


def _minutos(hora: str, minutos: str | None, sufijo: str | None) -> int | None:
    h, m = int(hora), int(minutos or 0)
    s = re.sub(r"[\s.]", "", sufijo or "").lower()
    if s in ("am", "pm"):
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if s == "pm" else 0)
    elif not minutos and not s:
        return None  # un número suelto antes de un huso no es un horario
    return h * 60 + m if h < 24 and m < 60 else None


def _convertir(minutos: int, desfase: timedelta) -> tuple[str, int]:
    total = minutos - int(desfase.total_seconds() // 60) - 180
    return f"{(total // 60) % 24:02d}:{total % 60:02d}", total // 1440


def paso_horarios(texto: str, ctx: dict):
    from .estilo import _fuera, _zonas
    try:
        dia = date.fromisoformat(str(ctx.get("fecha") or "")[:10])
    except ValueError:
        dia = date.today()
    cambios, motivos, zonas = [], [], _zonas(texto)

    def aviso(original: str, salto: int) -> None:
        if salto:
            motivos.append(f"el horario «{original.strip()}» pasa al día {'anterior' if salto < 0 else 'siguiente'} en UTC-3: revise la fecha")

    def rango(m: re.Match) -> str:
        desfase = _desfase(m.group(8), dia)
        a, b = _minutos(m.group(1), m.group(2), m.group(3) or m.group(7)), _minutos(m.group(5), m.group(6), m.group(7))
        if desfase is None or a is None or b is None or _YA.search(m.group(8)) or not _fuera(zonas, *m.span()):
            return m.group(0)
        (ha, sa), (hb, sb) = _convertir(a, desfase), _convertir(b, desfase)
        nuevo = f"{ha}{m.group(4) if m.group(4).strip() else ' a '}{hb} (UTC-3)"
        cambios.append({"regla": "horario", "antes": m.group(0), "despues": nuevo})
        aviso(m.group(0), sa or sb)
        return nuevo

    def una(m: re.Match) -> str:
        desfase, minutos = _desfase(m.group(4), dia), _minutos(m.group(1), m.group(2), m.group(3))
        if desfase is None or minutos is None or _YA.search(m.group(4)) or not _fuera(zonas, *m.span()):
            return m.group(0)
        hora, salto = _convertir(minutos, desfase)
        nuevo = f"{hora} (UTC-3)"
        cambios.append({"regla": "horario", "antes": m.group(0), "despues": nuevo})
        aviso(m.group(0), salto)
        return nuevo

    texto = _RANGO.sub(rango, texto)
    zonas = _zonas(texto)
    return _UNA.sub(una, texto), cambios, list(dict.fromkeys(motivos))

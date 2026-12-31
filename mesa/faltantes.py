"""El dato faltante va al campo «revisar» y no al título ni al texto público (decisión de Hoozh, 31 dic 2026).

Las marcas «[nacionalidad a confirmar]», «(moneda a confirmar)» y cualquier corchete «[… a confirmar]», «[CONFLICTO: …]»
o «[NO CONFIRMADO]» siguen en el dato del día (data/dias), porque el barrido las usa: cuando la base confirma el país de
un jugador, «Nombre [nacionalidad a confirmar]» pasa a «Nombre (País)». Lo que cambia es lo que se publica: al armar la
página, la marca que quede se quita del título, la bajada y el texto (también en docs/datos/tarjetas.json, de donde leen
el administrador y MULTI) y el faltante se anota en «revisar», que sólo ve el administrador.
Sin modelo. No toca los enlaces [texto](dirección) ni otros corchetes («[2-Day]»).
"""

from __future__ import annotations

import re

CAMPOS = ("titulo", "resumen", "cuerpo")
_NOMBRE_CAMPO = {"titulo": "título", "resumen": "bajada", "cuerpo": "texto"}
_NACIONALIDAD = re.compile(r"((?:[A-ZÁÉÍÓÚÑ][\wáéíóúñü'’.-]*\s?){1,4})?\s*\[nacionalidad a confirmar\]")
_MONEDA = re.compile(r"((?:US\$|U\$S|\$)\s?\d[\d.,]*(?:\s?(?:mil millones|millones|millón|mil|M|K|k)\b)?)?\s*\(moneda a confirmar\)")
_CORCHETE = re.compile(r"\s*\[(?=[^\]\n]{0,80}(?:confirmar|CONFLICTO|NO CONFIRMAD|no confirmad|dato faltante|sin dato))[^\]\n]{1,140}\](?!\()", re.I)
_COLGADA = re.compile(r"\b(?:de|del|por|con|a|al|en|un|una|el|la|los|las|y|o|que|como|ante|tras|fue|son|es)\s*(?=[.,;:!?]|$)", re.I)


def _ordenar(texto: str) -> str:
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    texto = re.sub(r"\s+([.,;:!?])", r"\1", texto)
    texto = re.sub(r"\(\s*\)", "", texto)
    return re.sub(r"[ \t]+\n", "\n", texto).strip()


def limpiar_texto(texto: str, campo: str = "cuerpo") -> tuple[str, list[str]]:
    """Quita las marcas de dato faltante. Devuelve el texto y los motivos para «revisar».
    Un texto sin marcas vuelve idéntico; los párrafos se conservan."""
    if not texto or not (_NACIONALIDAD.search(texto) or _MONEDA.search(texto) or _CORCHETE.search(texto)):
        return texto, []
    motivos, donde = [], _NOMBRE_CAMPO.get(campo, campo)

    def nacionalidad(m: re.Match) -> str:
        nombre = (m.group(1) or "").strip()
        motivos.append(f"falta la nacionalidad de {nombre}" if nombre else "falta una nacionalidad")
        return m.group(1).rstrip() if m.group(1) else ""

    def moneda(m: re.Match) -> str:
        motivos.append(f"moneda sin confirmar en «{m.group(1)}»: la fuente sólo indica «$»" if m.group(1) else "moneda sin confirmar: la fuente sólo indica «$»")
        return m.group(1) or ""

    parrafos = []
    for parrafo in texto.split("\n"):
        if not (_NACIONALIDAD.search(parrafo) or _MONEDA.search(parrafo) or _CORCHETE.search(parrafo)):
            parrafos.append(parrafo)
            continue
        abria = parrafo.lstrip()[:1] == "["
        parrafo = _MONEDA.sub(moneda, _NACIONALIDAD.sub(nacionalidad, parrafo))
        oraciones = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡“\"])", parrafo) if campo != "titulo" else [parrafo]
        salida = []
        for o in oraciones:
            marcas = _CORCHETE.findall(o)
            if not marcas:
                salida.append(o)
                continue
            limpia, marca = _ordenar(_CORCHETE.sub("", o)), marcas[0].strip()
            if _COLGADA.search(limpia) and campo != "titulo" and len(oraciones) > 1:
                motivos.append(f"dato por confirmar en {'la' if donde == 'bajada' else 'el'} {donde} ({marca}): se quitó la oración «{limpia[:90]}»")
                continue
            motivos.append(f"dato por confirmar en {'la' if donde == 'bajada' else 'el'} {donde} ({marca})"
                           + (": la frase puede haber quedado incompleta" if _COLGADA.search(limpia) else ""))
            salida.append(limpia)
        limpio = _ordenar(" ".join(salida))
        if limpio[:1].islower() and abria:  # la marca abría la frase: quedó sin sujeto
            limpio = limpio[0].upper() + limpio[1:]
            motivos.append(f"{'la' if donde == 'bajada' else 'el'} {donde} empezaba con un dato por confirmar: puede haber quedado sin sujeto")
        parrafos.append(limpio)
    return "\n".join(parrafos), list(dict.fromkeys(motivos))


def limpiar(x: dict, campos: tuple[str, ...] = CAMPOS) -> list[str]:
    """Limpia los campos de un texto (la tarjeta o su versión de NOTAS) en su lugar. Devuelve los motivos."""
    motivos = []
    for campo in campos:
        if isinstance(x.get(campo), str) and x[campo]:
            x[campo], m = limpiar_texto(x[campo], campo.replace("original_", ""))
            motivos += m
    return list(dict.fromkeys(motivos))

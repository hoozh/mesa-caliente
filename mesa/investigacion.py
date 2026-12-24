"""Investigación de pago para las tarjetas más fuertes del día (aprobada por Hoozh el 20 dic 2026).

Para las 3 tarjetas con más puntaje del barrido, antes de redactar:
- fuentes hermanas: otros medios del registro y de la base que cubrieron el mismo hecho (sin modelo; su texto entra en la
  extracción de Haiku);
- búsqueda web (1 o 2 búsquedas) y fuente oficial (lectura del comunicado, blog o publicación de la parte): una llamada
  al modelo chico con las herramientas de búsqueda y lectura del servidor. Devuelve reacciones, contexto y la URL oficial.

Tope propio por día (config «notas_tarjetas.investigacion.tope_usd_dia»), con tipo de costo «investigacion_tarjetas»,
aparte del tope de redacción. Si el día llega al tope, la tarjeta se redacta sin investigación y queda anotado.
"""
from __future__ import annotations

import json
import os
import re

from .contexto import mismo_evento

# Puntaje sin modelo: cuánto puede ganar la tarjeta con reacciones y contexto.
TIPOS_CON_VOCES = {"A", "E", "F", "G", "I"}   # industria o polémica, obituario, entrevista, redes, salas
REGIONES_LATAM = {"latam", "argentina"}


def puntaje(t: dict, letra: str) -> float:
    """Más fuentes (más cobertura), tipos donde importan las voces, ángulo latinoamericano y temas en discusión."""
    p = 2.0 * min(len(t.get("fuentes") or []), 4)
    p += 3 if letra in TIPOS_CON_VOCES else 0
    p += 2 if t.get("_latam") or (t.get("region") or "") in REGIONES_LATAM else 0
    p += 1 if t.get("clasificacion") == "en_discusion" else 0
    p += 1 if t.get("personalidad") or t.get("tema") else 0
    return p


def elegir(tarjetas: list[dict], letras: dict[str, str], n: int = 3) -> set[str]:
    """Ids (_nid) de las n tarjetas con más puntaje; sin rumores ni tarjetas sin fuentes."""
    aptas = [t for t in tarjetas if t.get("clasificacion") != "rumor" and t.get("fuentes")]
    aptas.sort(key=lambda t: puntaje(t, letras.get(t["_nid"], "")), reverse=True)
    return {t["_nid"] for t in aptas[:n]}


def hermanas(t: dict, nid: str, noticias: list[dict], maximo: int = 3) -> list[dict]:
    """Fuentes de otros medios sobre el mismo hecho: noticias de la base marcadas como duplicado de esta, o del mismo
    día o el anterior con titular del mismo evento. Sin modelo."""
    propias = {(f.get("url") or "").strip() for f in t.get("fuentes") or []}
    titulo, dia = t.get("titulo", ""), nid[:10]
    salida: list[dict] = []
    for n in noticias:
        if n.get("id") == nid:
            continue
        mismo = n.get("duplicado_de") == nid or (
            abs(_dias(n.get("fecha", ""), dia)) <= 1 and titulo and mismo_evento(n.get("titulo", ""), titulo))
        if not mismo:
            continue
        for f in n.get("fuentes") or []:
            url = (f.get("url") or "").strip()
            if url and url not in propias and url not in {x["url"] for x in salida}:
                salida.append({"nombre": f.get("nombre") or url, "url": url, "clase": "hermana"})
    return salida[:maximo]


def _dias(a: str, b: str) -> int:
    from datetime import date
    try:
        return (date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days
    except ValueError:
        return 99


SISTEMA = """Usted investiga para la redacción de una noticia breve de poker en español (GipsyTeam LATAM).
Con la herramienta de búsqueda (como máximo {busquedas} búsquedas) y la de lectura de páginas, encuentre:
1. La fuente oficial: el comunicado, blog, sitio o publicación en redes de la parte protagonista (sala, organizador,
   jugador). Solo si existe y es de la parte; no un medio que la cita.
2. Reacciones y otras voces: jugadores, organizadores u otros medios, distintos del protagonista, que opinen o aporten
   algo que las fuentes dadas no tienen. Cada una con quién es y lo que dice y la URL donde aparece. «cita_literal» es
   verdadero solo si «dice» copia palabra por palabra lo que la persona dijo (hasta 25 palabras, en su idioma original);
   si lo resume o lo traduce, es falso.
3. Contexto: causas, antecedentes o consecuencias para los jugadores que expliquen el hecho, con su URL.
Reglas: solo lo que leyó en los resultados, con la URL exacta de la página (no la portada de un sitio); nada de memoria. No repita lo que ya dicen las fuentes
dadas. Si no encuentra nada útil, devuelva listas vacías. Fechas en formato AAAA-MM-DD si la página las da.
Responda únicamente con un objeto JSON:
{{"oficial": {{"nombre": "...", "url": "..."}} o null,
 "reacciones": [{{"quien": "...", "quien_es": "...", "dice": "...", "cita_literal": true, "url": "...", "fecha": "..."}}],
 "contexto": [{{"dato": "...", "url": "..."}}]}}"""


def mensaje(t: dict, fuentes: list[dict]) -> str:
    return "\n".join([
        f"Titular: {t.get('titulo', '')}", f"Bajada: {t.get('resumen', '')}", "",
        "Fuentes que la redacción ya tiene (no repetir lo que dicen):",
        *[f"- {f.get('nombre', '')}: {f.get('url', '')}" for f in fuentes]])


def _json(texto: str) -> dict:
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", (texto or "").strip())
    i, f = texto.find("{"), texto.rfind("}")
    if i < 0 or f <= i:
        return {}
    try:
        return json.loads(texto[i:f + 1])
    except json.JSONDecodeError:
        return {}


def llamador_busqueda(cfg: dict):
    """Llamada con las herramientas de búsqueda y lectura del servidor. Devuelve (texto, uso) con el número de búsquedas
    y lecturas en el uso."""
    import anthropic

    clave = (os.environ.get("ANTHROPIC_API_KEY_PRUEBA") or os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    cliente = anthropic.Anthropic(api_key=clave, timeout=300.0, max_retries=2)

    def llamar(sistema, texto, modelo, max_tokens, busquedas, lecturas, esfuerzo):
        herramientas = [{"type": "web_search_20250305", "name": "web_search", "max_uses": busquedas},
                        {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": lecturas, "max_content_tokens": 6000}]
        mensajes = [{"role": "user", "content": texto}]
        uso = {"tokens_entrada": 0, "tokens_salida": 0, "tokens_cache_escritura": 0, "tokens_cache_lectura": 0,
               "busquedas": 0, "lecturas": 0}
        partes: list[str] = []
        for _ in range(4):  # pause_turn: se devuelve el turno tal cual y se sigue
            r = cliente.messages.create(model=modelo, max_tokens=max_tokens, system=sistema, messages=mensajes,
                                        tools=herramientas,
                                        extra_body={"output_config": {"effort": esfuerzo}} if esfuerzo else None)
            u = r.usage
            uso["tokens_entrada"] += u.input_tokens
            uso["tokens_salida"] += u.output_tokens
            uso["tokens_cache_escritura"] += int(getattr(u, "cache_creation_input_tokens", 0) or 0)
            uso["tokens_cache_lectura"] += int(getattr(u, "cache_read_input_tokens", 0) or 0)
            st = getattr(u, "server_tool_use", None)
            uso["busquedas"] += int(getattr(st, "web_search_requests", 0) or 0) if st else 0
            uso["lecturas"] += int(getattr(st, "web_fetch_requests", 0) or 0) if st else 0
            partes = [b.text for b in r.content if getattr(b, "type", "") == "text"]
            uso["cortada"] = r.stop_reason == "max_tokens"
            if r.stop_reason != "pause_turn":
                break
            mensajes = [mensajes[0], {"role": "assistant", "content": r.content}]
        return "".join(partes), uso

    return llamar


def costo(uso: dict, modelo: str, precios: dict, por_busqueda: float) -> float:
    from .preparar.nota import costo as costo_tokens
    return round(costo_tokens(modelo, uso, precios) + uso.get("busquedas", 0) * por_busqueda, 6)


def investigar(t: dict, fuentes: list[dict], cfg: dict, precios: dict, llamar) -> dict:
    """Una llamada. Devuelve {"oficial", "reacciones", "contexto", "uso", "costo_usd"}."""
    modelo = cfg.get("modelo", "claude-haiku-5-5")
    texto, uso = llamar(SISTEMA.format(busquedas=int(cfg.get("busquedas", 2))), mensaje(t, fuentes), modelo,
                        int(cfg.get("max_tokens", 3000)), int(cfg.get("busquedas", 2)), int(cfg.get("lecturas", 2)),
                        cfg.get("esfuerzo", "low"))
    datos = _json(texto)
    if uso.get("cortada") or (texto.strip() and not datos):
        # Respuesta cortada o sin JSON legible (21–24 dic: 5 de 12, todas con la salida en el tope): se anota.
        uso["sin_json"] = True
    vistas = {(f.get("url") or "").strip() for f in fuentes}
    oficial = datos.get("oficial") if isinstance(datos.get("oficial"), dict) else None
    if oficial and (not str(oficial.get("url", "")).startswith("http") or oficial["url"] in vistas):
        oficial = None
    titulo = (t.get("titulo") or "").lower()
    # Otras voces: no el protagonista repitiendo lo que ya dijo en la fuente (prueba del 20 dic, Kevin Martin).
    reacciones = [x for x in datos.get("reacciones") or [] if isinstance(x, dict) and _url_util(x.get("url"))
                  and not (x.get("quien") and str(x["quien"]).lower() in titulo)]
    contexto = [x for x in datos.get("contexto") or [] if isinstance(x, dict) and _url_util(x.get("url"))]
    return {"oficial": oficial, "reacciones": reacciones[:4], "contexto": contexto[:3], "uso": uso,
            "costo_usd": costo(uso, modelo, precios, float(cfg.get("usd_por_busqueda", 0.01)))}


def _url_util(url) -> bool:
    """Una página concreta: con ruta (no la portada de un sitio)."""
    m = re.match(r"https?://[^/]+(/.*)?$", str(url or ""))
    return bool(m and m.group(1) and m.group(1).strip("/"))


def lineas(inv: dict) -> list[str]:
    """Para el redactor: lo encontrado, con su enlace y atribución."""
    salida: list[str] = []
    if inv.get("reacciones"):
        salida += ["", "Reacciones y otras voces encontradas (úsenlas solo si aportan; siempre con quién lo dice y su enlace; "
                       "si «cita_literal» es falso, no van entre comillas):",
                   *[f"- {x.get('quien', '')} ({x.get('quien_es', '')}){' ' + x['fecha'] if x.get('fecha') else ''}: "
                     f"{x.get('dice', '')} [cita_literal: {str(bool(x.get('cita_literal'))).lower()}] [{x['url']}]"
                     for x in inv["reacciones"]]]
    if inv.get("contexto"):
        salida += ["", "Contexto encontrado (causas, antecedentes o consecuencias; con su enlace):",
                   *[f"- {x.get('dato', '')} [{x['url']}]" for x in inv["contexto"]]]
    return salida


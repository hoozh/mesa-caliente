"""Base de datos de SEI sobre el registro de Mesa Caliente (pedido de Hoozh, 10 dic 2026).

Sin modelo y sin costo. Lee el registro (data/registro/hechos.jsonl), los textos publicados
(docs/datos/tarjetas.json), las correcciones de Hoozh (data/ediciones.json), el estado de las fuentes
(config/fuentes.json) y, si está el repositorio privado, el archivo de resultados; y escribe una vista
normalizada que NOTAS, MULTI, BIBLIO y el administrador leen sin volver a investigar:

- data/base/noticias.json   una ficha por noticia publicada: fecha, semana, tipo, tipo de nota (A a I, estándar
                            de notas §1.7), clasificación, sección, salas, jugadores, torneo, países, cifras,
                            fuentes (con dominio, clase y estado), duplicado_de y qué le falta.
- data/base/fuentes.json    confiabilidad por fuente, con la regla a la vista.
- data/base/auditoria.json  huecos del registro: sin fuente propia, duplicados, fuentes caídas, cobertura.
- <privado>/resultados/base_archivo.json  el archivo de resultados, una ficha por nota (nunca en el repositorio público).

No cambia ni borra nada del registro: los duplicados se marcan, no se eliminan.
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import calidad, dolares
from .registro import cargar_salas, detectar_salas, leer_jsonl
from .util import RAIZ, escribir_json, leer_json

# ---------------------------------------------------------------- tipo de nota (estándar de notas §1.6 y §1.7)

TIPOS_NOTA = {"A": "Industria, polémica o software", "B": "Anuncio de evento", "C": "Resultado individual",
              "D": "Resumen de festival", "E": "Obituario", "F": "Entrevista", "G": "Repaso de redes",
              "H": "Análisis de manos", "I": "Noticias de salas"}
_ENTREVISTA = re.compile(r"\bentrevista|\binterview|\bconvers[oó] con\b|\bhabl[oó] con\b", re.I)
_REDES = re.compile(r"\bredes\b|\btuit|\btweet|\bviral|\bX \(|\bInstagram\b|\bReddit\b", re.I)
_MANOS = re.compile(r"\ban[aá]lisis de (la |una )?mano|\bmano contra\b|\bhand (history|analysis)|\bc[oó]mo jug[oó]\b", re.I)
_FESTIVAL = re.compile(r"\bcampeones\b|\bresumen\b|\bcierra\b|\bfinaliz[oó]\b|\bconcluy[oó]\b|\bbalance\b|\btodos los ganadores\b", re.I)


def tipo_nota(hecho: dict) -> tuple[str, str]:
    """Letra A a I y de dónde sale. «tipo» es el del registro; lo demás son señales del titular (a revisar)."""
    titulo, tipo = hecho.get("titulo") or "", hecho.get("tipo") or ""
    if tipo == "obituario":
        return "E", "tipo del registro"
    if _ENTREVISTA.search(titulo):
        return "F", "titular (a revisar)"
    if _MANOS.search(titulo):
        return "H", "titular (a revisar)"
    if tipo == "resultado":
        if len(hecho.get("jugadores") or []) >= 4 or _FESTIVAL.search(titulo):
            return "D", "varios ganadores o cierre de festival (a revisar)"
        return "C", "tipo del registro"
    if tipo == "anuncio_evento":
        return "B", "tipo del registro"
    if tipo in ("industria_polemica", "software"):
        return "A", "tipo del registro"
    if len(hecho.get("salas") or []) >= 2 or tipo == "oferta":
        return "I", "varias salas u oferta (a revisar)"
    if _REDES.search(titulo):
        return "G", "titular (a revisar)"
    return "A", "sin tipo claro: A breve (a revisar)"


# ---------------------------------------------------------------- cifras

_MONEDAS = r"AR\$|R\$|MX\$|NT\$|HK\$|A\$|C\$|\$|€|£|¥"
_CODIGOS = r"USD|EUR|GBP|BRL|ARS|MXN|CLP|COP|PEN|UYU|CAD|AUD"
_N = r"\d[\d.,]*\d|\d"
_MULT = r"(?:\s?(?:mil millones|millones|millón|mil|M|K|k|B)\b)?"
_MONTO = re.compile(rf"(?<![\w])({_MONEDAS})\s?({_N})({_MULT})|(?<![\w])({_CODIGOS})\s?({_N})({_MULT})")
_UNIDADES = ("entradas", "inscripciones", "inscriptos", "inscritos", "jugadores", "participantes", "entries", "manos", "torneos", "eventos")
_CANTIDAD = re.compile(rf"(?<![\w$.,])({_N})\s({'|'.join(_UNIDADES)})\b", re.I)
_FACTOR = {"k": 1e3, "mil": 1e3, "m": 1e6, "millón": 1e6, "millones": 1e6, "b": 1e9, "mil millones": 1e9}


def _numero(texto: str, abreviado: bool = False) -> float | None:
    """Convierte «1,516,801», «1.516.801», «5.50» o «1,4» (abreviado) en número. Un separador seguido de tres
    dígitos es de miles; si no, es decimal."""
    partes = re.split(r"[.,]", texto)
    try:
        if len(partes) == 1:
            return float(partes[0])
        if len(partes[-1]) == 3 and not abreviado:
            return float("".join(partes))
        return float("".join(partes[:-1]) + "." + partes[-1])
    except ValueError:
        return None


def cifras(texto: str) -> list[dict]:
    """Montos y cantidades del texto, con su valor numérico. Primero se normalizan los dólares (reglas comunes §4)."""
    texto = dolares.normalizar(texto or "")
    salida, vistos = [], set()
    for m in _MONTO.finditer(texto):
        moneda, numero, mult = (m.group(1) or m.group(4)), (m.group(2) or m.group(5)), (m.group(3) or m.group(6) or "").strip()
        valor = _numero(numero, bool(mult))
        if valor is None:
            continue
        valor *= _FACTOR.get(mult.lower() if mult not in ("M", "B") else mult.lower(), 1)
        clave = (moneda, round(valor, 2))
        if clave not in vistos:
            vistos.add(clave)
            salida.append({"texto": m.group(0).strip(), "valor": round(valor, 2), "moneda": moneda})
    for m in _CANTIDAD.finditer(texto):
        valor = _numero(m.group(1))
        clave = (m.group(2).lower(), valor)
        if valor is not None and clave not in vistos:
            vistos.add(clave)
            salida.append({"texto": m.group(0).strip(), "valor": valor, "unidad": m.group(2).lower()})
    return salida


def _cifras_por_campo(texto: dict) -> list[dict]:
    """Cifras de la tarjeta con el campo donde aparecen primero (titulo, resumen o cuerpo), sin repetir."""
    salida, vistos = [], set()
    for campo in ("titulo", "resumen", "cuerpo"):
        for c in cifras(texto.get(campo) or ""):
            clave = (c.get("moneda") or c.get("unidad"), c["valor"])
            if clave not in vistos:
                vistos.add(clave)
                salida.append({**c, "campo": campo})
    return salida


# ---------------------------------------------------------------- fuentes y duplicados

def dominio(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _titulo_norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", calidad.sin_tildes(t or "").lower())).strip()


def _palabras(t: str) -> set[str]:
    return {p for p in _titulo_norm(t).split() if len(p) > 3}


def marcar_duplicados(noticias: list[dict], urls_de_portada: set[str]) -> int:
    """Marca «duplicado_de» en la noticia más nueva cuando repite a otra: mismo titular, mismo artículo de origen,
    o titulares casi iguales (8 de cada 10 palabras) con hasta 3 días de diferencia. No borra nada."""
    orden = sorted(noticias, key=lambda n: (n["fecha"], n["id"]))
    por_titulo, por_url, n = {}, {}, 0
    for i, x in enumerate(orden):
        original = por_titulo.get(_titulo_norm(x["titulo"]))
        motivo = "mismo titular" if original else ""
        if not original:
            for f in x["fuentes"]:
                if f["url"] not in urls_de_portada and f["url"] in por_url:
                    original, motivo = por_url[f["url"]], "mismo artículo de origen"
                    break
        if not original:
            px, d0 = _palabras(x["titulo"]), date.fromisoformat(x["fecha"]) - timedelta(days=3)
            for y in orden[max(0, i - 60):i]:
                py = _palabras(y["titulo"])
                if date.fromisoformat(y["fecha"]) >= d0 and px and py and len(px & py) / len(px | py) >= 0.8:
                    original, motivo = y["id"], "titulares casi iguales"
                    break
        if original:
            x["duplicado_de"], x["duplicado_motivo"] = original, motivo
            n += 1
            continue
        por_titulo[_titulo_norm(x["titulo"])] = x["id"]
        for f in x["fuentes"]:
            por_url.setdefault(f["url"], x["id"])
    return n


# ---------------------------------------------------------------- fichas

def _semana(fecha: str) -> str:
    y, w, _ = date.fromisoformat(fecha).isocalendar()
    return f"{y}-W{w:02d}"


def _personalidades(raiz: Path) -> list[tuple[str, list[str]]]:
    lista = (leer_json(Path(raiz) / "config" / "personalidades.json", {}) or {}).get("personalidades", [])
    return [(p.get("id", ""), [_titulo_norm(n) for n in [p.get("nombre", ""), *p.get("alias", [])] if n]) for p in lista]


def _texto_de(tarjeta: dict, edicion: dict) -> dict:
    """Texto vigente de la tarjeta: la corrección de Hoozh manda sobre el original."""
    t = {k: tarjeta.get(k) or "" for k in ("titulo", "resumen", "cuerpo")}
    for k in t:
        if isinstance(edicion.get(k), str) and edicion[k].strip():
            t[k] = edicion[k]
    return t


_SERIES: dict | None = None


def serie_de(extra: dict | None) -> str:
    """Serie completada por lote; si quedó como propuesta y después se sumó al catálogo, la del catálogo."""
    global _SERIES
    if not extra:
        return ""
    if extra.get("serie"):
        return extra["serie"]
    if extra.get("serie_propuesta"):
        from .completar import _plano, catalogo_series
        if _SERIES is None:
            _SERIES = catalogo_series(RAIZ)
        return _SERIES.get(_plano(extra["serie_propuesta"]), "")
    return ""


def completar_hecho(hecho: dict, extra: dict | None) -> tuple[dict, list[str]]:
    """Suma lo completado por lote (mesa/completar.py) solo donde el registro está vacío. Devuelve el hecho y qué se completó."""
    if not extra:
        return hecho, []
    h, usados = dict(hecho), []
    if not h.get("pais_evento") and extra.get("pais_evento"):
        h["pais_evento"] = extra["pais_evento"]
        usados.append("pais_evento")
    if not h.get("torneo") and (extra.get("festival") or extra.get("serie")):
        h["torneo"] = extra.get("festival") or extra["serie"]
        usados.append("torneo")
    propios = [dict(j) for j in h.get("jugadores") or []]
    if not propios and extra.get("jugadores"):
        propios = [dict(j) for j in extra["jugadores"]]
        usados.append("jugadores")
    elif propios and extra.get("jugadores"):
        paises = {_titulo_norm(j["nombre"]): j.get("pais") for j in extra["jugadores"] if j.get("pais")}
        for j in propios:
            if not j.get("pais") and paises.get(_titulo_norm(j.get("nombre") or "")):
                j["pais"] = paises[_titulo_norm(j["nombre"])]
                usados.append("pais de jugador")
    h["jugadores"] = propios
    if extra.get("salas"):
        nuevas = [x for x in extra["salas"] if x not in (h.get("salas") or [])]
        if nuevas:
            h["salas"] = [*(h.get("salas") or []), *nuevas]
            usados.append("salas")
    return h, sorted(set(usados))


def ficha(hecho: dict, tarjeta: dict, edicion: dict, salas: dict, personas: list, fuentes_cfg: dict, extra: dict | None = None) -> dict:
    hecho, completados = completar_hecho(hecho, extra)
    texto = _texto_de({**tarjeta, "titulo": tarjeta.get("titulo") or hecho.get("titulo", "")}, edicion)
    todo = " ".join(texto.values())
    letra, motivo = tipo_nota({**hecho, "titulo": texto["titulo"]})
    if extra and extra.get("tipo_nota") in TIPOS_NOTA and "revisar" in motivo:  # el tipo del registro manda; solo se completa el dudoso
        letra, motivo = extra["tipo_nota"], "completado por lote"
        completados.append("tipo de nota")
    jugadores = []
    for j in hecho.get("jugadores") or []:
        nombre = (j.get("nombre") or "").strip()
        if not nombre:
            continue
        clave = _titulo_norm(nombre)
        pid = next((i for i, nombres in personas if clave in nombres), "")
        jugadores.append({"nombre": nombre, "pais": j.get("pais") or "", **({"personalidad": pid} if pid else {})})
    fuentes = []
    for f in hecho.get("fuentes") or []:
        cfg = fuentes_cfg.get(f.get("nombre"), {})
        fuentes.append({"nombre": f.get("nombre") or "", "url": f.get("url") or "", "dominio": dominio(f.get("url")),
                        "clase": f.get("clase") or cfg.get("clase") or "", "estado": cfg.get("estado") or "sin lista"})
    paises = sorted({p for p in [hecho.get("pais_evento"), *[j["pais"] for j in jugadores]] if p})
    salas_n = sorted(set(hecho.get("salas") or []) | set(detectar_salas(todo, salas)))
    n = {"id": hecho["id"], "fecha": hecho["fecha"], "semana": _semana(hecho["fecha"]), "titulo": texto["titulo"],
         "tipo": hecho.get("tipo") or "", "tipo_nota": letra, "tipo_nota_origen": motivo,
         "clasificacion": hecho.get("clasificacion") or "", "seccion": hecho.get("seccion") or "",
         "secciones": tarjeta.get("secs") or [], "salas": salas_n, "jugadores": jugadores, "torneo": hecho.get("torneo") or "",
         "pais_evento": hecho.get("pais_evento") or "", "paises": paises, "temas": hecho.get("temas_calientes") or [],
         "cifras": _cifras_por_campo(texto), "fuentes": fuentes, "n_fuentes": len(fuentes),
         "fuente_principal": fuentes[0]["nombre"] if fuentes else "", "con_texto": bool(texto["cuerpo"].strip()),
         "corregida": bool(edicion.get("historial")), "oculta": bool(edicion.get("oculta") or tarjeta.get("oculta")),
         "revisar": tarjeta.get("revisar") or [],
         "serie": serie_de(extra), "premio": (extra or {}).get("premio") or "", "completado": completados}
    faltan = []
    if not fuentes:
        faltan.append("fuente")
    if not n["con_texto"]:
        faltan.append("texto de la noticia")
    if letra in "CD" and not jugadores:
        faltan.append("jugadores")
    if letra in "BCD" and not n["torneo"]:
        faltan.append("torneo o serie")
    if letra in "BCD" and not n["pais_evento"]:
        faltan.append("país del evento")
    if letra in "CD" and not any(c.get("moneda") for c in n["cifras"]) and not n["premio"]:
        faltan.append("premio")
    if "revisar" in motivo:
        faltan.append("confirmar el tipo de nota")
    n["faltan"] = faltan
    return n


# ---------------------------------------------------------------- confiabilidad por fuente

REGLA_CONFIABILIDAD = ("Alta: fuente oficial, o medio con 10 noticias o más, al menos 15% corroboradas por otra fuente y menos de "
                       "15% en discusión o rumor. Baja: comunidad, 30% o más en discusión o rumor, o 20% o más corregidas por "
                       "Hoozh. Sin datos: menos de 5 noticias. El resto, media. Es una señal para ordenar, no un veredicto.")


def confiabilidad(noticias: list[dict], fuentes_cfg: dict, hoy: date) -> list[dict]:
    d: dict[str, dict] = defaultdict(lambda: {"noticias": 0, "exclusivas": 0, "corroboradas": 0, "dudosas": 0, "corregidas": 0,
                                               "dias": set(), "ultima": "", "clase": "", "dominios": Counter()})
    for n in noticias:
        if n.get("duplicado_de"):
            continue
        nombres = {f["nombre"] for f in n["fuentes"] if f["nombre"]}
        for f in n["fuentes"]:
            if f["nombre"] not in nombres:
                continue
            nombres.discard(f["nombre"])
            x = d[f["nombre"]]
            x["noticias"] += 1
            x["exclusivas"] += len({g["nombre"] for g in n["fuentes"]}) == 1
            x["corroboradas"] += len({g["nombre"] for g in n["fuentes"]}) > 1
            x["dudosas"] += n["clasificacion"] in ("discusion", "rumor")
            x["corregidas"] += n["corregida"]
            x["dias"].add(n["fecha"]); x["ultima"] = max(x["ultima"], n["fecha"])
            x["clase"] = x["clase"] or f["clase"]; x["dominios"][f["dominio"]] += 1
    salida = []
    for nombre in sorted(set(d) | set(fuentes_cfg)):
        x, cfg = d.get(nombre) or d.default_factory(), fuentes_cfg.get(nombre, {})
        total, clase = x["noticias"], cfg.get("clase") or x["clase"]
        pct = lambda k: round(100 * x[k] / total) if total else 0  # noqa: E731
        if total < 5:
            nivel = "sin datos"
        elif clase == "comunidad" or pct("dudosas") >= 30 or pct("corregidas") >= 20:
            nivel = "baja"
        elif clase == "oficial" or (total >= 10 and pct("corroboradas") >= 15 and pct("dudosas") < 15):
            nivel = "alta"
        else:
            nivel = "media"
        ultimo_ok = cfg.get("ultimo_ok") or ""
        caida = bool(cfg) and (cfg.get("estado") != "activa" or (cfg.get("fallos_consecutivos") or 0) >= 3)
        salida.append({"nombre": nombre, "clase": clase, "region": cfg.get("region") or "", "en_lista": bool(cfg),
                       "estado": cfg.get("estado") or ("fuera de la lista" if not cfg else ""), "caida": caida,
                       "fallos_consecutivos": cfg.get("fallos_consecutivos") or 0, "ultimo_ok": ultimo_ok,
                       "dias_sin_responder": (hoy - date.fromisoformat(ultimo_ok)).days if ultimo_ok else None,
                       "noticias": total, "exclusivas": x["exclusivas"], "corroboradas": x["corroboradas"],
                       "pct_corroboradas": pct("corroboradas"), "pct_en_discusion": pct("dudosas"),
                       "pct_corregidas": pct("corregidas"), "dias_con_noticias": len(x["dias"]), "ultima_noticia": x["ultima"],
                       "dominio": x["dominios"].most_common(1)[0][0] if x["dominios"] else dominio(cfg.get("portada") or cfg.get("url")),
                       "confiabilidad": nivel})
    return sorted(salida, key=lambda f: -f["noticias"])


# ---------------------------------------------------------------- archivo privado

def fichas_archivo(archivo: list[dict], salas: dict, personas: list, urls_publicadas: set[str],
                   completado: dict | None = None) -> tuple[list[dict], dict]:
    """Una ficha por nota del archivo (una línea del archivo puede traer varias notas sin relación). Sin repetidos por URL."""
    vistas, salida, repetidas = set(), [], 0
    for a in archivo:
        for f in a.get("fuentes") or []:
            url = f.get("url") or ""
            if not url:
                continue
            if url in vistas:
                repetidas += 1
                continue
            vistas.add(url)
            titular = f.get("titular") or (a.get("titulo") if len(a.get("fuentes") or []) == 1 or a.get("origen") == "redaccion" else "") or ""
            texto = " ".join(x for x in (titular, f.get("primera_linea") or "", a.get("resumen") or "" if a.get("origen") == "redaccion" else "") if x)
            plano = f" {_titulo_norm(texto)} "
            salida.append({"fecha": a.get("fecha") or "", "semana": _semana(a["fecha"]) if a.get("fecha") else "",
                           "fecha_fuente": f.get("fecha") or "", "titulo": titular, "origen": a.get("origen") or "",
                           "fuente": f.get("nombre") or "", "url": url, "dominio": dominio(url),
                           "salas": detectar_salas(texto, salas),
                           "personalidades": [i for i, nombres in personas if any(f" {x} " in plano for x in nombres)],
                           "cifras": cifras(texto), "publicada": url in urls_publicadas,
                           **({"resumen": a["resumen"]} if a.get("origen") == "redaccion" and a.get("resumen") else {}),
                           **_extra_archivo((completado or {}).get(url))})
    return salida, {"lineas": len(archivo), "notas": len(salida), "repetidas": repetidas,
                    "sin_titular": sum(1 for x in salida if not x["titulo"]), "ya_publicadas": sum(1 for x in salida if x["publicada"])}


def _extra_archivo(x: dict | None) -> dict:
    if not x:
        return {}
    d = {k: x[k] for k in ("tipo_nota", "pais_evento", "jugadores", "festival", "evento", "premio") if x.get(k)}
    return d | ({"serie": serie_de(x)} if serie_de(x) else {}) | {"completado": True}


# ---------------------------------------------------------------- generar

def calcular(raiz: Path, hoy: date) -> dict:
    raiz = Path(raiz)
    hechos = [h for h in leer_jsonl(raiz / "data" / "registro" / "hechos.jsonl") if h.get("id") and h.get("fecha")]
    temas = [h for h in hechos if h.get("seccion") == "tema"]
    hechos = [h for h in hechos if h.get("seccion") != "tema"]
    tarjetas = {t.get("id"): t for t in (leer_json(raiz / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", [])}
    ediciones = (leer_json(raiz / "data" / "ediciones.json", {}) or {}).get("tarjetas", {})
    fuentes_cfg = {f["nombre"]: f for f in (leer_json(raiz / "config" / "fuentes.json", {}) or {}).get("fuentes", []) if f.get("nombre")}
    salas, personas = cargar_salas(raiz), _personalidades(raiz)
    completado = (leer_json(raiz / "data" / "base" / "completado.json", {}) or {}).get("noticias", {})
    noticias = [ficha(h, tarjetas.get(h["id"], {}), ediciones.get(h["id"], {}), salas, personas, fuentes_cfg, completado.get(h["id"]))
                for h in hechos]
    from .catalogo_torneos import Catalogo
    cat, propuestos = Catalogo(raiz), Counter()
    for n in noticias:  # torneo normalizado contra config/torneos.json; lo que falta queda propuesto
        nombre, serie, propuesta = cat.normalizar(n["torneo"])
        n["torneo_normalizado"] = nombre
        if serie and not n["serie"]:
            n["serie"] = serie
        if propuesta and not n.get("duplicado_de"):
            propuestos[propuesta] += 1
    usos = Counter(f["url"] for n in noticias for f in n["fuentes"])
    portada = {u for u, c in usos.items() if c > 3}
    for n in noticias:
        if n["fuentes"] and all(f["url"] in portada for f in n["fuentes"]):
            n["faltan"].append("enlace propio (la fuente es una portada)")
    n_dup = marcar_duplicados(noticias, portada)
    for n in noticias:
        n["completa"] = not n["faltan"]
    fuentes = confiabilidad(noticias, fuentes_cfg, hoy)
    unicas = [n for n in noticias if not n.get("duplicado_de")]
    falta = Counter(x for n in unicas for x in n["faltan"])
    auditoria = {
        "fecha": hoy.isoformat(), "desde": min((n["fecha"] for n in noticias), default=""), "hasta": max((n["fecha"] for n in noticias), default=""),
        "noticias": len(noticias), "temas_fuera_de_la_base": len(temas), "duplicadas": n_dup, "completas": sum(n["completa"] for n in unicas),
        "sin_fecha": 0, "sin_fuente": falta.get("fuente", 0), "con_una_sola_fuente": sum(n["n_fuentes"] == 1 for n in unicas),
        "sin_texto": falta.get("texto de la noticia", 0), "fuente_es_portada": falta.get("enlace propio (la fuente es una portada)", 0),
        "faltan": dict(falta.most_common()),
        "jugadores": sum(len(n["jugadores"]) for n in unicas), "jugadores_con_pais": sum(1 for n in unicas for j in n["jugadores"] if j["pais"]),
        "por_seccion": dict(Counter(n["seccion"] for n in unicas).most_common()),
        "por_tipo_nota": dict(sorted(Counter(n["tipo_nota"] for n in unicas).items())),
        "tipo_nota_a_revisar": sum("revisar" in n["tipo_nota_origen"] for n in unicas),
        "por_pais_evento": dict(Counter(n["pais_evento"] or "(sin país)" for n in unicas).most_common(25)),
        "completadas_por_lote": sum(1 for n in unicas if n["completado"]),
        "por_serie": dict(Counter(n["serie"] for n in unicas if n["serie"]).most_common(25)),
        "por_torneo": dict(Counter(n["torneo_normalizado"] for n in unicas if n["torneo_normalizado"]).most_common(25)),
        "torneos_propuestos": dict(propuestos.most_common(40)),
        "fuentes_caidas": [{"nombre": f["nombre"], "estado": f["estado"], "ultimo_ok": f["ultimo_ok"], "noticias": f["noticias"]} for f in fuentes if f["caida"]],
        "fuentes_fuera_de_la_lista": [f["nombre"] for f in fuentes if not f["en_lista"]],
        "regla_confiabilidad": REGLA_CONFIABILIDAD}
    return {"noticias": sorted(noticias, key=lambda n: (n["fecha"], n["id"]), reverse=True), "fuentes": fuentes, "auditoria": auditoria,
            "_ctx": (salas, personas, {u for u in usos})}


def generar(raiz: Path, hoy: date, archivo_privado: Path | None = None) -> dict:
    raiz = Path(raiz)
    r = calcular(raiz, hoy)
    salas, personas, urls = r.pop("_ctx")
    sello = {"generado": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    if archivo_privado is not None and Path(archivo_privado).exists():
        comp = (leer_json(Path(archivo_privado).parent / "completado_archivo.json", {}) or {}).get("noticias", {})
        fichas, resumen = fichas_archivo(leer_jsonl(Path(archivo_privado)), salas, personas, urls, {x.get("url"): x for x in comp.values()})
        escribir_json(Path(archivo_privado).parent / "base_archivo.json", {**sello, "resumen": resumen, "notas": fichas})
        r["auditoria"]["archivo_privado"] = resumen  # solo conteos; ningún titular del archivo sale del repositorio privado
    base = raiz / "data" / "base"
    escribir_json(base / "noticias.json", {**sello, "tipos_nota": TIPOS_NOTA, "noticias": r["noticias"]})
    escribir_json(base / "fuentes.json", {**sello, "regla": REGLA_CONFIABILIDAD, "fuentes": r["fuentes"]})
    escribir_json(base / "auditoria.json", {**sello, **r["auditoria"]})
    return r


def main() -> None:
    ap = argparse.ArgumentParser(description="Regenera la base de datos de SEI (data/base/) desde el registro. Sin modelo.")
    ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    archivo = Path(privado) / "resultados" / "archivo.jsonl" if privado and Path(privado).is_dir() else None
    r = generar(RAIZ, datetime.now(timezone.utc).date(), archivo)
    a = r["auditoria"]
    print(f"Base de datos: {a['noticias']} noticias, {a['duplicadas']} duplicadas, {a['completas']} completas, "
          f"{len(a['fuentes_caidas'])} fuentes caídas.")


if __name__ == "__main__":
    main()

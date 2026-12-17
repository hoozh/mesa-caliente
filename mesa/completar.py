"""Completar la base por lotes: país, jugadores, torneo, sala y tipo de nota (plan de créditos, 16 dic 2026).

Para cada noticia del registro (y, si está el repositorio privado, cada nota del archivo de resultados) que todavía no
se completó, un modelo chico lee el titular, el texto de la tarjeta y el de la fuente, y devuelve los datos. Se manda
por la API Batch (mitad de precio; el resultado llega en minutos u horas).

Reglas (método portable: no nombra a ningún sitio; el catálogo de series y el de salas son de la instalación):
- Nunca inventar. Un país (del evento o de un jugador) solo vale con un fragmento literal del texto que lo diga
  («evidencia»); si el fragmento no está en el texto, el dato se descarta y queda anotado. Lo mismo el premio.
- La serie se normaliza con config/series.json; una serie que no está queda como propuesta, no se inventa el alias.
- Las salas solo valen si están en config/salas_vigiladas.json.
- Nada se pisa: base.py usa lo completado solo donde el registro está vacío o el tipo de nota estaba «a revisar».
  Lo que corrige Hoozh en el administrador manda siempre.
- Tope por corrida: antes de enviar se calcula el costo máximo (entrada estimada + salida máxima) y se recorta el
  lote para no pasarlo. El costo real, al recoger, va a data/costos.json (tipo «completar_base»).

Comandos:
  python -m mesa.completar estimar            cuenta lo pendiente y el costo máximo, sin descargar ni llamar a la API
  python -m mesa.completar enviar --tope 1    descarga textos, arma el lote y lo envía (anota el id en data/base/lotes.json)
  python -m mesa.completar recoger            trae los lotes terminados, valida y guarda en data/base/completado.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import calidad
from .registro import cargar_salas, leer_jsonl
from .util import RAIZ, escribir_json, leer_json

MODELO = "claude-haiku-5-5"
PRECIO_LOTE = {"entrada": 0.05, "salida": 0.25}  # US$ por millón de tokens: Haiku 5.5 con 50% de descuento por lote
MAX_TOKENS = 2000  # el razonamiento cuenta dentro de este tope (16 dic: con 700, 864 de 1.086 salieron vacías o cortadas)
ESFUERZO = "low"  # extracción simple: casi sin razonamiento previo
CARACTERES_FUENTE = 6000
CARACTERES_POR_TOKEN = 3.2  # estimación prudente (español e inglés)
VERSION = 1
LETRAS = "ABCDEFGHI"

SISTEMA = (
    "Lees una noticia de poker y devuelves solo JSON compacto, en una sola línea, sin explicaciones ni texto antes o "
    "después. No agregas nada que no diga el texto. Formato:\n"
    '{"tipo_nota":"C","pais_evento":"","pais_evento_evidencia":"","jugadores":[{"nombre":"","pais":"","evidencia":""}],'
    '"serie":"","festival":"","evento":"","salas":[],"premio":{"monto":"","evidencia":""}}\n'
    "- tipo_nota: A industria, polémica o software; B anuncio de evento; C resultado individual; D resumen de festival "
    "con varios ganadores; E obituario; F entrevista; G repaso de redes; H análisis de manos; I noticias o promociones de salas.\n"
    "- pais_evento: país donde se juega el evento en vivo, en español (\"Estados Unidos\", \"Panamá\"); vacío si es online o "
    "si el texto no lo dice. pais_evento_evidencia: fragmento literal y breve (hasta 10 palabras) del texto que lo dice, "
    "copiado tal cual, en el idioma del texto.\n"
    "- jugadores: los protagonistas con nombre (hasta 6). pais, en español, solo si el texto lo dice (nacionalidad o "
    "bandera escrita); evidencia: el fragmento literal que lo dice. Si el texto no lo dice, pais y evidencia vacíos: no "
    "uses lo que sepas del jugador. Un gentilicio de provincia, estado o ciudad cuenta como dicho por la fuente: «mendocino», «rosarino» o «cordobés» es Argentina; «paulista» o «carioca», Brasil; «regiomontano», México (evidencia: ese gentilicio). \n"
    "- serie: el circuito o serie, con el nombre de la lista de series si está ahí; si no está, el nombre más corto con "
    "que la nombra el texto. festival: la edición o parada (\"WSOP Circuit Panamá 2026\"). evento: el torneo dentro del "
    "festival (\"Main Event\", \"High Roller\"). Vacíos si no hay torneo.\n"
    "- salas: salas de poker online nombradas en el texto, solo de la lista de salas.\n"
    "- premio: el premio principal del ganador tal como lo escribe el texto (\"$1,250,000\"), con su fragmento literal.\n"
)


# ---------------------------------------------------------------- candidatos


def _plano(t: str) -> str:
    return re.sub(r"\s+", " ", calidad.sin_tildes(t or "").lower()).strip()


def id_archivo(url: str) -> str:
    return "a-" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def candidatos(raiz: Path, privado: Path | None, hechos_ya: dict, archivo_ya: dict) -> list[dict]:
    """Noticias sin completar (las más recientes primero). Cada una: origen, id, fecha, titulo, texto, fuentes."""
    raiz = Path(raiz)
    tarjetas = {t.get("id"): t for t in (leer_json(raiz / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", [])}
    ediciones = (leer_json(raiz / "data" / "ediciones.json", {}) or {}).get("tarjetas", {})
    salida = []
    for h in leer_jsonl(raiz / "data" / "registro" / "hechos.jsonl"):
        if not h.get("id") or h.get("seccion") == "tema" or h["id"] in hechos_ya:
            continue
        t, e = tarjetas.get(h["id"], {}), ediciones.get(h["id"], {})
        partes = [(e.get(k) if isinstance(e.get(k), str) and e[k].strip() else t.get(k)) or "" for k in ("titulo", "resumen", "cuerpo")]
        salida.append({"origen": "registro", "id": h["id"], "fecha": h.get("fecha", ""), "titulo": partes[0] or h.get("titulo", ""),
                       "texto": "\n".join(p for p in partes[1:] if p), "fuentes": [f.get("url") for f in h.get("fuentes") or [] if f.get("url")]})
    if privado and (Path(privado) / "resultados" / "archivo.jsonl").exists():
        vistas = set()
        for a in leer_jsonl(Path(privado) / "resultados" / "archivo.jsonl"):
            for f in a.get("fuentes") or []:
                url = f.get("url") or ""
                if not url or url in vistas or id_archivo(url) in archivo_ya:
                    continue
                vistas.add(url)
                titulo = f.get("titular") or (a.get("titulo") if len(a.get("fuentes") or []) == 1 else "") or ""
                salida.append({"origen": "archivo", "id": id_archivo(url), "url": url, "fecha": a.get("fecha", ""), "titulo": titulo,
                               "texto": f.get("primera_linea") or "", "fuentes": [url]})
    return sorted(salida, key=lambda c: c["fecha"], reverse=True)


def mensaje(c: dict, series: list[str], salas: list[str]) -> str:
    fuente = c.get("texto_fuente") or ""
    return (f"Series conocidas: {', '.join(series)}\nSalas conocidas: {', '.join(salas)}\n\n"
            f"Titular: {c['titulo']}\n\nTexto de la tarjeta:\n{c.get('texto') or '(sin texto)'}\n\n"
            f"Texto de la fuente:\n{fuente or '(no disponible)'}")


def tokens_entrada(texto: str) -> int:
    return int(len(texto) / CARACTERES_POR_TOKEN) + 1


def costo_maximo(entradas: list[int]) -> float:
    return round(sum(e * PRECIO_LOTE["entrada"] + MAX_TOKENS * PRECIO_LOTE["salida"] for e in entradas) / 1e6, 6)


def costo_real(uso: dict) -> float:
    return round((uso.get("input_tokens", 0) * PRECIO_LOTE["entrada"] + uso.get("output_tokens", 0) * PRECIO_LOTE["salida"]) / 1e6, 6)


# ---------------------------------------------------------------- validación


def _evidencia_ok(evidencia: str, textos: str) -> bool:
    e = _plano(evidencia)
    return len(e) >= 3 and e in textos


def validar(c: dict, r: dict, series: dict[str, str], salas: set[str]) -> dict:
    """Se queda solo con lo que el texto respalda. Devuelve los datos y lo descartado (con motivo)."""
    textos = _plano(" ".join([c.get("titulo", ""), c.get("texto", ""), c.get("texto_fuente", "")]))
    d, fuera = {}, []
    letra = str(r.get("tipo_nota") or "").strip().upper()[:1]
    if letra and letra in LETRAS:
        d["tipo_nota"] = letra
    pais = (r.get("pais_evento") or "").strip()
    if pais:
        if _evidencia_ok(r.get("pais_evento_evidencia") or "", textos):
            d["pais_evento"] = pais
        else:
            fuera.append(f"país del evento «{pais}» sin evidencia en el texto")
    jugadores = []
    for j in (r.get("jugadores") or [])[:6]:
        nombre = (j.get("nombre") or "").strip()
        if not nombre:
            continue
        pais_j = (j.get("pais") or "").strip()
        if pais_j and not _evidencia_ok(j.get("evidencia") or "", textos):
            fuera.append(f"país de {nombre} «{pais_j}» sin evidencia en el texto")
            pais_j = ""
        jugadores.append({"nombre": nombre, "pais": pais_j})
    if jugadores:
        d["jugadores"] = jugadores
    serie = (r.get("serie") or "").strip()
    if serie:
        canonica = series.get(_plano(serie))
        if canonica:
            d["serie"] = canonica
        else:
            d["serie_propuesta"] = serie
    for k in ("festival", "evento"):
        if (r.get(k) or "").strip():
            d[k] = r[k].strip()
    sal = [s for s in r.get("salas") or [] if s in salas]
    if sal:
        d["salas"] = sal
    premio = r.get("premio") or {}
    if (premio.get("monto") or "").strip():
        if _evidencia_ok(premio.get("evidencia") or premio["monto"], textos):
            d["premio"] = premio["monto"].strip()
        else:
            fuera.append("premio sin evidencia en el texto")
    if fuera:
        d["descartado"] = fuera
    return d


def catalogo_series(raiz: Path) -> dict[str, str]:
    """Alias normalizado → nombre de la serie."""
    out = {}
    for s in (leer_json(Path(raiz) / "config" / "series.json", {}) or {}).get("series", []):
        for n in [s["nombre"], *s.get("alias", [])]:
            out[_plano(n)] = s["nombre"]
    return out


# ---------------------------------------------------------------- lotes

Descargador = Callable[[str, int], str]


def _descargar(url: str, maximo: int) -> str:
    from .preparar.nota import descargar_texto

    try:
        return descargar_texto(url, maximo)
    except Exception:  # noqa: BLE001 — una fuente caída no frena el lote
        return ""


def preparar_lote(cands: list[dict], raiz: Path, tope: float, limite: int | None, descargar: Descargador = _descargar,
                  hilos: int = 8) -> tuple[list[dict], list[dict], float]:
    """Descarga los textos, arma los pedidos y recorta para no pasar el tope. Devuelve (pedidos, incluidos, costo máximo)."""
    cands = cands[:limite] if limite else cands
    with ThreadPoolExecutor(hilos) as ex:
        textos = list(ex.map(lambda c: descargar(c["fuentes"][0], CARACTERES_FUENTE) if c["fuentes"] else "", cands))
    series = sorted({v for v in catalogo_series(raiz).values()})
    salas = [s["nombre"] for s in cargar_salas(raiz)["salas"]]
    pedidos, incluidos, entradas = [], [], []
    base = tokens_entrada(SISTEMA)
    for c, t in zip(cands, textos):
        c["texto_fuente"] = t
        m = mensaje(c, series, salas)
        e = base + tokens_entrada(m)
        if costo_maximo(entradas + [e]) > tope:
            break
        entradas.append(e)
        incluidos.append(c)
        pedidos.append({"custom_id": c["id"], "params": {"model": MODELO, "max_tokens": MAX_TOKENS, "system": SISTEMA,
                                                         "output_config": {"effort": ESFUERZO},
                                                         "messages": [{"role": "user", "content": m}]}})
    return pedidos, incluidos, costo_maximo(entradas)


def _cliente():
    import anthropic

    clave = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not clave:
        sys.exit("Falta la clave ANTHROPIC_API_KEY.")
    return anthropic.Anthropic(api_key=clave, timeout=120.0, max_retries=3)


def rutas(raiz: Path, privado: Path | None) -> dict:
    return {"lotes": Path(raiz) / "data" / "base" / "lotes.json", "registro": Path(raiz) / "data" / "base" / "completado.json",
            "archivo": (Path(privado) / "resultados" / "completado_archivo.json") if privado else None,
            "pendientes": (Path(privado) / "resultados" / "lotes_pendientes") if privado else Path(raiz) / "data" / "base" / "lotes_pendientes"}


def _cargar(ruta: Path | None) -> dict:
    d = (leer_json(ruta, None) if ruta else None) or {}
    d.setdefault("version", VERSION)
    d.setdefault("modelo", MODELO)
    d.setdefault("regla", "Datos sacados por un modelo chico del texto de la tarjeta y de la fuente. País y premio solo con "
                          "un fragmento literal del texto que los respalde. Base.py los usa solo donde el registro está vacío.")
    d.setdefault("noticias", {})
    d.setdefault("series_propuestas", {})
    return d


def enviar(raiz: Path, privado: Path | None, tope: float, limite: int | None, ahora: datetime, cliente=None,
           descargar: Descargador = _descargar) -> dict:
    r = rutas(raiz, privado)
    reg, arc = _cargar(r["registro"]), _cargar(r["archivo"])
    lotes = leer_json(r["lotes"], {"lotes": []}) or {"lotes": []}
    en_curso = {i for l in lotes["lotes"] if l["estado"] == "enviado" for i in l.get("ids", [])}
    cands = [c for c in candidatos(raiz, privado, reg["noticias"], arc["noticias"]) if c["id"] not in en_curso]
    if not cands:
        return {"enviado": False, "motivo": "No hay noticias pendientes."}
    pedidos, incluidos, maximo = preparar_lote(cands, raiz, tope, limite, descargar)
    if not pedidos:
        return {"enviado": False, "motivo": f"El tope de US$ {tope} no alcanza ni para una noticia."}
    cliente = cliente or _cliente()
    lote = cliente.messages.batches.create(requests=pedidos)
    # Lo que el modelo necesita para validar al recoger (los textos) queda en el privado o, sin privado, en data/base.
    escribir_json(r["pendientes"] / f"{lote.id}.json", {c["id"]: c for c in incluidos})
    lotes["lotes"].append({"id": lote.id, "estado": "enviado", "creado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "noticias": len(pedidos),
                           "registro": sum(c["origen"] == "registro" for c in incluidos),
                           "archivo": sum(c["origen"] == "archivo" for c in incluidos),
                           "costo_maximo_usd": maximo, "ids": [c["id"] for c in incluidos]})
    escribir_json(r["lotes"], lotes)
    return {"enviado": True, "lote": lote.id, "noticias": len(pedidos), "pendientes_despues": len(cands) - len(pedidos),
            "costo_maximo_usd": maximo}


def _leer_json(texto: str) -> dict | None:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (texto or "").strip())
    for intento in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t else ""):
        try:
            d = json.loads(intento)
            if isinstance(d, dict):
                return d
        except json.JSONDecodeError:
            continue
    return None


def _resultados(cliente, lote_id: str):
    for x in cliente.messages.batches.results(lote_id):
        r = x.result
        if r.type != "succeeded":
            yield x.custom_id, None, {}, r.type
            continue
        m = r.message
        texto = "".join(b.text for b in m.content if getattr(b, "type", "") == "text")
        yield x.custom_id, texto, {"input_tokens": m.usage.input_tokens, "output_tokens": m.usage.output_tokens}, m.stop_reason


def _procesar(cliente, l: dict, pend: dict, reg: dict, arc: dict, series: dict, salas: set, ahora: datetime,
              solo: set | None = None) -> tuple[dict, dict, Counter, int, list]:
    """Lee los resultados de un lote. Devuelve (uso, motivos de error, datos guardados, muestras de error)."""
    uso_total, motivos, datos, muestras = {"input_tokens": 0, "output_tokens": 0}, Counter(), 0, []
    for cid, texto, uso, motivo in _resultados(cliente, l["id"]):
        for k in uso_total:
            uso_total[k] += uso.get(k, 0)
        if solo is not None and cid not in solo:
            continue
        c = pend.get(cid)
        if texto is None:
            motivos[f"lote: {motivo}"] += 1
            continue
        if c is None:
            motivos["sin texto guardado"] += 1
            continue
        d = _leer_json(texto)
        if d is None:
            motivos["cortado (max_tokens)" if motivo == "max_tokens" else "JSON inválido"] += 1
            if len(muestras) < 5:
                muestras.append({"id": cid, "fin": motivo, "salida": len(texto), "inicio": texto[:300]})
            continue
        v = validar(c, d, series, salas)
        v.update({"lote": l["id"], "fecha": ahora.date().isoformat()})
        destino = reg if c["origen"] == "registro" else arc
        destino["noticias"][cid] = v if c["origen"] == "registro" else {**v, "url": c.get("url", "")}
        if v.get("serie_propuesta"):
            destino["series_propuestas"][v["serie_propuesta"]] = destino["series_propuestas"].get(v["serie_propuesta"], 0) + 1
        datos += 1
    return uso_total, motivos, datos, muestras


def recoger(raiz: Path, privado: Path | None, ahora: datetime, cliente=None) -> dict:
    r = rutas(raiz, privado)
    lotes = leer_json(r["lotes"], {"lotes": []}) or {"lotes": []}
    abiertos = [l for l in lotes["lotes"] if l["estado"] == "enviado"]
    if not abiertos:
        return {"recogidos": 0}
    cliente = cliente or _cliente()
    reg, arc = _cargar(r["registro"]), _cargar(r["archivo"])
    series, salas = catalogo_series(raiz), {s["nombre"] for s in cargar_salas(raiz)["salas"]}
    costos = leer_json(Path(raiz) / "data" / "costos.json", {"corridas": []}) or {"corridas": []}
    total = {"recogidos": 0, "datos": 0, "errores": 0, "costo_usd": 0.0, "en_curso": 0, "motivos": {}}
    for l in abiertos:
        estado = cliente.messages.batches.retrieve(l["id"])
        if estado.processing_status != "ended":
            total["en_curso"] += 1
            continue
        pend = leer_json(r["pendientes"] / f"{l['id']}.json", {}) or {}
        uso_total, motivos, datos, muestras = _procesar(cliente, l, pend, reg, arc, series, salas, ahora)
        errores = sum(motivos.values())
        costo = costo_real(uso_total)
        l.update({"estado": "recogido", "recogido": ahora.strftime("%Y-%m-%d %H:%M UTC"), "costo_usd": costo, "errores": errores,
                  "motivos": dict(motivos)})
        costos["corridas"].append({"fecha": ahora.date().isoformat(), "id": f"completar-base-{l['id'][-8:]}", "tipo": "completar_base",
                                   "modelo": MODELO, "lote": True, "tokens_entrada": uso_total["input_tokens"],
                                   "tokens_salida": uso_total["output_tokens"], "costo_usd": costo, "noticias": l["noticias"]})
        total["recogidos"] += 1
        total["datos"] += datos
        total["errores"] += errores
        total["costo_usd"] = round(total["costo_usd"] + costo, 6)
        for k, v in motivos.items():
            total["motivos"][k] = total["motivos"].get(k, 0) + v
        if muestras:  # muestras de salidas fallidas, solo en el privado (o junto a los pendientes)
            escribir_json(r["pendientes"] / f"{l['id']}_errores.json", muestras)
        if not errores:
            (r["pendientes"] / f"{l['id']}.json").unlink(missing_ok=True)
    escribir_json(r["registro"], reg)
    if r["archivo"]:
        escribir_json(r["archivo"], arc)
    escribir_json(r["lotes"], lotes)
    escribir_json(Path(raiz) / "data" / "costos.json", costos)
    return total


def releer(raiz: Path, privado: Path | None, lote_id: str, ahora: datetime, cliente=None, descargar=None) -> dict:
    """Vuelve a leer un lote ya recogido (leer resultados no cuesta) para las noticias que quedaron sin datos.
    Si los textos del lote ya no están guardados, los vuelve a descargar."""
    r = rutas(raiz, privado)
    lotes = leer_json(r["lotes"], {"lotes": []}) or {"lotes": []}
    l = next((x for x in lotes["lotes"] if x["id"] == lote_id), None)
    if not l:
        return {"releido": False, "motivo": "No existe ese lote."}
    cliente = cliente or _cliente()
    reg, arc = _cargar(r["registro"]), _cargar(r["archivo"])
    faltan = {i for i in l.get("ids", []) if i not in reg["noticias"] and i not in arc["noticias"]}
    pend = leer_json(r["pendientes"] / f"{lote_id}.json", {}) or {}
    if not pend:
        cands = {c["id"]: c for c in candidatos(raiz, privado, reg["noticias"], arc["noticias"]) if c["id"] in faltan}
        dl = descargar or _descargar
        with ThreadPoolExecutor(8) as ex:
            textos = list(ex.map(lambda c: dl(c["fuentes"][0], CARACTERES_FUENTE) if c["fuentes"] else "", cands.values()))
        for c, t in zip(cands.values(), textos):
            c["texto_fuente"] = t
        pend = cands
    series, salas = catalogo_series(raiz), {s["nombre"] for s in cargar_salas(raiz)["salas"]}
    _, motivos, datos, muestras = _procesar(cliente, l, pend, reg, arc, series, salas, ahora, solo=faltan)
    if muestras:
        escribir_json(r["pendientes"] / f"{lote_id}_errores.json", muestras)
    l.update({"releido": ahora.strftime("%Y-%m-%d %H:%M UTC"), "errores": sum(motivos.values()), "motivos": dict(motivos)})
    escribir_json(r["registro"], reg)
    if r["archivo"]:
        escribir_json(r["archivo"], arc)
    escribir_json(r["lotes"], lotes)
    return {"releido": True, "faltaban": len(faltan), "datos": datos, "motivos": dict(motivos)}


def estimar(raiz: Path, privado: Path | None) -> dict:
    """Sin descargar ni llamar a la API: cuenta lo pendiente y el costo máximo con la fuente al tope de caracteres."""
    r = rutas(raiz, privado)
    reg, arc = _cargar(r["registro"]), _cargar(r["archivo"])
    cands = candidatos(raiz, privado, reg["noticias"], arc["noticias"])
    series = sorted({v for v in catalogo_series(raiz).values()})
    salas = [s["nombre"] for s in cargar_salas(raiz)["salas"]]
    base = tokens_entrada(SISTEMA)
    entradas = [base + tokens_entrada(mensaje({**c, "texto_fuente": "x" * CARACTERES_FUENTE}, series, salas)) for c in cands]
    return {"pendientes": len(cands), "registro": sum(c["origen"] == "registro" for c in cands),
            "archivo": sum(c["origen"] == "archivo" for c in cands), "tokens_entrada_max": sum(entradas),
            "costo_maximo_usd": costo_maximo(entradas),
            "costo_probable_usd": round(sum(entradas) * PRECIO_LOTE["entrada"] / 1e6 + len(cands) * 250 * PRECIO_LOTE["salida"] / 1e6, 4)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Completar la base por lotes (API Batch, modelo chico).")
    ap.add_argument("accion", choices=["estimar", "enviar", "recoger", "enviar-y-recoger", "releer"])
    ap.add_argument("--lote", default="", help="Id del lote para «releer» (vacío = el último recogido con errores)")
    ap.add_argument("--tope", type=float, default=1.0, help="Costo máximo de la corrida en US$ (default 1)")
    ap.add_argument("--limite", type=int, default=None, help="Máximo de noticias en el lote")
    ap.add_argument("--esperar", type=int, default=0, help="Minutos de espera para recoger en la misma corrida")
    a = ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    priv = Path(privado) if privado and Path(privado).is_dir() else None
    ahora = datetime.now(timezone.utc)
    if a.accion == "estimar":
        print(json.dumps(estimar(RAIZ, priv), ensure_ascii=False))
        return
    if a.accion == "releer":
        lotes = (leer_json(rutas(RAIZ, priv)["lotes"], {"lotes": []}) or {"lotes": []})["lotes"]
        lote = a.lote or next((l["id"] for l in reversed(lotes) if l.get("errores")), "")
        print(json.dumps(releer(RAIZ, priv, lote, ahora), ensure_ascii=False))
        return
    if a.accion in ("enviar", "enviar-y-recoger"):
        print(json.dumps(enviar(RAIZ, priv, a.tope, a.limite, ahora), ensure_ascii=False))
    if a.accion in ("recoger", "enviar-y-recoger"):
        fin = time.time() + a.esperar * 60
        while True:
            t = recoger(RAIZ, priv, datetime.now(timezone.utc))
            if not t.get("en_curso") or time.time() >= fin:
                break
            time.sleep(60)
        print(json.dumps(t, ensure_ascii=False))


if __name__ == "__main__":
    main()

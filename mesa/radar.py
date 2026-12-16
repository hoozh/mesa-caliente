"""Radar de temas del brief semanal (plan de créditos, 16 dic 2026).

Una vez por semana, con la base ya completada (data/base/noticias.json), propone:
- notas: noticias de la semana que merecen una nota propia;
- seo y lb: temas que se repiten o crecen y darían un artículo SEO (o un update) o uno de linkbuilding;
- desactualizadas: páginas del sitio que una noticia de la semana puede haber dejado viejas (para revisar a mano).

Sin modelo se arma todo lo que se puede contar: las noticias de la semana, las tendencias contra las 4 semanas
anteriores, las páginas del sitio que nombran la misma sala o serie (índice de URLs de la instalación) y las notas del
sitio que ya parecen cubrir la noticia. El modelo (una llamada, el mejor, porque juzga) elige y explica; el programa
descarta toda referencia que no exista. Resultado en el repositorio privado (resultados/radar/<semana>.json y .md):
no se publica. Costo en data/costos.json (tipo «radar»).

Método portable: la audiencia, los tipos de pieza, el dominio y el índice de URLs son de la instalación (config/radar.json).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import calidad
from .semanal import semana_de
from .util import RAIZ, escribir_json, escribir_texto, leer_json

PRECIOS = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.1, 0.5)}


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", calidad.sin_tildes(t or "").lower()).strip("-")


def _semana_iso(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def cargar_indice(dir_sei: Path | None, cfg: dict) -> list[str]:
    if not dir_sei:
        return []
    archivos = sorted(glob.glob(str(Path(dir_sei) / cfg.get("indice_urls", "") / "indice_urls_*.json")))
    if not archivos:
        return []
    return [u for u in (leer_json(Path(archivos[-1]), {}) or {}).get("urls", []) if isinstance(u, str)]


def tendencias(noticias: list[dict], semana: str, desde_semanas: list[str]) -> list[dict]:
    """Salas, series, jugadores y países: esta semana contra el promedio de las 4 anteriores."""
    def contar(lista):
        c = Counter()
        for n in lista:
            c.update(("sala", s) for s in n.get("salas") or [])
            if n.get("serie"):
                c[("serie", n["serie"])] += 1
            c.update(("jugador", j["nombre"]) for j in n.get("jugadores") or [] if j.get("nombre"))
            if n.get("pais_evento"):
                c[("país", n["pais_evento"])] += 1
        return c
    esta = contar([n for n in noticias if n["semana"] == semana])
    antes = contar([n for n in noticias if n["semana"] in desde_semanas])
    filas = []
    for (clase, nombre), k in esta.items():
        prom = antes.get((clase, nombre), 0) / max(len(desde_semanas), 1)
        if k >= 2 or (k >= 1 and prom == 0 and clase in ("serie", "sala")):
            filas.append({"clase": clase, "nombre": nombre, "semana": k, "promedio_antes": round(prom, 1)})
    return sorted(filas, key=lambda f: (-(f["semana"] - f["promedio_antes"]), -f["semana"]))[:25]


def urls_candidatas(semana: list[dict], urls: list[str], dominio: str, maximo: int) -> list[dict]:
    """Páginas del sitio (no notas) que nombran la sala o la serie de una noticia de tipo A, B o I."""
    paginas = [u for u in urls if "/news/" not in u and u.count("/") >= 2]
    salida, vistas = [], set()
    for n in semana:
        if n.get("tipo_nota") not in ("A", "B", "I"):
            continue
        claves = [_slug(s) for s in n.get("salas") or []] + ([_slug(n["serie"])] if n.get("serie") else [])
        for clave in [c for c in claves if len(c) >= 3]:
            # La reseña de la sala primero; después, hasta 5 artículos de esa sala o serie por noticia.
            propias = sorted((u for u in paginas if u.rstrip("/").split("/")[-1] == clave or u.rstrip("/").split("/")[-1].startswith(clave + "-")),
                             key=lambda u: ("/salas-de-poker/" not in u, len(u)))[:6]
            for u in propias:
                if u not in vistas:
                    vistas.add(u)
                    salida.append({"url": "https://" + u if not u.startswith("http") else u, "noticia": n["id"], "clave": clave})
                    if len(salida) >= maximo:
                        return salida
    return salida


def ya_publicadas(semana: list[dict], urls: list[str]) -> dict[str, list[str]]:
    """Notas del sitio cuyo slug comparte el nombre de un jugador o la serie con la noticia: quizás ya está cubierta."""
    notas = [u for u in urls if "/news/" in u]
    out = {}
    for n in semana:
        claves = [_slug(j["nombre"]) for j in n.get("jugadores") or [] if len(j.get("nombre", "")) > 5][:3]
        hits = [u for u in notas if any(c and c in u for c in claves)][:2]
        if hits:
            out[n["id"]] = hits
    return out


SISTEMA = (
    "Eres el editor que planifica la semana de un sitio de poker. Recibes las noticias de la semana con referencias "
    "(N1, N2…), tendencias (T1…), páginas del sitio que podrían haber quedado viejas (U1…) y notas que el sitio quizás "
    "ya publicó. Responde solo con JSON compacto, sin texto antes ni después:\n"
    '{"notas":[{"ref":"N1","tipo_nota":"C","prioridad":1,"por_que":"…"}],'
    '"seo":[{"tema":"…","keyword":"…","refs":["N1","T2"],"por_que":"…"}],'
    '"lb":[{"tema":"…","refs":["T1"],"por_que":"…"}],'
    '"desactualizadas":[{"url":"U1","ref":"N2","que_revisar":"…"}]}\n'
    "Reglas: usa solo referencias recibidas; no inventes datos, nombres ni cifras que no estén en las líneas; "
    "«por_que» y «que_revisar» en una oración, en español neutro, sin voseo y sin nombrar referencias (N1, T2, U3): "
    "si hace falta, nombra la noticia o el dato. En «desactualizadas», «url» es la referencia U y «ref» la N. Prioridad 1 es la más alta. Una noticia "
    "que el sitio ya cubrió no va a «notas» salvo que traiga algo nuevo (dilo). En «desactualizadas» van solo las "
    "páginas cuyo contenido probablemente cambió por la noticia (un cambio de software, de promoción, de fechas o de "
    "reglas), no cualquier página que nombre la sala."
)


def temas_lb_usados(dir_sei: Path | None, cfg: dict) -> str:
    """Registro de temas de LB ya usados (de la instalación). Vacío si todavía no está."""
    if not dir_sei or not cfg.get("temas_lb_usados"):
        return ""
    ruta = Path(dir_sei) / cfg["temas_lb_usados"]
    try:
        texto = ruta.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    return texto[-int(cfg.get("max_caracteres_temas_lb", 6000)):]


def construir(noticias: list[dict], semana: str, previas: list[str], urls: list[str], cfg: dict,
              lb_usados: str = "") -> tuple[str, dict]:
    sem = [n for n in noticias if n["semana"] == semana and not n.get("duplicado_de") and not n.get("oculta")]
    refs: dict[str, dict] = {}
    lineas = [f"Audiencia: {cfg.get('audiencia', '')}"]
    for k, v in (cfg.get("piezas") or {}).items():
        lineas.append(f"- {k}: {v}")
    mx = cfg.get("max", {})
    lineas.append(f"Máximo: {mx.get('notas', 8)} notas, {mx.get('seo', 5)} seo, {mx.get('lb', 5)} lb, {mx.get('desactualizadas', 15)} desactualizadas.")
    lineas += ["", f"Noticias de la semana {semana}:"]
    pub = ya_publicadas(sem, urls)
    for i, n in enumerate(sem, 1):
        r = f"N{i}"
        titulo = n["titulo"]
        for j in n.get("jugadores") or []:
            if j.get("pais") and j.get("nombre"):
                titulo = re.sub(re.escape(j["nombre"]) + r"\s*\[nacionalidad a confirmar\]", f"{j['nombre']} ({j['pais']})", titulo)
        n = {**n, "titulo": titulo}
        refs[r] = {"tipo": "noticia", "id": n["id"], "titulo": titulo}
        jug = ", ".join(j["nombre"] + (f" ({j['pais']})" if j.get("pais") else "") for j in (n.get("jugadores") or [])[:4])
        partes = [f"{r} [{n.get('tipo_nota')}] {n['titulo']}", f"clasificación {n.get('clasificacion')}", f"sección {n.get('seccion')}",
                  f"{n.get('n_fuentes', 0)} fuentes"]
        for etiqueta, valor in (("salas", ", ".join(n.get("salas") or [])), ("serie", n.get("serie")), ("país", n.get("pais_evento")),
                                ("jugadores", jug), ("premio", n.get("premio"))):
            if valor:
                partes.append(f"{etiqueta}: {valor}")
        if n["id"] in pub:
            partes.append("quizás ya publicada en el sitio: " + ", ".join(pub[n["id"]]))
        lineas.append(" · ".join(partes))
    lineas += ["", "Tendencias (esta semana contra el promedio de las 4 anteriores):"]
    for i, t in enumerate(tendencias(noticias, semana, previas), 1):
        refs[f"T{i}"] = {"tipo": "tendencia", **t}
        lineas.append(f"T{i} {t['clase']} {t['nombre']}: {t['semana']} esta semana, {t['promedio_antes']} por semana antes")
    if lb_usados:
        lineas += ["", "Temas de LB ya usados (no los repitas en «lb»):", lb_usados]
    lineas += ["", "Páginas del sitio que nombran la sala o la serie de una noticia de tipo A, B o I:"]
    inv = {v["id"]: k for k, v in refs.items() if v["tipo"] == "noticia"}
    for i, u in enumerate(urls_candidatas(sem, urls, cfg.get("dominio", ""), mx.get("urls_candidatas", 60)), 1):
        refs[f"U{i}"] = {"tipo": "url", **u}
        lineas.append(f"U{i} {u['url']} (por {inv.get(u['noticia'], '?')})")
    return "\n".join(lineas), refs


def verificar(datos: dict, refs: dict, cfg: dict) -> tuple[dict, list[str]]:
    mx, fuera, out = cfg.get("max", {}), [], {"notas": [], "seo": [], "lb": [], "desactualizadas": []}
    for x in datos.get("notas") or []:
        if refs.get(x.get("ref"), {}).get("tipo") == "noticia":
            out["notas"].append({**x, "noticia": refs[x["ref"]]})
        else:
            fuera.append(f"nota con referencia inexistente {x.get('ref')}")
    for k in ("seo", "lb"):
        for x in datos.get(k) or []:
            buenas = [r for r in x.get("refs") or [] if r in refs]
            if buenas and x.get("tema"):
                out[k].append({**x, "refs": buenas, "detalle": [refs[r] for r in buenas]})
            else:
                fuera.append(f"{k} sin referencias válidas: {x.get('tema', '')[:60]}")
    por_url = {v["url"].rstrip("/"): k for k, v in refs.items() if v.get("tipo") == "url"}
    for x in datos.get("desactualizadas") or []:
        clave = str(x.get("url") or "").strip()
        clave = clave if clave in refs else por_url.get(clave.rstrip("/"), por_url.get("https://" + clave.rstrip("/").split("://")[-1], ""))
        u, n = refs.get(clave, {}), refs.get(x.get("ref"), {})
        if u.get("tipo") == "url" and n.get("tipo") == "noticia":
            out["desactualizadas"].append({**x, "pagina": u["url"], "noticia": n})
        else:
            fuera.append(f"página para revisar con referencias inexistentes: {str(x.get('url'))[:80]} / {x.get('ref')}")
    for k in out:
        out[k] = out[k][: mx.get(k, 15)]
    return out, fuera


def a_markdown(r: dict) -> str:
    l = [f"# Radar de temas — semana {r['semana']}", "", f"Generado: {r['generado']}. Costo: US$ {r.get('costo_usd', 0):.3f}. "
         "Uso interno: no se publica.", ""]
    if r.get("nota"):
        l += [r["nota"], ""]
    l += ["## Notas", ""] + [f"{i}. ({x.get('prioridad', '')}) [{x.get('tipo_nota', '')}] {x['noticia']['titulo']} — {x.get('por_que', '')}"
                              for i, x in enumerate(r["notas"], 1)] + [""]
    for k, nombre in (("seo", "Temas SEO"), ("lb", "Temas de LB")):
        l += [f"## {nombre}", ""] + [f"- **{x['tema']}**" + (f" (keyword: {x['keyword']})" if x.get("keyword") else "") + f" — {x.get('por_que', '')}"
                                     for x in r[k]] + [""]
    l += ["## Páginas del sitio para revisar", ""] + [f"- {x['pagina']} — {x.get('que_revisar', '')} (noticia: {x['noticia']['titulo']})"
                                                    for x in r["desactualizadas"]]
    if r.get("descartado"):
        l += ["", "## Descartado por el control", ""] + [f"- {x}" for x in r["descartado"]]
    return "\n".join(l) + "\n"


def costo(modelo: str, uso: dict) -> float:
    e, s = PRECIOS.get(modelo, (4.0, 20.0))
    return round((uso.get("tokens_entrada", 0) * e + uso.get("tokens_salida", 0) * s) / 1e6, 6)


def llamar(sistema: str, mensaje: str, cfg: dict) -> tuple[str, dict]:
    import anthropic

    cliente = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=300.0, max_retries=2)
    r = cliente.messages.create(model=cfg["modelo"], max_tokens=int(cfg.get("max_tokens", 8000)), system=sistema,
                                messages=[{"role": "user", "content": mensaje}],
                                extra_body={"output_config": {"effort": cfg.get("esfuerzo", "medium")}})
    texto = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    return texto, {"tokens_entrada": r.usage.input_tokens, "tokens_salida": r.usage.output_tokens,
                   "truncado": r.stop_reason == "max_tokens"}


def generar(raiz: Path, privado: Path, hoy: date, ahora: datetime, dir_sei: Path | None, semana_txt: str = "",
            llamador=None, solo_estimar: bool = False) -> dict:
    cfg = leer_json(Path(raiz) / "config" / "radar.json", {}) or {}
    etiqueta, desde, hasta = semana_de(semana_txt or None, hoy)
    previas = [_semana_iso(desde - timedelta(weeks=k)) for k in range(1, 5)]
    noticias = (leer_json(Path(raiz) / "data" / "base" / "noticias.json", {}) or {}).get("noticias", [])
    urls = cargar_indice(dir_sei, cfg)
    lb = temas_lb_usados(dir_sei, cfg)
    mensaje, refs = construir(noticias, etiqueta, previas, urls, cfg, lb)
    n_sem = sum(1 for v in refs.values() if v["tipo"] == "noticia")
    entrada = int((len(SISTEMA) + len(mensaje)) / 3.2)
    estimado = costo(cfg.get("modelo", ""), {"tokens_entrada": entrada, "tokens_salida": 3000})
    if solo_estimar:
        return {"semana": etiqueta, "noticias": n_sem, "urls_indice": len(urls), "temas_lb_usados": bool(lb), "tokens_entrada_aprox": entrada,
                "costo_estimado_usd": estimado, "costo_maximo_usd": costo(cfg.get("modelo", ""), {"tokens_entrada": entrada,
                                                                                                    "tokens_salida": cfg.get("max_tokens", 8000)})}
    r = {"semana": etiqueta, "generado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "modelo": cfg.get("modelo"),
         "noticias_semana": n_sem, "urls_indice": len(urls), "temas_lb_usados": bool(lb), "notas": [], "seo": [], "lb": [], "desactualizadas": []}
    if not n_sem:
        r["nota"] = "No hay noticias en la base para esta semana: no se consultó al modelo."
    else:
        texto, uso = (llamador or llamar)(SISTEMA, mensaje, cfg)
        r["uso"], r["costo_usd"] = uso, costo(cfg.get("modelo", ""), uso)
        try:
            datos = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip()))
        except json.JSONDecodeError:
            i, f = texto.find("{"), texto.rfind("}")
            datos = json.loads(texto[i:f + 1]) if i >= 0 and f > i else {}
            if not datos:
                r["nota"] = "La respuesta del modelo no se pudo leer" + (" (quedó cortada)." if uso.get("truncado") else ".")
        r["respuesta"] = datos  # cruda, para revisar lo descartado (solo en el privado)
        verificados, fuera = verificar(datos, refs, cfg)
        r.update(verificados)
        r["descartado"] = fuera
        costos = leer_json(Path(raiz) / "data" / "costos.json", {"corridas": []}) or {"corridas": []}
        costos["corridas"].append({"fecha": hoy.isoformat(), "id": f"radar-{etiqueta}", "tipo": "radar", "modelo": cfg.get("modelo"),
                                   "tokens_entrada": uso.get("tokens_entrada", 0), "tokens_salida": uso.get("tokens_salida", 0),
                                   "costo_usd": r["costo_usd"]})
        escribir_json(Path(raiz) / "data" / "costos.json", costos)
    carpeta = Path(privado) / "resultados" / "radar"
    escribir_json(carpeta / f"{etiqueta}.json", r)
    escribir_texto(carpeta / f"{etiqueta}.md", a_markdown(r))
    return r


def main() -> None:
    ap = argparse.ArgumentParser(description="Radar de temas del brief semanal.")
    ap.add_argument("--semana", default="", help="AAAA-Wnn; vacío = la semana anterior completa")
    ap.add_argument("--estimar", action="store_true", help="Solo el costo estimado, sin llamar al modelo")
    a = ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    sei = os.environ.get("PREPARAR_DIR_SEI", "").strip()
    ahora = datetime.now(timezone.utc)
    if not privado and not a.estimar:
        raise SystemExit("Falta el repositorio privado (MESA_DIR_PRIVADO): el radar no se publica.")
    r = generar(RAIZ, Path(privado or "."), ahora.date(), ahora, Path(sei) if sei else None, a.semana, solo_estimar=a.estimar)
    # Solo conteos y costo: el contenido del radar queda en el privado.
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in r.items() if k not in ("uso",)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

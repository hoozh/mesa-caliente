"""Opción «Nota» del menú Preparar: nota de noticias en .docx a partir de un paquete de Mesa Caliente.

Pasos (cada uno con su modelo y su tope, desde config/preparar.json → instalacion.nota):
1. Fuentes: descarga el texto de las fuentes del paquete (sin modelo). Si ninguna responde, usa los hechos del paquete.
2. Extraer (modelo barato): hechos sueltos, cada uno con su fuente (F1, F2…), citas con autor y choques entre fuentes.
3. Redactar (el mejor modelo): la nota en JSON por bloques; cada párrafo dice qué fuentes lo respaldan.
4. Control propio (sin modelo): cada párrafo con fuente conocida; ninguna fuente inventada.
5. Revisor de la instalación (sin modelo). Si marca errores, el redactor corrige solo eso (hasta max_rondas_revisor).
6. Conversor a .docx de la instalación (formato de las finales) y anexo con la fuente de cada párrafo.

Privacidad: el texto de la nota, de las fuentes y de los documentos de voz nunca se imprime (los registros de
Actions de un repositorio público son públicos). Todo va al repositorio privado. Al registro público de costos
solo llegan tokens, costo y estado.

Nada se publica: el resultado queda en <privado>/<carpeta_salida>/<id>/ para que el editor lo revise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..util import escribir_json, escribir_texto, leer_json, limpiar_texto
from . import configuracion

RAIZ = Path(__file__).resolve().parents[2]

Llamador = Callable[[object, str, str, int], tuple[str, dict]]
Descargador = Callable[[str, int], str]

TIPOS_NOTA = {"A": "Industria, polémica o software", "B": "Anuncio de evento", "C": "Resultado individual",
              "D": "Resumen de festival", "E": "Obituario", "F": "Entrevista", "G": "Repaso de redes",
              "H": "Análisis de manos", "I": "Noticias de salas"}

# ---------------------------------------------------------------- costo


def costo(modelo: str, uso: dict, precios: dict) -> float:
    """Costo en dólares. Caché: escritura 1,25 veces la entrada; lectura 0,05 en Opus y Sonnet 5.x, 0,1 en Haiku."""
    p = precios.get(modelo) or next((v for k, v in precios.items() if modelo.startswith(k)), None) \
        or max(precios.values(), key=lambda v: v["salida"], default={"entrada": 0, "salida": 0})
    lectura = 0.1 if "haiku" in modelo else 0.05
    entrada = (uso.get("tokens_entrada", 0) + 1.25 * uso.get("tokens_cache_escritura", 0)
               + lectura * uso.get("tokens_cache_lectura", 0))
    return round(entrada * p["entrada"] / 1e6 + uso.get("tokens_salida", 0) * p["salida"] / 1e6, 6)


class Cuenta:
    """Acumula uso y costo de una nota y corta antes de pasarse del tope."""

    def __init__(self, tope: float, precios: dict):
        self.tope, self.precios, self.llamadas = tope, precios, []

    @property
    def total(self) -> float:
        return round(sum(x["costo_usd"] for x in self.llamadas), 6)

    def anotar(self, paso: str, modelo: str, uso: dict) -> None:
        self.llamadas.append({"paso": paso, "modelo": modelo, **{k: v for k, v in uso.items() if k.startswith("tokens")},
                              "costo_usd": costo(modelo, uso, self.precios)})

    def alcanza(self, estimado: float) -> bool:
        return self.total + estimado <= self.tope


# ---------------------------------------------------------------- entrada


def _json(texto: str) -> dict:
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip())
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        i, f = texto.find("{"), texto.rfind("}")
        if i >= 0 and f > i:
            return json.loads(texto[i:f + 1])
        raise


def fuentes_del_paquete(paquete: dict, maximo: int) -> list[dict]:
    """F1, F2… sin repetir URL, en el orden del paquete."""
    vistas, salida = set(), []
    for f in paquete.get("fuentes", []):
        url = (f.get("url") or "").strip()
        if not url or url in vistas:
            continue
        vistas.add(url)
        salida.append({"id": f"F{len(salida) + 1}", "nombre": f.get("nombre") or url, "url": url,
                       "confiabilidad": f.get("confiabilidad", ""), "clase": f.get("clase", "")})
        if len(salida) >= maximo:
            break
    return salida


def descargar_texto(url: str, maximo: int) -> str:
    from ..recoleccion import descargar_http, extraer_articulo

    r = descargar_http(url)
    if r.estado != 200 or not r.texto:
        return ""
    extracto, _ = extraer_articulo(r.texto, r.url or url, maximo)
    return extracto


def leer_fuentes(fuentes: list[dict], maximo: int, descargar: Descargador = descargar_texto) -> list[dict]:
    for f in fuentes:
        try:
            f["texto"] = descargar(f["url"], maximo) or ""
        except Exception as e:  # noqa: BLE001 — una fuente caída no frena la nota
            f["texto"], f["error"] = "", type(e).__name__
    return fuentes


def documentos_voz(dir_sei: Path | None, cfg: dict, tipo_nota: str) -> tuple[str, list[str], list[str]]:
    """Texto de los documentos de voz de la instalación y del estilo del tipo (F a I). Devuelve (texto, usados, faltan)."""
    if not dir_sei:
        return "", [], list(cfg.get("documentos_voz", []))
    partes, usados, faltan = [], [], []
    rutas = [Path(dir_sei) / cfg.get("carpeta_documentos", "") / n for n in cfg.get("documentos_voz", [])]
    estilo = cfg.get("estilo_por_tipo", {}).get(tipo_nota)
    if estilo:
        rutas.append(Path(dir_sei) / cfg.get("carpeta_estilos", "") / estilo / "estilo.md")
    for ruta in rutas:
        nombre = ruta.name if ruta.name != "estilo.md" else f"estilo-{ruta.parent.name}.md"
        try:
            contenido = ruta.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            contenido = ""
        if contenido:
            partes.append(f'<documento nombre="{nombre}">\n{contenido}\n</documento>')
            usados.append(nombre)
        else:
            faltan.append(nombre)
    return "\n\n".join(partes), usados, faltan


# ---------------------------------------------------------------- prompts

SISTEMA_EXTRAER = (
    "Extrae hechos de las fuentes de una noticia. Responde solo con JSON: "
    '{"hechos":[{"texto":"…","fuente":"F1","clase":"dato|cita|contexto","autor":""}],'
    '"choques":[{"tema":"…","fuentes":["F1","F2"],"detalle":"…"}]}. '
    "Cada hecho es una oración breve en español con un solo dato, y su fuente es la que lo dice. Las cifras, fechas, "
    "nombres y apodos van exactamente como en la fuente. Una cita textual va traducida con fidelidad, clase «cita» y "
    "su autor. No agregues nada que no esté en las fuentes; no opines sobre ellas. Si dos fuentes dan datos "
    "distintos sobre lo mismo, va en «choques»."
)

FORMATO_NOTA = (
    'Responde solo con JSON: {"tipo_nota":"A","categoria":"…","h1":"…","lead":"…","bloques":[…],'
    '"etiquetas":["…"],"por_confirmar":["…"]}. Cada bloque es uno de: '
    '{"tipo":"parrafo","texto":"…","fuentes":["F1"]}, {"tipo":"subtitulo","texto":"…"}, '
    '{"tipo":"cita","texto":"…","fuentes":["F2"]}, {"tipo":"lista","items":["…"],"fuentes":["F1"]}, '
    '{"tipo":"bloque","texto":"[BLOQUE …]"}. Cada párrafo, cita y lista lleva en «fuentes» los ids que respaldan '
    "todos sus datos (solo ids de la lista de fuentes recibida). Los enlaces van en Markdown dentro del texto, con "
    "el término como ancla. Lo que no está en los hechos ni en las fuentes no se escribe; si hace falta para la "
    "nota, va en «por_confirmar» y, si el tipo lo pide, en su sección. No escribas fuentes que no estén en la lista."
)


def sistema_redactar(voz: str, trato: str) -> list[dict]:
    """Bloques de sistema: los documentos de voz van en caché (las rondas de corrección los leen al 5%)."""
    base = (f"Redactas notas de noticias de poker en español con el estándar y la voz de los documentos que siguen. "
            f"Trato al lector: {trato}. Si un documento choca con estas instrucciones (solo datos de los hechos y las "
            "fuentes recibidas; formato JSON de la respuesta), mandan estas instrucciones. " + FORMATO_NOTA)
    bloques = [{"type": "text", "text": base}]
    if voz:
        bloques.append({"type": "text", "text": voz, "cache_control": {"type": "ephemeral"}})
    return bloques


def mensaje_extraer(paquete: dict, fuentes: list[dict]) -> str:
    n = paquete.get("noticia", {})
    partes = [f"Noticia: {n.get('titulo', '')}", f"Bajada: {n.get('bajada', '')}", "", "Fuentes:"]
    for f in fuentes:
        partes.append(f"<fuente id=\"{f['id']}\" nombre=\"{f['nombre']}\" url=\"{f['url']}\">\n{f.get('texto', '')}\n</fuente>")
    return "\n".join(partes)


def hechos_sin_modelo(paquete: dict, fuentes: list[dict]) -> dict:
    """Si ninguna fuente respondió: los hechos publicados de la tarjeta, con la fuente que el paquete les asigna."""
    por_nombre = {f["nombre"]: f["id"] for f in fuentes}
    hechos = []
    for h in paquete.get("hechos", []):
        ids = [por_nombre[x] for x in h.get("fuentes", []) if x in por_nombre] or [f["id"] for f in fuentes[:1]]
        hechos.append({"texto": h.get("texto", ""), "fuente": ids[0] if ids else "", "clase": "dato", "autor": ""})
    return {"hechos": hechos, "choques": []}


def mensaje_redactar(paquete: dict, fuentes: list[dict], extraccion: dict) -> str:
    n, tn = paquete.get("noticia", {}), paquete.get("tipo_nota", {})
    lineas = [
        f"Tipo de nota sugerido: {tn.get('letra', 'A')}. {tn.get('nombre', '')} (origen: {tn.get('origen', '')}). "
        "Si los hechos muestran que es otro tipo, usa el correcto y dilo en «tipo_nota».",
        f"Clasificación: {n.get('clasificacion', '')}. Fecha de la noticia: {n.get('fecha', '')}.",
        f"Titular de la tarjeta: {n.get('titulo', '')}", f"Bajada: {n.get('bajada', '')}",
        f"Salas: {', '.join(paquete.get('salas', [])) or '(sin dato)'}",
        "Jugadores: " + (", ".join(j.get("nombre", "") + (f" ({j['pais']})" if j.get("pais") else "")
                                   for j in paquete.get("jugadores", [])) or "(sin dato)"),
        f"Torneo o serie: {paquete.get('torneo') or '(sin dato)'}", "",
        "Fuentes (ids válidos para «fuentes»):",
        *[f"- {f['id']}: {f['nombre']} — {f['url']}" for f in fuentes], "",
        "Hechos:", *[f"- [{h.get('fuente', '')}] {h.get('texto', '')}" + (f" (cita de {h['autor']})" if h.get("autor") else "")
                     for h in extraccion.get("hechos", [])],
    ]
    if extraccion.get("choques"):
        lineas += ["", "Choques entre fuentes (no elijas: van a «por_confirmar» o se dicen como tales):",
                   *[f"- {c.get('tema', '')}: {c.get('detalle', '')} [{', '.join(c.get('fuentes', []))}]" for c in extraccion["choques"]]]
    if paquete.get("falta"):
        lineas += ["", "Falta en la base: " + "; ".join(paquete["falta"])]
    return "\n".join(lineas)


def mensaje_corregir(nota: dict, problemas: list[str]) -> str:
    return ("Corrige solo estos problemas en la nota y devuelve la nota completa en el mismo JSON, sin cambiar "
            "lo demás:\n" + "\n".join(f"- {p}" for p in problemas) + "\n\nNota:\n" + json.dumps(nota, ensure_ascii=False))


# ---------------------------------------------------------------- control propio y salida

def control_fuentes(nota: dict, fuentes: list[dict]) -> list[str]:
    """Cada párrafo, cita o lista con al menos una fuente, y solo fuentes de la lista."""
    validas, problemas = {f["id"] for f in fuentes}, []
    for i, b in enumerate(nota.get("bloques", []), 1):
        if b.get("tipo") not in ("parrafo", "cita", "lista"):
            continue
        ids = b.get("fuentes") or []
        malas = [x for x in ids if x not in validas]
        if not ids:
            problemas.append(f"El bloque {i} ({b.get('tipo')}) no dice qué fuente lo respalda.")
        if malas:
            problemas.append(f"El bloque {i} cita fuentes que no existen: {', '.join(malas)}.")
    if not nota.get("h1") or not nota.get("lead"):
        problemas.append("Falta el H1 o el Lead.")
    return problemas


def a_texto_fuente(nota: dict) -> str:
    """Formato de texto que leen el revisor y el conversor a .docx (el de las finales en .md)."""
    l = [f"**Categoría:** {nota.get('categoria', '')}", "", f"# H1: {nota.get('h1', '')}", "",
         f"**Lead:** {nota.get('lead', '')}", "", "[IMAGEN DE PORTADA]", ""]
    for b in nota.get("bloques", []):
        t = b.get("tipo")
        if t == "subtitulo":
            l += [f"### {b.get('texto', '')}", ""]
        elif t == "lista":
            l += [f"- {x}" for x in b.get("items", [])] + [""]
        else:
            l += [b.get("texto", ""), ""]
    if nota.get("etiquetas"):
        l += [f"**Etiquetas:** {', '.join(nota['etiquetas'])}", ""]
    return "\n".join(l).rstrip() + "\n"


def anexo_fuentes(nota: dict, fuentes: list[dict], nid: str) -> str:
    por_id = {f["id"]: f for f in fuentes}
    l = [f"# Fuente de cada párrafo — {nota.get('h1', '')}", "", f"Noticia {nid}. Uso interno: no se publica.", "", "## Fuentes", ""]
    l += [f"- {f['id']}: [{f['nombre']}]({f['url']})" + (" — no respondió; se usaron los hechos de la tarjeta" if not f.get("texto") else "")
          for f in fuentes]
    l += ["", "## Párrafos", ""]
    n = 0
    for b in nota.get("bloques", []):
        if b.get("tipo") not in ("parrafo", "cita", "lista"):
            continue
        n += 1
        texto = b.get("texto") or " / ".join(b.get("items", []))
        inicio = limpiar_texto(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", texto))[:90]
        l.append(f"{n}. «{inicio}…» — " + "; ".join(f"{x} {por_id[x]['nombre']}" for x in b.get("fuentes", []) if x in por_id))
    if nota.get("por_confirmar"):
        l += ["", "## Por confirmar", "", *[f"- {x}" for x in nota["por_confirmar"]]]
    return "\n".join(l) + "\n"


def slug(texto: str, maximo: int = 60) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:maximo].strip("-") or "nota"


# ---------------------------------------------------------------- revisor y conversor de la instalación

def revisar_con_herramienta(ruta_md: Path, tipo_nota: str, dir_sei: Path | None, cfg: dict) -> dict | None:
    """Corre el revisor de la instalación en el mismo proceso. None si la instalación no lo tiene."""
    if not dir_sei:
        return None
    carpeta = Path(dir_sei) / cfg.get("revisor", {}).get("carpeta", "")
    if not (carpeta / "sei_tool").is_dir():
        return None
    if str(carpeta) not in sys.path:
        sys.path.insert(0, str(carpeta))
    from sei_tool.chequeos import Contexto  # type: ignore
    from sei_tool.documento import leer  # type: ignore
    from sei_tool.motor import revisar  # type: ignore
    from sei_tool.reglas import cargar  # type: ignore

    conjunto = cargar(carpeta / "reglas.yaml")
    doc = leer(ruta_md)
    ctx = Contexto(tipo=cfg.get("revisor", {}).get("tipo", "nota"), tipo_nota=tipo_nota)
    rev = revisar(doc, conjunto, ctx, datetime.now(timezone.utc).date().isoformat(), "pieza nueva", todas=True)
    hallazgos = [{"regla": h.regla_id, "nivel": h.nivel, "mensaje": h.mensaje, "detalle": h.detalle} for h in rev.activos()]
    return {"errores": [h for h in hallazgos if h["nivel"] == "error"], "avisos": [h for h in hallazgos if h["nivel"] == "aviso"],
            "sugerencias": [h for h in hallazgos if h["nivel"] == "sugerencia"], "reglas": len(rev.evaluadas)}


def convertir_docx(ruta_md: Path, ruta_docx: Path, dir_sei: Path | None, cfg: dict) -> str:
    """'' si salió bien; si no, el motivo."""
    if not dir_sei:
        return "la instalación no tiene conversor a .docx"
    script = Path(dir_sei) / cfg.get("conversor_docx", "")
    if not script.is_file():
        return "falta el conversor a .docx"
    r = subprocess.run([sys.executable, str(script), str(ruta_md), str(ruta_docx), "--clean"], cwd=script.parent,
                       capture_output=True, text=True, timeout=120)
    return "" if r.returncode == 0 and ruta_docx.exists() else f"el conversor terminó con código {r.returncode}"


# ---------------------------------------------------------------- flujo


def _llamar(llamar: Llamador, cuenta: Cuenta, paso: str, sistema, mensaje: str, modelo: str, max_tokens: int) -> dict:
    texto, uso = llamar(sistema, mensaje, modelo, max_tokens)
    cuenta.anotar(paso, modelo, uso)
    if uso.get("truncado"):
        raise ValueError(f"La respuesta de «{paso}» quedó cortada (max_tokens).")
    return _json(texto)


def generar(paquete: dict, cfg: dict, precios: dict, dir_sei: Path | None, llamar: Llamador,
            descargar: Descargador = descargar_texto, carpeta_trabajo: Path | None = None) -> dict:
    """Arma la nota. Devuelve {'estado', 'nota', 'texto_fuente', 'anexo', 'revision', 'docx', 'cuenta', 'avisos', ...}."""
    nid = paquete.get("id") or paquete.get("noticia", {}).get("id", "")
    cuenta = Cuenta(float(cfg.get("max_costo_usd_por_nota", 0.6)), precios)
    avisos: list[str] = []
    fuentes = leer_fuentes(fuentes_del_paquete(paquete, int(cfg.get("max_fuentes", 5))),
                           int(cfg.get("max_caracteres_por_fuente", 12000)), descargar)
    if not fuentes:
        return {"estado": "fallida", "motivo": "El paquete no tiene fuentes.", "cuenta": cuenta, "avisos": avisos}
    if any(f.get("texto") for f in fuentes):
        extraccion = _llamar(llamar, cuenta, "extraer", SISTEMA_EXTRAER, mensaje_extraer(paquete, fuentes),
                             cfg["modelo_extraer"], int(cfg.get("max_tokens_extraer", 4000)))
    else:
        extraccion = hechos_sin_modelo(paquete, fuentes)
        avisos.append("Ninguna fuente respondió: la nota sale solo de los hechos publicados en la tarjeta.")
    caidas = [f["nombre"] for f in fuentes if not f.get("texto")]
    if caidas and len(caidas) < len(fuentes):
        avisos.append("No respondieron: " + ", ".join(caidas) + ".")

    letra = paquete.get("tipo_nota", {}).get("letra", "A")
    voz, usados, faltan = documentos_voz(dir_sei, cfg, letra)
    if faltan:
        avisos.append("Faltan documentos de voz: " + ", ".join(faltan) + ".")
    sistema = sistema_redactar(voz, cfg.get("trato", "ustedes"))
    modelo, tope_salida = cfg["modelo_redactar"], int(cfg.get("max_tokens_redactar", 8000))
    nota = _llamar(llamar, cuenta, "redactar", sistema, mensaje_redactar(paquete, fuentes, extraccion), modelo, tope_salida)

    trabajo = Path(carpeta_trabajo or tempfile.mkdtemp(prefix="nota-"))
    ruta_md = trabajo / f"{slug(nota.get('h1') or nid)}.md"
    revision, rondas = None, 0
    while True:
        letra = nota.get("tipo_nota") if nota.get("tipo_nota") in TIPOS_NOTA else letra
        problemas = control_fuentes(nota, fuentes)
        escribir_texto(ruta_md, a_texto_fuente(nota))
        revision = revisar_con_herramienta(ruta_md, letra, dir_sei, cfg)
        if revision:
            problemas += [f"{h['regla']}: {h['mensaje']} {h['detalle']}".strip() for h in revision["errores"]]
        if not problemas or rondas >= int(cfg.get("max_rondas_revisor", 2)):
            break
        estimado = cuenta.llamadas[-1]["costo_usd"] if cuenta.llamadas else 0.0
        if not cuenta.alcanza(estimado):
            avisos.append("Se alcanzó el tope de costo por nota: quedan problemas sin corregir.")
            break
        rondas += 1
        nota = _llamar(llamar, cuenta, f"corregir-{rondas}", sistema, mensaje_corregir(nota, problemas), modelo, tope_salida)

    if revision is None:
        avisos.append("La instalación no tiene revisor: la nota no se revisó.")
    texto = a_texto_fuente(nota)
    escribir_texto(ruta_md, texto)
    ruta_docx = ruta_md.with_suffix(".docx")
    error_docx = convertir_docx(ruta_md, ruta_docx, dir_sei, cfg)
    if error_docx:
        avisos.append(f"Sin .docx: {error_docx}.")
    estado = "lista" if not problemas and not error_docx else "con_errores"
    return {"estado": estado, "nota": nota, "tipo_nota": letra, "texto_fuente": texto, "ruta_md": ruta_md,
            "docx": ruta_docx if not error_docx else None, "anexo": anexo_fuentes(nota, fuentes, nid),
            "revision": revision, "problemas": problemas, "rondas": rondas, "cuenta": cuenta, "avisos": avisos,
            "documentos": usados, "fuentes": [{k: f[k] for k in ("id", "nombre", "url")} | {"respondio": bool(f.get("texto"))} for f in fuentes]}


def informe_revision(r: dict) -> str:
    rev = r.get("revision")
    l = [f"# Revisión — {r['nota'].get('h1', '')}", "", f"Estado: {r['estado']}. Rondas de corrección: {r['rondas']}. "
         f"Costo: US$ {r['cuenta'].total:.4f}.", ""]
    if r.get("avisos"):
        l += ["## Avisos del proceso", "", *[f"- {a}" for a in r["avisos"]], ""]
    if r.get("problemas"):
        l += ["## Problemas que quedaron", "", *[f"- {p}" for p in r["problemas"]], ""]
    if rev:
        for nivel, nombre in (("errores", "Errores del revisor"), ("avisos", "Avisos del revisor"), ("sugerencias", "Sugerencias del revisor")):
            l += [f"## {nombre} ({len(rev[nivel])})", "", *[f"- {h['regla']}: {h['mensaje']} {h['detalle']}".rstrip() for h in rev[nivel]], ""]
    return "\n".join(l)


def preparar(raiz: Path, privado: Path, nid: str, dir_sei: Path | None = None, llamar: Llamador | None = None,
             descargar: Descargador = descargar_texto, ahora: datetime | None = None) -> dict:
    """Lee paquetes/<nid>.json del privado, arma la nota, guarda todo en el privado y anota el costo en data/costos.json."""
    from ..modelo import llamar_anthropic

    llamar = llamar or llamar_anthropic
    ahora = ahora or datetime.now(timezone.utc)
    conf = configuracion(raiz)
    cfg, precios = conf.get("instalacion", {}).get("nota", {}), conf.get("precios_usd_por_millon", {})
    ruta_paq = Path(privado) / "paquetes" / f"{nid}.json"
    paquete = leer_json(ruta_paq, None)
    if paquete is None:
        raise FileNotFoundError(f"No existe paquetes/{nid}.json en el repositorio privado.")
    salida_dir = Path(privado) / cfg.get("carpeta_salida", "notas") / nid
    try:
        r = generar(paquete, cfg, precios, dir_sei, llamar, descargar, carpeta_trabajo=salida_dir)
    except Exception as e:  # noqa: BLE001 — el estado queda en el paquete; el detalle no se imprime
        r = {"estado": "fallida", "motivo": f"{type(e).__name__}: {str(e)[:200]}", "cuenta": Cuenta(0, precios), "avisos": []}
    estado = {"estado": r["estado"], "fecha": ahora.strftime("%Y-%m-%d %H:%M UTC"), "costo_usd": r["cuenta"].total,
              "modelos": {"extraer": cfg.get("modelo_extraer"), "redactar": cfg.get("modelo_redactar")}}
    if r["estado"] == "fallida":
        estado["motivo"] = r.get("motivo", "")
    else:
        base = r["ruta_md"].stem
        escribir_texto(salida_dir / f"{base}_fuentes.md", r["anexo"])
        escribir_texto(salida_dir / f"{base}_revision.md", informe_revision(r))
        escribir_json(salida_dir / "resultado.json", {k: estado[k] for k in estado} | {
            "tipo_nota": r["tipo_nota"], "rondas": r["rondas"], "avisos": r["avisos"], "problemas": r["problemas"],
            "documentos": r["documentos"], "fuentes": r["fuentes"], "llamadas": r["cuenta"].llamadas,
            "nota": r["nota"]})
        rel = lambda p: p.relative_to(privado).as_posix()  # noqa: E731
        estado["archivos"] = {"texto": rel(r["ruta_md"]), "fuentes": rel(salida_dir / f"{base}_fuentes.md"),
                              "revision": rel(salida_dir / f"{base}_revision.md")}
        if r.get("docx"):
            estado["archivos"]["docx"] = rel(r["docx"])
        rev = r.get("revision") or {}
        estado["revisor"] = {"errores": len(rev.get("errores", [])), "avisos": len(rev.get("avisos", [])),
                             "sugerencias": len(rev.get("sugerencias", []))} if rev else None
        estado["avisos"] = r["avisos"]
    paquete.setdefault("opciones", {})["nota"] = estado
    escribir_json(ruta_paq, paquete)

    ruta_costos = Path(raiz) / "data" / "costos.json"
    costos = leer_json(ruta_costos, {"corridas": []}) or {"corridas": []}
    for x in r["cuenta"].llamadas:
        costos["corridas"].append({"fecha": ahora.date().isoformat(), "id": f"preparar-nota-{nid}", "tipo": "preparar_nota",
                                   **x, "estado": r["estado"]})
    escribir_json(ruta_costos, costos)
    return estado


def main() -> None:
    ap = argparse.ArgumentParser(description="Menú Preparar: opción «Nota».")
    ap.add_argument("--id", required=True, help="Id de la noticia (paquetes/<id>.json del repositorio privado)")
    a = ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    if not privado:
        sys.exit("Falta el repositorio privado (MESA_DIR_PRIVADO): la nota no se puede guardar.")
    sei = os.environ.get("PREPARAR_DIR_SEI", "").strip()
    e = preparar(RAIZ, Path(privado), a.id, Path(sei) if sei else None)
    # Solo el estado y el costo: nunca el texto de la nota ni de las fuentes.
    print(json.dumps({k: e[k] for k in ("estado", "costo_usd", "revisor") if k in e}, ensure_ascii=False))
    if e["estado"] == "fallida":
        print("Motivo: " + e.get("motivo", ""))
        sys.exit(1)


if __name__ == "__main__":
    main()

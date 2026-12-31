"""«Crear tarjeta» desde «Consultar registros» del administrador (pedido de Hoozh, 26 nov 2026).

Toma un hecho del registro (data/registro/hechos.jsonl) o un resultado del archivo privado
(resultados/archivo.jsonl) y escribe una tarjeta con sus datos y sus fuentes, en uno de tres tamaños:
- small: titular y bajada;
- medium: la extensión de las tarjetas del barrido (la correcta, decisión de Hoozh del 27 dic 2026);
- large: un escalón más que la del barrido.
Los párrafos y las palabras de cada tamaño están en config/ajustes.json («crear_tarjeta»).

Una sola llamada al modelo por tarjeta, con los documentos de SEI (caché de prompt) y solo con lo que dicen
el registro y las notas que cita (se vuelven a abrir para leer su texto). Pasa los mismos controles que la
redacción del barrido y los de estilo. La tarjeta queda **oculta** (data/ediciones.json) para que Hoozh la
revise y la publique desde el administrador. El costo va a data/costos.json (tipo «tarjeta_registro»).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

from . import calidad, control, dolares, modelo, recoleccion, registro, revision, sei
from . import coherencia, estilo
from .dias import agregar_corrida, cargar_dias
from .util import RAIZ, escribir_json, leer_json, limpiar_texto

TAMANOS = ("small", "medium", "large")
LETRA = {"small": "S", "medium": "M", "large": "L"}
# Si falta la configuración. La M se midió sobre las últimas 40 tarjetas del barrido (28 dic 2026).
EXTENSION = {"small": {"parrafos": [0, 0], "palabras": [0, 0]},
             "medium": {"parrafos": [4, 6], "palabras": [170, 280]},
             "large": {"parrafos": [8, 11], "palabras": [420, 600]}}

SISTEMA_TARJETA = """Usted redacta una tarjeta de noticias de poker para Mesa Caliente, en español neutro, a partir de un hecho ya registrado y del texto de las notas que lo cuentan.

Devuelva solo JSON: {{"titulo": "...", "resumen": "...", "cuerpo": "..."}}

- "titulo": en español, con la jerga y los nombres propios en inglés; el hecho principal.
- "resumen": la bajada, de {bajada_min} a {bajada_max} palabras.
- "cuerpo": {cuerpo}
- Solo datos que estén en el registro o en el texto de las notas que recibe: nombres, cifras, fechas, lugares, cargos, nacionalidades. Nunca invente ni complete. Si un dato no está, no lo mencione y no diga que falta.
- Las fuentes se nombran en el texto cuando hace falta ("según PokerNews"); no hable de "la fuente" ni de "la información disponible".
- Números con el formato de GipsyTeam: dólares con "$" pegado y coma de miles ("$110,938"); cantidades con punto de miles ("2.310 inscripciones"). Comillas rectas dobles para las citas, traducidas al español.
"""

def extension(ajustes: dict, tamano: str) -> dict:
    """Párrafos y palabras que pide un tamaño (config/ajustes.json → crear_tarjeta.tamanos)."""
    return {**EXTENSION[tamano], **(((ajustes.get("crear_tarjeta") or {}).get("tamanos") or {}).get(tamano) or {})}


def pedido_cuerpo(ext: dict) -> str:
    """Lo que se le pide al modelo para el cuerpo."""
    (p1, p2), (w1, w2) = ext["parrafos"], ext["palabras"]
    if not p2:
        return 'vacío ("").'
    return (f'de {p1} a {p2} párrafos cortos, {w1} a {w2} palabras en total, separados por una línea en blanco ("\\n\\n"). '
            "El primero, con el hecho y sus datos (quién, qué, cuándo, dónde, cuánto), sin repetir la bajada; los siguientes, "
            "con el desarrollo, el contexto y lo que dijeron los involucrados, según el texto. Si las notas no dan para esa "
            "extensión, escriba menos: nunca rellene ni repita.")


def contar_palabras(texto: str) -> int:
    """Palabras que se leen (de un enlace cuenta su texto, no la dirección)."""
    return len(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto or "").split())


def clave_archivo(e: dict) -> str:
    """Identificador estable de una línea del archivo de resultados (el administrador usa el mismo)."""
    return hashlib.sha1(f"{e.get('fecha', '')}|{e.get('titulo', '')}".encode("utf-8")).hexdigest()[:12]


def _leer_jsonl(ruta: Path) -> list[dict]:
    if not ruta.exists():
        return []
    salida = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        try:
            salida.append(json.loads(linea))
        except ValueError:
            pass
    return salida


def buscar_registro(raiz: Path, privado: Path | None, origen: str, clave: str) -> dict:
    """Devuelve {'fecha', 'titulo', 'resumen', 'cuerpo', 'fuentes', 'datos'} del registro elegido."""
    if origen == "hechos":
        h = next((x for x in _leer_jsonl(Path(raiz) / "data" / "registro" / "hechos.jsonl") if x.get("id") == clave), None)
        if not h:
            raise SystemExit(f"No está el hecho {clave} en el registro.")
        publicada = {}
        for d in cargar_dias(raiz):  # el texto que se publicó de ese hecho (mismo id)
            for c in d.get("corridas", []):
                for t in c.get("tarjetas", []) + (c.get("escena_latam") or {}).get("tarjetas", []):
                    if registro.id_hecho(d["fecha"], c.get("id", ""), t.get("titulo", "")) == clave:
                        publicada = t
        datos = {k: h[k] for k in ("tipo", "salas", "jugadores", "torneo", "pais_evento") if h.get(k)}
        return {"fecha": h["fecha"], "titulo": h["titulo"], "resumen": publicada.get("resumen", ""),
                "cuerpo": publicada.get("cuerpo", ""), "fuentes": h.get("fuentes") or publicada.get("fuentes") or [], "datos": datos}
    if origen == "archivo":
        if not privado:
            raise SystemExit("Falta el repositorio privado (archivo de resultados).")
        e = next((x for x in _leer_jsonl(Path(privado) / "resultados" / "archivo.jsonl") if clave_archivo(x) == clave), None)
        if not e:
            raise SystemExit(f"No está el resultado {clave} en el archivo.")
        return {"fecha": e.get("fecha", ""), "titulo": e.get("titulo", ""), "resumen": e.get("resumen", ""), "cuerpo": "",
                "fuentes": e.get("fuentes") or [], "datos": {}}
    raise SystemExit("Origen desconocido: use «hechos» o «archivo».")


def items_de_fuentes(fuentes: list[dict], ajustes: dict, descargar) -> list[dict]:
    """Una nota por fuente, con el texto del artículo si se puede abrir (como en la redacción del barrido)."""
    items = []
    for f in fuentes[:4]:
        it = {"fuente": f.get("nombre", ""), "url": f.get("url", ""), "titulo": f.get("titular", ""),
              "primera_linea": f.get("primera_linea", ""), "fecha": f.get("fecha"), "clase": f.get("clase", "medio")}
        if it["url"] and descargar:
            try:
                r = descargar(it["url"])
                if r.estado == 200:
                    extracto, _, imagen = recoleccion.extraer_articulo(r.texto, r.url or it["url"],
                                                                       ajustes.get("max_caracteres_extracto_tarjeta", 3000),
                                                                       con_imagen=True)
                    if extracto:
                        it["extracto"] = extracto
                    if imagen:
                        it["imagen"] = imagen
            except Exception:  # una fuente que no abre no impide la tarjeta
                pass
        items.append(it)
    return items


REGLA_BLOQUES = "de 3 a 6 bloques, todos "


def formato_notas(ext: dict) -> str:
    """Las reglas de las tarjetas del barrido con la extensión pedida en la regla 1."""
    from .prueba_notas import FORMATO_TARJETA
    if REGLA_BLOQUES not in FORMATO_TARJETA:
        raise ValueError("La regla 1 de FORMATO_TARJETA cambió: revise REGLA_BLOQUES.")
    (p1, p2), (w1, w2) = ext["parrafos"], ext["palabras"]
    if not p2:
        return FORMATO_TARJETA.replace(REGLA_BLOQUES, "ningún bloque («bloques» va vacío: []; esta tarjeta es solo titular y lead). En otras tarjetas serían ")
    return FORMATO_TARJETA.replace(REGLA_BLOQUES, f"de {p1} a {p2} bloques ({w1} a {w2} palabras en total, sin contar el lead; si los hechos no "
                                                  "alcanzan, menos: nunca se rellena ni se repite), todos ")


def redactar_con_notas(raiz: Path, reg: dict, nid: str, ext: dict, ajustes: dict, hoy, dir_sei: Path | None, llamar=None,
                       descargar=None) -> dict:
    """El camino de las tarjetas del barrido (Haiku extrae, Sonnet redacta, TOOL revisa), con contexto de la base propia y
    Personalidades. Sin la investigación de pago. Devuelve {'version', 'llamadas', 'problemas', 'avisos'}."""
    from . import prueba_notas as pn
    from .catalogo_torneos import Catalogo
    from .contexto import Contexto, lineas
    from .preparar import nota as nota_mod

    cfg = pn.configuracion(ajustes)
    preparar = leer_json(raiz / "config" / "preparar.json", {}) or {}
    conf = {**(preparar.get("instalacion", {}).get("nota", {})), **(cfg.get("nota") or {}),
            "max_costo_usd_por_nota": float((ajustes.get("crear_tarjeta") or {}).get("max_costo_usd", 0.3))}
    precios = {**preparar.get("precios_usd_por_millon", {}), **ajustes.get("precios_usd_por_millon", {})}
    llamar = llamar or pn.llamador(cfg)
    t = {"titulo": reg["titulo"], "resumen": reg["resumen"], "cuerpo": reg["cuerpo"], "fuentes": reg["fuentes"], "clasificacion": "confirmado"}
    paq = pn.paquete_de(t, nid, reg["fecha"], reg["datos"])
    nombre, _, propuesta = Catalogo(raiz).normalizar(paq["torneo"]) if paq.get("torneo") else ("", "", "")
    c = cfg.get("contexto") or {}
    paq["contexto_lineas"] = lineas(Contexto(raiz, dir_sei).para(
        nid, hoy, [j.get("nombre", "") for j in paq["jugadores"]], nombre or propuesta, "", paq["salas"], paq["tipo_nota"]["letra"],
        int(c.get("dias_atras", 120)), int(c.get("max_antecedentes", 6)), int(c.get("max_notas_sitio", 3)), titulo=reg["titulo"]))
    with tempfile.TemporaryDirectory(prefix="tarjeta-") as tmp:
        r = nota_mod.generar(paq, conf, precios, dir_sei, llamar, descargar or nota_mod.descargar_texto, carpeta_trabajo=Path(tmp),
                             sistema_extraer=pn.SISTEMA_EXTRAER_DATOS, formato=formato_notas(ext), docx=False)
    v = pn.version_de(r) if r.get("nota") else {}
    return {"version": v if v.get("titulo") and v.get("resumen") else None, "llamadas": r["cuenta"].llamadas,
            "problemas": r.get("problemas") or [], "avisos": r.get("avisos") or [], "motivo": r.get("motivo", "")}


def _redactar_simple(reg: dict, items: list[dict], mensaje: str, ext: dict, conf: dict, ajustes: dict, fuentes: list[dict], llamar,
                     avisos: list, gastos: list) -> dict:
    """El camino anterior: una llamada al modelo del barrido, con los controles del barrido. Reserva del flujo de NOTAS."""
    b1, b2 = conf.get("bajada_palabras") or [30, 50]
    sistema = SISTEMA_TARJETA.format(cuerpo=pedido_cuerpo(ext), bajada_min=b1, bajada_max=b2)
    docs = sei.cargar()
    if docs["texto"]:
        sistema = [{"type": "text", "text": docs["texto"], "cache_control": {"type": "ephemeral"}},
                   {"type": "text", "text": sistema}]
    nombre = modelo.modelo_configurado(ajustes)
    texto, uso = (llamar or modelo.llamar_anthropic)(sistema, mensaje, nombre, conf.get("max_tokens", 4000))
    del docs, sistema
    uso = modelo._con_costo(uso, nombre, ajustes)
    gastos.append({"modelo": nombre, **{k: v for k, v in uso.items() if k != "modelo"}})
    datos = modelo._extraer_json(texto)

    # Controles: los mismos del barrido (nada que no esté en el texto enviado) y los de estilo.
    texto_enviado = calidad.texto_items(items)
    tarjeta = {"clasificacion": "confirmado", "fecha": reg["fecha"], "titulo": limpiar_texto(datos.get("titulo")) or reg["titulo"],
               "resumen": limpiar_texto(datos.get("resumen")),
               "fuentes": fuentes}
    ok, motivos = control.verificar_nombres(tarjeta, texto_enviado)
    if ok:
        ok, m2 = calidad.aplicar_regla_maxima(tarjeta, texto_enviado)
        motivos += m2
    if not ok or not tarjeta.get("resumen"):
        avisos.append("El título o la bajada tenían datos que no están en el registro ni en las notas: se usó el título del registro.")
        tarjeta.update(titulo=reg["titulo"], resumen=reg["resumen"] or "")
    avisos += motivos
    if ext["parrafos"][1]:
        cuerpo, cambios = modelo.verificar_cuerpo(str(datos.get("cuerpo") or ""), tarjeta["titulo"], items)
        parrafos = [p for p in cuerpo.split("\n\n") if p][:ext["parrafos"][1]]
        if parrafos:
            tarjeta["cuerpo"] = "\n\n".join(parrafos)
        avisos += cambios
    return tarjeta


def crear(raiz: Path, privado: Path | None, origen: str, clave: str, tamano: str, llamar=None,
          descargar=recoleccion.descargar_http, ahora: datetime | None = None,
          llamar_notas=None, descargar_notas=None, dir_sei: Path | None = None) -> dict:
    raiz = Path(raiz)
    ahora = ahora or datetime.now(timezone.utc)
    if tamano not in TAMANOS:
        raise SystemExit("Tamaño desconocido: small, medium o large.")
    ajustes = leer_json(raiz / "config" / "ajustes.json", {})
    reg = buscar_registro(raiz, privado, origen, clave)
    conf, ext = ajustes.get("crear_tarjeta") or {}, extension(ajustes, tamano)
    # El texto de cada nota entra con el mismo largo que en el flujo de NOTAS: con menos material, la M sale corta.
    largo = conf.get("max_caracteres_por_fuente") or ajustes.get("max_caracteres_extracto_tarjeta", 3000)
    items = items_de_fuentes(reg["fuentes"], {**ajustes, "max_caracteres_extracto_tarjeta": largo}, descargar)
    # Lo que dice el registro también cuenta como texto enviado (para los controles).
    items.insert(0, {"fuente": "registro", "url": "", "titulo": reg["titulo"], "primera_linea": reg["resumen"],
                     "extracto": "\n".join(x for x in (reg["cuerpo"], json.dumps(reg["datos"], ensure_ascii=False)
                                                       if reg["datos"] else "") if x), "clase": "registro"})
    mensaje = "Hecho registrado:\n" + json.dumps({k: reg[k] for k in ("fecha", "titulo", "resumen", "cuerpo", "datos")},
                                                 ensure_ascii=False) + "\n\nNotas que lo cuentan:\n" + "\n\n".join(
        f"[{it['fuente']}] {it.get('titulo') or ''}\n{it.get('primera_linea') or ''}\n{it.get('extracto') or ''}".strip()
        for it in items[1:])
    fuentes = [{"nombre": f.get("nombre", ""), "fecha": f.get("fecha"), "url": f.get("url", "")} for f in reg["fuentes"]]
    avisos, para_revisar, gastos, tarjeta = [], [], [], None
    if conf.get("flujo") == "notas" and reg["fuentes"]:
        try:
            n = redactar_con_notas(raiz, reg, clave if origen == "hechos" else "", ext, ajustes, ahora.date(), dir_sei, llamar_notas, descargar_notas)
            gastos += n["llamadas"]
            avisos += n["avisos"]
            if n["version"]:
                v = n["version"]
                tarjeta = {"clasificacion": "confirmado", "fecha": reg["fecha"], "titulo": v["titulo"], "resumen": v["resumen"], "fuentes": fuentes}
                parrafos = [p for p in v["cuerpo"].split("\n") if p.strip()][:ext["parrafos"][1]]
                if parrafos:
                    tarjeta["cuerpo"] = "\n\n".join(parrafos)
                para_revisar += [f"TOOL: {str(x)[:200]}" for x in n["problemas"]] + [f"por confirmar: {str(x)[:200]}" for x in v["por_confirmar"][:6]]
            else:
                avisos.append("NOTAS no devolvió la tarjeta" + (f" ({n['motivo']})" if n["motivo"] else ""))
        except Exception as e:  # noqa: BLE001 — la tarjeta sale igual, por el camino anterior
            avisos.append(f"NOTAS falló: {type(e).__name__}")
        if not tarjeta:
            para_revisar.append("redactada con el modelo chico: el flujo de NOTAS no respondió")
    if not tarjeta:
        tarjeta = _redactar_simple(reg, items, mensaje, ext, conf, ajustes, fuentes, llamar, avisos, gastos)
    if ext["parrafos"][1]:
        largo_cuerpo = contar_palabras(tarjeta.get("cuerpo", ""))
        if largo_cuerpo < ext["palabras"][0]:  # se avisa, no se rellena ni se vuelve a llamar al modelo
            para_revisar.append(f"más corta que una {LETRA[tamano]}: {largo_cuerpo} palabras de {ext['palabras'][0]} a {ext['palabras'][1]}")
    avisos += para_revisar
    uso = {k: sum(g.get(k, 0) or 0 for g in gastos) for k in ("tokens_entrada", "tokens_salida", "tokens_cache_escritura", "tokens_cache_lectura")}
    uso["costo_usd"] = round(sum(g.get("costo_usd", 0) or 0 for g in gastos), 6)
    imagenes = modelo.imagenes_de_fuentes(items[1:])
    if imagenes:
        tarjeta["imagen"], tarjeta["imagenes"] = imagenes[0]["url"], imagenes
    estilo.aplicar(raiz, ahora.date().isoformat(), f"registro-{ahora.strftime('%Y%m%dT%H%M%S')}", [tarjeta],
                   estilo.contexto(raiz, ahora.date(), recoleccion.descargar_http))
    revision.marcar([tarjeta])
    coherencia.marcar([tarjeta])
    hoy_dol = ahora.date()
    dolares.corregir_y_anotar(raiz, hoy_dol.isoformat(), f"registro-{ahora.strftime('%Y%m%dT%H%M%S')}", [tarjeta])
    tarjeta["revisar"] = list(dict.fromkeys((tarjeta.get("revisar") or []) + ["tarjeta creada desde el registro"] + para_revisar))

    hoy = ahora.date()
    corrida = {"id": f"registro-{ahora.strftime('%Y%m%dT%H%M%S')}", "origen": "registro", "titulo_mostrar": "Tarjeta creada desde el registro",
               "estado": "ok", "motivo": None, "tarjetas": [tarjeta], "escena_latam": {"tarjetas": [], "texto": None},
               "notas": [f"Creada desde {origen} ({clave}), tamaño {tamano}."], "uso": uso, "controles": [{"motivo": a} for a in avisos]}
    agregar_corrida(raiz, hoy, corrida)
    nid = registro.id_hecho(hoy.isoformat(), corrida["id"], tarjeta["titulo"])
    ruta_ed = raiz / "data" / "ediciones.json"
    ediciones = leer_json(ruta_ed, None) or {"tarjetas": {}}
    ediciones.setdefault("tarjetas", {})[nid] = {
        "oculta": True, "original": {"titulo": tarjeta["titulo"], "resumen": tarjeta["resumen"]},
        "historial": [{"fecha": ahora.strftime("%Y-%m-%d %H:%M UTC"), "motivo": f"Creada desde {origen} ({tamano}); oculta hasta revisarla.", "campos": ["oculta"]}]}
    escribir_json(ruta_ed, ediciones)
    ruta_costos = raiz / "data" / "costos.json"
    costos = leer_json(ruta_costos, {"corridas": []})
    for g in gastos:  # una línea por llamada, con el id de la corrida
        costos["corridas"].append({"fecha": hoy.isoformat(), "id": corrida["id"], "tipo": "tarjeta_registro", "estado": "ok", "tamano": tamano,
                                   "palabras_cuerpo": contar_palabras(tarjeta.get("cuerpo", "")), "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, **g})
    escribir_json(ruta_costos, costos)
    return {"nid": nid, "titulo": tarjeta["titulo"], "tamano": tamano, "costo_usd": uso.get("costo_usd", 0.0), "avisos": avisos}


def main() -> None:
    ap = argparse.ArgumentParser(description="Crea una tarjeta oculta desde el registro.")
    ap.add_argument("--origen", required=True, choices=("hechos", "archivo"))
    ap.add_argument("--clave", required=True)
    ap.add_argument("--tamano", required=True, choices=TAMANOS)
    a = ap.parse_args()
    privado = os.environ.get("MESA_DIR_PRIVADO", "").strip()
    sei_dir = os.environ.get("PREPARAR_DIR_SEI", "").strip()
    r = crear(RAIZ, Path(privado) if privado else None, a.origen, a.clave, a.tamano, dir_sei=Path(sei_dir) if sei_dir else None)
    # Solo datos de la tarjeta creada (nunca el contenido de los documentos de SEI).
    print(json.dumps({k: r[k] for k in ("nid", "tamano", "costo_usd")}, ensure_ascii=False))
    print(f"Avisos: {len(r['avisos'])}")


if __name__ == "__main__":
    main()

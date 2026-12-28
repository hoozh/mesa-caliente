"""Prueba de NOTAS en el barrido (pedido de Hoozh, 17 dic 2026): tres barridos en los que cada tarjeta seleccionada
pasa por el mismo camino que «Preparar → Nota», adaptado a tarjeta.

Por tarjeta: extraer con un modelo chico (hechos con su fuente, citas con autor, choques entre fuentes y los datos de la
base), redactar con el mejor modelo y los documentos de voz (más el estilo.md del tipo F a I), revisar con el revisor
de la instalación con hasta 1 ronda de corrección. Largo: lead y de 3 a 6 párrafos.

- La versión de hoy se genera igual; la tarjeta guarda las dos. La página muestra la de NOTAS cuando quedó «lista»
  (revisor sin errores); si no, la de hoy. El administrador muestra las dos.
- Topes propios (config/ajustes.json → prueba_notas): por día y en total. Si un día llega al tope, las tarjetas que
  faltan salen como hoy y queda anotado. Costo en data/costos.json, tipo «prueba_notas», fuera del tope del barrido.
- Base de datos sin llamadas extra: lo que extrae el paso del modelo chico llena país del evento, país de jugadores,
  premio y torneo (data/base/completado.json, con la misma validación por evidencia que los lotes). Los hechos con su
  fuente y las citas con su autor van al repositorio privado (resultados/prueba_notas/extraccion/<id>.json); la base
  pública solo lleva los conteos.
- Registro por tarjeta (costo, tokens, tiempo, revisor, largo, tipo, fuentes por hecho, campos completados) en el
  privado: resultados/prueba_notas/registro.jsonl. Los registros de Actions solo muestran costos y tokens.
- Se apaga sola: fuera de las fechas o después de la cantidad de barridos configurada.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from .util import escribir_json, leer_json

SISTEMA_EXTRAER_DATOS = (
    "Extrae hechos de las fuentes de una noticia. Responde solo con JSON compacto, en una sola línea, sin texto antes "
    "ni después:\n"
    '{"hechos":[{"texto":"…","fuente":"F1","clase":"dato|cita|contexto","autor":""}],'
    '"choques":[{"tema":"…","fuentes":["F1","F2"],"detalle":"…"}],'
    '"datos":{"pais_evento":"","pais_evento_evidencia":"","jugadores":[{"nombre":"","pais":"","evidencia":""}],'
    '"serie":"","festival":"","evento":"","premio":{"monto":"","evidencia":""},"fecha_evento":""}}\n'
    "Cada hecho es una oración breve en español con un solo dato, y su fuente es la que lo dice. Las cifras, fechas, "
    "nombres y apodos van exactamente como en la fuente. Una cita textual va traducida con fidelidad, clase «cita» y su "
    "autor. No agregues nada que no esté en las fuentes; no opines sobre ellas. Si dos fuentes dan datos distintos sobre "
    "lo mismo, va en «choques».\n"
    "En «datos»: pais_evento es el país donde se juega el evento en vivo, en español, vacío si es online o si no lo dice; "
    "un país (del evento o de un jugador) y el premio solo con «evidencia»: un fragmento literal y breve (hasta 10 "
    "palabras) copiado tal cual de una fuente, en su idioma. Si la fuente no lo dice, vacío: no uses lo que sepas. "
    "Un gentilicio de provincia, estado o ciudad cuenta como dicho por la fuente: «mendocino», «rosarino» o «cordobés» es Argentina; «paulista» o «carioca», Brasil; «regiomontano», México (evidencia: ese gentilicio). "
    "serie es el circuito («WSOP Circuit»), festival la parada («WSOP Circuit Panamá 2026»), evento el torneo dentro "
    "del festival («Main Event»). premio.monto es el premio principal del ganador tal como lo escribe la fuente. "
    "fecha_evento: AAAA-MM-DD del hecho principal (la mesa final, el anuncio) solo si la fuente la da; si no, vacío."
)

FORMATO_TARJETA = (
    'Responde solo con JSON: {"tipo_nota":"A","categoria":"…","h1":"…","lead":"…","bloques":[…],'
    '"etiquetas":["…"],"por_confirmar":["…"]}. Reglas de tarjeta de Mesa Caliente (de la prueba del 18 al 20 dic '
    "2026; mandan sobre la plantilla del tipo):\n"
    "1. Tarjeta corta: el «lead» (una o dos oraciones con el hecho principal) y de 3 a 6 bloques, todos "
    '{"tipo":"parrafo","texto":"…"}: sin subtítulos, listas, citas aparte ni bloques del CMS. No se usa la plantilla '
    "de secciones del tipo (A a I): el tipo solo ordena los datos (en un resultado, puesto y premio en el lead; en un "
    "anuncio, fechas y sede en el lead).\n"
    "2. La fuente se nombra donde aporta, nunca como fórmula: ningún párrafo empieza con «Según informó», «Según "
    "publicó» ni parecidos; el medio se nombra en medio o al final de la oración. Se enlaza con el término como ancla, "
    "en Markdown, y solo a fuentes recibidas (las de la noticia o las URL de los antecedentes).\n"
    "3. Nacionalidad y fecha solo si la fuente las da: si no, no se escriben ni se marcan en el texto y van a "
    "«por_confirmar». Un gentilicio regional de la fuente vale como país (mendocino es argentino; paulista, "
    "brasileño). La fecha de la noticia no es la fecha del evento.\n"
    "4. Jornada en vivo (torneo en curso: Día 1, quedan N jugadores): el titular dice el estado («lidera el Día 1», "
    "«sigue en carrera»), los stacks van como dato y el premio del primero como «se llevará». «Lidera» solo con el "
    "conteo de fichas que lo muestre. No se llama «mesa final» a lo que no lo es.\n"
    "5. Si hay tarjetas anteriores del mismo torneo, se cuenta lo nuevo y lo anterior va en una oración de contexto.\n"
    "6. Los antecedentes y perfiles recibidos se usan solo si aportan (una o dos oraciones, con su fecha); nunca se "
    "inventa un antecedente.\n"
    "7. Todo el texto en español neutro (reglas comunes §2), también cuando la fuente en español usa formas de España "
    "o del Río de la Plata: nada de vosotros, os ni vuestro; nada de voseo ni «acá», «chequear», «recién»; vocabulario "
    "general: «deja en pausa» y no «aparca», «pausa» y no «parón», «computadora» y no «ordenador», «inscritos» y no «inscriptos». Una cita traducida "
    "también va en español neutro, como pide la Guía de traducción («Los quiero a todos», no «Os quiero a todos»): se "
    "traduce el sentido y la cita sigue atribuida a su autor.\n"
    "Una cita va dentro de un párrafo, con comillas curvas y su autor. Lo que no está en los hechos, en las fuentes ni "
    "en los antecedentes no se escribe; si hace falta, va en «por_confirmar»."
)


# ---------------------------------------------------------------- estado de la prueba


def configuracion(ajustes: dict) -> dict:
    """Tarjetas con NOTAS: «notas_tarjetas» (fijo desde el 20 dic); «prueba_notas» era la prueba del 18 al 20 dic."""
    return ajustes.get("notas_tarjetas") or ajustes.get("prueba_notas") or {}


def ruta_estado(raiz: Path) -> Path:
    return Path(raiz) / "data" / "prueba_notas.json"


def activa(raiz: Path, ajustes: dict, hoy: date) -> tuple[bool, str]:
    cfg = configuracion(ajustes)
    if not cfg.get("activa"):
        return False, "apagada"
    if cfg.get("inicio") and hoy.isoformat() < cfg["inicio"]:
        return False, f"empieza el {cfg['inicio']}"
    if cfg.get("fin") and hoy.isoformat() > cfg["fin"]:
        return False, f"terminó el {cfg['fin']}"
    if cfg.get("barridos"):
        estado = leer_json(ruta_estado(raiz), {}) or {}
        if len(estado.get("barridos", [])) >= int(cfg["barridos"]):
            return False, f"ya corrió en {len(estado['barridos'])} barridos"
    return True, ""


def gastado(costos: dict, hoy: date | None = None, tipo: str = "prueba_notas") -> float:
    return round(sum(x.get("costo_usd", 0) for x in costos.get("corridas", [])
                     if x.get("tipo") == tipo and (hoy is None or x.get("fecha") == hoy.isoformat())), 6)


# ---------------------------------------------------------------- llamada (clave propia, esfuerzo por paso)


def llamador(cfg: dict):
    """Llamada a la API con la clave de la prueba; el modelo chico con esfuerzo bajo (su razonamiento cuenta en el tope)."""
    import anthropic

    from .modelo import ErrorModelo

    clave = (os.environ.get("ANTHROPIC_API_KEY_PRUEBA") or os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    if not clave:
        raise ErrorModelo("Falta la clave de la prueba de NOTAS.")
    cliente = anthropic.Anthropic(api_key=clave, timeout=300.0, max_retries=2)
    esfuerzos = cfg.get("esfuerzo") or {}

    def llamar(sistema, mensaje, modelo, max_tokens):
        extra = {"output_config": {"effort": esfuerzos[modelo]}} if esfuerzos.get(modelo) else {}
        r = cliente.messages.create(model=modelo, max_tokens=max_tokens, system=sistema,
                                    messages=[{"role": "user", "content": mensaje}], extra_body=extra or None)
        uso = {"tokens_entrada": r.usage.input_tokens, "tokens_salida": r.usage.output_tokens}
        for campo, k in (("cache_creation_input_tokens", "tokens_cache_escritura"), ("cache_read_input_tokens", "tokens_cache_lectura")):
            if getattr(r.usage, campo, 0):
                uso[k] = int(getattr(r.usage, campo))
        if r.stop_reason == "max_tokens":
            uso["truncado"] = True
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text"), uso

    return llamar


# ---------------------------------------------------------------- tarjeta → paquete → versión de NOTAS


def paquete_de(t: dict, nid: str, fecha: str, hecho: dict | None) -> dict:
    from .base import TIPOS_NOTA, tipo_nota

    hecho = hecho or {}
    letra, origen = tipo_nota({"titulo": t.get("titulo", ""), "tipo": hecho.get("tipo", "")})
    oraciones = [o.strip() for o in re.split(r"(?<=[.!?])\s+", f"{t.get('resumen') or ''} {t.get('cuerpo') or ''}") if len(o.strip()) > 20]
    nombres = [f.get("nombre") for f in t.get("fuentes") or [] if f.get("nombre")]
    return {"id": nid, "noticia": {"id": nid, "fecha": fecha, "titulo": t.get("titulo", ""), "bajada": t.get("resumen", ""),
                                   "clasificacion": t.get("clasificacion", "")},
            "tipo_nota": {"letra": letra, "nombre": TIPOS_NOTA.get(letra, ""), "origen": origen},
            "salas": hecho.get("salas") or [], "jugadores": hecho.get("jugadores") or [], "torneo": hecho.get("torneo") or "",
            "fuentes": [{"nombre": f.get("nombre"), "url": f.get("url")} for f in t.get("fuentes") or [] if f.get("url")],
            "hechos": [{"texto": o, "fuentes": nombres[:1]} for o in oraciones[:15]], "falta": []}


def version_de(r: dict) -> dict:
    nota = r["nota"]
    parrafos = [b.get("texto", "").strip() for b in nota.get("bloques", []) if b.get("tipo") == "parrafo" and b.get("texto")]
    rev = r.get("revision") or {}
    return {"titulo": nota.get("h1", ""), "resumen": nota.get("lead", ""), "cuerpo": "\n".join(parrafos),
            "tipo_nota": r.get("tipo_nota"), "estado": r["estado"], "parrafos": len(parrafos),
            "errores": len(rev.get("errores", [])), "avisos": len(rev.get("avisos", [])),
            "por_confirmar": nota.get("por_confirmar", []), "costo_usd": r["cuenta"].total}


def _palabras(*textos: str) -> int:
    return sum(len(re.findall(r"\w+", re.sub(r"\]\([^)]+\)", "]", x or ""))) for x in textos)


def aplicar(raiz: Path, hoy: date, corrida: dict, tarjetas: list[dict], hechos_por_id: dict, costos: dict, ajustes: dict,
            privado: Path | None, dir_sei: Path | None, llamar=None, descargar=None, reloj=time.monotonic,
            manual: bool = False, llamar_busqueda=None, investigar_forzado: bool | None = None,
            latam: list | None = None) -> dict:
    """Corre la prueba sobre las tarjetas del barrido (en el lugar). Devuelve el resumen para la corrida.
    manual=True (prueba de una tarjeta ya publicada): no toca la base pública ni el contador de barridos, y el costo va
    con tipo «prueba_notas_manual», fuera de los topes de la prueba."""
    from . import completar
    from .preparar import nota as nota_mod
    from .registro import cargar_salas, id_hecho

    cfg = configuracion(ajustes)
    conf_nota = {**((leer_json(Path(raiz) / "config" / "preparar.json", {}) or {}).get("instalacion", {}).get("nota", {})),
                 **(cfg.get("nota") or {})}
    precios = {**(leer_json(Path(raiz) / "config" / "preparar.json", {}) or {}).get("precios_usd_por_millon", {}),
               **ajustes.get("precios_usd_por_millon", {})}
    tope_dia = float(cfg.get("tope_usd_dia", 1))
    tope_total = float(cfg["tope_usd_total"]) if cfg.get("tope_usd_total") else float("inf")
    tipo_costo = cfg.get("tipo_costo", "prueba_notas")
    from .catalogo_torneos import Catalogo
    from .contexto import Contexto, lineas as lineas_contexto
    ctx_cfg = cfg.get("contexto") or {}
    ctx = Contexto(raiz, dir_sei) if cfg.get("contexto") is not False else None
    cat_torneos = Catalogo(raiz)
    resumen = {"tarjetas": len(tarjetas), "hechas": 0, "listas": 0, "saltadas": {}, "costo_usd": 0.0}
    series, salas = completar.catalogo_series(raiz), {s["nombre"] for s in cargar_salas(raiz)["salas"]}
    base_comp = completar._cargar(Path(raiz) / "data" / "base" / "completado.json")
    registro = []
    llamar = llamar or llamador(cfg)
    ultimo = float(cfg.get("costo_estimado_primera", 0.4))
    # Investigación de pago (20 dic): las 3 tarjetas con más puntaje, con tope propio por día.
    from . import investigacion as inv_mod
    inv_cfg = cfg.get("investigacion") or {}
    inv_activa = bool(inv_cfg.get("activa")) if investigar_forzado is None else investigar_forzado
    inv_tipo = inv_cfg.get("tipo_costo", "investigacion_tarjetas") + ("_manual" if manual else "")
    inv_tope = float(inv_cfg.get("tope_usd_dia", 0.3))
    inv_gasto, inv_ultimo = 0.0, float(inv_cfg.get("costo_estimado", 0.08))
    nids = [t.get("_nid") or id_hecho(hoy.isoformat(), corrida["id"], t.get("titulo", "")) for t in tarjetas]
    elegidas: set = set()
    noticias_base: list = []
    registro_inv: dict = {}
    if inv_activa:
        latam_ids = {id(x) for x in latam or []}
        vistas = [{**t, "_nid": n, "_latam": id(t) in latam_ids or "latam" in (t.get("secs") or [])}
                  for t, n in zip(tarjetas, nids)]
        letras = {n: paquete_de(t, n, hoy.isoformat(), hechos_por_id.get(n))["tipo_nota"]["letra"] for t, n in zip(tarjetas, nids)}
        elegidas = inv_mod.elegir(vistas, letras, int(inv_cfg.get("tarjetas", 3)))
        b_ = leer_json(Path(raiz) / "data" / "base" / "noticias.json", {}) or {}
        noticias_base = b_ if isinstance(b_, list) else b_.get("noticias", [])
        llamar_busqueda = llamar_busqueda or inv_mod.llamador_busqueda(inv_cfg)
    for t, nid in zip(tarjetas, nids):
        fila = {"fecha": hoy.isoformat(), "corrida": corrida["id"], "id": nid, "titulo": t.get("titulo", "")}
        if t.get("clasificacion") == "rumor":
            resumen["saltadas"]["rumor"] = resumen["saltadas"].get("rumor", 0) + 1
            registro.append({**fila, "estado": "saltada", "motivo": "rumor (el estándar no redacta rumores salvo pedido)"})
            continue
        if not t.get("fuentes"):
            registro.append({**fila, "estado": "saltada", "motivo": "sin fuentes"})
            continue
        dia = gastado(costos, hoy, tipo_costo) + resumen["costo_usd"]
        total = gastado(costos, None, tipo_costo) + resumen["costo_usd"]
        if not manual and (dia + ultimo > tope_dia or total + ultimo > tope_total):
            motivo = "tope del día" if dia + ultimo > tope_dia else "tope total"
            resumen["saltadas"][motivo] = resumen["saltadas"].get(motivo, 0) + 1
            registro.append({**fila, "estado": "saltada", "motivo": f"{motivo}: sale con la redacción anterior"})
            continue
        inicio = reloj()
        paq = paquete_de(t, nid, hoy.isoformat(), hechos_por_id.get(nid))
        nombre_t, _, propuesta_t = cat_torneos.normalizar(paq["torneo"]) if paq.get("torneo") else ("", "", "")
        torneo_norm = nombre_t or propuesta_t
        datos_ctx: dict = {}
        if ctx:
            datos_ctx = ctx.para(nid, hoy, [j.get("nombre", "") for j in paq["jugadores"]], torneo_norm, "", paq["salas"],
                                 paq["tipo_nota"]["letra"], int(ctx_cfg.get("dias_atras", 120)),
                                 int(ctx_cfg.get("max_antecedentes", 6)), int(ctx_cfg.get("max_notas_sitio", 3)),
                                 titulo=paq["noticia"]["titulo"])
            # Regla de tarjeta: un resultado que repite un torneo ya publicado en los últimos días no se redacta de nuevo.
            limite = (hoy - timedelta(days=int(cfg.get("repetida_dias", 7)))).isoformat()
            repetida = next((a for a in datos_ctx.get("hilo", []) if paq["tipo_nota"]["letra"] in ("C", "D")
                             and a["fecha"] >= limite), None)
            if repetida:
                motivo = f"repite el torneo de la tarjeta del {repetida['fecha']} («{repetida['titulo'][:80]}»)"
                t["revisar"] = list(dict.fromkeys([*(t.get("revisar") or []), motivo]))
                resumen["saltadas"]["repetida"] = resumen["saltadas"].get("repetida", 0) + 1
                registro.append({**fila, "estado": "saltada", "motivo": f"{motivo}: sale con la redacción anterior y queda para revisar"})
                continue
            paq["contexto_lineas"] = lineas_contexto(datos_ctx)
        investigada = None
        conf_esta = conf_nota
        if nid in elegidas:
            hoy_inv = gastado(costos, hoy, inv_tipo) + inv_gasto
            if not manual and hoy_inv + inv_ultimo > inv_tope:
                fila["investigacion"] = "tope del día: se redacta sin investigación"
            else:
                try:
                    investigada = inv_mod.investigar(t, paq["fuentes"], inv_cfg, precios, llamar_busqueda)
                except Exception as e:  # noqa: BLE001 — sin investigación, la tarjeta sale igual
                    fila["investigacion"] = f"falló ({type(e).__name__}): se redacta sin investigación"
                if investigada:
                    inv_gasto = round(inv_gasto + investigada["costo_usd"], 6)
                    inv_ultimo = max(investigada["costo_usd"], 0.02)
                    costos.setdefault("corridas", []).append(
                        {"fecha": hoy.isoformat(), "id": f"investigacion-{nid}", "tipo": inv_tipo, "paso": "investigar",
                         "modelo": inv_cfg.get("modelo", "claude-haiku-5-5"), **investigada["uso"],
                         "costo_usd": investigada["costo_usd"]})
                    extra = inv_mod.hermanas(t, nid, noticias_base, int(inv_cfg.get("max_hermanas", 3)))
                    if investigada.get("oficial"):
                        extra.insert(0, {**investigada["oficial"], "clase": "oficial"})
                    paq["fuentes"] = paq["fuentes"] + extra
                    conf_esta = {**conf_nota, "max_fuentes": int(conf_nota.get("max_fuentes", 4)) + len(extra)}
                    paq["contexto_lineas"] = (paq.get("contexto_lineas") or []) + inv_mod.lineas(investigada)
                    investigada["fuentes_extra"] = extra
                    registro_inv[nid] = {k: investigada[k] for k in ("oficial", "reacciones", "contexto", "fuentes_extra", "costo_usd")}
                    resumen["investigacion_usd"] = round(resumen.get("investigacion_usd", 0) + investigada["costo_usd"], 6)
        try:
            with tempfile.TemporaryDirectory(prefix="prueba-") as tmp:
                r = nota_mod.generar(paq, conf_esta, precios, dir_sei, llamar,
                                     descargar or nota_mod.descargar_texto, carpeta_trabajo=Path(tmp),
                                     sistema_extraer=SISTEMA_EXTRAER_DATOS, formato=FORMATO_TARJETA, docx=False)
        except Exception as e:  # noqa: BLE001 — una tarjeta que falla sale como hoy
            registro.append({**fila, "estado": "fallida", "motivo": f"{type(e).__name__}: {str(e)[:160]}", "segundos": round(reloj() - inicio, 1)})
            continue
        segundos = round(reloj() - inicio, 1)
        for x in r["cuenta"].llamadas:
            costos.setdefault("corridas", []).append({"fecha": hoy.isoformat(), "id": f"notas-tarjeta-{nid}",
                                                      "tipo": f"{tipo_costo}_manual" if manual else tipo_costo, **x})
        resumen["costo_usd"] = round(resumen["costo_usd"] + r["cuenta"].total, 6)
        ultimo = max(r["cuenta"].total, 0.1)
        if r.get("estado") == "fallida":
            registro.append({**fila, "estado": "fallida", "motivo": r.get("motivo", ""), "segundos": segundos, "costo_usd": r["cuenta"].total})
            continue
        fecha_ev = str(((r.get("extraccion") or {}).get("datos") or {}).get("fecha_evento") or "")[:10]
        viejo = (bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha_ev)) and paq["tipo_nota"]["letra"] in ("C", "D")
                 and fecha_ev < (hoy - timedelta(days=int(cfg.get("resultado_viejo_dias", 3)))).isoformat())
        if viejo:  # regla de tarjeta: un resultado viejo no se muestra como noticia del día; queda para revisar
            t["revisar"] = list(dict.fromkeys([*(t.get("revisar") or []), f"resultado viejo: el evento fue el {fecha_ev}"]))
            r["estado"] = "con_errores"
        v = version_de(r)
        t["version_hoy"] = {k: t.get(k) or "" for k in ("titulo", "resumen", "cuerpo")}
        t["version_notas"] = v
        resumen["hechas"] += 1
        resumen["listas"] += v["estado"] == "lista"

        # Base de datos con lo extraído (sin llamadas extra).
        ext = r.get("extraccion") or {}
        hechos = ext.get("hechos") or []
        c = {"titulo": t.get("titulo", ""), "texto": f"{t.get('resumen') or ''}\n{t.get('cuerpo') or ''}", "texto_fuente": r.get("texto_fuentes", "")}
        datos = completar.validar(c, ext.get("datos") or {}, series, salas)
        con_fuente = [h for h in hechos if h.get("fuente")]
        citas = [h for h in hechos if h.get("clase") == "cita" and h.get("autor")]
        datos.update({"origen": "prueba_notas", "fecha": hoy.isoformat(), "hechos": len(hechos), "hechos_con_fuente": len(con_fuente),
                      "citas_con_autor": len(citas), "choques": len(ext.get("choques") or [])})
        previo = base_comp["noticias"].get(nid, {})
        base_comp["noticias"][nid] = {**datos, **{k: v_ for k, v_ in previo.items() if v_ and k not in datos}}
        if datos.get("serie_propuesta"):
            base_comp["series_propuestas"][datos["serie_propuesta"]] = base_comp["series_propuestas"].get(datos["serie_propuesta"], 0) + 1
        campos = [k for k in ("tipo_nota", "pais_evento", "jugadores", "serie", "festival", "evento", "premio") if datos.get(k)]
        jug_pais = sum(1 for j in datos.get("jugadores") or [] if j.get("pais"))
        if privado:
            escribir_json(Path(privado) / "resultados" / "prueba_notas" / "extraccion" / f"{nid}.json",
                          {"id": nid, "fecha": hoy.isoformat(), "titulo": t.get("titulo", ""), "hechos": hechos,
                           "choques": ext.get("choques") or [], "datos": datos, "fuentes": r.get("fuentes", []),
                           "investigacion": registro_inv.get(nid)})
        fuentes_hecho = len({h.get("fuente") for h in con_fuente})
        rev = r.get("revision") or {}
        registro.append({**fila, "estado": v["estado"], "mostrada": v["estado"] == "lista", "tipo_nota": v["tipo_nota"],
                         "costo_usd": r["cuenta"].total, "segundos": segundos, "rondas": r["rondas"],
                         "tokens": {k: sum(x.get(k, 0) for x in r["cuenta"].llamadas) for k in
                                    ("tokens_entrada", "tokens_salida", "tokens_cache_escritura", "tokens_cache_lectura")},
                         "llamadas": [{k: x.get(k) for k in ("paso", "modelo", "costo_usd")} for x in r["cuenta"].llamadas],
                         "revisor": {"errores": [h["regla"] for h in rev.get("errores", [])], "avisos": [h["regla"] for h in rev.get("avisos", [])]},
                         "palabras_notas": _palabras(v["titulo"], v["resumen"], v["cuerpo"]),
                         "palabras_hoy": _palabras(t["version_hoy"]["titulo"], t["version_hoy"]["resumen"], t["version_hoy"]["cuerpo"]),
                         "parrafos": v["parrafos"], "fuentes": len(r.get("fuentes", [])),
                         "fuentes_respondieron": sum(1 for f in r.get("fuentes", []) if f.get("respondio")),
                         "hechos": len(hechos), "hechos_con_fuente": len(con_fuente), "fuentes_distintas_en_hechos": fuentes_hecho,
                         "citas_con_autor": len(citas), "choques": len(ext.get("choques") or []),
                         "campos_completados": campos, "jugadores_con_pais": jug_pais,
                         "descartado_por_evidencia": datos.get("descartado", []), "por_confirmar": len(v["por_confirmar"]),
                         "avisos_proceso": r.get("avisos", []),
                         "contexto": {k: len(datos_ctx.get(k) or []) for k in ("hilo", "antecedentes", "perfiles", "notas_sitio")},
                         "fecha_evento": fecha_ev, "resultado_viejo": viejo,
                         "investigacion": ({"costo_usd": investigada["costo_usd"],
                                            "urls_usadas": sum(1 for u in {x["url"] for x in investigada["reacciones"] + investigada["contexto"]}
                                                               if u in f"{v['resumen']}\n{v['cuerpo']}"),
                                            "urls_ofrecidas": len({x["url"] for x in investigada["reacciones"] + investigada["contexto"]}), "busquedas": investigada["uso"].get("busquedas", 0),
                                            "lecturas": investigada["uso"].get("lecturas", 0),
                                            "cortada": bool(investigada["uso"].get("sin_json")),
                                            "reacciones": len(investigada["reacciones"]), "contexto": len(investigada["contexto"]),
                                            "oficial": bool(investigada.get("oficial")),
                                            "hermanas": sum(1 for f in investigada["fuentes_extra"] if f.get("clase") == "hermana")}
                                           if investigada else fila.get("investigacion"))})
    if manual:
        if privado:
            sufijo = "" if investigar_forzado is None else ("-con-investigacion" if investigar_forzado else "-sin-investigacion")
            for fila, tj in zip([f for f in registro], tarjetas):
                escribir_json(Path(privado) / "resultados" / "prueba_notas" / "manual" / f"{fila['id']}{sufijo}.json",
                              {"registro": fila, "version_notas": tj.get("version_notas"), "version_hoy": tj.get("version_hoy"),
                               "investigacion": (registro_inv.get(fila["id"]))})
        return {**resumen, "registro": registro}
    escribir_json(Path(raiz) / "data" / "base" / "completado.json", base_comp)
    if privado:
        ruta = Path(privado) / "resultados" / "prueba_notas" / "registro.jsonl"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as f:
            for fila in registro:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    estado = leer_json(ruta_estado(raiz), {}) or {}
    estado.setdefault("barridos", []).append({"fecha": hoy.isoformat(), "corrida": corrida["id"], "tarjetas": resumen["tarjetas"],
                                               "hechas": resumen["hechas"], "listas": resumen["listas"],
                                               "saltadas": resumen["saltadas"], "costo_usd": resumen["costo_usd"]})
    estado["barridos"] = estado["barridos"][-90:]
    escribir_json(ruta_estado(raiz), estado)
    return resumen


def main() -> None:
    """Prueba a mano sobre una tarjeta ya publicada (no cambia la página ni la base): costo real y resultado."""
    import argparse
    from datetime import datetime, timezone

    from .util import RAIZ

    ap = argparse.ArgumentParser(description="Prueba de NOTAS sobre una tarjeta publicada.")
    ap.add_argument("--tarjeta", required=True, help="Id de la tarjeta (docs/datos/tarjetas.json)")
    ap.add_argument("--comparar", action="store_true", help="Redacta dos veces: sin y con la investigación de pago")
    a = ap.parse_args()
    t = next((x for x in (leer_json(RAIZ / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", []) if x.get("id") == a.tarjeta), None)
    if not t:
        raise SystemExit("No existe esa tarjeta.")
    campos = ("titulo", "resumen", "cuerpo", "clasificacion", "fuentes", "region")
    base_t = t.get("version_hoy") or {}  # si ya tiene versión de NOTAS, la prueba parte del texto anterior
    tarjeta = {"_nid": t["id"], **{k: t.get(k) for k in campos}, **{k: v for k, v in base_t.items() if v}}
    hechos = {h["id"]: h for h in __import__("mesa.registro", fromlist=["leer_jsonl"]).leer_jsonl(RAIZ / "data" / "registro" / "hechos.jsonl")}
    ajustes = leer_json(RAIZ / "config" / "ajustes.json", {}) or {}
    costos = leer_json(RAIZ / "data" / "costos.json", {"corridas": []}) or {"corridas": []}
    priv, sei = os.environ.get("MESA_DIR_PRIVADO", "").strip(), os.environ.get("PREPARAR_DIR_SEI", "").strip()
    hoy = datetime.now(timezone.utc).date()
    for forzado in ((False, True) if a.comparar else (None,)):
        r = aplicar(RAIZ, hoy, {"id": "manual"}, [dict(tarjeta)], {t["id"]: hechos.get(t["id"], {})}, costos, ajustes,
                    Path(priv) if priv else None, Path(sei) if sei else None, manual=True, investigar_forzado=forzado)
        escribir_json(RAIZ / "data" / "costos.json", costos)
        f = (r.get("registro") or [{}])[0]
        # Solo números: el texto queda en el privado.
        print(json.dumps({"investigacion_activa": forzado, **{k: f.get(k) for k in (
            "estado", "tipo_nota", "costo_usd", "segundos", "rondas", "llamadas", "revisor", "palabras_hoy", "palabras_notas",
            "parrafos", "fuentes", "fuentes_respondieron", "hechos", "citas_con_autor", "investigacion", "motivo")}},
            ensure_ascii=False))


if __name__ == "__main__":
    main()

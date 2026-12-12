"""Menú Preparar, opción «Nota». Sin red ni API: el modelo y la descarga son falsos.

Si PREPARAR_DIR_SEI apunta a una instalación con revisor y conversor, la última prueba también los corre."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mesa.preparar import activas, configuracion, nota

RAIZ = Path(__file__).resolve().parent.parent
AHORA = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)

PAQUETE = {
    "id": "2026-12-11-abc12345",
    "noticia": {"id": "2026-12-11-abc12345", "fecha": "2026-12-11", "titulo": "Sala X cambia su rake",
                "bajada": "La sala X bajó el rake de cash.", "clasificacion": "confirmado"},
    "tipo_nota": {"letra": "A", "nombre": "Industria, polémica o software", "origen": "tipo de la tarjeta"},
    "salas": ["Sala X"], "jugadores": [], "torneo": "", "cifras": [],
    "hechos": [{"texto": "La sala X bajó el rake de cash al 4% el 10 de diciembre.", "fuentes": ["Medio Uno"]}],
    "fuentes": [{"nombre": "Medio Uno", "url": "https://medio-uno.example/rake"},
                {"nombre": "Medio Dos", "url": "https://medio-dos.example/rake"},
                {"nombre": "Medio Uno", "url": "https://medio-uno.example/rake"}],
    "falta": [],
}

NOTA = {"tipo_nota": "A", "categoria": "Noticias", "h1": "La sala X baja el rake de cash al 4%",
        "lead": "La sala X redujo el rake de sus mesas de cash desde el 10 de diciembre.",
        "bloques": [{"tipo": "parrafo", "texto": "La sala X bajó el rake de cash al 4% el 10 de diciembre, según informó [Medio Uno](https://medio-uno.example/rake)."},
                    {"tipo": "subtitulo", "texto": "Qué queda por confirmar"},
                    {"tipo": "parrafo", "texto": "La sala no dijo si el cambio alcanza a los torneos."}],
        "etiquetas": ["Sala X", "Rake"], "por_confirmar": ["Si alcanza a los torneos."]}


class ModeloFalso:
    def __init__(self, respuestas):
        self.respuestas, self.pedidos = list(respuestas), []

    def __call__(self, sistema, mensaje, modelo, max_tokens):
        self.pedidos.append({"sistema": sistema, "mensaje": mensaje, "modelo": modelo})
        return json.dumps(self.respuestas.pop(0), ensure_ascii=False), {"tokens_entrada": 10000, "tokens_salida": 2000}


def descarga(textos):
    return lambda url, maximo: textos.get(url, "")


@pytest.fixture
def entorno(tmp_path):
    raiz = tmp_path / "pub"
    (raiz / "config").mkdir(parents=True)
    (raiz / "data").mkdir()
    shutil.copy(RAIZ / "config" / "preparar.json", raiz / "config" / "preparar.json")
    priv = tmp_path / "priv"
    (priv / "paquetes").mkdir(parents=True)
    (priv / "paquetes" / f"{PAQUETE['id']}.json").write_text(json.dumps(PAQUETE), encoding="utf-8")
    return raiz, priv


def test_menu_tiene_una_sola_opcion_activa():
    assert activas(RAIZ) == ["nota"]
    ids = [o["id"] for o in configuracion(RAIZ)["opciones"]]
    assert ids == ["nota", "ficha_seo", "resumen_fuentes", "pieza_redes"]


def test_fuentes_sin_repetir_y_con_id():
    f = nota.fuentes_del_paquete(PAQUETE, 5)
    assert [x["id"] for x in f] == ["F1", "F2"] and f[1]["nombre"] == "Medio Dos"


def test_control_basico_sin_fuente_por_parrafo():
    assert nota.control_basico(NOTA) == []  # los párrafos no llevan fuente propia: las fuentes van en el texto
    assert nota.control_basico({"h1": "", "lead": "x"}) == ["Falta el H1 o el Lead."]


def test_texto_fuente_con_el_orden_de_la_pagina():
    t = nota.a_texto_fuente(NOTA)
    orden = [t.index(x) for x in ("**Categoría:**", "# H1:", "**Lead:**", "[IMAGEN DE PORTADA]", "### Qué queda", "**Etiquetas:**")]
    assert orden == sorted(orden)


def test_costo_con_cache_de_opus_al_5_por_ciento():
    precios = {"claude-opus-5-5": {"entrada": 4.0, "salida": 20.0}}
    c = nota.costo("claude-opus-5-5", {"tokens_entrada": 1000, "tokens_cache_lectura": 1_000_000, "tokens_salida": 1000}, precios)
    assert c == pytest.approx(0.004 + 0.2 + 0.02)


def test_nota_completa_sin_instalacion(entorno):
    raiz, priv = entorno
    extraccion = {"hechos": [{"texto": "El rake bajó al 4%.", "fuente": "F1", "clase": "dato"}], "choques": []}
    m = ModeloFalso([extraccion, NOTA])
    e = nota.preparar(raiz, priv, PAQUETE["id"], None, m, descarga({"https://medio-uno.example/rake": "texto uno"}), AHORA)
    assert [p["modelo"] for p in m.pedidos] == ["claude-haiku-5-5", "claude-opus-5-5"]
    assert "F2: Medio Dos" in m.pedidos[1]["mensaje"]
    # sin revisor ni conversor: se entrega con aviso, nunca como «lista»
    assert e["estado"] == "con_errores" and any("no tiene revisor" in a for a in e["avisos"])
    paq = json.loads((priv / "paquetes" / f"{PAQUETE['id']}.json").read_text(encoding="utf-8"))
    assert paq["opciones"]["nota"]["estado"] == "con_errores"
    assert set(e["archivos"]) == {"texto", "revision"} and e["por_confirmar"] == 1
    revision = (priv / e["archivos"]["revision"]).read_text(encoding="utf-8")
    assert "## Por confirmar" in revision and "torneos" in revision
    costos = json.loads((raiz / "data" / "costos.json").read_text(encoding="utf-8"))["corridas"]
    assert [c["tipo"] for c in costos] == ["preparar_nota", "preparar_nota"]
    assert all("nota" not in c and "texto" not in c for c in costos)  # el registro público no lleva texto


def test_sin_fuentes_que_respondan_no_llama_al_modelo_barato(entorno):
    raiz, priv = entorno
    m = ModeloFalso([NOTA])
    e = nota.preparar(raiz, priv, PAQUETE["id"], None, m, descarga({}), AHORA)
    assert [p["modelo"] for p in m.pedidos] == ["claude-opus-5-5"]
    assert any("Ninguna fuente respondió" in a for a in e["avisos"])


def test_corrige_lo_que_falta_y_respeta_el_tope(entorno):
    raiz, priv = entorno
    mala = dict(NOTA, lead="")
    m = ModeloFalso([mala, NOTA])
    r = nota.generar(PAQUETE, configuracion(raiz)["instalacion"]["nota"], configuracion(raiz)["precios_usd_por_millon"],
                     None, m, descarga({}), priv / "t")
    assert r["rondas"] == 1 and not r["problemas"] and "Falta el H1 o el Lead" in m.pedidos[1]["mensaje"]
    cfg = dict(configuracion(raiz)["instalacion"]["nota"], max_costo_usd_por_nota=0.1)
    m2 = ModeloFalso([mala])
    r2 = nota.generar(PAQUETE, cfg, configuracion(raiz)["precios_usd_por_millon"], None, m2, descarga({}), priv / "t2")
    assert r2["rondas"] == 0 and r2["problemas"] and any("tope de costo" in a for a in r2["avisos"])


def test_fallida_queda_en_el_paquete(entorno):
    raiz, priv = entorno

    def roto(*a):
        return "no es json", {"tokens_entrada": 10, "tokens_salida": 1}

    e = nota.preparar(raiz, priv, PAQUETE["id"], None, roto, descarga({}), AHORA)
    assert e["estado"] == "fallida"
    paq = json.loads((priv / "paquetes" / f"{PAQUETE['id']}.json").read_text(encoding="utf-8"))
    assert paq["opciones"]["nota"]["estado"] == "fallida"


@pytest.mark.skipif(not os.environ.get("PREPARAR_DIR_SEI"), reason="sin instalación local de revisor y conversor")
def test_con_revisor_y_conversor_reales(entorno):
    raiz, priv = entorno
    m = ModeloFalso([NOTA, NOTA, NOTA])
    e = nota.preparar(raiz, priv, PAQUETE["id"], Path(os.environ["PREPARAR_DIR_SEI"]), m, descarga({}), AHORA)
    assert e["revisor"] is not None and "docx" in e["archivos"]
    assert e["estado"] == ("lista" if e["revisor"]["errores"] == 0 else "con_errores")  # lista = TOOL sin errores y .docx


def test_administrador_menu_y_flujo():
    html = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    for texto in ("config/preparar.json", "data-pedir=", "preparar.yml/dispatches", "Descargar .docx",
                  "Paquete base (sin modelo)"):
        assert texto in html, texto
    assert "Fuente de cada párrafo" not in html
    flujo = (RAIZ / ".github" / "workflows" / "preparar.yml").read_text(encoding="utf-8")
    assert "mesa.preparar.$OPCION" in flujo and "workflow_dispatch" in flujo
    assert "git add sei" not in flujo and "git add data/costos.json" in flujo  # la instalación nunca se guarda
    opciones = [o["id"] for o in configuracion(RAIZ)["opciones"] if o["estado"] == "activa"]
    assert all(f"- {o}" in flujo or f"[{o}]" in flujo for o in opciones)  # cada opción activa está en el menú del flujo

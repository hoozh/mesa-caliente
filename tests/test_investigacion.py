"""Investigación de pago para las 3 tarjetas más fuertes (20 dic): elección, fuentes hermanas, tope propio y llegada al
redactor. Sin red ni API."""

from __future__ import annotations

import json
from datetime import date

from mesa import investigacion, prueba_notas
from tests.test_notas_tarjetas import AJ as AJ_BASE, Modelo, _raiz

HOY = date(2026, 12, 21)


def _aj(**inv):
    return {"notas_tarjetas": {**AJ_BASE["notas_tarjetas"],
                               "investigacion": {"activa": True, "tarjetas": 1, "tope_usd_dia": 0.3, "busquedas": 2, **inv}}}


class Buscador:
    def __init__(self):
        self.llamadas = 0

    def __call__(self, sistema, texto, modelo, max_tokens, busquedas, lecturas, esfuerzo):
        self.llamadas += 1
        return json.dumps({"oficial": {"nombre": "Blog de la sala", "url": "https://sala.example/blog"},
                           "reacciones": [{"quien": "Jugador X", "quien_es": "profesional", "dice": "Es un cambio enorme",
                                           "cita_literal": True, "url": "https://x.example/1"}],
                           "contexto": [{"dato": "El impuesto subió", "url": "https://c.example/impuesto"}]}), \
            {"tokens_entrada": 20000, "tokens_salida": 500, "busquedas": 2, "lecturas": 1}


def test_elegir_prefiere_cobertura_tipo_y_latam():
    ts = [{"_nid": "a", "fuentes": [1], "clasificacion": "confirmado"},
          {"_nid": "b", "fuentes": [1, 2, 3], "clasificacion": "confirmado"},
          {"_nid": "c", "fuentes": [1], "clasificacion": "confirmado", "_latam": True},
          {"_nid": "d", "fuentes": [1, 2, 3, 4], "clasificacion": "rumor"}]
    assert investigacion.elegir(ts, {"a": "A", "b": "C", "c": "C", "d": "A"}, 2) == {"b", "a"}


def test_hermanas_mismo_evento_y_duplicados():
    t = {"titulo": "John Anthony gana el Super Gold Million con récord de entradas", "fuentes": [{"url": "https://cp.example"}]}
    base = [{"id": "x", "fecha": "2026-12-16", "titulo": "Récord en el Super Gold Million: John Anthony campeón",
             "fuentes": [{"nombre": "PokerNews", "url": "https://pn.example"}]},
            {"id": "y", "fecha": "2026-12-10", "duplicado_de": "2026-12-16-aaa", "fuentes": [{"nombre": "PO", "url": "https://po.example"}]},
            {"id": "z", "fecha": "2026-12-16", "titulo": "Otra cosa", "fuentes": [{"url": "https://z.example"}]}]
    urls = [f["url"] for f in investigacion.hermanas(t, "2026-12-16-aaa", base)]
    assert urls == ["https://pn.example", "https://po.example"]


def test_investigacion_llega_al_redactor_con_costo_propio(tmp_path):
    r = _raiz(tmp_path)
    t = [{"titulo": "PokerStars cambia su política", "resumen": "x", "clasificacion": "confirmado",
          "fuentes": [{"nombre": "Medio", "url": "https://m.example"}]}]
    m, b, costos = Modelo(), Buscador(), {"corridas": []}
    leidas = []
    res = prueba_notas.aplicar(r, HOY, {"id": "c1"}, t, {}, costos, _aj(), None, None, llamar=m,
                               descargar=lambda u, x: leidas.append(u) or "texto", llamar_busqueda=b)
    redactor = [msg for mod, msg in m.pedidos if "sonnet" in mod][0]
    assert "Reacciones y otras voces" in redactor and "https://x.example/1" in redactor and "El impuesto subió" in redactor
    assert "https://sala.example/blog" in leidas  # la fuente oficial entra como fuente
    inv = [c for c in costos["corridas"] if c["tipo"] == "investigacion_tarjetas"]
    assert len(inv) == 1 and abs(inv[0]["costo_usd"] - (0.02 + 20000 * 0.10 / 1e6 + 500 * 0.5 / 1e6)) < 1e-6
    assert res["investigacion_usd"] == inv[0]["costo_usd"]


def test_tope_de_investigacion_redacta_sin_investigar(tmp_path):
    r = _raiz(tmp_path)
    t = [{"titulo": "PokerStars cambia su política", "resumen": "x", "clasificacion": "confirmado",
          "fuentes": [{"nombre": "Medio", "url": "https://m.example"}]}]
    costos = {"corridas": [{"fecha": HOY.isoformat(), "tipo": "investigacion_tarjetas", "costo_usd": 0.29}]}
    m, b = Modelo(), Buscador()
    prueba_notas.aplicar(r, HOY, {"id": "c1"}, t, {}, costos, _aj(), None, None, llamar=m,
                         descargar=lambda u, x: "texto", llamar_busqueda=b)
    assert b.llamadas == 0 and t[0].get("version_notas")  # sin investigación, pero redactada


def test_configuracion_real():
    aj = json.loads((_raiz.__globals__["RAIZ"] / "config" / "ajustes.json").read_text(encoding="utf-8"))
    inv = prueba_notas.configuracion(aj)["investigacion"]
    assert inv["activa"] and inv["tarjetas"] == 3 and inv["tope_usd_dia"] == 0.3 and inv["tipo_costo"] == "investigacion_tarjetas"


def test_filtra_portadas_y_al_protagonista():
    def llamar(*a):
        return json.dumps({"oficial": None, "reacciones": [
            {"quien": "Kevin Martin", "dice": "x", "url": "https://p.example/nota"},
            {"quien": "Jeff Platt", "dice": "y", "url": "https://x.example/post/1"}],
            "contexto": [{"dato": "z", "url": "https://www.gipsyteam.com/"}]}), {"tokens_entrada": 10, "tokens_salida": 1}
    r = investigacion.investigar({"titulo": "Kevin Martin se retira"}, [], {}, {"claude-haiku-5-5": {"entrada": 0.1, "salida": 0.5}}, llamar)
    assert [x["quien"] for x in r["reacciones"]] == ["Jeff Platt"] and r["contexto"] == []


def test_respuesta_cortada_se_anota():
    def llamar(*a):
        return '{"oficial": null, "reacciones": [{"quien": "A", "dic', {"tokens_entrada": 10, "tokens_salida": 3000, "cortada": True}
    r = investigacion.investigar({"titulo": "x"}, [], {}, {"claude-haiku-5-5": {"entrada": 0.1, "salida": 0.5}}, llamar)
    assert r["uso"]["sin_json"] and r["reacciones"] == []


def test_topes_de_salida_de_tarjetas():
    aj = json.loads((_raiz.__globals__["RAIZ"] / "config" / "ajustes.json").read_text(encoding="utf-8"))["notas_tarjetas"]
    assert aj["investigacion"]["max_tokens"] >= 6000 and aj["nota"]["max_tokens_extraer"] >= 8000

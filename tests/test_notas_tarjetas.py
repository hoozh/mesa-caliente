"""Tarjetas con NOTAS fijo (20 dic): configuración sin fin, contexto de la base y Personalidades, reglas de tarjeta,
resultado repetido o viejo. Sin red ni API."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

from mesa import contexto, prueba_notas

RAIZ = Path(__file__).resolve().parent.parent
HOY = date(2026, 12, 21)
BASE = [{"id": "a", "fecha": "2026-12-18", "titulo": "Carlos Pomales cobra $155,000 en el ClubWPT Gold Super Gold Million",
         "jugadores": [{"nombre": "Carlos Pomales", "pais": "Puerto Rico"}], "torneo_normalizado": "ClubWPT Gold Super Gold Million",
         "serie": "ClubWPT Gold", "salas": [], "tipo_nota": "C", "fuentes": [{"nombre": "Poker Noticias", "url": "https://pn.example/a"}]},
        {"id": "b", "fecha": "2026-11-02", "titulo": "Martin Kabrhel y Negreanu discuten en la WSOP", "tipo_nota": "A",
         "jugadores": [{"nombre": "Martin Kabrhel"}], "serie": "WSOP", "salas": [], "fuentes": [{"nombre": "PokerNews", "url": "https://p.example/b"}]},
        {"id": "c", "fecha": "2026-12-21", "titulo": "De hoy", "jugadores": [{"nombre": "Martin Kabrhel"}], "fuentes": []}]


def _raiz(tmp_path):
    r = tmp_path / "pub"
    for d in ("config", "data/base", "data/registro"):
        (r / d).mkdir(parents=True)
    for f in ("series.json", "salas_vigiladas.json", "preparar.json", "torneos.json", "personalidades.json"):
        shutil.copy(RAIZ / "config" / f, r / "config" / f)
    (r / "data" / "base" / "noticias.json").write_text(json.dumps({"noticias": BASE}), encoding="utf-8")
    return r


def test_configuracion_fija_sin_fin():
    aj = json.loads((RAIZ / "config" / "ajustes.json").read_text(encoding="utf-8"))
    cfg = prueba_notas.configuracion(aj)
    assert cfg["activa"] and cfg["tope_usd_dia"] == 1.0 and not cfg.get("fin") and not cfg.get("barridos")
    assert cfg["nota"]["modelo_redactar"] == "claude-sonnet-5-5" and cfg["tipo_costo"] == "notas_tarjetas"
    assert prueba_notas.activa(RAIZ, aj, date(2027, 6, 1))[0] is True


def test_contexto_antecedentes_hilo_y_perfil(tmp_path):
    r = _raiz(tmp_path)
    ctx = contexto.Contexto(r)
    c = ctx.para("nuevo", HOY, ["Martin Kabrhel"], "", "", [], "A")
    assert [a["id"] if "id" in a else a["titulo"] for a in c["antecedentes"]] == ["Martin Kabrhel y Negreanu discuten en la WSOP"]
    assert c["perfiles"][0]["nombre"] == "Martin Kabrhel" and c["perfiles"][0]["resumen"]  # Personalidades con resumen
    h = ctx.para("nuevo", HOY, [], "ClubWPT Gold Super Gold Million", "", [], "C", titulo="Carlos Pomales sigue en el Super Gold Million")
    assert h["hilo"][0]["fecha"] == "2026-12-18"
    otro = ctx.para("nuevo", HOY, [], "ClubWPT Gold Super Gold Million", "", [], "C", titulo="Otro evento del festival")
    assert not otro["hilo"] and otro["antecedentes"][0]["motivo"].startswith("mismo festival")
    texto = "\n".join(contexto.lineas(c))
    assert "Antecedentes de la base propia" in texto and "Perfiles de Personalidades" in texto


def test_reglas_de_tarjeta_en_las_instrucciones():
    f = prueba_notas.FORMATO_TARJETA
    for regla in ("Tarjeta corta", "Según informó", "Nacionalidad y fecha solo si la fuente las da", "Jornada en vivo",
                  "tarjetas anteriores del mismo torneo", "Los quiero a todos", "«pausa» y no «parón»"):
        assert regla in f, regla
    assert "fecha_evento" in prueba_notas.SISTEMA_EXTRAER_DATOS


class Modelo:
    def __init__(self, fecha_evento=""):
        self.pedidos, self.fecha = [], fecha_evento

    def __call__(self, sistema, mensaje, modelo, max_tokens):
        self.pedidos.append((modelo, mensaje))
        if "haiku" in modelo:
            return json.dumps({"hechos": [{"texto": "x", "fuente": "F1"}], "choques": [], "datos": {"fecha_evento": self.fecha}}), {"tokens_entrada": 1000, "tokens_salida": 100}
        return json.dumps({"tipo_nota": "C", "h1": "T", "lead": "L", "bloques": [{"tipo": "parrafo", "texto": f"P{i}"} for i in range(3)]}), {"tokens_entrada": 1000, "tokens_salida": 100}


AJ = {"notas_tarjetas": {"activa": True, "tope_usd_dia": 1.0, "tipo_costo": "notas_tarjetas",
                         "nota": {"modelo_extraer": "claude-haiku-5-5", "modelo_redactar": "claude-sonnet-5-5", "max_rondas_revisor": 1}}}


def test_resultado_que_repite_un_torneo_no_se_redacta(tmp_path):
    r = _raiz(tmp_path)
    t = [{"titulo": "Carlos Pomales y el ClubWPT Gold Super Gold Million: récord de 11.043 registros", "resumen": "x",
          "clasificacion": "confirmado", "fuentes": [{"nombre": "Medio", "url": "https://m.example"}]}]
    nid = __import__("mesa.registro", fromlist=["id_hecho"]).id_hecho(HOY.isoformat(), "c1", t[0]["titulo"])
    hechos = {nid: {"tipo": "resultado", "torneo": "ClubWPT Gold Super Gold Million", "jugadores": [{"nombre": "Carlos Pomales"}]}}
    m = Modelo()
    res = prueba_notas.aplicar(r, HOY, {"id": "c1"}, t, hechos, {"corridas": []}, AJ, None, None, llamar=m, descargar=lambda u, x: "")
    assert m.pedidos == [] and res["saltadas"] == {"repetida": 1} and "repite el torneo" in t[0]["revisar"][0]


def test_resultado_viejo_queda_para_revisar_y_el_contexto_llega_al_redactor(tmp_path):
    r = _raiz(tmp_path)
    t = [{"titulo": "Martin Kabrhel gana un torneo", "resumen": "x", "clasificacion": "confirmado",
          "fuentes": [{"nombre": "Medio", "url": "https://m.example"}]}]
    nid = __import__("mesa.registro", fromlist=["id_hecho"]).id_hecho(HOY.isoformat(), "c1", t[0]["titulo"])
    hechos = {nid: {"tipo": "resultado", "jugadores": [{"nombre": "Martin Kabrhel"}]}}
    m = Modelo(fecha_evento="2026-12-10")
    costos = {"corridas": []}
    prueba_notas.aplicar(r, HOY, {"id": "c1"}, t, hechos, costos, AJ, None, None, llamar=m, descargar=lambda u, x: "texto")
    redactor = [msg for mod, msg in m.pedidos if "sonnet" in mod][0]
    assert "Antecedentes de la base propia" in redactor and "Perfiles de Personalidades" in redactor
    assert any("resultado viejo" in x for x in t[0]["revisar"]) and t[0]["version_notas"]["estado"] == "con_errores"
    assert {c["tipo"] for c in costos["corridas"]} == {"notas_tarjetas"}

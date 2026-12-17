"""Prueba de NOTAS en el barrido (17 dic): activación, topes, versión de NOTAS en la tarjeta, base con lo extraído,
registro en el privado y página. Sin red ni API (modelo y descarga falsos)."""

from __future__ import annotations

import json
import os
import shutil
from datetime import date
from pathlib import Path

import pytest

from mesa import pagina, prueba_notas
from mesa.catalogo_torneos import Catalogo
from mesa.registro import id_hecho

RAIZ = Path(__file__).resolve().parent.parent
HOY = date(2026, 12, 18)
AJUSTES = {"prueba_notas": {"activa": True, "inicio": "2026-12-18", "fin": "2026-12-20", "barridos": 3,
                            "tope_usd_dia": 7.0, "tope_usd_total": 21.0,
                            "nota": {"modelo_extraer": "claude-haiku-5-5", "modelo_redactar": "claude-opus-5-5", "max_rondas_revisor": 1}},
           "precios_usd_por_millon": {}}
FUENTE = "The Argentine pro Juan Pérez won the WSOP Circuit Panama Main Event in Panama City for $120,000."
EXTRA = {"hechos": [{"texto": "Juan Pérez ganó el Main Event.", "fuente": "F1", "clase": "dato"},
                    {"texto": "“Estoy feliz”.", "fuente": "F1", "clase": "cita", "autor": "Juan Pérez"}],
         "choques": [], "datos": {"pais_evento": "Panamá", "pais_evento_evidencia": "in Panama City",
                                  "jugadores": [{"nombre": "Juan Pérez", "pais": "Argentina", "evidencia": "The Argentine pro"}],
                                  "festival": "WSOPC Panamá 2026", "serie": "WSOPC", "premio": {"monto": "$120,000", "evidencia": "for $120,000"}}}
NOTA = {"tipo_nota": "C", "categoria": "WSOP CIRCUIT", "h1": "Juan Pérez ganó el Main Event del WSOP Circuit Panamá",
        "lead": "El argentino Juan Pérez ganó el Main Event y se llevó $120,000.",
        "bloques": [{"tipo": "parrafo", "texto": f"Párrafo {i}, según [Medio](https://medio.example/a)."} for i in range(4)],
        "etiquetas": ["Juan Pérez"], "por_confirmar": ["Fecha de la mesa final"]}


class Modelo:
    def __init__(self):
        self.pedidos = []

    def __call__(self, sistema, mensaje, modelo, max_tokens):
        self.pedidos.append(modelo)
        r = EXTRA if "haiku" in modelo else NOTA
        return json.dumps(r, ensure_ascii=False), {"tokens_entrada": 20000, "tokens_salida": 3000}


def _raiz(tmp_path):
    r = tmp_path / "pub"
    for d in ("config", "data/base", "data/registro"):
        (r / d).mkdir(parents=True)
    for f in ("series.json", "salas_vigiladas.json", "preparar.json", "torneos.json"):
        shutil.copy(RAIZ / "config" / f, r / "config" / f)
    return r


def _tarjetas():
    return [{"titulo": "Juan Pérez gana el WSOPC Panamá", "resumen": "Ganó el Main Event.", "cuerpo": "Se llevó $120,000.",
             "clasificacion": "confirmado", "fuentes": [{"nombre": "Medio", "url": "https://medio.example/a"}]},
            {"titulo": "Rumor de venta", "resumen": "x", "clasificacion": "rumor", "fuentes": [{"nombre": "Foro", "url": "https://f.example"}]}]


def test_activa_por_fecha_y_barridos(tmp_path):
    r = _raiz(tmp_path)
    assert prueba_notas.activa(r, AJUSTES, date(2026, 12, 17))[0] is False
    assert prueba_notas.activa(r, AJUSTES, HOY)[0] is True
    (r / "data" / "prueba_notas.json").write_text(json.dumps({"barridos": [{}, {}, {}]}))
    assert prueba_notas.activa(r, AJUSTES, HOY) == (False, "ya corrió en 3 barridos")
    assert prueba_notas.activa(r, AJUSTES, date(2026, 12, 21))[0] is False


def test_aplicar_tarjeta_base_y_registro(tmp_path):
    r, priv = _raiz(tmp_path), tmp_path / "priv"
    corrida, costos, t = {"id": "2026-12-18T12:45"}, {"corridas": []}, _tarjetas()
    m = Modelo()
    res = prueba_notas.aplicar(r, HOY, corrida, t, {}, costos, AJUSTES, priv, None, llamar=m, descargar=lambda u, x: FUENTE)
    assert m.pedidos == ["claude-haiku-5-5", "claude-opus-5-5"]  # el rumor no se redacta
    assert res["hechas"] == 1 and res["saltadas"] == {"rumor": 1}
    v = t[0]["version_notas"]
    assert v["parrafos"] == 4 and v["titulo"].startswith("Juan Pérez ganó") and t[0]["version_hoy"]["titulo"] == "Juan Pérez gana el WSOPC Panamá"
    assert v["estado"] == "con_errores"  # sin revisor en la prueba: nunca se muestra en la página
    assert all(c["tipo"] == "prueba_notas" for c in costos["corridas"]) and len(costos["corridas"]) == 2
    nid = id_hecho("2026-12-18", corrida["id"], t[0]["titulo"])
    comp = json.loads((r / "data" / "base" / "completado.json").read_text(encoding="utf-8"))["noticias"][nid]
    assert comp["pais_evento"] == "Panamá" and comp["premio"] == "$120,000" and comp["jugadores"][0]["pais"] == "Argentina"
    assert comp["serie"] == "WSOP Circuit" and comp["citas_con_autor"] == 1 and comp["origen"] == "prueba_notas"
    assert "hechos" not in json.dumps(comp.get("texto", ""))  # la base pública solo lleva conteos
    ext = json.loads((priv / "resultados" / "prueba_notas" / "extraccion" / f"{nid}.json").read_text(encoding="utf-8"))
    assert ext["hechos"][1]["autor"] == "Juan Pérez"
    filas = [json.loads(l) for l in (priv / "resultados" / "prueba_notas" / "registro.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [f["estado"] for f in filas] == ["con_errores", "saltada"] and filas[0]["campos_completados"]
    assert json.loads((r / "data" / "prueba_notas.json").read_text())["barridos"][0]["hechas"] == 1


def test_tope_del_dia(tmp_path):
    r = _raiz(tmp_path)
    costos = {"corridas": [{"fecha": HOY.isoformat(), "tipo": "prueba_notas", "costo_usd": 6.8}]}
    t = _tarjetas()[:1]
    res = prueba_notas.aplicar(r, HOY, {"id": "c"}, t, {}, costos, AJUSTES, None, None, llamar=Modelo(), descargar=lambda u, x: FUENTE)
    assert res["hechas"] == 0 and res["saltadas"] == {"tope del día": 1} and "version_notas" not in t[0]


def test_pagina_muestra_notas_solo_si_lista():
    t = {"titulo": "Hoy", "resumen": "r", "cuerpo": "c", "version_notas": {"estado": "lista", "titulo": "NOTAS", "resumen": "lead", "cuerpo": "p1\np2"}}
    assert pagina.preparar_tarjeta(t, "x", "general", "2026-12-18", {})["titulo"] == "NOTAS"
    t["version_notas"]["estado"] = "con_errores"
    assert pagina.preparar_tarjeta(t, "x", "general", "2026-12-18", {})["titulo"] == "Hoy"
    assert str(pagina.enlaces("según [PokerNews](https://p.example/a) <b>")) == 'según <a href="https://p.example/a" target="_blank" rel="noopener">PokerNews</a> &lt;b&gt;'
    assert pagina.sin_enlaces("según [PokerNews](https://p.example/a)") == "según PokerNews"


def test_torneo_normalizado():
    cat = Catalogo(RAIZ)
    assert cat.normalizar("WSOPC Panamá 2026")[0] == "WSOP Circuit Panamá"
    assert cat.normalizar("World Series of Poker Circuit Panamá")[0] == "WSOP Circuit Panamá"
    assert cat.normalizar("EPT Prague 2026")[0] == "EPT Praga"
    n, s, prop = cat.normalizar("Liga Inventada Lima 2027")
    assert n == "" and prop == "Liga Inventada Lima"


@pytest.mark.skipif(not os.environ.get("PREPARAR_DIR_SEI"), reason="sin instalación local de TOOL")
def test_con_tool_real(tmp_path):
    r = _raiz(tmp_path)
    t = _tarjetas()[:1]
    prueba_notas.aplicar(r, HOY, {"id": "c"}, t, {}, {"corridas": []}, AJUSTES, None, Path(os.environ["PREPARAR_DIR_SEI"]),
                         llamar=Modelo(), descargar=lambda u, x: FUENTE)
    assert t[0]["version_notas"]["estado"] in ("lista", "con_errores")


def test_gentilicio_regional_es_evidencia():
    from mesa import completar
    c = {"titulo": "Mark Lacoste gana", "texto": "El mendocino Mark Lacoste ganó.", "texto_fuente": ""}
    v = completar.validar(c, {"jugadores": [{"nombre": "Mark Lacoste", "pais": "Argentina", "evidencia": "mendocino"}]},
                          completar.catalogo_series(RAIZ), set())
    assert v["jugadores"] == [{"nombre": "Mark Lacoste", "pais": "Argentina"}]
    assert "mendocino" in prueba_notas.SISTEMA_EXTRAER_DATOS and "mendocino" in completar.SISTEMA

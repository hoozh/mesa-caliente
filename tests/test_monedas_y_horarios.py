"""Otras monedas con conversión a dólares y horarios en UTC-3, sin modelo (31 dic 2026)."""

import json
from datetime import date

from mesa import estilo, horarios, monedas
from mesa.recoleccion import Respuesta
from mesa.util import RAIZ

CFG = json.loads((RAIZ / "config" / "monedas.json").read_text(encoding="utf-8"))
TC = {"fecha": "2026-12-31", "fuente": "prueba", "tipos": {"EUR": 0.94, "GBP": 0.78, "BRL": 5.68, "ARS": 1629.0, "KRW": 1333.0, "CLP": 1025.0}, "config": CFG}


def m(texto):
    return monedas.paso_monedas(texto, {"tipo_cambio": TC})


def test_formato_del_estandar_de_notas():
    assert m("garantía de €1,5M")[0] == "garantía de €1,5M ($1,6M)"
    assert m("Main Event de €5,000")[0] == "Main Event de €5,000 ($5,320)"
    assert m("premio de R$ 875,000")[0] == "premio de R$ 875,000 ($154,000)"
    assert m("1,2 millones de euros")[0] == "1,2 millones de euros ($1,3 millones)"
    assert m("KRW 3,600 millones")[0] == "KRW 3,600 millones ($2,7 millones)"
    assert m("CL$100 millones")[0] == "CL$100 millones ($97,600)"
    assert m("cobró 10,000 €")[0] == "cobró 10,000 € ($10,600)"


def test_no_convierte_lo_que_no_debe():
    for texto in ("ya trae €1,5M ($1,7M)", "límites €5/€10", "pagó $1,7M (€1,5M)", "ganó 500 pesos", "premio de $5,000",
                  "ver https://x.com/€5,000", "USD 5,000 y 300 USDT"):
        assert m(texto) == (texto, [], []), texto


def test_cada_monto_una_vez_por_campo_y_queda_registrado():
    texto, cambios, _ = m("€5,000 de entrada; otra vez €5,000 y £200")
    assert texto == "€5,000 ($5,320) de entrada; otra vez €5,000 y £200 ($256)"
    assert [c["moneda"] for c in cambios] == ["EUR", "GBP"] and cambios[0]["tipo"] == 0.94 and cambios[0]["fecha_tipo"] == "2026-12-31" and cambios[0]["fuente_tipo"] == "prueba"


def test_una_segunda_pasada_no_cambia_nada():
    una = m("€220 de entrada y €165 de rake; después otra vez €220 y €165, y 300 euros")[0]
    assert m(una) == (una, [], [])


def test_pesos_argentinos_quedan_para_revisar_y_sin_tipo_vigente_no_convierte():
    texto, _, motivos = m("2,500,000 pesos argentinos")
    assert texto == "2,500,000 pesos argentinos ($1,530)" and "tipo de cambio oficial" in motivos[0]
    texto, cambios, motivos = monedas.paso_monedas("Main Event de €5,000", {"tipo_cambio": None, "monedas_config": CFG})
    assert texto == "Main Event de €5,000" and not cambios and "sin conversión a dólares" in motivos[0]


def test_tipo_de_cambio_una_consulta_por_dia_con_respaldo_y_sin_lanzar(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "monedas.json").write_text(json.dumps(CFG), encoding="utf-8")
    pedidos = []

    def frankfurter(url):
        pedidos.append(url)
        return Respuesta(200, json.dumps([{"date": "2026-12-31", "base": "USD", "quote": c, "rate": 2.0} for c in CFG["monedas"]]), url)

    hoy = date(2026, 12, 31)
    g = monedas.actualizar(tmp_path, hoy, frankfurter)
    assert g["tipos"]["EUR"] == 2.0 and "Frankfurter" in g["fuente"] and "api.frankfurter.dev" in pedidos[0]
    monedas.actualizar(tmp_path, hoy, frankfurter)
    assert len(pedidos) == 1  # una sola consulta por día

    def respaldo(url):
        if "frankfurter" in url:
            raise RuntimeError("caída")
        return Respuesta(200, json.dumps({"result": "success", "time_last_update_unix": 1798675200, "rates": {c: 3.0 for c in CFG["monedas"]}}), url)

    g = monedas.actualizar(tmp_path, date(2027, 1, 1), respaldo)
    assert g["tipos"]["EUR"] == 3.0 and "ExchangeRate-API" in g["fuente"]

    def caida(url):
        raise RuntimeError("sin red")

    assert monedas.actualizar(tmp_path, date(2027, 1, 2), caida)["tipos"]["EUR"] == 3.0  # vale el guardado
    assert monedas.vigentes(tmp_path, date(2027, 1, 5)) is not None and monedas.vigentes(tmp_path, date(2027, 1, 20)) is None


def test_tipo_de_cambio_inicial_y_config():
    g = json.loads((RAIZ / "data" / "tipo_cambio.json").read_text(encoding="utf-8"))
    assert set(CFG["monedas"]) <= set(g["tipos"]) and g["fuente"] and g["fecha"]
    assert "api.frankfurter.dev" in CFG["fuente"]["url"] and "ARS" in CFG["revisar"]


def h(texto, fecha="2026-12-09"):
    return horarios.paso_horarios(texto, {"fecha": fecha})


def test_horarios_a_utc_menos_3():
    assert h("empieza a las 20:00 GMT")[0] == "empieza a las 17:00 (UTC-3)"
    assert h("de 18:00 a 22:00 CET")[0] == "de 14:00 a 18:00 (UTC-3)"
    assert h("a las 8 p.m. ET")[0] == "a las 22:00 (UTC-3)"
    assert h("a las 8 p.m. ET", "2026-07-01")[0] == "a las 21:00 (UTC-3)"  # horario de verano
    assert h("14:30 (hora de Londres)")[0] == "11:30 (UTC-3)"
    assert h("18:00 hora de Brasilia")[0] == "18:00 (UTC-3)"


def test_cruce_de_medianoche_queda_para_revisar():
    texto, _, motivos = h("registro hasta las 02:00 CET")
    assert texto == "registro hasta las 22:00 (UTC-3)" and "día anterior" in motivos[0]


def test_horarios_que_no_se_tocan():
    for texto in ("a las 19:00 (UTC-3)", "ganó $5 PT", "100 ET", "el 2026 GMT", "https://x.com/20:00GMT", "a las 20:00"):
        assert h(texto) == (texto, [], []), texto


def test_la_tarjeta_recibe_los_tres_pasos_en_orden():
    t = {"titulo": "Main Event de €5.000 en el póker", "resumen": "Empieza a las 20:00 GMT", "cuerpo": ""}
    estilo.corregir(t, {"tipo_cambio": TC, "fecha": "2026-12-09"})
    assert t["titulo"] == "Main Event de €5,000 ($5,320) en el poker" and t["resumen"] == "Empieza a las 17:00 (UTC-3)"
    corrida = (RAIZ / "mesa" / "corrida.py").read_text(encoding="utf-8")
    assert "estilo.contexto(raiz, hoy, descargar)" in corrida
    for mod in ("monedas", "horarios"):
        assert "anthropic" not in (RAIZ / "mesa" / f"{mod}.py").read_text(encoding="utf-8")

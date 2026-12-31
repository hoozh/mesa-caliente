"""El dato faltante va a «revisar» y no al texto público (H 31 dic 2026)."""

from mesa import faltantes, pagina
from mesa.util import RAIZ


def test_la_marca_de_nacionalidad_sale_y_queda_el_motivo():
    assert faltantes.limpiar_texto("Jamie Gold [nacionalidad a confirmar] anuncia el circuito", "titulo") == (
        "Jamie Gold anuncia el circuito", ["falta la nacionalidad de Jamie Gold"])
    assert faltantes.limpiar_texto("Adrián Mateos [nacionalidad a confirmar], único hispano", "titulo")[0] == "Adrián Mateos, único hispano"


def test_moneda_y_corchetes_genericos():
    texto, motivos = faltantes.limpiar_texto("Perdió $1.241.000 (moneda a confirmar) en la mesa", "resumen")
    assert texto == "Perdió $1.241.000 en la mesa" and "moneda sin confirmar en «$1.241.000»" in motivos[0]
    texto, motivos = faltantes.limpiar_texto("El torneo [fecha a confirmar] reunió 300 entradas.", "resumen")
    assert texto == "El torneo reunió 300 entradas." and "[fecha a confirmar]" in motivos[0]
    # Si al quitar la marca la oración queda trunca, se quita la oración y se avisa.
    texto, motivos = faltantes.limpiar_texto("Ganó el torneo. El premio fue de [monto a confirmar]. Luego viajó.", "cuerpo")
    assert texto == "Ganó el torneo. Luego viajó." and "se quitó la oración" in motivos[0]
    texto, motivos = faltantes.limpiar_texto("[nacionalidad a confirmar] pierde un bote", "titulo")
    assert texto == "Pierde un bote" and any("sin sujeto" in m for m in motivos)


def test_no_toca_enlaces_ni_otros_corchetes():
    for texto in ("Ver [la nota](https://a.b/c) del [2-Day]", "Sin marcas (moneda: euros)"):
        assert faltantes.limpiar_texto(texto) == (texto, [])


def test_la_pagina_publica_sin_marcas_y_el_dato_del_dia_no_cambia():
    t = {"titulo": "José Espina [nacionalidad a confirmar] gana", "resumen": "Sin País [nacionalidad a confirmar] también.", "cuerpo": "",
         "version_notas": {"estado": "lista", "titulo": "José Espina [nacionalidad a confirmar] gana el torneo", "resumen": "Cobró $200 (moneda a confirmar).", "cuerpo": ""}}
    base = {"n1": {"jugadores": [{"nombre": "José Espina", "pais": "Venezuela"}]}}
    x = pagina.preparar_tarjeta(t, "n1", "latam", "2026-12-31", {}, base)
    # Lo que la base sabe se completa; lo que no, sale del texto y va a «revisar».
    assert x["titulo"] == "José Espina (Venezuela) gana el torneo" and x["resumen"] == "Cobró $200."
    assert x["original_titulo"] == "José Espina (Venezuela) gana" and x["original_resumen"] == "Sin País también."
    assert x["version_notas"]["resumen"] == "Cobró $200."
    assert "falta la nacionalidad de Sin País" in x["revisar"] and any("moneda sin confirmar" in m for m in x["revisar"])
    assert not any("José Espina" in m for m in x["revisar"])
    assert "[nacionalidad a confirmar]" in t["titulo"] and "(moneda a confirmar)" in t["version_notas"]["resumen"]  # el dato del día queda igual


def test_conserva_los_parrafos_y_no_toca_un_texto_sin_marcas():
    texto = "Primer párrafo con [un enlace](https://a.b/c). Otra oración.\n\nSegundo párrafo.\nTercero."
    assert faltantes.limpiar_texto(texto) == (texto, [])
    con = "Primer párrafo. Juan Pérez [nacionalidad a confirmar] ganó.\n\nSegundo párrafo con [un enlace](https://a.b/c)."
    assert faltantes.limpiar_texto(con)[0] == "Primer párrafo. Juan Pérez ganó.\n\nSegundo párrafo con [un enlace](https://a.b/c)."


def test_sin_modelo():
    assert "anthropic" not in (RAIZ / "mesa" / "faltantes.py").read_text(encoding="utf-8")

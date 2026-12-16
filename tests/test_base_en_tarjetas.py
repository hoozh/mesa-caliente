"""La tarjeta pública usa lo que la base sabe con respaldo (16 dic): país del jugador en lugar de
[nacionalidad a confirmar] y una línea de datos. Lo que la base no tiene queda marcado igual."""

from mesa import base, pagina

BASE = {"jugadores": [{"nombre": "José Espina", "pais": "España"}, {"nombre": "Sin País", "pais": ""}],
        "serie": "EPT", "pais_evento": "República Checa"}


def test_marca_reemplazada_solo_con_dato():
    x = {"titulo": "José Espina [nacionalidad a confirmar] llega a la mesa final",
         "resumen": "Sin País [nacionalidad a confirmar] también.", "cuerpo": ""}
    y = pagina.aplicar_base(dict(x), BASE)
    assert y["titulo"] == "José Espina (España) llega a la mesa final"
    assert y["resumen"] == x["resumen"]  # la base no tiene su país: sigue marcado
    assert y["datos_base"] == [("Serie", "EPT"), ("País del evento", "República Checa"), ("Jugadores", "José Espina (España)")]


def test_sin_base_no_cambia_nada():
    x = {"titulo": "Alguien [nacionalidad a confirmar] gana"}
    assert pagina.aplicar_base(dict(x), None) == x


def test_serie_propuesta_que_entro_al_catalogo():
    assert base.serie_de({"serie_propuesta": "CLSOP"}) == "CLSOP"
    assert base.serie_de({"serie_propuesta": "Serie Que No Existe"}) == ""
    assert base.serie_de({"serie": "WPT", "serie_propuesta": "x"}) == "WPT"


def test_plantilla_muestra_los_datos():
    from pathlib import Path
    t = (Path(__file__).resolve().parent.parent / "templates" / "noticia.html.j2").read_text(encoding="utf-8")
    assert "t.datos_base" in t

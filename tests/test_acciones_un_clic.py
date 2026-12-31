"""Acciones de un clic en la fila de Noticias (29 dic 2026)."""

from mesa.util import RAIZ

ADMIN = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")


def test_las_cinco_acciones_estan_en_la_fila_y_siguen_en_editar():
    for campo in ("destacada", "instagram", "video", "oculta", "revisada"):
        assert f"{campo}: [" in ADMIN
    assert 'data-rap="${campo}"' in ADMIN and "botonesRapidos(f)" in ADMIN
    # No se quita nada de «Editar»: las mismas casillas siguen ahí.
    for casilla in ('id="e-des"', 'id="e-ocu"', 'id="e-ig"', 'id="e-vid"', 'id="e-revisada"'):
        assert casilla in ADMIN


def test_se_guardan_juntas_releyendo_el_archivo_y_con_deshacer():
    bloque = ADMIN[ADMIN.index("const guardarRapidas"):ADMIN.index("const botonesRapidos")]
    assert "leerJSON('data/ediciones.json'" in bloque and "er.codigo !== 409" in bloque and "setTimeout(guardarRapidas" in bloque
    assert "motivo: 'Acción de un clic'" in bloque and "texto: 'Deshacer'" in bloque
    assert "er.codigo = 409" in ADMIN and "beforeunload" in ADMIN


def test_no_usa_el_modelo_ni_otro_flujo():
    bloque = ADMIN[ADMIN.index("const guardarRapidas"):ADMIN.index("const botonesRapidos")]
    assert "dispatches" not in bloque and "anthropic" not in bloque.lower()

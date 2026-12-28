"""Filtros, vistas y buscador de Noticias en el administrador."""


def test_noticias_tiene_los_ocho_filtros_y_busca_en_la_base():
    """Filtros combinables (28 dic 2026): fecha y siete datos; sala, jugador y país salen de la base."""
    from mesa.util import RAIZ
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    vista = admin[admin.index("// ---------------------------------------------------------------- Filtros de Noticias"):admin.index("// ---------------------------------------------------------------- Palabras clave")]
    for nombre in ("'Fecha'", "'Sección'", "'Tipo'", "'Sala'", "'Jugador'", "'País'", "'Clasificación'", "'Estado'"):
        assert nombre in vista
    assert "data/base/noticias.json" in vista and "docs/datos/tarjetas.json" in vista and "Guardar esta vista" in vista
    assert "data/ediciones.json" in vista and 'id="cab-q"' in admin


def test_editar_parte_del_texto_que_muestra_la_pagina():
    from mesa.util import RAIZ
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    assert "tj.datos.tarjetas.map(loPublicado)" in admin and "t.version_mostrada === 'notas'" in admin

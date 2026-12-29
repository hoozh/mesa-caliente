"""Panel único de la noticia en el administrador (29 dic 2026): Leer, Editar, Preparar y Versiones."""

from mesa.util import RAIZ

ADMIN = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")


def test_una_sola_ventana_con_las_cuatro_pestanas():
    assert 'id="m-panel"' in ADMIN and 'id="m-ed"' not in ADMIN and 'id="m-prep"' not in ADMIN
    for k in ("leer", "editar", "preparar", "versiones"):
        assert f"'{k}'" in ADMIN and f'id="p-{k}"' in ADMIN
    assert 'role="tablist"' in ADMIN and 'role="tabpanel"' in ADMIN and "ArrowRight" in ADMIN


def test_la_fila_abre_cada_pestana_y_el_titulo_conserva_el_enlace():
    assert "abrirPanel(a.dataset.leer, 'leer')" in ADMIN and "abrirPanel(b.dataset.prep, 'preparar')" in ADMIN and "abrirPanel(b.dataset.id, 'editar')" in ADMIN
    assert 'href="../n/${esc(f.id)}.html" target="_blank"' in ADMIN and "e.ctrlKey || e.metaKey" in ADMIN  # Ctrl o Cmd abre la página
    assert 'id="p-abrir"' in ADMIN


def test_no_se_quita_nada_de_editar_ni_de_preparar():
    for campo in ("e-tit", "e-res", "e-cue", "e-imgs", "e-secs", "e-sec-nueva", "e-eti", "e-des", "e-ocu", "e-ig", "e-vid", "e-revisada", "e-mot", "m-restaurar", "m-guardar"):
        assert campo in ADMIN, campo
    for parte in ("pq-menu", "pq-pedido", "pq-pieza", "pq-c1", "pq-c2", "pq-guardar", "pq-estado", "data-pedir", "data-bajar", "preparar.yml/dispatches"):
        assert parte in ADMIN, parte
    assert ADMIN.count("preparar.yml/dispatches") == 1  # «Preparar» sigue pidiendo solo al tocar «Pedir»


def test_abrir_o_cambiar_de_pestana_no_pide_ni_guarda():
    ini = ADMIN.index("const verPestana = p =>")
    fin = ADMIN.index("const pintarEditar = () =>")
    panel = ADMIN[ini:fin]
    assert "guardar(" not in panel and "dispatches" not in panel and "persistir(" not in panel
    assert "data-versiones" in ADMIN  # «Ver las dos» de «Tarjetas con NOTAS» sigue

"""Ventana «Crear tarjeta» del administrador (29 dic 2026)."""

from mesa.util import RAIZ, leer_json

ADMIN = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
VENTANA = ADMIN[ADMIN.index("async function ventanaCrear"):ADMIN.index("// ---------------------------------------------------------------- Candidatos del día")]


def test_usa_el_mismo_flujo_y_no_otro():
    pedir = ADMIN[ADMIN.index("const pedirTarjeta"):ADMIN.index("const crearTarjeta = ")]
    assert pedir.count("/dispatches") == 1 and "crear-tarjeta.yml/dispatches" in pedir and "inputs: { origen: k, clave, tamano: tam }" in pedir
    assert "dispatches" not in VENTANA and "pedirTarjeta(origen, elegido, tam" in VENTANA


def test_ofrece_los_dos_registros_los_tres_tamanos_y_el_avance():
    assert "data/registro/hechos.jsonl" in ADMIN and "RUTA_ARCHIVO, true" in ADMIN
    for tam in ("'small', 'S'", "'medium', 'M'", "'large', 'L'"):
        assert tam in ADMIN
    assert "crear_tarjeta" in VENTANA and "Como las tarjetas del barrido" in VENTANA  # las cifras salen de config/ajustes.json
    assert set(leer_json(RAIZ / "config" / "ajustes.json", {})["crear_tarjeta"]["tamanos"]) == {"small", "medium", "large"}
    for texto in ("Escribiendo la tarjeta", "Verla en Noticias", "No se pudo crear", "Puede cerrar esta ventana"):
        assert texto in VENTANA


def test_se_abre_desde_arriba_herramientas_y_noticias_viejas_sin_quitar_lo_anterior():
    assert ADMIN.count('data-ir="crear"') >= 2 and "ventanaCrear()" in ADMIN and "data-crear-de" in ADMIN
    # Siguen los botones S, M y L de «Consultar registros» y de «Candidatos del día».
    assert "data-crear=" in ADMIN and "crearTarjeta(k, filas[+bt.dataset.crear], bt.dataset.tam)" in ADMIN and "crearTarjeta('archivo'" in ADMIN

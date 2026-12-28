"""Pedido del 26 nov 2026 (02:18): el título abre una noticia dentro de Mesa Caliente que cierra con las fuentes;
las ediciones del administrador se aplican sin tocar el dato del día; búsquedas activas; excepción de figuras
históricas. Nombres de personas inventados."""

import json
from datetime import date

from bs4 import BeautifulSoup

from mesa import modelo, pagina, recoleccion, registro
from mesa.dias import agregar_corrida, ruta_dia
from mesa.util import leer_json

from .conftest import AHORA, RAIZ

TITULO = "Fulano Inventado cuestiona la nueva regla de tiempo del EPT Ficticio"


def _dia(raiz):
    agregar_corrida(raiz, AHORA.date(), {
        "id": "c1", "origen": "programada", "titulo": "Corrida principal", "estado": "ok", "notas": [],
        "tarjetas": [{"clasificacion": "confirmado", "fecha": "4 oct 2026", "titulo": TITULO,
                      "resumen": "Fulano Inventado criticó la regla.", "imagen": "https://medio.com/foto.jpg",
                      "fuentes": [{"nombre": "Medio Inventado", "fecha": "2026-10-04", "url": "https://medio.com/n/1"}]},
                     {"clasificacion": "confirmado", "fecha": "4 oct 2026", "titulo": "Otra noticia inventada",
                      "resumen": "Otra.", "fuentes": [{"nombre": "B", "fecha": None, "url": "https://b.com/1"}]}]})
    return registro.id_hecho(AHORA.date().isoformat(), "c1", TITULO)


def test_el_titulo_abre_la_noticia_interna_que_cierra_con_las_fuentes(raiz_temporal):
    nid = _dia(raiz_temporal)
    pagina.generar(raiz_temporal, AHORA.date(), AHORA)
    sopa = BeautifulSoup((raiz_temporal / "docs" / "historial.html").read_text(encoding="utf-8"), "html.parser")
    assert sopa.select_one("a.titulo-noticia")["href"] == f"n/{nid}.html"
    nota = BeautifulSoup((raiz_temporal / "docs" / "n" / f"{nid}.html").read_text(encoding="utf-8"), "html.parser")
    assert nota.h1.get_text() == TITULO
    assert "4 de octubre de 2026" in nota.select_one(".fecha").get_text()
    assert nota.select_one(".foto img")["src"] == "https://medio.com/foto.jpg"
    assert "Medio Inventado" in nota.select_one(".foto figcaption").get_text()
    assert [a["href"] for a in nota.select(".fuentes a")] == ["https://medio.com/n/1"]
    assert (raiz_temporal / "docs" / "noticia.css").exists()


def test_ediciones_del_administrador_se_aplican_y_guardan_el_original(raiz_temporal):
    nid = _dia(raiz_temporal)
    otra = registro.id_hecho(AHORA.date().isoformat(), "c1", "Otra noticia inventada")
    (raiz_temporal / "data" / "ediciones.json").write_text(json.dumps({"tarjetas": {
        nid: {"titulo": "Título corregido a mano", "cuerpo": "Primer párrafo.\nSegundo párrafo.", "destacada": True,
              "original": {"titulo": TITULO}, "historial": [{"motivo": "el nombre estaba mal"}]},
        otra: {"oculta": True}}}), encoding="utf-8")
    pagina.generar(raiz_temporal, AHORA.date(), AHORA)
    sopa = BeautifulSoup((raiz_temporal / "docs" / "historial.html").read_text(encoding="utf-8"), "html.parser")
    titulos = [a.get_text() for a in sopa.select("a.titulo-noticia")]
    assert titulos == ["Título corregido a mano"]  # la oculta no se muestra
    assert sopa.select_one("article.card-destacada")
    nota = BeautifulSoup((raiz_temporal / "docs" / "n" / f"{nid}.html").read_text(encoding="utf-8"), "html.parser")
    assert [p.get_text() for p in nota.select(".cuerpo p:not(.bajada)")] == ["Primer párrafo.", "Segundo párrafo."]
    assert nota.select_one(".cuerpo p.bajada").get_text() == "Fulano Inventado criticó la regla."
    assert not (raiz_temporal / "docs" / "n" / f"{otra}.html").exists()
    # El dato del día no se toca y el administrador ve el texto original, también de la oculta.
    dia = leer_json(ruta_dia(raiz_temporal, AHORA.date()))
    assert dia["corridas"][0]["tarjetas"][0]["titulo"] == TITULO
    datos = {t["id"]: t for t in leer_json(raiz_temporal / "docs" / "datos" / "tarjetas.json")["tarjetas"]}
    assert datos[nid]["titulo"] == TITULO and datos[otra]["oculta"] is True


def test_busquedas_activas_vigentes_se_vuelven_fuentes(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "busquedas.json").write_text(json.dumps({"busquedas": [
        {"consulta": "Fulano Inventado polémica", "hasta": "2026-10-10", "estado": "activa"},
        {"consulta": "vencida", "hasta": "2026-10-01", "estado": "activa"},
        {"consulta": "apagada", "hasta": "2026-10-10", "estado": "inactiva"}]}), encoding="utf-8")
    fuentes = recoleccion.fuentes_de_busquedas(tmp_path, date(2026, 10, 4))
    assert len(fuentes) == 1 and fuentes[0]["busqueda"] is True
    assert fuentes[0]["url"].startswith("https://news.google.com/rss/search?q=Fulano")


def test_figuras_historicas_y_records_merecen_tarjeta():
    historicas = ["Daniel Negreanu", "Phil Hellmuth"]
    assert modelo.resultado_excepcional({"titulo": "Phil Hellmuth gana su brazalete 18", "resumen": ""}, historicas)
    assert modelo.resultado_excepcional({"titulo": "Fulano Inventado supera a todos en la all-time money list",
                                         "resumen": ""}, historicas)
    assert not modelo.resultado_excepcional({"titulo": "Fulano Inventado gana un torneo", "resumen": ""}, historicas)


def test_administrador_y_archivos_de_configuracion():
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    for ruta in ("data/ediciones.json", "config/temas_calientes.json", "config/busquedas.json",
                 "config/personalidades.json", "hoozh/mesa-caliente-privado", "resultados/archivo.jsonl",
                 "'/contents/archivos", "'personalidades/' + id + '.md'", "data/registro/hechos.jsonl",
                 "barrido-diario.yml/dispatches"):
        assert ruta in admin
    assert 'name="robots" content="noindex' in admin
    # La clave no viaja en la dirección ni se guarda en el repositorio.
    assert "mc-admin-token" in admin and "location.hash = TOKEN" not in admin
    # La página pública no tiene botón para correr el barrido.
    assert "dispatches" not in (RAIZ / "templates" / "index.html.j2").read_text(encoding="utf-8")
    for p in leer_json(RAIZ / "config" / "personalidades.json")["personalidades"]:
        assert set(p) >= {"id", "nombre", "alias", "historica", "resumen"} and "perfil" not in p
    ids = [p["id"] for p in leer_json(RAIZ / "config" / "personalidades.json")["personalidades"]]
    assert len(ids) == len(set(ids))


def test_portada_con_menu_y_secciones_de_sitio(raiz_temporal):
    nid = _dia(raiz_temporal)
    (raiz_temporal / "config" / "sitio.json").write_text(json.dumps({
        "marca": {"nombre": "Marca Inventada", "lema": "Lema"},
        "secciones": [{"id": "reglas", "nombre": "Reglas", "menu": True, "portada": True, "visible": True,
                       "regla": {"palabras": ["regla de tiempo"]}},
                      {"id": "apagada", "nombre": "Apagada", "menu": True, "visible": False, "regla": {"seccion": ["general"]}}],
        "botones": [{"texto": "Historial por día", "enlace": "historial.html", "visible": True}]}), encoding="utf-8")
    pagina.generar(raiz_temporal, AHORA.date(), AHORA)
    sopa = BeautifulSoup((raiz_temporal / "docs" / "index.html").read_text(encoding="utf-8"), "html.parser")
    assert [b.get_text() for b in sopa.select("nav button")] == ["Portada", "Reglas"]
    assert sopa.select_one('nav a[href="historial.html"]')
    datos = json.loads(sopa.select_one("#datos").string)
    tarjeta = next(t for t in datos["tarjetas"] if t["id"] == nid)
    assert tarjeta["secs"] == ["reglas"] and tarjeta["foto"] == "https://medio.com/foto.jpg"
    assert (raiz_temporal / "docs" / "historial.html").exists() and (raiz_temporal / "docs" / "portada.css").exists()


def test_cuerpo_largo_se_verifica_parrafo_por_parrafo_e_imagenes_con_fuente():
    items = [{"fuente": "Medio A", "url": "https://a.com/1", "imagen": "https://a.com/f.jpg", "titulo": "Fulano Inventado gana",
              "primera_linea": "Fulano Inventado ganó $50,000 en el Ficticio Open.", "extracto": "", "clase": "medio"},
             {"fuente": "Medio B", "url": "https://b.com/1", "imagen": "https://a.com/f.jpg", "titulo": "", "primera_linea": "", "extracto": ""}]
    assert modelo.imagenes_de_fuentes(items) == [{"url": "https://a.com/f.jpg", "fuente": "Medio A", "enlace": "https://a.com/1"}]
    cuerpo, cambios = modelo.verificar_cuerpo("Fulano Inventado ganó $50,000 en el Ficticio Open.\n\nMengano Falso ganó $900,000 en otro lado.",
                                              "Fulano Inventado gana", items)
    assert cuerpo == "Fulano Inventado ganó $50,000 en el Ficticio Open." and cambios


def test_redaccion_pide_formato_gipsyteam_y_tarjetas_con_secciones(raiz_temporal):
    assert "3 o 4 párrafos" in modelo.SISTEMA and '"$110,938"' in modelo.SISTEMA and "2.310 inscripciones" in modelo.SISTEMA
    nid = _dia(raiz_temporal)
    (raiz_temporal / "config" / "sitio.json").write_text(json.dumps({"secciones": [
        {"id": "reglas", "nombre": "Reglas", "visible": True, "regla": {"palabras": ["regla de tiempo"]}}]}), encoding="utf-8")
    pagina.generar(raiz_temporal, AHORA.date(), AHORA)
    datos = {t["id"]: t for t in leer_json(raiz_temporal / "docs" / "datos" / "tarjetas.json")["tarjetas"]}
    assert datos[nid]["secs"] == ["reglas"]


def test_correr_el_barrido_anuncia_el_costo_real():
    """El administrador calcula el costo con data/costos.json; no lleva una cifra fija vieja (28 dic 2026)."""
    from mesa.util import RAIZ
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    vista = admin[admin.index("function costoBarrido"):admin.index("VISTAS.personalidades = async")]
    assert "US$ 0,03" not in vista and vista.count("precio") >= 3
    for tipo in ("seleccion", "redaccion", "notas_tarjetas", "investigacion_tarjetas"):
        assert f"'{tipo}'" in vista


def test_menu_y_herramientas_conservan_todas_las_direcciones():
    """Menú por grupos y vista «Herramientas» (28 dic 2026): ninguna dirección cambia ni falta."""
    import re
    from mesa.util import RAIZ
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    grupos = admin[admin.index("const GRUPOS = ["):admin.index("const TITULOS")]
    menu = re.findall(r"^      \['([a-z]+)', '", grupos, re.M)
    vistas = set(re.findall(r"VISTAS\.([a-z]+) = ", admin))
    assert set(menu) - {"historial"} == vistas - {"herramientas"} and len(menu) == len(set(menu)) == 19
    assert "const HISTORIAL = '../historial.html'" in admin
    assert 'id="b-propuesta"' in admin and 'href="../index.html"' in admin

"""Correcciones de estilo sin modelo (31 dic 2026): «poker», miles y comillas, con registro."""

import json

from mesa import estilo, revision
from mesa.util import RAIZ


def c(texto):
    return estilo.corregir_texto(texto)[0]


def test_poker_sin_tilde_salvo_titulo_de_obra():
    assert c("El póker online y el Póker en vivo") == "El poker online y el Poker en vivo"
    assert c("Publicó “Póker de ases” en 1990") == "Publicó “Póker de ases” en 1990"


def test_dinero_con_coma_de_miles_en_cualquier_moneda():
    assert c("Ganó $81.645 y €1.500.000; R$ 875.000 y CLP 500.000") == "Ganó $81,645 y €1,500,000; R$ 875,000 y CLP 500,000"
    assert c("cobró 1.500 euros y 10.000 €") == "cobró 1,500 euros y 10,000 €"
    assert c("€1.8M en garantías y $1.5 millones") == "€1,8M en garantías y $1,5 millones"
    # Lo que ya está bien o es ambiguo no se toca.
    for bien in ("$5.50 de rake", "$1,500", "$2,5M", "$0.25/$0.50", "entre $1,3 y $1,4 millones", "el año 2.026"):
        assert c(bien) == bien


def test_cantidades_con_punto_de_miles():
    assert c("54,000 fichas ante 1,250 jugadores") == "54.000 fichas ante 1.250 jugadores"
    assert c("premio de $54,000 y 3.750 fichas") == "premio de $54,000 y 3.750 fichas"


def test_comillas_curvas_y_apodo_con_simples():
    assert c('Dijo "vamos bien" y «muy bien»') == "Dijo “vamos bien” y “muy bien”"
    assert c('Alejandro "Papo MC" Lococo ganó') == "Alejandro 'Papo MC' Lococo ganó"
    texto, cambios, motivos = estilo.corregir_texto('Una "sola comilla')
    assert texto == 'Una "sola comilla' and not cambios and motivos


def test_no_toca_direcciones_web():
    t = 'Ver [la nota](https://x.com/a?b="1.500"&c=póker) y https://y.com/póker/1.500'
    assert c(t) == t


def test_corrige_la_tarjeta_y_su_version_de_notas_y_lo_registra(tmp_path):
    t = {"titulo": "El póker crece", "resumen": "Pagó $81.645", "cuerpo": "",
         "version_notas": {"titulo": "El póker crece", "resumen": 'Dijo "sí"', "cuerpo": "Pagó €5.000"}}
    r = estilo.aplicar(tmp_path, "2026-12-31", "c1", [t], cuales=("tarjeta",))
    assert t["titulo"] == "El poker crece" and t["resumen"] == "Pagó $81,645" and t["version_notas"]["titulo"] == "El póker crece"
    estilo.aplicar(tmp_path, "2026-12-31", "c1", [t], cuales=("notas",))
    assert t["version_notas"] == {"titulo": "El poker crece", "resumen": "Dijo “sí”", "cuerpo": "Pagó €5,000"}
    lineas = [json.loads(l) for l in (tmp_path / estilo.RUTA).read_text(encoding="utf-8").splitlines()]
    assert len(lineas) == 5 and {l["version"] for l in lineas} == {"tarjeta", "notas"}
    assert all({"fecha", "corrida", "titulo", "campo", "regla", "antes", "despues"} <= set(l) for l in lineas)
    assert r["tarjetas"] == 1 and "estilo corregido sin modelo en 1 tarjeta" in estilo.control(r)["motivo"]


def test_es_idempotente():
    t = "Ganó $81,645 en el poker y dijo “bien”; 54.000 fichas"
    assert estilo.corregir_texto(t) == (t, [], [])


def test_revisar_suma_y_no_pisa():
    t = {"titulo": "x", "resumen": "la fuente no precisa el monto", "revisar": ["otro control"]}
    revision.marcar([t])
    assert t["revisar"][0] == "otro control" and len(t["revisar"]) == 2


def test_va_antes_del_registro_y_no_usa_el_modelo():
    corrida = (RAIZ / "mesa" / "corrida.py").read_text(encoding="utf-8")
    assert corrida.index('cuales=("tarjeta",)') < corrida.index("reg = registrar_hechos(") < corrida.index('cuales=("notas",)')
    fuente = (RAIZ / "mesa" / "estilo.py").read_text(encoding="utf-8")
    assert "import modelo" not in fuente and "from . import modelo" not in fuente and "anthropic" not in fuente
    assert "estilo.aplicar(" in (RAIZ / "mesa" / "crear_tarjeta.py").read_text(encoding="utf-8")

"""La misma noticia en días distintos y datos que no cierran, sin modelo (31 dic 2026)."""

from datetime import date

from mesa import coherencia, repetidas
from mesa.util import RAIZ, escribir_json


def t(titulo, resumen="", cuerpo="", **mas):
    return {"titulo": titulo, "resumen": resumen, "cuerpo": cuerpo, **mas}


PREVIA = {**t("888LIVE abre su temporada 2027 en Madrid con diez torneos desde €100", "Del 9 al 17 de enero en el Casino Gran Vía."), "id": "2026-12-23-3c69f533", "dia": "2026-12-23"}


def test_el_mismo_titulo_dos_dias_despues_no_se_publica():
    nueva = t("888LIVE abre su temporada 2027 en Madrid con diez torneos desde €100", "Otra bajada.")
    siguen, controles = repetidas.filtrar([nueva], [PREVIA])
    assert siguen == [] and "repetida: ya se publicó el 2026-12-23" in controles[0]["motivo"] and "2026-12-23-3c69f533" in controles[0]["motivo"]


def test_una_cifra_nueva_no_es_repeticion():
    nueva = t("888LIVE abre su temporada 2027 en Madrid con diez torneos desde €100 y reparte €450,000")
    assert repetidas.buscar(nueva, [PREVIA]) is None


def test_el_mismo_anuncio_contado_otra_vez_queda_para_revisar():
    previa = {**t("WSOP Europe regresa a Praga en 2027 tras romper récords de asistencia", "Del 22 de marzo al 5 de abril en el Hilton, con Main Event de €5.000."), "id": "p1", "dia": "2026-12-23"}
    nueva = t("WSOP Europe 2027 regresa a Praga con Main Event de €5.000")
    siguen, controles = repetidas.filtrar([nueva], [previa])
    assert siguen == [nueva] and nueva["repite"]["id"] == "p1" and "posible repetición de la tarjeta del 2026-12-23" in nueva["revisar"][0]


def test_otro_protagonista_u_otra_etapa_son_otra_noticia():
    previa = {**t("Felipe Olivieri gana High One Day de la Gran Final del CAP en Rosario"), "id": "p", "dia": "2026-12-15"}
    assert repetidas.buscar(t("Mark Lacoste gana Super High Roller de la Gran Final del CAP en Rosario"), [previa]) is None
    previa = {**t("Gonzalo López lidera High Roller del CLSOP Poker Festival"), "id": "p", "dia": "2026-11-27"}
    assert repetidas.buscar(t("Gonzalo López gana el High Roller del CLSOP Poker Festival"), [previa]) is None


def test_publicadas_lee_los_dias_anteriores_y_no_hoy(tmp_path):
    for dia in ("2026-12-20", "2026-12-29", "2026-12-31"):
        escribir_json(tmp_path / "data" / "dias" / f"{dia}.json", {"fecha": dia, "corridas": [{"id": "c", "tarjetas": [t(f"Tarjeta del {dia}")]}]})
    previas = repetidas.publicadas(tmp_path, date(2026, 12, 31), 10)
    assert [p["dia"] for p in previas] == ["2026-12-29"] and previas[0]["id"].startswith("2026-12-29-")


def test_va_antes_del_flujo_de_notas_y_no_cambia_el_costo():
    corrida = (RAIZ / "mesa" / "corrida.py").read_text(encoding="utf-8")
    assert corrida.index("repetidas.filtrar(") < corrida.index("prueba_mod.aplicar(") < corrida.index("coherencia.marcar(")
    for mod in ("repetidas", "coherencia"):
        fuente = (RAIZ / "mesa" / f"{mod}.py").read_text(encoding="utf-8")
        assert "anthropic" not in fuente and "llamar" not in fuente


LARGO = "Primera oración del texto con datos. Segunda oración con más datos del torneo. Tercera oración que cierra la nota."


def test_monto_del_titulo_que_no_esta_en_el_texto():
    m = coherencia.motivos(t("EPT 2027 con buy-in mínimo de €5.000", "El calendario será europeo.", LARGO))
    assert m == ["el monto del título (€5.000) no aparece en la bajada ni en el texto"]
    assert coherencia.motivos(t("King's presenta €1,8M en garantías", "Son €1,8 millones en tres festivales.", LARGO)) == []


def test_monto_del_campeon_junto_al_subcampeon():
    m = coherencia.motivos(t("Medeiros gana el Main Event por R$ 875,000", "Ganó el Main Event.", LARGO + " El subcampeón Barbosa recibió R$ 875,000 tras el acuerdo."))
    assert any("aparece junto al subcampeón" in x for x in m)
    # Un buy-in en el título no es el premio.
    assert coherencia.motivos(t("Boianovsky, subcampeón del High Rollers de $10,000", "Cobró $251,985.", LARGO + " El subcampeón pagó $10,000 de entrada.")) == []


def test_dos_nombres_para_el_subcampeon():
    m = coherencia.motivos(t("Cirigliano gana el Main Event del CAP", "Venció a Cristian Gómez en el heads-up.", LARGO + " El subcampeón fue Officialdeguy."))
    assert any("dos nombres para el subcampeón" in x and "Cristian Gómez" in x and "Officialdeguy" in x for x in m)
    assert coherencia.motivos(t("Cirigliano gana el Main Event del CAP", "Venció a Cristian Oficialdeguy.", LARGO + " Oficialdeguy fue subcampeón.")) == []


def test_sin_texto_o_muy_corto_y_usa_la_version_que_se_muestra():
    assert coherencia.motivos(t("Título", "Bajada.")) == ["la tarjeta no tiene texto propio: sólo título y bajada"]
    assert coherencia.motivos(t("Título", "Bajada.", "Una sola oración de texto propio.")) == ["texto muy corto: 1 oración"]
    tarjeta = t("Título", "Bajada.", "", version_notas={"estado": "lista", "titulo": "Título", "resumen": "Bajada.", "cuerpo": LARGO})
    assert coherencia.marcar([tarjeta]) == [] and "revisar" not in tarjeta

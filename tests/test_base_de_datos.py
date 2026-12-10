"""Mesa Caliente como base de datos de SEI (pedido de Hoozh, 10 dic 2026): fichas normalizadas, tipo de nota,
cifras, duplicados, confiabilidad por fuente, archivo privado, vista de estadísticas y botón «Preparar»."""

import json
from datetime import date

from mesa import base, corrida
from mesa.util import RAIZ, leer_json

from .conftest import AHORA
from .test_corrida_y_pagina import llamador_ok

HOY = date(2026, 12, 10)


def _h(n, dia, titulo, tipo="resultado", fuentes=(("PokerNews", "https://pn.com/a"),), **k):
    return {"fecha": dia, "id": f"{dia}-{n}", "titulo": titulo, "tipo": tipo, "clasificacion": k.get("clasificacion", "confirmado"),
            "seccion": k.get("seccion", "general"), "salas": k.get("salas", []), "jugadores": [{"nombre": j, "pais": p} for j, p in k.get("jugadores", [])],
            "torneo": k.get("torneo", ""), "pais_evento": k.get("pais", ""), "temas_calientes": [],
            "fuentes": [{"nombre": a, "url": b, "clase": "medio"} for a, b in fuentes]}


def _raiz(tmp_path, hechos, tarjetas=(), ediciones=None, fuentes=()):
    for d in ("config", "data/registro", "docs/datos"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    (tmp_path / "data/registro/hechos.jsonl").write_text("\n".join(json.dumps(h) for h in hechos) + "\n", encoding="utf-8")
    (tmp_path / "docs/datos/tarjetas.json").write_text(json.dumps({"tarjetas": list(tarjetas)}), encoding="utf-8")
    (tmp_path / "data/ediciones.json").write_text(json.dumps({"tarjetas": ediciones or {}}), encoding="utf-8")
    (tmp_path / "config/fuentes.json").write_text(json.dumps({"fuentes": list(fuentes)}), encoding="utf-8")
    (tmp_path / "config/salas_vigiladas.json").write_text(json.dumps({"salas": [{"nombre": "GGPoker", "alias": ["GG Poker"]}]}), encoding="utf-8")
    (tmp_path / "config/personalidades.json").write_text(json.dumps({"personalidades": [{"id": "daniel-negreanu", "nombre": "Daniel Negreanu", "alias": ["Kid Poker"]}]}), encoding="utf-8")
    return tmp_path


def test_tipo_de_nota_segun_el_estandar_de_notas():
    casos = [({"tipo": "resultado", "titulo": "Fulano gana el Main Event", "jugadores": [{}]}, "C"),
             ({"tipo": "resultado", "titulo": "BSOP Millions cierra con todos los campeones", "jugadores": []}, "D"),
             ({"tipo": "anuncio_evento", "titulo": "WSOP confirma fechas"}, "B"), ({"tipo": "industria_polemica", "titulo": "Polémica"}, "A"),
             ({"tipo": "software", "titulo": "GTO Wizard lanza"}, "A"), ({"tipo": "obituario", "titulo": "Falleció"}, "E"),
             ({"tipo": "otro", "titulo": "Entrevista con Negreanu"}, "F"), ({"tipo": "otro", "titulo": "Análisis de la mano de Ivey"}, "H"),
             ({"tipo": "otro", "titulo": "Novedades", "salas": ["GGPoker", "PokerStars"]}, "I"), ({"tipo": "otro", "titulo": "El tuit viral de Hellmuth"}, "G")]
    for hecho, letra in casos:
        assert base.tipo_nota(hecho)[0] == letra, hecho
    assert "revisar" in base.tipo_nota({"tipo": "otro", "titulo": "Algo"})[1]  # lo que no sale del registro se marca
    assert "revisar" not in base.tipo_nota({"tipo": "anuncio_evento", "titulo": "x"})[1]


def test_cifras_con_valor_moneda_y_unidad():
    c = {x["texto"]: x for x in base.cifras("Ganó US$ 1.516.801 y €4,000 entre 2.310 inscripciones; el pozo fue de $1,4 millones y R$ 500.")}
    assert c["$1,516,801"]["valor"] == 1516801 and c["$1,516,801"]["moneda"] == "$"
    assert c["€4,000"]["valor"] == 4000 and c["$1,4 millones"]["valor"] == 1400000 and c["R$ 500"]["moneda"] == "R$"
    assert c["2.310 inscripciones"] == {"texto": "2.310 inscripciones", "valor": 2310, "unidad": "inscripciones"}
    assert base.cifras("Sin números aquí, en 2026.") == []


def test_ficha_normalizada_con_correccion_de_hoozh_y_faltantes(tmp_path):
    h = _h(1, "2026-12-08", "Kid Poker gana", jugadores=[("Kid Poker", "Canadá")], fuentes=(("PokerNews", "https://www.pokernews.com/a"), ("CardPlayer", "https://cardplayer.com/b")))
    raiz = _raiz(tmp_path, [h], tarjetas=[{"id": h["id"], "titulo": "Kid Poker gana", "resumen": "Cobró US$ 50.000 en GG Poker.", "cuerpo": "", "secs": ["mundial"]}],
                 ediciones={h["id"]: {"titulo": "Daniel Negreanu gana en GGPoker", "historial": [{}]}},
                 fuentes=[{"nombre": "PokerNews", "clase": "medio", "estado": "activa", "ultimo_ok": "2026-12-09"}])
    n = base.calcular(raiz, HOY)["noticias"][0]
    assert n["titulo"] == "Daniel Negreanu gana en GGPoker" and n["corregida"]  # manda la corrección
    assert n["semana"] == "2026-W50" and n["tipo_nota"] == "C" and n["salas"] == ["GGPoker"] and n["paises"] == ["Canadá"]
    assert n["jugadores"][0]["personalidad"] == "daniel-negreanu"  # por alias
    assert n["cifras"][0] == {"texto": "$50,000", "valor": 50000.0, "moneda": "$", "campo": "resumen"}
    assert [f["dominio"] for f in n["fuentes"]] == ["pokernews.com", "cardplayer.com"] and n["fuentes"][1]["estado"] == "sin lista"
    assert {"texto de la noticia", "torneo o serie", "país del evento"} <= set(n["faltan"]) and not n["completa"]


def test_duplicados_se_marcan_y_no_se_borran(tmp_path):
    hechos = [_h(1, "2026-12-01", "Brandon Wilson gana el Super High Roller Bowl XI", fuentes=(("A", "https://a.com/1"),)),
              _h(2, "2026-12-02", "Brandon Wilson gana el Super High Roller Bowl XI", fuentes=(("B", "https://b.com/9"),)),
              _h(3, "2026-12-03", "CoinPoker cierra su serie", fuentes=(("A", "https://a.com/1"),)),
              _h(4, "2026-12-03", "Tobias Schwecht gana el GGMillion$ Pot-Limit Omaha tras heads-up", fuentes=(("C", "https://c.com/2"),)),
              _h(5, "2026-12-04", "Tobias Schwecht gana el GGMillion$ Pot-Limit Omaha tras largo heads-up", fuentes=(("D", "https://d.com/3"),)),
              _h(6, "2026-12-04", "Otra noticia distinta sobre Phil Ivey", fuentes=(("D", "https://d.com/4"),))]
    r = base.calcular(_raiz(tmp_path, hechos), HOY)
    d = {n["id"][-1]: (n.get("duplicado_de", "")[-1:], n.get("duplicado_motivo")) for n in r["noticias"]}
    assert d["2"] == ("1", "mismo titular") and d["3"] == ("1", "mismo artículo de origen") and d["5"] == ("4", "titulares casi iguales")
    assert d["1"] == d["4"] == d["6"] == ("", None)
    assert len(r["noticias"]) == 6 and r["auditoria"]["duplicadas"] == 3
    assert len((tmp_path / "data/registro/hechos.jsonl").read_text(encoding="utf-8").splitlines()) == 6  # el registro no se toca


def test_una_portada_usada_como_fuente_no_cuenta_como_duplicado(tmp_path):
    hechos = [_h(i, "2026-12-0%d" % i, ("Negreanu critica reglas", "Ivey vuelve al circuito", "Hellmuth vende acciones", "Polk responde en redes", "Dwan reaparece en Macao")[i - 1], fuentes=(("Poker.org", "https://www.poker.org/instant-news/"),)) for i in range(1, 6)]
    r = base.calcular(_raiz(tmp_path, hechos), HOY)
    assert r["auditoria"]["duplicadas"] == 0 and r["auditoria"]["fuente_es_portada"] == 5


def test_confiabilidad_por_fuente_y_fuentes_caidas(tmp_path):
    hechos = [_h(i, "2026-12-01", f"Titular único {i} alfa{i} beta{i}", tipo="industria_polemica", fuentes=(("Oficial", f"https://o.com/{i}"),)) for i in range(5)]
    hechos += [_h(10 + i, "2026-12-02", f"Rumor aparte {i} gamma{i} delta{i}", tipo="industria_polemica", clasificacion="rumor", fuentes=(("Foro", f"https://f.com/{i}"),)) for i in range(5)]
    hechos += [_h(20 + i, "2026-12-03", f"Medio cuenta {i} epsilon{i} zeta{i}", tipo="industria_polemica", fuentes=(("Medio", f"https://m.com/{i}"), ("Otro", f"https://x.com/{i}"))) for i in range(10)]
    cfg = [{"nombre": "Oficial", "clase": "oficial", "estado": "activa", "ultimo_ok": "2026-12-09"}, {"nombre": "Foro", "clase": "comunidad", "estado": "en_pausa", "fallos_consecutivos": 5, "ultimo_ok": "2026-11-17"},
           {"nombre": "Medio", "clase": "medio", "estado": "activa", "ultimo_ok": "2026-12-09"}, {"nombre": "Muda", "clase": "medio", "estado": "activa", "ultimo_ok": "2026-12-09"}]
    r = base.calcular(_raiz(tmp_path, hechos, fuentes=cfg), HOY)
    f = {x["nombre"]: x for x in r["fuentes"]}
    assert f["Oficial"]["confiabilidad"] == "alta" and f["Foro"]["confiabilidad"] == "baja" and f["Medio"]["confiabilidad"] == "alta" and f["Muda"]["confiabilidad"] == "sin datos"
    assert f["Medio"]["pct_corroboradas"] == 100 and f["Foro"]["pct_en_discusion"] == 100 and f["Foro"]["dias_sin_responder"] == 23
    assert [x["nombre"] for x in r["auditoria"]["fuentes_caidas"]] == ["Foro"] and r["auditoria"]["fuentes_fuera_de_la_lista"] == ["Otro"]


def test_archivo_privado_una_ficha_por_nota_y_nada_al_repositorio_publico(tmp_path):
    raiz = _raiz(tmp_path, [_h(1, "2026-12-01", "Publicada", fuentes=(("A", "https://a.com/pub"),))])
    archivo = tmp_path / "privado" / "resultados" / "archivo.jsonl"
    archivo.parent.mkdir(parents=True)
    lineas = [{"fecha": "2026-12-05", "origen": "seleccion", "titulo": "Grupo mezclado", "fuentes": [
                  {"nombre": "A", "url": "https://a.com/1", "titular": "TITULAR-PRIVADO Daniel Negreanu cobra $10,000 en GG Poker"},
                  {"nombre": "B", "url": "https://b.com/2", "titular": "Otra nota sin relación"}, {"nombre": "A", "url": "https://a.com/pub", "titular": "Publicada"}]},
              {"fecha": "2026-12-06", "origen": "seleccion", "titulo": "Repetida", "fuentes": [{"nombre": "A", "url": "https://a.com/1", "titular": "TITULAR-PRIVADO repetido"}]}]
    archivo.write_text("\n".join(json.dumps(x) for x in lineas) + "\n", encoding="utf-8")
    base.generar(raiz, HOY, archivo)
    priv = leer_json(archivo.parent / "base_archivo.json")
    assert priv["resumen"] == {"lineas": 2, "notas": 3, "repetidas": 1, "sin_titular": 0, "ya_publicadas": 1}
    n = priv["notas"][0]
    assert n["personalidades"] == ["daniel-negreanu"] and n["salas"] == ["GGPoker"] and n["cifras"][0]["valor"] == 10000
    for archivo_publico in (raiz / "data" / "base").iterdir():
        assert "TITULAR-PRIVADO" not in archivo_publico.read_text(encoding="utf-8")
    assert leer_json(raiz / "data/base/auditoria.json")["archivo_privado"]["notas"] == 3  # solo conteos


def test_el_archivo_de_resultados_no_guarda_enlaces_repetidos(tmp_path, monkeypatch):
    privado = tmp_path / "privado"
    privado.mkdir()
    monkeypatch.setenv("MESA_DIR_PRIVADO", str(privado))
    nota = lambda u: {"fuente": "A", "url": u, "titulo": "T " + u}  # noqa: E731
    assert corrida.archivar_resultados(tmp_path, HOY, "c1", [{"notas": [nota("https://a.com/1"), nota("https://a.com/2")]}]) == 1
    assert corrida.archivar_resultados(tmp_path, HOY, "c2", [{"notas": [nota("https://a.com/1")]}, {"notas": [nota("https://a.com/2"), nota("https://a.com/3")]},
                                                             {"titulo": "Ya escrita", "fuentes": [{"nombre": "A", "url": "https://a.com/3"}]}]) == 1
    lineas = [json.loads(x) for x in (privado / "resultados" / "archivo.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [[f["url"][-1] for f in x["fuentes"]] for x in lineas] == [["1", "2"], ["3"]]


def test_el_barrido_genera_la_base_sin_costo(raiz_temporal, descarga_ejemplo):
    c = corrida.ejecutar(raiz_temporal, AHORA, "manual", descarga_ejemplo, llamador_ok)
    assert c["estado"] == "ok"
    noticias = leer_json(raiz_temporal / "data" / "base" / "noticias.json")["noticias"]
    assert noticias and {"tipo_nota", "semana", "cifras", "fuentes", "faltan", "completa"} <= set(noticias[0])
    assert (raiz_temporal / "data" / "base" / "fuentes.json").exists() and (raiz_temporal / "data" / "base" / "auditoria.json").exists()
    tipos = {x.get("tipo") for x in leer_json(raiz_temporal / "data" / "costos.json")["corridas"]}
    assert tipos <= {"seleccion", "redaccion"}  # la base no agrega llamadas al modelo


def test_administrador_estadisticas_y_preparar():
    html = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    for texto in ('data-v="estadisticas"', "VISTAS.estadisticas", "data/base/noticias.json", "data/base/fuentes.json", "Confiabilidad por fuente",
                  "data-prep=", "armarPaquete", "pedido_notas", "pieza.json para MULTI", "paquetes/", "estándar de notas §1.6 y §1.7"):
        assert texto in html, texto
    for dim in ("sala:", "jugador:", "pais:", "fuente:", "tipo_nota:", "semana:"):
        assert dim in html, dim
    flujo = (RAIZ / ".github" / "workflows" / "aplicar-ediciones.yml").read_text(encoding="utf-8")
    assert "python -m mesa.base" in flujo and "data/base" in flujo


def test_la_base_se_genera_despues_de_la_pagina(raiz_temporal, descarga_ejemplo, monkeypatch):
    # Hallado en el barrido de prueba del 10 dic: la base corría antes que la página y no veía los textos del día.
    visto = {}
    real = base.generar

    def espia(raiz, hoy, archivo=None):
        visto["tarjetas"] = [t["id"] for t in (leer_json(raiz / "docs" / "datos" / "tarjetas.json", {}) or {}).get("tarjetas", [])]
        return real(raiz, hoy, archivo)
    monkeypatch.setattr(base, "generar", espia)
    c = corrida.ejecutar(raiz_temporal, AHORA, "manual", descarga_ejemplo, llamador_ok)
    assert c["tarjetas"] and visto["tarjetas"]  # al generar la base, las tarjetas del día ya están escritas

"""Resumen de perfil con Claude Haiku en Actions (sin Gemini) y formato de dólares (pedido de Hoozh, 4 dic 2026)."""

import json
from datetime import datetime, timezone

import yaml

from mesa import corrida, dolares, perfil
from mesa.util import RAIZ, leer_json

from .conftest import AHORA
from .test_corrida_y_pagina import llamador_ok

AHORA_P = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------- dólares

def test_formato_de_dolares_segun_reglas_comunes():
    casos = {"Gana US$ 1.516.801": "Gana $1,516,801", "US$5.50 de buy-in": "$5.50 de buy-in",
             "premio de USD 1,4 millones": "premio de $1,4 millones", "US$ 1.4M": "$1,4M", "USD 54.5k": "$54,5k",
             "10.000 USD garantizados": "$10,000 garantizados", "US$ 250.000 y US$ 3,000": "$250,000 y $3,000",
             "US$ 1.2 mil millones": "$1,2 mil millones", "US$ 300": "$300"}
    for antes, despues in casos.items():
        assert dolares.normalizar(antes) == despues, antes


def test_otras_monedas_y_el_signo_ya_escrito_no_se_tocan():
    for t in ("R$ 500 y €1.000", "ya está $1,000", "MXN 20.000", "£2,5 millones", "ARS 1.000.000"):
        assert dolares.normalizar(t) == t


def test_cada_correccion_queda_en_el_registro(tmp_path):
    tarjetas = [{"titulo": "Fulano gana US$ 1.516.801", "resumen": "Premio de USD 50.000.", "cuerpo": "Sin cambios: €200."},
                {"titulo": "Nada que corregir", "resumen": "$3,000", "cuerpo": ""}]
    assert dolares.corregir_y_anotar(tmp_path, "2026-12-04", "c1", tarjetas) == 1
    assert tarjetas[0]["titulo"] == "Fulano gana $1,516,801" and tarjetas[0]["resumen"] == "Premio de $50,000."
    lineas = [json.loads(l) for l in (tmp_path / dolares.RUTA).read_text(encoding="utf-8").splitlines()]
    assert [l["campo"] for l in lineas] == ["titulo", "resumen"]
    assert lineas[0]["antes"] == "Fulano gana US$ 1.516.801" and lineas[0]["despues"] == "Fulano gana $1,516,801"


def test_el_barrido_corrige_los_dolares(raiz_temporal, descarga_ejemplo, monkeypatch):
    # El monto se inyecta después de los controles de cifras (que quitan montos ausentes de la fuente) y justo
    # antes del control de dólares: así se prueba que el barrido lo llama y anota la corrección.
    real = dolares.corregir_y_anotar

    def con_monto(raiz, fecha, corrida_id, tarjetas):
        tarjetas[0]["resumen"] += " Cobró US$ 1.516.801."
        return real(raiz, fecha, corrida_id, tarjetas)
    monkeypatch.setattr(dolares, "corregir_y_anotar", con_monto)
    c = corrida.ejecutar(raiz_temporal, AHORA, "manual", descarga_ejemplo, llamador_ok)
    assert c["estado"] == "ok"
    textos = [t.get(campo) or "" for t in c["tarjetas"] + c["escena_latam"]["tarjetas"] for campo in dolares.CAMPOS]
    assert any("$1,516,801" in x for x in textos) and not any("US$" in x for x in textos)
    linea = json.loads((raiz_temporal / dolares.RUTA).read_text(encoding="utf-8").splitlines()[0])
    assert "US$ 1.516.801" in linea["antes"] and "$1,516,801" in linea["despues"]
    assert any("formato de dólares" in x.get("motivo", "") for x in c["controles"])


# ---------------------------------------------------------------- resumen de perfil

def _raiz_perfil(tmp_path, con_privado=True):
    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "registro").mkdir(parents=True)
    (tmp_path / "docs" / "datos").mkdir(parents=True)
    (tmp_path / "config" / "personalidades.json").write_text(json.dumps({"personalidades": [
        {"id": "vladimir-minko", "nombre": "Vladimir Minko", "alias": ["Minko"], "historica": False, "resumen": ""}]}), encoding="utf-8")
    (tmp_path / "config" / "ajustes.json").write_text(json.dumps({"modelo": "claude-haiku-4-5",
        "precios_usd_por_millon": {"claude-haiku-4-5": {"entrada": 1.0, "salida": 5.0}}}), encoding="utf-8")
    hechos = [{"fecha": "2026-11-20", "id": "h1", "titulo": "Vladimir Minko gana el GGMillion$ por $1,200,000", "jugadores": [{"nombre": "Vladimir Minko"}]},
              {"fecha": "2026-11-21", "id": "h2", "titulo": "Otra noticia sin relación", "jugadores": []}]
    (tmp_path / "data" / "registro" / "hechos.jsonl").write_text("\n".join(json.dumps(h) for h in hechos) + "\n", encoding="utf-8")
    (tmp_path / "docs" / "datos" / "tarjetas.json").write_text(json.dumps({"tarjetas": [{"id": "h1", "bajada": "Minko se impuso en la mesa final.", "cuerpo": ""}]}), encoding="utf-8")
    privado = None
    if con_privado:
        privado = tmp_path / "privado"
        (privado / "resultados").mkdir(parents=True)
        (privado / "resultados" / "archivo.jsonl").write_text(json.dumps({"fecha": "2026-11-25", "titulo": "Minko cobra en el Triton Cyprus"}) + "\n", encoding="utf-8")
    return tmp_path, privado


def _llamador(respuesta, llamadas):
    def llamar(sistema, mensaje, modelo_id, max_tokens):
        llamadas.append({"sistema": sistema, "mensaje": mensaje, "modelo": modelo_id})
        return json.dumps(respuesta), {"tokens_entrada": 1000, "tokens_salida": 100}
    return llamar


def test_resumen_con_lo_que_mesa_caliente_ya_tiene(tmp_path):
    raiz, privado = _raiz_perfil(tmp_path)
    llamadas = []
    r = perfil.sugerir(raiz, privado, "vladimir-minko", llamar=_llamador(
        {"suficiente": True, "resumen": "Vladimir Minko ganó el GGMillion$ por US$ 1.200.000. También cobró en el Triton Cyprus."}, llamadas), ahora=AHORA_P)
    assert r["suficiente"] and r["resumen"].startswith("Vladimir Minko ganó el GGMillion$ por $1,200,000")
    assert r["menciones"] == 2 and r["fuentes"] == ["archivo privado", "registro"] and not r["avisos"]
    m = llamadas[0]["mensaje"]
    assert "GGMillion$" in m and "Triton Cyprus" in m and "Otra noticia" not in m and "mesa final" in m
    assert "sin búsqueda" not in llamadas[0]["sistema"] and "No tiene otra información" in llamadas[0]["sistema"]
    assert llamadas[0]["modelo"].startswith("claude-haiku")
    assert r["costo_usd"] == 0.0015


def test_sin_menciones_no_llama_al_modelo_y_lo_dice(tmp_path):
    raiz, privado = _raiz_perfil(tmp_path)
    llamadas = []
    r = perfil.sugerir(raiz, privado, "nuevo", nombre="Persona Desconocida", llamar=_llamador({}, llamadas), ahora=AHORA_P)
    assert not llamadas and not r["suficiente"] and "no hay datos" in r["motivo"]


def test_si_el_modelo_dice_que_no_alcanza_no_se_inventa_nada(tmp_path):
    raiz, privado = _raiz_perfil(tmp_path)
    r = perfil.sugerir(raiz, privado, "vladimir-minko", llamar=_llamador({"suficiente": False, "motivo": "Solo hay dos resultados."}, []), ahora=AHORA_P)
    assert not r["suficiente"] and r["resumen"] == "" and r["motivo"] == "Solo hay dos resultados."


def test_avisa_cifras_que_no_estan_en_los_datos(tmp_path):
    raiz, privado = _raiz_perfil(tmp_path)
    r = perfil.sugerir(raiz, privado, "vladimir-minko", llamar=_llamador({"suficiente": True, "resumen": "Minko ganó $9,999,999 en 2019."}, []), ahora=AHORA_P)
    assert r["suficiente"] and r["avisos"] and "9999999" in r["avisos"][0] and "2019" in r["avisos"][0]


def test_la_sugerencia_va_al_privado_y_el_costo_como_perfil(tmp_path):
    raiz, privado = _raiz_perfil(tmp_path)
    r = perfil.sugerir(raiz, privado, "vladimir-minko", llamar=_llamador({"suficiente": True, "resumen": "Vladimir Minko ganó el GGMillion$."}, []), ahora=AHORA_P)
    destino = perfil.guardar(raiz, privado, r, pedido="abc")
    assert destino == privado / "personalidades" / "sugerencias" / "vladimir-minko.json"
    assert leer_json(destino)["pedido"] == "abc"
    assert not (raiz / "data" / "perfiles_sugeridos").exists()  # nada del archivo privado en el repositorio público
    costo = leer_json(raiz / "data" / "costos.json")["corridas"][-1]
    assert costo["tipo"] == "perfil" and costo["costo_usd"] == 0.0015
    assert corrida.gasto_de_barridos(leer_json(raiz / "data" / "costos.json"), AHORA_P.date()) == 0  # fuera del tope del barrido


def test_sin_privado_usa_solo_datos_publicos(tmp_path):
    raiz, _ = _raiz_perfil(tmp_path, con_privado=False)
    llamadas = []
    r = perfil.sugerir(raiz, None, "vladimir-minko", llamar=_llamador({"suficiente": True, "resumen": "Vladimir Minko ganó."}, llamadas), ahora=AHORA_P)
    assert "Triton" not in llamadas[0]["mensaje"] and r["fuentes"] == ["registro"]
    assert perfil.guardar(raiz, None, r).parent == raiz / "data" / "perfiles_sugeridos"


def test_flujo_y_administrador_sin_claves_de_modelo_en_el_navegador():
    flujo = yaml.safe_load((RAIZ / ".github" / "workflows" / "perfil.yml").read_text(encoding="utf-8"))
    entradas = flujo[True]["workflow_dispatch"]["inputs"] if True in flujo else flujo["on"]["workflow_dispatch"]["inputs"]
    assert "id" in entradas
    paso = next(p for p in flujo["jobs"]["perfil"]["steps"] if p.get("name") == "Sugerir el resumen")
    assert "secrets.ANTHROPIC_API_KEY" in paso["env"]["ANTHROPIC_API_KEY"] and "mesa.perfil" in paso["run"]
    html = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    assert "perfil.yml/dispatches" in html and "Sugerir resumen" in html and 'id="p-sug"' in html
    for prohibido in ("gemini", "generativelanguage", "x-goog-api-key", "anthropic.com", "sk-ant"):
        assert prohibido not in html.lower(), prohibido

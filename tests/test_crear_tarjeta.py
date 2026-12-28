"""«Crear tarjeta» desde «Consultar registros»: datos y fuentes del registro, una llamada, oculta, costo registrado."""

import hashlib
import json

from mesa import crear_tarjeta, registro
from mesa.util import leer_json

from .conftest import AHORA, DescargaFalsa

ARCHIVO = {"fecha": "2026-11-25", "corrida": "c1", "origen": "seleccion", "titulo": "Fulano Inventado gana el Ficticio Open",
           "fuentes": [{"nombre": "Medio Inventado", "url": "https://medio.com/n/1", "fecha": "2026-11-25",
                        "titular": "Fulano Inventado wins the Ficticio Open", "primera_linea": "Fulano Inventado won $50,000 from 370 entries."}]}
HTML = "<html><head><meta property='og:image' content='https://medio.com/f.jpg'></head><body><article><p>" + \
       "Fulano Inventado won $50,000 at the Ficticio Open in Lima after beating 370 entries. " * 3 + "</p></article></body></html>"


def _privado(tmp_path):
    p = tmp_path.parent / (tmp_path.name + "-priv")
    (p / "resultados").mkdir(parents=True, exist_ok=True)
    (p / "resultados" / "archivo.jsonl").write_text(json.dumps(ARCHIVO) + "\n", encoding="utf-8")
    return p


def _llamar(capturado, respuesta):
    def llamar(sistema, mensaje, modelo, max_tokens):
        capturado.append({"sistema": sistema, "mensaje": mensaje})
        return json.dumps(respuesta), {"tokens_entrada": 1000, "tokens_salida": 200}
    return llamar


def test_clave_del_archivo_igual_que_en_el_administrador():
    esperado = hashlib.sha1("2026-11-25|Fulano Inventado gana el Ficticio Open".encode()).hexdigest()[:12]
    assert crear_tarjeta.clave_archivo(ARCHIVO) == esperado


def test_large_desde_el_archivo_queda_oculta_con_fuentes_y_costo(raiz_temporal, tmp_path):
    llamadas = []
    resp = {"titulo": "Fulano Inventado gana el Ficticio Open", "resumen": "Fulano Inventado ganó $50,000 en Lima ante 370 entradas.",
            "cuerpo": "Fulano Inventado ganó el Ficticio Open en Lima.\n\nSuperó a un field de 370 entradas.\n\nAntes había ganado $900,000 en Madrid."}
    r = crear_tarjeta.crear(raiz_temporal, _privado(tmp_path), "archivo", crear_tarjeta.clave_archivo(ARCHIVO), "large",
                            _llamar(llamadas, resp), DescargaFalsa({"https://medio.com/n/1": (200, HTML)}), AHORA)
    assert len(llamadas) == 1 and "370 entries" in llamadas[0]["mensaje"]
    dia = leer_json(raiz_temporal / "data" / "dias" / f"{AHORA.date().isoformat()}.json")
    t = dia["corridas"][-1]["tarjetas"][0]
    assert t["fuentes"] == [{"nombre": "Medio Inventado", "fecha": "2026-11-25", "url": "https://medio.com/n/1"}]
    parrafos = t["cuerpo"].split("\n\n")
    assert len(parrafos) == 2 and "900,000" not in t["cuerpo"] and "Lima" in t["cuerpo"]  # dato inventado: quitado
    assert t["imagen"] == "https://medio.com/f.jpg" and "tarjeta creada desde el registro" in t["revisar"]
    ed = leer_json(raiz_temporal / "data" / "ediciones.json")["tarjetas"][r["nid"]]
    assert ed["oculta"] is True
    costo = leer_json(raiz_temporal / "data" / "costos.json")["corridas"][-1]
    assert costo["tipo"] == "tarjeta_registro" and costo["tamano"] == "large" and costo["costo_usd"] > 0


def test_small_sin_cuerpo_y_titulo_inventado_vuelve_al_del_registro(raiz_temporal, tmp_path):
    resp = {"titulo": "Mengano Falso gana $900,000 en Madrid", "resumen": "Mengano Falso ganó $900,000.", "cuerpo": "Algo."}
    r = crear_tarjeta.crear(raiz_temporal, _privado(tmp_path), "archivo", crear_tarjeta.clave_archivo(ARCHIVO), "small",
                            _llamar([], resp), DescargaFalsa({}), AHORA)
    t = leer_json(raiz_temporal / "data" / "dias" / f"{AHORA.date().isoformat()}.json")["corridas"][-1]["tarjetas"][0]
    assert t["titulo"] == ARCHIVO["titulo"] and "cuerpo" not in t and r["avisos"]


def test_desde_un_hecho_usa_el_texto_publicado(raiz_temporal, tmp_path):
    from mesa.dias import agregar_corrida
    agregar_corrida(raiz_temporal, AHORA.date(), {"id": "c9", "origen": "manual", "estado": "ok", "notas": [],
        "tarjetas": [{"clasificacion": "confirmado", "titulo": "Stake se suma a WSOP Paradise", "resumen": "WSOP anunció a Stake como socio.",
                      "cuerpo": "Stake transmitirá el Super Main Event en KICK.", "fuentes": [{"nombre": "WSOP.com", "url": "https://wsop.com/x"}]}],
        "escena_latam": {"tarjetas": []}})
    nid = registro.id_hecho(AHORA.date().isoformat(), "c9", "Stake se suma a WSOP Paradise")
    (raiz_temporal / "data" / "registro").mkdir(parents=True, exist_ok=True)
    (raiz_temporal / "data" / "registro" / "hechos.jsonl").write_text(json.dumps({"id": nid, "fecha": AHORA.date().isoformat(),
        "titulo": "Stake se suma a WSOP Paradise", "tipo": "industria_polemica", "fuentes": [{"nombre": "WSOP.com", "url": "https://wsop.com/x"}]}) + "\n", encoding="utf-8")
    llamadas = []
    crear_tarjeta.crear(raiz_temporal, None, "hechos", nid, "medium",
                        _llamar(llamadas, {"titulo": "Stake se suma a WSOP Paradise", "resumen": "WSOP anunció a Stake como socio.",
                                           "cuerpo": "Stake transmitirá el Super Main Event en KICK."}), DescargaFalsa({}), AHORA)
    assert "KICK" in llamadas[0]["mensaje"] and "industria_polemica" in llamadas[0]["mensaje"]


def test_flujo_y_boton_del_administrador():
    from mesa.util import RAIZ
    flujo = (RAIZ / ".github" / "workflows" / "crear-tarjeta.yml").read_text(encoding="utf-8")
    assert "python -m mesa.crear_tarjeta" in flujo and "SEI_LECTURA_TOKEN" in flujo
    # Los documentos de SEI van a una carpeta aparte que nunca se agrega al repositorio.
    assert "path: sei-completo" in flujo and "git add data docs\n" in flujo and "PREPARAR_DIR_SEI" in flujo
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    assert "crear-tarjeta.yml/dispatches" in admin and "data-crear" in admin


def _cuerpo(parrafos, palabras):
    """Cuerpo sin nombres ni cifras (nada que los controles puedan quitar)."""
    return "\n\n".join(" ".join(["el", "field", "llegó", "a", "la", "mesa", "final", "de", "noche", "y"] * (palabras // 10)) + "." for _ in range(parrafos))


def _crear(raiz, tmp_path, tamano, cuerpo):
    llamadas = []

    def llamar(sistema, mensaje, modelo, max_tokens):
        llamadas.append({"sistema": sistema if isinstance(sistema, str) else sistema[-1]["text"], "mensaje": mensaje, "max": max_tokens})
        return json.dumps({"titulo": ARCHIVO["titulo"], "resumen": "Fulano Inventado ganó $50,000 en Lima.", "cuerpo": cuerpo}), \
            {"tokens_entrada": 1000, "tokens_salida": 200}
    r = crear_tarjeta.crear(raiz, _privado(tmp_path), "archivo", crear_tarjeta.clave_archivo(ARCHIVO), tamano, llamar,
                            DescargaFalsa({"https://medio.com/n/1": (200, HTML)}), AHORA)
    t = leer_json(raiz / "data" / "dias" / f"{AHORA.date().isoformat()}.json")["corridas"][-1]["tarjetas"][0]
    return llamadas[0], t, r


def test_medium_pide_y_conserva_la_extension_del_barrido(raiz_temporal, tmp_path):
    pedido, t, r = _crear(raiz_temporal, tmp_path, "medium", _cuerpo(5, 50))
    assert "de 4 a 6 párrafos cortos, 170 a 280 palabras" in pedido["sistema"] and "de 30 a 50 palabras" in pedido["sistema"]
    assert "nunca rellene" in pedido["sistema"] and pedido["max"] >= 3000
    assert len(t["cuerpo"].split("\n\n")) == 5 and not any("más corta" in x for x in t["revisar"])  # antes quedaba uno
    costo = leer_json(raiz_temporal / "data" / "costos.json")["corridas"][-1]
    assert costo["palabras_cuerpo"] == 250


def test_medium_corta_se_marca_y_no_se_rellena(raiz_temporal, tmp_path):
    _, t, r = _crear(raiz_temporal, tmp_path, "medium", _cuerpo(2, 40))
    assert "más corta que una M: 80 palabras de 170 a 280" in t["revisar"] and len(t["cuerpo"].split("\n\n")) == 2


def test_tamanos_crecen_y_ninguno_pasa_su_tope(raiz_temporal, tmp_path):
    pedido, t, _ = _crear(raiz_temporal, tmp_path, "large", _cuerpo(14, 50))
    assert "de 8 a 11 párrafos cortos, 420 a 600 palabras" in pedido["sistema"] and len(t["cuerpo"].split("\n\n")) == 11
    pedido, t, _ = _crear(raiz_temporal, tmp_path, "small", _cuerpo(3, 40))
    assert 'cuerpo": vacío' in pedido["sistema"] and "cuerpo" not in t


def test_configuracion_y_ayuda_del_administrador_coinciden():
    from mesa.util import RAIZ
    aj = leer_json(RAIZ / "config" / "ajustes.json", {})
    e = {t: crear_tarjeta.extension(aj, t) for t in crear_tarjeta.TAMANOS}
    assert e["small"]["palabras"][1] < e["medium"]["palabras"][0] < e["medium"]["palabras"][1] < e["large"]["palabras"][0]
    admin = (RAIZ / "docs" / "admin" / "index.html").read_text(encoding="utf-8")
    m, g = e["medium"], e["large"]
    assert f"de {m['parrafos'][0]} a {m['parrafos'][1]} párrafos y {m['palabras'][0]} a {m['palabras'][1]} palabras" in admin
    assert f"de {g['parrafos'][0]} a {g['parrafos'][1]} párrafos y {g['palabras'][0]} a {g['palabras'][1]} palabras" in admin


def test_contar_palabras_no_cuenta_la_direccion():
    assert crear_tarjeta.contar_palabras("Según [Poker Red](https://x.com/a b) ganó") == 4


class ModeloNotas:
    """Haiku extrae y Sonnet redacta, como en el barrido."""
    def __init__(self, bloques=5, falla=False):
        self.pedidos, self.bloques, self.falla = [], bloques, falla

    def __call__(self, sistema, mensaje, modelo_, max_tokens):
        self.pedidos.append((modelo_, str(sistema)))
        if self.falla:
            raise RuntimeError("sin servicio")
        uso = {"tokens_entrada": 1000, "tokens_salida": 100}
        if "haiku" in modelo_:
            return json.dumps({"hechos": [{"texto": "Fulano ganó", "fuente": "F1"}], "choques": [], "datos": {}}), uso
        parrafo = " ".join(["palabra"] * 50) + " [Medio](https://medio.com/n/1)."
        return json.dumps({"tipo_nota": "C", "h1": "Título de NOTAS", "lead": "Lead de NOTAS.", "por_confirmar": ["país"],
                           "bloques": [{"tipo": "parrafo", "texto": parrafo} for _ in range(self.bloques)]}), uso


def _con_notas(raiz, tmp_path, tamano, notas):
    def simple(sistema, mensaje, modelo_, max_tokens):
        simple.usado = True
        return json.dumps({"titulo": ARCHIVO["titulo"], "resumen": "Fulano Inventado ganó $50,000 en Lima.", "cuerpo": _cuerpo(5, 50)}), {"tokens_entrada": 10, "tokens_salida": 5}
    simple.usado = False
    crear_tarjeta.crear(raiz, _privado(tmp_path), "archivo", crear_tarjeta.clave_archivo(ARCHIVO), tamano, simple,
                        DescargaFalsa({"https://medio.com/n/1": (200, HTML)}), AHORA, llamar_notas=notas, descargar_notas=lambda u, n: "Fulano ganó en Lima.")
    t = leer_json(raiz / "data" / "dias" / f"{AHORA.date().isoformat()}.json")["corridas"][-1]["tarjetas"][0]
    return t, simple.usado, [c for c in leer_json(raiz / "data" / "costos.json")["corridas"] if c.get("tipo") == "tarjeta_registro"]


def test_crear_usa_el_flujo_de_notas_con_la_extension_pedida(raiz_temporal, tmp_path):
    notas = ModeloNotas()
    t, simple, costos = _con_notas(raiz_temporal, tmp_path, "medium", notas)
    assert not simple and t["titulo"] == "Título de NOTAS" and len(t["cuerpo"].split("\n\n")) == 5
    assert [("haiku" in m, "sonnet" in m) for m, _ in notas.pedidos][:2] == [(True, False), (False, True)]
    assert "de 4 a 6 bloques (170 a 280 palabras" in notas.pedidos[1][1] and "de 3 a 6 bloques" not in notas.pedidos[1][1]
    assert len(costos) >= 2 and all(c["costo_usd"] > 0 and c["tamano"] == "medium" for c in costos)
    assert "por confirmar: país" in t["revisar"]


def test_si_notas_falla_la_escribe_el_modelo_chico_y_se_anota(raiz_temporal, tmp_path):
    t, simple, costos = _con_notas(raiz_temporal, tmp_path, "medium", ModeloNotas(falla=True))
    assert simple and t["titulo"] == ARCHIVO["titulo"] and len(costos) == 1
    assert any("modelo chico" in x for x in t["revisar"])


def test_small_con_notas_no_lleva_cuerpo(raiz_temporal, tmp_path):
    notas = ModeloNotas(bloques=0)
    t, simple, _ = _con_notas(raiz_temporal, tmp_path, "small", notas)
    assert not simple and "cuerpo" not in t and "«bloques» va vacío" in notas.pedidos[1][1]

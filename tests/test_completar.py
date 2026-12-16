"""Completar la base por lotes: validación con evidencia, tope por corrida, envío y recogida con un cliente falso, y
cómo base.py usa lo completado (solo donde el registro está vacío). Sin red ni API."""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from mesa import base, completar

RAIZ = Path(__file__).resolve().parent.parent
AHORA = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

HECHOS = [
    {"fecha": "2026-12-14", "id": "2026-12-14-aaaa1111", "titulo": "Juan Pérez gana el Main Event del WSOPC Panamá",
     "tipo": "resultado", "clasificacion": "confirmado", "seccion": "latam", "salas": [], "jugadores": [{"nombre": "Juan Pérez", "pais": ""}],
     "torneo": "", "pais_evento": "", "fuentes": [{"nombre": "Medio", "url": "https://medio.example/a"}]},
    {"fecha": "2026-12-13", "id": "2026-12-13-bbbb2222", "titulo": "Una sala cambia el rake", "tipo": "otro", "clasificacion": "confirmado",
     "seccion": "general", "salas": [], "jugadores": [], "torneo": "", "pais_evento": "", "fuentes": [{"nombre": "Medio", "url": "https://medio.example/b"}]},
    {"fecha": "2026-12-12", "id": "tema-x", "titulo": "Tema", "seccion": "tema", "fuentes": []},
]
TEXTO_A = "The Panamanian pro Juan Pérez won the WSOP Circuit Panama Main Event at Sortis Hotel in Panama City for $120,000."


def _raiz(tmp_path: Path) -> Path:
    r = tmp_path / "pub"
    for d in ("config", "data/registro", "data/base", "docs/datos"):
        (r / d).mkdir(parents=True)
    for f in ("series.json", "salas_vigiladas.json", "fuentes.json", "personalidades.json"):
        shutil.copy(RAIZ / "config" / f, r / "config" / f)
    (r / "data" / "registro" / "hechos.jsonl").write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in HECHOS), encoding="utf-8")
    (r / "docs" / "datos" / "tarjetas.json").write_text(json.dumps({"tarjetas": []}), encoding="utf-8")
    return r


def test_validar_solo_con_evidencia():
    c = {"titulo": HECHOS[0]["titulo"], "texto": "", "texto_fuente": TEXTO_A}
    r = {"tipo_nota": "c", "pais_evento": "Panamá", "pais_evento_evidencia": "Sortis Hotel in Panama City",
         "jugadores": [{"nombre": "Juan Pérez", "pais": "Panamá", "evidencia": "The Panamanian pro"},
                       {"nombre": "Otro", "pais": "Chile", "evidencia": "chilean grinder"}],
         "serie": "WSOPC", "festival": "WSOP Circuit Panamá 2026", "evento": "Main Event", "salas": ["GGPoker", "Inventada"],
         "premio": {"monto": "$120,000", "evidencia": "for $120,000"}}
    v = completar.validar(c, r, completar.catalogo_series(RAIZ), {"GGPoker"})
    assert v["tipo_nota"] == "C" and v["pais_evento"] == "Panamá" and v["serie"] == "WSOP Circuit" and v["premio"] == "$120,000"
    assert v["jugadores"] == [{"nombre": "Juan Pérez", "pais": "Panamá"}, {"nombre": "Otro", "pais": ""}]
    assert v["salas"] == ["GGPoker"] and any("Otro" in x for x in v["descartado"])


def test_serie_desconocida_queda_como_propuesta():
    v = completar.validar({"titulo": "x", "texto": "", "texto_fuente": ""}, {"serie": "Liga Inventada"}, completar.catalogo_series(RAIZ), set())
    assert "serie" not in v and v["serie_propuesta"] == "Liga Inventada"


def test_candidatos_y_tope(tmp_path):
    r = _raiz(tmp_path)
    cands = completar.candidatos(r, None, {}, {})
    assert [c["id"] for c in cands] == ["2026-12-14-aaaa1111", "2026-12-13-bbbb2222"]  # sin temas; recientes primero
    pedidos, incl, maximo = completar.preparar_lote(cands, r, tope=1.0, limite=None, descargar=lambda u, m: TEXTO_A)
    assert len(pedidos) == 2 and maximo < 0.01 and pedidos[0]["params"]["model"] == completar.MODELO
    pedidos, incl, maximo = completar.preparar_lote(cands, r, tope=maximo / 2 + 1e-7, limite=None, descargar=lambda u, m: TEXTO_A)
    assert len(pedidos) == 1  # el tope recorta el lote


class Lotes:
    def __init__(self, respuestas):
        self.respuestas, self.creados, self.estado = respuestas, [], "in_progress"

    def create(self, requests):
        self.creados.append(requests)
        return SimpleNamespace(id="msgbatch_prueba0001")

    def retrieve(self, i):
        return SimpleNamespace(processing_status=self.estado)

    def results(self, i):
        for cid, datos in self.respuestas.items():
            msg = SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(datos))], stop_reason="end_turn",
                                  usage=SimpleNamespace(input_tokens=2000, output_tokens=200))
            yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(type="succeeded", message=msg))


def test_enviar_recoger_y_base(tmp_path):
    r = _raiz(tmp_path)
    priv = tmp_path / "priv"
    (priv / "resultados").mkdir(parents=True)
    lotes = Lotes({"2026-12-14-aaaa1111": {"tipo_nota": "C", "pais_evento": "Panamá", "pais_evento_evidencia": "in Panama City",
                                           "jugadores": [{"nombre": "Juan Pérez", "pais": "Panamá", "evidencia": "Panamanian pro Juan Pérez"}],
                                           "serie": "WSOP Circuit", "festival": "WSOP Circuit Panamá 2026", "evento": "Main Event"},
                   "2026-12-13-bbbb2222": {"tipo_nota": "I", "salas": []}})
    cliente = SimpleNamespace(messages=SimpleNamespace(batches=lotes))
    e = completar.enviar(r, priv, 1.0, None, AHORA, cliente, descargar=lambda u, m: TEXTO_A)
    assert e["enviado"] and e["noticias"] == 2
    assert (priv / "resultados" / "lotes_pendientes" / "msgbatch_prueba0001.json").exists()  # los textos quedan en el privado
    assert completar.enviar(r, priv, 1.0, None, AHORA, cliente, descargar=lambda u, m: TEXTO_A)["enviado"] is False  # nada dos veces
    assert completar.recoger(r, priv, AHORA, cliente)["en_curso"] == 1
    lotes.estado = "ended"
    t = completar.recoger(r, priv, AHORA, cliente)
    assert t["recogidos"] == 1 and t["datos"] == 2 and t["costo_usd"] > 0
    comp = json.loads((r / "data" / "base" / "completado.json").read_text(encoding="utf-8"))["noticias"]
    assert comp["2026-12-14-aaaa1111"]["serie"] == "WSOP Circuit"
    costos = json.loads((r / "data" / "costos.json").read_text(encoding="utf-8"))["corridas"]
    assert costos[-1]["tipo"] == "completar_base"
    assert completar.estimar(r, priv)["pendientes"] == 0

    res = base.calcular(r, date(2026, 12, 16))
    n = {x["id"]: x for x in res["noticias"]}
    a, b = n["2026-12-14-aaaa1111"], n["2026-12-13-bbbb2222"]
    assert a["pais_evento"] == "Panamá" and a["torneo"] == "WSOP Circuit Panamá 2026" and a["serie"] == "WSOP Circuit"
    assert a["jugadores"][0]["pais"] == "Panamá" and a["tipo_nota"] == "C" and a["tipo_nota_origen"] == "tipo del registro"
    assert b["tipo_nota"] == "I" and b["tipo_nota_origen"] == "completado por lote"  # el «a revisar» se completa


def test_lo_del_registro_no_se_pisa():
    h = {**HECHOS[0], "pais_evento": "Chile", "torneo": "LAPT Chile", "jugadores": [{"nombre": "Juan Pérez", "pais": "Chile"}]}
    nuevo, usados = base.completar_hecho(h, {"pais_evento": "Panamá", "festival": "Otro", "jugadores": [{"nombre": "Juan Pérez", "pais": "Panamá"}]})
    assert nuevo["pais_evento"] == "Chile" and nuevo["torneo"] == "LAPT Chile" and nuevo["jugadores"][0]["pais"] == "Chile" and usados == []


def test_json_con_texto_alrededor_y_releer(tmp_path):
    assert completar._leer_json('Aquí va: {"tipo_nota": "A"} listo') == {"tipo_nota": "A"}
    assert completar._leer_json('{"tipo_nota": "A", "jugad') is None
    r = _raiz(tmp_path)
    priv = tmp_path / "priv"
    (priv / "resultados").mkdir(parents=True)
    lotes = Lotes({"2026-12-14-aaaa1111": {"tipo_nota": "C"}, "2026-12-13-bbbb2222": {"tipo_nota": "I"}})
    cliente = SimpleNamespace(messages=SimpleNamespace(batches=lotes))
    completar.enviar(r, priv, 1.0, None, AHORA, cliente, descargar=lambda u, m: TEXTO_A)
    (priv / "resultados" / "lotes_pendientes" / "msgbatch_prueba0001.json").unlink()  # como en el primer lote real
    lotes.estado = "ended"
    t = completar.recoger(r, priv, AHORA, cliente)
    assert t["datos"] == 0 and t["motivos"] == {"sin texto guardado": 2}
    x = completar.releer(r, priv, "msgbatch_prueba0001", AHORA, cliente, descargar=lambda u, m: TEXTO_A)
    assert x["faltaban"] == 2 and x["datos"] == 2 and x["motivos"] == {}


def test_pedido_con_esfuerzo_bajo(tmp_path):
    r = _raiz(tmp_path)
    pedidos, _, _ = completar.preparar_lote(completar.candidatos(r, None, {}, {}), r, 1.0, 1, descargar=lambda u, m: "")
    assert pedidos[0]["params"]["output_config"] == {"effort": "low"} and pedidos[0]["params"]["max_tokens"] >= 2000

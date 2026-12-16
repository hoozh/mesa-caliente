"""Radar de temas: referencias, verificación (se descarta lo que no existe), salida solo en el privado y costo."""

import json
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

from mesa import radar

RAIZ = Path(__file__).resolve().parent.parent
N = [{"id": "a1", "semana": "2026-W50", "titulo": "GGPoker cambia su software", "tipo_nota": "A", "salas": ["GGPoker"], "serie": "",
      "jugadores": [], "clasificacion": "confirmado", "seccion": "general", "n_fuentes": 2},
     {"id": "c1", "semana": "2026-W50", "titulo": "Juan Pérez gana el WSOPC Panamá", "tipo_nota": "C", "salas": [], "serie": "WSOP Circuit",
      "pais_evento": "Panamá", "jugadores": [{"nombre": "Juan Perez Lopez", "pais": "Panamá"}], "clasificacion": "confirmado", "seccion": "latam", "n_fuentes": 1},
     {"id": "c0", "semana": "2026-W49", "titulo": "Otra", "tipo_nota": "C", "salas": [], "serie": "WSOP Circuit", "jugadores": []}]
URLS = ["latam.gipsyteam.com/salas-de-poker/ggpoker", "latam.gipsyteam.com/poker/ggpoker-pc", "latam.gipsyteam.com/poker/pokerstars-pc",
        "latam.gipsyteam.com/news/juan-perez-lopez-gana-algo"]


def test_construir_y_verificar():
    cfg = json.loads((RAIZ / "config" / "radar.json").read_text(encoding="utf-8"))
    m, refs = radar.construir(N, "2026-W50", ["2026-W49"], URLS, cfg)
    assert "N1 [A] GGPoker cambia su software" in m and "quizás ya publicada" in m
    assert [v["url"] for k, v in refs.items() if k.startswith("U")] == ["https://latam.gipsyteam.com/salas-de-poker/ggpoker",
                                                                          "https://latam.gipsyteam.com/poker/ggpoker-pc"]
    datos = {"notas": [{"ref": "N2", "tipo_nota": "C", "prioridad": 1, "por_que": "x"}, {"ref": "N9"}],
             "seo": [{"tema": "WSOP Circuit Panamá", "refs": ["T1", "Z3"]}], "lb": [{"tema": "sin refs", "refs": []}],
             "desactualizadas": [{"url": "U1", "ref": "N1", "que_revisar": "software"}, {"url": "U7", "ref": "N1"}]}
    v, fuera = radar.verificar(datos, refs, cfg)
    assert len(v["notas"]) == 1 and v["seo"][0]["refs"] == ["T1"] and not v["lb"] and len(v["desactualizadas"]) == 1 and len(fuera) == 3


def test_generar_en_el_privado(tmp_path):
    raiz, priv = tmp_path / "pub", tmp_path / "priv"
    (raiz / "config").mkdir(parents=True)
    (raiz / "data" / "base").mkdir(parents=True)
    shutil.copy(RAIZ / "config" / "radar.json", raiz / "config" / "radar.json")
    (raiz / "data" / "base" / "noticias.json").write_text(json.dumps({"noticias": N}), encoding="utf-8")

    def falso(sistema, mensaje, cfg):
        return json.dumps({"notas": [{"ref": "N1", "tipo_nota": "A", "prioridad": 1, "por_que": "cambio de software"}]}), \
            {"tokens_entrada": 6000, "tokens_salida": 2000}
    r = radar.generar(raiz, priv, date(2026, 12, 16), datetime(2026, 12, 16, tzinfo=timezone.utc), None, "2026-W50", falso)
    assert r["notas"][0]["noticia"]["id"] == "a1" and r["costo_usd"] == round((6000 * 4 + 2000 * 20) / 1e6, 6)
    assert (priv / "resultados" / "radar" / "2026-W50.md").exists()
    assert json.loads((raiz / "data" / "costos.json").read_text())["corridas"][0]["tipo"] == "radar"
    e = radar.generar(raiz, priv, date(2026, 12, 16), datetime(2026, 12, 16, tzinfo=timezone.utc), None, "2026-W50", solo_estimar=True)
    assert e["noticias"] == 2 and e["costo_estimado_usd"] > 0


def test_temas_lb_usados(tmp_path):
    cfg = json.loads((RAIZ / "config" / "radar.json").read_text(encoding="utf-8"))
    assert radar.temas_lb_usados(tmp_path, cfg) == ""  # todavía no está en git: el radar sigue sin él
    (tmp_path / "Entregas" / "LB").mkdir(parents=True)
    (tmp_path / "Entregas" / "LB" / "registro_temas_lb.md").write_text("- Bankroll para principiantes", encoding="utf-8")
    lb = radar.temas_lb_usados(tmp_path, cfg)
    m, _ = radar.construir(N, "2026-W50", ["2026-W49"], [], cfg, lb)
    assert "Temas de LB ya usados" in m and "Bankroll para principiantes" in m


def test_url_literal_y_titulo_con_pais():
    cfg = json.loads((RAIZ / "config" / "radar.json").read_text(encoding="utf-8"))
    n = [{**N[1], "titulo": "Juan Perez Lopez [nacionalidad a confirmar] gana"}, N[0]]
    m, refs = radar.construir(n, "2026-W50", [], URLS, cfg)
    assert "Juan Perez Lopez (Panamá) gana" in m
    v, fuera = radar.verificar({"desactualizadas": [{"url": "https://latam.gipsyteam.com/poker/ggpoker-pc", "ref": "N2"}]}, refs, cfg)
    assert len(v["desactualizadas"]) == 1 and not fuera

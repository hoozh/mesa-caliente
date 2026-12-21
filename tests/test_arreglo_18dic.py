"""18 dic: una tarjeta creada desde el registro no cuenta como barrido del día; control de comillas según reglas comunes §3."""

import json
from datetime import date

from mesa import corrida, revision


def test_tarjeta_del_registro_no_omite_el_barrido(tmp_path):
    (tmp_path / "data" / "dias").mkdir(parents=True)
    ruta = corrida.ruta_dia(tmp_path, date(2026, 12, 18))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"corridas": [{"id": "registro-20261218T022009", "origen": "registro", "estado": "ok"}]}))
    assert corrida.hubo_corrida_exitosa(tmp_path, date(2026, 12, 18)) is False
    datos = json.loads(ruta.read_text())
    datos["corridas"].append({"id": "x", "origen": "externo", "estado": "ok"})
    ruta.write_text(json.dumps(datos))
    assert corrida.hubo_corrida_exitosa(tmp_path, date(2026, 12, 18)) is True


def test_control_de_comillas_pide_curvas():
    m = revision.motivos({"titulo": "Episodio «Bad Poker Math»"})
    assert m and "curvas “ ”" in m[0] and "rectas" not in m[0]
    assert not revision.motivos({"titulo": "Episodio “Bad Poker Math”"})


def test_recuperacion_de_un_dia_pasado(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from mesa import recoleccion
    monkeypatch.setattr(recoleccion, "TOLERANCIA_FUTURO", recoleccion.TOLERANCIA_FUTURO)  # se restaura al terminar
    monkeypatch.setattr(corrida, "RAIZ", tmp_path)
    monkeypatch.setattr(corrida, "ahora_utc", lambda: datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc))
    visto = {}
    monkeypatch.setattr(corrida, "ejecutar", lambda raiz, ahora, origen: visto.update(ahora=ahora) or {"estado": "ok", "motivo": "", "tarjetas": [], "uso": {}, "recoleccion": {}})
    assert corrida.main(["--fecha", "2026-12-19"]) == 2  # hoy no se recupera
    corrida.main(["--fecha", "2026-12-18"])
    assert visto["ahora"] == datetime(2026, 12, 18, 23, 59, 59, tzinfo=timezone.utc)
    assert recoleccion.TOLERANCIA_FUTURO.total_seconds() == 0


def test_recuperacion_no_marca_como_visto_lo_posterior(monkeypatch):
    """20 dic: en un barrido de recuperación, lo publicado después del día recuperado no cuenta como recogido."""
    from datetime import datetime, timedelta, timezone
    from mesa import recoleccion
    ahora = datetime(2026, 12, 18, 23, 59, 59, tzinfo=timezone.utc)
    items = [{"url": "https://a.example/18", "titulo": "Del 18", "fecha": "2026-12-18T15:00:00+00:00"},
             {"url": "https://a.example/19", "titulo": "Del 19", "fecha": "2026-12-19T05:00:00+00:00"},
             {"url": "https://a.example/sin-fecha", "titulo": "Sin fecha"}]
    monkeypatch.setattr(recoleccion, "TOLERANCIA_FUTURO", timedelta(0))
    assert [recoleccion._posterior(i, ahora) for i in items] == [False, True, False]
    monkeypatch.setattr(recoleccion, "TOLERANCIA_FUTURO", timedelta(days=1))
    assert not recoleccion._posterior(items[1], ahora)  # en un barrido normal, el margen de un día sigue igual

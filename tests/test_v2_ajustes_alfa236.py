"""2.0.0-alfa.236: Dashboard TV em páginas; a primeira é o velocímetro de ligações."""
from datetime import datetime

from app.models import db
from app.v2 import tv

from .conftest import login
from .test_v2_ajustes_alfa223 import _act, _call, _lead, time_sdr  # noqa: F401


def _at(hour, minute=0, day=10):  # 10/03/2026 é terça-feira
    return datetime(2026, 3, day, hour, minute)


def test_onde_deveriam_estar():
    hours = {(8, 0): 0, (9, 0): 0, (10, 0): 10, (10, 30): 15, (12, 0): 30, (12, 45): 30, (13, 0): 30, (14, 0): 40, (17, 59): 79, (18, 0): 80, (22, 0): 80}
    assert {h: tv.expected(80, _at(*h)) for h in hours} == hours


def test_situacao_do_velocimetro():
    def state(done, *when, workday=True):
        g = tv.gauge(done, 80, _at(*when), workday)
        return g.level, g.title
    assert state(12, 10) == ("ok", "2 ligações à frente") and state(10, 10) == ("ok", "No ritmo da meta")
    assert state(9, 10) == ("warn", "1 ligação atrás") and state(3, 10) == ("bad", "7 ligações atrás")
    assert state(0, 8) == ("off", "O dia começa às 9h") and state(70, 18) == ("bad", "Faltaram 10 ligações")
    assert state(80, 15) == ("ok", "Meta do dia batida") and state(5, 10, workday=False) == ("off", "Sem expediente hoje")
    assert "almoço" in tv.gauge(20, 80, _at(12, 30)).detail
    assert tv.gauge(5, 1500, _at(18)).title == "Faltaram 1.495 ligações"
    g = tv.gauge(100, 80, _at(15))
    assert g.share(g.done) == 100 and g.detail == "20 ligações acima da meta"  # o ponteiro para no fim da escala
    assert g.spot(0, 160) == (40, 200) and g.spot(50, 160) == (200, 40) and [s[0] for s in g.scale] == [0, 20, 40, 60, 80]


def test_pagina_e_meta(app, time_sdr, monkeypatch):  # noqa: F811
    ana, bia = time_sdr
    monkeypatch.setattr(tv, "now_br", lambda: _at(10))
    with app.app_context():
        lead = _lead("Um", ana)
        for who, when in ((ana, _at(9, 10)), (ana, _at(9, 20)), (bia, _at(9, 30)), (ana, _at(9, day=9))):  # a última é de ontem
            _call(_act(lead, "ligacao", by=who), lead, who, when)
        db.session.commit()
    admin = login(app, "admin")
    html = admin.get("/v2/gestao/tv").get_data(as_text=True)
    assert 'data-tv-page="ligacoes"' in html and "3 de 80 ligações; deveriam ser 10 a esta hora" in html and "7 ligações atrás" in html
    assert 'name="agendadas"' not in html  # 2.0.0-alfa.238: as metas ficam em Metas e KPI's, aba Metas diárias
    page = admin.get("/v2/gestao/metas?ver=diarias").get_data(as_text=True)
    assert 'aria-selected="true" href="/v2/gestao/metas?ver=diarias"' in page and 'name="ligacoes"' in page and 'value="80"' in page
    page = admin.post("/v2/gestao/metas/diarias", data={"ligacoes": "160", "agendadas": "6"}, follow_redirects=True).get_data(as_text=True)
    assert "Metas diárias salvas" in page and 'value="160"' in page
    assert "3 de 160 ligações; deveriam ser 20" in admin.get("/v2/gestao/tv").get_data(as_text=True)
    for wrong in ("", "0", "abc", "-5", "99999", "10,5"):
        assert "Informe cada meta" in admin.post("/v2/gestao/metas/diarias", data={"ligacoes": "90", "agendadas": wrong}, follow_redirects=True).get_data(as_text=True)
    assert login(app, "ana").post("/v2/gestao/metas/diarias", data={"ligacoes": "1", "agendadas": "1"}).status_code in (302, 403, 404)
    with app.app_context():
        assert (tv.goal_of("ligacoes"), tv.goal_of("agendadas")) == (160, 6)

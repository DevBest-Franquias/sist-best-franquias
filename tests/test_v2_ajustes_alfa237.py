"""2.0.0-alfa.237: página Reuniões agendadas da Dashboard TV."""
from datetime import datetime

from app.models import db
from app.v2 import tv
from app.v2.models import V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa223 import _lead, time_sdr  # noqa: F401


def test_reunioes_agendadas_na_tv(app, time_sdr, monkeypatch):  # noqa: F811
    ana, bia = time_sdr
    monkeypatch.setattr(tv, "now_br", lambda: datetime(2026, 3, 10, 14))
    with app.app_context():
        for sdr, day, again in ((bia, 10, False), (bia, 10, True), (ana, 10, False), (ana, 9, False)):  # a última é de ontem
            db.session.add(V2Meeting(lead_id=_lead("Um", sdr), sdr_id=sdr, closer_id=1, starts_at=datetime(2026, 3, 12, 10), status="agendada",
                                     rescheduled=again, created_at=datetime(2026, 3, day, 11)))
        db.session.commit()
        data = tv._agendadas(datetime(2026, 3, 10, 14))
        assert [(u.id, n) for u, n in data["rows"]] == [(bia, 2), (ana, 1)]
        assert (data["g"].done, data["g"].goal, data["g"].ideal, data["g"].title) == (3, 5, 2, "1 reunião à frente")
        assert tv.gauge(1, 9, datetime(2026, 3, 10, 18), noun=tv.MEETINGS).title == "Faltaram 8 reuniões"
    assert [x[0] for x in tv.gauge(1, 5, datetime(2026, 3, 10, 14)).scale] == [0, 1, 2, 3, 4, 5]
    assert tv.gauge(1, 90, datetime(2026, 3, 10, 14)).scale[1] == (22, *tv.Gauge(0, 90, 0, "ok", "").spot(24.44, 122))  # 22 fica em 22
    html = login(app, "admin").get("/v2/gestao/tv").get_data(as_text=True)
    assert html.index('data-tv-page="ligacoes"') < html.index('data-tv-page="agendadas"')
    assert "3 de 5 reuniões; deveriam ser 2 a esta hora" in html and "Cada página fica 20 segundos" in html

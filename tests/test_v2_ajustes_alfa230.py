"""2.0.0-alfa.230: Dashboard TV, na Liderança."""
from app.models import db
from app.v2 import painel as pn
from app.v2.models import V2Meeting, V2Message

from .conftest import login
from .test_v2_ajustes_alfa223 import _act, _call, _lead, time_sdr  # noqa: F401


def test_dashboard_tv(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    now = pn.now_br()
    with app.app_context():
        lead = _lead("Um", ana)
        _call(_act(lead, "ligacao", "desligou", ana, now), lead, ana, now)
        db.session.add(V2Message(user_id=bia, lead_id=lead, at=now, again=False))
        db.session.add(V2Meeting(lead_id=lead, sdr_id=bia, closer_id=1, starts_at=now, status="compareceu", rescheduled=False, created_at=now))
        db.session.commit()
        data = pn.tv()
        assert (data["day"].tries, data["day"].answered, data["day"].sent, data["day"].booked, data["day"].held) == (1, 1, 1, 1, 1)
        assert [u.id for u, _d, _m in data["rows"]] == [bia, ana]  # quem tem mais realizadas no mês vem primeiro
    page = login(app, "admin").get("/v2/gestao/tv")
    html = page.get_data(as_text=True)
    assert page.status_code == 200 and "data-tv-body" in html and "Atendidas<b>1 (100%)</b>" in html and "Realizadas no mês" in html
    menu = html.split('id="v2-menu"')[1].split("</aside>")[0]
    assert menu.index("Metas e KPI") < menu.index("Dashboard TV")
    assert login(app, "ana").get("/v2/gestao/tv").status_code in (302, 403, 404)  # o SDR não tem Liderança

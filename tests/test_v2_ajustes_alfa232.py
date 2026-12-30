"""2.0.0-alfa.232: No show só por reunião, com pendentes, realizadas e não realizadas."""
from datetime import datetime, timedelta

from app.models import db
from app.v2 import painel as pn

from .conftest import login
from .test_v2_ajustes_alfa223 import _lead, _meet, time_sdr  # noqa: F401


def test_no_show_por_reuniao(app, time_sdr, monkeypatch):  # noqa: F811
    ana, bia = time_sdr
    now = datetime(2026, 3, 10, 14, 0)
    monkeypatch.setattr(pn, "now_br", lambda: now)
    with app.app_context():
        for sdr, status, when in (
                (ana, "agendada", now + timedelta(hours=1)), (bia, "agendada", now + timedelta(hours=3)),  # pendentes
                (ana, "cancelada", now + timedelta(hours=2)), (ana, "agendada", now + timedelta(days=1)),  # fora
                (ana, "agendada", now - timedelta(hours=1)),  # passou sem resultado: só no aviso
                (ana, "compareceu", now - timedelta(hours=2)), (ana, "noshow_lead", now - timedelta(hours=3)),
                (bia, "noshow_closer", now - timedelta(hours=4)), (bia, "cancelada", now - timedelta(hours=5)),
                (bia, "compareceu", now - timedelta(days=1))):
            _meet(_lead("Um", sdr), sdr, status, when)
        db.session.commit()
        today = now.date()
        p = pn.compute({ana, bia}, today, today)
        assert (p.total.ahead, p.total.held, p.total.missed, p.total.noshow) == (2, 1, 3, 75) and len(p.waiting) == 1
        assert pn.cell("noshow", p.by_sdr[ana]) == ("50%", "1 de 2", "pendentes: 1")
        yesterday = pn.compute({ana, bia}, today - timedelta(days=1), today - timedelta(days=1)).total
        assert (yesterday.ahead, yesterday.held, yesterday.missed) == (0, 1, 0)
    html = login(app, "admin").get("/v2/crm/?parte=noshow").get_data(as_text=True)
    tile = html.split("No show</span>")[1].split("</a>")[0]
    for line in ("<b>75%</b>", "Reuniões pendentes<b>2</b>", "Reuniões realizadas<b>1</b>", "Reuniões não realizadas<b>3</b>"):
        assert line in tile
    assert "or lead" not in html.split('class="pn-tiles"')[1].split("</main>")[0]

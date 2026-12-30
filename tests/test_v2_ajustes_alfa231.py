"""2.0.0-alfa.231: Reuniões para hoje no cartão Reuniões realizadas do Painel."""
from datetime import datetime, time, timedelta

from app.models import db
from app.v2 import painel as pn

from .conftest import login
from .test_v2_ajustes_alfa223 import _lead, _meet, time_sdr  # noqa: F401


def test_reunioes_para_hoje(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        today = datetime.combine(pn.now_br().date(), time())
        for sdr, status, when in ((ana, "agendada", today + timedelta(hours=23)), (ana, "compareceu", today),
                                  (bia, "noshow_lead", today + timedelta(hours=9)), (ana, "cancelada", today + timedelta(hours=10)),
                                  (ana, "agendada", today + timedelta(days=1)), (ana, "compareceu", today - timedelta(minutes=1))):
            _meet(_lead("Um", sdr), sdr, status, when)
        db.session.commit()
        assert (pn.for_today({ana, bia}), pn.for_today({ana}), pn.for_today(set())) == (3, 2, 0)
    admin = login(app, "admin")
    for query in ("", "?periodo=mes_passado"):  # é sempre a de hoje, em qualquer período
        tile = admin.get(f"/v2/crm/{query}").get_data(as_text=True).split("Reuniões realizadas</span>")[1].split("</a>")[0]
        assert "Reuniões para hoje<b>3</b>" in tile and "Comparecimento" not in tile and "passaram" not in tile
    assert "Reuniões para hoje<b>2</b>" in admin.get(f"/v2/crm/?sdr={ana}").get_data(as_text=True)

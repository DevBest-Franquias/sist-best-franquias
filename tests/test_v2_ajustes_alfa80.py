"""2.0.0-alfa.80: a atividade da reunião de apresentação (Foco da ficha) traz sempre a qualificação do SDR e onde a
reunião acontece: link (online), nome do local (outro lugar) ou o Escritório da Best com andar e sala."""

import pytest

from app.models import db
from app.v2.models import V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled


def _meeting_item(admin, lead_id):
    page = admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    focus = page.split("<h2>Foco</h2>")[1].split("Registros")[0]
    return focus[focus.index('bp-fmeet'):].split('<div class="bp-fitem')[0]


@pytest.mark.parametrize("mode,place,link,want,not_want", [
    ("online", None, "https://meet.example.com/x", ['href="https://meet.example.com/x"', 'target="_blank"',
                                                     "Abrir link da reunião"], ["bp-fplace"]),
    ("presencial", "Escritório Best · 29º andar · sala 12", None, ["Escritório da Best · 29º andar · sala 12"],
     ["Abrir link da reunião", "<a class=\"bp-fplace"]),
    ("presencial", "Café Central · Rua A, 10", None, ["Café Central"], ["Rua A, 10", "Abrir link da reunião"]),
])
def test_reuniao_no_foco_com_qualificacao_e_local(app, mode, place, link, want, not_want):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead.id).one()
        meeting.mode, meeting.place, meeting.link = mode, place, link
        db.session.commit()
    item = _meeting_item(admin, lead.id)
    assert 'data-dialog-open="qualificacao"' in item and "Qualificação SDR" in item
    for text in want:
        assert text in item
    for text in not_want:
        assert text not in item

"""2.0.0-alfa.80: a atividade da reunião de apresentação (Foco da ficha) traz sempre a qualificação do SDR e onde a
reunião acontece: link (online) ou o local completo (presencial). 2.0.0-alfa.190: com o formato ao lado da data."""

import pytest

from app.models import db
from app.v2.models import V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled


def _meeting_item(admin, lead_id):
    page = admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    focus = page.split("<h2>Foco</h2>")[1].split("Registros")[0]
    return next(x for x in focus.split('<div class="bp-fitem') if "bp-fmeet" in x)


@pytest.mark.parametrize("mode,place,link,want,not_want", [
    ("online", None, "https://meet.example.com/x", ['href="https://meet.example.com/x"', 'target="_blank"',
                                                     "Link da reunião", "is-online", "Online"], ["bp-fwhere", "Presencial"]),
    ("presencial", "Escritório Best · 29º andar · sala 12", None, ["Escritório Best · 29º andar · sala 12", "Presencial"],
     ["Link da reunião", "Online"]),
    ("presencial", "Café Central · Rua A, 10", None, ["Café Central · Rua A, 10", "is-presencial"],
     ["Link da reunião", "Online"]),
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
    chips = item.split("bp-fchips")[1].split('class="bp-fown"')[0]  # 2.0.0-alfa.193: formato e, depois, a presença
    assert chips.index("bp-meet-mode") < chips.index("bp-confirm")
    for text in not_want:
        assert text not in item


def test_confirmacao_ao_lado_do_formato_no_agendamento(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    box = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True).split('id="agendamento"')[1].split("</details>")[0]
    top, rest = box.split('class="bp-meet-top"')[1].split('class="bp-mline"', 1)  # 2.0.0-alfa.191
    assert "bp-meet-mode" in top and "Aguardando confirmação" in top
    assert "bp-confirm" not in rest

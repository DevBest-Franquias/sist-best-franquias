"""2.0.0-alfa.240: só vai para Reagendar o lead que já teve reunião agendada."""
import pytest

from app.models import db
from app.v2 import crm
from app.v2.models import V2Lead, V2Meeting

from .conftest import login
from .test_v2_arrastar_funis import _card, _new


@pytest.mark.parametrize("stage", ["tentativa", "retorno", "perdido"])
def test_reagendar_so_depois_de_reuniao(app, stage):
    admin = login(app, "admin")
    lead_id = _new(app, sdr_id=1, sdr_stage=stage)
    url = f"/v2/crm/leads/{lead_id}"

    def move():
        errors = admin.post(f"{url}/etapa", data={"etapa": "reagendar"}, headers={"X-Modal-Form": "1"}).get_json().get("errors")
        with app.app_context():
            return errors, db.session.get(V2Lead, lead_id).sdr_stage

    errors, now = move()
    assert crm.ONLY_AFTER_MEETING in str(errors) and now == stage
    if stage != "perdido":  # os perdidos não ficam no quadro nem mostram a barra de etapas
        assert "reagendar" not in _card(admin, "sdr", lead_id)["go"]
        assert f'data-why-reagendar="{crm.ONLY_AFTER_MEETING}"' in admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
        assert f'disabled title="{crm.ONLY_AFTER_MEETING}"' in admin.get(f"{url}?funil=sdr").get_data(as_text=True)
    with app.app_context():
        db.session.add(V2Meeting(lead_id=lead_id, sdr_id=1, closer_id=1, starts_at=crm.now_br(), status="noshow_lead", created_at=crm.now_br()))
        db.session.commit()
    if stage != "perdido":
        assert "reagendar" in _card(admin, "sdr", lead_id)["go"].split()
    assert move() == (None, "reagendar")

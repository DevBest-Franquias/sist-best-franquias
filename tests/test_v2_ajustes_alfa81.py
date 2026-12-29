"""2.0.0-alfa.81: o closer registra o resultado da reunião antes do horário (o potencial franqueado pode remarcar com
ele): na ficha, o check da atividade da reunião já abre o registro."""

from app.models import User, db
from app.v2.models import V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled
from .test_v2_atividades import _open


def test_closer_registra_antes_do_horario(app):
    admin = login(app, "admin")
    lead, closer_id = _scheduled(app, admin)  # reunião daqui a 3 dias úteis
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead.id).one()
        meeting_id = meeting.id
        closer_name = db.session.get(User, closer_id).username
    closer = login(app, closer_name)
    page = closer.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    assert f'data-dialog-open="resultado-{meeting_id}"' in page and f'id="resultado-{meeting_id}"' in page
    meet_act = [a for a in _open(app, lead.id) if a.kind == "meeting"][0]
    modal = closer.get(f"/v2/crm/atividades/{meet_act.id}/concluir").get_data(as_text=True)
    assert "registrado depois do horário" not in modal and 'name="resultado"' in modal
    closer.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "noshow_lead", "obs": "Remarcou"})
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "noshow_lead"
        fresh = db.session.get(V2Lead, lead.id)
        assert fresh.sdr_stage == "reagendar" and fresh.sales_stage is None
    # 2.0.0-alfa.181: o comentário não aparece no quadro da reunião; abre numa janela pelo botão
    page = closer.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    box = page.split('id="agendamento"')[1].split("</details>")[0]
    assert f'data-dialog-open="comentarios-{meeting_id}"' in box and "Comentários do Closer" in box and "Remarcou" not in box
    assert "Remarcou" in page.split(f'id="comentarios-{meeting_id}"')[1].split("</dialog>")[0]
    # a confirmação de presença do SDR é encerrada junto
    assert not [a for a in _open(app, lead.id) if a.kind in ("meeting", "confirm")]

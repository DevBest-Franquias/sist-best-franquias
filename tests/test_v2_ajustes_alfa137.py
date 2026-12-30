"""2.0.0-alfa.137: sem reunião marcada, Reagendar reunião aparece em Agendamento de reunião."""

from app.models import db
from app.v2.models import V2Activity, V2Meeting

from .test_v2_ajustes_alfa94 import _ready, _stage


def _box(client, url):
    page = client.get(url).get_data(as_text=True)
    return page.split('id="agendamento"')[1].split("</details>")[0], page


def test_reagendar_em_agendamento_de_reuniao(app):
    admin, lead_id, url, form = _ready(app)
    assert "Reagendar reunião" not in _box(admin, url)[0]  # nunca teve reunião: segue Aguardando
    admin.post(f"{url}/reuniao", data=form)
    assert "Reagendar reunião" not in _box(admin, url)[0]  # com reunião marcada, Remarcar e Cancelar
    with app.app_context():
        meeting_id = V2Meeting.query.filter_by(lead_id=lead_id).one().id
    admin.post(f"/v2/crm/reunioes/{meeting_id}/cancelar", data={"quem": "lead", "obs": "Viagem"})
    with app.app_context():  # sem nenhuma atividade no Foco
        V2Activity.query.filter_by(lead_id=lead_id, done=False).update({"cancelled": True})
        db.session.commit()
    box, page = _box(admin, url)
    assert 'data-dialog-open="agendar"' in box and "Reagendar reunião" in box and 'id="agendar"' in page
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "reuniao" and "Reagendar reunião" not in _box(admin, url)[0]

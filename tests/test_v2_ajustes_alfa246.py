"""2.0.0-alfa.246: Cancelar reunião também pergunta quem pediu."""

from app.models import db
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup


def test_cancelar_pergunta_quem_pediu(app):
    admin, lead, meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    box = page.split('id="cancelar-reuniao"')[1].split("</dialog>")[0]
    assert "Quem pediu para cancelar?" in box and box.count('name="quem"') == 1 and '<option value="">Selecione</option>' in box and "volta para o SDR" in box
    url = f"/v2/crm/reunioes/{meeting_id}/cancelar"
    assert "Informe quem pediu para cancelar" in admin.post(url, data={"obs": "x"}, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "agendada"
    admin.post(url, data={"quem": "closer", "obs": "Ficou doente"})
    with app.app_context():
        meeting = db.session.get(V2Meeting, meeting_id)
        assert (meeting.status, meeting.note) == ("noshow_closer", "Ficou doente")
        assert db.session.get(V2Lead, lead.id).sdr_stage == "reagendar"
        assert V2Activity.query.filter_by(meeting_id=meeting_id, kind="meeting").one().result_label == "No-show do closer"
        assert V2Activity.query.filter_by(lead_id=lead.id, title="Reagendar reunião (No-show closer)").count() == 1
        day = meeting.starts_at.date().isoformat()
    painel = login(app, "admin").get(f"/v2/crm/?parte=noshow&periodo=datas&de={day}&ate={day}")
    assert painel.status_code == 200

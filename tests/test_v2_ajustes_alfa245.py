"""2.0.0-alfa.245: Remarcar reunião pergunta quem pediu, e o no-show é dessa pessoa."""

from app.models import db
from app.v2.models import V2Activity, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_ajustes_alfa91 import _form


def test_remarcar_pergunta_quem_pediu(app):
    admin, lead, old_id = _setup(app)
    url = f"/v2/crm/reunioes/{old_id}/remarcar"
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    box = page.split('id="remarcar"')[1].split("</dialog>")[0]
    assert "Quem pediu para remarcar?" in box and box.count('name="quem"') == 1 and '<option value="">Selecione</option>' in box and "selected" not in box.split('name="quem"')[1].split("</select>")[0]
    for wrong in ("", "sdr"):
        answer = admin.post(url, data=_form(app, quem=wrong), follow_redirects=True).get_data(as_text=True)
        assert "Informe quem pediu para remarcar" in answer
    with app.app_context():
        assert db.session.get(V2Meeting, old_id).status == "agendada" and V2Meeting.query.count() == 1
    admin.post(url, data=_form(app, quem="closer"))
    with app.app_context():
        assert db.session.get(V2Meeting, old_id).status == "noshow_closer"
        old = V2Activity.query.filter_by(meeting_id=old_id, kind="meeting").one()
        assert old.cancelled and old.result_label == "No-show do closer"
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id, V2LeadEvent.text.like("%No-show do closer · remarcada")).count() == 1
        day = db.session.get(V2Meeting, old_id).starts_at.date().isoformat()
    painel = login(app, "admin").get(f"/v2/crm/?parte=noshow&periodo=datas&de={day}&ate={day}")
    assert painel.status_code == 200


def test_copiar_link_de_confirmacao(app):
    admin, lead, meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    url = page.split('class="bp-meet-copy" data-copy="')[1].split('"')[0]
    with app.app_context():
        assert url.endswith("/reuniao/" + db.session.get(V2Meeting, meeting_id).confirm_token)
    assert url in admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)  # sempre o mesmo
    path = url.split("localhost", 1)[1]
    assert app.test_client().post(path + "/confirmar").get_json() == {"ok": True}
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert "bp-meet-copy" not in page and "Confirmada" in page

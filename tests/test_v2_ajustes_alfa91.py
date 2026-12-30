"""2.0.0-alfa.91: Remarcar reunião (a antiga vira no-show e nasce a atividade Remarcação de reunião (N))."""

from app.models import User, db
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _business, _fmt


def _form(app, days=4, **extra):
    with app.app_context():
        closer = User.query.filter_by(username="carla").one().id
    return {"quando": _fmt(_business(days)), "closer": closer, "tipo": "online", "link": "https://meet.exemplo/nova",
            "email": "x@x.com", "quem": "lead", **extra}


def test_remarcar_reuniao(app):
    _admin, lead, old_id = _setup(app)
    sdr = login(app, "sergio")
    page = sdr.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert 'data-dialog-open="remarcar"' in page and f"/v2/crm/reunioes/{old_id}/remarcar" in page
    sdr.post(f"/v2/crm/reunioes/{old_id}/remarcar", data=_form(app))
    with app.app_context():
        old, new = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id).all()
        assert (old.status, new.status, new.rescheduled) == ("noshow_lead", "agendada", True)
        acts = V2Activity.query.filter_by(lead_id=lead.id, kind="meeting").order_by(V2Activity.id).all()
        assert acts[0].cancelled and acts[0].result_label == "No-show do potencial franqueado"
        assert not acts[1].cancelled and not acts[1].done
        assert acts[1].title == "Remarcação de reunião (1)" and acts[1].meeting_id == new.id
        opened = V2Activity.query.filter_by(lead_id=lead.id, kind="confirm", done=False, cancelled=False).all()
        assert [a.meeting_id for a in opened] == [new.id]
        saved = db.session.get(V2Lead, lead.id)
        assert (saved.sdr_stage, saved.sales_stage) == ("reuniao", "reuniao")
        assert not V2Activity.query.filter(V2Activity.lead_id == lead.id, V2Activity.title.like("Reagendar%")).count()
        new_id = new.id
    login(app, "carla").post(f"/v2/crm/reunioes/{new_id}/remarcar", data=_form(app, 5))
    with app.app_context():
        assert V2Activity.query.filter_by(lead_id=lead.id, title="Remarcação de reunião (2)").count() == 1


def test_remarcar_recusado_nao_muda_nada(app):
    admin, lead, old_id = _setup(app)
    admin.post(f"/v2/crm/reunioes/{old_id}/remarcar", data=_form(app, link="sala"))
    add_user(app, "outro", pd_role="sdr")
    login(app, "outro").post(f"/v2/crm/reunioes/{old_id}/remarcar", data=_form(app))
    with app.app_context():
        assert db.session.get(V2Meeting, old_id).status == "agendada"
        assert V2Meeting.query.filter_by(lead_id=lead.id).count() == 1
    admin.post(f"/v2/crm/reunioes/{old_id}/resultado", data={"resultado": "noshow_closer"})
    admin.post(f"/v2/crm/reunioes/{old_id}/remarcar", data=_form(app))  # já tem resultado: agenda pelo caminho normal
    with app.app_context():
        assert db.session.get(V2Meeting, old_id).status == "noshow_closer"
        assert V2Meeting.query.filter_by(lead_id=lead.id).count() == 1

"""2.0.0-alfa.249: passado o horário, a reunião também se registra pela ficha aberta no Pipeline SDR."""

from datetime import timedelta

from app.models import db
from app.v2.crm import now_br
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _focus, _setup


def test_registrar_pelo_pipeline_do_sdr_depois_do_horario(app):
    admin, lead, meeting_id = _setup(app)
    record = f'data-dialog-open="resultado-{meeting_id}"'
    listed = f'/v2/crm/leads/{lead.id}?funil=sdr#agendamento'
    with app.app_context():
        carla_id = db.session.get(V2Meeting, meeting_id).closer_id
    admin.post(f"/v2/configuracoes/usuarios/{carla_id}/acesso", data={"funcao": ["sdr", "closer"]})  # abre os dois pipelines
    carla, sergio = login(app, "carla"), login(app, "sergio")
    assert record not in _focus(admin, lead.id, "sdr")[0]  # antes do horário, segue só no Pipeline Closer
    assert listed not in admin.get("/v2/crm/atividades?funcao=sdr").get_data(as_text=True)
    with app.app_context():
        past = now_br() - timedelta(minutes=30)
        db.session.get(V2Meeting, meeting_id).starts_at = past
        V2Activity.query.filter_by(meeting_id=meeting_id, kind="meeting").one().due_at = past
        db.session.commit()
    page = _focus(sergio, lead.id, "sdr")[0]
    assert record not in page and "registrar o que aconteceu" in page  # o SDR só acompanha
    with app.app_context():  # quem é closer e SDR do lead abre a ficha no Pipeline SDR
        db.session.get(V2Lead, lead.id).sdr_id = carla_id
        db.session.commit()
    assert listed in carla.get("/v2/crm/atividades?funcao=sdr").get_data(as_text=True)
    for client in (admin, carla):
        page, focus = _focus(client, lead.id, "sdr")
        assert f'class="bp-chk" {record}' in focus  # a bolinha
        assert page.count(record) == 3 and f'id="resultado-{meeting_id}"' in page  # aviso, seção Reunião e bolinha
    carla.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "noshow_lead"})
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "noshow_lead"
    assert record not in _focus(admin, lead.id, "sdr")[0]

"""2.0.0-alfa.92: Cancelar reunião e o Pipeline Closer só com reunião de verdade."""

from app.models import db
from app.v2 import crm
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa85 import _setup


def _on_board(client, lead, board="funil-vendas"):
    return f"/v2/crm/leads/{lead.id}" in client.get(f"/v2/crm/{board}").get_data(as_text=True)


def _open_kinds(lead_id):
    return {a.kind for a in V2Activity.query.filter_by(lead_id=lead_id, done=False, cancelled=False)}


def test_cancelar_reuniao(app):
    admin, lead, meeting_id = _setup(app)
    sdr = login(app, "sergio")
    page = sdr.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert 'data-dialog-open="cancelar-reuniao"' in page and "</svg>Remarcar</button>" in page
    assert _on_board(admin, lead)
    add_user(app, "outro", pd_role="sdr")
    login(app, "outro").post(f"/v2/crm/reunioes/{meeting_id}/cancelar")
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "agendada"
    sdr.post(f"/v2/crm/reunioes/{meeting_id}/cancelar", data={"quem": "lead", "obs": "Viagem"})
    with app.app_context():
        meeting, saved = db.session.get(V2Meeting, meeting_id), db.session.get(V2Lead, lead.id)
        assert (meeting.status, meeting.note) == ("noshow_lead", "Viagem")
        assert (saved.sdr_stage, saved.sales_stage) == ("reagendar", None)
        act = V2Activity.query.filter_by(meeting_id=meeting_id, kind="meeting").one()
        assert act.cancelled and act.result_label == "No-show do potencial franqueado"
        assert not _open_kinds(lead.id) & {"meeting", "confirm"}
        assert V2Meeting.query.filter_by(lead_id=lead.id).count() == 1
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id, V2LeadEvent.text.like("%cancelada · Viagem")).count() == 1
    assert not _on_board(admin, lead) and _on_board(admin, lead, "funil-prospeccao")


def test_reuniao_agendada_nao_muda_de_etapa_pela_barra(app):
    """2.0.0-alfa.135: nem a barra de cima, nem Perdido, nem o quadro; só o resultado, Remarcar ou Cancelar da reunião."""
    admin, lead, meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=sdr").get_data(as_text=True)
    bar = page.split('class="bp-steps"')[1].split("</header>")[0]
    assert "<form" not in bar and "bp-lose" not in bar and crm.MEETING_HOLDS in bar
    for stage in ("reagendar", "retorno", "tentativa", "perdido"):
        answer = admin.post(f"/v2/crm/leads/{lead.id}/etapa", data={"etapa": stage, "motivo": crm.SDR_LOST[0]},
                            follow_redirects=True).get_data(as_text=True)
        assert crm.MEETING_HOLDS in answer
    admin.post(f"/v2/crm/leads/{lead.id}/vendas", data={"etapa": "perda", "motivo": "Desistiu do negócio"})
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "agendada"
        saved = db.session.get(V2Lead, lead.id)
        assert saved.sdr_stage == saved.sales_stage == "reuniao"
    assert _on_board(admin, lead)


def test_pipeline_closer_exige_a_atividade_da_reuniao(app):
    admin, lead, meeting_id = _setup(app)
    with app.app_context():
        act_id = V2Activity.query.filter_by(meeting_id=meeting_id, kind="meeting").one().id
    admin.post(f"/v2/crm/atividades/{act_id}/editar", data={"excluir": "1"})
    with app.app_context():
        assert not db.session.get(V2Activity, act_id).cancelled  # só sai com a reunião
        db.session.get(V2Activity, act_id).cancelled = True
        db.session.commit()
    assert not _on_board(admin, lead)
    with app.app_context():
        db.session.get(V2Activity, act_id).cancelled = False
        db.session.commit()
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu",
                                                                 "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    assert _on_board(admin, lead)  # realizada: continua com o closer até ele mover o card

"""2.0.0-alfa.94: gravação da ligação obrigatória para agendar, caixa da reunião e selo de respostas fora do resumo."""

from datetime import timedelta

from app.goals import now_br
from app.models import db
from app.v2 import crm
from app.v2.models import V2Call, V2Lead, V2Meeting

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _business, _fmt, _new_lead
from .test_v2_crm import QUAL


def _ready(app):
    closer_id = add_user(app, "carla", pd_role="closer")
    admin = login(app, "admin")
    lead = _new_lead(app, admin)
    url = f"/v2/crm/leads/{lead.id}"
    admin.post(f"{url}/etapa", data={"etapa": "tentativa"})
    admin.post(f"{url}/qualificacao", data={k: v for k, v in QUAL.items() if k != "s2_grav"})
    form = {"quando": _fmt(_business(3)), "closer": closer_id, "tipo": "online", "link": "https://meet.example.com/x",
            "email": "x@x.com"}
    return admin, lead.id, url, form


def _stage(app, lead_id):
    with app.app_context():
        return db.session.get(V2Lead, lead_id).sdr_stage


def test_sem_gravacao_nao_agenda(app):
    admin, lead_id, url, form = _ready(app)
    page = admin.get(url).get_data(as_text=True)
    assert "falta preencher <b>o link da gravação da ligação</b>" in page and "Qualificação feita</button>" not in page
    answer = admin.post(f"{url}/reuniao", data=form, follow_redirects=True).get_data(as_text=True)
    assert "Para agendar a reunião, falta preencher o link da gravação da ligação." in answer
    assert _stage(app, lead_id) == "tentativa"
    admin.post(f"{url}/qualificacao", data={"s2_grav": "gravacao"})  # não é link
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "tentativa"
    admin.post(f"{url}/qualificacao", data={"s2_grav": "https://gravacao.example.com/1"})
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "reuniao"


def test_gravacao_sem_as_respostas_tambem_nao(app):
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/qualificacao", data={"s2_grav": "https://gravacao.example.com/1", "q_atual": ""})
    with app.app_context():
        assert crm.schedule_missing(db.session.get(V2Lead, lead_id)) == "1 de 5 respostas da qualificação"
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "tentativa"


def test_ligacao_gravada_pelo_bestpipe_vale(app):
    admin, lead_id, url, form = _ready(app)
    with app.app_context():
        at = now_br() - timedelta(minutes=1)
        saved = db.session.get(V2Lead, lead_id)
        data = saved.fields()
        data["qual_at"] = now_br().strftime("%Y-%m-%dT%H:%M")
        saved.set_fields(data)
        db.session.add(V2Call(ref="g1", user_id=1, lead_id=lead_id, phone="21999990000", source="bestpipe", started_at=at,
                              created_at=at, answered=True, duration=60, status="encerrada",
                              record_url="https://audio.exemplo/1"))
        db.session.commit()
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "reuniao"


def test_caixa_da_reuniao_e_resumo(app):
    admin, lead, meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    box = page.split('id="agendamento"')[1].split("</details>")[0]
    assert "Status da reunião" in box and "Registrar o que aconteceu" not in box and "btn-primary" not in box
    assert box.count("bp-mline") == 2 and f'data-dialog-open="resultado-{meeting_id}"' in box  # data e closer; o formato subiu (alfa.101)
    summary = page.split('id="qualificacao"')[1].split("data-qual-form")[0]
    assert "de 5 respostas" not in summary
    with app.app_context():  # remarcar não pede a gravação de novo: o lead já está na etapa
        saved = db.session.get(V2Lead, lead.id)
        data = saved.fields()
        data["s2_grav"] = ""
        saved.set_fields(data)
        db.session.commit()
        closer_id = db.session.get(V2Meeting, meeting_id).closer_id
    admin.post(f"/v2/crm/reunioes/{meeting_id}/remarcar", data={
        "quando": _fmt(_business(4)), "closer": closer_id, "tipo": "online", "link": "https://meet.example.com/y",
        "email": "x@x.com"})
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "noshow_lead"
        assert db.session.get(V2Lead, lead.id).sdr_stage == "reuniao"

"""2.0.0-alfa.94: o que falta para agendar (a gravação deixou de ser exigida na alfa.134), caixa da reunião e selo de respostas fora do resumo."""

from datetime import timedelta

import pytest

from app.goals import now_br
from app.models import db
from app.v2 import crm, telefonia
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


def _call(app, lead_id, **values):
    at = now_br() - timedelta(minutes=1)
    with app.app_context():
        call = V2Call(**{**dict(ref="g0", user_id=1, lead_id=lead_id, phone="21999990000", source="bestpipe", started_at=at,
                                created_at=at, ended_at=at, answered=True, duration=60, status="encerrada"), **values})
        db.session.add(call)
        db.session.commit()
        return call.id


def test_sem_ligacao_nem_link_tambem_agenda(app):
    admin, lead_id, url, form = _ready(app)
    page = admin.get(url).get_data(as_text=True)
    section = page.split("<span>Qualificação SDR</span>")[1].split("</details>")[0]
    # 2.0.0-alfa.143: qualificação feita e sem gravação: nem aviso nem lápis
    assert "Ver qualificação" in section and "Aguardando" not in section and "Ligou por fora" not in page
    assert 'data-dialog-open="gravacao-sdr"' not in section and "Continuar qualificação" not in page
    window = page.split('id="agendar"')[1].split("</dialog>")[0]
    assert "falta preencher" not in window and "ganho do SDR" not in window
    admin.post(f"{url}/qualificacao", data={"s2_grav": "gravacao"})  # não é link: não grava
    with app.app_context():
        assert not db.session.get(V2Lead, lead_id).fields().get("s2_grav")
    admin.post(f"{url}/reuniao", data=form)  # 2.0.0-alfa.134: a gravação não impede o agendamento
    assert _stage(app, lead_id) == "reuniao"


@pytest.mark.parametrize("values,text", [
    (dict(status="falando", answered=False, duration=0, ended_at=None), "Ligação em andamento: a gravação entra ao desligar"),
    (dict(), "Gravação carregando: fica disponível em alguns minutos")])
def test_ligacao_da_api4com_sem_gravacao_ainda_agenda(app, values, text):
    admin, lead_id, url, form = _ready(app)
    call_id = _call(app, lead_id, **values)
    page = admin.get(url).get_data(as_text=True)
    assert "falta preencher" not in page and "Aguardando a gravação" not in page
    assert text in page and f'data-rec-wait="/v2/crm/ligacoes/{call_id}/estado"' in page
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "reuniao"


def test_gravacao_que_nao_veio(app):
    admin, lead_id, url, _form = _ready(app)
    call_id = _call(app, lead_id)
    with app.app_context():
        call = db.session.get(V2Call, call_id)
        assert telefonia.record_state(call) == "espera"
        call.ended_at = now_br() - timedelta(hours=5)
        assert telefonia.record_state(call) == "sem"
        call.record_url = "https://audio.exemplo/1"
        assert telefonia.record_state(call) == "pronta"
        call.ended_at = now_br()
        assert telefonia.record_state(call) == "recente"
    assert admin.get(f"/v2/crm/ligacoes/{call_id}/estado").get_json()["record"] is None


def test_agendar_nao_exige_a_qualificacao(app):
    """2.0.0-alfa.152: agenda sem nenhuma resposta; depois, o SDR ainda consegue preencher pela ficha."""
    admin, lead_id, url, form = _ready(app)
    with app.app_context():
        saved = db.session.get(V2Lead, lead_id)
        saved.set_fields({})
        db.session.commit()
        assert crm.qual_missing(saved) == 5
    assert "Preencher qualificação" not in admin.get(url).get_data(as_text=True)
    admin.post(f"{url}/reuniao", data=form)
    assert _stage(app, lead_id) == "reuniao"
    assert "Preencher qualificação" in admin.get(f"{url}?funil=sdr").get_data(as_text=True)
    closer = login(app, "carla").get(f"{url}?funil=vendas").get_data(as_text=True)
    assert "<span>Aguardando</span>" in closer and "Preencher qualificação" not in closer
    admin.post(f"{url}/qualificacao", data={k: v for k, v in QUAL.items() if k != "s2_grav"})
    page = admin.get(f"{url}?funil=sdr").get_data(as_text=True)
    assert "Preencher qualificação" not in page and "Ver qualificação" in page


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
    assert box.count("bp-mline") == 3 and f'data-dialog-open="resultado-{meeting_id}"' in box  # data, sala (alfa.243) e closer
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
        "email": "x@x.com", "quem": "lead"})
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "noshow_lead"
        assert db.session.get(V2Lead, lead.id).sdr_stage == "reuniao"

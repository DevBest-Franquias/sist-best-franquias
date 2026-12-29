"""2.0.0-alfa.166: Reenviar mensagem embaixo do status e o status Não existe (telefone sem WhatsApp)."""

from datetime import timedelta

from app.goals import now_br
from app.models import db
from app.v2 import atividades as at
from app.v2.models import V2Activity, V2Lead, V2LeadEvent

from .conftest import login
from .test_v2_ajustes_alfa87 import _act, _expire, _stage, _waiting
from .test_v2_atividades import add_user


def _post(client, lead_id, act_id, **extra):
    return client.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id, **extra}, headers={"X-Modal-Form": "1"})


def _status(client, act_id, status):
    client.post(f"/v2/crm/atividades/{act_id}/resposta", data={"status": status})


def test_reenviar_nao_renova_o_prazo(app):
    sdr, lead_id, act_id = _waiting(app)
    sdr.get(f"/v2/crm/leads/{lead_id}")
    assert "errors" in _post(sdr, lead_id, act_id, reenviar="1").get_json()  # ainda não saiu nenhuma
    assert "Reenviar mensagem" not in sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    _post(sdr, lead_id, act_id)
    before = _act(app, act_id)
    for where in (f"/v2/crm/leads/{lead_id}", "/v2/crm/atividades"):
        page = sdr.get(where).get_data(as_text=True)
        assert "Reenviar mensagem" in page and '<option value="nao_existe" >Não existe</option>' in page
    answer = _post(sdr, lead_id, act_id, reenviar="1").get_json()
    assert answer["whatsapp"].startswith("https://wa.me/55")
    assert _act(app, act_id) == before
    with app.app_context():
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead_id, V2LeadEvent.text.like("WhatsApp reenviado:%")).count() == 1
    add_user(app, "sonia", pd_role="sdr")
    assert _post(login(app, "sonia"), lead_id, act_id, reenviar="1").status_code in (302, 403, 404)


def test_nao_existe_para_o_prazo(app):
    sdr, lead_id, act_id = _waiting(app)
    _post(sdr, lead_id, act_id)
    _status(sdr, act_id, "nao_existe")
    page = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "bp-reply is-nao_existe" in page and "Este telefone não tem WhatsApp" in page and "Reenviar mensagem" in page
    assert "Enviar mensagem</button>" not in page
    _expire(app, act_id)
    assert _stage(app, lead_id)[0] == "retorno" and _act(app, act_id)[3]  # não vai para Perdido como sem resposta
    # telefone corrigido: reenviar volta a contar, com prazo novo
    _post(sdr, lead_id, act_id, reenviar="1")
    wait_from, replied, due, is_open = _act(app, act_id)
    assert wait_from and replied is None and is_open and due > now_br() + timedelta(days=1)
    with app.app_context():
        assert at.reply_status(db.session.get(V2Activity, act_id)) == "aguardando"
    _status(sdr, act_id, "nao_existe")
    _status(sdr, act_id, "respondido")
    with app.app_context():
        assert at.reply_status(db.session.get(V2Activity, act_id)) == "respondido"


def test_reenviar_na_tentativa_usa_a_mesma_mensagem(app):
    """O envio liberado pela T2 conclui e abre "Mensagem enviada"; o reenvio sai por ela, mesmo com o WhatsApp travado."""
    sdr, lead_id, act_id = _waiting(app)
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        lead.sdr_stage = "tentativa"
        db.session.get(V2Activity, act_id).kind = "wa_send"
        db.session.commit()
    _post(sdr, lead_id, act_id)
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        wait = V2Activity.query.filter_by(lead_id=lead_id, kind="wa_wait").one()
        assert at.template_for(wait, lead).key == "t1"
        wait_id = wait.id
    assert "whatsapp" in _post(sdr, lead_id, wait_id, reenviar="1").get_json()
    _status(sdr, wait_id, "nao_existe")
    _expire(app, wait_id)
    assert _stage(app, lead_id)[0] == "tentativa"

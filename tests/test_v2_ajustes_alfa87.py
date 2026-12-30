"""2.0.0-alfa.87: mensagem enviada fica Aguardando resposta (2 dias úteis) ou Respondido; Ganho só em Assinatura e
pagamento."""

from datetime import timedelta

from app.models import db
from app.v2 import atividades as at
from app.v2 import crm
from app.v2.crm import now_br
from app.v2.models import V2Activity, V2Lead

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _new_lead, _open, add_user
from .test_v2_crm import QUAL


def _waiting(app, name="sergio"):
    """Lead em Retorno de contato, com uma mensagem agendada para o SDR."""
    sdr_id = add_user(app, name, pd_role="sdr")
    sdr = login(app, name)
    lead = _new_lead(app, sdr)
    with app.app_context():
        row = db.session.get(V2Lead, lead.id)
        row.sdr_stage = "retorno"
        act = at.create(row, "whatsapp", "Mandar material", now_br() + timedelta(hours=1), sdr_id, sdr_id, fit=False)
        db.session.commit()
        return sdr, lead.id, act.id


def _act(app, act_id):
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        return act.wait_from, act.replied_at, act.due_at, act.is_open


def _expire(app, act_id):
    with app.app_context():
        db.session.get(V2Activity, act_id).due_at = now_br() - timedelta(minutes=1)
        db.session.commit()
        at.expire_whatsapp()


def _stage(app, lead_id):
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        return lead.sdr_stage, lead.lost_reason


def test_mensagem_enviada_fica_aguardando_e_vai_para_perdido(app):
    sdr, lead_id, act_id = _waiting(app)
    url = f"/v2/crm/leads/{lead_id}"
    page = sdr.get(url).get_data(as_text=True)
    assert "Enviar mensagem</button>" in page and "Aguardando resposta" not in page
    sdr.post(f"{url}/whatsapp", data={"atividade": act_id})
    wait_from, replied, due, is_open = _act(app, act_id)
    assert wait_from and replied is None and is_open and due > now_br() + timedelta(days=1)
    for where in (url, "/v2/crm/atividades"):
        page = sdr.get(where).get_data(as_text=True)
        assert f"/v2/crm/atividades/{act_id}/resposta" in page and "Resposta até" in page
        assert "mude o status para &#34;Respondido&#34;" in page and "automaticamente para Perdido" in page
        assert "Enviar mensagem</button>" not in page
    # reenviar ou reagendar não renova o prazo
    sdr.post(f"{url}/whatsapp", data={"atividade": act_id})
    sdr.post(f"/v2/crm/atividades/{act_id}/editar", data={"tipo": "whatsapp", "titulo": "x",
                                                          "quando": (due + timedelta(days=7)).strftime("%Y-%m-%dT10:00")})
    assert _act(app, act_id)[2] == due
    _expire(app, act_id)
    assert _stage(app, lead_id) == ("perdido", "Não atende / sem retorno")
    assert not _act(app, act_id)[3]


def test_respondido_para_o_prazo(app):
    sdr, lead_id, act_id = _waiting(app)
    status = f"/v2/crm/atividades/{act_id}/resposta"
    sdr.post(status, data={"status": "respondido"})
    assert _act(app, act_id)[1] is None  # nada enviado ainda
    sdr.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id})
    add_user(app, "sonia", pd_role="sdr")
    assert login(app, "sonia").post(status, data={"status": "respondido"}).status_code in (302, 403, 404)
    assert _act(app, act_id)[1] is None  # outra pessoa não muda
    sdr.post(status, data={"status": "respondido"})
    assert _act(app, act_id)[1] is not None
    _expire(app, act_id)
    assert _stage(app, lead_id)[0] == "retorno" and _act(app, act_id)[3]
    page = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    foco = page.split('id="foco"')[1]
    assert "is-respondido" in foco and "Enviar mensagem</button>" not in foco  # 2.0.0-alfa.246: já respondeu
    sdr.post(f"/v2/crm/atividades/{act_id}/concluir", data={**QUAL, "resultado": "sem_interesse"})
    assert _stage(app, lead_id) == ("perdido", "Sem interesse no momento")


def test_com_reuniao_marcada_nao_perde_o_lead(app):
    admin, lead, _ = _setup(app)
    confirm = [a for a in _open(app, lead.id) if a.kind == "confirm"][0]
    admin.post(f"/v2/crm/leads/{lead.id}/whatsapp", data={"atividade": confirm.id})
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=sdr").get_data(as_text=True)
    # só o link confirma: sem a lista de status, com o reenvio (2.0.0-alfa.167)
    assert "Aguardando confirmação" in page and "Aguardando resposta" not in page and "Reenviar mensagem" in page
    assert "automaticamente para Perdido" not in page
    _expire(app, confirm.id)
    assert _stage(app, lead.id)[0] == "reuniao" and _act(app, confirm.id)[3]


def test_ganho_so_em_assinatura_e_pagamento(app):
    admin, lead, meeting_id = _setup(app)
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu",
                                                                 "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    url = f"/v2/crm/leads/{lead.id}?funil=vendas"
    assert crm.SALES_LABEL["assinatura"] == "Assinatura e pagamento"
    for stage in ("reuniao", "cof", "apto_cfe", "alinhamentos", "assinatura"):
        with app.app_context():
            db.session.get(V2Lead, lead.id).sales_stage = stage
            db.session.commit()
        page = admin.get(url).get_data(as_text=True)
        assert "Assinatura e pagamento" in page
        assert ('data-dialog-open="ganho"' in page) == (stage == "assinatura"), stage
        assert 'data-dialog-open="perdido"' in page

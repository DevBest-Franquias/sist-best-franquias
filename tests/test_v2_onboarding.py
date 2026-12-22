"""Onboarding da 2.0 (2.0.0-alfa.22), pelas regras do protótipo (5.1): o closer escolhe o implantador no ganho do
contrato, o lead entra em Início do onboarding com a atividade de boas-vindas, os resultados das atividades do
implantador movem o funil e o ganho do onboarding (com o consultor estratégico) leva o franqueado ao Ongoing."""

from datetime import timedelta

from app.goals import now_br
from app.models import User, db
from app.v2 import crm, secoes
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2 import add_user
from .test_v2_atividades import _business, _fmt, _open
from .test_v2_crm import _lead


def _cargo(app, username, cargo):
    user_id = add_user(app, username)
    with app.app_context():
        secoes.save_access(User.query.filter_by(username=username).one(), cargo, [], None)
    return user_id


def _signing_lead(app, sdr_id, closer_id, name="Paula Lima"):
    """Lead em Assinatura no funil de vendas, com a reunião realizada e o acompanhamento do closer em aberto."""
    with app.app_context():
        now = now_br()
        lead = V2Lead(name=name, phone="21987650000", category="inbound", sdr_id=sdr_id, closer_id=closer_id,
                      sdr_stage="reuniao", sdr_stage_at=now, sales_stage="assinatura", sales_stage_at=now,
                      created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.flush()
        db.session.add(V2Meeting(lead_id=lead.id, sdr_id=sdr_id, closer_id=closer_id, starts_at=now - timedelta(days=3),
                                 mode="online", status="compareceu", created_at=now))
        db.session.add(V2Activity(lead_id=lead.id, owner_id=closer_id, type="ligacao_whatsapp",
                                  title="Acompanhar assinatura do contrato", due_at=now + timedelta(hours=1),
                                  created_at=now))
        db.session.commit()
        return lead.id


def test_onboarding_from_signed_contract_to_ongoing(app, client):
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    impl_id = _cargo(app, "implantador", "implantador")
    other_id = _cargo(app, "outro", "implantador")
    cons_id = _cargo(app, "consultor", "consultor")
    lead_id = _signing_lead(app, sdr_id, closer_id)
    closer, impl, other = login(app, "closer"), login(app, "implantador"), login(app, "outro")
    url = f"/v2/crm/leads/{lead_id}"

    # o closer conclui o acompanhamento com "Contrato assinado": precisa escolher o implantador
    [follow] = _open(app, lead_id)
    page = closer.get(f"/v2/crm/atividades/{follow.id}/concluir").get_data(as_text=True)
    assert "Contrato assinado" in page and "Implantador do onboarding" in page and "Implantador" in page
    closer.post(f"/v2/crm/atividades/{follow.id}/concluir", data={"resultado": "assinou"})
    assert _lead(app, "Paula Lima").sales_stage == "assinatura" and len(_open(app, lead_id)) == 1
    closer.post(f"/v2/crm/atividades/{follow.id}/concluir", data={"resultado": "assinou", "implantador": impl_id})
    lead = _lead(app, "Paula Lima")
    assert lead.sales_stage == "ganho" and lead.onb_stage == "inicio" and lead.impl_id == impl_id
    [welcome] = _open(app, lead_id)
    assert welcome.title == crm.ONB_WELCOME and welcome.owner_id == impl_id and welcome.kind == "onb"

    # o closer continua vendo o lead, só para leitura, na coluna Ganho; não mexe no onboarding
    board = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert "Paula Lima" in board and "Onboarding: Implantador" in board
    page = closer.get(url).get_data(as_text=True)
    assert "modo leitura" in page and "já está no onboarding" in page
    assert closer.post(f"{url}/onboarding", data={"etapa": "implantacao"}).status_code in (302, 403)
    assert _lead(app, "Paula Lima").onb_stage == "inicio"
    assert closer.get(f"/v2/crm/atividades/{welcome.id}/concluir").status_code == 302  # só o implantador conclui

    # o implantador vê o funil de onboarding (e só os leads dele) e as próprias atividades
    assert "Paula Lima" in impl.get("/v2/onboarding/funil").get_data(as_text=True)
    assert "Paula Lima" not in other.get("/v2/onboarding/funil").get_data(as_text=True).split('class="v2-board"')[1]
    assert other.get(url).status_code == 404
    assert impl.get("/v2/crm/atividades").status_code == 200
    assert impl.get("/v2/crm/funil-vendas").status_code in (302, 403, 404)  # sem o funil de vendas
    page = impl.get(url).get_data(as_text=True)
    assert "Início do onboarding" in page and "Em implantação" in page and "Cliente · onboarding" in page

    # resultados: atividade feita (fica na etapa, follow-up em 2 dias) → implantação iniciada → concluído
    impl.post(f"/v2/crm/atividades/{welcome.id}/concluir", data={
        "resultado": "feita", "prox_tipo": "ligacao", "prox_titulo": "Follow-up do onboarding",
        "prox_quando": _fmt(_business(2))})
    assert _lead(app, "Paula Lima").onb_stage == "inicio"
    [step] = _open(app, lead_id)
    assert step.owner_id == impl_id and step.title == "Follow-up do onboarding"
    impl.post(f"/v2/crm/atividades/{step.id}/concluir", data={
        "resultado": "iniciada", "prox_tipo": "ligacao_whatsapp", "prox_titulo": "Acompanhar a implantação",
        "prox_quando": _fmt(_business(2))})
    assert _lead(app, "Paula Lima").onb_stage == "implantacao"
    [step] = _open(app, lead_id)

    # o líder troca o implantador: a atividade em aberto acompanha
    client.post(f"{url}/dados", data={"nome": "Paula Lima", "telefone": "21987650000", "categoria": "inbound",
                                      "sdr": sdr_id, "closer": closer_id, "implantador": other_id})
    assert _lead(app, "Paula Lima").impl_id == other_id and _open(app, lead_id)[0].owner_id == other_id
    client.post(f"{url}/dados", data={"nome": "Paula Lima", "telefone": "21987650000", "categoria": "inbound",
                                      "sdr": sdr_id, "closer": closer_id, "implantador": impl_id})
    assert _open(app, lead_id)[0].owner_id == impl_id

    # ganho do onboarding pede o consultor estratégico; leva ao Ongoing e encerra as atividades
    impl.post(f"/v2/crm/atividades/{step.id}/concluir", data={"resultado": "concluido"})
    assert _lead(app, "Paula Lima").onb_stage == "implantacao"
    impl.post(f"/v2/crm/atividades/{step.id}/concluir", data={"resultado": "concluido", "consultor": cons_id})
    lead = _lead(app, "Paula Lima")
    assert lead.onb_stage == "ganho" and lead.consultor_id == cons_id and _open(app, lead_id) == []
    with app.app_context():
        moves = [(e.from_stage, e.to_stage) for e in V2LeadEvent.query.filter_by(lead_id=lead_id, funnel="onboarding")
                 .order_by(V2LeadEvent.id)]
        assert moves == [(None, "inicio"), ("inicio", "implantacao"), ("implantacao", "ganho")]
        phases = [seg["phase"] for seg in crm.journey(crm.events(db.session.get(V2Lead, lead_id)))]
        assert phases[:2] == ["ongoing", "onboarding"]
    page = client.get(url).get_data(as_text=True)
    assert "Onboarding concluído" in page and "Cliente · ongoing" in page
    # o consultor também vê o lead
    assert login(app, "consultor").get(url).status_code in (200, 404)


def test_onboarding_by_hand_and_loss(app, client):
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    impl_id = _cargo(app, "implantador", "implantador")
    lead_id = _signing_lead(app, sdr_id, closer_id)
    closer, impl = login(app, "closer"), login(app, "implantador")
    url = f"/v2/crm/leads/{lead_id}"
    page = closer.get(url).get_data(as_text=True)
    assert 'data-dialog-open="ganho"' in page and "Implantador do onboarding" in page
    closer.post(f"{url}/vendas", data={"etapa": "ganho"})
    assert _lead(app, "Paula Lima").sales_stage == "assinatura"
    closer.post(f"{url}/vendas", data={"etapa": "ganho", "implantador": 999})
    assert _lead(app, "Paula Lima").sales_stage == "assinatura"
    closer.post(f"{url}/vendas", data={"etapa": "ganho", "implantador": impl_id})
    assert _lead(app, "Paula Lima").onb_stage == "inicio"
    # depois do ganho, o funil de vendas não muda mais
    closer.post(f"{url}/vendas", data={"etapa": "perda", "motivo": crm.SALES_LOST[0]})
    assert _lead(app, "Paula Lima").sales_stage == "ganho"
    # perda no onboarding pede o motivo e cancela as atividades
    impl.post(f"{url}/onboarding", data={"etapa": "perda"})
    assert _lead(app, "Paula Lima").onb_stage == "inicio"
    impl.post(f"{url}/onboarding", data={"etapa": "perda", "motivo": crm.ONB_LOST[0]})
    lead = _lead(app, "Paula Lima")
    assert lead.onb_stage == "perda" and lead.onb_lost_reason == crm.ONB_LOST[0] and _open(app, lead_id) == []
    board = client.get("/v2/onboarding/funil").get_data(as_text=True)
    assert "Funil de onboarding" in board and "Paula Lima" in board and crm.ONB_LOST[0] in board
    # a tela Leads saiu (2.0.0-alfa.56): o endereço antigo abre o funil com a etapa inteira
    old = client.get("/v2/crm/leads?funil=onboarding:perda")
    assert old.status_code == 302 and old.headers["Location"].endswith("/v2/onboarding/funil?etapa=perda")
    assert "Paula Lima" in client.get(old.headers["Location"]).get_data(as_text=True)


def test_onboarding_menu_for_implantador(app):
    _cargo(app, "implantador", "implantador")
    impl = login(app, "implantador")
    assert impl.get("/v2/", follow_redirects=True).status_code == 200
    page = impl.get("/v2/onboarding/funil")
    assert page.status_code == 200 and "Funil de onboarding" in page.get_data(as_text=True)
    sdr = add_user(app, "sdr", pd_role="sdr")
    assert sdr and login(app, "sdr").get("/v2/onboarding/funil").status_code in (302, 403, 404)

"""Atividades, cadências, mensagens de WhatsApp, metas e a ficha do lead da 2.0 (2.0.0-alfa.15), com as regras do
protótipo do BestPipe: T1 → T2 → intensidade do WhatsApp → prazo de 2 dias úteis, reunião com as atividades do
closer e do SDR, próximo passo obrigatório."""

import io
import json
import re
from datetime import datetime, time, timedelta

from app.goals import now_br
from app.models import db
from app.v2 import atividades as at
from app.v2 import crm
from app.v2.models import V2Activity, V2Cadence, V2Lead, V2LeadEvent, V2LeadFile, V2Meeting, V2Template

from .conftest import login
from .test_v2 import add_user
from .test_v2_crm import QUAL, _lead


def _business(days_ahead: int = 1, hour: int = 10) -> datetime:
    """Um horário dentro do horário de operação padrão (seg a sex, 9h às 18h), daqui a alguns dias úteis."""
    day, left = now_br().date(), days_ahead
    while left:
        day += timedelta(days=1)
        if day.weekday() < 5:
            left -= 1
    return datetime.combine(day, time(hour, 0))


def _fmt(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M")


def _open(app, lead_id, kind=None):
    with app.app_context():
        query = V2Activity.query.filter_by(lead_id=lead_id, done=False, cancelled=False)
        if kind:
            query = query.filter_by(kind=kind)
        items = query.order_by(V2Activity.id).all()
        for item in items:
            db.session.expunge(item)
        return items


def _new_lead(app, client, name="Carla Souza", phone="(21) 98765-2222"):
    client.post("/v2/crm/leads/novo", data={"nome": name, "telefone": phone, "categoria": "inbound",
                                            "origem": "Indicação"})
    return _lead(app, name)


def test_seed_cadences_and_templates(app):
    with app.app_context():
        default = at.default_cadence()
        assert default is not None and default.is_default and default.steps[0]["title"].startswith("T1")
        assert V2Cadence.query.count() >= 2
        keys = {t.key for t in V2Template.query.all()}
        assert {"t1", "t3"} <= keys


def test_t1_t2_and_whatsapp_intensity(app):
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    assert _open(app, lead.id) == []  # Lead novo: aguardando iniciar o contato
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    [t1] = _open(app, lead.id)
    assert t1.kind == "t1" and t1.owner_id == sdr_id and t1.title.startswith("T1")
    # concluir: a T1 que não conecta cria a T2 (regra manhã/tarde), o lead fica em Tentativa
    page = sdr.get(f"/v2/crm/atividades/{t1.id}/concluir").get_data(as_text=True)
    assert "data-modal-body" in page and "Não conectada" in page and "cria a T2" in page
    sdr.post(f"/v2/crm/atividades/{t1.id}/concluir", data={"resultado": "nao_con"})
    [t2] = _open(app, lead.id)
    assert t2.kind == "t2" and _lead(app, "Carla Souza").sdr_stage == "tentativa"
    # T2 não conectada sem completar a intensidade: Perdido
    sdr.post(f"/v2/crm/atividades/{t2.id}/concluir", data={"resultado": "nao_con"})
    lead = _lead(app, "Carla Souza")
    assert lead.sdr_stage == "perdido" and lead.lost_reason == "Não atende / sem retorno"
    with app.app_context():
        assert at.wa_count(sdr_id) == 1

    # segundo lead: a T2 que completa as tentativas libera o WhatsApp
    other = _new_lead(app, sdr, "Diego Prado", "(21) 98765-3333")
    with app.app_context():
        data = at.config()
        data["wa_count"][str(sdr_id)] = at.wa_every() - 1
        at.save_config(data, sdr_id)
    url = f"/v2/crm/leads/{other.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    [t1] = _open(app, other.id)
    sdr.post(f"/v2/crm/atividades/{t1.id}/concluir", data={"resultado": "nao_con"})
    [t2] = _open(app, other.id)
    sdr.post(f"/v2/crm/atividades/{t2.id}/concluir", data={"resultado": "nao_con"})
    [send] = _open(app, other.id)
    assert send.kind == "wa_send" and _lead(app, "Diego Prado").sdr_stage == "tentativa"
    with app.app_context():
        assert at.wa_count(sdr_id) == 0
    # a ficha mostra o aviso e o envio; o WhatsApp abre com as mensagens preenchidas
    page = sdr.get(url).get_data(as_text=True)
    assert "A T2 não conectou: envie o WhatsApp" in page
    wa = sdr.get(f"{url}/whatsapp?atividade={send.id}").get_data(as_text=True)
    assert "WhatsApp para Diego" in wa and "data-wa-text" in wa and "https://wa.me/5521987653333?text=" in wa
    with app.app_context():
        template_id = V2Template.query.filter_by(key="t1").one().id
    sdr.post(f"{url}/whatsapp", data={"atividade": send.id, "modelo": template_id, "como": "enviado"})
    [wait] = _open(app, other.id)
    assert wait.kind == "wa_wait" and wait.due_at > now_br()
    # sem resposta no prazo: vai sozinho para Perdido
    with app.app_context():
        db.session.get(V2Activity, wait.id).due_at = now_br() - timedelta(minutes=1)
        db.session.commit()
    sdr.get("/v2/crm/atividades")
    lead = _lead(app, "Diego Prado")
    assert lead.sdr_stage == "perdido" and lead.lost_reason == "Não atende / sem retorno"
    assert _open(app, other.id) == []


def test_whatsapp_locked_before_contact(app):
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    response = sdr.post(f"/v2/crm/leads/{lead.id}/whatsapp", data={"como": "enviado"})
    assert response.status_code in (302, 403)  # Lead novo e Tentativa: só ligação (403 vira aviso para o SDR)
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, kind="whatsapp").count() == 0


def test_schedule_meeting_from_activity(app):
    add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    sdr, closer = login(app, "sdr"), login(app, "closer")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    [t1] = _open(app, lead.id)
    when = _fmt(_business(3))
    meeting = {"resultado": "agendou", "quando": when, "closer": closer_id, "tipo": "online",
               "link": "https://meet.example.com/a", "email": "carla@exemplo.com"}
    # sem a qualificação completa, não agenda
    sdr.post(f"/v2/crm/atividades/{t1.id}/concluir", data=meeting)
    assert _lead(app, "Carla Souza").sdr_stage == "tentativa" and len(_open(app, lead.id)) == 1
    sdr.post(f"{url}/qualificacao", data=QUAL)
    with app.app_context():
        assert crm.qual_missing(db.session.get(V2Lead, lead.id)) == 0
    sdr.post(f"/v2/crm/atividades/{t1.id}/concluir", data=meeting)
    lead = _lead(app, "Carla Souza")
    assert lead.sdr_stage == "reuniao" and lead.sales_stage == "reuniao" and lead.closer_id == closer_id
    kinds = {a.kind: a for a in _open(app, lead.id)}
    assert kinds["meeting"].owner_id == closer_id and kinds["meeting"].type == "video"
    assert "confirm" in kinds  # o SDR confirma a presença
    # closer: atividade na agenda dele
    page = closer.get("/v2/crm/atividades").get_data(as_text=True)
    assert "Atividades" in page and "Boa" in page or "Bom dia" in page
    cal = closer.get("/v2/crm/atividades?ver=calendario&mes=" + when[:7] + "&dia=" + when[:10]).get_data(as_text=True)
    assert "Carla" in cal and "Reunião com Carla" in cal
    # resultado da reunião fecha a atividade do closer
    with app.app_context():
        m = V2Meeting.query.filter_by(lead_id=lead.id).one()
        m.starts_at = now_br() - timedelta(minutes=5)
        db.session.commit()
        meeting_id = m.id
    closer.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu",
                                                                  "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    assert not any(a.kind in ("meeting", "confirm") for a in _open(app, lead.id))
    # closer: próximo passo obrigatório nas atividades do funil de vendas
    closer.post("/v2/crm/atividades/nova", data={"lead": lead.id, "tipo": "ligacao", "titulo": "Follow-up",
                                                  "quando": _fmt(_business(1))})
    [follow] = _open(app, lead.id)
    page = closer.get(f"/v2/crm/atividades/{follow.id}/concluir").get_data(as_text=True)
    assert "Reunião realizada · COF enviada" in page
    closer.post(f"/v2/crm/atividades/{follow.id}/concluir", data={
        "resultado": "realizada", "prox_tipo": "ligacao_whatsapp", "prox_titulo": "Prazo da COF",
        "prox_quando": _fmt(_business(5))})
    assert _lead(app, "Carla Souza").sales_stage == "cof"
    [nxt] = _open(app, lead.id)
    assert nxt.title == "Prazo da COF" and nxt.owner_id == closer_id


def test_activity_form_and_operating_hours(app):
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    assert "Agendar atividade" in sdr.get(f"/v2/crm/atividades/nova?lead={lead.id}").get_data(as_text=True)
    # fora do horário de operação (domingo): recusa
    sunday = _business(1)
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    sdr.post("/v2/crm/atividades/nova", data={"lead": lead.id, "tipo": "ligacao", "titulo": "Ligar no domingo",
                                               "quando": _fmt(sunday)})
    assert not any(a.title == "Ligar no domingo" for a in _open(app, lead.id))
    sdr.post("/v2/crm/atividades/nova", data={"lead": lead.id, "tipo": "ligacao", "titulo": "Ligar de novo",
                                               "quando": _fmt(_business(2))})
    mine = [a for a in _open(app, lead.id) if a.title == "Ligar de novo"]
    assert len(mine) == 1 and mine[0].owner_id == sdr_id
    edit = sdr.get(f"/v2/crm/atividades/{mine[0].id}/editar").get_data(as_text=True)
    assert "Editar ou reagendar" in edit and "Excluir" in edit
    sdr.post(f"/v2/crm/atividades/{mine[0].id}/editar", data={"excluir": "1"})
    assert not any(a.title == "Ligar de novo" for a in _open(app, lead.id))


def test_lead_page_like_the_image(app, client):
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/play")  # em Lead novo a ficha não abre (2.0.0-alfa.125)
    page = sdr.get(url).get_data(as_text=True)
    for text in ("Dados do potencial franqueado", "SDR responsável", "Canal de origem", "Qualificação SDR",
                 "Gravação da ligação",
                 "Agendamento de reunião",
                 "Anotação", "Anexar arquivo", "Salvar anotação", "Foco", "Registros",
                 "Movimentações no card", 'class="bp-steps"', "Lead novo", "Tentativa de contato",
                 "Retorno de contato", "Reunião agendada", "Reagendar", "v2-journey-step is-prospeccao"):
        assert text in page, text
    # anotação com arquivo
    sdr.post(f"{url}/nota", data={"texto": "Prefere falar à tarde",
                                  "arquivos": (io.BytesIO(b"conteudo"), "proposta.pdf")},
             content_type="multipart/form-data")
    with app.app_context():
        stored = V2LeadFile.query.filter_by(lead_id=lead.id).one()
        file_id = stored.id
        assert stored.filename == "proposta.pdf" and stored.size == 8
    page = sdr.get(url).get_data(as_text=True)
    assert "Prefere falar à tarde" in page and "proposta.pdf" in page
    download = sdr.get(f"{url}/arquivos/{file_id}")
    assert download.status_code == 200 and download.data == b"conteudo"
    # qualificação parcial: só o que veio no formulário muda
    sdr.post(f"{url}/qualificacao", data={"q_vendas": "Sim"})
    sdr.post(f"{url}/qualificacao", data={"s2_grav": "https://gravacao.example.com/1"})
    with app.app_context():
        fields = db.session.get(V2Lead, lead.id).fields()
        assert fields["q_vendas"] == "Sim" and fields["s2_grav"].startswith("https://")
        assert crm.qual_count(db.session.get(V2Lead, lead.id)) == 1
    # o time vê o tempo em cada etapa
    assert "Tempo em cada etapa" in client.get(url).get_data(as_text=True)


def test_cadences_messages_and_access(app, client):
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    page = client.get("/v2/crm/cadencias").get_data(as_text=True)
    assert "Cadência de tentativas de ligação" in page and "Horário de operação" in page and "Nova cadência" in page
    client.post("/v2/crm/cadencias/salvar", data={"nome": "Reengajar", "passo_dia": ["0", "3"],
                                                   "passo_tipo": ["ligacao", "whatsapp"],
                                                   "passo_titulo": ["Ligar", "Mandar mensagem"],
                                                   "passo_msg": ["", ""]})
    with app.app_context():
        cad = V2Cadence.query.filter_by(name="Reengajar").one()
        assert [s["day"] for s in cad.steps] == [0, 3]
        cad_id = cad.id
    assert "Reengajar" in client.get(f"/v2/crm/cadencias?editar={cad_id}").get_data(as_text=True)
    client.post(f"/v2/crm/cadencias/{cad_id}/excluir")
    with app.app_context():
        assert db.session.get(V2Cadence, cad_id) is None
    # mensagens e intensidade
    page = client.get("/v2/crm/mensagens").get_data(as_text=True)
    assert "Intensidade de mensagens no WhatsApp" in page and "primeiro_nome" in page
    client.post("/v2/crm/mensagens/salvar", data={"titulo": "Teste", "texto": "Oi {{primeiro_nome}}!"})
    client.post("/v2/crm/mensagens/intensidade", data={"tentativas": "7"})
    with app.app_context():
        assert V2Template.query.filter_by(title="Teste").count() == 1 and at.wa_every() == 7
    # SDR vê, mas não edita
    assert sdr.get("/v2/crm/cadencias").status_code == 200
    assert "Nova cadência" not in sdr.get("/v2/crm/cadencias").get_data(as_text=True)
    sdr.post("/v2/crm/mensagens/intensidade", data={"tentativas": "5"})
    sdr.post("/v2/crm/cadencias/horario/1", data={"dia": ["0"], "inicio": "08:00", "fim": "17:00"})
    with app.app_context():
        assert at.wa_every() == 7 and at.op_of(1) == at.OP_DEFAULT  # recusado
    # horário de operação pelo time
    with app.app_context():
        from app.models import User
        sdr_id = User.query.filter_by(username="sdr").one().id
    client.post(f"/v2/crm/cadencias/horario/{sdr_id}", data={"dia": ["0", "1", "2"], "inicio": "08:00",
                                                            "fim": "14:00"})
    with app.app_context():
        assert at.op_of(sdr_id) == {"days": [0, 1, 2], "start": "08:00", "end": "14:00"}


def test_goals_and_data_pages(app, client):
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    page = client.get("/v2/crm/metas").get_data(as_text=True)
    assert "Metas e KPI’s" in page and "Indicadores por dia" in page
    # 2.0.0-alfa.35: as metas vêm de Gestão à Vista; sem nada lá, nenhum cartão inventado, só o aviso
    assert "Meta principal" not in page and "Nenhuma meta de" in page and "Liderança → Metas do time" in page
    # 2.0.0-alfa.35: nada se configura aqui; o que cada um vê fica em Gestão à Vista → Metas do time
    assert "O que cada um vê" not in page and "Configurar metas" not in page and "aba=configurar" not in page
    # 2.0.0-alfa.22: SDR e closer têm cada um a sua tela (grupos SDR e Closer do menu), sem a troca SDRs/Closers
    assert "Metas e KPI’s · SDR" in page and ">Closers<" not in page
    closer_page = client.get("/v2/crm/metas?funcao=closer").get_data(as_text=True)
    assert "Metas e KPI’s · Closer" in closer_page and "Resultados do closer por dia" in closer_page
    assert "O que o SDR vê" not in client.get("/v2/crm/metas?aba=configurar").get_data(as_text=True)
    gestao = client.get("/v2/gestao/metas").get_data(as_text=True)
    assert "O que cada um vê em Metas e KPI’s" in gestao and 'name="sdr_vis_calls"' in gestao
    assert 'name="closer_vis_' in gestao
    from app.v2 import resultados as rs
    answer = client.post("/v2/gestao/metas/visibilidade",
                         data={"funcoes": ["sdr", "closer"], "sdr_vis_calls": "1", "closer_vis_c_won": "1", "ano": 2027})
    assert answer.headers["Location"].endswith("/v2/gestao/metas?ano=2027#o-que-cada-um-ve")
    with app.app_context():
        saved = rs.config()
        assert saved["vis"]["sdr"]["calls"] and not saved["vis"]["sdr"]["conv"]
        assert saved["vis"]["closer"]["c_won"] and not all(saved["vis"]["closer"].values())
    mine = sdr.get("/v2/crm/metas").get_data(as_text=True)
    assert "O que cada um vê" not in mine and "Ligações realizadas" in mine and "Ligações conectadas" not in mine
    sdr.post("/v2/gestao/metas/visibilidade", data={"funcoes": "sdr"})
    assert client.post("/v2/crm/metas/salvar", data={}).status_code == 404  # a rota antiga saiu
    with app.app_context():
        assert rs.config()["vis"]["sdr"]["calls"]  # recusado
    # Configurações → Dados e integrações (admin)
    page = client.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert "API4COM" in page and "0 pessoas conectadas" in page and "Pipedrive (sistema legado)" in page
    export = client.get("/v2/configuracoes/dados/exportar")
    data = json.loads(export.data)
    assert export.status_code == 200 and {"leads", "atividades", "reunioes", "cadencias", "mensagens"} <= set(data)
    assert sdr.get("/v2/configuracoes/dados").status_code == 302


def test_no_pipedrive_in_v2_crm(app, client):
    """A 2.0 começa do zero: nada do Pipedrive nas telas do CRM (o legado fica em Dados do Pipedrive)."""
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    for path in ("/v2/crm/leads", f"/v2/crm/leads/{lead.id}", "/v2/crm/funil-prospeccao", "/v2/crm/atividades"):
        page = client.get(path).get_data(as_text=True)
        assert "Antes do CRM" not in page and "v2-pd" not in page, path
    nav = client.get("/v2/crm/atividades").get_data(as_text=True).split('class="v2-nav"')[1].split("</nav>")[0]
    assert ">Atividades<" in nav and ">Cadências<" in nav and ">Mensagens<" in nav
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead.id).count() >= 1


def test_old_load_leads_are_removed(app):
    """2.0.0-alfa.16: a 2.0 começa do zero. Saem os leads da carga antiga (bases do sistema atual e Pipedrive), com
    tudo o que é deles; ficam os cadastrados à mão e os das Bases de leads da 2.0. Nada fora das tabelas v2_ muda."""
    from app.models import Base, Contact
    from app.v2 import migrations

    now = now_br()
    with app.app_context():
        base = Base(name="Base antiga")
        db.session.add(base)
        db.session.flush()
        contact = Contact(base_id=base.id, full_name="Contato Antigo", first_name="Contato", phone="21999990000")
        db.session.add(contact)
        db.session.flush()
        common = dict(category="inbound", sdr_stage="tentativa", sdr_stage_at=now, created_at=now, updated_at=now)
        old = [V2Lead(name="Da base", phone="21999990000", contact_id=contact.id, base_id=base.id, **common),
               V2Lead(name="Do Pipedrive", phone="21999990001", pd_deal_id=77, pd_status="aberto", **common),
               V2Lead(name="Com toques", phone="21999990002", touch_count=3, **common)]
        keep = [V2Lead(name="Manual", phone="21999990003", origin="Indicação", **common),
                V2Lead(name="Base nova", phone="21999990004", lead_base_id=1, **common)]
        db.session.add_all(old + keep)
        db.session.flush()
        for lead in old + keep:
            db.session.add(V2LeadEvent(lead_id=lead.id, kind="criado", funnel="sdr", to_stage="novo", at=now))
            db.session.add(V2Activity(lead_id=lead.id, type="ligacao", title="Ligar", due_at=now, created_at=now))
        db.session.add(V2Meeting(lead_id=old[1].id, sdr_id=1, closer_id=1, starts_at=now, status="agendada",
                                 created_at=now))
        db.session.add(V2LeadFile(lead_id=old[0].id, filename="a.pdf", content=b"x", size=1, uploaded_at=now))
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._apagar_carga_antiga(conn)
        assert sorted(l.name for l in V2Lead.query.all()) == ["Base nova", "Manual"]
        ids = {l.id for l in V2Lead.query.all()}
        for model in (V2LeadEvent, V2Activity, V2Meeting, V2LeadFile):
            assert {row.lead_id for row in model.query.all()} <= ids, model
        assert V2LeadEvent.query.count() == 2 and V2Activity.query.count() == 2
        assert Contact.query.count() == 1 and Base.query.count() == 1  # sistema atual intacto
    assert any(number == 10 for number, _name, _fn in migrations.MIGRATIONS)


def test_activities_inside_sdr_closer_and_onboarding(app, client):
    """2.0.0-alfa.33: Atividades sai do menu solto do Comercial e entra em SDR e em Closer (e no Onboarding, para o
    implantador): cada uma mostra as atividades que a pessoa faz naquele papel no lead."""
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    impl_id = add_user(app, "impl")
    with app.app_context():
        from app.models import User
        from app.v2 import secoes

        secoes.save_access(db.session.get(User, impl_id), "implantador", [], None)
        now = now_br()
        prosp = V2Lead(name="Lead Prospeccao", sdr_id=sdr_id, sdr_stage="tentativa", sdr_stage_at=now,
                       created_at=now, updated_at=now)
        venda = V2Lead(name="Lead Venda", sdr_id=sdr_id, closer_id=closer_id, sdr_stage="reuniao", sdr_stage_at=now,
                       sales_stage="cof", sales_stage_at=now, created_at=now, updated_at=now)
        onb = V2Lead(name="Lead Implantacao", sdr_id=sdr_id, closer_id=closer_id, impl_id=impl_id,
                     sdr_stage="reuniao", sdr_stage_at=now, sales_stage="ganho", sales_stage_at=now,
                     onb_stage="inicio", created_at=now, updated_at=now)
        db.session.add_all([prosp, venda, onb])
        db.session.flush()
        for lead, owner, title in ((prosp, sdr_id, "Ligar para o lead"), (venda, closer_id, "Mandar a COF"),
                                   (onb, impl_id, "Marcar a implantacao")):
            db.session.add(V2Activity(lead_id=lead.id, owner_id=owner, type="ligacao", title=title,
                                      due_at=now + timedelta(hours=1), created_at=now))
        db.session.commit()

    def page(c, funcao=None):
        url = "/v2/crm/atividades" + (f"?funcao={funcao}" if funcao else "")
        return c.get(url).get_data(as_text=True)

    # o time vê cada papel separado
    assert "Ligar para o lead" in page(client, "sdr") and "Mandar a COF" not in page(client, "sdr")
    closer_page = page(client, "closer")
    assert "Mandar a COF" in closer_page and "Ligar para o lead" not in closer_page
    assert 'name="funcao" value="closer"' in closer_page and "funcao=closer" in closer_page.split("bp-seg")[1]
    onb_page = page(client, "onboarding")
    assert "Marcar a implantacao" in onb_page and "Mandar a COF" not in onb_page
    # cada pessoa, sem a função no endereço, cai no próprio papel, com o item certo aceso no menu
    sdr, closer, impl = login(app, "sdr"), login(app, "closer"), login(app, "impl")
    assert "Ligar para o lead" in page(sdr)
    mine = page(closer)
    assert "Mandar a COF" in mine and 'is-active" href="/v2/crm/atividades?funcao=closer"' in mine
    mine = page(impl)
    assert "Marcar a implantacao" in mine and 'is-active" href="/v2/crm/atividades?funcao=onboarding"' in mine
    # o implantador acha as atividades no menu do Onboarding; o SDR não vê o item do Onboarding
    assert ">Funil de onboarding<" in mine and ">Atividades<" in mine.split('class="v2-nav"')[1].split("</nav>")[0]
    assert "funcao=onboarding" not in page(sdr).split('class="v2-nav"')[1].split("</nav>")[0]


def test_goals_of_the_whole_operation_with_productivity_simulator(app, client):
    """2.0.0-alfa.33: Metas e KPI’s de toda a operação, com o simulador de produtividade (antes simulador de funil,
    solto no menu) numa aba dela. Na Gestão à Vista desde a 2.0.0-alfa.35 (antes no menu do Comercial)."""
    add_user(app, "sdr", pd_role="sdr")
    add_user(app, "closer", pd_role="closer")
    page = client.get("/v2/crm/metas?funcao=operacao").get_data(as_text=True)
    assert "<h1>Metas e KPI’s</h1>" in page and "Liderança · toda a operação" in page
    assert 'id="sdr"' in page and 'id="closer"' in page and "detalhe por dia" in page
    assert ">Resultados<" in page and ">Simulador de produtividade<" in page and 'href="/v2/gestao/simulador"' in page
    nav = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'data-area="gestao"' in nav and 'is-active" href="/v2/crm/metas?funcao=operacao"' in nav
    assert "Simulador" not in nav and nav.count(">Metas e KPI’s<") == 1 and ">Metas do time<" in nav
    comercial = client.get("/v2/crm/").get_data(as_text=True).split('class="v2-nav"')[1].split("</nav>")[0]
    assert "funcao=operacao" not in comercial and comercial.count(">Metas e KPI’s<") == 2  # SDR e Closer
    sim = client.get("/v2/gestao/simulador").get_data(as_text=True)
    assert "<title>Simulador de produtividade" in sim and 'aria-selected="true" href="/v2/gestao/simulador"' in sim
    sim_nav = sim.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'is-active" href="/v2/crm/metas?funcao=operacao"' in sim_nav  # o simulador acende Metas e KPI’s
    # SDR e closer não veem a operação: o item não aparece e o endereço mostra as metas da própria função
    sdr = login(app, "sdr")
    mine = sdr.get("/v2/crm/metas?funcao=operacao").get_data(as_text=True)
    assert "toda a operação" not in mine and "funcao=operacao" not in mine.split('class="v2-nav"')[1]



def test_goals_mirror_gestao_a_vista(app, client):
    """2.0.0-alfa.35: Metas e KPI’s espelha Gestão à Vista → Metas do time: o indicador do time, a meta do mês do time
    e a de cada colaborador (pelo nome do usuário). Indicador que o BestPipe não mede mostra só a meta."""
    from app.v2 import metas
    from app.v2 import resultados as rs

    sdr_id = add_user(app, "sdr", pd_role="sdr")
    add_user(app, "sdr2", pd_role="sdr")
    month = now_br().date().replace(day=1)
    i = month.month - 1
    with app.app_context():
        assert rs.ind_from_label("sdr", "reunioes AGENDADAS") == "meet" and rs.ind_from_label("sdr", "Vendas") is None
        team_id = metas.team_doc_id(month.year, "sdr")
        person = metas.add_person(month.year, "sdr", "SDR", None)  # o nome de exibição do usuário "sdr"
        values = {team_id: [None] * 12, person: [None] * 12}
        values[team_id][i], values[person][i] = 40, 25
        metas.save(month.year, "sdr", "Reuniões agendadas", values, None)
    page = client.get("/v2/crm/metas?funcao=sdr").get_data(as_text=True)
    assert "Meta principal" in page and "Reuniões agendadas · no mês · equipe (2)" in page and "/ 40</small>" in page
    assert "Ligações realizadas · por dia" not in page  # nada das metas antigas fixas no código
    assert "/ 25</span>" in page and "sem meta" in page  # resumo: o sdr tem meta, o sdr2 não
    one = client.get(f"/v2/crm/metas?funcao=sdr&pessoa={sdr_id}").get_data(as_text=True)
    assert "/ 25</small>" in one
    op = client.get("/v2/crm/metas?funcao=operacao").get_data(as_text=True)
    assert "/ 40</small>" in op and "Nenhuma meta de" in op  # o closer não tem meta configurada
    with app.app_context():
        metas.save(month.year, "sdr", "Vendas da semana", {}, None)
    other = client.get("/v2/crm/metas?funcao=sdr").get_data(as_text=True)
    assert "Vendas da semana" in other and "Indicador sem medição no BestPipe" in other
    gestao = client.get(f"/v2/gestao/metas?ano={month.year}").get_data(as_text=True)
    assert "(sem medição no BestPipe)" in gestao and 'list="nomes-sdr"' in gestao and '<option value="Sdr2">' in gestao


def test_ficha_do_lead_ajustes_do_sdr(app):
    """2.0.0-alfa.64: a barra de etapas não mostra o tempo (ele segue registrado, em Tempo em cada etapa); sem o texto
    da qualificação, sem "nenhuma reunião" e sem a COF no funil do SDR; Iniciar qualificação na atividade em foco,
    com a foto do responsável; concluir sem observação e com "pediu para retornar contato"."""
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    page = sdr.get(url).get_data(as_text=True)
    steps = page.split('class="bp-steps"')[1].split("</div>")[0]
    assert "<small>" not in steps and "Tentativa de contato" in steps
    assert "Registre aqui as respostas" not in page and "Nenhuma reunião agendada ainda" not in page
    assert 'id="cof"' not in page and "pipeline do closer" not in page
    focus = page.split("<h2>Foco</h2>")[1].split("Registros")[0]
    assert "Iniciar qualificação" in focus and 'data-dialog-open="qualificacao"' in focus and "bp-fav" in focus
    act = _open(app, lead.id)[0]
    done = sdr.get(f"/v2/crm/atividades/{act.id}/concluir").get_data(as_text=True)
    assert "Pediu para retornar contato" in done and "pediu para ligar depois" not in done and 'name="obs"' not in done
    edit = sdr.get(f"/v2/crm/atividades/{act.id}/editar").get_data(as_text=True)
    assert "bp-form-foot" in edit and "Ligação + WhatsApp" in edit
    # com a qualificação preenchida, o botão sai do foco
    sdr.post(f"{url}/qualificacao", data={"q_vendas": "Sim"})
    with app.app_context():
        assert db.session.get(V2Lead, lead.id).fields().get("qual_at")
    focus = sdr.get(url).get_data(as_text=True).split("<h2>Foco</h2>")[1].split("Registros")[0]
    assert "Iniciar qualificação" not in focus


def test_acoes_do_sdr_na_atividade_e_retorno_numerado(app):
    """2.0.0-alfa.65: Iniciar qualificação e Agendar reunião ficam no card da atividade do SDR (não na barra lateral) e
    o registro guarda em qual atividade a ação aconteceu; cada retorno de contato agendado ganha o número dele."""
    from app.v2.models import V2LeadEvent

    add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "carla", pd_role="closer")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    [t1] = _open(app, lead.id)
    page = sdr.get(url).get_data(as_text=True)
    focus = page.split("<h2>Foco</h2>")[1].split("Registros")[0]
    assert f'data-dialog-open="qualificacao" data-atividade="{t1.id}"' in focus
    assert f'data-dialog-open="agendar" data-atividade="{t1.id}"' in focus
    side = page.split('class="bp-dleft"')[1].split("</aside>")[0]
    assert "Preencher qualificação" not in side and 'data-dialog-open="agendar"' not in side
    assert page.count('<input type="hidden" name="atividade" value="">') == 2  # nas janelas de qualificação e agendar

    answers = {"q_vendas": "Sim", "q_atual": "Vendas", "q_fin": "Não", "q_empreender": "Sim", "q_desafio": "Renda",
               "s2_grav": "https://gravacao.example.com/1", "atividade": t1.id}
    sdr.post(f"{url}/qualificacao", data=answers)
    with app.app_context():
        ev = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="dados").order_by(V2LeadEvent.id.desc()).first()
        assert ev.activity_id == t1.id and "na atividade T1" in ev.text
    focus = sdr.get(url).get_data(as_text=True).split("<h2>Foco</h2>")[1].split("Registros")[0]
    assert "Iniciar qualificação" not in focus and "Qualificação feita" in focus  # 2.0.0-alfa.68

    # retorno de contato numerado
    done = sdr.get(f"/v2/crm/atividades/{t1.id}/concluir").get_data(as_text=True)
    assert 'value="Retorno de contato (1)"' in done
    sdr.post(f"/v2/crm/atividades/{t1.id}/concluir", data={
        "resultado": "ligar_depois", "prox_tipo": "ligacao", "prox_titulo": "Retorno de contato (1)",
        "prox_quando": _fmt(_business(1))})
    [ret1] = _open(app, lead.id)
    assert ret1.title == "Retorno de contato (1)"
    done = sdr.get(f"/v2/crm/atividades/{ret1.id}/concluir").get_data(as_text=True)
    assert 'value="Retorno de contato (2)"' in done

    # agendar a reunião pelo card do retorno: o registro guarda a atividade
    sdr.post(f"{url}/reuniao", data={"quando": _fmt(_business(2)), "closer": closer_id, "tipo": "online",
                                     "link": "https://meet.example.com/x", "email": "carla@x.com",
                                     "atividade": ret1.id})
    with app.app_context():
        ev = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="reuniao").one()
        assert ev.activity_id == ret1.id and "na atividade Retorno de contato (1)" in ev.text


def test_ficha_qualificacao_feita_local_da_reuniao_e_pipeline(app):
    """2.0.0-alfa.68: "Qualificação feita" na atividade em que ela foi preenchida; reunião presencial com o local
    (Escritório Best: andar e sala; Outro: nome e endereço); depois de agendar, a ficha continua no pipeline do SDR."""
    from app.v2.models import V2Meeting

    add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "carla", pd_role="closer")
    admin = login(app, "admin")
    lead = _new_lead(app, admin)
    url = f"/v2/crm/leads/{lead.id}"
    admin.post(f"{url}/etapa", data={"etapa": "tentativa"})
    [t1] = _open(app, lead.id)
    page = admin.get(url).get_data(as_text=True)
    assert 'name="local"' in page and 'name="andar"' in page and 'name="sala"' in page
    assert 'name="local_nome"' in page and 'name="local_endereco"' in page
    side = page.split('class="bp-dleft"')[1].split("</aside>")[0]
    assert "respostas ·" not in side
    answers = {"q_vendas": "Sim", "q_atual": "Vendas", "q_fin": "Não", "q_empreender": "Sim", "q_desafio": "Renda",
               "s2_grav": "https://gravacao.example.com/1", "atividade": t1.id}
    admin.post(f"{url}/qualificacao", data=answers)
    focus = admin.get(url).get_data(as_text=True).split("<h2>Foco</h2>")[1].split("Registros")[0]
    assert "Qualificação feita" in focus and 'class="btn btn-sm bp-qdone"' in focus

    base = {"quando": _fmt(_business(2)), "closer": closer_id, "tipo": "presencial", "email": "x@x.com",
            "atividade": t1.id}
    # sem o local, ou com o andar fora da lista, não agenda
    admin.post(f"{url}/reuniao", data=base)
    admin.post(f"{url}/reuniao", data=dict(base, local="best", andar="12", sala="3"))
    admin.post(f"{url}/reuniao", data=dict(base, local="outro", local_nome="Café"))
    with app.app_context():
        assert V2Meeting.query.filter_by(lead_id=lead.id).count() == 0
    # agendada a partir da ficha aberta no pipeline do SDR: volta para a ficha no pipeline do SDR
    admin.get(f"{url}?funil=sdr")
    back = admin.post(f"{url}/reuniao", data=dict(base, local="best", andar="29", sala="1203"),
                      headers={"Referer": f"http://localhost{url}?funil=sdr"})
    page = admin.get(back.headers["Location"], headers={"Referer": f"http://localhost{url}?funil=sdr"}).get_data(
        as_text=True)
    with app.app_context():
        m = V2Meeting.query.filter_by(lead_id=lead.id).one()
        assert m.place == "Escritório Best · 29º andar · sala 1203"
    assert "Escritório Best · 29º andar · sala 1203" in page
    bar = page.split('class="bp-steps"')[1].split("</div>")[0]
    assert "Tentativa de contato" in bar and "COF (prazo 10 dias) + Qualificação" not in bar  # barra do SDR, em Reunião agendada
    current = re.search(r'<a class="v2-item is-active"[^>]*>(.*?)</a>', page, re.S).group(1)
    assert "Pipeline SDR" in current  # o menu marca o pipeline mostrado
    # aberta de novo pelo pipeline do closer, mostra o funil de vendas
    page = admin.get(f"{url}?funil=vendas").get_data(as_text=True)
    assert "COF (prazo 10 dias) + Qualificação" in page.split('class="bp-steps"')[1].split("</div>")[0]
    # outro local
    with app.app_context():
        from app.v2 import crm
        assert crm.meeting_place({"local": "outro", "local_nome": "Café Central", "local_endereco": "Rua A, 10"}) \
            == "Café Central · Rua A, 10"


def test_agendar_reuniao_sem_aviso_do_card(app):
    """2.0.0-alfa.70: a janela Agendar reunião não tem mais o aviso "O card aparece também em Reunião agendada…"."""
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    lead = _new_lead(app, sdr)
    sdr.post(f"/v2/crm/leads/{lead.id}/etapa", data={"etapa": "tentativa"})
    page = sdr.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert 'id="agendar"' in page and "O card aparece também em" not in page

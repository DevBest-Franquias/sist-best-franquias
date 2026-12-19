"""CRM próprio da nova versão (2.0.0-alfa.6): leads, funil de prospecção (SDR), funil de vendas (closer), reuniões
com no-show e o registro de tudo o que acontece com cada lead."""

from datetime import date, datetime, timedelta

from app.goals import now_br
from app.models import (Activity, ActivityUpload, Base, Contact, DealStageChange, PipedriveDeal,
                        PipedrivePerson, PipedriveStage, User, db)
from app.v2 import crm, crm_sync
from app.v2.models import V2Lead, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2 import add_user


def _when(hours: float) -> str:
    return (now_br() + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _lead(app, name) -> V2Lead:
    with app.app_context():
        lead = V2Lead.query.filter_by(name=name).one()
        db.session.expunge(lead)
        return lead


def _past(app, meeting_id):
    """A reunião já começou (só depois do horário o closer registra o resultado)."""
    with app.app_context():
        meeting = db.session.get(V2Meeting, meeting_id)
        meeting.starts_at = now_br() - timedelta(minutes=5)
        db.session.commit()


def test_crm_lead_through_both_funnels(app, client):
    """Lead novo → tentativa → reunião agendada (ganho do SDR, entra no funil de vendas) → no-show (volta para
    Reagendar, sai do funil de vendas) → reagendada → compareceu → closer avança até o ganho. Tudo registrado."""
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    sdr = login(app, "sdr")
    closer = login(app, "closer")

    # SDR cadastra à mão: entra em Lead novo, no nome dele
    response = sdr.post("/v2/crm/leads/novo", data={"nome": "MARIA SILVA", "telefone": "(21) 98765-4321",
                                                   "categoria": "inbound", "origem": "Indicação"})
    assert response.status_code == 302
    lead = _lead(app, "Maria Silva")
    assert lead.sdr_stage == "novo" and lead.sdr_id == sdr_id and lead.phone == "21987654321"
    assert lead.sales_stage is None
    # mesmo telefone não entra duas vezes
    sdr.post("/v2/crm/leads/novo", data={"nome": "Outra", "telefone": "21987654321", "categoria": "inbound"})
    with app.app_context():
        assert V2Lead.query.count() == 1

    url = f"/v2/crm/leads/{lead.id}"
    page = sdr.get(url).get_data(as_text=True)
    assert "Maria Silva" in page and "Funil de prospecção" in page and "ganho do SDR" in page
    # de Lead novo só vai para Tentativa de contato; Perdido não aparece
    sdr.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": crm.SDR_LOST[0]})
    assert _lead(app, "Maria Silva").sdr_stage == "novo"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    assert _lead(app, "Maria Silva").sdr_stage == "tentativa"
    # Reunião agendada só pelo agendamento (data, closer, tipo, link e e-mail)
    sdr.post(f"{url}/etapa", data={"etapa": "reuniao"})
    assert _lead(app, "Maria Silva").sdr_stage == "tentativa"
    sdr.post(f"{url}/reuniao", data={"quando": _when(24), "closer": closer_id, "tipo": "online", "link": "zoom"})
    assert _lead(app, "Maria Silva").sdr_stage == "tentativa"  # link inválido e sem e-mail
    sdr.post(f"{url}/reuniao", data={"quando": _when(24), "closer": closer_id, "tipo": "online",
                                     "link": "https://meet.example.com/x", "email": "maria@exemplo.com"})
    lead = _lead(app, "Maria Silva")
    assert lead.sdr_stage == "reuniao" and lead.sales_stage == "reuniao" and lead.closer_id == closer_id
    assert lead.email == "maria@exemplo.com"
    with app.app_context():
        first = V2Meeting.query.filter_by(lead_id=lead.id).one()
        assert first.status == "agendada" and not first.rescheduled and first.sdr_id == sdr_id
        first_id = first.id

    # o closer vê o lead no funil de vendas dele; o resultado só depois do horário
    board = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert "Maria Silva" in board and "Funil de vendas – Closer" in board
    closer.post(f"/v2/crm/reunioes/{first_id}/resultado", data={"resultado": "compareceu"})
    with app.app_context():
        assert db.session.get(V2Meeting, first_id).status == "agendada"
    # SDR não registra resultado (só o closer da reunião ou o time)
    _past(app, first_id)
    assert sdr.post(f"/v2/crm/reunioes/{first_id}/resultado", data={"resultado": "noshow_lead"}).status_code in (302, 403)
    with app.app_context():
        assert db.session.get(V2Meeting, first_id).status == "agendada"
    # no-show do potencial franqueado: volta para Reagendar e sai do funil de vendas
    closer.post(f"/v2/crm/reunioes/{first_id}/resultado", data={"resultado": "noshow_lead", "obs": "Não entrou"})
    lead = _lead(app, "Maria Silva")
    assert lead.sdr_stage == "reagendar" and lead.sales_stage is None
    assert "Maria Silva" not in closer.get("/v2/crm/funil-vendas").get_data(as_text=True).split('class="v2-board"')[1]

    # reagendamento: outra linha, marcada como reagendada; a anterior continua com o resultado
    sdr.post(f"{url}/reuniao", data={"quando": _when(48), "closer": closer_id, "tipo": "presencial"})
    with app.app_context():
        meetings = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id).all()
        assert [m.status for m in meetings] == ["noshow_lead", "agendada"] and meetings[1].rescheduled
        second_id = meetings[1].id
    # closer não avança no funil de vendas antes de registrar o comparecimento
    closer.post(f"{url}/vendas", data={"etapa": "cof"})
    assert _lead(app, "Maria Silva").sales_stage == "reuniao"
    _past(app, second_id)
    closer.post(f"/v2/crm/reunioes/{second_id}/resultado", data={"resultado": "compareceu"})
    lead = _lead(app, "Maria Silva")
    assert lead.sdr_stage == "reuniao" and lead.sales_stage == "reuniao"  # ganho do SDR continua
    # SDR não mexe mais no card depois do resultado
    sdr.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": crm.SDR_LOST[0]})
    assert _lead(app, "Maria Silva").sdr_stage == "reuniao"
    for stage in ("cof", "apto_cfe", "assinatura", "ganho"):
        closer.post(f"{url}/vendas", data={"etapa": stage})
    assert _lead(app, "Maria Silva").sales_stage == "ganho"
    # Perda pede motivo
    closer.post(f"{url}/vendas", data={"etapa": "perda"})
    assert _lead(app, "Maria Silva").sales_stage == "ganho"

    # registro: cada movimento, nos dois funis, com quem fez
    with app.app_context():
        events = V2LeadEvent.query.filter_by(lead_id=lead.id).order_by(V2LeadEvent.id).all()
        sdr_moves = [(e.from_stage, e.to_stage) for e in events if e.kind == "etapa" and e.funnel == "sdr"]
        assert sdr_moves == [("novo", "tentativa"), ("tentativa", "reuniao"), ("reuniao", "reagendar"),
                             ("reagendar", "reuniao")]
        sales_moves = [e.to_stage for e in events if e.kind == "etapa" and e.funnel == "vendas"]
        assert sales_moves == ["reuniao", None, "reuniao", "cof", "apto_cfe", "assinatura", "ganho"]
        assert any(e.kind == "resultado" and "Não entrou" in (e.text or "") for e in events)
        assert all(e.user_id for e in events)
    page = client.get(url).get_data(as_text=True)  # admin: vê tudo, inclusive o tempo em cada etapa
    assert "Registros" in page and "Tempo em cada etapa" in page and "No-show do potencial franqueado" in page

    # métricas: 1 agendada (ganho do SDR), 1 reagendada, 1 realizada, 1 no-show
    painel = client.get("/v2/crm/").get_data(as_text=True)
    assert "Painel do CRM" in painel and "ganhos do SDR" in painel
    with app.app_context(), app.test_request_context():
        from flask_login import login_user

        from app.models import User

        login_user(User.query.filter_by(username="admin").one())
        rates, by_sdr = crm.rates(now_br().date().replace(day=1), "sdr_id")
    assert rates.rescheduled == 1 and rates.scheduled == 1
    reunioes = client.get("/v2/crm/reunioes").get_data(as_text=True)
    assert "Reuniões" in reunioes and "No-show por SDR" in reunioes and "Compareceu" in reunioes


def _seed_bases_and_pipedrive(app, sdr_id):
    """Base com 6 contatos (um repetido em outra base) e o que já aconteceu com eles fora do CRM."""
    with app.app_context():
        sdr_pd = db.session.get(User, sdr_id).pd_user_id
        varejo, saude = Base(name="Varejo"), Base(name="Base Saude")
        db.session.add_all([varejo, saude])
        db.session.flush()
        names = ["Ana", "Bia", "Caio", "Davi", "Eva", "Fabio"]
        for i, name in enumerate(names):
            db.session.add(Contact(base_id=varejo.id, full_name=name, first_name=name, phone=f"1198765432{i}",
                                   email=f"{name.lower()}@x.com"))
        db.session.add(Contact(base_id=saude.id, full_name="Ana Repetida", first_name="Ana", phone="11987654320"))
        upload = ActivityUpload(channel="ligacao", filename="a.xlsx", file_hash="h1")
        db.session.add(upload)
        db.session.flush()
        # Bia: duas ligações; Davi: um e-mail sem telefone
        for day in (date(2026, 12, 1), date(2026, 12, 3)):
            db.session.add(Activity(upload_id=upload.id, channel="ligacao", phone="11987654321", contact_date=day))
        db.session.add(Activity(upload_id=upload.id, channel="email", email="davi@x.com", contact_date=date(2026, 12, 2)))
        # Pipedrive: Caio chegou à reunião; Eva foi perdida; Gil (fora das bases) tem negócio aberto
        db.session.add(PipedriveStage(id=31, pipeline_id=3, name="Tentativa", order_nr=1))
        db.session.add(PipedriveStage(id=32, pipeline_id=3, name="Reunião agendada", order_nr=2))
        db.session.add_all([PipedrivePerson(id=1, name="Caio", phones="11987654322"),
                            PipedrivePerson(id=2, name="Eva", phones="11987654324"),
                            PipedrivePerson(id=3, name="Gil", phones="21999998888")])
        db.session.add_all([
            PipedriveDeal(id=501, pipeline_id=3, stage_id=32, owner_id=sdr_pd, person_id=1, status="open",
                          add_time=datetime(2026, 12, 1, 12)),
            PipedriveDeal(id=502, pipeline_id=3, stage_id=31, owner_id=sdr_pd, person_id=2, status="lost",
                          lost_reason="Sem capital", add_time=datetime(2026, 12, 1, 12)),
            PipedriveDeal(id=503, pipeline_id=3, stage_id=31, owner_id=sdr_pd, person_id=3, status="open",
                          add_time=datetime(2026, 12, 2, 12)),
        ])
        db.session.add(DealStageChange(deal_id=501, to_stage_id=32, owner_id=sdr_pd,
                                       changed_at=datetime(2026, 12, 4, 15)))
        db.session.commit()


def test_crm_fed_by_bases_and_pipedrive(app, client):
    """Todos os contatos das bases viram leads (um por telefone) e as pessoas com negócio no Pipedrive também; o que
    já foi feito fora do CRM move a etapa sozinho (sem repetir nem desfazer o que o time fizer) e nada duplica."""
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    add_user(app, "outro", pd_role="sdr")
    _seed_bases_and_pipedrive(app, sdr_id)

    page = client.get("/v2/crm/leads").get_data(as_text=True)  # abrir a tela já sincroniza
    assert "Bases e Pipedrive" in page and "Atualizar com o Pipedrive" in page
    with app.app_context():
        leads = {l.name: l for l in V2Lead.query.all()}
        assert sorted(leads) == ["Ana", "Bia", "Caio", "Davi", "Eva", "Fabio", "Gil"]
        assert leads["Ana"].origin == "Base Varejo" and leads["Gil"].origin == "Pipedrive"
        assert leads["Ana"].sdr_stage == "novo" and leads["Fabio"].sdr_stage == "novo"
        assert leads["Bia"].sdr_stage == "tentativa" and leads["Bia"].touch_count == 2
        assert leads["Bia"].last_contact_on == date(2026, 12, 3)
        assert leads["Davi"].sdr_stage == "tentativa" and leads["Davi"].touch_count == 1
        assert leads["Caio"].sdr_stage == "reuniao" and leads["Caio"].pd_status == "reuniao"
        assert leads["Caio"].sales_stage is None and leads["Caio"].sdr_id == sdr_id
        assert leads["Eva"].sdr_stage == "perdido" and leads["Eva"].lost_reason == "Sem capital"
        assert leads["Gil"].sdr_stage == "tentativa" and leads["Gil"].pd_status == "aberto"
        assert Contact.query.count() == 7  # as bases não mudam
        assert crm_sync.last_run()["result"]["from_bases"] == 6
        assert crm_sync.last_run()["result"]["from_pipedrive"] == 1
        assert V2LeadEvent.query.filter_by(kind="criado").count() == 7
        caio_id, eva_id = leads["Caio"].id, leads["Eva"].id
        auto = V2LeadEvent.query.filter_by(lead_id=caio_id, kind="etapa").one()
        assert auto.user_id is None and "Pipedrive" in auto.text

    # De novo (botão do time): nada duplica e nada se move outra vez
    assert client.post("/v2/crm/atualizar").status_code == 302
    with app.app_context():
        assert V2Lead.query.count() == 7 and V2LeadEvent.query.filter_by(kind="etapa").count() == 5

    # O time tira a Eva de Perdido: o sistema não desfaz; reunião do Pipedrive sem reunião no CRM ainda se move
    eva_page = client.get(f"/v2/crm/leads/{eva_id}").get_data(as_text=True)
    assert "Perdido no Pipedrive" in eva_page
    client.post(f"/v2/crm/leads/{eva_id}/etapa", data={"etapa": "retorno"})
    with app.app_context():
        lead = db.session.get(V2Lead, caio_id)
        assert [k for k, _v in crm.sdr_targets(lead)] == ["tentativa", "retorno", "reagendar", "perdido"]
        crm_sync.sync()
        assert db.session.get(V2Lead, eva_id).sdr_stage == "retorno"

    # Contato novo numa base entra sozinho na próxima atualização
    with app.app_context():
        db.session.add(Contact(base_id=Base.query.filter_by(name="Varejo").one().id, full_name="Hugo",
                               first_name="Hugo", phone="11911112222"))
        db.session.commit()
    client.post("/v2/crm/atualizar")
    with app.app_context():
        assert V2Lead.query.filter_by(name="Hugo", sdr_stage="novo").count() == 1

    table = client.get("/v2/crm/leads?pipedrive=perdido").get_data(as_text=True).split("<tbody>")[1]
    assert ">Eva<" in table and ">Gil<" not in table  # o negócio dela segue perdido no Pipedrive


def test_crm_visibility_by_owner(app, client):
    """O SDR vê só os leads dele e não vê a lista de leads; quem não tem CRM no perfil não abre a ficha."""
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    add_user(app, "outro", pd_role="sdr")
    with app.app_context():
        base = Base(name="Base Varejo")
        db.session.add(base)
        db.session.flush()
        for i in range(3):
            db.session.add(Contact(base_id=base.id, full_name=f"Contato {i}", first_name="Contato",
                                   phone=f"1198765432{i}"))
        db.session.commit()
    client.get("/v2/crm/")
    with app.app_context():
        leads = V2Lead.query.all()
        assert len(leads) == 3 and {l.sdr_stage for l in leads} == {"novo"}
        for lead in leads:
            lead.sdr_id = sdr_id
        db.session.commit()
        lead_id = leads[0].id

    sdr = login(app, "sdr")
    outro = login(app, "outro")
    board = sdr.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "Contato 0" in board and "Aguardando iniciar o contato" in board
    assert "Contato 0" not in outro.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert outro.get(f"/v2/crm/leads/{lead_id}").status_code == 404  # lead de outro SDR
    assert sdr.get(f"/v2/crm/leads/{lead_id}").status_code == 200
    # SDR não tem a lista de leads nem o botão de atualizar
    assert sdr.get("/v2/crm/leads").status_code == 302
    assert sdr.post("/v2/crm/atualizar").status_code in (302, 403, 404)
    # menu do SDR: funil de prospecção e reuniões; sem funil de vendas
    nav = sdr.get("/v2/crm/funil-prospeccao").get_data(as_text=True).split('class="v2-nav"')[1].split("</nav>")[0]
    assert ">Funil de prospecção<" in nav and ">Reuniões<" in nav and ">Funil de vendas<" not in nav


def test_leads_by_base_and_directing(app, client):
    """As bases são os leads agrupados; só cai no funil de prospecção do SDR o lead direcionado para ele, por base
    (quantos para cada, um para cada por vez) ou marcando na tabela."""
    ana = add_user(app, "ana", pd_role="sdr")
    bia = add_user(app, "bia", pd_role="sdr")
    with app.app_context():
        base = Base(name="Varejo")
        db.session.add(base)
        db.session.flush()
        for i in range(8):
            db.session.add(Contact(base_id=base.id, full_name=f"Lead {chr(65 + i)}", first_name="Lead",
                                   phone=f"1198765430{i}"))
        db.session.commit()
        base_id = base.id

    page = client.get("/v2/crm/leads").get_data(as_text=True)  # por base é o padrão
    assert "Por base" in page and "Varejo" in page and "Direcionar para SDRs" in page
    assert "8 leads novos sem SDR" in page
    board = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "Lead A" not in board  # sem SDR, não cai no funil

    client.post(f"/v2/crm/bases/{base_id}/direcionar", data={f"qtd_{ana}": "3", f"qtd_{bia}": "2"})
    with app.app_context():
        counts = dict(db.session.query(V2Lead.sdr_id, db.func.count(V2Lead.id)).group_by(V2Lead.sdr_id).all())
        assert counts == {ana: 3, bia: 2, None: 3}
        assert V2LeadEvent.query.filter_by(kind="responsavel").count() == 5
        free = [l.id for l in V2Lead.query.filter(V2Lead.sdr_id.is_(None)).order_by(V2Lead.id)]
    sdr_board = login(app, "ana").get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert sdr_board.count('class="v2-deal"') == 3

    table = client.get("/v2/crm/leads?ver=tabela&pessoa=-1").get_data(as_text=True)
    assert "3 lead(s)" in table and 'name="lead"' in table and "Sem SDR" in table
    client.post("/v2/crm/leads/direcionar", data={"lead": free[:2], "sdr": bia})
    with app.app_context():
        assert V2Lead.query.filter_by(sdr_id=bia).count() == 4
    # tirar o SDR só de quem está em Lead novo
    client.post("/v2/crm/leads/direcionar", data={"lead": free[:1], "sdr": "0"})
    with app.app_context():
        assert V2Lead.query.filter(V2Lead.sdr_id.is_(None)).count() == 2
    # o SDR não direciona
    assert login(app, "ana").post(f"/v2/crm/bases/{base_id}/direcionar",
                                  data={f"qtd_{ana}": "1"}).status_code in (302, 403, 404)
    with app.app_context():
        assert V2Lead.query.filter_by(sdr_id=ana).count() == 3


def test_crm_tables_are_v2_only(app):
    """O CRM grava só em tabelas v2_ e tem migração numerada."""
    from app.v2.migrations import MIGRATIONS

    assert all(t.startswith("v2_") for t in (V2Lead.__tablename__, V2LeadEvent.__tablename__,
                                             V2Meeting.__tablename__))
    assert any(number == 4 and "CRM" in name for number, name, _fn in MIGRATIONS)
    assert any(number == 5 and "CRM" in name for number, name, _fn in MIGRATIONS)
    assert any(number == 6 and "Leads" in name for number, name, _fn in MIGRATIONS)

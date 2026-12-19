"""CRM próprio da nova versão (2.0.0-alfa.6): leads, funil de prospecção (SDR), funil de vendas (closer), reuniões
com no-show e o registro de tudo o que acontece com cada lead."""

from datetime import date, datetime, timedelta

from app.goals import now_br
from app.models import (Activity, ActivityUpload, Base, Contact, PipedriveDeal, PipedrivePerson, PipedrivePipeline,
                        PipedriveStage, User, db)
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
        # jornada no registro: prospecção → closers → (no-show) prospecção → closers → onboarding (do mais novo)
        phases = [seg["phase"] for seg in crm.journey(crm.events(db.session.get(V2Lead, lead.id)))]
        assert phases == ["onboarding", "vendas", "prospeccao", "vendas", "prospeccao"]
    page = client.get(url).get_data(as_text=True)  # admin: vê tudo, inclusive o tempo em cada etapa
    assert "v2-journey-step is-vendas" in page and "Cliente · onboarding" in page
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


def _seed_bases_and_pipedrive(app, sdr_id, closer_id):
    """Base com 7 contatos (um repetido em outra base) e o que já aconteceu com eles fora do CRM."""
    with app.app_context():
        sdr_pd = db.session.get(User, sdr_id).pd_user_id
        closer_pd = db.session.get(User, closer_id).pd_user_id
        varejo, saude = Base(name="Varejo"), Base(name="Base Saude")
        db.session.add_all([varejo, saude])
        db.session.flush()
        names = ["Ana", "Bia", "Caio", "Davi", "Eva", "Fabio", "Hugo"]
        for i, name in enumerate(names):
            db.session.add(Contact(base_id=varejo.id, full_name=name, first_name=name, phone=f"1198765432{i}",
                                   email=f"{name.lower()}@x.com"))
        db.session.add(Contact(base_id=saude.id, full_name="Ana Repetida", first_name="Ana", phone="11987654320"))
        upload = ActivityUpload(channel="ligacao", filename="a.xlsx", file_hash="h1")
        db.session.add(upload)
        db.session.flush()
        # Bia: duas ligações; Davi: só e-mail (não conta)
        for day in (date(2026, 12, 1), date(2026, 12, 3)):
            db.session.add(Activity(upload_id=upload.id, channel="ligacao", phone="11987654321", contact_date=day))
        db.session.add(Activity(upload_id=upload.id, channel="email", email="davi@x.com", contact_date=date(2026, 12, 2)))
        # Pipedrive: pré-vendas (entrada, conectados, reunião) e o funil dos closers
        db.session.add_all([PipedrivePipeline(id=3, name="Pré-vendas"), PipedrivePipeline(id=4, name="Novas franquias")])
        db.session.add_all([PipedriveStage(id=31, pipeline_id=3, name="Lead novo", order_nr=1),
                            PipedriveStage(id=32, pipeline_id=3, name="Conectados", order_nr=2),
                            PipedriveStage(id=33, pipeline_id=3, name="Reunião agendada", order_nr=3),
                            PipedriveStage(id=41, pipeline_id=4, name="Reunião realizada", order_nr=1),
                            PipedriveStage(id=42, pipeline_id=4, name="COF enviada", order_nr=2)])
        people = [(1, "Caio", "11987654322"), (2, "Eva", "11987654324"), (3, "Gil", "21999998888"),
                  (4, "Fabio", "11987654325"), (5, "Hugo", "11987654326")]
        db.session.add_all([PipedrivePerson(id=i, name=n, phones=p) for i, n, p in people])
        when = datetime(2026, 12, 1, 12)
        db.session.add_all([
            PipedriveDeal(id=501, pipeline_id=3, stage_id=32, owner_id=sdr_pd, person_id=1, status="open", add_time=when),
            PipedriveDeal(id=502, pipeline_id=3, stage_id=32, owner_id=sdr_pd, person_id=2, status="lost",
                          lost_reason="Sem capital", add_time=when),
            PipedriveDeal(id=503, pipeline_id=3, stage_id=31, owner_id=sdr_pd, person_id=3, status="open", add_time=when),
            PipedriveDeal(id=504, pipeline_id=4, stage_id=42, owner_id=closer_pd, person_id=4, status="open",
                          add_time=when),
            PipedriveDeal(id=505, pipeline_id=3, stage_id=31, owner_id=sdr_pd, person_id=5, status="open", add_time=when),
        ])
        db.session.commit()


def test_crm_fed_by_bases_and_pipedrive(app, client):
    """Todos os contatos das bases viram leads (um por telefone). Uma vez só (carga inicial), cada lead vai para onde
    o Pipedrive diz: etapa do pré-vendas (menos a entrada) com o dono como SDR, funil dos closers no funil de vendas,
    perdido com o motivo. Depois, a etapa é do CRM: o Pipedrive não move mais quem já foi colocado."""
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    _seed_bases_and_pipedrive(app, sdr_id, closer_id)

    page = client.get("/v2/crm/leads?ver=tabela").get_data(as_text=True)  # abrir a tela já sincroniza
    assert "Atualizar com o Pipedrive" in page
    with app.app_context():
        leads = {l.name: l for l in V2Lead.query.all()}
        assert sorted(leads) == ["Ana", "Bia", "Caio", "Davi", "Eva", "Fabio", "Hugo"]  # Gil só está na entrada
        assert leads["Ana"].origin == "Base Varejo" and (leads["Ana"].sdr_stage, leads["Ana"].sdr_id) == ("novo", None)
        assert leads["Bia"].sdr_stage == "tentativa" and leads["Bia"].sdr_id is None and leads["Bia"].touch_count == 2
        assert leads["Bia"].last_contact_on == date(2026, 12, 3)
        assert leads["Davi"].sdr_stage == "novo" and leads["Davi"].touch_count == 0  # e-mail não conta
        assert (leads["Caio"].sdr_stage, leads["Caio"].sdr_id) == ("retorno", sdr_id)
        assert leads["Caio"].pd_stage == "Pré-vendas · Conectados" and leads["Caio"].pd_status == "aberto"
        assert leads["Eva"].sdr_stage == "perdido" and leads["Eva"].lost_reason == "Sem capital"
        assert (leads["Fabio"].sdr_stage, leads["Fabio"].sales_stage, leads["Fabio"].closer_id) == \
            ("reuniao", "cof", closer_id)
        assert (leads["Hugo"].sdr_stage, leads["Hugo"].sdr_id, leads["Hugo"].pd_status) == ("novo", None, "entrada")
        assert Contact.query.count() == 8  # as bases não mudam
        assert crm_sync.last_run()["result"]["from_bases"] == 7 and crm_sync.funnels_loaded()
        caio_id, eva_id = leads["Caio"].id, leads["Eva"].id
        auto = V2LeadEvent.query.filter_by(lead_id=caio_id, kind="etapa").one()
        assert auto.user_id is None and "Conectados" in auto.text

    assert "Pré-vendas · Conectados" in client.get(f"/v2/crm/leads/{caio_id}").get_data(as_text=True)
    board = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "Caio" in board and "Ana" not in board  # só cai no funil o que tem SDR
    assert "Fabio" in client.get("/v2/crm/funil-vendas").get_data(as_text=True)

    # Carga única: o negócio do Caio anda no Pipedrive e o CRM não acompanha; nada duplica
    with app.app_context():
        db.session.get(PipedriveDeal, 501).stage_id = 33
        db.session.commit()
    events = None
    with app.app_context():
        events = V2LeadEvent.query.filter_by(kind="etapa").count()
    assert client.post("/v2/crm/atualizar").status_code == 302
    with app.app_context():
        assert V2Lead.query.count() == 7 and V2LeadEvent.query.filter_by(kind="etapa").count() == events
        assert db.session.get(V2Lead, caio_id).sdr_stage == "retorno"
        assert db.session.get(V2Lead, caio_id).pd_stage == "Pré-vendas · Reunião agendada"  # a informação atualiza

    # O time tira a Eva de Perdido: fica assim
    client.post(f"/v2/crm/leads/{eva_id}/etapa", data={"etapa": "retorno"})
    with app.app_context():
        crm_sync.sync()
        assert db.session.get(V2Lead, eva_id).sdr_stage == "retorno"

    # Contato novo numa base, já com negócio em Conectados: é colocado uma vez, quando entra
    with app.app_context():
        db.session.add(Contact(base_id=Base.query.filter_by(name="Varejo").one().id, full_name="Ivo",
                               first_name="Ivo", phone="11911112222"))
        db.session.add(PipedrivePerson(id=6, name="Ivo", phones="11911112222"))
        db.session.add(PipedriveDeal(id=506, pipeline_id=3, stage_id=32, owner_id=db.session.get(User, sdr_id).pd_user_id,
                                     person_id=6, status="open", add_time=datetime(2026, 12, 5)))
        db.session.commit()
    client.post("/v2/crm/atualizar")
    with app.app_context():
        ivo = V2Lead.query.filter_by(name="Ivo").one()
        assert (ivo.sdr_stage, ivo.sdr_id) == ("retorno", sdr_id)

    table = client.get("/v2/crm/leads?ver=tabela&pipedrive=perdido").get_data(as_text=True).split("<tbody>")[1]
    assert ">Eva<" in table and ">Caio<" not in table  # o negócio dela segue perdido no Pipedrive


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
    assert "Por base" in page and "Varejo" in page and "Direcionar 8 sem SDR" in page and "com SDR ou trabalhados" in page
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

    # tabela sem filtro: uma seção por base, que carrega só a tabela dela ao abrir
    sections = client.get("/v2/crm/leads?ver=tabela").get_data(as_text=True)
    assert "v2-lead-section" in sections and "Varejo" in sections and 'name="lead"' not in sections
    assert f"base={base_id}" in sections and "parcial=1" in sections and "3 sem SDR" in sections
    part = client.get(f"/v2/crm/leads?ver=tabela&base={base_id}&parcial=1").get_data(as_text=True)
    assert "<html" not in part and "8 lead(s)" in part and f'id="direcionar-b{base_id}"' in part

    table = client.get("/v2/crm/leads?ver=tabela&pessoa=-1").get_data(as_text=True)
    assert "data-live-area" in table and "data-live" in table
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


def test_lead_sync_now_with_pipedrive(app, client, monkeypatch):
    """Botão "Sincronizar agora" da ficha: busca a pessoa (só a que bate o telefone), os negócios e as atividades dela
    na API do Pipedrive, grava no espelho e atualiza as informações do lead, sem mexer na etapa do CRM. O topo de
    todas as telas mostra quando o CRM foi sincronizado."""
    from app import pipedrive

    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    _seed_bases_and_pipedrive(app, sdr_id, closer_id)
    with app.app_context():
        sdr_pd = db.session.get(User, sdr_id).pd_user_id

    # sem chave da API: atualiza com o que já chegou
    page = client.get("/v2/crm/leads?ver=tabela").get_data(as_text=True)
    assert "v2-sync-pill" in page and "sincronizado agora" in page
    ana = _lead(app, "Ana")
    lead_page = client.get(f"/v2/crm/leads/{ana.id}").get_data(as_text=True)
    assert "Sincronizar agora" in lead_page and "Sincronizado com o Pipedrive" in lead_page
    client.post(f"/v2/crm/leads/{ana.id}/sincronizar")
    with app.app_context():
        assert "sem a chave da API" in V2LeadEvent.query.filter_by(lead_id=ana.id, kind="pipedrive").one().text

    calls = []

    def fake_get(path, params=None, timeout=15):
        calls.append(path)
        answers = {
            "/persons/search": {"data": {"items": [{"item": {"id": 9}}, {"item": {"id": 10}}]}},
            "/persons/9": {"data": {"id": 9, "name": "Ana", "phone": [{"value": "(11) 98765-4320"}]}},
            "/persons/10": {"data": {"id": 10, "name": "Outra", "phone": [{"value": "(21) 3333-4444"}]}},
            "/persons/9/deals": {"data": [{"id": 601, "pipeline_id": 3, "stage_id": 32, "person_id": 9,
                                           "status": "open", "user_id": sdr_pd, "add_time": "2026-12-10 10:00:00"}]},
            "/persons/9/activities": {"data": []},
        }
        return answers[path]

    monkeypatch.setattr(pipedrive, "api_token", lambda: "chave")
    monkeypatch.setattr(pipedrive, "_api_get", fake_get)
    page = client.post(f"/v2/crm/leads/{ana.id}/sincronizar", follow_redirects=True).get_data(as_text=True)
    assert "Sincronizado com o Pipedrive: 1 pessoa, 1 negócio e 0 atividades" in page
    assert "/persons/10/deals" not in calls  # a busca trouxe outra pessoa, que não bate o telefone
    with app.app_context():
        lead = db.session.get(V2Lead, ana.id)
        assert (lead.pd_deal_id, lead.pd_status) == (601, "aberto") and "Conectados" in lead.pd_stage
        assert lead.sdr_stage == ana.sdr_stage and lead.pd_synced_at is not None  # a etapa continua do CRM
        assert db.session.get(PipedrivePerson, 9) and db.session.get(PipedriveDeal, 601)
    assert "(direto, por este botão)" in client.get(f"/v2/crm/leads/{ana.id}").get_data(as_text=True)

    # quem não vê o lead não sincroniza
    other = add_user(app, "sdr2", pd_role="sdr")
    assert login(app, "sdr2").post(f"/v2/crm/leads/{ana.id}/sincronizar").status_code == 404


def test_each_sdr_presales_funnel_counts(app, client):
    """Cada SDR pode ter o próprio funil de pré-vendas no Pipedrive (o do Mikael, o do Paulo Victor): todos contam
    na carga, e o dono do negócio vira o SDR mesmo sem o vínculo salvo em Usuários (casa pelo nome)."""
    from app.models import PipedriveUser
    from app.v2.migrations import MIGRATIONS

    assert any(number == 7 and "SDR" in name for number, name, _fn in MIGRATIONS)
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    _seed_bases_and_pipedrive(app, sdr_id, closer_id)
    with app.app_context():
        db.session.add(PipedriveUser(id=77, name="Mikael Fernandes", role="sdr"))
        mikael = User(username="mikael", name="Mikael Fernandes")  # login sem o vínculo com o Pipedrive
        mikael.set_password("senha123")
        db.session.add(mikael)
        db.session.add(PipedrivePipeline(id=6, name="Pré-vendas Mikael"))
        db.session.add_all([PipedriveStage(id=61, pipeline_id=6, name="Novo", order_nr=1),
                            PipedriveStage(id=62, pipeline_id=6, name="Conectados", order_nr=2)])
        db.session.add_all([PipedrivePerson(id=20, name="Ana", phones="11987654320"),
                            PipedrivePerson(id=21, name="Bia", phones="11987654321")])
        db.session.add_all([
            PipedriveDeal(id=601, pipeline_id=6, stage_id=62, owner_id=77, person_id=20, status="open",
                          add_time=datetime(2026, 12, 5, 12)),
            PipedriveDeal(id=602, pipeline_id=6, stage_id=61, owner_id=77, person_id=21, status="open",
                          add_time=datetime(2026, 12, 5, 12)),
        ])
        db.session.commit()
        mikael_id = mikael.id

    client.get("/v2/crm/leads?ver=tabela")
    with app.app_context():
        ana = V2Lead.query.filter_by(name="Ana").one()
        assert (ana.sdr_stage, ana.sdr_id) == ("retorno", mikael_id) and ana.pd_stage == "Pré-vendas Mikael · Conectados"
        bia = V2Lead.query.filter_by(name="Bia").one()
        assert bia.pd_status == "entrada" or bia.pd_deal_id is None  # na entrada do funil dele: não conta
        assert crm_sync.presales_pipelines(4) == {3, 6}
    report = client.get("/v2/crm/").get_data(as_text=True)
    assert "Conferência da carga do Pipedrive" in report and "Pré-vendas Mikael" in report and "Mikael Fernandes" in report


def test_master_dates_steps_and_badges(app, client):
    """Admin master muda a data dos registros (para lançar dados antigos) e anota com data passada; as etapas da
    ficha terminam em ganho ou perdido na mesma casa; admin e admin master são crachás que não tiram a função."""
    from .test_v2 import make_master
    from app.v2 import secoes

    sdr_id = add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")
    sdr.post("/v2/crm/leads/novo", data={"nome": "Joana Lima", "telefone": "(21) 98765-1111", "categoria": "inbound"})
    lead = _lead(app, "Joana Lima")
    url = f"/v2/crm/leads/{lead.id}"
    sdr.post(f"{url}/etapa", data={"etapa": "tentativa"})
    sdr.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": crm.SDR_LOST[0]})
    with app.app_context():
        lost = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="etapa", to_stage="perdido").one()
        created = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="criado").one()

    page = client.get(url).get_data(as_text=True)
    steps = page.split('class="v2-steps is-even"')[1].split("</ol>")[0]
    assert "is-current is-lost is-end" in steps and steps.count("<li") == 5  # Perdido ocupa a casa do ganho
    assert "Reunião agendada" not in steps and "v2-mark is-lost" in page
    assert "Alterar data" not in page  # admin comum não muda datas

    # só o admin master
    client.post(f"{url}/registros/{lost.id}/data", data={"quando": "2025-03-10T09:30"})  # recusado (403)
    with app.app_context():
        assert db.session.get(V2LeadEvent, lost.id).at.year != 2025
    make_master(app)
    page = client.get(url).get_data(as_text=True)
    assert "Alterar data" in page and 'name="quando"' in page
    client.post(f"{url}/registros/{created.id}/data", data={"quando": "2025-03-01T08:00"})
    client.post(f"{url}/registros/{lost.id}/data", data={"quando": "2025-03-10T09:30"})
    future = (now_br() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"{url}/registros/{lost.id}/data", data={"quando": future})  # futuro: recusa
    client.post(f"{url}/nota", data={"texto": "Ligação antiga", "quando": "2025-03-05T14:00"})
    with app.app_context():
        fresh = db.session.get(V2Lead, lead.id)
        assert fresh.created_at == datetime(2025, 3, 1, 8, 0) and fresh.sdr_stage_at == datetime(2025, 3, 10, 9, 30)
        note = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="nota").one()
        assert note.at == datetime(2025, 3, 5, 14, 0)
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, kind="dados").count() == 2  # cada mudança registrada

    # crachá não tira a função: admin master com função de SDR e cargo escrito
    with app.app_context():
        admin = User.query.filter_by(username="admin").one()
        admin_id = admin.id
    client.post(f"/v2/configuracoes/acessos/{admin_id}", data={"funcao": "sdr", "cargo": "Implantador"})
    with app.app_context():
        admin = db.session.get(User, admin_id)
        assert secoes.function_of(admin) == "sdr" and admin.v2_level == "Implantador"
        assert admin.v2_badges == ["Admin master"] and secoes.profile_of(admin)[0] == "admin"  # vê tudo
        assert admin_id in [u.id for u in crm.sdr_choices()] and sdr_id in [u.id for u in crm.sdr_choices()]
    shell = client.get("/v2/crm/leads").get_data(as_text=True)
    assert "Implantador" in shell and "v2-badge-mini" in shell and "data-back" in shell
    # função de implantador (como no protótipo), sem cargo escrito: aparece pelo nome da função
    client.post(f"/v2/configuracoes/acessos/{admin_id}", data={"funcao": "implantador", "cargo": ""})
    with app.app_context():
        admin = db.session.get(User, admin_id)
        assert secoes.function_of(admin) == "implantador" and admin.v2_level == "Implantador"
        assert admin_id not in [u.id for u in crm.sdr_choices()]
    assert 'value="implantador"' in client.get("/v2/configuracoes/acessos").get_data(as_text=True)

"""CRM próprio da nova versão (2.0.0-alfa.6): leads, funil de prospecção (SDR), funil de vendas (closer), reuniões
com no-show e o registro de tudo o que acontece com cada lead."""

import io
from datetime import date, datetime, timedelta

from app.goals import now_br
from app.models import (Activity, ActivityUpload, Base, Contact, PipedriveDeal, PipedrivePerson, PipedrivePipeline,
                        PipedriveStage, User, db)
from app.v2 import crm, resumo_reuniao
from app.v2.models import V2Lead, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2 import add_user


def _when(hours: float) -> str:
    """Horário futuro dentro do expediente do closer (dia útil, às 14h), a qualquer hora que o teste rode: desde a
    2.0.0-alfa.189 a reunião fora do horário de operação é recusada."""
    day = now_br() + timedelta(hours=hours)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return day.strftime("%Y-%m-%dT14:00")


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


QUAL = {"q_vendas": "Sim", "q_atual": "Corretor de imóveis", "q_fin": "Sim", "q_empreender": "Sim",
        "q_desafio": "Captar clientes", "s2_grav": "https://gravacao.example.com/1"}


def _qualify(client, url):
    """A reunião só é agendada com a qualificação do SDR completa (2.0.0-alfa.15)."""
    assert client.post(f"{url}/qualificacao", data=QUAL).status_code == 302


def test_crm_lead_through_both_funnels(app, client, monkeypatch):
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
    page = sdr.get(url, follow_redirects=True).get_data(as_text=True)  # a ficha não abre: volta para o pipeline
    assert "Maria Silva está em Lead novo" in page and "Iniciar contato" in page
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
    _qualify(sdr, url)
    sdr.post(f"{url}/reuniao", data={"quando": _when(24), "closer": closer_id, "tipo": "online",
                                     "link": "https://meet.example.com/x", "email": "maria@exemplo.com"})
    lead = _lead(app, "Maria Silva")
    assert lead.sdr_stage == "reuniao" and lead.sales_stage == "reuniao" and lead.closer_id == closer_id
    assert lead.email == "maria@exemplo.com"
    with app.app_context():
        first = V2Meeting.query.filter_by(lead_id=lead.id).one()
        assert first.status == "agendada" and not first.rescheduled and first.sdr_id == sdr_id
        first_id = first.id

    # o closer vê o lead no funil de vendas dele (desde a 2.0.0-alfa.81 ele registra o resultado também antes do
    # horário: test_v2_ajustes_alfa81); o SDR não registra nem antes
    board = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert "Maria Silva" in board and "Pipeline Closer – Closer" in board
    assert sdr.post(f"/v2/crm/reunioes/{first_id}/resultado", data={"resultado": "compareceu"}).status_code in (302, 403)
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
    sdr.post(f"{url}/reuniao", data={"quando": _when(48), "closer": closer_id, "tipo": "presencial", "local": "best",
                                     "andar": "30", "sala": "4"})
    with app.app_context():
        meetings = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id).all()
        assert [m.status for m in meetings] == ["noshow_lead", "agendada"] and meetings[1].rescheduled
        second_id = meetings[1].id
    # closer não avança no funil de vendas antes de registrar o comparecimento
    closer.post(f"{url}/vendas", data={"etapa": "cof"})
    assert _lead(app, "Maria Silva").sales_stage == "reuniao"
    _past(app, second_id)
    monkeypatch.setattr(resumo_reuniao, "fetch", lambda url: "")  # sem acessar o site do Granola
    closer.post(f"/v2/crm/reunioes/{second_id}/resultado",
                data={"resultado": "compareceu", "granola": "https://notes.granola.ai/d/abc"})
    lead = _lead(app, "Maria Silva")
    # 2.0.0-alfa.74: o comparecimento é o ganho do SDR (Reunião realizada); no funil de vendas segue em Reunião agendada
    assert lead.sdr_stage == "realizada" and lead.sales_stage == "aguarda_cof"  # 2.0.0-alfa.185
    # SDR não mexe mais no card depois do resultado
    sdr.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": crm.SDR_LOST[0]})
    assert _lead(app, "Maria Silva").sdr_stage == "realizada"
    for stage in ("cof", "apto_cfe", "assinatura", "ganho"):
        closer.post(f"{url}/vendas", data={"etapa": stage})
    assert _lead(app, "Maria Silva").sales_stage == "assinatura"  # o ganho pede o implantador (2.0.0-alfa.22)
    impl_id = add_user(app, "implantador")
    with app.app_context():
        from app.models import User as Login
        from app.v2 import secoes

        secoes.save_access(Login.query.filter_by(username="implantador").one(), "implantador", [], None)
    closer.post(f"{url}/vendas", data={"etapa": "ganho", "implantador": impl_id})
    assert _lead(app, "Maria Silva").sales_stage == "ganho"
    assert _lead(app, "Maria Silva").onb_stage == "inicio" and _lead(app, "Maria Silva").impl_id == impl_id
    # Perda pede motivo
    closer.post(f"{url}/vendas", data={"etapa": "perda"})
    assert _lead(app, "Maria Silva").sales_stage == "ganho"

    # registro: cada movimento, nos dois funis, com quem fez
    with app.app_context():
        events = V2LeadEvent.query.filter_by(lead_id=lead.id).order_by(V2LeadEvent.id).all()
        sdr_moves = [(e.from_stage, e.to_stage) for e in events if e.kind == "etapa" and e.funnel == "sdr"]
        assert sdr_moves == [("novo", "tentativa"), ("tentativa", "reuniao"), ("reuniao", "reagendar"),
                             ("reagendar", "reuniao"), ("reuniao", "realizada")]
        sales_moves = [e.to_stage for e in events if e.kind == "etapa" and e.funnel == "vendas"]
        assert sales_moves == ["reuniao", None, "reuniao", "aguarda_cof", "cof", "apto_cfe", "assinatura", "ganho"]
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
    assert "<h1>Painel</h1>" in painel and "ganhos do SDR" in painel
    with app.app_context(), app.test_request_context():
        from flask_login import login_user

        from app.models import User

        login_user(User.query.filter_by(username="admin").one())
        rates, by_sdr = crm.rates(now_br().date().replace(day=1), "sdr_id")
    assert rates.rescheduled == 1 and rates.scheduled == 1
    # 2.0.0-alfa.28: as reuniões moram no Painel; o endereço antigo leva à parte delas
    assert 'id="reunioes"' in painel and "Taxa de no-show" in painel and "Compareceu" in painel
    old = client.get("/v2/crm/reunioes?mes=2026-01")
    assert old.status_code == 302 and old.headers["Location"].endswith("/v2/crm/?mes=2026-01#reunioes")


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
        assert V2Lead.query.count() == 0  # desde a 2.0.0-alfa.14 as bases do sistema atual não viram leads
    csv = "nome,telefone\n" + "".join(f"Contato {i},1198765432{i}\n" for i in range(3))
    client.post("/v2/crm/bases/nova", data={"nome": "Varejo", "categoria": "outbound",
                                            "file": (io.BytesIO(csv.encode()), "varejo.csv")},
                content_type="multipart/form-data")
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
    assert "Contato 0" in board and "Aguardando iniciar o contato" not in board
    assert "Contato 0" not in outro.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert outro.get(f"/v2/crm/leads/{lead_id}").status_code == 404  # lead de outro SDR
    assert sdr.get(f"/v2/crm/leads/{lead_id}").headers["Location"].startswith("/v2/crm/funil-prospeccao?busca=")
    # SDR não tem a lista de leads nem o botão de atualizar
    assert sdr.get("/v2/crm/leads").status_code == 302
    assert sdr.get("/v2/crm/bases").status_code == 302
    # menu do SDR: o Painel (com as reuniões dele) e o funil de prospecção; sem funil de vendas
    nav = sdr.get("/v2/crm/funil-prospeccao").get_data(as_text=True).split('class="v2-nav"')[1].split("</nav>")[0]
    assert ">Pipeline SDR<" in nav and ">Painel<" in nav and ">Reuniões<" not in nav and ">Pipeline Closer<" not in nav
    painel = sdr.get("/v2/crm/")
    assert painel.status_code == 200 and 'id="reunioes"' in painel.get_data(as_text=True)
    assert ">Leads<" not in painel.get_data(as_text=True).split('class="v2-toolbar"')[1].split("</div>\n</div>")[0]
    assert 'data-group="sdr"' in nav and 'data-group="closer"' not in nav  # o SDR não vê o grupo Closer


def test_crm_tables_are_v2_only(app):
    """O CRM grava só em tabelas v2_ e tem migração numerada."""
    from app.v2.migrations import MIGRATIONS

    assert all(t.startswith("v2_") for t in (V2Lead.__tablename__, V2LeadEvent.__tablename__,
                                             V2Meeting.__tablename__))
    assert any(number == 4 and "CRM" in name for number, name, _fn in MIGRATIONS)
    assert any(number == 5 and "CRM" in name for number, name, _fn in MIGRATIONS)
    assert any(number == 6 and "Leads" in name for number, name, _fn in MIGRATIONS)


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
    # lead perdido: a ficha mostra a perda no topo (sem a barra de etapas) e a marca no registro
    assert 'class="bp-steps"' not in page and "<b>Perdido</b>" in page and crm.SDR_LOST[0] in page
    assert "v2-mark is-lost" in page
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
    # a anotação leva a data e hora do registro, sem campo de data (2.0.0-alfa.62); uma data enviada é ignorada
    assert 'class="v2-when"' not in page
    client.post(f"{url}/nota", data={"texto": "Ligação antiga", "quando": "2025-03-05T14:00"})
    with app.app_context():
        fresh = db.session.get(V2Lead, lead.id)
        assert fresh.created_at == datetime(2025, 3, 1, 8, 0) and fresh.sdr_stage_at == datetime(2025, 3, 10, 9, 30)
        note = V2LeadEvent.query.filter_by(lead_id=lead.id, kind="nota").one()
        assert note.at.year != 2025 and abs((now_br() - note.at).total_seconds()) < 120
        note_id = note.id
    client.post(f"{url}/registros/{note_id}/data", data={"quando": "2025-03-05T14:00"})  # o master corrige depois
    with app.app_context():
        assert db.session.get(V2LeadEvent, note_id).at == datetime(2025, 3, 5, 14, 0)
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, kind="dados").count() == 3  # cada mudança registrada (a da nota também)

    # crachá não tira o cargo: admin master com cargo de SDR (dado em Usuários)
    with app.app_context():
        admin = User.query.filter_by(username="admin").one()
        admin_id = admin.id
    client.post(f"/v2/configuracoes/usuarios/{admin_id}/acesso", data={"cargo": "sdr"})
    with app.app_context():
        admin = db.session.get(User, admin_id)
        assert secoes.function_of(admin) == "sdr" and admin.v2_level == "SDR"
        assert admin.v2_badges == ["Admin master"] and secoes.profile_of(admin)[0] == "admin"  # vê tudo
        assert admin_id in [u.id for u in crm.sdr_choices()] and sdr_id in [u.id for u in crm.sdr_choices()]
    shell = client.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    assert "v2-badge-mini" in shell and "data-back" not in shell  # sem seta de voltar no topo (2.0.0-alfa.35)
    # cargo de implantador (como no protótipo)
    client.post(f"/v2/configuracoes/usuarios/{admin_id}/acesso", data={"cargo": "implantador"})
    with app.app_context():
        admin = db.session.get(User, admin_id)
        assert secoes.function_of(admin) == "implantador" and admin.v2_level == "Implantador"
        assert admin_id not in [u.id for u in crm.sdr_choices()]
    assert 'value="implantador"' in client.get(f"/v2/configuracoes/usuarios/{admin_id}/editar").get_data(as_text=True)


def test_pipelines_without_explanations(app, client):
    """2.0.0-alfa.33: os quadros dos funis (SDR, closer e onboarding) ficam só com o título, os filtros e as
    colunas: saem o selo CRM próprio, a explicação, a nota de ordenação e o rodapé da versão."""
    for url in ("/v2/crm/funil-prospeccao", "/v2/crm/funil-vendas", "/v2/onboarding/funil"):
        page = client.get(url).get_data(as_text=True)
        assert 'class="v2-col' in page or "Nenhum lead" in page, url
        for text in ("CRM próprio", "Clique num lead", "fica em cima", 'class="app-version"'):
            assert text not in page, (url, text)
    assert 'class="app-version"' in client.get("/v2/crm/").get_data(as_text=True)  # as outras telas mantêm

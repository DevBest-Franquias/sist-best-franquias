"""2.0.0-alfa.14: o CRM para de trazer as bases do sistema atual e o Pipedrive; as bases do sistema atual voltam para
Dados do Pipedrive; a 2.0 ganha as próprias Bases de leads; a tela de Leads vira uma tabela só, com funil e etapa,
responsável, tempo na etapa e próximo passo."""

import io
import json
from datetime import timedelta

from openpyxl import load_workbook
from sqlalchemy import text

from app.goals import now_br
from app.models import Base, Contact, db
from app.v2 import migrations
from app.v2 import atividades
from app.v2.models import V2Document, V2Lead, V2LeadBase, V2LeadBaseFile, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2 import add_user


def _csv(rows) -> io.BytesIO:
    return io.BytesIO(("nome,telefone,email\n" + "".join(f"{n},{p},{e}\n" for n, p, e in rows)).encode())


def _new_base(client, name="Varejo", rows=None, **extra):
    rows = rows if rows is not None else [(f"Lead {chr(65 + i)}", f"1198765430{i}", "") for i in range(6)]
    data = {"nome": name, "categoria": "outbound", "file": (_csv(rows), f"{name}.csv"), **extra}
    return client.post("/v2/crm/bases/nova", data=data, content_type="multipart/form-data")


def test_legacy_bases_no_longer_feed_the_crm(app, client):
    """Contatos das bases do sistema atual não viram leads, nem ao abrir o CRM; a tela de Bases do sistema atual
    abre de novo (não leva mais para Leads) e fica em Dados do Pipedrive."""
    with app.app_context():
        base = Base(name="Legado")
        db.session.add(base)
        db.session.flush()
        db.session.add(Contact(base_id=base.id, full_name="Contato Legado", first_name="Contato", phone="11987650000"))
        db.session.commit()
    for path in ("/v2/crm/", "/v2/crm/bases/inseridos", "/v2/crm/funil-prospeccao", "/v2/crm/bases"):
        assert client.get(path).status_code == 200, path
    with app.app_context():
        assert V2Lead.query.count() == 0
    legacy = client.get("/v2/comercial/bases/")
    assert legacy.status_code == 200 and "Legado" in legacy.get_data(as_text=True)
    assert client.post("/v2/crm/atualizar").status_code in (404, 405)  # o botão de sincronizar saiu
    page = client.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    assert "v2-sync-pill" not in page and "Atualizar com o Pipedrive" not in page


def test_lead_bases_import_direct_and_manage(app, client):
    ana = add_user(app, "ana", pd_role="sdr")
    bia = add_user(app, "bia", pd_role="sdr")
    empty = client.get("/v2/crm/bases").get_data(as_text=True)
    assert "Nenhuma base de leads ainda" in empty and "Nova base de leads" in empty

    rows = [(f"Lead {chr(65 + i)}", f"1198765430{i}", f"lead{i}@x.com") for i in range(6)]
    rows += [("Repetido", "11987654300", ""), ("Sem Telefone", "123", "")]
    response = _new_base(client, rows=rows, origem="Google Ads", canais=["ligacao", "whatsapp", "email"],
                         canais_enviados="1")
    with app.app_context():
        base = V2LeadBase.query.one()
        base_id = base.id
        assert response.headers["Location"].endswith(f"/v2/crm/bases/{base_id}")
        assert base.channel_list == ["ligacao", "whatsapp", "email"] and base.lead_origin == "Google Ads"
        leads = V2Lead.query.order_by(V2Lead.id).all()
        assert len(leads) == 6 and {l.lead_base_id for l in leads} == {base_id}
        assert {l.sdr_id for l in leads} == {None} and {l.origin for l in leads} == {"Google Ads"}
        assert leads[0].email == "lead0@x.com" and V2LeadEvent.query.filter_by(kind="criado").count() == 6
        assert V2LeadBaseFile.query.one().imported == 6
        assert Contact.query.count() == 0 and Base.query.count() == 0  # nada nas tabelas do sistema atual
    detail = client.get(f"/v2/crm/bases/{base_id}").get_data(as_text=True)
    assert "Lead A" in detail and "Direcionar 6 sem SDR" in detail and 'id="direcionar-marcados"' in detail

    # outra planilha na mesma base: telefone que já é de lead do CRM não entra de novo
    more = [("Lead A de novo", "11987654300", ""), ("Lead Novo", "21987654321", "")]
    client.post(f"/v2/crm/bases/{base_id}/importar", data={"file": (_csv(more), "mais.csv")},
                content_type="multipart/form-data")
    with app.app_context():
        assert V2Lead.query.count() == 7 and V2LeadBaseFile.query.count() == 2
    files = client.get(f"/v2/crm/bases/{base_id}/arquivos").get_json()
    assert [f["imported"] for f in files["files"]] == [1, 6]
    assert client.get(files["files"][0]["url"]).data.startswith(b"nome,telefone")
    # base só com telefones que já estão no CRM não é criada
    _new_base(client, name="Copia", rows=[("Lead A", "11987654300", "")])
    with app.app_context():
        assert V2LeadBase.query.count() == 1

    # direcionar: quantos para cada SDR, um para cada por vez
    client.post(f"/v2/crm/bases/{base_id}/direcionar", data={f"qtd_{ana}": "3", f"qtd_{bia}": "2"})
    with app.app_context():
        counts = dict(db.session.query(V2Lead.sdr_id, db.func.count(V2Lead.id)).group_by(V2Lead.sdr_id).all())
        assert counts == {ana: 3, bia: 2, None: 2}
        free = [l.id for l in V2Lead.query.filter(V2Lead.sdr_id.is_(None)).order_by(V2Lead.id)]
    client.post("/v2/crm/leads/direcionar", data={"lead": free[:1], "sdr": bia})
    with app.app_context():
        assert V2Lead.query.filter_by(sdr_id=bia).count() == 3
    sdr_board = login(app, "ana").get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert sdr_board.count('class="v2-deal is-waiting"') == 3

    # o SDR não abre as bases nem direciona
    sdr = login(app, "ana")
    assert sdr.get("/v2/crm/bases").status_code == 302
    assert sdr.post(f"/v2/crm/bases/{base_id}/direcionar", data={f"qtd_{ana}": "1"}).status_code in (302, 403, 404)
    with app.app_context():
        assert V2Lead.query.filter_by(sdr_id=ana).count() == 3

    # editar, prioridade, foco, exportar
    client.post(f"/v2/crm/bases/{base_id}/editar", data={"nome": "Varejo SP", "descricao": "Feira", "origem": "",
                                                         "categoria": "inbound"})
    client.post(f"/v2/crm/bases/{base_id}/prioridade", data={"prioridade": "A"})
    client.post(f"/v2/crm/bases/{base_id}/foco", data={"recado": "Prioridade da semana"})
    with app.app_context():
        base = db.session.get(V2LeadBase, base_id)
        assert (base.name, base.description, base.lead_origin, base.category, base.priority, base.is_focus) == (
            "Varejo SP", "Feira", "Varejo SP", "inbound", "A", True)
    listing = client.get("/v2/crm/bases").get_data(as_text=True)
    assert "Varejo SP" in listing and "Foco do gestor" in listing and "Prioridade da semana" in listing
    sheet = load_workbook(io.BytesIO(client.get(f"/v2/crm/bases/{base_id}/exportar.xlsx").data)).active
    values = list(sheet.values)
    assert values[0][0] == "Nome" and len(values) == 8

    # excluir: confere o nome; leva os leads que ninguém trabalhou, os direcionados ficam no CRM sem base
    client.post(f"/v2/crm/bases/{base_id}/excluir", data={"confirm_name": "errado"})
    with app.app_context():
        assert V2LeadBase.query.count() == 1
    client.post(f"/v2/crm/bases/{base_id}/excluir", data={"confirm_name": "Varejo SP"})
    with app.app_context():
        assert V2LeadBase.query.count() == 0 and V2LeadBaseFile.query.count() == 0
        assert V2Lead.query.count() == 6 and {l.lead_base_id for l in V2Lead.query} == {None}


def test_leads_table_like_the_mockup(app, client):
    """Leads: busca, Importar leads, Novo lead, filtros de funil, origem e responsável, contagem e as colunas Nome,
    Telefone, Origem, Funil · etapa, Responsável, Na etapa há e Próximo passo."""
    ana = add_user(app, "ana", pd_role="sdr")
    closer = add_user(app, "carla", pd_role="closer")
    _new_base(client, rows=[("Lead A", "11987654300", ""), ("Lead B", "11987654301", ""),
                            ("Lead C", "11987654302", "")], origem="Instagram")
    client.post("/v2/crm/leads/novo", data={"nome": "Lead Manual", "telefone": "21987654399", "categoria": "inbound",
                                            "origem": "Indicação"})
    now = now_br()
    with app.app_context():
        a, b, c = (V2Lead.query.filter_by(name=n).one() for n in ("Lead A", "Lead B", "Lead C"))
        a.sdr_id, a.sdr_stage_at = ana, now - timedelta(days=3, hours=1, minutes=5)
        b.sdr_id, b.sdr_stage, b.closer_id, b.sales_stage, b.sales_stage_at = ana, "reuniao", closer, "reuniao", now
        c.sdr_id, c.sdr_stage, c.closer_id, c.sales_stage, c.sales_stage_at = ana, "reuniao", closer, "reuniao", now
        db.session.add(V2Meeting(lead_id=b.id, sdr_id=ana, closer_id=closer, starts_at=now - timedelta(days=2),
                                 status="agendada", created_at=now))
        db.session.add(V2Meeting(lead_id=c.id, sdr_id=ana, closer_id=closer, starts_at=now + timedelta(days=9),
                                 status="agendada", created_at=now))
        db.session.commit()
        for lead in (b, c):  # 2.0.0-alfa.92: no Pipeline Closer, só com a atividade da reunião
            atividades.on_meeting(lead, V2Meeting.query.filter_by(lead_id=lead.id).one(), ana)
        db.session.commit()

    # 2.0.0-alfa.57: a tela Leads saiu. Os inseridos individualmente têm tela própria (em Bases de leads), com a
    # mesma tabela; os leads das bases ficam nos pipelines.
    page = client.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    for text_ in ("Buscar por nome, e-mail ou telefone", "Novo lead", "<b>1</b> lead", "<th>Nome</th>",
                  "<th>Funil · etapa</th>", "<th>Na etapa há</th>", "<th>Próximo passo</th>", "SDR · Lead novo",
                  "Aguardando iniciar o contato", "Lead Manual", "Indicação"):
        assert text_ in page, text_
    assert "Lead A" not in page and "Instagram" not in page and "Todos os funis" not in page

    def count(**args):
        html = client.get("/v2/crm/bases/inseridos", query_string=args).get_data(as_text=True)
        return int(html.split("data-live-count><b>")[1].split("<")[0])

    assert count(busca="Manual") == 1 and count(busca="987654399") == 1 and count(busca="987654301") == 0
    vendas = client.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert "Lead B" in vendas and "Lead C" in vendas
    assert "Lead A" in client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)


def test_ver_todos_abre_a_etapa_inteira_no_pipeline(app, client, monkeypatch):
    """2.0.0-alfa.57: "ver todos" de uma coluna cheia abre a etapa inteira no próprio pipeline (não mais em Leads)."""
    from app.v2 import crm

    ana = add_user(app, "ana", pd_role="sdr")
    for name, phone in (("Lead Um", "11987654311"), ("Lead Dois", "11987654312")):
        client.post("/v2/crm/leads/novo", data={"nome": name, "telefone": phone, "categoria": "inbound", "sdr": ana})
    monkeypatch.setattr(crm, "MAX_CARDS", 1)
    board = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "+1 lead(s) nesta etapa" in board and 'href="/v2/crm/funil-prospeccao?etapa=novo#etapa-novo">ver todos' in board
    assert "/v2/crm/leads?" not in board and 'id="etapa-novo"' in board
    full = client.get("/v2/crm/funil-prospeccao?etapa=novo").get_data(as_text=True)
    assert "Lead Um" in full and "Lead Dois" in full and "nesta etapa" not in full
    old = client.get("/v2/crm/leads?etapa=novo&busca=Lead")
    assert old.status_code == 302 and "/v2/crm/funil-prospeccao?" in old.headers["Location"]
    assert "etapa=novo" in old.headers["Location"] and "busca=Lead" in old.headers["Location"]


def test_menu_saved_by_master_gets_legacy_bases_back(app):
    """Migração 8: no menu salvo pelo master, só Bases, Fila e Ligações mudam (para Dados do Pipedrive)."""
    saved = {"sections": [{"id": "crm", "label": "Meu CRM", "icon": "kanban", "status": "",
                           "pages": ["crm.leads", "fila", "ligacoes"]},
                          {"id": "pipedrive", "label": "Pipe", "icon": "database", "status": "", "pages": ["metas"]}],
             "hidden": ["bases", "envios"]}
    with app.app_context():
        db.session.add(V2Document(space="menu", collection="config", doc_id="principal", data=json.dumps(saved)))
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._bases_de_volta(conn)
        data = json.loads(V2Document.query.filter_by(space="menu").one().data)
        assert data["sections"][0] == {"id": "crm", "label": "Meu CRM", "icon": "kanban", "status": "",
                                       "pages": ["crm.leads"]}
        assert data["sections"][1]["pages"] == ["metas", "bases", "fila", "ligacoes"]
        assert data["hidden"] == ["envios"]
        from app.v2 import menu
        sections, _hidden = menu.load()
        crm_pages = next(s for s in sections if s["id"] == "crm")["pages"]
        assert "bases" in crm_pages  # Bases de leads (as do sistema atual) no Comercial desde a 2.0.0-alfa.45
        applied = {r[0] for r in db.session.execute(text("SELECT version FROM v2_schema_migration"))}
        assert 8 in applied


def test_menu_by_area(app, client):
    """Migração 11: menu por área. CRM vira Time comercial com o COF; Comissões vão para o Ongoing."""
    saved = {"sections": [{"id": "crm", "label": "CRM", "icon": "kanban", "status": "", "pages": ["crm.leads"]},
                          {"id": "cof", "label": "COF", "icon": "clipboard-check", "status": "andamento",
                           "pages": ["cof"]},
                          {"id": "comissoes", "label": "Comissões", "icon": "coins", "status": "andamento",
                           "pages": ["comissoes"]},
                          {"id": "ongoing", "label": "Ongoing", "icon": "repeat", "status": "",
                           "pages": ["ongoing.painel"]}],
             "hidden": []}
    with app.app_context():
        db.session.add(V2Document(space="menu", collection="config", doc_id="principal", data=json.dumps(saved)))
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._menu_por_area(conn)
        data = json.loads(V2Document.query.filter_by(space="menu").one().data)
        assert [s["id"] for s in data["sections"]] == ["crm", "ongoing"]
        assert data["sections"][0]["label"] == "Time comercial" and data["sections"][0]["pages"] == ["crm.leads", "cof"]
        assert data["sections"][1]["pages"] == ["ongoing.painel", "comissoes"]
        V2Document.query.filter_by(space="menu").delete()
        db.session.commit()
        from app.v2 import menu
        sections, _hidden = menu.load()  # menu padrão: o mesmo desenho
        by_id = {s["id"]: s for s in sections}
        assert "cof" not in by_id and "comissoes" not in by_id
        assert by_id["crm"]["label"] == "Comercial" and "cof" in by_id["crm"]["pages"]  # 2.0.0-alfa.21 (no fim até a alfa.40)
        assert by_id["ongoing"]["pages"] == ["ongoing.painel", "comissoes"]


def test_areas_in_top_list_order(app):
    """Migração 14: no menu salvo, as cinco áreas vão para a ordem da lista do topo (Marketing, Comercial, Onboarding,
    Ongoing, Gestão à Vista), as outras seções ficam depois na ordem em que estavam e Time comercial vira Comercial.
    Nome, ícone e telas que o master escolheu continuam."""
    def sec(sid, label, pages):
        return {"id": sid, "label": label, "icon": "layers", "status": "", "pages": pages}

    saved = {"sections": [sec("crm", "Time comercial", ["crm.leads", "cof"]), sec("extra", "Contratos", ["comissoes"]),
                          sec("onboarding", "Implantação", ["onboarding.painel"]), sec("ongoing", "Ongoing", []),
                          sec("marketing", "Marketing", ["marketing.painel"]), sec("pipedrive", "Pipedrive", ["fila"]),
                          sec("gestao", "Gestão à Vista", ["gestao.painel"])],
             "hidden": ["pipeline"]}
    with app.app_context():
        db.session.add(V2Document(space="menu", collection="config", doc_id="principal", data=json.dumps(saved)))
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._areas_no_topo(conn)
        data = json.loads(V2Document.query.filter_by(space="menu").one().data)
        assert [s["id"] for s in data["sections"]] == ["marketing", "crm", "onboarding", "ongoing", "gestao", "extra",
                                                      "pipedrive"]
        by_id = {s["id"]: s for s in data["sections"]}
        assert by_id["crm"]["label"] == "Comercial" and by_id["crm"]["pages"] == ["crm.leads", "cof"]
        assert by_id["onboarding"]["label"] == "Implantação" and data["hidden"] == ["pipeline"]


def test_sheet_model(app, client):
    """O formulário mostra as colunas que o sistema lê; o modelo baixado, preenchido, importa sem levar o exemplo."""
    page = client.get("/v2/crm/bases").get_data(as_text=True)
    assert "Como montar a planilha" in page and "/v2/crm/bases/modelo.xlsx" in page
    wb = load_workbook(io.BytesIO(client.get("/v2/crm/bases/modelo.xlsx").data))
    assert wb.sheetnames == ["Leads", "Exemplo"] and wb["Leads"].max_row == 1
    wb["Leads"].append(["Ana Lima", "(11) 98888-7777", "ana@exemplo.com"])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    client.post("/v2/crm/bases/nova", data={"nome": "Do modelo", "categoria": "outbound", "file": (buffer, "m.xlsx")},
                content_type="multipart/form-data")
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.name, lead.phone, lead.email) == ("Ana Lima", "11988887777", "ana@exemplo.com")
        base_id = lead.lead_base_id
    assert "Como montar a planilha" in client.get(f"/v2/crm/bases/{base_id}").get_data(as_text=True)



def test_lead_bases_is_the_legacy_screen_with_manual_leads(app, client):
    """2.0.0-alfa.45: Bases de leads do menu é a tela de bases do sistema atual, sem abas (as bases do CRM saíram do
    menu), com o quadro "Inseridos individualmente no sistema": os leads cadastrados um a um no CRM."""
    with app.app_context():
        base = Base(name="Varejo")
        db.session.add(base)
        db.session.flush()
        db.session.add(Contact(base_id=base.id, full_name="Contato Legado", first_name="Contato", phone="11987650000"))
        db.session.commit()
    _new_base(client, name="Planilha", rows=[("Da Planilha", "11987654001", "")])
    for name, phone in (("Manual Um", "11987654002"), ("Manual Dois", "11987654003")):
        client.post("/v2/crm/leads/novo", data={"nome": name, "telefone": phone, "categoria": "inbound"})
    with app.app_context():
        lead = V2Lead.query.filter_by(name="Manual Dois").one()
        lead.sdr_stage = "tentativa"
        db.session.commit()
    page = client.get("/v2/comercial/bases/").get_data(as_text=True)
    nav = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'is-active" href="/v2/comercial/bases/"' in nav and nav.count(">Bases de leads<") == 1
    assert 'href="/v2/crm/bases"' not in nav and "Bases do CRM" not in page and 'role="tablist"' not in page
    # 2.0.0-alfa.48: título Bases de leads e cards como nas outras telas, sem o bloco roxo nem os textos dele
    assert "<h1>Bases de leads</h1>" in page and 'class="hero' not in page and "Quanto de cada base" not in page
    assert '<h2 class="v2-bases-title">Bases</h2>' in page  # 2.0.0-alfa.49: entre os números e as bases
    assert ">Importar contatos<" in page and ">Cadastrar<" not in page and "Nova base ou importar" not in page and ">Envios<" not in page.split('class="v2-nav"')[1].split("</nav>")[0]
    card = page.split("base-card-manual")[1].split("base-card-foot")[0]
    assert "Inseridos individualmente no sistema" in card and "<strong>2</strong>" in card  # o da planilha não conta
    assert 'href="/v2/crm/bases/inseridos"' in card and "Trabalhados" in card
    leads = client.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    assert "<h1>Inseridos individualmente no sistema</h1>" in leads
    assert "Manual Um" in leads and "Manual Dois" in leads and "Da Planilha" not in leads
    nav = leads.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'is-active" href="/v2/comercial/bases/"' in nav  # acende Bases de leads no menu
    old = client.get("/v2/crm/leads?base=avulsos")  # endereço antigo (a tela Leads saiu na 2.0.0-alfa.57)
    assert old.status_code == 302 and old.headers["Location"].endswith("/v2/crm/bases/inseridos")
    # as bases do CRM continuam abrindo pelo endereço (Importar leads, ver todos do pipeline) e acendem Bases de leads
    crm_bases = client.get("/v2/crm/bases").get_data(as_text=True)
    assert 'is-active" href="/v2/comercial/bases/"' in crm_bases and 'role="tablist"' not in crm_bases


def test_novo_lead_pelo_pipeline(app, client):
    """2.0.0-alfa.54: Novo lead no Pipeline SDR abre o cadastro ali mesmo (sem a lista de leads), volta para o
    pipeline e o lead entra na base Inseridos individualmente no sistema."""
    page = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert 'data-dialog-open="novo-lead"' in page and 'id="novo-lead"' in page
    assert 'name="voltar" value="/v2/crm/funil-prospeccao"' in page and 'href="/v2/crm/leads"' not in page
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Lead Do Pipeline", "telefone": "21987654311",
                                                   "categoria": "inbound", "voltar": "/v2/crm/funil-prospeccao"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/v2/crm/funil-prospeccao")
    assert "Inseridos individualmente no sistema" in client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    with app.app_context():
        lead = V2Lead.query.filter_by(name="Lead Do Pipeline").one()
        assert lead.lead_base_id is None and lead.base_id is None and lead.sdr_stage == "novo"
    # endereço de volta de fora do sistema é ignorado (vai para o pipeline: em Lead novo a ficha não abre)
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Outro Lead", "telefone": "21987654312",
                                                   "categoria": "inbound", "voltar": "https://exemplo.com/"})
    assert resp.headers["Location"].endswith("/v2/crm/funil-prospeccao")


def test_novo_lead_com_origem_na_base(app, client):
    """2.0.0-alfa.55: Origem do Novo lead é a lista das bases (ordem alfabética) ou uma nova base, criada com o lead
    nela; o telefone tem máscara e o SDR responsável mostra o nome de quem cadastra."""
    with app.app_context():
        for name in ("Zeta Feira", "Alfa Site"):
            db.session.add(Base(name=name))
        db.session.commit()
        zeta = Base.query.filter_by(name="Zeta Feira").one().id
    page = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    dialog = page.split('id="novo-lead"')[1].split("</dialog>")[0]
    assert "data-fone" in dialog and 'maxlength="15"' in dialog
    assert dialog.index("Alfa Site") < dialog.index("Zeta Feira") < dialog.index("+ Adicionar nova base")
    assert ">Eu<" not in dialog
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Lead Da Feira", "telefone": "(21) 98765-4401",
                                                   "categoria": "inbound", "base": str(zeta)})
    assert resp.status_code == 302
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Lead Novo Canal", "telefone": "(21) 3876-4402",
                                                   "categoria": "outbound", "base": "nova", "base_nova": " Canal  Novo "})
    assert resp.status_code == 302
    sem_nome = client.post("/v2/crm/leads/novo", data={"nome": "Sem Base", "telefone": "21987654403",
                                                       "categoria": "inbound", "base": "nova", "base_nova": ""})
    with app.app_context():
        feira = V2Lead.query.filter_by(name="Lead Da Feira").one()
        assert feira.base_id == zeta and feira.origin == "Zeta Feira"
        assert Contact.query.filter_by(base_id=zeta, phone="21987654401").one().full_name == "Lead Da Feira"
        canal = Base.query.filter_by(name="Canal Novo").one()
        novo = V2Lead.query.filter_by(name="Lead Novo Canal").one()
        assert novo.base_id == canal.id and novo.phone == "2138764402" and canal.channels
        assert Contact.query.filter_by(base_id=canal.id).count() == 1
        assert V2Lead.query.filter_by(name="Sem Base").first() is None
    assert "Informe o nome da nova base" in client.get(sem_nome.headers["Location"]).get_data(as_text=True)


def test_excluir_lead_inserido_que_ainda_nao_andou(app, client):
    """2.0.0-alfa.59: em Inseridos individualmente, o lead que ainda não andou (Lead novo, sem atividade, reunião,
    registro de contato nem COF) pode ser excluído; o que já andou mostra o cadeado e o servidor recusa."""
    for name, phone in (("Lead Livre", "21987654501"), ("Lead Andou", "21987654502")):
        client.post("/v2/crm/leads/novo", data={"nome": name, "telefone": phone, "categoria": "inbound"})
    with app.app_context():
        livre = V2Lead.query.filter_by(name="Lead Livre").one().id
        andou = V2Lead.query.filter_by(name="Lead Andou").one()
        andou.sdr_stage = "tentativa"
        db.session.add(V2LeadEvent(lead_id=andou.id, at=now_br(), kind="etapa", funnel="sdr", from_stage="novo",
                                   to_stage="tentativa"))
        db.session.commit()
        andou = andou.id
    page = client.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    assert f'action="/v2/crm/leads/{livre}/excluir"' in page and f'action="/v2/crm/leads/{andou}/excluir"' not in page
    assert "Não dá para excluir Lead Andou: o lead já saiu de Lead novo." in page

    refused = client.post(f"/v2/crm/leads/{andou}/excluir")
    assert refused.status_code == 302
    assert "Lead Andou não pode ser excluído" in client.get(refused.headers["Location"]).get_data(as_text=True)
    with app.app_context():
        lead = db.session.get(V2Lead, andou)
        lead.sdr_stage = "novo"  # voltou para Lead novo, mas já teve registro de contato
        db.session.commit()
    assert client.post(f"/v2/crm/leads/{andou}/excluir").status_code == 302
    with app.app_context():
        assert db.session.get(V2Lead, andou) is not None

    done = client.post(f"/v2/crm/leads/{livre}/excluir", data={"busca": "Lead"})
    assert done.status_code == 302 and done.headers["Location"].endswith("/v2/crm/bases/inseridos?busca=Lead")
    assert "Lead Lead Livre excluído." in client.get(done.headers["Location"]).get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2Lead, livre) is None
        assert V2LeadEvent.query.filter_by(lead_id=livre).count() == 0
    assert client.post("/v2/crm/leads/999999/excluir").status_code == 404


def test_telefone_digitado_sem_zero_depois_do_ddd(app, client):
    """2.0.0-alfa.59: depois do DDD não vem 0 nem 1, e o celular (11 dígitos) começa com 9."""
    from app.v2 import crm

    assert crm.typed_phone("(21) 09790-7097") is None and crm.typed_phone("(21) 1876-4321") is None
    assert crm.typed_phone("(21) 8765-4321") == "2187654321" and crm.typed_phone("(21) 98765-4321") == "21987654321"
    assert crm.typed_phone("(21) 3876-4321") == "2138764321" and crm.typed_phone("(21) 38765-4321") is None
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Fone Errado", "telefone": "(21) 09790-7097",
                                                   "categoria": "inbound"})
    assert resp.status_code == 302
    with app.app_context():
        assert V2Lead.query.filter_by(name="Fone Errado").first() is None


def test_cadastrar_lead_ou_importar_base(app, client):
    """2.0.0-alfa.60: em Bases de leads, Importar contatos (+ Cadastrar até a alfa.82) abre Lead individualmente ou Importar base, cada um numa janela.
    Importar base: planilha padrão para baixar, a planilha e a base que recebe os contatos (ou uma nova)."""
    with app.app_context():
        db.session.add(Base(name="Zeta Feira"))
        db.session.add(Base(name="Alfa Site"))
        db.session.commit()
        zeta = Base.query.filter_by(name="Zeta Feira").one().id
    page = client.get("/v2/comercial/bases/").get_data(as_text=True)
    menu = page.split('class="v2-dropdown"')[1].split("</details>")[0]
    assert ">Importar contatos<" in menu
    assert 'href="/v2/crm/bases/cadastrar-lead" data-modal' in menu and 'href="/v2/crm/bases/importar" data-modal' in menu

    lead_form = client.get("/v2/crm/bases/cadastrar-lead").get_data(as_text=True)
    assert "data-modal-body" in lead_form and 'action="/v2/crm/leads/novo"' in lead_form
    assert 'name="voltar" value="/v2/comercial/bases/"' in lead_form
    resp = client.post("/v2/crm/leads/novo", data={"nome": "Lead Das Bases", "telefone": "21987654601",
                                                   "categoria": "inbound", "voltar": "/v2/comercial/bases/"})
    assert resp.headers["Location"].endswith("/v2/comercial/bases/")

    form = client.get("/v2/crm/bases/importar").get_data(as_text=True)
    assert "data-modal-body" in form and 'href="/v2/comercial/bases/modelos/base.xlsx"' in form
    assert 'action="/v2/comercial/bases/bases/nova"' in form and 'type="file" name="file"' in form
    assert form.index("Alfa Site") < form.index("Zeta Feira") < form.index("+ Criar nova base")
    modelo = client.get("/v2/comercial/bases/modelos/base.xlsx")
    assert modelo.status_code == 200 and modelo.data[:2] == b"PK"

    def send(**data):
        rows = [("Carla Mota", "11987650101", ""), ("Davi Reis", "11987650102", "")]
        return client.post("/v2/comercial/bases/bases/nova", data={"file": (_csv(rows), "b.csv"), **data},
                           content_type="multipart/form-data")

    assert send(base_id=str(zeta)).status_code == 200  # base que já existe
    assert send(base_id="nova", name="Base Nova Da Janela").status_code == 200
    assert send(base_id="").status_code == 400  # sem escolher a base
    with app.app_context():
        assert Contact.query.filter_by(base_id=zeta).count() == 2
        nova = Base.query.filter_by(name="Base Nova Da Janela").one()
        assert Contact.query.filter_by(base_id=nova.id).count() == 2

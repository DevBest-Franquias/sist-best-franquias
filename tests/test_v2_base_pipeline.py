"""2.0.0-alfa.75: das Bases de leads para o Pipeline SDR. Contato já trabalhado = tem card (pelo telefone); Criar cards
no Pipeline (DDD, quantidade, sem SDR ou repartido entre os SDRs) e Devolver para a base os cards de Lead novo que
ainda não andaram."""

from app.goals import now_br
from app.models import Base, Contact, db
from app.v2 import base_pipeline
from app.v2.models import V2Activity, V2Cadence, V2Lead, V2LeadEvent

from .conftest import login
from .test_v2 import add_user
from .test_v2_crm import QUAL

PHONES = ["21999990001", "21999990002", "21999990003", "11999990004", "11999990005", "31999990006"]


def _seed(app) -> int:
    """Base com 6 contatos; o 6º já tem card (lead cadastrado à mão com o mesmo telefone)."""
    with app.app_context():
        base = Base(name="Assessores")
        db.session.add(base)
        db.session.flush()
        for i, phone in enumerate(PHONES):
            db.session.add(Contact(base_id=base.id, full_name=f"Pessoa {i}", first_name="Pessoa", phone=phone,
                                   email=f"p{i}@x.com" if i % 2 else None))
        now = now_br()
        db.session.add(V2Lead(name="Já no CRM", phone=PHONES[5], category="outbound", sdr_stage="tentativa",
                              sdr_stage_at=now, created_at=now, updated_at=now))
        db.session.commit()
        return base.id


def _leads(app, base_id):
    with app.app_context():
        rows = V2Lead.query.filter_by(base_id=base_id).order_by(V2Lead.id).all()
        for r in rows:
            db.session.expunge(r)
        return rows


def test_base_mostra_quem_ja_tem_card_e_o_botao_novo(app):
    base_id = _seed(app)
    admin = login(app, "admin")
    page = admin.get(f"/v2/comercial/bases/bases/{base_id}").get_data(as_text=True)
    assert "Criar cards no Pipeline" in page and "Subir atividade" not in page
    assert "1 de 6 contatos já têm card no Pipeline" in page and "5 sem card" in page
    assert page.count("No Pipeline</a>") == 1  # só o contato com o telefone do lead
    assert 'value="21" data-count="3"' in page and 'value="11" data-count="2"' in page
    assert 'value="31" data-count' not in page  # o único 31 já tem card
    bases = admin.get("/v2/comercial/bases/").get_data(as_text=True)
    assert "No Pipeline" in bases
    # no sistema atual (1.x) a tela continua igual
    legacy = admin.get(f"/bases/{base_id}").get_data(as_text=True)
    assert "Subir atividade" in legacy and "Criar cards no Pipeline" not in legacy


def test_criar_cards_sem_sdr_com_ddd(app):
    base_id = _seed(app)
    admin = login(app, "admin")
    url = f"/v2/crm/bases-de-leads/{base_id}/pipeline"
    # mais do que os disponíveis nesse DDD: recusa, nada criado
    admin.post(url, data={"ddd": "11", "quantidade": "3", "distribuir": "nao"})
    assert _leads(app, base_id) == []
    admin.post(url, data={"ddd": "11", "quantidade": "2", "distribuir": "nao"})
    leads = _leads(app, base_id)
    assert [l.phone for l in leads] == [PHONES[3], PHONES[4]]
    lead = leads[0]
    assert lead.sdr_id is None and lead.sdr_stage == "novo" and lead.contact_id and lead.email == "p3@x.com"
    assert leads[1].email is None
    assert lead.origin == "Assessores" and lead.category == "outbound"
    with app.app_context():
        event = V2LeadEvent.query.filter_by(lead_id=lead.id).one()
        assert event.kind == "criado" and "card criado a partir da base" in event.text
        assert base_pipeline.summary(base_id)["free"] == 3
    # os sem SDR aparecem em Lead novo, e o filtro Sem SDR mostra só eles
    board = admin.get("/v2/crm/funil-prospeccao?pessoa=-1").get_data(as_text=True)
    novo = board.split('id="etapa-novo"')[1].split("</section>")[0]
    assert "Pessoa 3" in novo and "Pessoa 4" in novo and "data-pick-start" in novo
    # de novo: os mesmos contatos não viram card duas vezes
    admin.post(url, data={"ddd": "11", "quantidade": "1", "distribuir": "nao"})
    assert len(_leads(app, base_id)) == 2


def test_criar_cards_repartidos_entre_os_sdrs(app):
    base_id = _seed(app)
    ana = add_user(app, "ana", pd_role="sdr")
    bia = add_user(app, "bia", pd_role="sdr")
    admin = login(app, "admin")
    url = f"/v2/crm/bases-de-leads/{base_id}/pipeline"
    # a soma tem de ser igual ao total
    admin.post(url, data={"quantidade": "4", "distribuir": "sim", f"qtd_{ana}": "1", f"qtd_{bia}": "1"})
    assert _leads(app, base_id) == []
    admin.post(url, data={"quantidade": "4", "distribuir": "sim", f"qtd_{ana}": "3", f"qtd_{bia}": "1"})
    owners = [l.sdr_id for l in _leads(app, base_id)]
    assert sorted(owners) == sorted([ana, ana, ana, bia]) and owners[:2] in ([ana, bia], [bia, ana])
    # todos os disponíveis já foram? sobra 1
    with app.app_context():
        assert base_pipeline.summary(base_id)["free"] == 1


def test_so_o_time_cria_e_devolve(app):
    base_id = _seed(app)
    add_user(app, "ana", pd_role="sdr")
    sdr = login(app, "ana")
    assert sdr.post(f"/v2/crm/bases-de-leads/{base_id}/pipeline",
                    data={"quantidade": "1", "distribuir": "nao"}).status_code in (302, 403, 404)
    assert sdr.post("/v2/crm/funil-prospeccao/devolver", data={"lead": "1"}).status_code in (302, 403, 404)
    assert _leads(app, base_id) == []


def test_devolver_para_a_base(app):
    base_id = _seed(app)
    admin = login(app, "admin")
    admin.post(f"/v2/crm/bases-de-leads/{base_id}/pipeline", data={"quantidade": "5", "distribuir": "nao"})
    leads = _leads(app, base_id)
    assert len(leads) == 5
    with app.app_context():
        manual = V2Lead.query.filter_by(name="Já no CRM").one().id
        # um deles já tem atividade: fica
        now = now_br()
        db.session.add(V2Activity(lead_id=leads[0].id, type="ligacao", title="Ligar", due_at=now, created_at=now))
        db.session.commit()
    ids = [l.id for l in leads] + [manual]
    response = admin.post("/v2/crm/funil-prospeccao/devolver", data={"lead": ids, "voltar": "/v2/crm/funil-prospeccao"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/v2/crm/funil-prospeccao")
    left = _leads(app, base_id)
    assert [l.id for l in left] == [leads[0].id]
    with app.app_context():
        assert db.session.get(V2Lead, manual) is not None  # cadastrado à mão: não volta
        assert Contact.query.filter_by(base_id=base_id).count() == 6  # os contatos continuam na base
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id.in_([l.id for l in leads[1:]])).count() == 0
        assert base_pipeline.summary(base_id)["free"] == 4


def _reactivation(app) -> int:
    with app.app_context():
        return V2Cadence.query.filter_by(key="reativacao").one().id


def _start(app, client, base_id, cadence):
    """Cria um card com a cadência, já com o SDR, e dá o play como ele."""
    ana = add_user(app, "ana", pd_role="sdr")
    client.post(f"/v2/crm/bases-de-leads/{base_id}/pipeline",
                data={"quantidade": "1", "distribuir": "sim", f"qtd_{ana}": "1", "cadencia": cadence})
    lead = _leads(app, base_id)[0]
    sdr = login(app, "ana")
    sdr.post(f"/v2/crm/leads/{lead.id}/play")
    return sdr, lead.id


def _acts(app, lead_id):
    with app.app_context():
        return [(a.id, a.kind, a.cadence_step, a.is_open, a.title) for a in
                V2Activity.query.filter_by(lead_id=lead_id).order_by(V2Activity.id)]


def test_escolhe_a_cadencia_ao_criar_os_cards(app):
    """2.0.0-alfa.129: a cadência se escolhe no Criar cards no Pipeline, com a padrão já marcada."""
    base_id, other = _seed(app), _reactivation(app)
    admin = login(app, "admin")
    page = admin.get(f"/v2/comercial/bases/bases/{base_id}").get_data(as_text=True)
    select = page.split('name="cadencia"')[1].split("</select>")[0]
    assert select.startswith(" required") and select.count(" selected") == 1
    assert "Cadência de tentativas de ligação · 2 passos (padrão)" in select.split("selected")[1].split("</option>")[0]
    assert "Reativação de leads antigos · 3 passos" in select
    url = f"/v2/crm/bases-de-leads/{base_id}/pipeline"
    admin.post(url, data={"quantidade": "1", "distribuir": "nao", "cadencia": "9999"})
    assert _leads(app, base_id) == []
    done = admin.post(url, data={"quantidade": "2", "distribuir": "nao", "cadencia": other}, follow_redirects=True)
    assert "Cadência: Reativação de leads antigos." in done.get_data(as_text=True)
    leads = _leads(app, base_id)
    assert [lead.cadence_id for lead in leads] == [other, other]
    assert _acts(app, leads[0].id) == []  # só começa no play


def test_play_comeca_a_cadencia_escolhida(app):
    base_id, other = _seed(app), _reactivation(app)
    sdr, lead_id = _start(app, login(app, "admin"), base_id, other)
    acts = _acts(app, lead_id)
    assert [(kind, step) for _, kind, step, _, _ in acts] == [(None, 0), (None, 1), (None, 2)]  # sem a T1
    page = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "Cadência 1/3" not in page and "Aplicar outra cadência" not in page  # sem o selo (2.0.0-alfa.132)
    # não conectada: segue para o passo já agendado, sem criar outra tentativa
    sdr.post(f"/v2/crm/atividades/{acts[0][0]}/concluir", data={"resultado": "nao_con"})
    acts = _acts(app, lead_id)
    assert len(acts) == 3 and [a[3] for a in acts] == [False, True, True]
    # conectou e não tem interesse: o que sobra da cadência é encerrado
    sdr.post(f"/v2/crm/atividades/{acts[1][0]}/concluir", data={**QUAL, "resultado": "sem_interesse"})
    assert not any(a[3] for a in _acts(app, lead_id))


def test_retorno_encerra_os_passos_que_sobram(app):
    base_id, other = _seed(app), _reactivation(app)
    sdr, lead_id = _start(app, login(app, "admin"), base_id, other)
    sdr.post(f"/v2/crm/leads/{lead_id}/etapa", data={"etapa": "retorno"})
    # 2.0.0-alfa.135: o passo em que o SDR está segue aberto até o check; os próximos são encerrados
    assert _leads(app, base_id)[0].sdr_stage == "retorno" and [a[3] for a in _acts(app, lead_id)] == [True, False, False]


def test_ultimo_passo_e_cadencia_padrao(app):
    base_id, other = _seed(app), _reactivation(app)
    sdr, lead_id = _start(app, login(app, "admin"), base_id, other)
    for _ in range(3):
        current = next(a for a in _acts(app, lead_id) if a[3])
        sdr.post(f"/v2/crm/atividades/{current[0]}/concluir", data={"resultado": "nao_con"})
    assert [a[4] for a in _acts(app, lead_id) if a[3]] == ["Nova tentativa de contato"]
    # sem escolher (formulário antigo aberto) e com a cadência excluída: vale a padrão, com a T1
    admin = login(app, "admin")
    admin.post(f"/v2/crm/bases-de-leads/{base_id}/pipeline", data={"quantidade": "2", "distribuir": "nao"})
    second, third = _leads(app, base_id)[1:3]
    with app.app_context():
        db.session.get(V2Lead, third.id).cadence_id = other
        db.session.commit()
    admin.post(f"/v2/crm/cadencias/{other}/excluir")
    for lead in (second, third):
        sdr.post(f"/v2/crm/leads/{lead.id}/play")
        assert [a[1] for a in _acts(app, lead.id)] == ["t1"]


def test_ficha_nova_mostra_as_acoes(app):
    """2.0.0-alfa.129: sem reunião e sem qualificação. 2.0.0-alfa.240: as ações no lugar de Aguardando."""
    base_id = _seed(app)
    sdr, lead_id = _start(app, login(app, "admin"), base_id, "")
    page = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    for title, action in (("Qualificação SDR", "Iniciar qualificação"), ("Reunião", "Agendar reunião")):
        section = page.split(f"<span>{title}</span>")[1].split("</details>")[0]
        assert f"{action}</button>" in section and "<span>Aguardando</span>" not in section and "Ligue pelo botão" not in section
    # perdido: não está mais aguardando nada
    [act] = _acts(app, lead_id)
    sdr.post(f"/v2/crm/atividades/{act[0]}/concluir", data={**QUAL, "resultado": "sem_interesse"})
    page = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "<span>Aguardando</span>" not in page and "Nenhuma reunião agendada." in page


def _abordados(app, *rows):
    """(canal, telefone, e-mail) de atividades antigas."""
    from datetime import date

    from app.models import Activity, ActivityUpload

    with app.app_context():
        upload = ActivityUpload(channel="ligacao", filename="Pipedrive", file_hash="pipedrive:ligacao")
        db.session.add(upload)
        db.session.flush()
        for channel, phone, email in rows:
            db.session.add(Activity(upload_id=upload.id, channel=channel, phone=phone, email=email,
                                    contact_date=date(2026, 11, 3)))
        db.session.commit()


def test_quem_ja_foi_abordado_nao_vira_card_de_novo(app):
    """2.0.0-alfa.171: o trabalho da época do Pipedrive fica de fora, a não ser que o time peça."""
    base_id = _seed(app)
    _abordados(app, ("ligacao", PHONES[0], None), ("ligacao", PHONES[0], None), ("whatsapp", None, "p1@x.com"),
               ("email", PHONES[2], None), ("ligacao", PHONES[5], None))  # e-mail não conta; o último já tem card
    with app.app_context():
        s = base_pipeline.summary(base_id)
        assert (s["total"], s["with_card"], s["fresh"], s["again"], s["touched"]) == (6, 1, 3, 2, 3)
        assert s["ddds"] == [("11", 2, 0, 0), ("21", 1, 2, 0)]
    admin = login(app, "admin")
    page = admin.get(f"/v2/comercial/bases/bases/{base_id}").get_data(as_text=True)
    assert "3 de 6 já foram abordados" in page and "Incluir quem já foi abordado (2)" in page
    url = f"/v2/crm/bases-de-leads/{base_id}/pipeline"
    said = admin.post(url, data={"quantidade": "4", "distribuir": "nao"}, follow_redirects=True).get_data(as_text=True)
    assert "Só há 3 contato(s) sem card para abordar" in said and _leads(app, base_id) == []
    admin.post(url, data={"quantidade": "3", "distribuir": "nao"})
    assert {l.phone for l in _leads(app, base_id)} == {PHONES[2], PHONES[3], PHONES[4]}
    said = admin.post(url, data={"quantidade": "1", "distribuir": "nao"}, follow_redirects=True).get_data(as_text=True)
    assert "já foram abordados" in said and len(_leads(app, base_id)) == 3
    admin.post(url, data={"quantidade": "2", "distribuir": "nao", "ja_abordados": "1"})
    assert len(_leads(app, base_id)) == 5

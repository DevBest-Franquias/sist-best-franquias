"""2.0.0-alfa.202: um contato da base vai para o pipeline comercial com o histórico do Pipedrive."""

from datetime import datetime

import pytest

import app.pipedrive as pd
from app.models import (Base, Contact, DealStageChange, PipedriveActivity, PipedriveDeal, PipedrivePerson, PipedrivePipeline,
                        PipedriveStage, PipedriveUser, User, db)
from app.v2 import base_pipeline, crm
from app.v2.models import V2Activity, V2Lead, V2LeadEvent

from .conftest import login
from .test_v2_onboarding import _cargo

PHONE = "21999990001"


@pytest.fixture
def cena(app):
    sdr, closer = _cargo(app, "sara", "sdr"), _cargo(app, "caio", "closer")
    with app.app_context():
        base = Base(name="Assessores")
        db.session.add(base)
        db.session.flush()
        for name, phone in (("Ana Prado", PHONE), ("Bruno Livre", "21999990002")):
            db.session.add(Contact(base_id=base.id, full_name=name, first_name=name.split()[0], phone=phone))
        db.session.get(User, sdr).pd_user_id = 55
        db.session.add_all([
            PipedriveUser(id=55, name="Sara Pipe"), PipedriveUser(id=56, name="Outra Pessoa"),
            PipedrivePipeline(id=1, name="Vendas"), PipedriveStage(id=3, pipeline_id=1, name="Conectados"),
            PipedriveStage(id=4, pipeline_id=1, name="Proposta"),
            # lá o telefone está sem o 9
            PipedrivePerson(id=1, name="Ana", phones="2199990001", emails=""),
            PipedriveDeal(id=7, title="Ana Prado", person_id=1, status="open", stage_id=4, owner_id=55, add_time=datetime(2026, 11, 3, 13)),
            PipedriveDeal(id=8, title="Excluído", person_id=1, status="deleted", stage_id=4, add_time=datetime(2026, 11, 1)),
            DealStageChange(deal_id=7, from_stage_id=3, to_stage_id=4, changed_at=datetime(2026, 11, 10, 13), owner_id=55),
            PipedriveActivity(id=1, person_id=1, subject="Ligação inicial", channel="ligacao", result="atendida", done=True,
                              duration_seconds=125, owner_id=56, occurred_at=datetime(2026, 11, 4, 1), note_excerpt="Quer saber o valor"),
            PipedriveActivity(id=2, deal_id=7, subject="Longa", done=True, owner_id=55, occurred_at=datetime(2026, 11, 5, 15),
                              note_excerpt="x" * 255),
            PipedriveActivity(id=3, person_id=1, subject="Por fazer", done=False, occurred_at=datetime(2026, 12, 30))])
        db.session.commit()
        ids = {c.full_name.split()[0]: c.id for c in Contact.query}
        return {"sdr": sdr, "closer": closer, "base": base.id, **ids}


@pytest.fixture
def api(monkeypatch):
    calls = []

    def get(path, params=None, timeout=15):
        calls.append((path, dict(params or {})))
        if path == "/activities/2":
            return {"data": {"note": "Nota <b>inteira</b><br>segunda linha"}}
        if path != "/notes":  # atividades e busca direto lá: cada teste diz o que vem
            raise pd.PipedriveAPIError("sem resposta")
        note = {"id": 90, "content": "<p>Pediu desconto &amp; prazo</p>", "add_time": "2026-11-06 14:00:00", "user_id": 55,
                "user": {"name": "Sara Pipe"}}
        return {"data": [note], "additional_data": {"pagination": {"more_items_in_collection": False}}}

    monkeypatch.setattr(pd, "_api_get", get)
    return calls


def _url(cena, who="Ana"):
    return f"/v2/crm/contatos/{cena[who]}/pipeline"


def test_leva_um_contato_com_o_historico(app, cena, api):
    admin = login(app, "admin")
    page = admin.get(f"/v2/comercial/bases/bases/{cena['base']}").get_data(as_text=True)
    assert _url(cena) in page and _url(cena, "Bruno") in page
    window = admin.get(_url(cena)).get_data(as_text=True)
    assert "negócio aberto" in window and "2 atividades e 2 registros do negócio" in window
    assert f'<option value="{cena["sdr"]}" selected>' in window and api == []  # abrir a janela não chama o Pipedrive
    assert "Nenhum histórico" in admin.get(_url(cena, "Bruno")).get_data(as_text=True)

    admin.post(_url(cena), data={"etapa": "retorno", "sdr": cena["sdr"], "historico": "1"})
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.contact_id, lead.sdr_stage, lead.sdr_id, lead.sales_stage) == (cena["Ana"], "retorno", cena["sdr"], None)
        assert [a.title for a in V2Activity.query] == ["Retomar contato"]
        got = {e.kind + str(i): e for i, e in enumerate(V2LeadEvent.query.filter(V2LeadEvent.kind.like("pd_%")).order_by(V2LeadEvent.at))}
        assert list(got) == ["pd_neg0", "pd_ativ1", "pd_ativ2", "pd_nota3", "pd_neg4"]
        first = got["pd_ativ1"]
        assert first.at == datetime(2026, 11, 3, 22) and first.user_id is None  # horário de Brasília; pessoa sem login aqui
        assert first.text == "Ligação atendida no Pipedrive · Ligação inicial · 2min05 · com Outra Pessoa\nQuer saber o valor"
        assert got["pd_ativ2"].text.endswith("Nota inteira\nsegunda linha")
        assert got["pd_nota3"].text == "Anotação do Pipedrive\nPediu desconto & prazo" and got["pd_nota3"].user_id == cena["sdr"]
        assert got["pd_neg4"].text == "Etapa no Pipedrive: Vendas · Conectados → Vendas · Proposta"
        lead_id = lead.id
    ficha = admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "Pediu desconto &amp; prazo" in ficha and "Trazer histórico" in ficha
    # de novo só traz o que falta, e o contato não ganha outro card
    said = admin.post(f"/v2/crm/leads/{lead_id}/historico-pipedrive", follow_redirects=True).get_data(as_text=True)
    assert "Nada novo no Pipedrive" in said
    admin.post(_url(cena), data={"etapa": "novo", "historico": "1"})
    assert "Já tem card" in admin.get(_url(cena)).get_data(as_text=True)
    with app.app_context():
        assert V2Lead.query.count() == 1 and V2LeadEvent.query.filter(V2LeadEvent.kind.like("pd_%")).count() == 5


def test_direto_no_closer_e_sem_sdr(app, cena, api):
    admin = login(app, "admin")
    said = admin.post(_url(cena), data={"etapa": "aguarda_cof"}, follow_redirects=True).get_data(as_text=True)
    assert "Escolha o closer" in said
    for stage in ("cof", "ganho", "reuniao", ""):  # só as etapas oferecidas
        admin.post(_url(cena), data={"etapa": stage, "closer": cena["closer"], "sdr": cena["sdr"]})
    admin.post(_url(cena), data={"etapa": "tentativa"})
    with app.app_context():
        assert V2Lead.query.count() == 0
    admin.post(_url(cena), data={"etapa": "aguarda_cof", "closer": cena["closer"]})
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.sales_stage, lead.closer_id, lead.sdr_stage) == ("aguarda_cof", cena["closer"], "realizada")
        assert crm.held(lead) and V2Activity.query.one().owner_id == cena["closer"]
        assert V2LeadEvent.query.filter(V2LeadEvent.kind.like("pd_%")).count() == 0  # sem marcar, não traz
    assert login(app, "caio").get(f"/v2/crm/leads/1").status_code == 200


def test_sdr_e_closer_levam_so_para_si(app, cena, api):
    with app.app_context():
        assert [e[1] for e in base_pipeline.entries(db.session.get(User, cena["closer"]))] == ["aguarda_cof"]
        contact = db.session.get(Contact, cena["Bruno"])
        lead, _n = base_pipeline.add_contact(contact, "tentativa", "999", None, db.session.get(User, cena["sdr"]))
        assert lead.sdr_id == cena["sdr"] and lead.sdr_stage == "tentativa"
        assert V2Activity.query.filter_by(lead_id=lead.id).count() == 1
        with pytest.raises(crm.Refused):
            base_pipeline.add_contact(db.session.get(Contact, cena["Ana"]), "aguarda_cof", None, cena["closer"],
                                      db.session.get(User, cena["sdr"]))


def test_pipedrive_fora_do_ar_e_devolver_para_a_base(app, cena, monkeypatch):
    def down(*_a, **_k):
        raise pd.PipedriveAPIError("fora")

    monkeypatch.setattr(pd, "_api_get", down)
    admin = login(app, "admin")
    said = admin.post(_url(cena), data={"etapa": "novo", "historico": "1"}, follow_redirects=True).get_data(as_text=True)
    assert "4 registros do Pipedrive" in said and "não vieram todas" in said
    with app.app_context():
        lead_id = V2Lead.query.one().id
        assert base_pipeline.return_to_base([lead_id]) == (1, 0)  # histórico trazido não é trabalho feito aqui
        assert V2LeadEvent.query.count() == 0


ONB = {"etapa": "inicio", "ganho_em": "2026-12-20", "inicio_em": "2027-01-04", "historico": "1"}


@pytest.fixture
def ganho(app, cena):
    """Pessoa que só existe no Pipedrive, com contrato ganho no funil dos closers, e o implantador."""
    impl = _cargo(app, "ivo", "implantador")
    with app.app_context():
        db.session.get(User, cena["closer"]).pd_user_id = 56
        db.session.add_all([
            PipedrivePipeline(id=2, name="Pré-vendas"), PipedriveStage(id=20, pipeline_id=2, name="Reunião agendada"),
            PipedrivePerson(id=30, name="Débora Só Do Pipe", phones="21977776666,2133334444", emails="debora@x.com"),
            PipedriveDeal(id=30, title="Franquia Niterói", person_id=30, status="won", stage_id=4, pipeline_id=1, owner_id=56,
                          add_time=datetime(2026, 11, 1), won_time=datetime(2026, 12, 20, 15)),
            PipedriveDeal(id=31, title="Pré", person_id=30, status="won", stage_id=20, pipeline_id=2, owner_id=55,
                          add_time=datetime(2026, 10, 1), won_time=datetime(2026, 12, 25)),
            PipedrivePerson(id=31, name="Sem Fone", phones="", emails="")])
        db.session.commit()
    return {**cena, "impl": impl}


def test_busca_no_pipedrive(app, ganho, api, monkeypatch):
    admin = login(app, "admin")
    for text in ("debora", "so do pipe", "21977776666", "2133334444", "debora@x", "niteroi"):
        page = admin.get("/v2/crm/pipedrive", query_string={"busca": text}).get_data(as_text=True)
        assert "Débora Só Do Pipe" in page and "Ganho" in page and "/v2/crm/pipedrive/30/pipeline" in page, text
    assert "Ninguém encontrado" in admin.get("/v2/crm/pipedrive?busca=zzzz").get_data(as_text=True) and api == []
    assert "Buscar no Pipedrive" in admin.get("/v2/comercial/bases/").get_data(as_text=True)
    # quem ainda não foi copiado: procura direto lá e copia o cadastro
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "x")
    assert "Procurar direto no Pipedrive" in admin.get("/v2/crm/pipedrive?busca=zzzz").get_data(as_text=True)

    def get(path, params=None, timeout=15):
        if path == "/persons/search":
            return {"data": {"items": [{"item": {"id": 99}}]}}
        return {"data": {"id": 99, "name": "Nova De Lá", "phone": [{"value": "+55 21 96666-5555"}]}}

    monkeypatch.setattr(pd, "_api_get", get)
    assert "Nova De Lá" in admin.get("/v2/crm/pipedrive?busca=zzzz&la=1").get_data(as_text=True)
    monkeypatch.setattr(pd, "_api_get", lambda *a, **k: (_ for _ in ()).throw(pd.PipedriveAPIError("fora")))
    assert "não respondeu" in admin.get("/v2/crm/pipedrive?busca=debora&la=1").get_data(as_text=True)


def test_ganho_no_pipedrive_vai_direto_ao_onboarding(app, ganho, api, monkeypatch):
    from app.v2.models import V2OnbPlan

    admin, url = login(app, "admin"), "/v2/crm/pipedrive/30/pipeline"
    window = admin.get(url).get_data(as_text=True)
    assert 'value="2026-12-20"' in window and 'data-funnel="onboarding" selected' in window
    assert f'<option value="{ganho["closer"]}" selected>' in window  # dono do contrato ganho, não o da pré-venda
    form = {**ONB, "telefone": "21977776666", "closer": ganho["closer"], "implantador": ganho["impl"]}
    for wrong in ({"implantador": ""}, {"ganho_em": ""}, {"ganho_em": "2999-01-01"}, {"inicio_em": "x"}, {"telefone": "123"}):
        admin.post(url, data={**form, **wrong})
    with app.app_context():
        assert V2Lead.query.count() == 0
    old = {"id": 500, "subject": "Conversa antiga", "type": "call", "done": True, "add_time": "2026-10-02 12:00:00", "user_id": 56}
    inner = pd._api_get
    monkeypatch.setattr(pd, "_api_get", lambda path, params=None, timeout=15: {"data": [old]} if path == "/persons/30/activities"
                        else inner(path, params, timeout))
    said = admin.post(url, data=form, follow_redirects=True).get_data(as_text=True)
    assert "Início do onboarding" in said
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.onb_stage, lead.sales_stage, lead.sdr_stage, lead.impl_id, lead.closer_id, lead.origin) == (
            "inicio", "ganho", "realizada", ganho["impl"], ganho["closer"], "Pipedrive")
        won = V2LeadEvent.query.filter_by(kind="etapa", funnel="vendas", to_stage="ganho").one()
        assert won.at.date().isoformat() == "2026-12-20"  # conta na meta do dia em que foi ganho
        assert V2OnbPlan.query.filter_by(lead_id=lead.id).one().starts_on.isoformat() == "2027-01-04"
        assert [a.title for a in V2Activity.query] == [crm.ONB_WELCOME]
        assert "Conversa antiga" in V2LeadEvent.query.filter_by(kind="pd_ativ").one().text
        assert PipedriveActivity.query.filter_by(id=500).first() is None  # não entra nos números do 1.x
        lead_id = lead.id
    assert admin.get(f"/v2/crm/leads/{lead_id}?funil=onboarding").status_code == 200
    assert "Abrir card" in admin.get("/v2/crm/pipedrive?busca=debora").get_data(as_text=True)
    admin.post(url, data=form)
    with app.app_context():
        assert V2Lead.query.count() == 1 and V2OnbPlan.query.filter_by(lead_id=lead_id).count() == 1


def test_card_que_ja_existe_vai_ao_onboarding(app, ganho, api):
    admin, url = login(app, "admin"), "/v2/crm/pipedrive/30/pipeline"
    admin.post(url, data={"etapa": "tentativa", "sdr": ganho["sdr"], "telefone": "21977776666"})
    assert "Levar para o onboarding" in admin.get("/v2/crm/pipedrive?busca=debora").get_data(as_text=True)
    window = admin.get(url).get_data(as_text=True)
    assert "Já tem card" in window and 'value="tentativa"' not in window
    form = {**ONB, "telefone": "21977776666", "implantador": ganho["impl"]}
    admin.post(url, data={**form, "etapa": "retorno"})
    with app.app_context():
        assert V2Lead.query.one().sdr_stage == "tentativa"
    admin.post(url, data=form)
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.onb_stage, lead.sales_stage, lead.sdr_stage, lead.sdr_id) == ("inicio", "ganho", "realizada", ganho["sdr"])
        assert [a.title for a in V2Activity.query.filter_by(done=False, cancelled=False)] == [crm.ONB_WELCOME]


def test_onboarding_direto_so_do_time_e_pessoa_sem_telefone(app, ganho, api):
    from app.v2 import secoes

    with app.app_context():
        for who in ("sdr", "closer", "impl"):
            assert "inicio" not in [e[1] for e in base_pipeline.entries(db.session.get(User, ganho[who]))]
        secoes.save_access(db.session.get(User, ganho["sdr"]), "sdr", ["bases", "funil_sdr", "crm"], None)
    sara = login(app, "sara")
    form = {**ONB, "telefone": "21977776666", "implantador": ganho["impl"], "closer": ganho["closer"]}
    sara.post("/v2/crm/pipedrive/30/pipeline", data=form)
    with app.app_context():
        assert V2Lead.query.count() == 0
    admin = login(app, "admin")
    assert 'name="telefone" inputmode="tel"' in admin.get("/v2/crm/pipedrive/31/pipeline").get_data(as_text=True)
    admin.post("/v2/crm/pipedrive/31/pipeline", data={"etapa": "novo", "telefone": "(21) 95555-4444"})
    with app.app_context():
        assert V2Lead.query.one().phone == "21955554444"
    assert login(app, "ivo").get("/v2/crm/pipedrive").status_code in (302, 403)

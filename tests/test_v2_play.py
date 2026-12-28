"""Lead novo: o card não abre, mostra a base e o play leva para Tentativa de contato (2.0.0-alfa.125)."""
from app import db
from app.models import Base, User
from app.v2 import secoes
from app.v2.crm import now_br
from app.v2.models import V2Activity, V2Lead, V2LeadEvent
from tests.conftest import login
from tests.test_v2 import add_user

BOARD = "/v2/crm/funil-prospeccao"


def _lead(app, name="Ana Prado", phone="21987654321", sdr=None, base="Feira"):
    with app.app_context():
        row = Base.query.filter_by(name=base).first() if base else None
        if base and row is None:
            row = Base(name=base)
            db.session.add(row)
            db.session.flush()
        now = now_br()
        lead = V2Lead(name=name, phone=phone, category="outbound", sdr_id=sdr, base_id=row.id if row else None,
                      sdr_stage="novo", sdr_stage_at=now, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.commit()
        return lead.id


def _get(app, lead_id):
    with app.app_context():
        return db.session.get(V2Lead, lead_id)


def _board(client):
    return client.get(BOARD).get_data(as_text=True)


def test_card_nao_abre_e_mostra_a_base_e_o_play(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    lead = _lead(app, sdr=sergio)
    _lead(app, "Bia Reis", "21987654322", sdr=sergio, base=None)
    client = login(app, "sergio")
    page = _board(client)
    assert f'action="/v2/crm/leads/{lead}/play"' in page and f'href="/v2/crm/leads/{lead}' not in page
    first, second = [c.split("</div>")[0] for c in page.split('class="v2-deal is-waiting"')[1:]]
    assert first.index("Ana Prado") < first.index("SDR: ") < first.index("Feira")  # a base por último (alfa.127)
    assert "Feira" in first and "Inseridos individualmente no sistema" in second
    # pelo endereço a ficha também não abre, nem para o admin
    for who in (client, login(app, "admin")):
        answer = who.get(f"/v2/crm/leads/{lead}")
        assert answer.status_code == 302 and answer.headers["Location"].startswith(BOARD)


def test_play_leva_para_tentativa_e_abre_a_ficha(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    lead = _lead(app, sdr=sergio)
    client = login(app, "sergio")
    answer = client.post(f"/v2/crm/leads/{lead}/play", data={"voltar": BOARD + "?busca=ana"})
    assert answer.headers["Location"] == BOARD + "?busca=ana"
    row = _get(app, lead)
    assert row.sdr_stage == "tentativa" and row.sdr_id == sergio
    with app.app_context():
        assert V2Activity.query.filter_by(lead_id=lead, kind="t1").one().owner_id == sergio
        assert V2LeadEvent.query.filter_by(lead_id=lead, kind="responsavel").count() == 0
    assert client.get(f"/v2/crm/leads/{lead}").status_code == 200
    assert f'href="/v2/crm/leads/{lead}?funil=sdr"' in _board(client)


def test_sem_sdr_fica_com_quem_clicou_primeiro(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    add_user(app, "sonia", pd_role="sdr")
    lead = _lead(app)
    one, two = login(app, "sergio"), login(app, "sonia")
    assert "Ana Prado" in _board(one) and "Ana Prado" in _board(two)
    one.post(f"/v2/crm/leads/{lead}/play")
    late = two.post(f"/v2/crm/leads/{lead}/play", follow_redirects=True).get_data(as_text=True)
    assert "já foi iniciado por" in late
    assert _get(app, lead).sdr_id == sergio
    assert "Ana Prado" not in _board(two).split("v2-board")[1]
    with app.app_context():
        assert "iniciou o contato" in V2LeadEvent.query.filter_by(lead_id=lead, kind="responsavel").one().text
        assert V2Activity.query.filter_by(lead_id=lead).count() == 1


def test_lead_de_outro_sdr(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    add_user(app, "sonia", pd_role="sdr")
    lead = _lead(app, sdr=sergio)
    sonia = login(app, "sonia")
    assert "Ana Prado" not in _board(sonia)
    sonia.post(f"/v2/crm/leads/{lead}/play")
    assert _get(app, lead).sdr_stage == "novo" and _get(app, lead).sdr_id == sergio


def test_admin_sem_a_funcao_sdr(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    com, sem = _lead(app, sdr=sergio), _lead(app, "Bia Reis", "21987654322")
    admin = login(app, "admin")
    page = _board(admin)
    why = "só quem tem a função SDR em Usuários pode iniciar"
    # um card só com o play travado; desde a 2.0.0-alfa.153 o motivo vai também no arrastar (data-hold), do mesmo card
    assert page.count(why) == 2 and len([b for b in page.split("<button")[1:] if why in b.split(">")[0]]) == 1
    assert len([c for c in page.split("data-hold=\"")[1:] if why in c.split("\"")[0]]) == 1
    admin.post(f"/v2/crm/leads/{com}/play")
    admin.post(f"/v2/crm/leads/{sem}/play")
    assert _get(app, com).sdr_stage == "tentativa" and _get(app, com).sdr_id == sergio
    assert _get(app, sem).sdr_stage == "novo"


def test_devolver_para_a_base_so_admin_e_lider(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    livia = add_user(app, "livia")
    with app.app_context():
        secoes.save_access(db.session.get(User, livia), "gestor", [], None)
    lead = _lead(app, sdr=sergio)
    for name, sees in (("sergio", False), ("livia", True), ("admin", True)):
        page = _board(login(app, name))
        assert "Ana Prado" in page
        assert ("data-pick-start" in page) is sees and ("devolver-base" in page) is sees, name
    login(app, "sergio").post("/v2/crm/funil-prospeccao/devolver", data={"lead": lead})
    assert _get(app, lead) is not None

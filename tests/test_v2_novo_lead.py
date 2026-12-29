"""Novo lead sem telefone repetido, origem obrigatória e só SDRs na lista (2.0.0-alfa.124)."""
import pytest

from app import db
from app.models import Base, Contact, User
from app.v2.models import V2Lead, V2LeadBase
from tests.conftest import login
from tests.test_v2 import add_user

URL = "/v2/crm/leads/novo"
MODAL = {"X-Modal-Form": "1"}


def _post(client, **data):
    return client.post(URL, data={"nome": "Ana Prado", "telefone": "(21) 98765-4321", "base": "individual", **data},
                       headers=MODAL).get_json()


def _form(client):
    page = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    return page.split('id="novo-lead"')[1].split("</dialog>")[0]


def _base(app, name, phone=None):
    with app.app_context():
        base = Base(name=name)
        db.session.add(base)
        db.session.flush()
        if phone:
            db.session.add(Contact(base_id=base.id, full_name="Bruno Reis", first_name="Bruno", phone=phone,
                                   email="bruno@exemplo.com"))
        db.session.commit()
        return base.id


def _leads(app):
    with app.app_context():
        return V2Lead.query.count()


def test_origem_obrigatoria_em_ordem_alfabetica_e_sem_categoria(app):
    _base(app, "Zeta"), _base(app, "Alfa")
    form = _form(login(app, "admin"))
    select = form.split('name="base"')[1].split("</select>")[0]
    assert select.startswith(" required") and select.count(" selected") == 1
    assert 'value="individual" selected>Inseridos individualmente no sistema<' in select
    assert select.index("Alfa") < select.index("Inseridos individualmente") < select.index("Zeta") \
        < select.index("+ Adicionar nova base")
    assert "categoria" not in form.lower()


def test_so_quem_tem_a_funcao_sdr(app):
    client = login(app, "admin")
    sdr, closer = add_user(app, "sergio", pd_role="sdr"), add_user(app, "carla", pd_role="closer")
    select = _form(client).split('name="sdr"')[1].split("</select>")[0]
    assert f'value="{sdr}"' in select and f'value="{closer}"' not in select and select.count("<option") == 2
    assert "função SDR" in _post(client, sdr=str(closer))["errors"][0]
    assert _leads(app) == 0
    assert _post(client, sdr=str(sdr))["location"]
    with app.app_context():
        lead = V2Lead.query.one()
        assert lead.sdr_id == sdr and lead.category == "outbound" and lead.base_id is None


def test_sem_sdr_cai_na_fila_de_lead_novo(app):
    """2.0.0-alfa.187: o SDR é opcional; o card fica em Lead novo e quem der o play fica com ele."""
    client = login(app, "admin")
    sdr = add_user(app, "sergio", pd_role="sdr")
    form = _form(client)
    assert "Sem SDR (vai para a fila)" in form and " required" not in form.split('name="sdr"')[1].split(">")[0]
    assert _post(client, sdr="")["location"]
    with app.app_context():
        lead = V2Lead.query.one()
        lead_id = lead.id
        assert lead.sdr_id is None and lead.sdr_stage == "novo"
        entered = f"Entrou em {lead.sdr_stage_at:%d/%m/%Y}</span>"  # 2.0.0-alfa.188
    mine = login(app, "sergio")
    board = mine.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "Ana Prado" in board and entered in board
    mine.post(f"/v2/crm/leads/{lead_id}/play")
    assert "Entrou em " not in mine.get("/v2/crm/funil-prospeccao").get_data(as_text=True)  # só em Lead novo
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.sdr_id, lead.sdr_stage) == (sdr, "tentativa")


def test_ninguem_com_a_funcao_sdr(app):
    client = login(app, "admin")
    select = _form(client).split('name="sdr"')[1].split("</select>")[0]
    assert "Ninguém tem a função SDR" in select and select.count("<option") == 1 and not select.startswith(" required")
    assert _post(client, sdr="")["location"]
    with app.app_context():
        assert V2Lead.query.one().sdr_id is None


@pytest.mark.parametrize("saved,typed", [("21987654321", "(21) 98765-4321"), ("21938764402", "(21) 3876-4402"),
                                         ("21987654321", "(21) 8765-4321")])
def test_telefone_que_ja_esta_numa_base_nao_entra(app, saved, typed):
    base = _base(app, "Feira", saved)
    client = login(app, "admin")
    dialog = _post(client, telefone=typed)["dialog"]
    for text in ("Lead já cadastrado", "Não é possível cadastrar", "Feira", "Bruno Reis", "bruno@exemplo.com",
                 f"/v2/comercial/bases/bases/{base}"):
        assert text in dialog, text
    # nem escolhendo a própria base, nem criando uma nova (que não fica criada)
    assert _post(client, telefone=typed, base=str(base))["dialog"]
    assert _post(client, telefone=typed, base="nova", base_nova="Outra")["dialog"]
    with app.app_context():
        assert V2Lead.query.count() == 0 and Contact.query.count() == 1 and Base.query.count() == 1
    page = client.post(URL, data={"nome": "Ana", "telefone": typed})  # sem JavaScript, a mesma informação numa página
    assert page.status_code == 200 and "Bruno Reis" in page.get_data(as_text=True)


def test_telefone_que_ja_e_de_um_lead(app):
    client = login(app, "admin")
    sdr = add_user(app, "sergio", pd_role="sdr")
    add_user(app, "sonia", pd_role="sdr")
    base = _base(app, "Feira")
    assert _post(client, sdr=str(sdr), base=str(base))["location"]
    dialog = _post(client, nome="Outra", sdr=str(sdr))["dialog"]
    # o lead também é contato da base dele: aparece uma vez só
    assert dialog.count("v2-dup-base") == 1 and "Feira" in dialog and "Lead novo" in dialog and "Ver no pipeline" in dialog
    # 2.0.0-alfa.140: um botão só, no centro, fora do quadro dos dados; a janela fecha no X
    foot = dialog.split("</section>")[1]
    assert "v2-dup-act" in foot and foot.count("<a ") == 1 and "Ver no pipeline" in foot and "Entendi" not in dialog
    # outro SDR não pode abrir a ficha, mas vê de quem é e em qual base está
    dialog = _post(login(app, "sonia"), nome="Outra")["dialog"]
    assert "Ana Prado" in dialog and "Feira" in dialog and "Abrir lead" not in dialog
    assert "v2-dup-act" not in dialog and "data-dialog-close" in dialog  # sem nada para abrir, fica só o X
    assert _leads(app) == 1


def test_lead_avulso_e_de_base_da_v2(app):
    client = login(app, "admin")
    assert _post(client)["location"]
    assert "Inseridos individualmente no sistema" in _post(client)["dialog"]
    with app.app_context():
        columns = {c.name for c in V2LeadBase.__table__.columns}
        base = V2LeadBase(**{k: v for k, v in {"name": "Planilha Nova", "lead_origin": "Site"}.items() if k in columns})
        for c in V2LeadBase.__table__.columns:  # datas obrigatórias
            if c.name.endswith("_at") and not c.nullable:
                setattr(base, c.name, V2Lead.query.first().created_at)
        db.session.add(base)
        db.session.flush()
        V2Lead.query.one().lead_base_id = base.id
        db.session.commit()
    assert "Planilha Nova" in _post(client)["dialog"]


def test_card_mostra_sdr_e_closer_com_foto(app):
    client = login(app, "admin")
    sdr, closer = add_user(app, "sergio", pd_role="sdr"), add_user(app, "carla", pd_role="closer")
    _post(client, sdr=str(sdr))
    card = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True).split('class="v2-deal is-waiting"')[1].split("</div>")[0]
    assert card.count("v2-deal-av") == 1 and "SDR: " in card and "Closer: " not in card
    assert "Aguardando iniciar" not in card
    with app.app_context():
        V2Lead.query.one().closer_id = closer
        db.session.commit()
        assert db.session.get(User, closer) is not None
    card = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True).split('class="v2-deal is-waiting"')[1].split("</div>")[0]
    assert card.count("v2-deal-av") == 2 and "SDR: " in card and "Closer: " in card

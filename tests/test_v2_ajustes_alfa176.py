"""2.0.0-alfa.176: os dados do lead, na ficha, andam junto com o contato dele em Bases de leads."""

from app.goals import now_br
from app.models import Base, Contact, User, db
from app.v2.models import V2Lead, V2LeadEvent

from .conftest import login
from .test_v2_atividades import add_user

MODAL = {"X-Modal-Form": "1"}


def _lead(name, phone, base=None, contact=None):
    now = now_br()
    lead = V2Lead(name=name, phone=phone, category="outbound", origin=base.name if base else "Cadastro manual",
                  base_id=base.id if base else None, contact_id=contact.id if contact else None, sdr_stage="tentativa",
                  sdr_stage_at=now, created_at=now, updated_at=now,
                  sdr_id=User.query.filter_by(username="ana").one().id)
    db.session.add(lead)
    db.session.flush()
    return lead


def _contact(base, name, phone):
    contact = Contact(base_id=base.id, full_name=name, first_name=name.split()[0], phone=phone)
    db.session.add(contact)
    db.session.flush()
    return contact


def _seed(app):
    add_user(app, "ana", pd_role="sdr")
    with app.app_context():
        varejo, clinicas = Base(name="Varejo"), Base(name="Clínicas")
        db.session.add_all([varejo, clinicas])
        db.session.flush()
        contact = _contact(varejo, "Rui Costa", "21988880001")
        _contact(clinicas, "Bia Souza", "21988880002")
        ids = {"varejo": varejo.id, "clinicas": clinicas.id, "contact": contact.id,
               "rui": _lead("Rui Costa", "21988880001", varejo, contact).id,
               "avulso": _lead("Leo Dias", "21988880003").id}
        db.session.commit()
    return login(app, "ana"), ids


def _save(client, lead_id, **form):
    return client.post(f"/v2/crm/leads/{lead_id}/dados", data=form, headers=MODAL).get_json()


def _state(app, ids):
    with app.app_context():
        lead, contact = db.session.get(V2Lead, ids["rui"]), db.session.get(Contact, ids["contact"])
        return (lead.name, lead.phone, lead.base_id, lead.origin), (contact.full_name, contact.first_name, contact.phone,
                                                                    contact.base_id)


def test_base_na_ficha(app):
    client, ids = _seed(app)
    page = client.get(f"/v2/crm/leads/{ids['rui']}").get_data(as_text=True)
    assert "<dt>Base de leads</dt><dd>Varejo</dd>" in page
    form = page.split("data-sec-form")[1].split("</form>")[0]
    assert form.index('name="origem"') < form.index('name="base"') < form.index("SDR responsável")
    assert f'value="{ids["varejo"]}" selected>Varejo' in form
    page = client.get(f"/v2/crm/leads/{ids['avulso']}").get_data(as_text=True)
    assert "<dt>Base de leads</dt><dd>Inseridos individualmente no sistema</dd>" in page


def test_telefone_que_ja_existe_nao_troca(app):
    client, ids = _seed(app)
    before = _state(app, ids)
    # só numa base, e com o 9 a menos: é o mesmo número
    for typed in ("(21) 98888-0002", "(21) 8888-0002"):
        answer = _save(client, ids["rui"], nome="Rui Costa", telefone=typed)
        assert answer == {"errors": ["Esse telefone já é de Bia Souza, em Clínicas. Use outro número."], "field": "telefone"}
    # em outro lead, mesmo confirmando
    answer = _save(client, ids["rui"], nome="Rui Costa", telefone="21988880003", confirmado="1")
    assert "já é de Leo Dias" in answer["errors"][0] and answer["field"] == "telefone"
    # 2.0.0-alfa.177: o erro de cada campo vai para baixo dele
    assert _save(client, ids["rui"], nome="Rui", telefone="123")["field"] == "telefone"
    assert _save(client, ids["rui"], nome="", telefone="21988880001")["field"] == "nome"
    assert _save(client, ids["rui"], nome="Rui", telefone="21988880001", email="x")["field"] == "email"
    page = client.post(f"/v2/crm/leads/{ids['rui']}/dados", data={"nome": "Rui", "telefone": "21988880002"}, follow_redirects=True)
    assert "já é de Bia Souza" in page.get_data(as_text=True)
    assert _state(app, ids) == before


def test_nome_e_telefone_mudam_na_base(app):
    client, ids = _seed(app)
    form = {"nome": "Rui Prado", "telefone": "(21) 98888-0009", "email": "rui@exemplo.com"}
    before = _state(app, ids)
    dialog = _save(client, ids["rui"], **form)["dialog"]
    assert "Alterar também na base de leads?" in dialog and "Varejo" in dialog and "Rui Prado" in dialog
    assert "(21) 98888-0009" in dialog and "data-dialog-close>Cancelar" in dialog and 'name="confirmado"' in dialog
    assert _state(app, ids) == before  # nada muda antes de confirmar
    assert "location" in _save(client, ids["rui"], confirmado="1", **form)
    assert _state(app, ids) == (("Rui Prado", "21988880009", ids["varejo"], "Varejo"),
                                ("Rui Prado", "Rui", "21988880009", ids["varejo"]))
    with app.app_context():
        assert db.session.get(Contact, ids["contact"]).email == "rui@exemplo.com"
        text = V2LeadEvent.query.filter_by(lead_id=ids["rui"], kind="dados").one().text
        assert "Alterado também em Bases de leads · Varejo" in text
    # nada que a base tenha: salva direto
    assert "location" in _save(client, ids["rui"], origem="Indicação", **form)
    # 2.0.0-alfa.179: o inserido individualmente também avisa, em qualquer um dos três dados
    same = {"nome": "Leo Dias", "telefone": "21988880003"}
    for change in ({"nome": "Leo Dias Jr"}, {"telefone": "21988880010"}, {"email": "leo@exemplo.com"}):
        dialog = _save(client, ids["avulso"], **{**same, **change})["dialog"]
        assert "também serão alterados em Bases de leads" in dialog and "Inseridos individualmente no sistema" in dialog
    with app.app_context():
        assert db.session.get(V2Lead, ids["avulso"]).phone == "21988880003"
    assert "location" in _save(client, ids["avulso"], nome="Leo Dias Jr", telefone="21988880010", confirmado="1")
    with app.app_context():
        assert db.session.get(V2Lead, ids["avulso"]).phone == "21988880010"
    # sem JavaScript, a confirmação abre como página
    page = client.post(f"/v2/crm/leads/{ids['rui']}/dados", data=dict(form, nome="Rui")).get_data(as_text=True)
    assert "Alterar também na base de leads?" in page


def test_trocar_a_base_migra_o_contato(app):
    client, ids = _seed(app)
    form = {"nome": "Rui Costa", "telefone": "21988880001", "origem": "Varejo", "base": ids["clinicas"]}
    dialog = _save(client, ids["rui"], **form)["dialog"]
    assert "Migrar para outra base?" in dialog and "será migrado também em Bases de leads" in dialog
    assert "location" in _save(client, ids["rui"], confirmado="1", **form)
    assert _state(app, ids) == (("Rui Costa", "21988880001", ids["clinicas"], "Clínicas"),
                                ("Rui Costa", "Rui", "21988880001", ids["clinicas"]))
    assert "<dt>Base de leads</dt><dd>Clínicas</dd>" in client.get(f"/v2/crm/leads/{ids['rui']}").get_data(as_text=True)
    # inserido individualmente: entra na base escolhida
    form = {"nome": "Leo Dias", "telefone": "21988880003", "base": ids["varejo"], "confirmado": "1"}
    assert "location" in _save(client, ids["avulso"], **form)
    with app.app_context():
        assert Contact.query.filter_by(base_id=ids["varejo"], phone="21988880003").one().full_name == "Leo Dias"
        assert db.session.get(V2Lead, ids["avulso"]).origin == "Varejo"
        # o mesmo número já está na outra base: não migra
        _contact(db.session.get(Base, ids["clinicas"]), "Leo", "21988880003")
        db.session.commit()
    client.get(f"/v2/crm/leads/{ids['avulso']}")  # a tela mostra os avisos do que já foi salvo
    errors = _save(client, ids["avulso"], **dict(form, base=ids["clinicas"]))["errors"]
    assert "já está na base Clínicas" in errors[0]


def test_mesmo_numero_em_duas_bases(app):
    client, ids = _seed(app)
    with app.app_context():
        other = _contact(db.session.get(Base, ids["clinicas"]), "Rui", "21988880001").id
        db.session.commit()
    dialog = _save(client, ids["rui"], nome="Rui Costa", telefone="21988880009")["dialog"]
    assert "Clínicas, Varejo" in dialog
    _save(client, ids["rui"], nome="Rui Costa", telefone="21988880009", confirmado="1")
    with app.app_context():
        assert db.session.get(Contact, other).phone == db.session.get(Contact, ids["contact"]).phone == "21988880009"
        assert db.session.get(Contact, other).full_name == "Rui"  # o nome não mudou na ficha: fica o da base

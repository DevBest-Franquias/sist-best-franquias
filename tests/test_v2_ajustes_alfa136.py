"""2.0.0-alfa.136: para o admin, o canal de origem do lead abre o contato dentro da base, em Bases de leads."""

from html import unescape

from app.models import Base, Contact, db
from app.v2 import crm
from app.v2.models import V2Lead

from .conftest import login
from .test_v2_atividades import _new_lead
from .test_v2_base_pipeline import _reactivation, _seed, _start


def _origin(page):
    return unescape(page.split("<dt>Canal de origem</dt><dd>")[1].split("</dd>")[0])


def test_canal_de_origem_abre_o_contato_na_base(app):
    base_id = _seed(app)
    admin = login(app, "admin")
    sdr, lead_id = _start(app, admin, base_id, _reactivation(app))
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        phone, name = lead.phone, lead.name
    cell = _origin(admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True))
    url = cell.split('href="')[1].split('"')[0]
    assert url.endswith(f"/bases/{base_id}?q={phone}#contatos") and url.startswith("/v2/")
    assert "<svg" in cell.split("</span>")[1]  # 2.0.0-alfa.142: o ícone de abrir ao lado do nome
    page = admin.get(url.split("#")[0]).get_data(as_text=True)
    table = page.split('id="contatos"')[1].split("<tbody>")[1].split("</tbody>")[0]
    assert name in table and table.count("phone-link") == 1  # só o contato dele
    assert "<a" not in _origin(sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True))  # só para o admin
    # 2.0.0-alfa.138: telefone corrigido na ficha e sem o vínculo direto, acha o contato pelo nome
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        contact_id, lead.contact_id, lead.phone, lead.email = lead.contact_id, None, "21911112222", None
        db.session.commit()
        assert crm.origin_place(lead) == {"base_id": base_id, "search": phone}
        lead.base_id = None  # só o nome da base na origem (trocada pelo lápis): vale do mesmo jeito
        lead.origin = db.session.get(Base, base_id).name.upper()
        assert crm.origin_place(lead) == {"base_id": base_id, "search": phone}
        db.session.rollback()
        db.session.delete(db.session.get(Contact, contact_id))
        db.session.commit()
    # o contato saiu da base: abre a base
    cell = _origin(admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True))
    assert cell.split('href="')[1].split('"')[0].endswith(f"/bases/{base_id}#contatos")


def test_lead_sem_base_abre_em_inseridos(app):
    admin = login(app, "admin")
    lead = _new_lead(app, admin)
    admin.post(f"/v2/crm/leads/{lead.id}/etapa", data={"etapa": "tentativa"})
    url = _origin(admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)).split('href="')[1].split('"')[0]
    assert url == f"/v2/crm/bases/inseridos?busca={lead.phone}"
    assert f"/v2/crm/leads/{lead.id}" in admin.get(url).get_data(as_text=True)

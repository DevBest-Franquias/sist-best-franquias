"""2.0.0-alfa.136: para o admin, o canal de origem do lead abre o contato dentro da base, em Bases de leads."""

from html import unescape

from app.models import Contact, db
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
    page = admin.get(url.split("#")[0]).get_data(as_text=True)
    table = page.split('id="contatos"')[1].split("<tbody>")[1].split("</tbody>")[0]
    assert name in table and table.count("phone-link") == 1  # só o contato dele
    assert "<a" not in _origin(sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True))  # só para o admin
    with app.app_context():  # sem o vínculo direto, acha pelo telefone; sem o contato, fica só o texto
        lead = db.session.get(V2Lead, lead_id)
        contact_id, lead.contact_id = lead.contact_id, None
        db.session.flush()
        assert crm.base_contact(lead).id == contact_id
        db.session.delete(db.session.get(Contact, contact_id))
        db.session.commit()
    assert "<a" not in _origin(admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True))


def test_lead_sem_base_fica_so_com_o_texto(app):
    admin = login(app, "admin")
    lead = _new_lead(app, admin)
    admin.post(f"/v2/crm/leads/{lead.id}/etapa", data={"etapa": "tentativa"})
    assert "<a" not in _origin(admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True))

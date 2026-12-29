"""2.0.0-alfa.177: busca de um lead, em Bases de leads, por nome, e-mail ou telefone, em todas as bases."""

from html import unescape

import pytest

from app.models import Contact, db
from app.v2.models import V2Lead

from .conftest import login
from .test_v2_ajustes_alfa176 import _seed
from .test_v2_atividades import add_user

URL = "/v2/crm/bases/buscar"


def _find(client, text):
    page = unescape(client.get(URL, query_string={"busca": text}).get_data(as_text=True))
    return [[cell.split(">", 1)[1].split("</td>")[0] for cell in row.split("<td")[1:]] for row in page.split("<tr>")[2:]], page


@pytest.fixture()
def cena(app):
    _, ids = _seed(app)
    with app.app_context():
        contact = Contact.query.filter_by(phone="21988880002").one()
        contact.full_name, contact.email = "José Conceição", "ze@exemplo.com"
        db.session.commit()
    return login(app, "admin"), ids


def test_busca_pelos_tres_dados(cena):
    client, ids = cena
    for text in ("jose conc", "CONCEIÇÃO josé", "ze@exemplo", "(21) 98888-0002", "2188880002", "+55 21 98888-0002", "8888-0002"):
        rows, _ = _find(client, text)
        assert len(rows) == 1, text
        name, email, phone, base = rows[0]
        assert (name, email, phone) == ("José Conceição", "ze@exemplo.com", "(21) 98888-0002"), text
        assert "Clínicas" in base and f"/bases/{ids['clinicas']}?q=21988880002#contatos" in base
    # quem já tem card aparece uma vez só, com o link da ficha; e o inserido individualmente também é achado
    [row] = _find(client, "rui")[0]
    assert f"/v2/crm/leads/{ids['rui']}" in row[0] and "Varejo" in row[3]
    [row] = _find(client, "Leo Dias")[0]
    assert f"/v2/crm/leads/{ids['avulso']}" in row[0] and row[3] == "Inseridos individualmente no sistema"
    assert len(_find(client, "2198888")[0]) == 3
    assert "Nenhum lead encontrado" in _find(client, "100%")[1] and "Nenhum" in _find(client, "abc.* (d")[1] and "pelo menos 3" in _find(client, "jo")[1]


def test_busca_na_tela_das_bases(cena):
    client, _ = cena
    page = client.get("/v2/comercial/bases/").get_data(as_text=True)
    assert "Buscar lead por nome, e-mail ou telefone" in page and f'data-live-url="{URL}"' in page
    assert page.index("v2-bases-stats") < page.index("v2-find-form") < page.index("data-live-area") < page.index("v2-bases-title")


def test_so_quem_ve_as_bases_busca(app, cena):
    add_user(app, "bia", pd_role="sdr")
    answer = login(app, "bia").get(URL, query_string={"busca": "jose"})
    assert answer.status_code in (302, 403, 404) and "ze@exemplo" not in answer.get_data(as_text=True)


def test_filtro_dos_pipelines_por_email(app, cena):
    client, ids = cena
    with app.app_context():
        lead = db.session.get(V2Lead, ids["rui"])
        lead.email, lead.name = "rui@exemplo.com", "Ruí Costa"
        db.session.commit()
    for text, found in (("rui@exemplo", True), ("RUI costa", True), ("98888-0001", True), ("outro@exemplo", False)):
        page = client.get("/v2/crm/funil-prospeccao", query_string={"busca": text}).get_data(as_text=True)
        assert "Filtrar por nome, e-mail ou telefone" in page and (f"/v2/crm/leads/{ids['rui']}" in page) is found, text

"""2.0.0-alfa.83: Importar contatos (antes + Cadastrar) também dentro de cada base, já com ela escolhida."""

import io

from app.models import Base, Contact, db
from app.v2.models import V2Lead

from .conftest import login


def test_importar_contatos_dentro_da_base(app):
    with app.app_context():
        base, other = Base(name="Feira Sul"), Base(name="Outra Lista")
        db.session.add_all([base, other])
        db.session.commit()
        base_id = base.id
    admin = login(app, "admin")
    url = f"/v2/comercial/bases/bases/{base_id}"
    page = admin.get(url).get_data(as_text=True)
    menu = page.split('class="v2-dropdown"')[1].split("</details>")[0]
    assert ">Importar contatos<" in menu
    assert f'href="/v2/crm/bases/cadastrar-lead?base={base_id}" data-modal' in menu
    assert f'href="/v2/crm/bases/importar?base={base_id}" data-modal' in menu

    # um lead: a base vem fixa, sem escolha, e a pessoa volta para a base
    form = admin.get(f"/v2/crm/bases/cadastrar-lead?base={base_id}").get_data(as_text=True)
    assert f'<input type="hidden" name="base" value="{base_id}">' in form and "Outra Lista" not in form
    assert f'name="voltar" value="{url}"' in form
    resp = admin.post("/v2/crm/leads/novo", data={"nome": "Lia Nova", "telefone": "21987654601", "categoria": "inbound",
                                                  "base": base_id, "voltar": url})
    assert resp.headers["Location"].endswith(url)

    # planilha: idem
    form = admin.get(f"/v2/crm/bases/importar?base={base_id}").get_data(as_text=True)
    assert f'name="base_id" value="{base_id}"' in form and "<select" not in form.split("data-modal-body")[1].split("</form>")[0]
    sheet = io.BytesIO("Nome completo;Telefone\nCarla Mota;11987650101\n".encode())
    resp = admin.post("/v2/comercial/bases/bases/nova", data={"file": (sheet, "b.csv"), "base_id": str(base_id)},
                      content_type="multipart/form-data")
    assert resp.status_code == 200
    with app.app_context():
        assert {c.full_name for c in Contact.query.filter_by(base_id=base_id)} == {"Lia Nova", "Carla Mota"}
        assert V2Lead.query.filter_by(name="Lia Nova").one().base_id == base_id
        assert Contact.query.filter(Contact.base_id != base_id).count() == 0

    assert admin.get("/v2/crm/bases/importar?base=999999").status_code == 404
    assert admin.get("/v2/crm/bases/cadastrar-lead?base=x").status_code == 404

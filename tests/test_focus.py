import io

from app.models import Base, db

from .conftest import login, xlsx


def make_base(client, name):
    client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Lead Teste", "11987654321"]])), "b.xlsx")}, content_type="multipart/form-data")
    return Base.query.filter_by(name=name).one().id


def test_admin_marks_base_as_focus_and_everyone_sees_it(app, client, user_client):
    with app.app_context():
        make_base(client, "A primeira")
        focus_id = make_base(client, "Z feira")
    # usuário comum não marca
    user_client.post(f"/bases/{focus_id}/foco", data={"recado": "x"})
    with app.app_context():
        assert not db.session.get(Base, focus_id).is_focus

    client.post(f"/bases/{focus_id}/foco", data={"recado": "  Leads quentes,   ligar até sexta "})
    with app.app_context():
        base = db.session.get(Base, focus_id)
        assert base.is_focus and base.focus_note == "Leads quentes, ligar até sexta"
        assert base.focus_by.name == "Admin" and base.focus_at is not None

    page = user_client.get("/").get_data(as_text=True)
    assert "Foco do momento" in page and "Foco do gestor" in page and "Leads quentes, ligar até sexta" in page
    assert page.index("Z feira") < page.index("A primeira")  # base em foco vem primeiro
    detail = user_client.get(f"/bases/{focus_id}").get_data(as_text=True)
    assert "O gestor quer que o time trabalhe esta lista agora" in detail and "Tirar do foco" not in detail
    assert "Tirar do foco" in client.get(f"/bases/{focus_id}").get_data(as_text=True)

    too_long = client.post(f"/bases/{focus_id}/foco", data={"recado": "x" * 201}, follow_redirects=True)
    assert "até 200 caracteres" in too_long.get_data(as_text=True)

    client.post(f"/bases/{focus_id}/foco", data={"acao": "tirar"})
    with app.app_context():
        base = db.session.get(Base, focus_id)
        assert not base.is_focus and base.focus_note is None
    assert "Foco do momento" not in login(app, "comum").get("/").get_data(as_text=True)

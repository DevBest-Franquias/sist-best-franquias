"""2.0.0-alfa.115: função Acelerador em Usuários."""

from app.models import User
from app.v2 import secoes

from .conftest import login


def _nova(client, email, cargo):
    return client.post("/v2/configuracoes/usuarios", data={"email": email, "password": "senha-temporaria", "cargo": cargo},
                       follow_redirects=True)


def test_criar_acelerador_e_liberar_telas(app, client):
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    assert '<option value="acelerador" >Acelerador</option>' in page
    assert _nova(client, "ace@exemplo.com.br", "acelerador").status_code == 200
    with app.app_context():
        ace = User.query.filter_by(email="ace@exemplo.com.br").one()
        ace_id = ace.id
        assert secoes.functions_of(ace) == ["acelerador"] and ace.v2_level == "Acelerador"
        assert secoes.profile_of(ace) == ("acelerador", ["alertas"])  # as telas se marcam na pessoa
    modal = client.get(f"/v2/configuracoes/usuarios/{ace_id}/editar").get_data(as_text=True)
    assert 'name="funcao" value="acelerador" checked' in modal
    # junto com outra função: as telas das duas
    client.post(f"/v2/configuracoes/usuarios/{ace_id}/acesso", data={"funcao": ["acelerador", "consultor"]})
    with app.app_context():
        ace = User.query.filter_by(email="ace@exemplo.com.br").one()
        assert secoes.functions_label(ace) == "Consultor estratégico · Acelerador"
        assert "ongoing" in secoes.profile_of(ace)[1]

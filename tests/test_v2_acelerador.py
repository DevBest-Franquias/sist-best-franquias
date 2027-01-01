"""2.0.0-alfa.115: função Acelerador em Usuários."""

from app.models import User, db
from app.v2 import secoes

from .conftest import login
from .test_v2_atividades import add_user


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
        assert secoes.profile_of(ace) == ("acelerador", [])  # as telas se marcam na pessoa
    modal = client.get(f"/v2/configuracoes/usuarios/{ace_id}/editar").get_data(as_text=True)
    assert 'name="funcao" value="acelerador" checked' in modal
    # junto com outra função: as telas das duas
    client.post(f"/v2/configuracoes/usuarios/{ace_id}/acesso", data={"funcao": ["acelerador", "consultor"]})
    with app.app_context():
        ace = User.query.filter_by(email="ace@exemplo.com.br").one()
        assert secoes.functions_label(ace) == "Consultor estratégico · Acelerador"
        assert "ongoing" in secoes.profile_of(ace)[1]


def test_sem_a_tela_alertas(app, client):
    """2.0.0-alfa.273: a tela saiu das Configurações e das sessões; quem só tinha ela vê o aviso, sem erro."""
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    assert "/configuracoes/alertas" not in page and "Alertas" not in page
    assert client.get("/v2/configuracoes/alertas").status_code == 302  # endereço salvo: primeira tela de Configurações
    ace_id = add_user(app, "ace", pd_role="sdr")
    with app.app_context():
        secoes.save_access(db.session.get(User, ace_id), "acelerador", [], None, pages={"alertas": "editar"})  # marcação de antes
    person = login(app, "ace")
    home = person.get("/v2/")
    assert home.status_code == 200 and "ainda não abre nenhuma tela" in home.get_data(as_text=True)
    assert person.get("/v2/configuracoes/alertas").status_code in (302, 404)

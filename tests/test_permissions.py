import io
import sqlite3
from datetime import timedelta

from app import create_app
from app.models import Activity, ActivityUpload, Base, User, db, utcnow

from .conftest import login, xlsx


def new_base(client, name="Base A", phone="11999990000"):
    return client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Ana", phone]])), "b.xlsx")}, content_type="multipart/form-data")


def new_upload(client, phone="11999990000", day="01/10/2026", channel="ligacao"):
    return client.post("/atividades/subir", data={"channel": channel, "file": (io.BytesIO(xlsx([
        ["Telefone", "Data"], [phone, day]])), "a.xlsx")}, content_type="multipart/form-data")


def first_access(app, username, temp_password, new_password="minha-senha-1"):
    """Entra com a senha temporária e cria a própria senha."""
    c = login(app, username, temp_password)
    c.post("/primeiro-acesso", data={"new_password": new_password, "confirm_password": new_password})
    return c


def user_id(app, username):
    with app.app_context():
        return User.query.filter_by(username=username).one().id


# --------------------------------------------------------------- usuário comum

def test_regular_user_uses_everything_but_admin_screens(app, user_client):
    assert new_base(user_client).status_code == 200
    assert new_upload(user_client).status_code == 200
    with app.app_context():
        base_id = Base.query.one().id
    for url in ["/", f"/bases/{base_id}", "/atividades", "/atividades/subir", f"/bases/{base_id}/exportar.xlsx", "/conta"]:
        assert user_client.get(url).status_code == 200, url
    response = user_client.get("/usuarios", follow_redirects=True)
    assert "Apenas administradores" in response.get_data(as_text=True)
    assert "Usuários</span>" not in user_client.get("/").get_data(as_text=True)


def test_regular_user_cannot_delete_base(app, user_client):
    new_base(user_client)
    with app.app_context():
        base_id = Base.query.one().id
    page = user_client.get(f"/bases/{base_id}").get_data(as_text=True)
    assert "Só administradores podem excluir bases" in page
    user_client.post(f"/bases/{base_id}/excluir", data={"confirm_name": "Base A"})
    with app.app_context():
        assert Base.query.count() == 1


def test_admin_can_delete_base(app, client):
    new_base(client)
    with app.app_context():
        base_id = Base.query.one().id
    client.post(f"/bases/{base_id}/excluir", data={"confirm_name": "Base A"})
    with app.app_context():
        assert Base.query.count() == 0


def test_undo_rules(app, client, user_client):
    new_base(client)
    new_upload(user_client, day="01/10/2026")  # envio do usuário comum
    new_upload(client, day="02/10/2026")  # envio do admin
    with app.app_context():
        own = ActivityUpload.query.filter_by(uploaded_by_id=user_id(app, "comum")).one().id
        other = ActivityUpload.query.filter_by(uploaded_by_id=user_id(app, "admin")).one().id

    # não desfaz envio de outra pessoa
    user_client.post(f"/atividades/{other}/excluir")
    with app.app_context():
        assert db.session.get(ActivityUpload, other) is not None

    # depois do prazo, nem o próprio
    with app.app_context():
        db.session.get(ActivityUpload, own).uploaded_at = utcnow() - timedelta(hours=25)
        db.session.commit()
    user_client.post(f"/atividades/{own}/excluir")
    with app.app_context():
        assert db.session.get(ActivityUpload, own) is not None

    # dentro do prazo, desfaz o próprio
    with app.app_context():
        db.session.get(ActivityUpload, own).uploaded_at = utcnow()
        db.session.commit()
    user_client.post(f"/atividades/{own}/excluir")
    with app.app_context():
        assert db.session.get(ActivityUpload, own) is None

    # admin desfaz qualquer um
    client.post(f"/atividades/{other}/excluir")
    with app.app_context():
        assert ActivityUpload.query.count() == 0 and Activity.query.count() == 0


# ---------------------------------------------------------------- tela de usuários

def test_admin_creates_users_and_roles(app, client):
    page = client.get("/usuarios").get_data(as_text=True)
    assert "Novo usuário" in page and "comum" in page

    client.post("/usuarios", data={"username": "Joao.Silva", "password": "senha-boa", "is_admin": "1"})
    with app.app_context():
        joao = User.query.filter_by(username="joao.silva").one()
        assert joao.is_admin

    # validações
    for data in [{"username": "a!", "password": "senha-boa"},
                 {"username": "comum", "password": "senha-boa"},
                 {"username": "novo", "password": "curta"}]:
        client.post("/usuarios", data=data)
    with app.app_context():
        assert User.query.count() == 3

    client.post(f"/usuarios/{user_id(app, 'joao.silva')}/perfil", data={"is_admin": "0"})
    with app.app_context():
        assert not User.query.filter_by(username="joao.silva").one().is_admin

    # login sem diferenciar maiúsculas, depois de criar a própria senha
    joao_client = first_access(app, "JOAO.SILVA", "senha-boa")
    assert joao_client.get("/").status_code == 200


def test_admin_cannot_lock_themselves_out(app, client):
    me = user_id(app, "admin")
    client.post(f"/usuarios/{me}/perfil", data={"is_admin": "0"})
    client.post(f"/usuarios/{me}/status", data={"active": "0"})
    with app.app_context():
        admin = db.session.get(User, me)
        assert admin.is_admin and admin.active


def test_last_active_admin_is_kept(app, client):
    client.post("/usuarios", data={"username": "chefe", "password": "senha-boa", "is_admin": "1"})
    chefe = first_access(app, "chefe", "senha-boa")
    chefe.post(f"/usuarios/{user_id(app, 'admin')}/status", data={"active": "0"})  # ok: chefe continua admin
    with app.app_context():
        assert not User.query.filter_by(username="admin").one().active
    # o único admin ativo restante é o próprio chefe, que não pode se rebaixar
    chefe.post(f"/usuarios/{user_id(app, 'chefe')}/perfil", data={"is_admin": "0"})
    with app.app_context():
        assert User.query.filter_by(is_admin=True, active=True).count() == 1


def test_deactivated_user_is_logged_out_and_cannot_login(app, client, user_client):
    assert user_client.get("/").status_code == 200
    client.post(f"/usuarios/{user_id(app, 'comum')}/status", data={"active": "0"})
    assert user_client.get("/").status_code == 302  # sessão encerrada
    response = app.test_client().post("/login", data={"username": "comum", "password": "senha123"})
    assert response.status_code == 403
    assert "desativado" in response.get_data(as_text=True)
    client.post(f"/usuarios/{user_id(app, 'comum')}/status", data={"active": "1"})
    assert login(app, "comum").get("/").status_code == 200


def test_password_reset_ends_sessions(app, client, user_client):
    client.post(f"/usuarios/{user_id(app, 'comum')}/senha",
                data={"password": "nova-senha-1", "confirm_password": "nova-senha-1"})
    assert user_client.get("/").status_code == 302
    assert first_access(app, "comum", "nova-senha-1", "outra-senha-2").get("/").status_code == 200


def test_change_own_password(app, user_client):
    user_client.post("/conta", data={"current_password": "errada", "new_password": "nova-senha-1", "confirm_password": "nova-senha-1"})
    with app.app_context():
        assert User.query.filter_by(username="comum").one().check_password("senha123")
    response = user_client.post("/conta", data={"current_password": "senha123", "new_password": "nova-senha-1",
                                                 "confirm_password": "nova-senha-1"}, follow_redirects=True)
    assert "Senha alterada" in response.get_data(as_text=True)
    assert user_client.get("/").status_code == 200  # continua logado
    with app.app_context():
        assert User.query.filter_by(username="comum").one().check_password("nova-senha-1")


def test_last_login_recorded(app):
    login(app, "comum")
    with app.app_context():
        assert User.query.filter_by(username="comum").one().last_login_at is not None


# ------------------------------------------------------------------- migração

def test_migrates_database_from_previous_version(tmp_path):
    """Banco criado pela versão anterior (sem perfis) ganha as colunas e um admin."""
    path = tmp_path / "antigo.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE user (id INTEGER PRIMARY KEY, username VARCHAR(80) UNIQUE NOT NULL,
                           password_hash VARCHAR(255) NOT NULL, created_at DATETIME NOT NULL);
        INSERT INTO user VALUES (1, 'matheus', 'x', '2026-10-01 10:00:00');
        INSERT INTO user VALUES (2, 'estagiario', 'x', '2026-10-02 10:00:00');
    """)
    con.close()
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}"})
    with app.app_context():
        users = {u.username: u for u in User.query}
        assert users["matheus"].is_admin and users["matheus"].active
        assert not users["estagiario"].is_admin and users["estagiario"].active
        assert not users["matheus"].must_change_password
    create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}"})  # rodar de novo não quebra


# ------------------------------------------------- senha temporária e login

def test_new_user_must_create_own_password(app, client):
    client.post("/usuarios", data={"username": "João da Silva", "password": "temporaria1"})
    with app.app_context():
        joao = User.query.filter_by(username="joao.da.silva").one()
        assert joao.must_change_password

    # pode entrar digitando o nome como foi cadastrado
    c = login(app, "João da Silva", "temporaria1")
    for url in ["/", "/atividades", "/usuarios", "/conta"]:
        response = c.get(url)
        assert response.status_code == 302 and "/primeiro-acesso" in response.headers["Location"], url
    assert "Crie sua senha" in c.get("/primeiro-acesso").get_data(as_text=True)

    # não aceita repetir a temporária nem confirmação diferente
    c.post("/primeiro-acesso", data={"new_password": "temporaria1", "confirm_password": "temporaria1"})
    c.post("/primeiro-acesso", data={"new_password": "minha-senha-1", "confirm_password": "outra-coisa"})
    with app.app_context():
        assert User.query.filter_by(username="joao.da.silva").one().must_change_password

    response = c.post("/primeiro-acesso", data={"new_password": "minha-senha-1", "confirm_password": "minha-senha-1"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/")
    assert c.get("/").status_code == 200
    with app.app_context():
        joao = User.query.filter_by(username="joao.da.silva").one()
        assert not joao.must_change_password and joao.check_password("minha-senha-1")
    assert login(app, "joao.da.silva", "temporaria1").get("/").status_code == 302  # temporária não vale mais


def test_admin_resets_own_password_with_confirmation(app, client):
    me = user_id(app, "admin")
    client.post(f"/usuarios/{me}/senha", data={"password": "nova-senha-1", "confirm_password": "diferente-1"})
    with app.app_context():
        assert db.session.get(User, me).check_password("senha123")
    client.post(f"/usuarios/{me}/senha", data={"password": "nova-senha-1", "confirm_password": "nova-senha-1"})
    with app.app_context():
        admin = db.session.get(User, me)
        assert admin.check_password("nova-senha-1") and not admin.must_change_password
    assert client.get("/usuarios").status_code == 200  # continua logado, sem troca obrigatória


def test_admin_renames_logins_including_own(app, client):
    me = user_id(app, "admin")
    client.post(f"/usuarios/{me}/login", data={"username": "Matheus Sant"})
    with app.app_context():
        assert db.session.get(User, me).username == "matheus.sant"
    assert client.get("/usuarios").status_code == 200  # continua logado
    assert login(app, "matheus.sant").get("/").status_code == 200

    other = user_id(app, "comum")
    client.post(f"/usuarios/{other}/login", data={"username": "MATHEUS.SANT"})  # já existe
    client.post(f"/usuarios/{other}/login", data={"username": "!!"})  # inválido
    with app.app_context():
        assert db.session.get(User, other).username == "comum"
    client.post(f"/usuarios/{other}/login", data={"username": "Estagiário"})
    with app.app_context():
        assert db.session.get(User, other).username == "estagiario"

    # usuário comum não renomeia ninguém
    estagiario = login(app, "estagiario")
    estagiario.post(f"/usuarios/{me}/login", data={"username": "hacker"})
    with app.app_context():
        assert db.session.get(User, me).username == "matheus.sant"


def test_renamed_admin_user_is_not_recreated(monkeypatch, tmp_path):
    """Trocar o login do ADMIN_USER não faz o login antigo voltar a existir."""
    monkeypatch.setenv("ADMIN_USER", "matheus")
    monkeypatch.setenv("ADMIN_PASSWORD", "senha-da-vercel")
    url = f"sqlite:///{tmp_path / 'r.db'}"
    app = create_app({"SQLALCHEMY_DATABASE_URI": url})
    with app.app_context():
        user = User.query.filter_by(username="matheus").one()
        assert user.is_admin and not user.must_change_password
        user.username = "matheus.sant"
        db.session.commit()
    app = create_app({"SQLALCHEMY_DATABASE_URI": url})  # novo cold start
    with app.app_context():
        assert [u.username for u in User.query] == ["matheus.sant"]


def test_delete_single_contact(app, client, user_client):
    client.post("/bases/nova", data={"name": "Base A", "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "11999990001"]])), "b.xlsx")}, content_type="multipart/form-data")
    new_upload(client, phone="11999990000")
    with app.app_context():
        base_id = Base.query.one().id
        from app.models import Contact
        ana = Contact.query.filter_by(phone="11999990000").one().id

    # usuário comum não vê o botão e não consegue excluir
    assert f"/contatos/{ana}/excluir" not in user_client.get(f"/bases/{base_id}").get_data(as_text=True)
    user_client.post(f"/contatos/{ana}/excluir")
    with app.app_context():
        from app.models import Contact
        assert Contact.query.count() == 2

    page = client.get(f"/bases/{base_id}?q=ana").get_data(as_text=True)
    assert f"/contatos/{ana}/excluir" in page
    response = client.post(f"/contatos/{ana}/excluir?next=/bases/{base_id}?q=ana")
    assert response.headers["Location"].endswith(f"/bases/{base_id}?q=ana")
    with app.app_context():
        from app.models import Contact
        assert [c.full_name for c in Contact.query] == ["Bia"]
        assert Activity.query.count() == 1  # atividade continua salva

    # next externo é ignorado
    with app.app_context():
        from app.models import Contact
        bia = Contact.query.one().id
    response = client.post(f"/contatos/{bia}/excluir?next=https://evil.com")
    assert response.headers["Location"].endswith(f"/bases/{base_id}")

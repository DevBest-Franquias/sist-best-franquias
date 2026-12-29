import base64
import io
import sqlite3
from datetime import timedelta

from app import create_app
from app.models import Activity, ActivityUpload, Base, User, db, utcnow
from app.v2.models import V2UserPhoto

from .conftest import login, xlsx


def new_base(client, name="Base A", phone="11999990000"):
    return client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Ana", phone]])), "b.xlsx")}, content_type="multipart/form-data")


def new_upload(client, phone="11999990000", day="01/10/2026", channel="ligacao"):
    return client.post("/atividades/subir", data={"channel": channel, "file": (io.BytesIO(xlsx([
        ["Telefone", "Data"], [phone, day]])), "a.xlsx")}, content_type="multipart/form-data")


FOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"0" * 60).decode()


def first_access(app, username, temp_password, new_password="minha-senha-1"):
    """Entra com a senha temporária e cria a própria senha."""
    c = login(app, username, temp_password)
    c.post("/primeiro-acesso", data={"name": "Pessoa Teste", "new_password": new_password,
                                     "confirm_password": new_password, "foto": FOTO})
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
    assert "Novo usuário" in page and "Comum" in page

    client.post("/usuarios", data={"email": " Joao.Silva@Best.com ", "password": "senha-boa", "is_admin": "1"})
    with app.app_context():
        joao = User.query.filter_by(email="joao.silva@best.com").one()
        assert joao.is_admin and joao.username == "joao.silva@best.com"

    # validações: e-mail inválido, e-mail repetido, senha curta
    for data in [{"email": "sem-arroba", "password": "senha-boa"},
                 {"email": "JOAO.SILVA@best.com", "password": "senha-boa"},
                 {"email": "novo@best.com", "password": "curta"}]:
        client.post("/usuarios", data=data)
    with app.app_context():
        assert User.query.count() == 3

    client.post(f"/usuarios/{user_id(app, 'joao.silva@best.com')}/perfil", data={"is_admin": "0"})
    with app.app_context():
        assert not User.query.filter_by(email="joao.silva@best.com").one().is_admin

    # login pelo e-mail, sem diferenciar maiúsculas, depois de criar a própria senha
    joao_client = first_access(app, "JOAO.SILVA@best.com", "senha-boa")
    assert joao_client.get("/").status_code == 200


def test_admin_cannot_lock_themselves_out(app, client):
    me = user_id(app, "admin")
    client.post(f"/usuarios/{me}/perfil", data={"is_admin": "0"})
    client.post(f"/usuarios/{me}/status", data={"active": "0"})
    with app.app_context():
        admin = db.session.get(User, me)
        assert admin.is_admin and admin.active


def test_last_active_admin_is_kept(app, client):
    client.post("/usuarios", data={"email": "chefe@best.com", "password": "senha-boa", "is_admin": "1"})
    chefe = first_access(app, "chefe@best.com", "senha-boa")
    chefe.post(f"/usuarios/{user_id(app, 'admin')}/status", data={"active": "0"})  # ok: chefe continua admin
    with app.app_context():
        assert not User.query.filter_by(username="admin").one().active
    # o único admin ativo restante é o próprio chefe, que não pode se rebaixar
    chefe.post(f"/usuarios/{user_id(app, 'chefe@best.com')}/perfil", data={"is_admin": "0"})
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


def test_users_list_hides_last_login(app, client):
    login(app, "comum")
    for url in ("/usuarios", "/v2/configuracoes/usuarios"):
        page = client.get(url).get_data(as_text=True)
        assert "Comum" in page, url
        assert "Último acesso" not in page and "Nunca entrou" not in page, url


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
    client.post("/usuarios", data={"email": "joao@best.com", "password": "temporaria1"})
    with app.app_context():
        joao = User.query.filter_by(email="joao@best.com").one()
        assert joao.must_change_password

    c = login(app, "joao@best.com", "temporaria1")
    for url in ["/", "/atividades", "/usuarios", "/conta"]:
        response = c.get(url)
        assert response.status_code == 302 and "/primeiro-acesso" in response.headers["Location"], url
    assert "Crie sua senha" in c.get("/primeiro-acesso").get_data(as_text=True)

    # não aceita repetir a temporária nem confirmação diferente
    c.post("/primeiro-acesso", data={"name": "João", "new_password": "temporaria1", "confirm_password": "temporaria1"})
    c.post("/primeiro-acesso", data={"name": "João", "new_password": "minha-senha-1", "confirm_password": "outra-coisa"})
    with app.app_context():
        assert User.query.filter_by(email="joao@best.com").one().must_change_password

    c.post("/primeiro-acesso", data={"name": " ", "new_password": "minha-senha-1", "confirm_password": "minha-senha-1"})
    # a foto é obrigatória (2.0.0-alfa.216); a escolhida volta na tela quando outra coisa é recusada
    tudo = {"name": "  João   da Silva ", "new_password": "minha-senha-1", "confirm_password": "minha-senha-1"}
    assert "Escolha a sua foto para continuar." in c.post("/primeiro-acesso", data=tudo).get_data(as_text=True)
    assert "não é uma imagem válida" in c.post("/primeiro-acesso", data={**tudo, "foto": FOTO.replace("/9j/", "AAAA")}).get_data(as_text=True)
    assert f'src="{FOTO}"' in c.post("/primeiro-acesso", data={**tudo, "name": " ", "foto": FOTO}).get_data(as_text=True)
    with app.app_context():
        assert User.query.filter_by(email="joao@best.com").one().must_change_password
    response = c.post("/primeiro-acesso", data={**tudo, "foto": FOTO})
    assert response.status_code == 302 and response.headers["Location"].endswith("/")
    assert c.get("/").status_code == 200
    with app.app_context():
        joao = User.query.filter_by(email="joao@best.com").one()
        assert not joao.must_change_password and joao.check_password("minha-senha-1")
        assert joao.name == "João da Silva" and joao.display_name == "João da Silva"
        assert db.session.get(V2UserPhoto, joao.id).mime == "image/jpeg"
    assert login(app, "joao@best.com", "temporaria1").get("/").status_code == 302  # temporária não vale mais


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


def test_email_migration_for_existing_users(app, client):
    """Usuários antigos (sem e-mail) seguem entrando pelo nome até o admin cadastrar o e-mail."""
    page = client.get("/usuarios").get_data(as_text=True)
    assert "ainda sem e-mail" in page and "Sem e-mail" in page

    me = user_id(app, "admin")
    other = user_id(app, "comum")
    client.post(f"/usuarios/{me}/email", data={"email": "Matheus@Best.com"})
    client.post(f"/usuarios/{other}/email", data={"email": "estagio@best.com"})
    with app.app_context():
        assert db.session.get(User, me).email == "matheus@best.com"
    assert client.get("/usuarios").status_code == 200  # continua logado
    assert "ainda sem e-mail" not in client.get("/usuarios").get_data(as_text=True)

    # com e-mail cadastrado, só entra pelo e-mail (o nome antigo deixa de funcionar)
    assert login(app, "MATHEUS@best.com").get("/").status_code == 200
    assert login(app, "admin").get("/").status_code == 302
    assert login(app, "estagio@best.com").get("/").status_code == 200

    # e-mail repetido ou inválido não é aceito
    client.post(f"/usuarios/{other}/email", data={"email": "matheus@best.com"})
    client.post(f"/usuarios/{other}/email", data={"email": "invalido"})
    with app.app_context():
        assert db.session.get(User, other).email == "estagio@best.com"

    # usuário comum não altera e-mail de ninguém
    login(app, "estagio@best.com").post(f"/usuarios/{me}/email", data={"email": "hacker@x.com"})
    with app.app_context():
        assert db.session.get(User, me).email == "matheus@best.com"

    # telas mostram o e-mail
    assert "matheus@best.com" in client.get("/conta").get_data(as_text=True)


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


def test_existing_users_keep_their_name_and_can_change_it(app, client, tmp_path):
    # banco antigo: o nome de login vira nome de exibição
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE user (id INTEGER PRIMARY KEY, username VARCHAR(80) UNIQUE NOT NULL,
                           password_hash VARCHAR(255) NOT NULL, created_at DATETIME NOT NULL);
        INSERT INTO user VALUES (1, 'Matheus', 'x', '2026-10-01 10:00:00');
    """)
    con.close()
    old = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}"})
    with old.app_context():
        assert User.query.one().name == "Matheus"

    # Minha conta: trocar o nome de exibição
    client.post("/conta", data={"action": "name", "name": "Matheus Sant"})
    with app.app_context():
        assert User.query.filter_by(username="admin").one().name == "Matheus Sant"
    assert "Matheus Sant" in client.get("/conta").get_data(as_text=True)


def test_admin_is_a_role_not_an_account(monkeypatch, tmp_path):
    """Sem conta 'admin' automática: banco vazio leva à configuração inicial."""
    monkeypatch.setenv("ADMIN_USER", "admin")  # variáveis antigas não têm mais efeito
    monkeypatch.setenv("ADMIN_PASSWORD", "qualquer")
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'vazio.db'}", "WTF_CSRF_ENABLED": False})
    with app.app_context():
        assert User.query.count() == 0
    c = app.test_client()
    assert c.get("/login").headers["Location"].endswith("/configuracao-inicial")
    assert "Crie o primeiro acesso" in c.get("/configuracao-inicial").get_data(as_text=True)
    c.post("/configuracao-inicial", data={"name": "Matheus", "email": "Matheus@Best.com",
                                          "password": "senha-forte", "confirm_password": "senha-forte"})
    assert c.get("/", follow_redirects=True).status_code == 200  # cai na nova versão
    with app.app_context():
        user = User.query.one()
        assert (user.email, user.name, user.is_admin, user.must_change_password) == ("matheus@best.com", "Matheus", True, False)
    # com usuários, a configuração inicial não existe mais
    other = app.test_client()
    assert other.get("/configuracao-inicial").headers["Location"].endswith("/login")
    other.post("/configuracao-inicial", data={"name": "Intruso", "email": "x@x.com",
                                              "password": "senha-forte", "confirm_password": "senha-forte"})
    with app.app_context():
        assert User.query.count() == 1


def test_delete_user_without_history(app, client):
    client.post("/usuarios", data={"email": "engano@best.com", "password": "senha-boa"})
    engano = user_id(app, "engano@best.com")
    assert f"/usuarios/{engano}/excluir" in client.get("/usuarios").get_data(as_text=True)

    # quem tem histórico (enviou planilha) não pode ser excluído, só desativado
    new_base(client)
    admin_id = user_id(app, "admin")
    comum = user_id(app, "comum")
    from .conftest import login as do_login
    new_upload(do_login(app, "comum"))
    page = client.get("/usuarios").get_data(as_text=True)
    assert f"/usuarios/{comum}/excluir" not in page
    client.post(f"/usuarios/{comum}/excluir")
    client.post(f"/usuarios/{admin_id}/excluir")  # a própria conta também não
    with app.app_context():
        assert db.session.get(User, comum) is not None and db.session.get(User, admin_id) is not None

    client.post(f"/usuarios/{engano}/excluir")
    with app.app_context():
        assert db.session.get(User, engano) is None

import io
import os
import shutil

import pytest
from jinja2 import FileSystemBytecodeCache
from openpyxl import Workbook

import app.models as models
from app import create_app
from app.models import AppSetting, User, db
from werkzeug.security import generate_password_hash

# Senha nos testes: hash rápido. O padrão (scrypt) é lento de propósito e tomava metade do tempo da suíte;
# a conferência (check_password_hash) lê o método gravado no próprio hash, então nada mais muda.
models.generate_password_hash = lambda password: generate_password_hash(password, method="pbkdf2:sha256:1")


# O banco pronto (tabelas, migrações e os dois usuários) é criado uma vez por processo e copiado para cada teste: criar do
# zero a cada teste levava mais da metade do tempo da suíte. A criação do zero tem os testes dela (test_permissions e
# test_tweaks2). O mesmo vale para as telas compiladas pelo Jinja, guardadas em disco e refeitas quando o arquivo muda.
_ready: dict = {}


def _new_app(database_url: str):
    app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False, "SQLALCHEMY_DATABASE_URI": database_url})
    app.jinja_env.bytecode_cache = _ready["jinja"]
    return app


def _fill(database_url: str) -> None:
    app = _new_app(database_url)
    with app.app_context():
        admin = User(username="admin", name="Admin", is_admin=True)
        admin.set_password("senha123")
        comum = User(username="comum", name="Comum")
        comum.set_password("senha123")
        db.session.add_all([admin, comum])
        # Os testes do sistema atual usam os endereços de sempre (/metas, /fila...): com o 1.x religado eles abrem
        # a tela antiga. Em produção ele começa desligado (abre a nova versão); test_v2 testa os dois jeitos.
        db.session.add(AppSetting(key="v2.sistema_atual", value="ligado"))
        db.session.commit()
        db.session.remove()
        db.engine.dispose()


def _postgres(url: str):
    """Bancos deste processo no Postgres de TEST_DATABASE_URL: o pronto (…_modelo) e o do teste, copiado dele. O nome leva
    o processo do pytest -n (_gw0, _gw1…): dois processos no mesmo banco se atropelariam. O banco da URL só serve para
    dar os comandos, nunca é mexido."""
    import psycopg

    base, _, name = url.rpartition("/")
    name, query = (name.split("?", 1) + [""])[:2]
    name = f"{name}_{os.environ.get('PYTEST_XDIST_WORKER') or 'solo'}"
    query = f"?{query}" if query else ""

    def run(*commands: str) -> None:
        with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as conn:
            for command in commands:
                conn.execute(command)

    if "postgres" not in _ready:
        run(f'DROP DATABASE IF EXISTS "{name}_modelo" WITH (FORCE)', f'CREATE DATABASE "{name}_modelo"')
        _fill(f"{base}/{name}_modelo{query}")
        _ready["postgres"] = True
    run(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)', f'CREATE DATABASE "{name}" TEMPLATE "{name}_modelo"')
    return f"{base}/{name}{query}"


def _sqlite(tmp_path, tmp_path_factory) -> str:
    if "sqlite" not in _ready:
        _ready["sqlite"] = tmp_path_factory.mktemp("modelo") / "modelo.db"
        _fill(f"sqlite:///{_ready['sqlite']}")
    shutil.copyfile(_ready["sqlite"], tmp_path / "test.db")
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def app(tmp_path, tmp_path_factory):
    # TEST_DATABASE_URL=postgresql://... roda a suíte contra um Postgres (ex.: igual ao Neon)
    if "jinja" not in _ready:
        _ready["jinja"] = FileSystemBytecodeCache(str(tmp_path_factory.mktemp("jinja")))
    server = os.environ.get("TEST_DATABASE_URL")
    app = _new_app(_postgres(server) if server else _sqlite(tmp_path, tmp_path_factory))
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def login(app, username, password="senha123"):
    client = app.test_client()
    client.post("/login", data={"username": username, "password": password})
    return client


@pytest.fixture
def client(app):
    """Cliente logado como administrador."""
    return login(app, "admin")


@pytest.fixture
def user_client(app):
    """Cliente logado como usuário comum."""
    return login(app, "comum")


def xlsx(rows):
    """Gera um arquivo .xlsx em memória a partir de uma lista de linhas."""
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

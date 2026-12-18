import io
import os

import pytest
from openpyxl import Workbook

import app.models as models
from app import create_app
from app.models import AppSetting, User, db
from werkzeug.security import generate_password_hash

# Senha nos testes: hash rápido. O padrão (scrypt) é lento de propósito e tomava metade do tempo da suíte;
# a conferência (check_password_hash) lê o método gravado no próprio hash, então nada mais muda.
models.generate_password_hash = lambda password: generate_password_hash(password, method="pbkdf2:sha256:1")


def _postgres_for_worker(url: str) -> str:
    """Com pytest -n (xdist), cada processo usa um banco próprio no mesmo Postgres (prospeccao_test_gw0, _gw1…):
    os testes criam e apagam todas as tabelas, e dois processos no mesmo banco se atropelariam."""
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if not worker:
        return url
    base, _, name = url.rpartition("/")
    name, query = (name.split("?", 1) + [""])[:2]
    database = f"{name}_{worker}"
    if database not in _created:
        import psycopg

        admin_url = url.replace("postgresql+psycopg://", "postgresql://", 1)
        with psycopg.connect(admin_url, autocommit=True) as conn:
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,)).fetchone():
                conn.execute(f'CREATE DATABASE "{database}"')
        _created.add(database)
    return f"{base}/{database}" + (f"?{query}" if query else "")


_created: set = set()


@pytest.fixture
def app(tmp_path):
    # TEST_DATABASE_URL=postgresql://... roda a suíte contra um Postgres (ex.: igual ao Neon)
    database_url = os.environ.get("TEST_DATABASE_URL")
    database_url = _postgres_for_worker(database_url) if database_url else f"sqlite:///{tmp_path / 'test.db'}"
    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SQLALCHEMY_DATABASE_URI": database_url,
    })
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
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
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

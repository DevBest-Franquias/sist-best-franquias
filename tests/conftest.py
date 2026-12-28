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


_model: dict = {}  # endereço do banco modelo deste processo, já com as tabelas


def _fresh_postgres(url: str) -> str:
    """Um banco novo para cada teste, copiado de um modelo. As tabelas são criadas uma vez por processo (é o que mais
    demora); a cópia traz tudo como o create_app deixa, e um teste não enxerga nada do outro. Com pytest -n (xdist),
    cada processo tem o próprio modelo (prospeccao_test_gw0_modelo…)."""
    import psycopg

    base, _, name = url.rpartition("/")
    name, query = (name.split("?", 1) + [""])[:2]
    name += "_" + os.environ.get("PYTEST_XDIST_WORKER", "gw")
    tail = f"?{query}" if query else ""
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as conn:
        if url not in _model:
            for database in (name, f"{name}_modelo"):
                conn.execute(f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)')
            conn.execute(f'CREATE DATABASE "{name}_modelo"')
            model = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"{base}/{name}_modelo{tail}"})
            with model.app_context():
                db.session.remove()
                db.engine.dispose()
            _model[url] = True
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}" TEMPLATE "{name}_modelo" STRATEGY WAL_LOG')
    return f"{base}/{name}{tail}"


@pytest.fixture
def app(tmp_path):
    # TEST_DATABASE_URL=postgresql://... roda a suíte contra um Postgres (ex.: igual ao Neon)
    database_url = os.environ.get("TEST_DATABASE_URL")
    database_url = _fresh_postgres(database_url) if database_url else f"sqlite:///{tmp_path / 'test.db'}"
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
        db.engine.dispose()  # o banco do teste é trocado por uma cópia nova no próximo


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

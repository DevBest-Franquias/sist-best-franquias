import io
import os

import pytest
from openpyxl import Workbook

from app import create_app
from app.models import User, db


@pytest.fixture
def app(tmp_path):
    # TEST_DATABASE_URL=postgresql://... roda a suíte contra um Postgres (ex.: igual ao Neon)
    database_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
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

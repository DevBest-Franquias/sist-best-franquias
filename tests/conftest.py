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
        user = User(username="admin")
        user.set_password("senha123")
        db.session.add(user)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def client(app):
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "senha123"})
    return client


def xlsx(rows):
    """Gera um arquivo .xlsx em memória a partir de uma lista de linhas."""
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

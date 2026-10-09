import io

import pytest

from app import create_app, normalize_database_url
from app.models import Base, Contact, User, db

from .conftest import xlsx


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    url = "postgresql://u:p@h-pooler.neon.tech/db?sslmode=require&channel_binding=require"
    assert normalize_database_url(url) == "postgresql+psycopg://u:p@h-pooler.neon.tech/db?sslmode=require&channel_binding=require"
    assert normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_vercel_requires_secret_key_and_database(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app()


def test_vercel_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'v.db'}")
    app = create_app()
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["MAX_CONTENT_LENGTH"] == 4 * 1024 * 1024


def test_admin_user_created_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ADMIN_USER", "matheus")
    monkeypatch.setenv("ADMIN_PASSWORD", "segredo-forte")
    url = f"sqlite:///{tmp_path / 'a.db'}"
    app = create_app({"SQLALCHEMY_DATABASE_URI": url, "WTF_CSRF_ENABLED": False})
    create_app({"SQLALCHEMY_DATABASE_URI": url})  # nova instância não duplica
    with app.app_context():
        users = User.query.filter_by(username="matheus").all()
        assert len(users) == 1 and users[0].check_password("segredo-forte")
    response = app.test_client().post("/login", data={"username": "matheus", "password": "segredo-forte"})
    assert response.status_code == 302


def test_upload_too_large_shows_message(app):
    app.config["MAX_CONTENT_LENGTH"] = 1024
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "senha123"})
    response = client.post("/bases/nova", data={"name": "X", "file": (io.BytesIO(b"x" * 4096), "b.csv")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert "maior que o limite" in response.get_data(as_text=True)


def test_long_values_fit_database_columns(app, client):
    long_name = "Nome " + "muito " * 80
    client.post("/bases/nova", data={"name": "Longa", "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone", "E-mail"],
        [long_name, "11999990000", "a" * 260 + "@x.com"],
    ])), "b.xlsx")}, content_type="multipart/form-data")
    with app.app_context():
        contact = Contact.query.one()
        assert len(contact.full_name) == 255
        assert contact.email is None
        assert Base.query.count() == 1
    response = client.post("/bases/nova", data={"name": "B" * 201, "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Ana", "11999990001"]])), "b.xlsx")}, content_type="multipart/form-data")
    assert response.status_code == 400

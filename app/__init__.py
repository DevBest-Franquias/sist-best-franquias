import os
import secrets

import click
from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from .icons import icon
from .models import CHANNELS, User, db
from .normalize import format_phone

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Faça login para acessar o sistema."
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        secret_key = secrets.token_hex(32)
        app.logger.warning("SECRET_KEY não definida: usando chave temporária (sessões expiram ao reiniciar).")

    app.config.update(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL", "sqlite:///" + os.path.join(app.instance_path, "prospeccao.db")
        ),
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_UPLOAD_MB", "30")) * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        REMEMBER_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .auth import bp as auth_bp
    from .views import bp as main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    app.jinja_env.filters["phone"] = format_phone
    app.jinja_env.filters["br_date"] = lambda d: d.strftime("%d/%m/%Y") if d else "—"
    app.jinja_env.filters["br_datetime"] = lambda d: d.strftime("%d/%m/%Y %H:%M") if d else "—"
    app.jinja_env.filters["pct"] = lambda v: f"{v:.1f}".replace(".", ",") + "%"
    app.jinja_env.filters["num"] = lambda v: f"{v:,}".replace(",", ".")
    app.jinja_env.globals["CHANNELS"] = CHANNELS
    app.jinja_env.globals["CHANNEL_ICONS"] = {"ligacao": "phone", "whatsapp": "message-circle", "email": "mail"}
    app.jinja_env.globals["icon"] = icon

    with app.app_context():
        db.create_all()

    register_cli(app)
    return app


def register_cli(app: Flask) -> None:
    @app.cli.command("create-user")
    @click.argument("username")
    @click.password_option("--password", prompt="Senha")
    def create_user(username, password):
        """Cria um usuário de acesso ao sistema."""
        if User.query.filter_by(username=username).first():
            raise click.ClickException(f"Usuário '{username}' já existe.")
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Usuário '{username}' criado.")

    @app.cli.command("set-password")
    @click.argument("username")
    @click.password_option("--password", prompt="Nova senha")
    def set_password(username, password):
        """Altera a senha de um usuário existente."""
        user = User.query.filter_by(username=username).first()
        if not user:
            raise click.ClickException(f"Usuário '{username}' não encontrado.")
        user.set_password(password)
        db.session.commit()
        click.echo(f"Senha de '{username}' alterada.")

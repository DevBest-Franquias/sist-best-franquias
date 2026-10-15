import os
import secrets

import click
from flask import Flask, flash, redirect, request, url_for
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from .icons import icon
from .importers import MAX_DESCRIPTION_LENGTH
from .models import CHANNELS, User, db, find_user_by_email
from .normalize import format_datetime_br, format_phone, normalize_email, normalize_username
from .permissions import ADMIN_ONLY_MESSAGE

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Faça login para acessar o sistema."
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(session_id: str):
    user_id, _, fingerprint = session_id.partition(":")
    if not user_id.isdigit() or not fingerprint:
        return None
    user = db.session.get(User, int(user_id))
    # Sessão vale só para usuário ativo e com a mesma senha de quando entrou
    if user is None or not user.active or user.get_id() != session_id:
        return None
    return user


# Repositório: public/static é servido pela CDN na Vercel e pelo Flask no resto.
PUBLIC_STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "static")


def format_percent(value: float) -> str:
    """Percentual inteiro. Não mostra 0% nem 100% quando ainda não é exato."""
    if 0 < value < 1:
        return "<1%"
    if 99 < value < 100:
        return "99%"
    return f"{round(value)}%"


def normalize_database_url(url: str) -> str:
    """Usa o driver psycopg 3 para URLs de Postgres (Neon entrega 'postgres://...')."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True, static_folder=PUBLIC_STATIC, static_url_path="/static")
    on_vercel = os.environ.get("VERCEL") == "1"

    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        if on_vercel:
            raise RuntimeError("Defina a variável SECRET_KEY nas configurações do projeto na Vercel.")
        secret_key = secrets.token_hex(32)
        app.logger.warning("SECRET_KEY não definida: usando chave temporária (sessões expiram ao reiniciar).")

    database_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not database_url:
        if on_vercel:
            raise RuntimeError("Conecte o banco Neon ao projeto (variável DATABASE_URL) nas configurações da Vercel.")
        os.makedirs(app.instance_path, exist_ok=True)
        database_url = "sqlite:///" + os.path.join(app.instance_path, "prospeccao.db")

    secure_cookies = on_vercel or os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    # A Vercel recusa requisições acima de 4,5 MB; o limite padrão lá fica um pouco abaixo disso.
    upload_limit_mb = float(os.environ.get("MAX_UPLOAD_MB", "4" if on_vercel else "30"))

    app.config.update(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=database_url,
        MAX_CONTENT_LENGTH=int(upload_limit_mb * 1024 * 1024),
        UPLOAD_LIMIT_MB=upload_limit_mb,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookies,
        REMEMBER_COOKIE_SECURE=secure_cookies,
    )
    if config:
        app.config.update(config)

    app.config["SQLALCHEMY_DATABASE_URI"] = normalize_database_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
        # Ambiente serverless: poucas conexões, testadas antes do uso (o Neon
        # hiberna e a Vercel congela instâncias), e sem prepared statements,
        # que não funcionam bem através do pooler do Neon.
        app.config.setdefault("SQLALCHEMY_ENGINE_OPTIONS", {
            "pool_pre_ping": True,
            "pool_recycle": 300,
            "pool_size": 3,
            "max_overflow": 2,
            "connect_args": {"prepare_threshold": None, "connect_timeout": 15},
        })

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .auth import bp as auth_bp
    from .users import bp as users_bp
    from .views import bp as main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(users_bp)

    app.jinja_env.filters["phone"] = format_phone
    app.jinja_env.filters["br_date"] = lambda d: d.strftime("%d/%m/%Y") if d else "—"
    app.jinja_env.filters["br_datetime"] = format_datetime_br
    app.jinja_env.filters["pct"] = format_percent
    app.jinja_env.filters["num"] = lambda v: f"{v:,}".replace(",", ".")
    app.jinja_env.globals["CHANNELS"] = CHANNELS
    app.jinja_env.globals["CHANNEL_ICONS"] = {"ligacao": "phone", "whatsapp": "message-circle", "email": "mail"}
    app.jinja_env.globals["icon"] = icon
    app.jinja_env.globals["max_description"] = MAX_DESCRIPTION_LENGTH

    @app.errorhandler(413)
    def upload_too_large(_error):
        flash(f"Arquivo maior que o limite de {app.config['UPLOAD_LIMIT_MB']:g} MB. "
              "Divida a planilha em partes menores ou salve como .xlsx (que é compactado).", "error")
        return redirect(request.path if request.method == "POST" else url_for("main.dashboard"))

    @app.before_request
    def require_own_password():
        """Primeiro acesso: criar a própria senha e dizer como quer ser chamado antes de usar o sistema."""
        if (current_user.is_authenticated and current_user.needs_setup
                and request.endpoint not in ("auth.first_password", "auth.logout", "static")):
            return redirect(url_for("auth.first_password"))

    @app.errorhandler(403)
    def forbidden(_error):
        flash(ADMIN_ONLY_MESSAGE, "error")
        return redirect(url_for("main.dashboard"))

    @app.context_processor
    def upload_limit():
        return {"upload_limit_mb": app.config["UPLOAD_LIMIT_MB"]}

    with app.app_context():
        init_db()

    register_cli(app)
    return app


ADVISORY_LOCK_ID = 7_263_540_001  # identifica o lock de criação de tabelas no Postgres


def init_db() -> None:
    """Prepara o banco ao iniciar: cria tabelas e colunas que faltarem e garante um admin.

    Na Vercel várias instâncias podem iniciar ao mesmo tempo; no Postgres um
    advisory lock garante que só uma faz isso de cada vez.
    """
    with db.engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": ADVISORY_LOCK_ID})
        db.metadata.create_all(bind=conn)
        _add_missing_columns(conn)
        # Usuários antigos: o nome de login vira o nome de exibição
        conn.execute(
            User.__table__.update()
            .where(User.name.is_(None), ~User.username.contains("@"))
            .values(name=User.username)
        )

    raw_admin = (os.environ.get("ADMIN_USER") or "").strip()
    admin_email = normalize_email(raw_admin) if "@" in raw_admin else None
    username = admin_email[:80] if admin_email else normalize_username(raw_admin)
    password = os.environ.get("ADMIN_PASSWORD") or ""
    # Só cria o ADMIN_USER enquanto não houver nenhum administrador ativo. Depois
    # disso os usuários são geridos pela tela (inclusive trocar o login do admin
    # sem que o login antigo seja recriado aqui).
    has_admin = User.query.filter_by(is_admin=True, active=True).first() is not None
    if username and password and not has_admin and not User.query.filter_by(username=username).first():
        user = User(username=username, email=admin_email, name=None if admin_email else username, is_admin=True)
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:  # outra instância criou ao mesmo tempo
            db.session.rollback()

    _ensure_admin(username)


# Colunas adicionadas depois da primeira versão: (tabela, coluna, definição SQL)
NEW_COLUMNS = [
    ("user", "is_admin", "BOOLEAN NOT NULL DEFAULT false"),
    ("user", "active", "BOOLEAN NOT NULL DEFAULT true"),
    ("user", "last_login_at", "TIMESTAMP"),
    ("user", "must_change_password", "BOOLEAN NOT NULL DEFAULT false"),
    ("base", "description", "TEXT"),
    ("user", "email", "VARCHAR(255)"),
    ("user", "name", "VARCHAR(120)"),
]


def _add_missing_columns(conn) -> None:
    """Migração simples: o create_all cria tabelas novas, mas não colunas novas."""
    inspector = inspect(conn)
    quote = conn.dialect.identifier_preparer.quote
    for table, column, ddl in NEW_COLUMNS:
        existing = {c["name"] for c in inspector.get_columns(table)}
        if column not in existing:
            conn.execute(text(f"ALTER TABLE {quote(table)} ADD COLUMN {quote(column)} {ddl}"))


def _ensure_admin(preferred_username: str = "") -> None:
    """Se não houver nenhum admin ativo (ex.: banco da versão sem perfis), promove
    o ADMIN_USER ou, na falta dele, o usuário ativo mais antigo."""
    if User.query.filter_by(is_admin=True, active=True).first():
        return
    user = None
    if preferred_username:
        user = User.query.filter_by(username=preferred_username, active=True).first()
    user = user or User.query.filter_by(active=True).order_by(User.created_at, User.id).first()
    if user:
        user.is_admin = True
        db.session.commit()


def register_cli(app: Flask) -> None:
    @app.cli.command("create-user")
    @click.argument("email")
    @click.password_option("--password", prompt="Senha")
    @click.option("--admin", is_flag=True, help="Cria o usuário como administrador.")
    def create_user(email, password, admin):
        """Cria um usuário de acesso ao sistema (login por e-mail)."""
        email = normalize_email(email)
        if not email:
            raise click.ClickException("Informe um e-mail válido.")
        if find_user_by_email(email) or User.query.filter_by(username=email[:80]).first():
            raise click.ClickException(f"Já existe um usuário com o e-mail '{email}'.")
        user = User(username=email[:80], email=email, is_admin=admin)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"{user.role_label} '{email}' criado.")

    @app.cli.command("set-password")
    @click.argument("username")
    @click.password_option("--password", prompt="Nova senha")
    def set_password(username, password):
        """Altera a senha de um usuário existente (pelo e-mail ou nome antigo)."""
        user = find_user_by_email(username) or User.query.filter_by(username=username).first()
        if not user:
            raise click.ClickException(f"Usuário '{username}' não encontrado.")
        user.set_password(password)
        db.session.commit()
        click.echo(f"Senha de '{username}' alterada.")

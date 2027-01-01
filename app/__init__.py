import json
import os
import secrets
from datetime import datetime, timedelta

import click
from flask import Flask, flash, g, get_flashed_messages, redirect, request, session, url_for
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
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
    from . import ver_como

    return ver_como.swap(user)  # admin vendo o sistema como outra pessoa (2.0.0-alfa.126)


# Repositório: public/static é servido pela CDN na Vercel e pelo Flask no resto.
WEEKDAYS_BR = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
WEEKDAYS_LONG = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
PUBLIC_STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "static")


def format_duration(seconds) -> str:
    """Segundos -> "1h 05min", "3min 20s" ou "45s"."""
    seconds = int(seconds or 0)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}min"
    if minutes:
        return f"{minutes}min {secs:02d}s" if secs else f"{minutes}min"
    return f"{secs}s"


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

    if on_vercel or os.environ.get("BEHIND_PROXY") == "1":
        # A Vercel recebe em HTTPS e repassa: sem isso, links externos (como o do webhook) sairiam com http://
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .auth import bp as auth_bp
    from .calls import bp as calls_bp
    from .alerts_views import bp as alerts_bp
    from .fila_views import bp as fila_bp
    from .goals_views import bp as goals_bp
    from .pipeline_views import bp as pipeline_bp
    from .integrations import admin as integration_admin_bp
    from .integrations import bp as integrations_bp
    from .users import bp as users_bp
    from .views import bp as main_bp
    from .v2 import bp as v2_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(calls_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(fila_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(pipeline_bp)
    app.register_blueprint(integration_admin_bp)
    app.register_blueprint(integrations_bp)
    from .v2.cof_publico import bp as cof_publico_bp

    from .v2.com_publico import bp as com_publico_bp
    from .v2.confirmacao import bp as reuniao_publica_bp

    app.register_blueprint(com_publico_bp)  # anexo da nota por link (sem login; só depois de a gravação abrir)
    app.register_blueprint(reuniao_publica_bp)  # confirmação de presença na reunião, por link (sem login)
    app.register_blueprint(cof_publico_bp)  # páginas do candidato da COF (sem login; desligadas até a virada)
    app.register_blueprint(v2_bp)  # nova versão (revamp); o perfil de acesso decide o que cada pessoa vê
    from .v2 import shell as v2_shell

    # As mesmas telas do sistema atual também em /v2/... (moldura da nova versão), sem mudar nada nelas
    v2_shell.register(app, [main_bp, fila_bp, calls_bp, goals_bp, pipeline_bp, users_bp, integration_admin_bp,
                            alerts_bp])
    # sem login: a chave do link é a autorização. Com a proteção, o candidato não conseguia usar a página: ela não
    # manda o endereço de origem (Referrer-Policy, para o link pessoal não vazar) e, em HTTPS, a proteção o exige
    csrf.exempt(cof_publico_bp)
    csrf.exempt(reuniao_publica_bp)  # sem sessão: a chave do link é a autorização (confirmacao.py)
    csrf.exempt(com_publico_bp)  # API do franqueado: exige cabeçalho próprio (com_publico.py)
    csrf.exempt(integrations_bp)  # webhook e agendador: chamados por fora, sem formulário

    app.jinja_env.filters["phone"] = format_phone
    app.jinja_env.filters["br_date"] = lambda d: d.strftime("%d/%m/%Y") if d else "—"
    app.jinja_env.filters["br_datetime"] = format_datetime_br
    app.jinja_env.filters["duration"] = format_duration
    app.jinja_env.filters["br_datetime_local"] = lambda d: d.strftime("%d/%m/%Y %H:%M") if d else "—"
    app.jinja_env.filters["dia_sem"] = lambda d: f"{WEEKDAYS_BR[d.weekday()]} {d:%d/%m}" if d else "—"  # ter 29/12
    app.jinja_env.filters["semana"] = lambda d: WEEKDAYS_LONG[d.weekday()] if d else ""
    app.jinja_env.filters["sem"] = lambda d: WEEKDAYS_BR[d.weekday()] if d else ""
    app.jinja_env.filters["pct"] = format_percent
    app.jinja_env.filters["num"] = lambda v: f"{v:,}".replace(",", ".")
    app.jinja_env.filters["money"] = format_money
    # 1,5 · 3 · — (meta de reuniões por dia costuma ser fracionada)
    app.jinja_env.filters["dec"] = lambda v: "—" if v is None else (
        f"{round(v):,}".replace(",", ".") if abs(v - round(v)) < 0.05 else f"{v:.1f}".replace(".", ","))
    app.jinja_env.filters["times"] = lambda v: f"{v:.1f}x".replace(".", ",") if v is not None else "—"
    app.jinja_env.globals["CHANNELS"] = CHANNELS
    app.jinja_env.globals["CHANNEL_ICONS"] = {"ligacao": "phone", "whatsapp": "message-circle", "email": "mail",
                                                  "linkedin": "linkedin"}
    app.jinja_env.globals["icon"] = icon
    from .permissions import sdr_owner_id
    app.jinja_env.globals["sdr_owner_id"] = sdr_owner_id
    from .pipedrive import clean_reason
    app.jinja_env.filters["clean_reason"] = clean_reason
    app.jinja_env.globals["max_description"] = MAX_DESCRIPTION_LENGTH
    from . import version as app_version
    app.jinja_env.globals["version_info"] = {"legacy": app_version.LEGACY, "next": app_version.NEXT,
                                             "build": app_version.build}

    @app.route("/versao.json")
    def published_version():
        """Versão e commit no ar, sem login: o deploy (e a sessão do Claude, que não lê o Actions) confere por aqui
        se o último commit já foi publicado. Não mostra nada além do número e do commit."""
        return {"versao": app_version.LEGACY, "nova_versao": app_version.NEXT, "commit": app_version.build()}

    @app.errorhandler(413)
    def upload_too_large(_error):
        flash(f"Arquivo maior que o limite de {app.config['UPLOAD_LIMIT_MB']:g} MB. "
              "Divida a planilha em partes menores ou salve como .xlsx (que é compactado).", "error")
        return redirect(request.path if request.method == "POST" else url_for("main.dashboard"))

    from . import ver_como
    app.before_request_funcs.setdefault(None, []).insert(0, ver_como.gate)  # antes das outras regras de acesso
    app.jinja_env.globals["ver_como_ativo"] = ver_como.active
    app.jinja_env.globals["ver_como_pessoa"] = ver_como.seen
    app.jinja_env.globals["ver_como_age"] = ver_como.can_act
    app.jinja_env.globals["ver_como_pode"] = lambda person: ver_como.allowed(current_user, person)

    @app.before_request
    def require_own_password():
        """Primeiro acesso: criar a própria senha e dizer como quer ser chamado antes de usar o sistema."""
        if (not current_user.is_authenticated and request.endpoint == "auth.login"
                and request.method == "GET" and not User.query.first()):
            return redirect(url_for("auth.setup"))
        if (current_user.is_authenticated and current_user.needs_setup and not ver_como.active()
                and request.endpoint not in ("auth.first_password", "auth.logout", "static")):
            return redirect(url_for("auth.first_password"))

    @app.before_request
    def limit_sdr_access():
        """SDR só abre Metas e Ligações (com os próprios números). Na nova versão quem decide é o perfil de acesso
        (v2/secoes.py), que para o SDR é o mesmo: metas e ligações."""
        from .permissions import SDR_BLUEPRINTS, sdr_owner_id

        if g.get("v2_shell") or request.blueprint in ("cof_publico", "com_publico", "reuniao_publica"):  # páginas sem login: regras próprias
            return None
        if request.endpoint and request.blueprint not in SDR_BLUEPRINTS and request.endpoint != "static" \
                and sdr_owner_id() is not None:
            return redirect(url_for("goals.index"))

    @app.errorhandler(403)
    def forbidden(_error):
        from .permissions import sdr_owner_id

        flash(ADMIN_ONLY_MESSAGE, "error")
        return redirect(url_for("goals.index" if sdr_owner_id() is not None else "main.dashboard"))

    @app.after_request
    def modal_form_answer(response):
        """Formulário enviado de dentro de uma janela (v2.js, 2.0.0-alfa.89): se algo foi recusado, a mensagem volta
        para a própria janela, que continua aberta com o que a pessoa preencheu; se deu certo, volta o endereço da
        próxima tela, e os avisos ficam guardados para ela."""
        if request.method != "POST" or request.headers.get("X-Modal-Form") != "1":
            return response
        messages = get_flashed_messages(with_categories=True)
        errors = [text for category, text in messages if category == "error"]
        if errors and not any(category == "success" for category, _text in messages):
            answer = {"errors": errors}
        elif 300 <= response.status_code < 400:
            session["_flashes"] = messages
            answer = {"location": response.headers.get("Location")}
        elif response.is_json:  # a rota já respondeu para a janela; os avisos ficam para a próxima tela
            if messages:
                session["_flashes"] = messages
            return response
        else:
            return response
        response.set_data(json.dumps(answer))
        response.status_code, response.mimetype = 200, "application/json"
        response.headers.pop("Location", None)
        return response

    @app.context_processor
    def upload_limit():
        from .alerts import unseen_count

        def alert_count():
            return unseen_count(current_user.id) if current_user.is_authenticated else 0

        return {"upload_limit_mb": app.config["UPLOAD_LIMIT_MB"], "pipedrive_status": pipedrive_status,
                "alert_count": alert_count}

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
    version = schema_version()
    if _saved_schema_version() != version:
        with db.engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": ADVISORY_LOCK_ID})
            db.metadata.create_all(bind=conn)
            _add_missing_columns(conn)
            from .v2.migrations import run_migrations
            run_migrations(conn)  # migrações numeradas da nova versão (tabelas v2_)
            for name, table, column in EXTRA_INDEXES:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({column})"))
            # Usuários antigos: o nome de login vira o nome de exibição
            conn.execute(
                User.__table__.update()
                .where(User.name.is_(None), ~User.username.contains("@"))
                .values(name=User.username)
            )
            conn.execute(text("DELETE FROM app_setting WHERE key = :k"), {"k": SCHEMA_KEY})
            conn.execute(text("INSERT INTO app_setting (key, value) VALUES (:k, :v)"), {"k": SCHEMA_KEY, "v": version})

    # Conserto de dados que roda uma vez só (marcado em app_setting)
    try:
        from .pipedrive import repair_flattened_histories
        repair_flattened_histories()
    except Exception:  # nunca impedir o sistema de subir por causa de um conserto
        db.session.rollback()

    # Administrador é um cargo de usuários reais: não existe conta "admin" própria.
    # Banco vazio -> a tela de entrada vira a configuração inicial (auth.setup).
    _ensure_admin()


def _ago(delta) -> str:
    minutes = int(delta.total_seconds() // 60)
    if minutes < 1:
        return "agora há pouco"
    if minutes < 60:
        return f"há {minutes} min"
    hours = minutes // 60
    if hours < 48:
        return f"há {hours} h"
    return f"há {hours // 24} dias"


def pipedrive_status() -> dict | None:
    """Quando chegou a última mensagem do Pipedrive (para as telas que dependem do espelho).
    None quando a integração nunca recebeu nada nem tem segredo configurado."""
    from .models import AppSetting, PipedriveEvent, utcnow

    last = db.session.query(db.func.max(PipedriveEvent.received_at)).scalar()
    if last is None and not os.environ.get("PIPEDRIVE_WEBHOOK_SECRET", "").strip():
        return None
    now = utcnow()
    checked = AppSetting.get("pipedrive.ultima_conferencia")
    checked_at = None
    if checked:
        try:
            checked_at = datetime.fromisoformat(checked)
        except ValueError:
            checked_at = None
    stale = last is None or now - last > timedelta(hours=STALE_HOURS)
    return {"last": last, "ago": _ago(now - last) if last else None, "stale": stale,
            "checked": checked_at, "checked_ago": _ago(now - checked_at) if checked_at else None}


STALE_HOURS = 4  # sem mensagem há mais tempo que isso (em horário de trabalho) merece atenção


def format_money(value, currency: str | None = "BRL") -> str:
    """12345.6 -> 'R$ 12.346' (sem centavos: é painel, não nota fiscal)."""
    if value is None:
        return "—"
    symbol = {"BRL": "R$", "USD": "US$", "EUR": "€"}.get((currency or "BRL").upper(), currency)
    return f"{symbol} {round(value):,}".replace(",", ".")


# Colunas adicionadas depois da primeira versão: (tabela, coluna, definição SQL)
NEW_COLUMNS = [
    ("user", "is_admin", "BOOLEAN NOT NULL DEFAULT false"),
    ("user", "active", "BOOLEAN NOT NULL DEFAULT true"),
    ("user", "last_login_at", "TIMESTAMP"),
    ("user", "must_change_password", "BOOLEAN NOT NULL DEFAULT false"),
    ("base", "description", "TEXT"),
    ("user", "email", "VARCHAR(255)"),
    ("user", "name", "VARCHAR(120)"),
    ("activity", "pd_activity_id", "INTEGER"),
    ("pipedrive_deal", "value", "FLOAT"),
    ("pipedrive_deal", "currency", "VARCHAR(8)"),
    ("pipedrive_deal", "history_at", "TIMESTAMP"),
    ("base", "is_focus", "BOOLEAN NOT NULL DEFAULT false"),
    ("base", "focus_note", "VARCHAR(200)"),
    ("base", "focus_by_id", "INTEGER"),
    ("base", "focus_at", "TIMESTAMP"),
    ("base", "priority", "VARCHAR(1) NOT NULL DEFAULT 'B'"),
    ("base", "channels", "VARCHAR(80)"),
    ("user", "pd_user_id", "INTEGER"),
    ("pipedrive_activity", "duration_raw", "VARCHAR(40)"),
    ("pipedrive_activity", "touch_number", "INTEGER"),
    ("pipedrive_activity", "note_excerpt", "VARCHAR(255)"),
    ("pipedrive_user", "role", "VARCHAR(12)"),
    ("call_title_rule", "exact", "BOOLEAN NOT NULL DEFAULT false"),
    ("pipedrive_activity", "redial", "BOOLEAN NOT NULL DEFAULT false"),
    ("deal_stage_change", "moved_by", "INTEGER"),
    ("pipedrive_deal", "origin", "VARCHAR(40)"),
    ("user", "is_superadmin", "BOOLEAN NOT NULL DEFAULT false"),
    ("v2_lead", "touch_count", "INTEGER NOT NULL DEFAULT 0"),
    ("v2_lead", "last_contact_on", "DATE"),
    ("v2_lead", "pd_deal_id", "INTEGER"),
    ("v2_cof_envio", "mandado_em", "TIMESTAMP"),
    ("v2_cof_envio", "cancelada_em", "TIMESTAMP"),
    ("v2_cof_envio", "substituida_por", "VARCHAR(36)"),
    ("v2_cof_resposta", "tempos", "TEXT"),
    ("v2_kpi", "note", "VARCHAR(300) NOT NULL DEFAULT ''"),
    ("v2_kpi", "tracked", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("v2_lead", "pd_status", "VARCHAR(20)"),
    ("v2_lead", "pd_mark", "VARCHAR(40)"),
    ("v2_lead", "pd_stage", "VARCHAR(160)"),
    ("v2_lead", "pd_synced_at", "TIMESTAMP"),
    ("v2_lead", "lead_base_id", "INTEGER"),
    ("v2_lead", "data", "TEXT"),
    ("v2_lead", "impl_id", "INTEGER"),
    ("v2_activity", "wait_from", "TIMESTAMP"),
    ("v2_activity", "replied_at", "TIMESTAMP"),
    ("v2_activity", "no_wa_at", "TIMESTAMP"),  # telefone sem WhatsApp (2.0.0-alfa.166)
    ("v2_activity", "manual", "BOOLEAN NOT NULL DEFAULT false"),  # agendada à mão (2.0.0-alfa.258)
    ("v2_activity", "free_text", "BOOLEAN NOT NULL DEFAULT false"),  # WhatsApp sem mensagem pronta (2.0.0-alfa.258)
    ("v2_activity", "saved_json", "TEXT"),  # o que foi salvo ao concluir (2.0.0-alfa.260)
    ("v2_activity", "cadence_task_id", "INTEGER"),
    ("v2_notice", "kind", "VARCHAR(40) NOT NULL DEFAULT ''"),
    ("v2_cadence_task", "business_days", "BOOLEAN NOT NULL DEFAULT false"),  # atividade cadastrada que a criou (2.0.0-alfa.268)
    ("v2_activity", "cadence_stage", "VARCHAR(40)"),
    ("v2_lead", "onb_stage", "VARCHAR(20)"),
    ("v2_lead", "onb_stage_at", "TIMESTAMP"),
    ("v2_lead", "onb_lost_reason", "VARCHAR(80)"),
    ("v2_lead", "consultor_id", "INTEGER"),
    ("v2_lead_base", "legacy_base_id", "INTEGER"),
    # 2.0.0-alfa.51: várias funções por pessoa e as sessões liberadas (editor ou visualizador) de cada uma
    ("v2_user_access", "functions", "TEXT"),
    ("v2_user_access", "pages", "TEXT"),
    ("v2_lead_event", "onb_step_id", "INTEGER"),  # anotação feita numa etapa da implantação
    ("v2_onb_plan", "workdays", "BOOLEAN NOT NULL DEFAULT false"),  # prazos em dias úteis
    ("v2_onb_step", "checklist", "TEXT"),
    ("v2_lead_event", "activity_id", "INTEGER"),  # atividade em que a qualificação ou o agendamento foi feito
    ("v2_meeting", "place", "VARCHAR(500)"),  # local da reunião presencial
    ("v2_meeting", "confirm_token", "VARCHAR(40)"),  # link de confirmação de presença (2.0.0-alfa.93)
    ("v2_meeting", "confirmed_at", "TIMESTAMP"),
    ("v2_meeting", "record_link", "VARCHAR(500)"),  # gravação da reunião online (2.0.0-alfa.95)
    ("v2_meeting", "record_seconds", "INTEGER"),  # duração lida da gravação (2.0.0-alfa.101)
    ("v2_meeting", "no_record", "BOOLEAN"),  # o closer não gravou a reunião (2.0.0-alfa.104)
    ("v2_meeting", "granola_link", "VARCHAR(500)"),  # anotações da reunião presencial e o resumo lido delas
    ("v2_meeting", "summary", "TEXT"),
    ("v2_meeting", "summary_at", "TIMESTAMP"),
    ("v2_template", "variations_json", "TEXT"),  # variações da mensagem de WhatsApp (2.0.0-alfa.164)
    ("v2_lead", "entrada", "VARCHAR(20)"),  # card criado direto em COF enviada (2.0.0-alfa.77)
    ("v2_lead", "cadence_id", "INTEGER"),  # cadência escolhida ao criar o card a partir da base (2.0.0-alfa.129)
    ("v2_com_splitc_planilhas", "janela", "INTEGER"),
]


SCHEMA_KEY = "schema.versao"
# Índices que ajudam as consultas mais usadas (criados também em bancos que já existiam)
EXTRA_INDEXES = [
    ("ix_v2_lead_lead_base_id", "v2_lead", "lead_base_id"),
    ("ix_v2_lead_impl_id", "v2_lead", "impl_id"),
    ("ix_v2_lead_onb_stage", "v2_lead", "onb_stage"),
    ("ix_v2_lead_consultor_id", "v2_lead", "consultor_id"),
    ("ix_v2_lead_event_activity_id", "v2_lead_event", "activity_id"),
    ("ix_v2_meeting_confirm_token", "v2_meeting", "confirm_token"),
    ("ix_activity_contact_date", "activity", "contact_date"),
    ("ix_deal_stage_change_to_stage", "deal_stage_change", "to_stage_id"),
    ("ix_pipedrive_activity_occurred", "pipedrive_activity", "occurred_at"),
    ("ix_pipedrive_activity_person", "pipedrive_activity", "person_id"),
    ("ix_pipedrive_deal_person", "pipedrive_deal", "person_id"),
]


def schema_version() -> str:
    """Muda sempre que o código ganha tabela, coluna ou índice novo."""
    import hashlib

    parts = sorted(f"{t.name}:{','.join(sorted(c.name for c in t.columns))}" for t in db.metadata.sorted_tables)
    from .v2.migrations import migration_ids

    parts += [repr(NEW_COLUMNS), repr(EXTRA_INDEXES), repr(migration_ids())]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _saved_schema_version() -> str | None:
    """Versão do esquema já aplicada; se bater, a inicialização pula a checagem do banco inteiro."""
    try:
        with db.engine.connect() as conn:
            return conn.execute(text("SELECT value FROM app_setting WHERE key = :k"), {"k": SCHEMA_KEY}).scalar()
    except Exception:  # banco novo (sem a tabela ainda)
        return None


def _add_missing_columns(conn) -> None:
    """Migração simples: o create_all cria tabelas novas, mas não colunas novas."""
    inspector = inspect(conn)
    quote = conn.dialect.identifier_preparer.quote
    columns: dict[str, set] = {}
    for table, column, ddl in NEW_COLUMNS:
        if table not in columns:  # uma leitura por tabela, não por coluna
            columns[table] = {c["name"] for c in inspector.get_columns(table)}
        existing = columns[table]
        if column not in existing:
            conn.execute(text(f"ALTER TABLE {quote(table)} ADD COLUMN {quote(column)} {ddl}"))


def _ensure_admin() -> None:
    """Se não houver nenhum admin ativo (ex.: banco da versão sem perfis), dá o cargo
    ao usuário ativo mais antigo."""
    if User.query.filter_by(is_admin=True, active=True).first():
        return
    user = User.query.filter_by(active=True).order_by(User.created_at, User.id).first()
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

    @app.cli.command("set-master")
    @click.argument("login")
    @click.option("--remove", is_flag=True, help="Tira o nível admin master.")
    def set_master(login, remove):
        """Dá (ou tira, com --remove) o nível admin master (o mais alto da nova versão). Aceita e-mail ou usuário."""
        user = find_user_by_email(normalize_email(login) or login) or User.query.filter_by(username=login).first()
        if not user:
            raise click.ClickException(f"Usuário '{login}' não encontrado.")
        user.is_superadmin = not remove
        if not remove:
            user.is_admin = True  # admin master também é administrador do sistema atual
        db.session.commit()
        click.echo(f"'{user.display_name}' {'não é mais' if remove else 'agora é'} admin master.")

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

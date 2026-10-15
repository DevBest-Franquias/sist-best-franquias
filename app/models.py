from datetime import datetime, timedelta, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

CHANNELS = {
    "ligacao": "Ligação",
    "whatsapp": "WhatsApp",
    "email": "E-mail",
}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Prazo para um usuário comum desfazer o próprio envio de atividade
UNDO_WINDOW = timedelta(hours=24)
MIN_PASSWORD_LENGTH = 8


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    # Identificador interno (legado). Usuários novos recebem o próprio e-mail aqui.
    username = db.Column(db.String(80), unique=True, nullable=False)
    # Login (minúsculo). Opcional só para usuários antigos ainda não migrados.
    email = db.Column(db.String(255), index=True)
    # Como a pessoa quer ser chamada no sistema (definido por ela no primeiro acesso)
    name = db.Column(db.String(120))
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Usuários são desativados em vez de excluídos, para manter o histórico de quem enviou o quê
    active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime)
    # Senha definida por um admin (cadastro ou redefinição): a pessoa cria a
    # própria senha no próximo acesso
    must_change_password = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    @property
    def is_active(self) -> bool:
        return self.active

    @property
    def display_name(self) -> str:
        """Como o usuário aparece nas telas: o nome escolhido, ou o e-mail enquanto não tiver nome."""
        return self.name or self.email or self.username

    @property
    def needs_setup(self) -> bool:
        """Precisa passar pelo primeiro acesso: criar a senha e/ou dizer como quer ser chamado."""
        return self.must_change_password or not self.name

    @property
    def role_label(self) -> str:
        return "Administrador" if self.is_admin else "Usuário"

    def get_id(self) -> str:
        # Inclui um pedaço do hash da senha: trocar a senha encerra as sessões abertas
        return f"{self.id}:{self.password_hash[-12:]}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


def find_user_by_email(email: str | None, exclude_id: int | None = None):
    """Busca usuário pelo e-mail, sem diferenciar maiúsculas."""
    if not email:
        return None
    query = User.query.filter(db.func.lower(User.email) == email.lower())
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return query.first()


class Base(db.Model):
    """Uma base de contatos importada de planilha."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    description = db.Column(db.Text)  # anotações livres sobre a base (opcional)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    created_by = db.relationship("User")


class BaseFile(db.Model):
    """Planilha original de cada importação de contatos, para consulta e download."""

    id = db.Column(db.Integer, primary_key=True)
    base_id = db.Column(db.Integer, db.ForeignKey("base.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    # O arquivo fica no próprio banco: a Vercel não tem disco permanente.
    # deferred: listar os arquivos não carrega o conteúdo.
    content = db.deferred(db.Column(db.LargeBinary, nullable=False))
    size = db.Column(db.Integer, nullable=False)
    total_rows = db.Column(db.Integer, nullable=False, default=0)
    imported = db.Column(db.Integer, nullable=False, default=0)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    uploaded_by = db.relationship("User")


class Contact(db.Model):
    """Contato de uma base. O telefone é único dentro da base (deduplicação),
    mas o mesmo telefone pode existir em bases diferentes."""

    id = db.Column(db.Integer, primary_key=True)
    base_id = db.Column(db.Integer, db.ForeignKey("base.id"), nullable=False, index=True)
    full_name = db.Column(db.String(255), nullable=False)
    first_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(11), nullable=False, index=True)  # DDD + número, só dígitos
    email = db.Column(db.String(255), index=True)  # minúsculo, opcional
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint("base_id", "phone", name="uq_contact_base_phone"),)


class ActivityUpload(db.Model):
    """Cada planilha de atividades enviada pelo botão "Subir Atividade"."""

    id = db.Column(db.Integer, primary_key=True)
    channel = db.Column(db.String(20), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    file_hash = db.Column(db.String(64), nullable=False, index=True)
    total_rows = db.Column(db.Integer, nullable=False, default=0)
    valid_rows = db.Column(db.Integer, nullable=False, default=0)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    uploaded_by = db.relationship("User")

    @property
    def channel_label(self) -> str:
        return CHANNELS.get(self.channel, self.channel)

    def can_be_undone_by(self, user) -> bool:
        """Admin desfaz qualquer envio; usuário comum, só o próprio e dentro do prazo."""
        if user.is_admin:
            return True
        return self.uploaded_by_id == user.id and utcnow() - self.uploaded_at <= UNDO_WINDOW


class Activity(db.Model):
    """Um contato realizado (uma linha da planilha de atividades).

    A atividade é ligada às bases pelo telefone (ou pelo e-mail, quando a linha
    não tem telefone válido). Assim, se o telefone está em várias bases, ela
    conta para todas elas.
    """

    id = db.Column(db.Integer, primary_key=True)
    upload_id = db.Column(db.Integer, db.ForeignKey("activity_upload.id"), nullable=False, index=True)
    channel = db.Column(db.String(20), nullable=False, index=True)
    phone = db.Column(db.String(11), index=True)
    email = db.Column(db.String(255), index=True)
    contact_date = db.Column(db.Date, nullable=False)

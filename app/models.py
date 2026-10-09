from datetime import datetime, timezone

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


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Base(db.Model):
    """Uma base de contatos importada de planilha."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    created_by = db.relationship("User")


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

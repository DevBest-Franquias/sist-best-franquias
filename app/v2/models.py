"""Tabelas da nova versão (v2). Todas começam com "v2_": nenhuma tabela do sistema atual é alterada."""

import json

from ..models import db, utcnow


class V2Document(db.Model):
    """Documento JSON compartilhado de uma página da nova versão (ex.: as metas do simulador de funil).

    Guarda o que as páginas trazidas de outros lugares (protótipos, artefatos) salvavam por conta própria,
    agora no banco do sistema e com quem alterou por último.
    """

    __tablename__ = "v2_document"
    __table_args__ = (db.UniqueConstraint("space", "collection", "doc_id", name="uq_v2_document"),)

    id = db.Column(db.Integer, primary_key=True)
    space = db.Column(db.String(40), nullable=False, index=True)  # página dona dos dados (ex.: "simulador")
    collection = db.Column(db.String(60), nullable=False)
    doc_id = db.Column(db.String(80), nullable=False)
    data = db.Column(db.Text, nullable=False, default="{}")
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    updated_by = db.Column(db.Integer)  # User.id

    def as_dict(self) -> dict:
        try:
            value = json.loads(self.data or "{}")
        except ValueError:
            value = {}
        return value if isinstance(value, dict) else {}


class V2SchemaMigration(db.Model):
    """Migrações numeradas já aplicadas no banco (versionamento do esquema da nova versão)."""

    __tablename__ = "v2_schema_migration"

    version = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    applied_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class V2UserAccess(db.Model):
    """Perfil de acesso de cada pessoa na nova versão (V0): um perfil pronto ou seções marcadas uma a uma.
    Admin e admin master não precisam de linha aqui (veem tudo, pelo cadastro do usuário)."""

    __tablename__ = "v2_user_access"

    user_id = db.Column(db.Integer, primary_key=True)  # User.id
    profile = db.Column(db.String(20), nullable=False)  # chave de secoes.PROFILES
    sections = db.Column(db.Text, nullable=False, default="[]")  # JSON, só no perfil personalizado
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    updated_by = db.Column(db.Integer)

    @property
    def section_list(self) -> list:
        try:
            value = json.loads(self.sections or "[]")
        except ValueError:
            value = []
        return [s for s in value if isinstance(s, str)] if isinstance(value, list) else []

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


# ------------------------------------------------------------------ CRM próprio (2.0.0-alfa.6)
# Datas e horas do CRM ficam no horário de Brasília (o que o time vê e digita), sem fuso.

class V2Lead(db.Model):
    """Potencial franqueado no CRM próprio. Vem de uma base do sistema (contato) ou é criado à mão.
    Está sempre numa etapa do funil de prospecção (SDR); entra no funil de vendas (closer) quando a reunião é
    agendada. O contato de origem, na tabela do sistema atual, só é lido."""

    __tablename__ = "v2_lead"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(11), index=True)
    email = db.Column(db.String(255))
    category = db.Column(db.String(12), nullable=False, default="outbound")  # inbound | outbound
    origin = db.Column(db.String(120))  # "Base Varejo", "Indicação", "Manual"…
    base_id = db.Column(db.Integer, index=True)  # Base.id de onde veio (sem chave estrangeira: só leitura)
    contact_id = db.Column(db.Integer, unique=True)  # Contact.id: o mesmo contato não entra duas vezes
    sdr_id = db.Column(db.Integer, index=True)  # User.id
    closer_id = db.Column(db.Integer, index=True)  # User.id
    sdr_stage = db.Column(db.String(20), nullable=False, default="novo", index=True)
    sdr_stage_at = db.Column(db.DateTime, nullable=False)
    sales_stage = db.Column(db.String(20), index=True)  # vazio = fora do funil de vendas
    sales_stage_at = db.Column(db.DateTime)
    lost_reason = db.Column(db.String(80))  # perda no funil de prospecção
    sales_lost_reason = db.Column(db.String(80))  # perda no funil de vendas
    created_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime, nullable=False)
    # Alimentado pelas bases e pelo Pipedrive de 2.0.0-alfa.7 a alfa.13 (carga desligada na alfa.14): só leitura
    touch_count = db.Column(db.Integer, nullable=False, default=0)  # atividades (planilhas e Pipedrive)
    last_contact_on = db.Column(db.Date)  # dia do último contato registrado
    pd_deal_id = db.Column(db.Integer)  # negócio do Pipedrive que define pd_status
    pd_status = db.Column(db.String(20))  # aberto | reuniao | ganho | perdido (vazio = sem negócio)
    pd_mark = db.Column(db.String(40))
    pd_synced_at = db.Column(db.DateTime)  # último "Sincronizar agora" da ficha (horário de Brasília), alfa.10
    pd_stage = db.Column(db.String(160))  # onde está no Pipedrive ("Pré-vendas · Conectados"), desde a 2.0.0-alfa.9  # último movimento automático já aplicado (não repete nem desfaz o do time)
    # Base de leads da 2.0 (v2_lead_base) de onde o lead veio, desde a 2.0.0-alfa.14. base_id é a base do sistema
    # atual (das cargas antigas, que pararam na 2.0.0-alfa.14).
    lead_base_id = db.Column(db.Integer, index=True)


class V2LeadEvent(db.Model):
    """Registro do lead (nada é sobrescrito): criação, cada mudança de etapa nos dois funis, reuniões, resultados,
    troca de responsável e anotações. user_id vazio = feito pelo sistema."""

    __tablename__ = "v2_lead_event"

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("v2_lead.id"), nullable=False, index=True)
    at = db.Column(db.DateTime, nullable=False, index=True)
    user_id = db.Column(db.Integer)
    kind = db.Column(db.String(20), nullable=False)  # criado | etapa | reuniao | resultado | responsavel | nota
    funnel = db.Column(db.String(10))  # sdr | vendas
    from_stage = db.Column(db.String(20))
    to_stage = db.Column(db.String(20))
    text = db.Column(db.Text)


class V2Meeting(db.Model):
    """Cada agendamento fica registrado separado (reagendar cria outro): é daqui que saem agendadas, realizadas
    e no-show."""

    __tablename__ = "v2_meeting"

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("v2_lead.id"), nullable=False, index=True)
    sdr_id = db.Column(db.Integer, index=True)
    closer_id = db.Column(db.Integer, nullable=False, index=True)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    mode = db.Column(db.String(12), nullable=False, default="online")  # online | presencial
    link = db.Column(db.String(500))
    rescheduled = db.Column(db.Boolean, nullable=False, default=False)  # o lead já tinha tido reunião antes
    status = db.Column(db.String(20), nullable=False, default="agendada", index=True)
    note = db.Column(db.Text)  # observação de quem registrou o resultado
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    created_by = db.Column(db.Integer)
    result_at = db.Column(db.DateTime)
    result_by = db.Column(db.Integer)


# ------------------------------------------------------------------ Bases de leads (2.0.0-alfa.14)

class V2LeadBase(db.Model):
    """Base de leads da 2.0: uma planilha importada (ou várias) que vira leads do CRM. Mesmas funções das bases do
    sistema atual (nome, descrição, prioridade, canais, foco do gestor, planilhas originais), mas os contatos
    entram direto como leads (v2_lead.lead_base_id). Não tem relação com as bases do sistema atual."""

    __tablename__ = "v2_lead_base"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    description = db.Column(db.Text)
    origin = db.Column(db.String(120))  # origem dos leads da base (vazio = o nome da base)
    category = db.Column(db.String(12), nullable=False, default="outbound")  # inbound | outbound
    priority = db.Column(db.String(1), nullable=False, default="B")  # A | B | C
    channels = db.Column(db.String(80))  # "ligacao,whatsapp,email"; vazio = padrão
    is_focus = db.Column(db.Boolean, nullable=False, default=False)
    focus_note = db.Column(db.String(200))
    focus_by = db.Column(db.Integer)
    focus_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(db.Integer)

    @property
    def channel_list(self) -> list[str]:
        from ..models import CHANNELS, DEFAULT_BASE_CHANNELS

        chosen = [c for c in (self.channels or "").split(",") if c in CHANNELS]
        return [c for c in CHANNELS if c in chosen] if chosen else list(DEFAULT_BASE_CHANNELS)

    def set_channels(self, values) -> None:
        from ..models import CHANNELS, DEFAULT_BASE_CHANNELS

        chosen = [c for c in CHANNELS if c in set(values or [])]
        self.channels = ",".join(chosen or DEFAULT_BASE_CHANNELS)

    @property
    def lead_origin(self) -> str:
        return self.origin or self.name


class V2LeadBaseFile(db.Model):
    """Planilha original de cada importação numa base de leads (fica no banco: a Vercel não tem disco)."""

    __tablename__ = "v2_lead_base_file"

    id = db.Column(db.Integer, primary_key=True)
    base_id = db.Column(db.Integer, db.ForeignKey("v2_lead_base.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    content = db.deferred(db.Column(db.LargeBinary, nullable=False))
    size = db.Column(db.Integer, nullable=False)
    total_rows = db.Column(db.Integer, nullable=False, default=0)
    imported = db.Column(db.Integer, nullable=False, default=0)
    uploaded_at = db.Column(db.DateTime, nullable=False)
    uploaded_by = db.Column(db.Integer)

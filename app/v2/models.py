"""Tabelas da nova versão (v2). Todas começam com "v2_": nenhuma tabela do sistema atual é alterada."""

import json
from datetime import datetime, timedelta

from ..models import db, utcnow


class V2Document(db.Model):
    """Documento JSON compartilhado de uma página da nova versão (ex.: as metas do simulador de produtividade).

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
    # 2.0.0-alfa.51: todas as funções da pessoa (JSON; profile é a primeira) e as sessões liberadas uma a uma
    # (JSON {chave da sessão: "editar" | "ver"}; vazio: as sessões padrão das funções)
    functions = db.Column(db.Text)
    pages = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    updated_by = db.Column(db.Integer)

    @property
    def section_list(self) -> list:
        try:
            value = json.loads(self.sections or "[]")
        except ValueError:
            value = []
        return [s for s in value if isinstance(s, str)] if isinstance(value, list) else []

    @property
    def function_list(self) -> list:
        try:
            value = json.loads(self.functions or "[]")
        except ValueError:
            value = []
        return [s for s in value if isinstance(s, str)] if isinstance(value, list) else []

    @property
    def page_levels(self) -> dict:
        try:
            value = json.loads(self.pages or "{}")
        except ValueError:
            value = {}
        if not isinstance(value, dict):
            return {}
        return {k: ("ver" if v == "ver" else "editar") for k, v in value.items() if isinstance(k, str)}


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
    # Campos da ficha que não têm coluna própria (qualificação do SDR, gravação da ligação…), em JSON. 2.0.0-alfa.15
    data = db.Column(db.Text)
    # Onboarding (2.0.0-alfa.22): o closer escolhe o implantador no ganho do contrato; o implantador escolhe o
    # consultor estratégico (Ongoing) quando conclui o onboarding
    impl_id = db.Column(db.Integer, index=True)  # User.id do implantador
    onb_stage = db.Column(db.String(20), index=True)  # vazio = fora do funil de onboarding
    onb_stage_at = db.Column(db.DateTime)
    onb_lost_reason = db.Column(db.String(80))
    consultor_id = db.Column(db.Integer, index=True)  # User.id do consultor estratégico
    # Como o card entrou fora do fluxo do SDR (2.0.0-alfa.77): "cof" = criado direto em COF enviada, ao gerar uma COF
    # sem vincular a um lead (o time já qualificou e apresentou o projeto ao vivo). Vazio = fluxo normal.
    entrada = db.Column(db.String(20))
    cadence_id = db.Column(db.Integer)  # V2Cadence.id escolhida ao criar o card a partir da base (2.0.0-alfa.129); vazio = a padrão

    def field(self, key: str, default=None):
        return self.fields().get(key, default)

    def fields(self) -> dict:
        try:
            value = json.loads(self.data or "{}")
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    def set_fields(self, values: dict) -> None:
        self.data = json.dumps(values, ensure_ascii=False)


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
    onb_step_id = db.Column(db.Integer, index=True)  # anotação feita numa etapa da implantação (v2_onb_step.id)
    # atividade em que a ação foi feita (2.0.0-alfa.65): qualificação e agendamento pelo card da atividade do SDR,
    # para a métrica de em qual atividade essas ações mais acontecem
    activity_id = db.Column(db.Integer, index=True)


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
    # local da reunião presencial (2.0.0-alfa.68): "Escritório Best · 29º andar · sala 12" ou "Nome · endereço"
    place = db.Column(db.String(500))
    rescheduled = db.Column(db.Boolean, nullable=False, default=False)  # o lead já tinha tido reunião antes
    status = db.Column(db.String(20), nullable=False, default="agendada", index=True)
    note = db.Column(db.Text)  # observação de quem registrou o resultado
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    created_by = db.Column(db.Integer)
    result_at = db.Column(db.DateTime)
    result_by = db.Column(db.Integer)
    # 2.0.0-alfa.93: link de confirmação de presença (confirmacao.py) e quando a presença foi confirmada
    confirm_token = db.Column(db.String(40), index=True)
    confirmed_at = db.Column(db.DateTime)
    # 2.0.0-alfa.95: gravação da reunião online; na presencial, o link do Granola e o resumo lido dele (JSON)
    record_link = db.Column(db.String(500))
    record_seconds = db.Column(db.Integer)  # duração da reunião, lida da gravação (2.0.0-alfa.101)
    granola_link = db.Column(db.String(500))
    no_record = db.Column(db.Boolean)  # "Dei mole, não gravei": Compareceu sem link (2.0.0-alfa.104)
    summary = db.deferred(db.Column(db.Text))
    summary_at = db.Column(db.DateTime)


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
    # Base do sistema atual (base.id) de onde a base foi trazida: só na 2.0.0-alfa.44 (o botão saiu na alfa.45)
    legacy_base_id = db.Column(db.Integer, index=True)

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


# ------------------------------------------------------------------ Atividades, cadências e mensagens (2.0.0-alfa.15)

class V2Activity(db.Model):
    """Atividade de um lead (ligação, WhatsApp, ligação + WhatsApp ou videoconferência), com dono e prazo. Concluir
    registra o resultado; cancelada = saiu da fila sem ser feita (lead perdido, reunião agendada…)."""

    __tablename__ = "v2_activity"

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("v2_lead.id"), nullable=False, index=True)
    owner_id = db.Column(db.Integer, index=True)
    type = db.Column(db.String(20), nullable=False)  # ligacao | whatsapp | ligacao_whatsapp | video
    title = db.Column(db.String(200), nullable=False)
    due_at = db.Column(db.DateTime, nullable=False, index=True)
    kind = db.Column(db.String(20))  # wa_send | wa_wait | meeting | confirm | cof | info (vazio = comum)
    meeting_id = db.Column(db.Integer, index=True)
    cadence_id = db.Column(db.Integer)
    cadence_step = db.Column(db.Integer)
    template_id = db.Column(db.Integer)
    # 2.0.0-alfa.87: mensagem enviada nesta atividade; o prazo passa a ser o da resposta (due_at) até responderem
    wait_from = db.Column(db.DateTime)
    replied_at = db.Column(db.DateTime)
    no_wa_at = db.Column(db.DateTime)  # status Não existe: o telefone não tem WhatsApp (2.0.0-alfa.166)
    done = db.Column(db.Boolean, nullable=False, default=False, index=True)
    cancelled = db.Column(db.Boolean, nullable=False, default=False)
    done_at = db.Column(db.DateTime, index=True)
    done_by = db.Column(db.Integer)
    result = db.Column(db.String(30), index=True)
    result_label = db.Column(db.String(200))
    note = db.Column(db.Text)
    manual = db.Column(db.Boolean, nullable=False, default=False)  # agendada à mão por uma pessoa (2.0.0-alfa.258)
    free_text = db.Column(db.Boolean, nullable=False, default=False)  # Texto livre: o WhatsApp abre sem mensagem pronta
    # 2.0.0-alfa.260: cópia do que foi salvo ao concluir (respostas, etapa e próximo passo), para a janela dos detalhes
    saved_json = db.Column(db.Text)
    # 2.0.0-alfa.268: criada pela cadência: qual atividade cadastrada e em que etapa ("sdr:tentativa") a sequência começou
    cadence_task_id = db.Column(db.Integer)
    cadence_stage = db.Column(db.String(40))
    created_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(db.Integer)

    @property
    def is_open(self) -> bool:
        return not self.done and not self.cancelled

    @property
    def saved(self) -> dict:
        return json.loads(self.saved_json) if self.saved_json else {}

    def save_detail(self, **more) -> None:
        self.saved_json = json.dumps({**self.saved, **more}, ensure_ascii=False)


class V2CadenceTask(db.Model):
    """Atividade padronizada da cadência (2.0.0-alfa.268): o que o sistema cria, para quem, quando e o que a dispara
    (cadencia.py)."""

    __tablename__ = "v2_cadence_task"

    id = db.Column(db.Integer, primary_key=True)
    funnel = db.Column(db.String(20), nullable=False, index=True)  # sdr | vendas | onboarding
    type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    template_id = db.Column(db.Integer)
    owner_rule = db.Column(db.String(20), nullable=False)  # quem | sdr | closer | implantador | pessoa
    owner_id = db.Column(db.Integer)  # só com owner_rule = pessoa
    trigger = db.Column(db.String(20), nullable=False)  # etapa | atividade
    stage = db.Column(db.String(20))
    after_id = db.Column(db.Integer, index=True)  # V2CadenceTask.id
    days = db.Column(db.Integer, nullable=False, default=0)
    business_days = db.Column(db.Boolean, nullable=False, default=False)  # D+N em dias úteis ou corridos (2.0.0-alfa.270)
    time_rule = db.Column(db.String(20), nullable=False)  # fixo | mesmo | depois | inicio | turno
    time_value = db.Column(db.String(10), nullable=False, default="")  # "10:00" (fixo) ou minutos (depois)
    status = db.Column(db.String(20), nullable=False, default="teste")  # teste | ativa | pausada
    created_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime)
    updated_by = db.Column(db.Integer)


class V2Cadence(db.Model):
    """Sequência de atividades de um funil. A padrão começa sozinha quando o lead sai de Lead novo."""

    __tablename__ = "v2_cadence"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(20), unique=True)  # cadências que vieram prontas ("tentativas": T1 e T2)
    name = db.Column(db.String(120), nullable=False)
    funnel = db.Column(db.String(10), nullable=False, default="sdr")
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    steps_json = db.Column(db.Text, nullable=False, default="[]")  # [{"day": 0, "type": "ligacao", "title": "", "template": id}]
    updated_at = db.Column(db.DateTime)
    updated_by = db.Column(db.Integer)

    @property
    def steps(self) -> list[dict]:
        try:
            value = json.loads(self.steps_json or "[]")
        except ValueError:
            return []
        return [s for s in value if isinstance(s, dict)] if isinstance(value, list) else []


class V2Template(db.Model):
    """Modelo de mensagem de WhatsApp, com variáveis ({{primeiro_nome}}) e alternativas ({opção 1|opção 2})."""

    __tablename__ = "v2_template"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(20), unique=True)  # modelos que vieram prontos (t1 a t12)
    title = db.Column(db.String(120), nullable=False)
    text = db.Column(db.Text, nullable=False)
    variations_json = db.Column(db.Text)  # as 50 variações do texto; cada envio sorteia uma (2.0.0-alfa.164)
    updated_at = db.Column(db.DateTime)
    updated_by = db.Column(db.Integer)


class V2LeadFile(db.Model):
    """Arquivo anexado a uma anotação do lead (fica no banco: a Vercel não tem disco)."""

    __tablename__ = "v2_lead_file"

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("v2_lead.id"), nullable=False, index=True)
    event_id = db.Column(db.Integer, index=True)
    filename = db.Column(db.String(255), nullable=False)
    content = db.deferred(db.Column(db.LargeBinary, nullable=False))
    size = db.Column(db.Integer, nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False)
    uploaded_by = db.Column(db.Integer)


class V2UserProfile(db.Model):
    """Dados de contato de cada pessoa que a tabela de usuários do sistema atual não tem (2.0.0-alfa.72): o telefone,
    editado pelo admin nos três pontinhos de Usuários."""

    __tablename__ = "v2_user_profile"

    user_id = db.Column(db.Integer, primary_key=True)  # User.id
    phone = db.Column(db.String(20))  # só os dígitos: DDD + 8 ou 9
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    updated_by = db.Column(db.Integer)


class V2UserPhoto(db.Model):
    """Foto de perfil de cada pessoa (2.0.0-alfa.28): quadrada, recortada em círculo no navegador antes de subir.
    Fica no banco, como as planilhas (a Vercel não tem disco); a tabela de usuários do sistema atual não muda."""

    __tablename__ = "v2_user_photo"

    user_id = db.Column(db.Integer, primary_key=True)  # User.id
    mime = db.Column(db.String(20), nullable=False)
    content = db.deferred(db.Column(db.LargeBinary, nullable=False))
    size = db.Column(db.Integer, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


# ------------------------------------------------------------------ Ligações pela API4COM (telefonia.py)

class V2CallUser(db.Model):
    """API4COM de cada pessoa: o token (criptografado), o ramal e o aviso das ligações."""

    __tablename__ = "v2_call_user"
    __table_args__ = (db.UniqueConstraint("extension", "domain", name="uq_v2_call_user_ramal"),)

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=False)  # User.id
    token_enc = db.Column(db.Text, nullable=False)
    hook_hash = db.Column(db.String(64), unique=True, nullable=False)  # SHA-256 da chave do endereço do aviso
    extension = db.Column(db.String(20), nullable=False)
    domain = db.Column(db.String(120), nullable=False, default="")
    email = db.Column(db.String(255))  # usuário da API4COM dono do token
    integration_id = db.Column(db.String(40))  # integração criada lá, para retirar ao desconectar
    active = db.Column(db.Boolean, nullable=False, default=True)  # falso: o token deixou de valer
    connected_at = db.Column(db.DateTime, nullable=False)
    synced_at = db.Column(db.DateTime)  # última busca na lista de chamadas
    synced_until = db.Column(db.DateTime)  # até onde a lista já foi lida


class V2Call(db.Model):
    """Uma ligação, feita pelo botão Ligar (bestpipe) ou trazida da lista da API4COM (webphone)."""

    __tablename__ = "v2_call"

    id = db.Column(db.Integer, primary_key=True)
    ref = db.Column(db.String(32), unique=True, nullable=False)  # callRef: identificador que vai na chamada e volta
    api_id = db.Column(db.String(80), unique=True)  # id na API4COM
    user_id = db.Column(db.Integer, nullable=False, index=True)  # User.id
    lead_id = db.Column(db.Integer, index=True)  # V2Lead.id; vazio: ligação sem lead
    activity_id = db.Column(db.Integer, index=True)
    phone = db.Column(db.String(11), nullable=False, index=True)
    source = db.Column(db.String(10), nullable=False)  # bestpipe | webphone
    direction = db.Column(db.String(10), nullable=False, default="saida")  # saida | entrada
    status = db.Column(db.String(12), nullable=False)  # discando | chamando | falando | encerrada | falhou
    answered = db.Column(db.Boolean, nullable=False, default=False)
    duration = db.Column(db.Integer, nullable=False, default=0)  # segundos de conversa
    cause = db.Column(db.String(40))  # motivo do fim, como a API4COM manda
    record_url = db.Column(db.String(500))  # não mostrar: quem tem o link ouve a gravação
    hidden = db.Column(db.Boolean, nullable=False, default=False)  # "Não é lead"
    started_at = db.Column(db.DateTime, nullable=False, index=True)  # horário de Brasília
    answered_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False)


class V2Dial(db.Model):
    """Clique em Ligar de quem liga pelo próprio aparelho, sem a API4COM (2.0.0-alfa.223): conta como tentativa no Painel.
    Pela API4COM, a tentativa é a própria ligação (v2_call)."""

    __tablename__ = "v2_dial"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)  # User.id
    lead_id = db.Column(db.Integer, nullable=False, index=True)  # V2Lead.id
    activity_id = db.Column(db.Integer, nullable=False, index=True)  # V2Activity.id
    at = db.Column(db.DateTime, nullable=False, index=True)  # horário de Brasília


class V2Message(db.Model):
    """Mensagem de WhatsApp enviada: cada clique num botão que abre a conversa com o potencial franqueado (2.0.0-alfa.226).
    A migração trouxe as de antes, pelos registros dos leads."""

    __tablename__ = "v2_message"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)  # User.id
    lead_id = db.Column(db.Integer, nullable=False, index=True)  # V2Lead.id
    at = db.Column(db.DateTime, nullable=False, index=True)  # horário de Brasília
    again = db.Column(db.Boolean, nullable=False, default=False)  # Reenviar


class V2Notice(db.Model):
    """Notificação de uma pessoa (avisos.py, 2.0.0-alfa.167): aparece no sino e num aviso na tela."""

    __tablename__ = "v2_notice"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)
    kind = db.Column(db.String(40), nullable=False, default="")  # avisos.KINDS (vazio: de antes da 2.0.0-alfa.271)
    title = db.Column(db.String(255), nullable=False)
    link = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False)
    seen_at = db.Column(db.DateTime)


class V2Kpi(db.Model):
    """Indicador com meta de uma área (kpis.py, 2.0.0-alfa.169): medido pelo BestPipe (metric) ou lançado à mão."""

    __tablename__ = "v2_kpi"

    id = db.Column(db.Integer, primary_key=True)
    area = db.Column(db.String(20), nullable=False, index=True)  # chave de kpis.AREAS
    name = db.Column(db.String(120), nullable=False)
    metric = db.Column(db.String(20), nullable=False, default="")  # chave de kpis.METRIC; vazio: lançado à mão
    unit = db.Column(db.String(5), nullable=False, default="")  # chave de kpis.UNITS
    lower = db.Column(db.Boolean, nullable=False, default=False)  # quanto menor, melhor
    note = db.Column(db.String(300), nullable=False, default="", server_default="")  # descrição da meta
    # criado em Novo KPI: aparece todo mês, com ou sem meta
    tracked = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    position = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)  # excluído sai das telas e fica guardado
    created_at = db.Column(db.DateTime)


class V2KpiGoal(db.Model):
    """Meta (e resultado lançado à mão) de um indicador num mês, da área ou de um colaborador."""

    __tablename__ = "v2_kpi_goal"
    __table_args__ = (db.UniqueConstraint("kpi_id", "person", "year", "month"),)

    id = db.Column(db.Integer, primary_key=True)
    kpi_id = db.Column(db.Integer, nullable=False, index=True)
    person = db.Column(db.String(100), nullable=False, default="")  # "" a área; "u<id>"; "n:<nome>" sem usuário
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    target = db.Column(db.Float)
    actual = db.Column(db.Float)
    updated_by = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime)


class V2PowerHour(db.Model):
    """Bloco de Power Hour (2.0.0-alfa.165): 60 minutos só para ligar. O resultado sai das ligações da API4COM feitas pela
    pessoa dentro do bloco (power_hour.py). Os blocos do sistema atual (power_hour) seguem lá, só lidos."""

    __tablename__ = "v2_power_hour"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)  # User.id
    started_at = db.Column(db.DateTime, nullable=False, index=True)  # horário de Brasília
    ended_at = db.Column(db.DateTime)  # vazio: em andamento, ou fechado sozinho aos 60 minutos

    BLOCK = timedelta(minutes=60)

    @property
    def end(self) -> datetime:
        limit = self.started_at + self.BLOCK
        return min(self.ended_at, limit) if self.ended_at else limit


# ------------------------------------------------------------------ Implantação do franqueado (onboarding.py)

class V2OnbPlan(db.Model):
    """Cronograma da implantação: de um franqueado (lead_id) ou modelo (sem lead). O do franqueado é uma cópia do
    modelo, com data de início; mudar o modelo não muda os que já existem."""

    __tablename__ = "v2_onb_plan"

    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("v2_lead.id"), unique=True)
    name = db.Column(db.String(120), nullable=False)  # nome do modelo (no do franqueado, de qual modelo veio)
    is_default = db.Column(db.Boolean, nullable=False, default=False)  # modelo usado quando o closer dá o ganho
    days = db.Column(db.Integer, nullable=False, default=30)  # prazo total
    starts_on = db.Column(db.Date)  # vazio no modelo
    # Modelo: os dias das etapas são úteis (1 = primeiro dia útil). Franqueado: os dias são corridos, e isto diz que as
    # datas pulam o fim de semana quando o início muda ou um prazo empurra outros.
    workdays = db.Column(db.Boolean, nullable=False, default=False)
    week = db.Column(db.Integer, nullable=False, default=1)  # coluna do painel (1 a 4), que a pessoa arrasta
    created_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime, nullable=False)


class V2OnbStep(db.Model):
    """Etapa de um cronograma. Guarda o dia (1 = dia do início), não a data."""

    __tablename__ = "v2_onb_step"

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("v2_onb_plan.id"), nullable=False, index=True)
    week = db.Column(db.Integer, nullable=False, default=1)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    start_day = db.Column(db.Integer, nullable=False)
    end_day = db.Column(db.Integer, nullable=False)
    owner_id = db.Column(db.Integer)  # vazio: o implantador do franqueado
    deps = db.Column(db.Text)  # JSON: ids das etapas que vêm antes
    checklist = db.Column(db.Text)  # JSON: subtarefas [{"text", "at" (quando foi feita), "by"}]
    done_at = db.Column(db.DateTime)
    done_by = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)

    @property
    def dep_ids(self) -> list[int]:
        try:
            value = json.loads(self.deps or "[]")
        except ValueError:
            return []
        return [d for d in value if isinstance(d, int)] if isinstance(value, list) else []

    def set_deps(self, ids) -> None:
        self.deps = json.dumps(list(ids))

    @property
    def subtasks(self) -> list[dict]:
        try:
            value = json.loads(self.checklist or "[]")
        except ValueError:
            return []
        return [i for i in value if isinstance(i, dict) and i.get("text")] if isinstance(value, list) else []

    def set_subtasks(self, items) -> None:
        self.checklist = json.dumps(items, ensure_ascii=False) if items else None


from . import cof_models  # noqa: E402,F401 (envio de COF, 2.0.0-alfa.19)

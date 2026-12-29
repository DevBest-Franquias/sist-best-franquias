from datetime import date, datetime, timedelta, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

CHANNELS = {
    "ligacao": "Ligação",
    "whatsapp": "WhatsApp",
    "email": "E-mail",
    "linkedin": "LinkedIn",
}
# Abordagens marcadas por padrão ao cadastrar uma base (LinkedIn é opcional)
DEFAULT_BASE_CHANNELS = ["ligacao", "whatsapp"]  # e-mail e LinkedIn são opcionais (marcados na base)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Prazo para um usuário comum desfazer o próprio envio de atividade
UNDO_WINDOW = timedelta(hours=24)
MIN_PASSWORD_LENGTH = 8


def master_emails() -> set[str]:
    """E-mails de admin master definidos na variável SUPERADMIN_EMAILS (separados por vírgula)."""
    import os

    raw = os.environ.get("SUPERADMIN_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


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
    # Usuário do Pipedrive desta pessoa (SDR): liga a fila, a meta do dia e as ligações dela
    pd_user_id = db.Column(db.Integer)
    # Admin master: único perfil que entra na nova versão (v2) enquanto ela é construída
    is_superadmin = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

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

    @property
    def is_master(self) -> bool:
        """Admin master: marcado no banco ou com o e-mail em SUPERADMIN_EMAILS (variável opcional)."""
        if not self.active:
            return False
        if self.is_superadmin:
            return True
        return bool(self.email) and self.email.lower() in master_emails()

    @property
    def can_use_v2(self) -> bool:
        """Nova versão (v2): desde a V0 (2.0.0-alfa.3) todo usuário ativo entra; o perfil de acesso de cada pessoa
        (v2/secoes.py) decide quais seções ela vê."""
        return bool(self.active)

    @property
    def v2_level(self) -> str:
        """Cargo da pessoa, embaixo do nome no menu da nova versão (SDR, closer, implantador...). Admin e admin master
        são crachás (v2_badges), não trocam o cargo."""
        from .v2 import secoes

        return secoes.functions_label(self)  # várias funções: "SDR · Closer" (2.0.0-alfa.51)

    @property
    def v2_badges(self) -> list[str]:
        from .v2 import secoes

        return secoes.badges(self)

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
    priority = db.Column(db.String(1), nullable=False, default="B")  # A | B | C (definida pelo gestor)
    channels = db.Column(db.String(80))  # abordagens da base, ex.: "ligacao,whatsapp,email"; vazio = padrão
    # Foco do gestor: base que o time deve trabalhar agora (aparece em destaque para todos)
    is_focus = db.Column(db.Boolean, nullable=False, default=False)
    focus_note = db.Column(db.String(200))
    focus_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    focus_at = db.Column(db.DateTime)

    created_by = db.relationship("User", foreign_keys=[created_by_id])

    @property
    def channel_list(self) -> list[str]:
        chosen = [c for c in (self.channels or "").split(",") if c in CHANNELS]
        return [c for c in CHANNELS if c in chosen] if chosen else list(DEFAULT_BASE_CHANNELS)

    def set_channels(self, values) -> None:
        chosen = [c for c in CHANNELS if c in set(values or [])]
        self.channels = ",".join(chosen or DEFAULT_BASE_CHANNELS)
    focus_by = db.relationship("User", foreign_keys=[focus_by_id])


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
    # Atividade espelhada do Pipedrive (vazia nas que vieram de planilha)
    pd_activity_id = db.Column(db.Integer, index=True)


# ---------------------------------------------------------------- Pipedrive
# Espelho do que acontece no Pipedrive (recebido por webhook ou importado pela API).

PIPEDRIVE_UPLOAD_PREFIX = "pipedrive:"  # file_hash dos "envios" automáticos do Pipedrive


def manual_hash(channel: str = "", user_id: int | None = None) -> str:
    """file_hash dos contatos registrados à mão numa base (2.0.0-alfa.205): um "envio" por canal e pessoa."""
    return f"manual:{channel}:{user_id}" if channel else "manual:"


CALL_RESULTS = {
    "atendida": "Atendida",
    "nao_atendida": "Não atendida",
    "sem_classificacao": "Sem classificação",
}
# Regras de título também podem dizer que a atividade não é uma ligação ("Enviar mensagem", "follow"…)
NOT_A_CALL = "ignorar"
RULE_RESULTS = {**CALL_RESULTS, NOT_A_CALL: "Não é ligação"}


class PipedriveEvent(db.Model):
    """Cada mensagem recebida do webhook, guardada crua (log, reprocessamento, auditoria)."""

    id = db.Column(db.Integer, primary_key=True)
    uid = db.Column(db.String(80), unique=True, nullable=False)  # evita processar a mesma mensagem 2x
    received_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    entity = db.Column(db.String(40))
    action = db.Column(db.String(20))
    entity_id = db.Column(db.Integer)
    payload = db.Column(db.Text, nullable=False)
    processed = db.Column(db.Boolean, nullable=False, default=False)
    error = db.Column(db.Text)


PD_ROLES = {
    "sdr": "SDR",
    "closer": "Closer",
    "outro": "Não prospecta",
    "desligado": "Desligado",
}
HIDDEN_ROLES = {"closer", "outro", "desligado"}  # fora das listas de SDR (metas, fila, filtros…)


class PipedriveUser(db.Model):
    """Usuário do Pipedrive (o SDR dono da atividade)."""

    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    name = db.Column(db.String(255))
    email = db.Column(db.String(255))
    role = db.Column(db.String(12))  # PD_ROLES; vazio = ainda não definido (conta como SDR)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    @property
    def is_sdr(self) -> bool:
        return self.role not in HIDDEN_ROLES


class PipedriveRoleChange(db.Model):
    """Histórico de papéis: desde quando cada pessoa do Pipedrive tem cada papel. Sem histórico, vale o papel
    atual para todas as datas. Ao trocar o papel pela primeira vez, o papel anterior fica valendo até a véspera."""

    id = db.Column(db.Integer, primary_key=True)
    pd_user_id = db.Column(db.Integer, nullable=False, index=True)
    role = db.Column(db.String(12))  # PD_ROLES; vazio = SDR (não definido)
    since = db.Column(db.Date, nullable=False)  # dia (Brasília) a partir do qual vale
    changed_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    changed_by_id = db.Column(db.Integer)


ROLE_HISTORY_START = date(2000, 1, 1)  # papel de antes da primeira troca registrada


def role_timeline() -> dict[int, list]:
    """{pessoa: [(desde, papel), ...]} em ordem (calculado uma vez por requisição)."""
    cache = request_cache("roles")
    if "timeline" not in cache:
        timeline: dict[int, list] = {}
        for user_id, since, role in db.session.query(PipedriveRoleChange.pd_user_id, PipedriveRoleChange.since,
                                                     PipedriveRoleChange.role).order_by(PipedriveRoleChange.since,
                                                                                        PipedriveRoleChange.id):
            timeline.setdefault(user_id, []).append((since, role))
        cache["timeline"] = timeline
    return cache["timeline"]


def _current_roles() -> dict[int, str | None]:
    cache = request_cache("roles")
    if "current" not in cache:
        cache["current"] = dict(db.session.query(PipedriveUser.id, PipedriveUser.role))
    return cache["current"]


def role_on(user_id: int | None, day: date) -> str | None:
    """Papel da pessoa num dia (horário de Brasília)."""
    changes = role_timeline().get(user_id)
    if not changes:
        return _current_roles().get(user_id)
    role = changes[0][1]
    for since, changed in changes:
        if since > day:
            break
        role = changed
    return role


def hidden_owner_ids(start: date | None = None, end: date | None = None) -> set[int]:
    """Usuários do Pipedrive que não são SDR (closer, não prospecta, desligado).

    Sem datas: pelo papel atual. Com um período: quem não foi SDR em nenhum dia dele (o papel de cada
    época vale para os números daquela época; quem virou closer no meio do mês ainda conta naquele mês)."""
    cache = request_cache("roles")
    key = ("hidden", start, end)
    if key in cache:
        return cache[key]
    if start is None:
        result = {i for i, role in _current_roles().items() if role in HIDDEN_ROLES}
    else:
        end = end or start
        timeline = role_timeline()
        result = set()
        for user_id in set(_current_roles()) | set(timeline):
            roles = [role_on(user_id, start)] + [r for since, r in timeline.get(user_id, []) if start < since <= end]
            if all(r in HIDDEN_ROLES for r in roles):
                result.add(user_id)
    cache[key] = result
    return result


def hidden_at(owner_id: int | None, when: datetime | None) -> bool:
    """A pessoa não era SDR naquele momento (UTC)? Sem dono conta como não SDR."""
    if not owner_id:
        return True
    if when is None:
        return owner_id in hidden_owner_ids()
    return role_on(owner_id, (when - timedelta(hours=3)).date()) in HIDDEN_ROLES


def record_role_change(user: "PipedriveUser", role: str | None, since: date | None,
                       changed_by_id: int | None = None) -> None:
    """Troca o papel a partir de um dia, guardando o histórico. Sem dia: o papel vale para todo o histórico
    (correção de cadastro, como marcar quem sempre foi closer)."""
    history = PipedriveRoleChange.query.filter_by(pd_user_id=user.id)
    if since is None:
        history.delete()
        user.role = role
        clear_request_cache("roles")
        return
    if not history.first():
        # primeira troca: o papel de até agora vale para todo o passado
        db.session.add(PipedriveRoleChange(pd_user_id=user.id, role=user.role, since=ROLE_HISTORY_START,
                                           changed_by_id=changed_by_id))
    # a troca nova substitui o que estava marcado a partir do mesmo dia
    history.filter(PipedriveRoleChange.since >= max(since, ROLE_HISTORY_START + timedelta(days=1))).delete()
    db.session.add(PipedriveRoleChange(pd_user_id=user.id, role=role, since=since, changed_by_id=changed_by_id))
    user.role = role
    clear_request_cache("roles")


def role_history_label(user_id: int) -> str | None:
    """"SDR até 14/11/2026 · Closer desde 15/11/2026" (só quem já trocou de papel)."""
    changes = role_timeline().get(user_id) or []
    if len(changes) < 2:
        return None
    parts = []
    for index, (since, role) in enumerate(changes):
        label = PD_ROLES.get(role, "SDR")
        following = changes[index + 1][0] if index + 1 < len(changes) else None
        if since == ROLE_HISTORY_START:
            parts.append(f"{label} até {following - timedelta(days=1):%d/%m/%Y}" if following else label)
        else:
            parts.append(f"{label} desde {since:%d/%m/%Y}")
    return " · ".join(parts)


def sdr_users() -> list:
    return (PipedriveUser.query.filter(db.or_(PipedriveUser.role.is_(None), PipedriveUser.role.notin_(HIDDEN_ROLES)))
            .order_by(PipedriveUser.name).all())


class PipedrivePerson(db.Model):
    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    name = db.Column(db.String(255))
    phones = db.Column(db.Text)  # telefones tratados, separados por vírgula
    emails = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    @property
    def phone_list(self) -> list[str]:
        return [p for p in (self.phones or "").split(",") if p]

    @property
    def email_list(self) -> list[str]:
        return [e for e in (self.emails or "").split(",") if e]


class PipedriveActivityType(db.Model):
    """Tipo de atividade do Pipedrive e o canal em que ele conta (ou "ignorar")."""

    key = db.Column(db.String(80), primary_key=True)
    name = db.Column(db.String(120))
    channel = db.Column(db.String(20))  # ligacao | whatsapp | email | None (ignorar)


class CallTitleRule(db.Model):
    """Tradução do título da atividade (escrito pela API4COM) em resultado da ligação."""

    id = db.Column(db.Integer, primary_key=True)
    contains = db.Column(db.String(120), nullable=False)  # texto procurado (sem diferenciar acento/maiúscula)
    result = db.Column(db.String(20), nullable=False)  # chave de CALL_RESULTS
    priority = db.Column(db.Integer, nullable=False, default=100)  # menor = testada antes
    # Correção de um título específico: vale só para o título inteiro igual (não para quem só contém o texto)
    exact = db.Column(db.Boolean, nullable=False, default=False)


class PipedriveActivity(db.Model):
    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    subject = db.Column(db.String(500))
    type = db.Column(db.String(80), index=True)
    owner_id = db.Column(db.Integer, index=True)  # PipedriveUser.id
    person_id = db.Column(db.Integer, index=True)
    deal_id = db.Column(db.Integer)
    org_id = db.Column(db.Integer)
    done = db.Column(db.Boolean, nullable=False, default=False)
    occurred_at = db.Column(db.DateTime, index=True)  # UTC: quando a ligação aconteceu
    duration_seconds = db.Column(db.Integer)
    # Duração como veio do Pipedrive (campo duração ou "Duração: …" na nota), para reler se o formato mudar
    duration_raw = db.Column(db.String(40))
    # Toque da cadência registrado no Pipedrive pelo título ("T1", "T2"…): marcador, não é ligação
    touch_number = db.Column(db.Integer)
    note_excerpt = db.Column(db.String(255))  # começo da nota (onde a telefonia costuma pôr a duração)
    add_time = db.Column(db.DateTime)
    update_time = db.Column(db.DateTime)
    channel = db.Column(db.String(20), index=True)  # canal resolvido pelo tipo/título
    result = db.Column(db.String(20), index=True)  # CALL_RESULTS (só para ligações)
    reason = db.Column(db.String(200))  # motivo de não atendimento lido do título
    # Tentativa não atendida seguida, em até 2 min, de outra ligação do mesmo SDR para a mesma pessoa
    # (rediscagem): as duas viram uma tentativa só, e esta não conta nas ligações
    redial = db.Column(db.Boolean, nullable=False, default=False)
    synced_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)


def request_cache(name: str) -> dict:
    """Memória que dura uma requisição (evita repetir a mesma consulta várias vezes na mesma tela)."""
    from flask import g, has_app_context

    if not has_app_context():
        return {}
    caches = g.setdefault("_request_caches", {})
    return caches.setdefault(name, {})


def clear_request_cache(name: str | None = None) -> None:
    from flask import g, has_app_context

    if has_app_context() and "_request_caches" in g:
        if name is None:
            g._request_caches.clear()
        else:
            g._request_caches.pop(name, None)


@event.listens_for(Session, "after_commit")
def _forget_request_cache(_session) -> None:
    """Gravou algo no banco: o que estava memorizado nesta requisição pode ter mudado."""
    clear_request_cache()


class AppSetting(db.Model):
    """Configurações simples chave/valor (ex.: etapas do funil que contam como marco)."""

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text)

    @staticmethod
    def get(key: str, default=None):
        # Lidas uma vez só por requisição (várias telas consultam as mesmas configurações)
        cache = request_cache("settings")
        if key not in cache:
            setting = db.session.get(AppSetting, key)
            cache[key] = setting.value if setting and setting.value not in (None, "") else None
        return default if cache[key] is None else cache[key]

    @staticmethod
    def put(key: str, value) -> None:
        setting = db.session.get(AppSetting, key) or AppSetting(key=key)
        setting.value = None if value in (None, "") else str(value)
        db.session.add(setting)
        request_cache("settings").pop(key, None)
        clear_request_cache("milestones")


class PipedrivePipeline(db.Model):
    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    name = db.Column(db.String(255))


class PipedriveStage(db.Model):
    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    pipeline_id = db.Column(db.Integer, index=True)
    name = db.Column(db.String(255))
    order_nr = db.Column(db.Integer, default=0)


class PipedriveDeal(db.Model):
    """Negócio do Pipedrive (o funil de pré-vendas: Lead novo … Reunião agendada)."""

    id = db.Column(db.Integer, primary_key=True)  # id do Pipedrive
    title = db.Column(db.String(500))
    pipeline_id = db.Column(db.Integer, index=True)
    stage_id = db.Column(db.Integer, index=True)
    owner_id = db.Column(db.Integer, index=True)  # SDR dono do negócio
    person_id = db.Column(db.Integer)
    origin = db.Column(db.String(40))  # como o negócio nasceu no Pipedrive (ManuallyCreated, Automation, Import…)
    status = db.Column(db.String(20))  # open | won | lost | deleted
    add_time = db.Column(db.DateTime)
    update_time = db.Column(db.DateTime)
    stage_change_time = db.Column(db.DateTime)
    won_time = db.Column(db.DateTime)
    lost_time = db.Column(db.DateTime)
    lost_reason = db.Column(db.String(255))
    value = db.Column(db.Float)
    currency = db.Column(db.String(8))
    # Quando o histórico completo (etapas, funis, status) foi lido do Pipedrive; vazio = aproximado
    history_at = db.Column(db.DateTime)
    synced_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)


class DealStageChange(db.Model):
    """Cada mudança de etapa de um negócio, como chegou pelo webhook (é a fonte das datas dos marcos)."""

    id = db.Column(db.Integer, primary_key=True)
    deal_id = db.Column(db.Integer, index=True, nullable=False)
    from_stage_id = db.Column(db.Integer)
    to_stage_id = db.Column(db.Integer, nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, index=True)  # UTC
    owner_id = db.Column(db.Integer)  # dono do negócio no momento da mudança
    moved_by = db.Column(db.Integer)  # usuário do Pipedrive que fez a mudança (histórico ou webhook)


class DealOwnerChange(db.Model):
    """Troca de dono do negócio (ex.: lead passado ao SDR). Criação já com dono conta como troca de ninguém."""

    id = db.Column(db.Integer, primary_key=True)
    deal_id = db.Column(db.Integer, index=True, nullable=False)
    from_owner_id = db.Column(db.Integer)
    to_owner_id = db.Column(db.Integer, index=True)
    pipeline_id = db.Column(db.Integer)  # funil do negócio naquele momento
    changed_at = db.Column(db.DateTime, nullable=False, index=True)  # UTC


class DealStatusChange(db.Model):
    """Negócio ganho, perdido ou reaberto, com o funil e a etapa em que estava naquele momento."""

    id = db.Column(db.Integer, primary_key=True)
    deal_id = db.Column(db.Integer, index=True, nullable=False)
    pipeline_id = db.Column(db.Integer, index=True)
    stage_id = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False)  # won | lost | open
    changed_at = db.Column(db.DateTime, nullable=False, index=True)  # UTC
    owner_id = db.Column(db.Integer)


# Resultado padronizado que o SDR registra na fila (o resultado da ligação em si vem da API4COM)
OUTCOMES = {
    "nao_atendeu": "Não atendeu",
    "caixa_postal": "Caixa postal",
    "gatekeeper": "Falou com secretária/gatekeeper",
    "decisor": "Falou com o decisor",
    "reuniao": "Reunião agendada",
    "objecao": "Objeção",
    "retornar": "Retornar em…",
    "sem_perfil": "Sem perfil",
    "numero_invalido": "Número inválido",
}
DISCARD_OUTCOMES = {"sem_perfil", "numero_invalido"}


class PowerHour(db.Model):
    """Bloco de Power Hour iniciado na Fila: 60 minutos só para ligar. O resultado do bloco vem das ligações do
    Pipedrive do SDR dentro do intervalo."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    owner_id = db.Column(db.Integer, index=True)  # usuário do Pipedrive do SDR (None: sem vínculo)
    started_at = db.Column(db.DateTime, nullable=False, index=True)  # UTC
    ended_at = db.Column(db.DateTime)  # UTC; vazio: em andamento (ou fechado sozinho aos 60 min)

    BLOCK = timedelta(minutes=60)

    @property
    def end(self) -> datetime:
        """Fim do bloco: o encerramento, ou 60 minutos depois do início."""
        limit = self.started_at + self.BLOCK
        return min(self.ended_at, limit) if self.ended_at else limit


class ContactOutcome(db.Model):
    """Resultado registrado para um contato (vale para o telefone em todas as bases)."""

    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(11), nullable=False, index=True)
    base_id = db.Column(db.Integer)  # base de onde o registro foi feito (informativo)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    outcome = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(255))  # motivo da objeção ou observação
    callback_on = db.Column(db.Date)  # "retornar em"
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User")

    @property
    def label(self) -> str:
        return OUTCOMES.get(self.outcome, self.outcome)


class PipedrivePush(db.Model):
    """Contatos que foram enviados das bases para o Pipedrive. O envio saiu na 2.0.0-alfa.203; a tabela fica como histórico."""

    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(11), nullable=False, index=True)
    base_id = db.Column(db.Integer)
    person_id = db.Column(db.Integer)
    deal_id = db.Column(db.Integer)
    owner_id = db.Column(db.Integer)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class StoredAlert(db.Model):
    """Alerta calculado (fora da renderização das páginas): o sino só lê esta tabela."""

    key = db.Column(db.String(160), primary_key=True)  # tipo + assunto + dia: muda quando o alerta é novo
    level = db.Column(db.String(10), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    detail = db.Column(db.Text)
    link = db.Column(db.String(255))
    computed_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class AlertSeen(db.Model):
    """Alerta já visto por um usuário: some do sino dele."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)
    key = db.Column(db.String(160), nullable=False)
    seen_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint("user_id", "key", name="uq_alert_seen"),)


class SalesGoal(db.Model):
    """Meta mensal de reuniões de um SDR (usuário do Pipedrive)."""

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, nullable=False, index=True)
    month = db.Column(db.Date, nullable=False)  # sempre o dia 1 do mês
    meetings = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (db.UniqueConstraint("owner_id", "month", name="uq_goal_owner_month"),)

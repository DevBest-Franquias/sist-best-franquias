"""CRM próprio da nova versão (2.0.0-alfa.6): a base de leads, o funil de prospecção (SDR), o funil de vendas
(closer) e as reuniões, com o registro de tudo o que acontece com cada lead.

Regras (desenho inicial, combinado em 18/12/2026; o funil ainda vai ser redesenhado):
- todo lead começa em Lead novo; de lá só vai para Tentativa de contato, e nunca volta para Lead novo;
- o ganho do SDR é a reunião agendada: agendar (data, hora, closer, tipo) leva o lead para Reunião agendada no funil
  de prospecção e, ao mesmo tempo, para Reunião agendada no funil de vendas do closer;
- cada agendamento é uma linha própria (v2_meeting); reagendar cria outra, nada é sobrescrito. É daí que saem
  agendadas, reagendadas, realizadas e no-show;
- depois do horário da reunião, só o closer dela (ou líder/admin) registra o resultado: Compareceu (segue no funil de
  vendas), No-show do potencial franqueado ou No-show do closer (o lead volta para Reagendar e sai do funil de vendas);
- antes do horário, o SDR pode mandar para Reagendar ou Perdido (a reunião é cancelada);
- o closer só avança no funil de vendas depois de registrar que o potencial franqueado compareceu;
- toda mudança de etapa, reunião, resultado, troca de responsável e anotação vira um registro (v2_lead_event).
Nada daqui escreve no Pipedrive nem nas tabelas do sistema atual (os contatos das bases só são lidos).
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from flask_login import current_user
from sqlalchemy import func, or_, select

from ..goals import month_end, now_br
from ..models import Base, Contact, User, db
from ..normalize import normalize_email, normalize_name, normalize_phone
from . import secoes
from .models import V2Lead, V2LeadEvent, V2Meeting

SDR_STAGES = [("novo", "Lead novo"), ("tentativa", "Tentativa de contato"), ("retorno", "Retorno de contato"),
              ("reagendar", "Reagendar"), ("reuniao", "Reunião agendada"), ("perdido", "Perdido")]
SDR_LABEL = dict(SDR_STAGES)
SDR_WIN = "reuniao"  # ganho do SDR

SALES_STAGES = [("reuniao", "Reunião agendada"), ("cof", "COF enviada"), ("apto_cfe", "Apto para CFE"),
                ("alinhamentos", "Alinhamentos finais"), ("assinatura", "Assinatura"), ("ganho", "Ganho"),
                ("perda", "Perda")]
SALES_LABEL = dict(SALES_STAGES)

MEETING_STATUS = {"agendada": "Agendada", "compareceu": "Compareceu",
                  "noshow_lead": "No-show do potencial franqueado", "noshow_closer": "No-show do closer",
                  "cancelada": "Cancelada"}
NO_SHOW = ("noshow_lead", "noshow_closer")
RESULTS = ("compareceu", "noshow_lead", "noshow_closer")
MODES = {"online": "Online", "presencial": "Presencial"}
CATEGORIES = {"outbound": "Outbound", "inbound": "Inbound"}

SDR_LOST = ["Sem interesse no momento", "Não atende / sem retorno", "Contato inválido", "Sem capital para investir",
            "Já tem negócio próprio", "Outro"]
SALES_LOST = ["Sem capital para investir", "Desistiu do negócio", "Escolheu outra franquia", "Sem fit com o perfil",
              "Sem retorno do potencial franqueado", "Outro"]

MAX_IMPORT = 2000  # contatos trazidos de uma base por vez
MAX_NOTE = 2000


class Refused(ValueError):
    """Movimento que as regras do funil não deixam fazer (a mensagem vai para a pessoa)."""


# ------------------------------------------------------------------ quem vê e quem mexe

def is_team(user=None) -> bool:
    """Líder (gestor), admin e admin master veem todos os leads e agem em qualquer um."""
    user = user or current_user
    return bool(user.is_admin or user.is_master or secoes.sees_team(user))


def can_open() -> bool:
    return any(secoes.can(k) for k in ("crm", "funil_sdr", "funil_vendas", "reunioes"))


def visible(query=None):
    """Leads que a pessoa logada vê: todos (time) ou os dela, como SDR ou como closer."""
    query = query if query is not None else V2Lead.query
    if is_team():
        return query
    return query.filter(or_(V2Lead.sdr_id == current_user.id, V2Lead.closer_id == current_user.id))


def can_see(lead: V2Lead) -> bool:
    return is_team() or current_user.id in (lead.sdr_id, lead.closer_id)


def can_work_sdr(lead: V2Lead) -> bool:
    return is_team() or lead.sdr_id == current_user.id


def can_work_sales(lead: V2Lead) -> bool:
    return is_team() or lead.closer_id == current_user.id


# ------------------------------------------------------------------ pessoas

def people() -> dict[int, User]:
    return {u.id: u for u in User.query.all()}


def team_choices() -> list[User]:
    return User.query.filter_by(active=True).order_by(User.name, User.username).all()


def closer_choices() -> list[User]:
    """Closers (perfil de acesso Closer); sem nenhum cadastrado, qualquer pessoa ativa."""
    users = team_choices()
    closers = [u for u in users if secoes.profile_of(u)[0] == "closer"]
    return closers or users


def sdr_choices() -> list[User]:
    users = team_choices()
    sdrs = [u for u in users if secoes.profile_of(u)[0] == "sdr"]
    return sdrs or users


# ------------------------------------------------------------------ registro (histórico)

def _log(lead: V2Lead, kind: str, *, funnel: str | None = None, from_stage: str | None = None,
         to_stage: str | None = None, text: str | None = None, user_id: int | None = None, at: datetime | None = None):
    db.session.add(V2LeadEvent(lead_id=lead.id, at=at or now_br(), user_id=user_id, kind=kind, funnel=funnel,
                               from_stage=from_stage, to_stage=to_stage, text=text))


def _set_sdr(lead: V2Lead, to: str, user_id: int | None, text: str | None = None, at: datetime | None = None):
    at = at or now_br()
    _log(lead, "etapa", funnel="sdr", from_stage=lead.sdr_stage, to_stage=to, text=text, user_id=user_id, at=at)
    lead.sdr_stage, lead.sdr_stage_at, lead.updated_at = to, at, at


def _set_sales(lead: V2Lead, to: str | None, user_id: int | None, text: str | None = None,
               at: datetime | None = None):
    at = at or now_br()
    _log(lead, "etapa", funnel="vendas", from_stage=lead.sales_stage, to_stage=to, text=text, user_id=user_id, at=at)
    lead.sales_stage, lead.sales_stage_at, lead.updated_at = to, (at if to else None), at


# ------------------------------------------------------------------ criar e importar

def clean_phone(value) -> str | None:
    """Celular pelo padrão do sistema; telefone fixo (10 dígitos com DDD) também vale no CRM."""
    phone = normalize_phone(value)
    if phone:
        return phone
    digits = re.sub(r"\D", "", str(value or "")).lstrip("0")
    if len(digits) in (12, 13) and digits.startswith("55"):
        digits = digits[2:]
    return digits if len(digits) in (10, 11) and digits[1] != "0" else None


def create(form, user_id: int) -> V2Lead:
    name = normalize_name(form.get("nome"))[:255]
    if not name:
        raise Refused("Informe o nome do potencial franqueado.")
    phone = clean_phone(form.get("telefone"))
    if not phone:
        raise Refused("Telefone inválido: use DDD + número (10 ou 11 dígitos).")
    raw_email = (form.get("email") or "").strip()
    email = normalize_email(raw_email)
    if raw_email and not email:
        raise Refused("E-mail inválido.")
    category = form.get("categoria", "")
    if category not in CATEGORIES:
        raise Refused("Escolha a categoria do lead (inbound ou outbound).")
    same = V2Lead.query.filter_by(phone=phone).first()
    if same is not None:
        raise Refused(f"Esse telefone já é do lead {same.name} (#{same.id}).")
    sdr_id = user_id
    if is_team() and form.get("sdr"):
        sdr_id = _user_id(form.get("sdr")) or user_id
    now = now_br()
    lead = V2Lead(name=name, phone=phone, email=email, category=category,
                  origin=" ".join((form.get("origem") or "Cadastro manual").split())[:120], sdr_id=sdr_id,
                  sdr_stage="novo", sdr_stage_at=now, created_at=now, created_by=user_id, updated_at=now)
    db.session.add(lead)
    db.session.flush()
    _log(lead, "criado", funnel="sdr", to_stage="novo", text=f"Criado à mão · origem {lead.origin}",
         user_id=user_id, at=now)
    db.session.commit()
    return lead


def _user_id(value) -> int | None:
    try:
        user = db.session.get(User, int(value))
    except (TypeError, ValueError):
        return None
    return user.id if user is not None and user.active else None


@dataclass
class BaseOption:
    base: Base
    contacts: int
    in_crm: int

    @property
    def missing(self) -> int:
        return max(self.contacts - self.in_crm, 0)


def base_options() -> list[BaseOption]:
    """Bases do sistema e quantos contatos de cada uma já estão no CRM."""
    totals = dict(db.session.query(Contact.base_id, func.count(Contact.id)).group_by(Contact.base_id).all())
    in_crm = dict(db.session.query(V2Lead.base_id, func.count(V2Lead.id))
                  .filter(V2Lead.contact_id.isnot(None)).group_by(V2Lead.base_id).all())
    return [BaseOption(b, totals.get(b.id, 0), in_crm.get(b.id, 0)) for b in Base.query.order_by(Base.name).all()]


def import_base(base_id, sdr_value, user_id: int) -> tuple[int, int]:
    """Traz para o CRM, em Lead novo, os contatos da base que ainda não estão nele. Devolve (trazidos, faltando).
    Lê a tabela de contatos do sistema atual; não muda nada nela."""
    try:
        base = db.session.get(Base, int(base_id))
    except (TypeError, ValueError):
        base = None
    if base is None:
        raise Refused("Escolha a base.")
    sdr_id = _user_id(sdr_value) if sdr_value else None
    taken = select(V2Lead.contact_id).where(V2Lead.contact_id.isnot(None))
    pending = Contact.query.filter(Contact.base_id == base.id, Contact.id.notin_(taken)).order_by(Contact.id)
    total = pending.count()
    now = now_br()
    origin = (base.name if base.name.lower().startswith("base") else f"Base {base.name}")[:120]
    leads = []
    for contact in pending.limit(MAX_IMPORT).all():
        leads.append(V2Lead(name=contact.full_name[:255], phone=contact.phone, email=contact.email,
                            category="outbound", origin=origin, base_id=base.id,
                            contact_id=contact.id, sdr_id=sdr_id, sdr_stage="novo", sdr_stage_at=now,
                            created_at=now, created_by=user_id, updated_at=now))
    db.session.add_all(leads)
    db.session.flush()
    for lead in leads:
        _log(lead, "criado", funnel="sdr", to_stage="novo", text=f"Veio da base {base.name}", user_id=user_id, at=now)
    db.session.commit()
    return len(leads), total - len(leads)


def update_data(lead: V2Lead, form, user_id: int) -> list[str]:
    """Dados do potencial franqueado. Cada campo alterado fica no registro (de → para)."""
    changes, labels = [], {"name": "Nome", "phone": "Telefone", "email": "E-mail", "category": "Categoria",
                           "origin": "Origem"}
    name = normalize_name(form.get("nome"))[:255]
    if not name:
        raise Refused("Informe o nome do potencial franqueado.")
    phone = clean_phone(form.get("telefone"))
    if not phone:
        raise Refused("Telefone inválido: use DDD + número (10 ou 11 dígitos).")
    raw_email = (form.get("email") or "").strip()
    email = normalize_email(raw_email)
    if raw_email and not email:
        raise Refused("E-mail inválido.")
    category = form.get("categoria", lead.category)
    if category not in CATEGORIES:
        raise Refused("Escolha a categoria do lead (inbound ou outbound).")
    origin = " ".join((form.get("origem") or lead.origin or "").split())[:120] or lead.origin
    if phone != lead.phone and V2Lead.query.filter(V2Lead.phone == phone, V2Lead.id != lead.id).first():
        raise Refused("Esse telefone já é de outro lead.")
    for attr, value in (("name", name), ("phone", phone), ("email", email), ("category", category),
                        ("origin", origin)):
        old = getattr(lead, attr)
        if old != value:
            changes.append(f"{labels[attr]}: {old or '—'} → {value or '—'}")
            setattr(lead, attr, value)
    if changes:
        lead.updated_at = now_br()
        _log(lead, "dados", text="; ".join(changes), user_id=user_id)
        db.session.commit()
    return changes


def set_owner(lead: V2Lead, role: str, value, user_id: int) -> bool:
    """Troca o SDR ou o closer responsável (só o time). Reunião pendente acompanha o novo closer."""
    new_id = _user_id(value) if value else None
    attr = "sdr_id" if role == "sdr" else "closer_id"
    if role not in ("sdr", "closer") or getattr(lead, attr) == new_id:
        return False
    names = people()
    old = names.get(getattr(lead, attr))
    new = names.get(new_id)
    setattr(lead, attr, new_id)
    if role == "closer" and new_id:
        for meeting in V2Meeting.query.filter_by(lead_id=lead.id, status="agendada"):
            meeting.closer_id = new_id
    label = "SDR" if role == "sdr" else "Closer"
    _log(lead, "responsavel", text=f"{label}: {old.display_name if old else '—'} → "
                                   f"{new.display_name if new else '—'}", user_id=user_id)
    lead.updated_at = now_br()
    db.session.commit()
    return True


def add_note(lead: V2Lead, text: str, user_id: int) -> None:
    text = (text or "").strip()[:MAX_NOTE]
    if not text:
        raise Refused("Escreva a anotação.")
    _log(lead, "nota", text=text, user_id=user_id)
    lead.updated_at = now_br()
    db.session.commit()


# ------------------------------------------------------------------ funil de prospecção (SDR)

def open_meeting(lead: V2Lead) -> V2Meeting | None:
    return V2Meeting.query.filter_by(lead_id=lead.id, status="agendada").order_by(V2Meeting.id.desc()).first()


def last_meeting(lead: V2Lead) -> V2Meeting | None:
    return V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id.desc()).first()


def sdr_targets(lead: V2Lead) -> list[tuple[str, str]]:
    """Etapas para onde o SDR pode mandar o lead agora (Reunião agendada é só pelo agendamento)."""
    stage = lead.sdr_stage
    if stage == "novo":
        return [("tentativa", SDR_LABEL["tentativa"])]
    if stage == "reuniao":
        meeting = open_meeting(lead)
        if meeting is None or meeting.starts_at <= now_br():
            return []  # reunião já começou (só o closer registra) ou já teve resultado (ganho do SDR)
        return [("reagendar", SDR_LABEL["reagendar"]), ("perdido", SDR_LABEL["perdido"])]
    return [(k, v) for k, v in SDR_STAGES if k not in ("novo", "reuniao", stage)]


def move_sdr(lead: V2Lead, to: str, user_id: int, reason: str = "", note: str = "") -> None:
    if to not in SDR_LABEL:
        raise Refused("Etapa desconhecida.")
    if to == "reuniao":
        raise Refused("Para ir para Reunião agendada, use Agendar reunião (data, hora e closer).")
    if to not in dict(sdr_targets(lead)):
        if lead.sdr_stage == "novo":
            raise Refused("De Lead novo o lead só vai para Tentativa de contato.")
        if lead.sdr_stage == "reuniao":
            raise Refused("A reunião já começou ou já teve resultado: só o closer registra o que aconteceu.")
        raise Refused("O lead não pode ir para essa etapa agora.")
    if to == "perdido":
        if reason not in SDR_LOST:
            raise Refused("Escolha o motivo da perda.")
        lead.lost_reason = reason
    text = f"Motivo: {reason}" if to == "perdido" else None
    if note.strip():
        text = f"{text} · {note.strip()[:MAX_NOTE]}" if text else note.strip()[:MAX_NOTE]
    now = now_br()
    if lead.sdr_stage == "reuniao":
        meeting = open_meeting(lead)
        meeting.status, meeting.result_at, meeting.result_by = "cancelada", now, user_id
        _log(lead, "resultado", funnel="vendas", text=f"Reunião de {meeting.starts_at:%d/%m %H:%M} cancelada "
                                                     f"pelo SDR ({SDR_LABEL[to]})", user_id=user_id, at=now)
        _set_sales(lead, None, user_id, "Saiu do funil de vendas (reunião cancelada)", now)
    _set_sdr(lead, to, user_id, text, now)
    db.session.commit()


def schedule(lead: V2Lead, form, user_id: int) -> V2Meeting:
    """Agenda a reunião: ganho do SDR. O lead vai para Reunião agendada nos dois funis."""
    if lead.sdr_stage in ("novo", "perdido") or open_meeting(lead) is not None:
        raise Refused("Só dá para agendar a partir de Tentativa de contato, Retorno de contato ou Reagendar.")
    if lead.sales_stage and lead.sales_stage != "reuniao":
        raise Refused("O lead já está no funil de vendas.")
    when = parse_when(form.get("quando"))
    if when is None:
        raise Refused("Informe a data e a hora da reunião.")
    if when <= now_br():
        raise Refused("A reunião precisa ser no futuro.")
    closer_id = _user_id(form.get("closer"))
    if closer_id is None:
        raise Refused("Escolha o closer da reunião.")
    mode = form.get("tipo", "")
    if mode not in MODES:
        raise Refused("Escolha o tipo de reunião (online ou presencial).")
    link = (form.get("link") or "").strip()
    if mode == "online" and not link.startswith("https://"):
        raise Refused("Reunião online: cole o link da sala (começando com https://).")
    email = normalize_email(form.get("email")) if form.get("email") else lead.email
    if not email:
        raise Refused("Para agendar, informe um e-mail válido do potencial franqueado.")
    now = now_br()
    if email != lead.email:
        _log(lead, "dados", text=f"E-mail: {lead.email or '—'} → {email}", user_id=user_id, at=now)
        lead.email = email
    again = V2Meeting.query.filter_by(lead_id=lead.id).count() > 0
    meeting = V2Meeting(lead_id=lead.id, sdr_id=lead.sdr_id or user_id, closer_id=closer_id, starts_at=when,
                        mode=mode, link=link[:500] if mode == "online" else None, rescheduled=again,
                        status="agendada", created_at=now, created_by=user_id)
    db.session.add(meeting)
    if lead.sdr_id is None:
        lead.sdr_id = user_id
    lead.closer_id = closer_id
    closer = db.session.get(User, closer_id)
    what = "Reunião reagendada" if again else "Reunião agendada"
    _log(lead, "reuniao", funnel="sdr", text=f"{what} para {when:%d/%m/%Y %H:%M} com {closer.display_name} "
                                            f"({MODES[mode].lower()})", user_id=user_id, at=now)
    _set_sdr(lead, "reuniao", user_id, "Ganho do SDR: reunião agendada", now)
    if lead.sales_stage != "reuniao":
        _set_sales(lead, "reuniao", user_id, f"Entrou no funil de vendas de {closer.display_name}", now)
    db.session.commit()
    return meeting


def parse_when(value) -> datetime | None:
    """Campo datetime-local (2026-12-20T14:30), no horário de Brasília."""
    try:
        return datetime.strptime(str(value or "")[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def can_record(meeting: V2Meeting) -> bool:
    return is_team() or meeting.closer_id == current_user.id


def record_result(meeting: V2Meeting, status: str, note: str, user_id: int) -> None:
    """Resultado da reunião, depois do horário de início: Compareceu ou No-show (do potencial franqueado ou do
    closer). No-show leva o lead de volta para Reagendar e o tira do funil de vendas."""
    if status not in RESULTS:
        raise Refused("Escolha o resultado da reunião.")
    if meeting.status != "agendada":
        raise Refused("Essa reunião já tem resultado.")
    now = now_br()
    if meeting.starts_at > now:
        raise Refused("A reunião ainda não começou: o resultado é registrado depois do horário de início.")
    lead = db.session.get(V2Lead, meeting.lead_id)
    meeting.status, meeting.result_at, meeting.result_by = status, now, user_id
    meeting.note = (note or "").strip()[:MAX_NOTE] or None
    text = f"Reunião de {meeting.starts_at:%d/%m %H:%M}: {MEETING_STATUS[status]}"
    if meeting.note:
        text += f" · {meeting.note}"
    _log(lead, "resultado", funnel="vendas", text=text, user_id=user_id, at=now)
    if status in NO_SHOW:
        _set_sdr(lead, "reagendar", user_id, MEETING_STATUS[status], now)
        _set_sales(lead, None, user_id, "Saiu do funil de vendas (no-show)", now)
    db.session.commit()


# ------------------------------------------------------------------ funil de vendas (closer)

def sales_targets(lead: V2Lead) -> list[tuple[str, str]]:
    if not lead.sales_stage:
        return []
    meeting = last_meeting(lead)
    if meeting is None or meeting.status != "compareceu":
        return []  # primeiro o resultado da reunião
    return [(k, v) for k, v in SALES_STAGES if k != lead.sales_stage]


def move_sales(lead: V2Lead, to: str, user_id: int, reason: str = "", note: str = "") -> None:
    if to not in SALES_LABEL:
        raise Refused("Etapa desconhecida.")
    if not lead.sales_stage:
        raise Refused("O lead não está no funil de vendas.")
    if to not in dict(sales_targets(lead)):
        raise Refused("Registre que o potencial franqueado compareceu à reunião antes de mover no funil de vendas.")
    if to == "perda":
        if reason not in SALES_LOST:
            raise Refused("Escolha o motivo da perda.")
        lead.sales_lost_reason = reason
    text = f"Motivo: {reason}" if to == "perda" else None
    if note.strip():
        text = f"{text} · {note.strip()[:MAX_NOTE]}" if text else note.strip()[:MAX_NOTE]
    _set_sales(lead, to, user_id, text)
    db.session.commit()


# ------------------------------------------------------------------ telas

def events(lead: V2Lead) -> list[V2LeadEvent]:
    return V2LeadEvent.query.filter_by(lead_id=lead.id).order_by(V2LeadEvent.at.desc(), V2LeadEvent.id.desc()).all()


def stage_times(lead: V2Lead, funnel: str) -> list[dict]:
    """Tempo em cada etapa de um funil, pelo registro (informação do líder e do admin)."""
    rows = (V2LeadEvent.query.filter_by(lead_id=lead.id, funnel=funnel)
            .filter(V2LeadEvent.kind.in_(("criado", "etapa"))).order_by(V2LeadEvent.at, V2LeadEvent.id).all())
    labels = SDR_LABEL if funnel == "sdr" else SALES_LABEL
    out, now = [], now_br()
    for i, row in enumerate(rows):
        if not row.to_stage:
            continue
        end = rows[i + 1].at if i + 1 < len(rows) else now
        out.append({"stage": labels.get(row.to_stage, row.to_stage), "start": row.at, "days": (end - row.at).days,
                    "hours": int((end - row.at).total_seconds() // 3600), "current": i + 1 == len(rows)})
    return out


@dataclass
class Column:
    key: str
    label: str
    leads: list = field(default_factory=list)
    count: int = 0


MAX_CARDS = 60


def board(funnel: str, owner_id: int | None = None, search: str = "") -> list[Column]:
    """Colunas de um funil com os leads que a pessoa vê (filtro por responsável e busca por nome ou telefone)."""
    stages = SDR_STAGES if funnel == "sdr" else SALES_STAGES
    attr = V2Lead.sdr_stage if funnel == "sdr" else V2Lead.sales_stage
    owner_col = V2Lead.sdr_id if funnel == "sdr" else V2Lead.closer_id
    query = visible().filter(attr.isnot(None))
    if owner_id:
        query = query.filter(owner_col == owner_id)
    query = search_filter(query, search)
    counts = dict(query.with_entities(attr, func.count(V2Lead.id)).group_by(attr).all())
    since = V2Lead.sdr_stage_at if funnel == "sdr" else V2Lead.sales_stage_at
    columns = []
    for key, label in stages:
        rows = query.filter(attr == key).order_by(since.asc() if key == "novo" else since.desc()).limit(MAX_CARDS)
        columns.append(Column(key, label, rows.all(), counts.get(key, 0)))
    return columns


def search_filter(query, search: str):
    search = " ".join((search or "").split())[:80]
    if not search:
        return query
    digits = re.sub(r"\D", "", search)
    terms = [V2Lead.name.ilike(f"%{search}%")]
    if len(digits) >= 4:
        terms.append(V2Lead.phone.like(f"%{digits.lstrip('0')}%"))
    return query.filter(or_(*terms))


def leads_page(stage: str = "", owner_id: int | None = None, search: str = "", page: int = 1, per_page: int = 50):
    query = visible()
    if stage in SDR_LABEL:
        query = query.filter(V2Lead.sdr_stage == stage)
    if owner_id:
        query = query.filter(V2Lead.sdr_id == owner_id)
    query = search_filter(query, search)
    total = query.count()
    rows = query.order_by(V2Lead.updated_at.desc(), V2Lead.id.desc()).offset((page - 1) * per_page).limit(per_page)
    return rows.all(), total


def meetings_by_lead(lead_ids) -> dict[int, V2Meeting]:
    """Reunião em aberto de cada lead (cards de Reunião agendada)."""
    if not lead_ids:
        return {}
    rows = V2Meeting.query.filter(V2Meeting.lead_id.in_(list(lead_ids)), V2Meeting.status == "agendada").all()
    return {m.lead_id: m for m in rows}


# ------------------------------------------------------------------ métricas (reuniões e no-show)

@dataclass
class Rates:
    scheduled: int = 0  # 1ª reunião criada no período (ganho do SDR)
    rescheduled: int = 0  # reuniões criadas para quem já tinha tido reunião
    booked: int = 0  # reuniões marcadas para o período (sem as canceladas)
    held: int = 0  # compareceu
    noshow_lead: int = 0
    noshow_closer: int = 0
    canceled: int = 0
    to_record: int = 0  # já passou do horário e ninguém registrou

    @property
    def noshow(self) -> int:
        return self.noshow_lead + self.noshow_closer

    @property
    def show_rate(self) -> float | None:
        done = self.held + self.noshow
        return self.held / done if done else None

    @property
    def noshow_rate(self) -> float | None:
        done = self.held + self.noshow
        return self.noshow / done if done else None


def month_bounds(month: date) -> tuple[datetime, datetime]:
    start = datetime(month.year, month.month, 1)
    return start, datetime.combine(month_end(month), datetime.min.time()) + timedelta(days=1)


def _meetings_query():
    query = V2Meeting.query
    if is_team():
        return query
    return query.filter(or_(V2Meeting.sdr_id == current_user.id, V2Meeting.closer_id == current_user.id))


def rates(month: date, attr: str | None = None) -> tuple[Rates, dict[int, Rates]]:
    """(total, por pessoa) do mês. attr = "sdr_id" ou "closer_id" para a quebra por pessoa."""
    start, end = month_bounds(month)
    now = now_br()
    total, per = Rates(), {}

    def bucket(meeting):
        key = getattr(meeting, attr) if attr else None
        return per.setdefault(key, Rates()) if attr else None

    for m in _meetings_query().filter(V2Meeting.created_at >= start, V2Meeting.created_at < end):
        for target in (total, bucket(m)):
            if target is None:
                continue
            if m.rescheduled:
                target.rescheduled += 1
            else:
                target.scheduled += 1
    for m in _meetings_query().filter(V2Meeting.starts_at >= start, V2Meeting.starts_at < end):
        for target in (total, bucket(m)):
            if target is None:
                continue
            if m.status == "cancelada":
                target.canceled += 1
                continue
            target.booked += 1
            if m.status == "compareceu":
                target.held += 1
            elif m.status == "noshow_lead":
                target.noshow_lead += 1
            elif m.status == "noshow_closer":
                target.noshow_closer += 1
            elif m.starts_at <= now:
                target.to_record += 1
    return total, per


def stage_counts(funnel: str) -> list[tuple[str, str, int]]:
    stages = SDR_STAGES if funnel == "sdr" else SALES_STAGES
    attr = V2Lead.sdr_stage if funnel == "sdr" else V2Lead.sales_stage
    counts = dict(visible().filter(attr.isnot(None)).with_entities(attr, func.count(V2Lead.id)).group_by(attr).all())
    return [(k, label, counts.get(k, 0)) for k, label in stages]


def won_in(month: date) -> int:
    """Contratos (Ganho no funil de vendas) no mês, pelo registro."""
    start, end = month_bounds(month)
    query = (V2LeadEvent.query.filter(V2LeadEvent.kind == "etapa", V2LeadEvent.funnel == "vendas",
                                      V2LeadEvent.to_stage == "ganho", V2LeadEvent.at >= start, V2LeadEvent.at < end))
    if not is_team():
        query = query.join(V2Lead, V2Lead.id == V2LeadEvent.lead_id).filter(V2Lead.closer_id == current_user.id)
    return query.count()


def created_in(month: date) -> int:
    start, end = month_bounds(month)
    return visible().filter(V2Lead.created_at >= start, V2Lead.created_at < end).count()


def meeting_lists() -> dict:
    """Reuniões para registrar (já começaram), as próximas e as últimas com resultado."""
    now = now_br()
    base = _meetings_query()
    return {
        "to_record": base.filter(V2Meeting.status == "agendada", V2Meeting.starts_at <= now)
        .order_by(V2Meeting.starts_at).limit(100).all(),
        "upcoming": base.filter(V2Meeting.status == "agendada", V2Meeting.starts_at > now)
        .order_by(V2Meeting.starts_at).limit(100).all(),
        "done": base.filter(V2Meeting.status != "agendada").order_by(V2Meeting.id.desc()).limit(50).all(),
    }


def leads_by_id(ids) -> dict[int, V2Lead]:
    ids = list({i for i in ids if i})
    return {lead.id: lead for lead in V2Lead.query.filter(V2Lead.id.in_(ids)).all()} if ids else {}

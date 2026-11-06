"""Métricas de WhatsApp (mensagens), no mesmo espírito das de ligação.

Conta as atividades concluídas do Pipedrive cujo tipo está marcado como WhatsApp e os
"WhatsApp feito" registrados na Fila (creditados ao usuário do Pipedrive de quem registrou).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select

from .models import Activity, ActivityUpload, PipedriveActivity, PipedriveUser, User, db
from .pipedrive import brasilia_day_range_utc, to_brasilia

CHANNEL = "whatsapp"
MANUAL_PREFIX = "manual:"


@dataclass
class Message:
    owner_id: int | None
    when: datetime | None  # horário de Brasília (None nos registros manuais: só a data)
    day: date
    person: object  # id da pessoa no Pipedrive, ou telefone nos registros manuais
    manual: bool = False


@dataclass
class SenderRow:
    owner_id: int | None
    name: str
    total: int = 0
    people: set = field(default_factory=set)
    days: set = field(default_factory=set)
    last: datetime | None = None
    overall_avg: float | None = None


@dataclass
class MessageStats:
    start: date
    end: date
    total: int = 0
    manual: int = 0
    people: int = 0
    by_sdr: list = field(default_factory=list)
    by_day: list = field(default_factory=list)  # (dia, mensagens)
    by_hour: list = field(default_factory=list)  # (hora, mensagens)

    @property
    def max_day(self) -> int:
        return max((n for _, n in self.by_day), default=0)

    @property
    def max_hour(self) -> int:
        return max((n for _, n in self.by_hour), default=0)

    @property
    def best_hour(self):
        return max(self.by_hour, key=lambda h: h[1], default=None)


def _manual_owner_map() -> dict[int, int | None]:
    """Usuário do sistema -> usuário do Pipedrive (para creditar os registros manuais da Fila)."""
    from .fila_views import pd_user_of

    return {u.id: (p.id if (p := pd_user_of(u)) else None) for u in User.query.all()}


def messages(start: date, end: date, owner_ids=None) -> list[Message]:
    begin, finish = brasilia_day_range_utc(start, end)
    result = []
    query = select(PipedriveActivity.owner_id, PipedriveActivity.occurred_at, PipedriveActivity.person_id).where(
        PipedriveActivity.channel == CHANNEL, PipedriveActivity.done.is_(True),
        PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)
    if owner_ids:
        query = query.where(PipedriveActivity.owner_id.in_(owner_ids))
    for owner, occurred, person in db.session.execute(query):
        local = to_brasilia(occurred)
        result.append(Message(owner, local, local.date(), person))
    owners = None
    for uploaded_by, day, phone in db.session.execute(
            select(ActivityUpload.uploaded_by_id, Activity.contact_date, Activity.phone)
            .join(ActivityUpload, ActivityUpload.id == Activity.upload_id)
            .where(Activity.channel == CHANNEL, ActivityUpload.file_hash.startswith(MANUAL_PREFIX),
                   Activity.contact_date >= start, Activity.contact_date <= end)):
        owners = owners if owners is not None else _manual_owner_map()
        owner = owners.get(uploaded_by)
        if owner_ids and owner not in owner_ids:
            continue
        result.append(Message(owner, None, day, phone, manual=True))
    return result


def overall_daily_average(owner_ids) -> dict:
    """Média geral de mensagens por dia de cada SDR (todo o histórico, só os dias em que mandou)."""
    days, totals = defaultdict(set), defaultdict(int)
    for message in messages(date(2000, 1, 1), date.today() + timedelta(days=1), owner_ids or None):
        totals[message.owner_id] += 1
        days[message.owner_id].add(message.day)
    return {o: totals[o] / len(days[o]) for o in totals if days[o]}


def message_stats(start: date, end: date, owner_ids=None) -> MessageStats:
    stats = MessageStats(start=start, end=end)
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    rows: dict = {}
    per_day, per_hour, people = defaultdict(int), defaultdict(int), set()
    for message in messages(start, end, owner_ids):
        stats.total += 1
        stats.manual += message.manual
        row = rows.get(message.owner_id)
        if row is None:
            row = rows[message.owner_id] = SenderRow(message.owner_id, names.get(message.owner_id, "Sem dono"))
        row.total += 1
        row.days.add(message.day)
        if message.person:
            row.people.add(message.person)
            people.add(message.person)
        moment = message.when or datetime.combine(message.day, datetime.min.time())
        row.last = max(row.last, moment) if row.last else moment
        per_day[message.day] += 1
        if message.when:
            per_hour[message.when.hour] += 1
    stats.people = len(people)
    stats.by_sdr = sorted(rows.values(), key=lambda r: (-r.total, r.name))
    averages = overall_daily_average([r.owner_id for r in stats.by_sdr if r.owner_id])
    for row in stats.by_sdr:
        row.overall_avg = averages.get(row.owner_id)
    day = start
    while day <= end:
        stats.by_day.append((day, per_day.get(day, 0)))
        day += timedelta(days=1)
    stats.by_hour = sorted(per_hour.items())
    return stats


def messages_by_owner_day(start: date, end: date, owner_ids=None) -> dict[tuple, int]:
    """{(dono, dia): mensagens} — para as metas (mês e visão do dia)."""
    counts = defaultdict(int)
    for message in messages(start, end, owner_ids):
        counts[(message.owner_id, message.day)] += 1
    return counts

"""Métricas de ligação a partir do espelho do Pipedrive (sempre recalculadas dos dados brutos)."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select

from .models import PipedriveActivity, PipedriveUser, db
from .normalize import BRASILIA_OFFSET
from .pipedrive import brasilia_day_range_utc, to_brasilia

NO_REASON = "Sem motivo no título"


def reason_label(reason: str | None) -> str:
    """Motivo para o relatório: "Atendida por menos de 1 min (5s)" (gravado antes) vira um motivo só."""
    if not reason:
        return NO_REASON
    from .pipedrive import clean_reason

    reason = clean_reason(reason) or NO_REASON
    if reason.startswith("Atendida por menos de") and reason.endswith(")") and " (" in reason:
        return reason.rsplit(" (", 1)[0]
    return reason


@dataclass
class SdrRow:
    owner_id: int | None
    name: str
    total: int = 0
    answered: int = 0
    talk_seconds: int = 0
    days: set = field(default_factory=set)
    last_call: object = None
    overall_avg: float | None = None  # média geral: ligações ÷ dias em que ligou, em todo o histórico
    canceled: int = 0  # o próprio SDR desligou antes de atenderem ("Cancelada" no título da telefonia)
    person_days: set = field(default_factory=set)  # (dia, pessoa): pessoas diferentes trabalhadas por dia

    @property
    def rate(self) -> float:
        return 100.0 * self.answered / self.total if self.total else 0.0

    @property
    def per_day(self) -> float:
        return self.total / len(self.days) if self.days else 0.0

    @property
    def people_per_day(self) -> float:
        return len(self.person_days) / len(self.days) if self.days else 0.0

    @property
    def performance(self) -> float:
        """Desempenho = eficácia × eficiência: taxa de atendimento × ligações por dia, ou seja, conversas
        (atendidas) por dia em que ligou."""
        return self.answered / len(self.days) if self.days else 0.0

    @property
    def canceled_rate(self) -> float:
        return 100.0 * self.canceled / self.total if self.total else 0.0


@dataclass
class CallStats:
    start: date
    end: date
    total: int = 0
    answered: int = 0
    not_answered: int = 0
    unclassified: int = 0
    talk_seconds: int = 0
    people: int = 0
    canceled: int = 0
    redials: int = 0  # rediscagens em até 2 min, que não entram nas ligações
    by_sdr: list = field(default_factory=list)
    by_day: list = field(default_factory=list)  # (dia, atendidas, não atendidas, sem classificação)
    by_hour: list = field(default_factory=list)  # (hora, total, atendidas, taxa)
    reasons: list = field(default_factory=list)  # (motivo, quantidade)

    @property
    def rate(self) -> float:
        return 100.0 * self.answered / self.total if self.total else 0.0

    @property
    def avg_talk(self) -> int:
        return round(self.talk_seconds / self.answered) if self.answered else 0

    @property
    def max_day(self) -> int:
        return max((a + n + u for _, a, n, u in self.by_day), default=0)

    @property
    def best_hour(self):
        """Faixa com melhor taxa de atendimento, ignorando horas com pouquíssimas ligações."""
        candidates = [h for h in self.by_hour if h[1] >= 5]
        return max(candidates, key=lambda h: (h[3], h[1]), default=None)


def calls_query(start: date, end: date, owner_ids=None):
    begin, finish = brasilia_day_range_utc(start, end)
    query = (select(PipedriveActivity)
             .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
                    PipedriveActivity.redial.is_(False),
                    PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)
             .order_by(PipedriveActivity.occurred_at))
    if owner_ids:
        query = query.where(PipedriveActivity.owner_id.in_(owner_ids))
    return query


def redial_count(start: date, end: date, owner_ids=None) -> int:
    """Rediscagens no período: tentativas que não entram nas ligações (a seguinte, em até 2 min, conta)."""
    begin, finish = brasilia_day_range_utc(start, end)
    query = select(func.count()).where(
        PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True), PipedriveActivity.redial.is_(True),
        PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)
    if owner_ids:
        query = query.where(PipedriveActivity.owner_id.in_(owner_ids))
    return db.session.scalar(query) or 0


def owner_names() -> dict[int, str]:
    return {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}


def overall_daily_average(owner_ids) -> dict:
    """Média geral de ligações por dia de cada SDR (todo o histórico, só os dias em que ligou).
    Não depende do período filtrado na tela."""
    owner_ids = [o for o in owner_ids if o is not None]
    if not owner_ids:
        return {}
    hours = int(BRASILIA_OFFSET.total_seconds() // 3600)  # dia no horário de Brasília
    if db.engine.dialect.name == "sqlite":
        day = func.date(PipedriveActivity.occurred_at, f"{hours} hours")
    else:
        day = func.date(PipedriveActivity.occurred_at + BRASILIA_OFFSET)
    rows = db.session.execute(
        select(PipedriveActivity.owner_id, func.count(), func.count(func.distinct(day)))
        .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
               PipedriveActivity.redial.is_(False),
               PipedriveActivity.occurred_at.isnot(None), PipedriveActivity.owner_id.in_(owner_ids))
        .group_by(PipedriveActivity.owner_id))
    return {owner: total / days for owner, total, days in rows if days}


def call_stats(start: date, end: date, owner_ids=None) -> CallStats:
    stats = CallStats(start=start, end=end)
    names = owner_names()
    sdrs: dict = {}
    days = defaultdict(lambda: [0, 0, 0])
    hours = defaultdict(lambda: [0, 0])
    reasons = Counter()
    people = set()

    for call in db.session.scalars(calls_query(start, end, owner_ids)):
        local = to_brasilia(call.occurred_at)
        stats.total += 1
        sdr = sdrs.get(call.owner_id)
        if sdr is None:
            sdr = sdrs[call.owner_id] = SdrRow(call.owner_id, names.get(call.owner_id, "Sem dono"))
        sdr.total += 1
        sdr.days.add(local.date())
        sdr.last_call = local
        hours[local.hour][0] += 1
        if call.person_id:
            people.add(call.person_id)
            sdr.person_days.add((local.date(), call.person_id))
        if call.result == "atendida":
            stats.answered += 1
            sdr.answered += 1
            hours[local.hour][1] += 1
            days[local.date()][0] += 1
            seconds = call.duration_seconds or 0
            stats.talk_seconds += seconds
            sdr.talk_seconds += seconds
        elif call.result == "nao_atendida":
            stats.not_answered += 1
            days[local.date()][1] += 1
            label = reason_label(call.reason)
            reasons[label] += 1
            if label.lower().startswith("cancelad"):
                stats.canceled += 1
                sdr.canceled += 1
        else:
            stats.unclassified += 1
            days[local.date()][2] += 1

    stats.people = len(people)
    stats.redials = redial_count(start, end, owner_ids)
    stats.by_sdr = sorted(sdrs.values(), key=lambda s: (-s.total, s.name))
    averages = overall_daily_average(list(sdrs))
    for sdr in stats.by_sdr:
        sdr.overall_avg = averages.get(sdr.owner_id)
    day = start
    while day <= end:
        stats.by_day.append((day, *days.get(day, (0, 0, 0))))
        day += timedelta(days=1)
    stats.by_hour = [(h, total, ans, 100.0 * ans / total if total else 0.0)
                     for h, (total, ans) in sorted(hours.items())]
    stats.reasons = reasons.most_common(12)
    return stats


@dataclass
class DayActivity:
    day: date
    owner_id: int | None
    name: str
    calls: int = 0
    answered: int = 0
    talk_seconds: int = 0
    messages: int = 0
    meetings: int = 0  # reuniões agendadas
    held: int = 0  # reuniões realizadas (a meta)
    noshow: int = 0  # no-shows (caiu em "Reagendar")

    @property
    def rate(self) -> float | None:
        return 100.0 * self.answered / self.calls if self.calls else None


def daily_activity(start: date, end: date, owner_ids=None) -> list[DayActivity]:
    """Atividade de cada SDR em cada dia do período (dia mais recente primeiro): ligações, atendidas,
    tempo falado, mensagens de WhatsApp e reuniões agendadas."""
    from .goals import held_dates, hidden_owner_ids, noshow_dates, scheduled_dates
    from .message_metrics import messages_by_owner_day
    from .pipedrive import milestone_stage

    hidden = hidden_owner_ids(start, end)
    rows: dict[tuple, DayActivity] = {}
    names = owner_names()

    def row(owner, day):
        if (owner, day) not in rows:
            rows[(owner, day)] = DayActivity(day, owner, names.get(owner, "Sem dono") if owner else "Sem dono")
        return rows[(owner, day)]

    query = calls_query(start, end, owner_ids).with_only_columns(
        PipedriveActivity.owner_id, PipedriveActivity.occurred_at, PipedriveActivity.result,
        PipedriveActivity.duration_seconds)
    for owner, occurred, result, seconds in db.session.execute(query):
        item = row(owner, to_brasilia(occurred).date())
        item.calls += 1
        if result == "atendida":
            item.answered += 1
            item.talk_seconds += seconds or 0
    for (owner, day), count in messages_by_owner_day(start, end, owner_ids).items():
        if owner not in hidden:
            row(owner, day).messages += count
    begin, finish = brasilia_day_range_utc(start, end)
    for when, owner in scheduled_dates(start, end).values():
        if begin <= when < finish and (not owner_ids or owner in owner_ids) and owner not in hidden:
            row(owner, to_brasilia(when).date()).meetings += 1
    for when, owner in held_dates().values():
        if begin <= when < finish and (not owner_ids or owner in owner_ids) and owner not in hidden:
            row(owner, to_brasilia(when).date()).held += 1
    for when, owner in noshow_dates(end).values():
        if begin <= when < finish and (not owner_ids or owner in owner_ids) and owner not in hidden:
            row(owner, to_brasilia(when).date()).noshow += 1
    return sorted(rows.values(), key=lambda r: (-r.day.toordinal(), r.name.lower()))

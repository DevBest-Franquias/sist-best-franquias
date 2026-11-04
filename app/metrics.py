"""Consultas de contagem: % trabalhado por canal, histórico e tempo de abordagem."""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import and_, case, func, or_, select

from .models import CHANNELS, Activity, Base, Contact, db


def match_condition():
    """Regra de "join" entre atividade e contato.

    Casa pelo telefone; se a atividade não tiver telefone válido (ex.: envio de
    e-mail marketing só com endereço), casa pelo e-mail.
    """
    return or_(
        Activity.phone == Contact.phone,
        and_(Activity.phone.is_(None), Contact.email.is_not(None), Activity.email == Contact.email),
    )


@dataclass
class Coverage:
    """Tempo para abordar a base inteira (pelo menos um contato com cada pessoa)."""

    status: str  # "nao_iniciada" | "em_andamento" | "concluida"
    start: date | None = None
    end: date | None = None
    days: int = 0  # dias corridos (concluída: total; em andamento: até hoje)
    pace: float = 0.0  # contatos novos por dia
    remaining_days: int | None = None  # previsão para concluir

    @property
    def label(self) -> str:
        if self.status == "nao_iniciada":
            return "Ainda não iniciada"
        if self.status == "concluida":
            return f"Concluída em {_days(self.days)}"
        text = f"Há {_days(self.days)}"
        if self.remaining_days is not None:
            text += f" · faltam ~{_days(self.remaining_days)}"
        return text


def _days(n: int) -> str:
    return f"{n} dia" if n == 1 else f"{n} dias"


def compute_coverage(first_dates: list[date], total: int, today: date | None = None) -> Coverage:
    today = today or date.today()
    if total == 0 or not first_dates:
        return Coverage(status="nao_iniciada")
    start = min(first_dates)
    reached = len(first_dates)
    if reached >= total:
        end = max(first_dates)
        days = (end - start).days + 1
        return Coverage(status="concluida", start=start, end=end, days=days, pace=reached / days)
    days = max((today - start).days + 1, 1)
    pace = reached / days
    remaining = math.ceil((total - reached) / pace) if pace else None
    return Coverage(status="em_andamento", start=start, days=days, pace=pace, remaining_days=remaining)


@dataclass
class BaseSummary:
    base: Base
    total: int = 0
    worked: dict[str, int] = field(default_factory=lambda: {ch: 0 for ch in CHANNELS})
    worked_any: int = 0
    activities: dict[str, int] = field(default_factory=lambda: {ch: 0 for ch in CHANNELS})
    coverage: Coverage = field(default_factory=lambda: Coverage(status="nao_iniciada"))
    coverage_by_channel: dict[str, Coverage] = field(default_factory=dict)

    def percent(self, channel: str | None = None) -> float:
        if not self.total:
            return 0.0
        worked = self.worked_any if channel is None else self.worked[channel]
        return 100.0 * worked / self.total


def base_summaries(base_ids: list[int] | None = None, today: date | None = None) -> list[BaseSummary]:
    bases_query = select(Base).order_by(Base.name)
    if base_ids is not None:
        bases_query = bases_query.where(Base.id.in_(base_ids))
    summaries = {b.id: BaseSummary(base=b) for b in db.session.scalars(bases_query)}
    if not summaries:
        return []
    ids = list(summaries)

    for base_id, total in db.session.execute(
        select(Contact.base_id, func.count(Contact.id)).where(Contact.base_id.in_(ids)).group_by(Contact.base_id)
    ):
        summaries[base_id].total = total

    # Uma linha por (base, contato, canal) com a data do primeiro contato
    first_any: dict[int, dict[int, date]] = defaultdict(dict)
    first_channel: dict[int, dict[str, list[date]]] = defaultdict(lambda: defaultdict(list))
    rows = db.session.execute(
        select(Contact.base_id, Contact.id, Activity.channel, func.count(Activity.id), func.min(Activity.contact_date))
        .select_from(Contact)
        .join(Activity, match_condition())
        .where(Contact.base_id.in_(ids))
        .group_by(Contact.base_id, Contact.id, Activity.channel)
    )
    for base_id, contact_id, channel, count, first in rows:
        s = summaries[base_id]
        if channel in s.worked:
            s.worked[channel] += 1
            s.activities[channel] += count
            first_channel[base_id][channel].append(first)
        current = first_any[base_id].get(contact_id)
        if current is None or first < current:
            first_any[base_id][contact_id] = first

    for base_id, s in summaries.items():
        s.worked_any = len(first_any[base_id])
        s.coverage = compute_coverage(list(first_any[base_id].values()), s.total, today)
        s.coverage_by_channel = {
            ch: compute_coverage(first_channel[base_id][ch], s.total, today) for ch in CHANNELS
        }
    return list(summaries.values())


def base_summary(base_id: int) -> BaseSummary | None:
    result = base_summaries([base_id])
    return result[0] if result else None


def contacts_query(base_id: int, search: str = "", statuses=(), ddds=(), contact_ids=None):
    """Contatos da base com a contagem de atividades por canal e o último contato."""
    counts = (
        select(
            Contact.id.label("contact_id"),
            *[
                func.coalesce(func.sum(case((Activity.channel == ch, 1), else_=0)), 0).label(ch)
                for ch in CHANNELS
            ],
            func.count(Activity.id).label("total"),
            func.max(Activity.contact_date).label("last_contact"),
        )
        .select_from(Contact)
        .outerjoin(Activity, match_condition())
        .where(Contact.base_id == base_id)
        .group_by(Contact.id)
        .subquery()
    )
    query = (
        select(Contact, *[counts.c[ch] for ch in CHANNELS], counts.c.total, counts.c.last_contact)
        .join(counts, counts.c.contact_id == Contact.id)
    )

    search = (search or "").strip()
    if search:
        digits = "".join(ch for ch in search if ch.isdigit())
        like = f"%{search.lower()}%"
        conditions = [func.lower(Contact.full_name).like(like), func.lower(Contact.email).like(like)]
        if digits:
            conditions.append(Contact.phone.like(f"%{digits}%"))
        query = query.where(or_(*conditions))

    # Filtros combinados: o contato precisa atender a todos os escolhidos
    statuses = {statuses} if isinstance(statuses, str) else set(statuses or ())
    if "nao_contatados" in statuses:
        query = query.where(counts.c.total == 0)
    if "contatados" in statuses:
        query = query.where(counts.c.total > 0)
    for channel in CHANNELS:
        if channel in statuses:
            query = query.where(counts.c[channel] == 0)  # ainda sem contato neste canal

    # DDD: qualquer um dos escolhidos
    ddds = [d for d in (ddds or ()) if d]
    if ddds:
        query = query.where(func.substr(Contact.phone, 1, 2).in_(ddds))

    # Prioridade (calculada fora do banco): só os contatos escolhidos
    if contact_ids is not None:
        query = query.where(Contact.id.in_(contact_ids or [0]))

    # Sempre em ordem alfabética
    query = query.order_by(func.lower(Contact.full_name), Contact.id)
    return query


def contact_history(contact: Contact) -> dict[str, list[tuple[date, int]]]:
    """Histórico do contato separado por canal: [(data, quantidade no dia)], mais recente primeiro."""
    rows = db.session.execute(
        select(Activity.channel, Activity.contact_date, func.count(Activity.id))
        .select_from(Contact)
        .join(Activity, match_condition())
        .where(Contact.id == contact.id)
        .group_by(Activity.channel, Activity.contact_date)
        .order_by(Activity.contact_date.desc())
    )
    history = {ch: [] for ch in CHANNELS}
    for channel, day, count in rows:
        history.setdefault(channel, []).append((day, count))
    return history


def ddd_counts(base_id: int) -> list[tuple[str, int]]:
    """DDDs presentes na base, com a quantidade de contatos de cada um."""
    ddd = func.substr(Contact.phone, 1, 2)
    return [(code, count) for code, count in db.session.execute(
        select(ddd, func.count(Contact.id)).where(Contact.base_id == base_id).group_by(ddd).order_by(ddd)
    )]

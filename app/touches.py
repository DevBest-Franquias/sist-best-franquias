"""Toques da cadência registrados no Pipedrive (T1, T2…): o que cada toque gerou.

O toque é uma atividade-marcador; o resultado é a ligação da API4COM feita para a mesma pessoa
depois do toque e antes do próximo (ou em até 7 dias)."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select

from .goals import milestone_dates
from .models import PipedriveActivity, PipedriveDeal, db
from .pipedrive import brasilia_day_range_utc, milestone_stage

WINDOW = timedelta(days=7)
EARLY = timedelta(hours=2)  # ligação feita pouco antes de marcar o toque também vale


@dataclass
class TouchRow:
    number: int
    total: int = 0
    with_call: int = 0
    answered: int = 0
    advanced: int = 0  # houve o toque seguinte
    meeting: int = 0  # a pessoa chegou na reunião depois do toque

    def pct(self, value: int) -> float | None:
        return 100.0 * value / self.total if self.total else None


@dataclass
class TouchStats:
    rows: list = field(default_factory=list)
    without_person: int = 0


def touch_stats(start: date, end: date, owner_ids=None) -> TouchStats:
    begin, finish = brasilia_day_range_utc(start, end)
    query = (select(PipedriveActivity).where(PipedriveActivity.touch_number.isnot(None),
                                             PipedriveActivity.done.is_(True),
                                             PipedriveActivity.occurred_at >= begin,
                                             PipedriveActivity.occurred_at < finish))
    if owner_ids:
        query = query.where(PipedriveActivity.owner_id.in_(owner_ids))
    touches = list(db.session.scalars(query))
    stats = TouchStats()
    if not touches:
        return stats
    people = {t.person_id for t in touches if t.person_id}
    # todos os toques e ligações dessas pessoas (para achar o próximo toque e o resultado)
    all_touches = defaultdict(list)
    calls = defaultdict(list)
    for activity in db.session.scalars(select(PipedriveActivity).where(
            PipedriveActivity.person_id.in_(people or {0}), PipedriveActivity.done.is_(True),
            PipedriveActivity.occurred_at.isnot(None))):
        if activity.touch_number:
            all_touches[activity.person_id].append(activity)
        elif activity.channel == "ligacao":
            calls[activity.person_id].append(activity)
    meetings = {}
    reached = milestone_dates(milestone_stage("reuniao"))
    if reached:
        for deal_id, person_id in db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                                     .where(PipedriveDeal.id.in_(list(reached)))):
            when = reached[deal_id][0]
            if person_id and (person_id not in meetings or when < meetings[person_id]):
                meetings[person_id] = when

    rows: dict[int, TouchRow] = {}
    for touch in touches:
        row = rows.setdefault(touch.touch_number, TouchRow(touch.touch_number))
        row.total += 1
        if not touch.person_id:
            stats.without_person += 1
            continue
        later = [t for t in all_touches[touch.person_id] if t.occurred_at > touch.occurred_at and t.id != touch.id]
        next_at = min((t.occurred_at for t in later), default=touch.occurred_at + WINDOW)
        window_end = min(next_at, touch.occurred_at + WINDOW)
        found = [c for c in calls[touch.person_id] if touch.occurred_at - EARLY <= c.occurred_at < window_end]
        if found:
            row.with_call += 1
            if any(c.result == "atendida" for c in found):
                row.answered += 1
        if any(t.touch_number > touch.touch_number for t in later):
            row.advanced += 1
        if touch.person_id in meetings and meetings[touch.person_id] >= touch.occurred_at - EARLY:
            row.meeting += 1
    stats.rows = [rows[n] for n in sorted(rows)]
    return stats

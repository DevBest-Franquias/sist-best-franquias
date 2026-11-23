"""Metas dos closers: vendas (negócios ganhos no funil dos closers) no mês, com a mesma lógica de
conformidade e de conta reversa das metas dos SDRs (vendas que faltam -> reuniões realizadas por dia)."""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select

from .goals import (
    PRIOR_SCHEDULED,
    RATE_DAYS,
    conformity_level,
    day_fraction,
    holidays,
    is_workday,
    month_end,
    month_start,
    now_br,
    today_br,
    workdays,
)
from .models import DealStatusChange, PipedriveActivity, PipedriveDeal, PipedriveUser, SalesGoal, db
from .pipedrive import brasilia_day_range_utc, milestone_stage
from .pipeline import closer_pipeline, deal_value, default_deal_value


@dataclass
class CloserPlan:
    owner_id: int
    name: str
    goal: int | None
    won: int = 0  # vendas no mês (a meta)
    won_value: float = 0.0
    held: int = 0  # reuniões realizadas no mês (recebidas dos SDRs)
    held_90: int = 0
    won_90: int = 0
    remaining: int = 0
    won_per_day: float | None = None
    held_per_day: float | None = None  # realizadas por dia que a meta pede, pela conversão
    conversion: float | None = None  # ganhos ÷ realizadas (90 dias, misturado com o time)
    expected_done: float | None = None

    @property
    def progress(self) -> float | None:
        return min(100.0, 100.0 * self.won / self.goal) if self.goal else None

    @property
    def progress_raw(self) -> float | None:
        return 100.0 * self.won / self.goal if self.goal else None

    @property
    def over(self) -> int:
        return max(self.won - self.goal, 0) if self.goal else 0

    @property
    def conformity(self) -> float | None:
        if self.expected_done is None or not self.goal:
            return None
        return 100.0 * self.won / self.expected_done if self.expected_done else (100.0 if self.won else None)

    @property
    def conformity_level(self) -> str | None:
        return conformity_level(self.conformity)


@dataclass
class ClosersPanel:
    month: date
    today: date
    pipeline: object
    is_current: bool
    is_future: bool
    workdays_total: int
    workdays_left: int
    workdays_passed: float
    rows: list = field(default_factory=list)
    team_conversion: float | None = None

    @property
    def goal_total(self) -> int:
        return sum(r.goal or 0 for r in self.rows)

    @property
    def won_total(self) -> int:
        return sum(r.won for r in self.rows)

    @property
    def won_value_total(self) -> float:
        return sum(r.won_value for r in self.rows)

    @property
    def held_total(self) -> int:
        return sum(r.held for r in self.rows)

    @property
    def remaining_total(self) -> int:
        return sum(r.remaining for r in self.rows)

    @property
    def progress(self) -> float | None:
        return min(100.0, 100.0 * self.won_total / self.goal_total) if self.goal_total else None

    @property
    def progress_raw(self) -> float | None:
        return 100.0 * self.won_total / self.goal_total if self.goal_total else None

    @property
    def expected_progress(self) -> float | None:
        return 100.0 * self.workdays_passed / self.workdays_total if self.workdays_total else None

    @property
    def expected_done_total(self) -> float | None:
        values = [r.expected_done for r in self.rows if r.expected_done is not None and r.goal]
        return sum(values) if values else None

    @property
    def conformity(self) -> float | None:
        expected = self.expected_done_total
        if expected is None:
            return None
        won = sum(r.won for r in self.rows if r.goal)
        return 100.0 * won / expected if expected else (100.0 if won else None)

    @property
    def conformity_level(self) -> str | None:
        return conformity_level(self.conformity)


def closer_users() -> list[PipedriveUser]:
    """Quem tem o papel de closer (Usuários → Pessoas do Pipedrive)."""
    return PipedriveUser.query.filter(PipedriveUser.role == "closer").order_by(PipedriveUser.name).all()


def _won_by_owner(pipeline_id: int, start: date, end: date) -> dict[int, list]:
    """{closer: [vendas, valor]} no período, no funil dos closers (dono no momento do ganho)."""
    begin, finish = brasilia_day_range_utc(start, end)
    fallback = default_deal_value()
    result: dict[int, list] = {}
    seen = set()
    rows = db.session.execute(
        select(DealStatusChange.deal_id, DealStatusChange.owner_id, DealStatusChange.changed_at)
        .where(DealStatusChange.status == "won", DealStatusChange.pipeline_id == pipeline_id,
               DealStatusChange.changed_at >= begin, DealStatusChange.changed_at < finish)).all()
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_([r[0] for r in rows] or [0]))}
    for deal_id, owner, _when in rows:
        deal = deals.get(deal_id)
        if deal is None or deal.status == "deleted" or deal_id in seen:
            continue
        seen.add(deal_id)
        item = result.setdefault(owner or deal.owner_id, [0, 0.0])
        item[0] += 1
        item[1] += deal_value(deal, fallback)
    # negócios importados antes de existir o registro de ganhos: vale a data de ganho atual
    for deal in PipedriveDeal.query.filter(
            PipedriveDeal.pipeline_id == pipeline_id, PipedriveDeal.status == "won",
            PipedriveDeal.won_time >= begin, PipedriveDeal.won_time < finish,
            PipedriveDeal.id.notin_(select(DealStatusChange.deal_id))):
        item = result.setdefault(deal.owner_id, [0, 0.0])
        item[0] += 1
        item[1] += deal_value(deal, fallback)
    return result


def _held_by_owner(start: date, end: date) -> dict[int, int]:
    """Reuniões realizadas no período por quem fez (o closer): etapa de realizada ou atividade de reunião."""
    from .goals import milestone_dates

    begin, finish = brasilia_day_range_utc(start, end)
    counts: dict[int, int] = {}
    stage = milestone_stage("realizada")
    if stage is not None:
        for when, owner in milestone_dates(stage).values():
            if begin <= when < finish:
                counts[owner] = counts.get(owner, 0) + 1
    else:
        for (owner,) in db.session.execute(
                select(PipedriveActivity.owner_id).where(
                    PipedriveActivity.channel == "reuniao", PipedriveActivity.done.is_(True),
                    PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)):
            counts[owner] = counts.get(owner, 0) + 1
    return counts


def build_closers_panel(month: date) -> ClosersPanel:
    month = month_start(month)
    today = today_br()
    last_day = month_end(month)
    off = holidays()
    is_current = month == month_start(today)
    is_future = month > today
    total = workdays(month, last_day, off)
    if is_current:
        left = workdays(today, last_day, off)
        passed = workdays(month, today - timedelta(days=1), off) if today > month else 0
        passed += day_fraction(now_br()) if is_workday(today, off) else 0
    elif is_future:
        left, passed = total, 0
    else:
        left, passed = 0, total
    pipeline = closer_pipeline()
    panel = ClosersPanel(month=month, today=today, pipeline=pipeline, is_current=is_current, is_future=is_future,
                         workdays_total=total, workdays_left=left, workdays_passed=passed)
    if pipeline is None:
        return panel
    closers = closer_users()
    goals = {g.owner_id: g.meetings for g in SalesGoal.query.filter(
        SalesGoal.month == month, SalesGoal.owner_id.in_([c.id for c in closers] or [0]))}
    until = min(last_day, today) if not is_future else month
    won = _won_by_owner(pipeline.id, month, until) if not is_future else {}
    held = _held_by_owner(month, until) if not is_future else {}
    rate_end = today - timedelta(days=1)
    rate_start = rate_end - timedelta(days=RATE_DAYS - 1)
    won_90 = _won_by_owner(pipeline.id, rate_start, rate_end)
    held_90 = _held_by_owner(rate_start, rate_end)
    team_held = sum(held_90.get(c.id, 0) for c in closers)
    team_won = sum(won_90.get(c.id, [0, 0])[0] for c in closers)
    panel.team_conversion = min(team_won / team_held, 1.0) if team_held and team_won else None
    for closer in closers:
        row = CloserPlan(owner_id=closer.id, name=closer.name or f"Usuário {closer.id}", goal=goals.get(closer.id),
                         won=won.get(closer.id, [0, 0])[0], won_value=won.get(closer.id, [0, 0.0])[1],
                         held=held.get(closer.id, 0), held_90=held_90.get(closer.id, 0),
                         won_90=won_90.get(closer.id, [0, 0])[0])
        if panel.team_conversion:
            row.conversion = min((row.won_90 + PRIOR_SCHEDULED * panel.team_conversion)
                                 / (row.held_90 + PRIOR_SCHEDULED), 1.0)
        elif row.held_90:
            row.conversion = min(row.won_90 / row.held_90, 1.0) or None
        if row.goal is not None:
            row.remaining = max(row.goal - row.won, 0)
            if not is_future and total:
                row.expected_done = row.goal * passed / total
            if left:
                row.won_per_day = row.remaining / left
                row.held_per_day = row.won_per_day / row.conversion if row.conversion else None
        panel.rows.append(row)
    panel.rows.sort(key=lambda r: (r.goal is None, r.name.lower()))
    return panel

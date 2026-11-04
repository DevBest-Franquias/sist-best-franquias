"""Pipeline e Lei da Substituição: o que entra e o que sai do funil, cobertura e negócios parados.

Tudo calculado do espelho dos negócios do Pipedrive (nada digitado à mão além das metas).
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .models import AppSetting, PipedriveDeal, PipedrivePipeline, PipedriveStage, PipedriveUser, db, utcnow
from .normalize import BRASILIA_OFFSET
from .pipedrive import to_brasilia

WEEKS = 12
RATE_DAYS = 90
DEFAULT_STALE_DAYS = 14
DEFAULT_COVERAGE_TARGET = 3.0
NO_REASON = "Sem motivo informado"


def today_br() -> date:
    return (utcnow() + BRASILIA_OFFSET).date()


# ---------------------------------------------------------- configuração

def stale_days() -> int:
    try:
        return max(1, int(AppSetting.get("pipeline.dias_parado", DEFAULT_STALE_DAYS)))
    except ValueError:
        return DEFAULT_STALE_DAYS


def coverage_target() -> float:
    try:
        return max(0.1, float(AppSetting.get("pipeline.cobertura_alvo", DEFAULT_COVERAGE_TARGET)))
    except ValueError:
        return DEFAULT_COVERAGE_TARGET


def revenue_goal_key(pipeline_id: int, month: date) -> str:
    return f"pipeline.meta.{pipeline_id}.{month:%Y-%m}"


def revenue_goal(pipeline_id: int, month: date) -> float | None:
    try:
        value = AppSetting.get(revenue_goal_key(pipeline_id, month))
        return float(value) if value is not None else None
    except ValueError:
        return None


def pipelines_with_deals() -> list[tuple[PipedrivePipeline, int]]:
    """Funis conhecidos, com a quantidade de negócios abertos (os com mais negócios primeiro)."""
    counts = dict(db.session.query(PipedriveDeal.pipeline_id, db.func.count())
                  .filter(PipedriveDeal.status == "open").group_by(PipedriveDeal.pipeline_id).all())
    pipelines = PipedrivePipeline.query.order_by(PipedrivePipeline.id).all()
    return sorted(((p, counts.get(p.id, 0)) for p in pipelines), key=lambda item: (-item[1], item[0].id))


def choose_pipeline(requested: int | None) -> PipedrivePipeline | None:
    if requested:
        pipeline = db.session.get(PipedrivePipeline, requested)
        if pipeline:
            return pipeline
    saved = AppSetting.get("pipeline.padrao")
    if saved and saved.isdigit() and db.session.get(PipedrivePipeline, int(saved)):
        return db.session.get(PipedrivePipeline, int(saved))
    options = pipelines_with_deals()
    return options[0][0] if options else None


# -------------------------------------------------------------- números

@dataclass
class StageRow:
    stage: PipedriveStage
    count: int = 0
    value: float = 0.0
    days_total: int = 0
    stale: int = 0

    @property
    def avg_days(self) -> float | None:
        return self.days_total / self.count if self.count else None


@dataclass
class StaleDeal:
    deal: PipedriveDeal
    stage_name: str
    owner: str
    days: int


@dataclass
class Week:
    start: date
    entered: int = 0
    won: int = 0
    lost: int = 0
    partial: bool = False

    @property
    def left(self) -> int:
        return self.won + self.lost

    @property
    def balance(self) -> int:
        return self.entered - self.left


@dataclass
class PipelineStats:
    pipeline: PipedrivePipeline
    today: date
    stale_limit: int
    stages: list = field(default_factory=list)
    stale: list = field(default_factory=list)
    stale_total: int = 0
    weeks: list = field(default_factory=list)
    open_count: int = 0
    open_value: float = 0.0
    goal: float | None = None
    coverage_target: float = DEFAULT_COVERAGE_TARGET
    won_90: int = 0
    lost_90: int = 0
    won_value_90: float = 0.0
    reasons: list = field(default_factory=list)
    has_values: bool = False

    @property
    def coverage(self) -> float | None:
        return self.open_value / self.goal if self.goal else None

    @property
    def coverage_ok(self) -> bool | None:
        return None if self.coverage is None else self.coverage >= self.coverage_target

    @property
    def win_rate(self) -> float | None:
        closed = self.won_90 + self.lost_90
        return 100.0 * self.won_90 / closed if closed else None

    @property
    def avg_ticket(self) -> float | None:
        return self.won_value_90 / self.won_90 if self.won_90 and self.won_value_90 else None

    @property
    def full_weeks(self) -> list:
        return [w for w in self.weeks if not w.partial]

    @property
    def negative_streak(self) -> int:
        """Semanas completas seguidas, até a última, com mais saídas que entradas."""
        streak = 0
        for week in reversed(self.full_weeks):
            if week.balance >= 0:
                break
            streak += 1
        return streak

    @property
    def balance_total(self) -> int:
        return sum(w.balance for w in self.full_weeks)

    @property
    def max_week(self) -> int:
        return max((max(w.entered, w.left) for w in self.weeks), default=0)

    @property
    def current_week(self):
        return self.weeks[-1] if self.weeks else None


def _local_date(value: datetime | None) -> date | None:
    return to_brasilia(value).date() if value else None


def pipeline_stats(pipeline: PipedrivePipeline, month: date | None = None) -> PipelineStats:
    today = today_br()
    month = (month or today).replace(day=1)
    stats = PipelineStats(pipeline=pipeline, today=today, stale_limit=stale_days(),
                          goal=revenue_goal(pipeline.id, month), coverage_target=coverage_target())
    stages = PipedriveStage.query.filter_by(pipeline_id=pipeline.id).order_by(PipedriveStage.order_nr).all()
    rows = {s.id: StageRow(s) for s in stages}
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}

    # Semanas de segunda a domingo; a última é a atual (ainda incompleta)
    this_monday = today - timedelta(days=today.weekday())
    weeks = {this_monday - timedelta(weeks=i): Week(this_monday - timedelta(weeks=i)) for i in range(WEEKS)}
    weeks[this_monday].partial = True
    first_monday = min(weeks)
    rate_start = today - timedelta(days=RATE_DAYS)
    reasons = Counter()

    def week_of(day: date | None):
        if day is None or day < first_monday:
            return None
        return weeks.get(day - timedelta(days=day.weekday()))

    for deal in PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == pipeline.id,
                                           PipedriveDeal.status != "deleted"):
        if deal.value:
            stats.has_values = True
        if (week := week_of(_local_date(deal.add_time))):
            week.entered += 1
        if deal.status == "won":
            won_day = _local_date(deal.won_time)
            if (week := week_of(won_day)):
                week.won += 1
            if won_day and won_day >= rate_start:
                stats.won_90 += 1
                stats.won_value_90 += deal.value or 0
        elif deal.status == "lost":
            lost_day = _local_date(deal.lost_time)
            if (week := week_of(lost_day)):
                week.lost += 1
            if lost_day and lost_day >= rate_start:
                stats.lost_90 += 1
                reasons[deal.lost_reason or NO_REASON] += 1
        elif deal.status == "open":
            stats.open_count += 1
            stats.open_value += deal.value or 0
            since = _local_date(deal.stage_change_time or deal.add_time)
            days = (today - since).days if since else 0
            row = rows.get(deal.stage_id)
            if row is None:  # etapa ainda desconhecida (importe os funis de novo)
                continue
            row.count += 1
            row.value += deal.value or 0
            row.days_total += days
            if days > stats.stale_limit:
                row.stale += 1
                stats.stale.append(StaleDeal(deal, row.stage.name or "", names.get(deal.owner_id, "Sem dono"), days))

    stats.stages = list(rows.values())
    stats.stale.sort(key=lambda s: -s.days)
    stats.stale_total = len(stats.stale)
    stats.weeks = [weeks[k] for k in sorted(weeks)]
    stats.reasons = reasons.most_common(8)
    return stats


def open_deals(pipeline: PipedrivePipeline):
    return (PipedriveDeal.query.filter_by(pipeline_id=pipeline.id, status="open")
            .order_by(PipedriveDeal.stage_id, PipedriveDeal.stage_change_time))

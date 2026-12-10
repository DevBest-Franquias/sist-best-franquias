"""Pipeline e Lei da Substituição: o que entra e o que sai do funil, cobertura e negócios parados.

Tudo calculado do espelho dos negócios do Pipedrive (nada digitado à mão além das metas).
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select

from .models import (
    AppSetting,
    DealStageChange,
    DealStatusChange,
    PipedriveDeal,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    db,
    utcnow,
)
from .goals import milestone_dates
from .lost_reasons import group_of
from .normalize import BRASILIA_OFFSET
from .pipedrive import _fold, milestone_stage, to_brasilia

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


DEFAULT_DEAL_VALUE = 19000.0  # todo contato tem potencial de fechar pelo menos isso (cenário conservador)


def default_deal_value() -> float:
    """Valor usado nas contas para negócio sem valor no Pipedrive (o Pipedrive não é alterado)."""
    try:
        return max(0.0, float(AppSetting.get("pipeline.valor_padrao", DEFAULT_DEAL_VALUE)))
    except ValueError:
        return DEFAULT_DEAL_VALUE


def deal_value(deal, fallback: float | None = None) -> float:
    fallback = default_deal_value() if fallback is None else fallback
    return deal.value if deal.value else fallback


GOAL_KINDS = {"volume": "Volume (quantidade de negócios)", "valor": "Valor (R$)"}


def goal_kind(pipeline_id: int) -> str:
    """Meta do funil por volume ou por valor. Sem escolha: o pré-vendas (funil da etapa de reunião)
    é por volume; os outros, por valor."""
    saved = AppSetting.get(f"pipeline.meta_tipo.{pipeline_id}")
    if saved in GOAL_KINDS:
        return saved
    stage = milestone_stage("reuniao")
    return "volume" if stage and stage.pipeline_id == pipeline_id else "valor"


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
    rate_days: int = RATE_DAYS
    stages: list = field(default_factory=list)
    stale: list = field(default_factory=list)
    stale_total: int = 0
    weeks: list = field(default_factory=list)
    open_count: int = 0
    open_value: float = 0.0
    goal: float | None = None
    goal_kind: str = "valor"  # volume (negócios) ou valor (R$)
    coverage_target: float = DEFAULT_COVERAGE_TARGET
    won_90: int = 0
    lost_90: int = 0
    won_value_90: float = 0.0
    reasons: list = field(default_factory=list)
    has_values: bool = False
    estimated: int = 0  # negócios abertos sem valor no Pipedrive (contados pelo valor padrão)
    default_value: float = DEFAULT_DEAL_VALUE

    @property
    def coverage(self) -> float | None:
        """Aberto ÷ meta: em negócios (volume) ou em reais (valor)."""
        if not self.goal:
            return None
        return (self.open_count if self.goal_kind == "volume" else self.open_value) / self.goal

    @property
    def coverage_gap(self) -> float | None:
        """Quanto falta em aberto para chegar na cobertura mínima (negócios ou reais)."""
        if not self.goal:
            return None
        have = self.open_count if self.goal_kind == "volume" else self.open_value
        return max(self.goal * self.coverage_target - have, 0)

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


PERIODS = ("mes", 30, 60, 90, 180, 365)
DEFAULT_PERIOD = "mes"  # o mesmo período da meta, para os números baterem com a tela Metas


def pipeline_stats(pipeline: PipedrivePipeline, month: date | None = None, days: int = RATE_DAYS) -> PipelineStats:
    today = today_br()
    month = (month or today).replace(day=1)
    stats = PipelineStats(pipeline=pipeline, today=today, stale_limit=stale_days(),
                          goal=revenue_goal(pipeline.id, month), goal_kind=goal_kind(pipeline.id),
                          coverage_target=coverage_target())
    fallback = stats.default_value = default_deal_value()
    stages = PipedriveStage.query.filter_by(pipeline_id=pipeline.id).order_by(PipedriveStage.order_nr).all()
    rows = {s.id: StageRow(s) for s in stages}
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}

    # Semanas de segunda a domingo; a última é a atual (ainda incompleta)
    this_monday = today - timedelta(days=today.weekday())
    weeks = {this_monday - timedelta(weeks=i): Week(this_monday - timedelta(weeks=i)) for i in range(WEEKS)}
    weeks[this_monday].partial = True
    first_monday = min(weeks)
    rate_start = today - timedelta(days=days)
    stats.rate_days = days
    reasons = Counter()

    def week_of(day: date | None):
        if day is None or day < first_monday:
            return None
        return weeks.get(day - timedelta(days=day.weekday()))

    stage_ids = set(rows) | set(db.session.scalars(
        select(PipedriveStage.id).where(PipedriveStage.pipeline_id == pipeline.id)))
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.status != "deleted")}

    # Entradas: negócio que chegou numa etapa deste funil vindo de fora (criado nele ou de outro funil)
    entered_deals = set()
    for deal_id, from_stage, changed_at in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.from_stage_id, DealStageChange.changed_at)
            .where(DealStageChange.to_stage_id.in_(stage_ids or {0}))):
        if deal_id not in deals:
            continue
        entered_deals.add(deal_id)
        if from_stage is None or from_stage not in stage_ids:
            if (week := week_of(_local_date(changed_at))):
                week.entered += 1

    # Saídas: ganho ou perda enquanto o negócio estava neste funil
    def count_exit(deal, status, when):
        day = _local_date(when)
        week = week_of(day)
        recent = day is not None and day >= rate_start
        if status == "won":
            if week:
                week.won += 1
            if recent:
                stats.won_90 += 1
                stats.won_value_90 += deal_value(deal, fallback)
        else:
            if week:
                week.lost += 1
            if recent:
                stats.lost_90 += 1
                reasons[group_of(deal.lost_reason) if deal.lost_reason else NO_REASON] += 1

    with_status = set(db.session.scalars(select(DealStatusChange.deal_id).distinct()))
    for change in DealStatusChange.query.filter(DealStatusChange.pipeline_id == pipeline.id,
                                                DealStatusChange.status.in_(("won", "lost"))):
        if change.deal_id in deals:
            count_exit(deals[change.deal_id], change.status, change.changed_at)

    for deal in deals.values():
        if deal.pipeline_id != pipeline.id:
            continue
        if deal.value or fallback:
            stats.has_values = True
        if deal.id not in entered_deals and (week := week_of(_local_date(deal.add_time))):
            week.entered += 1
        if deal.status in ("won", "lost") and deal.id not in with_status:
            # importado antes de existir o registro de ganhos e perdas
            count_exit(deal, deal.status, deal.won_time if deal.status == "won" else deal.lost_time)
        elif deal.status == "open":
            stats.open_count += 1
            stats.open_value += deal_value(deal, fallback)
            if not deal.value:
                stats.estimated += 1
            since = _local_date(deal.stage_change_time or deal.add_time)
            days = (today - since).days if since else 0
            row = rows.get(deal.stage_id)
            if row is None:  # etapa ainda desconhecida (importe os funis de novo)
                continue
            row.count += 1
            row.value += deal_value(deal, fallback)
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


# ------------------------------------------------------ passagem SDR -> closer

def presales_pipeline_id() -> int | None:
    """O funil de pré-vendas é o da etapa que conta como reunião."""
    stage = milestone_stage("reuniao")
    return stage.pipeline_id if stage else None


def closer_pipeline() -> PipedrivePipeline | None:
    """Funil dos closers: o escolhido na Integração; sem escolha, o que tem "franquia" ou "vend" no nome
    (fora o de pré-vendas); senão, o que mais recebeu negócios vindos do pré-vendas."""
    saved = AppSetting.get("funil.closer")
    if saved is not None:
        return db.session.get(PipedrivePipeline, int(saved)) if saved.isdigit() and saved != "0" else None
    presales = presales_pipeline_id()
    if presales is None:
        return None
    others = [p for p in PipedrivePipeline.query.order_by(PipedrivePipeline.id) if p.id != presales]
    for word in ("franquia", "vend", "closer"):
        for pipeline in others:
            if word in _fold(pipeline.name or ""):
                return pipeline
    presales_stages = select(PipedriveStage.id).where(PipedriveStage.pipeline_id == presales)
    moved = db.session.execute(
        select(PipedriveStage.pipeline_id, db.func.count())
        .join(DealStageChange, DealStageChange.to_stage_id == PipedriveStage.id)
        .where(DealStageChange.from_stage_id.in_(presales_stages), PipedriveStage.pipeline_id != presales)
        .group_by(PipedriveStage.pipeline_id).order_by(db.func.count().desc())).first()
    return db.session.get(PipedrivePipeline, moved[0]) if moved else None


@dataclass
class HandoffRow:
    owner_id: int | None
    name: str
    meetings: int = 0  # ganhos no pré-vendas (reuniões marcadas)
    arrived: int = 0  # chegaram no funil dos closers
    open: int = 0
    won: int = 0
    lost: int = 0
    won_value: float = 0.0

    @property
    def win_rate(self) -> float | None:
        closed = self.won + self.lost
        return 100.0 * self.won / closed if closed else None


@dataclass
class Handoff:
    presales: PipedrivePipeline | None
    closer: PipedrivePipeline
    start: date
    rows: list = field(default_factory=list)
    total: HandoffRow | None = None


def handoff_stats(closer: PipedrivePipeline, days: int = RATE_DAYS) -> Handoff | None:
    """Por SDR de origem: reuniões marcadas no pré-vendas e o que aconteceu com elas com os closers."""
    presales_id = presales_pipeline_id()
    if presales_id is None or presales_id == closer.id:
        return None
    today = today_br()
    start = today - timedelta(days=days - 1)
    begin = datetime.combine(start, datetime.min.time()) - BRASILIA_OFFSET
    presales_stages = set(db.session.scalars(select(PipedriveStage.id).where(PipedriveStage.pipeline_id == presales_id)))
    closer_stages = set(db.session.scalars(select(PipedriveStage.id).where(PipedriveStage.pipeline_id == closer.id)))
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.status != "deleted")}
    rows: dict = {}

    def row(owner):
        if owner not in rows:
            rows[owner] = HandoffRow(owner, names.get(owner, "Sem origem") if owner else "Sem origem")
        return rows[owner]

    # Reuniões marcadas: a mesma conta da tela Metas (etapa de reunião, depois dela ou ganho no pré-vendas)
    for when, owner in milestone_dates(milestone_stage("reuniao")).values():
        if when >= begin:
            row(owner).meetings += 1

    # Quem era o SDR de cada negócio no pré-vendas: dono no último ganho ou mudança de etapa de lá
    sdr_of: dict[int, tuple[datetime, int | None]] = {}

    def remember(deal_id, when, owner):
        if deal_id not in sdr_of or when > sdr_of[deal_id][0]:
            sdr_of[deal_id] = (when, owner)

    for deal_id, when, owner in db.session.execute(
            select(DealStatusChange.deal_id, DealStatusChange.changed_at, DealStatusChange.owner_id)
            .where(DealStatusChange.pipeline_id == presales_id, DealStatusChange.status == "won")):
        remember(deal_id, when, owner)
    for deal_id, when, owner in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.changed_at, DealStageChange.owner_id)
            .where(DealStageChange.to_stage_id.in_(presales_stages or {0}))):
        remember(deal_id, when, owner)
    # Negócio novo criado pela automação: liga pela pessoa ao negócio ganho no pré-vendas
    by_person = {}
    for deal_id, (when, owner) in sorted(sdr_of.items(), key=lambda item: item[1][0]):
        deal = deals.get(deal_id)
        if deal and deal.person_id:
            by_person[deal.person_id] = owner

    for deal_id, from_stage, when in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.from_stage_id, DealStageChange.changed_at)
            .where(DealStageChange.to_stage_id.in_(closer_stages or {0}), DealStageChange.changed_at >= begin)):
        deal = deals.get(deal_id)
        if deal is None or (from_stage is not None and from_stage in closer_stages):
            continue
        if deal_id in sdr_of:
            origin = sdr_of[deal_id][1]
        else:
            origin = by_person.get(deal.person_id)
        target = row(origin)
        target.arrived += 1
        if deal.status == "won":
            target.won += 1
            target.won_value += deal_value(deal)
        elif deal.status == "lost":
            target.lost += 1
        else:
            target.open += 1

    result = Handoff(presales=db.session.get(PipedrivePipeline, presales_id), closer=closer, start=start)
    result.rows = sorted(rows.values(), key=lambda r: (r.owner_id is None, -r.arrived, -r.meetings, r.name))
    total = HandoffRow(None, "Time")
    for r in result.rows:
        for attr in ("meetings", "arrived", "open", "won", "lost", "won_value"):
            setattr(total, attr, getattr(total, attr) + getattr(r, attr))
    result.total = total
    return result


# ------------------------------------------------- funil de progressão das etapas

@dataclass
class StageStep:
    label: str
    value: int
    rate: float | None  # % sobre a etapa anterior
    width: float
    hint: str = "da etapa anterior"


def stage_progression(pipeline: PipedrivePipeline, start: date, end: date) -> list[StageStep]:
    """Funil de progressão do negócio: quantos negócios chegaram em cada etapa do funil (ou numa etapa depois
    dela) no período, e por fim quantos foram ganhos. Cada negócio conta uma vez, pela etapa mais avançada que
    alcançou no período; ganho conta como tendo passado por todas. Assim nenhuma etapa passa de 100%."""
    import math

    stages = (PipedriveStage.query.filter_by(pipeline_id=pipeline.id)
              .order_by(PipedriveStage.order_nr, PipedriveStage.id).all())
    if not stages:
        return []
    position = {stage.id: index for index, stage in enumerate(stages)}
    begin = datetime.combine(start, datetime.min.time()) - BRASILIA_OFFSET
    finish = datetime.combine(end + timedelta(days=1), datetime.min.time()) - BRASILIA_OFFSET
    alive = {d for (d,) in db.session.query(PipedriveDeal.id).filter(PipedriveDeal.status != "deleted")}
    from .goals import _automation_copies

    meeting = milestone_stage("reuniao")
    copies = _automation_copies(meeting) if meeting else set()  # cópia criada pela automação ao ganhar o pré-vendas
    reached: dict[int, int] = {}
    for deal_id, to_stage, from_stage in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.to_stage_id, DealStageChange.from_stage_id)
            .where(DealStageChange.to_stage_id.in_(list(position)), DealStageChange.changed_at >= begin,
                   DealStageChange.changed_at < finish)):
        if deal_id in alive and not (from_stage is None and deal_id in copies):
            reached[deal_id] = max(reached.get(deal_id, -1), position[to_stage])
    won = {deal_id for (deal_id,) in db.session.execute(
        select(DealStatusChange.deal_id).where(DealStatusChange.status == "won",
                                               DealStatusChange.pipeline_id == pipeline.id,
                                               DealStatusChange.changed_at >= begin, DealStatusChange.changed_at < finish))
        if deal_id in alive}
    for deal_id in won:
        reached[deal_id] = len(stages) - 1
    values = [(stage.name, sum(1 for level in reached.values() if level >= index)) for index, stage in enumerate(stages)]
    values.append(("Ganho", len(won)))
    top = math.log10(max([v for _l, v in values] + [1]) + 1)
    steps: list[StageStep] = []
    previous_width = 100.0
    for index, (label, value) in enumerate(values):
        width = 100.0 if index == 0 else 34 + 66 * math.log10(value + 1) / top
        width = max(min(width, previous_width - (4 if index else 0)), 22)
        rate = None if index == 0 or not steps[-1].value else 100.0 * value / steps[-1].value
        steps.append(StageStep(label, value, rate, width))
        previous_width = width
    return steps

"""Pirâmide de prospecção sem dados de perfil: prioridade (tier) de cada contato calculada com o
que o sistema já sabe — prioridade da base, foco do gestor, tentativas e sinais do Pipedrive.

Regra, nesta ordem:
  Convertido  reunião registrada na fila
  Descartado  sem perfil ou número inválido (registrado na fila)
  Convertido  já chegou na reunião no Pipedrive (ou foi passado aos closers): sai da pirâmide
  C           perdido no Pipedrive
  A           retorno agendado ou falou com o decisor (registrado na fila)
  A           mostrou interesse: atendeu ligação, respondeu, conversou com o cliente
  B           objeção registrada
  C           passou de todos os toques da cadência sem sinal de interesse (nutrição)
  A           base em foco do gestor ou base de prioridade A
  C           base de prioridade C
  B           o resto
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import case, func, select

from .goals import milestone_dates
from .models import (
    DISCARD_OUTCOMES,
    Activity,
    Base,
    Contact,
    ContactOutcome,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePerson,
    PipedriveStage,
    db,
)
from .metrics import match_condition
from .pipedrive import _fold, milestone_stage

MAX_ATTEMPTS = 6
BASE_PRIORITIES = {"A": "Prioridade A", "B": "Prioridade B", "C": "Prioridade C"}
TIERS = {"A": "A", "B": "B", "C": "C", "convertido": "Convertido", "descartado": "Descartado"}
TIER_FILTERS = [("A", "Prioridade A"), ("B", "Prioridade B"), ("C", "Prioridade C"), ("convertido", "Convertidos"),
                ("descartado", "Descartados")]
INTEREST_WORDS = ("respond", "reagend", "interess", "retorn")


@dataclass
class Signals:
    attempts: int = 0
    last_contact: date | None = None
    answered: int = 0
    stage: str | None = None  # etapa mais avançada no Pipedrive
    interest: str | None = None  # motivo do interesse
    converted: bool = False
    lost: bool = False
    outcome: object = None  # último resultado registrado na fila (ContactOutcome)


@dataclass
class Tier:
    key: str  # A | B | C | convertido
    reason: str

    @property
    def label(self) -> str:
        return TIERS[self.key]


def classify(signals: Signals, base: Base, max_attempts: int = MAX_ATTEMPTS) -> Tier:
    outcome = signals.outcome
    kind = outcome.outcome if outcome else None
    if kind == "reuniao":
        return Tier("convertido", "Reunião registrada na fila")
    if kind in DISCARD_OUTCOMES:
        return Tier("descartado", outcome.label + (f": {outcome.note}" if outcome.note else ""))
    if signals.converted:
        return Tier("convertido", f"Já chegou na reunião ({signals.stage})" if signals.stage else "Já chegou na reunião")
    if signals.lost:
        return Tier("C", "Negócio perdido no Pipedrive")
    if kind == "retornar" and outcome.callback_on:
        return Tier("A", f"Retornar em {outcome.callback_on:%d/%m/%Y}")
    if kind == "decisor":
        return Tier("A", "Conversou com o decisor (registrado na fila)")
    if signals.interest:
        return Tier("A", signals.interest)
    if signals.answered:
        return Tier("A", "Já atendeu uma ligação")
    if kind == "objecao":
        return Tier("B", "Objeção" + (f": {outcome.note}" if outcome.note else ""))
    if signals.attempts >= max_attempts:
        return Tier("C", f"{signals.attempts} tentativas sem resposta (nutrição)")
    if base.is_focus:
        return Tier("A", "Base em foco do gestor")
    priority = base.priority or "B"
    if priority == "A":
        return Tier("A", "Base de prioridade A")
    if priority == "C":
        return Tier("C", "Base de prioridade C")
    if not signals.attempts:
        return Tier("B", "Ainda não trabalhado")
    return Tier("B", f"{signals.attempts} tentativa(s), sem resposta ainda")


# ------------------------------------------------------------ sinais

def _deal_signals() -> dict[int, Signals]:
    """Sinais do Pipedrive por pessoa: etapa mais avançada, interesse, reunião ou perda.
    Negócio em outro funil que não o de pré-vendas (ex.: o dos closers) conta como convertido."""
    deals = PipedriveDeal.query.filter(PipedriveDeal.person_id.isnot(None), PipedriveDeal.status != "deleted").all()
    # Atividade de tipo "Reunião" (presencial/online) também leva a pessoa para Convertido
    meeting_people = set(db.session.scalars(select(PipedriveActivity.person_id).where(
        PipedriveActivity.channel == "reuniao", PipedriveActivity.person_id.isnot(None)).distinct()))
    if not deals:
        return {pid: Signals(converted=True, stage="Reunião (atividade)") for pid in meeting_people}
    stages = {s.id: s for s in PipedriveStage.query.all()}
    meeting_stage = milestone_stage("reuniao")
    decisor_stage = milestone_stage("decisor")
    meetings = milestone_dates(meeting_stage)
    decisors = milestone_dates(decisor_stage)
    presales = meeting_stage.pipeline_id if meeting_stage else None

    by_person: dict[int, list[PipedriveDeal]] = defaultdict(list)
    for deal in deals:
        by_person[deal.person_id].append(deal)
    result = {}
    for person_id, person_deals in by_person.items():
        signals = Signals()
        best = None
        for deal in person_deals:
            stage = stages.get(deal.stage_id)
            if deal.id in meetings or (presales and deal.pipeline_id != presales):
                signals.converted = True
                signals.stage = stage.name if stage else None
            elif deal.id in decisors:
                signals.interest = f"Conversou com o cliente ({stage.name})" if stage else "Conversou com o cliente"
            elif stage and any(word in _fold(stage.name or "") for word in INTEREST_WORDS) and deal.status != "lost":
                signals.interest = signals.interest or f"Está em \"{stage.name}\" no Pipedrive"
            if stage and (best is None or stage.order_nr > best.order_nr):
                best = stage
        signals.lost = all(d.status == "lost" for d in person_deals) and not signals.converted
        if not signals.stage and best:
            signals.stage = best.name
        result[person_id] = signals
    for person_id in meeting_people:
        signals = result.setdefault(person_id, Signals())
        if not signals.converted:
            signals.converted, signals.stage, signals.lost = True, "Reunião (atividade)", False
    return result


def _people_index() -> tuple[dict[str, set[int]], dict[str, set[int]]]:
    phones, emails = defaultdict(set), defaultdict(set)
    for person in PipedrivePerson.query.all():
        for phone in person.phone_list:
            phones[phone].add(person.id)
        for email in person.email_list:
            emails[email].add(person.id)
    return phones, emails


def signals_context() -> tuple:
    """O que é comum a todas as bases (Pipedrive e resultados da fila): calcule uma vez e reaproveite."""
    deal_signals = _deal_signals()
    phones, emails = _people_index() if deal_signals else ({}, {})
    return deal_signals, phones, emails, latest_outcomes()


def contact_signals(base_id, context: tuple | None = None) -> dict[int, Signals]:
    """Sinais de cada contato da base (pelo telefone e, sem telefone, pelo e-mail).
    Aceita uma lista de bases: uma consulta só para todas (usado pela fila)."""
    base_ids = list(base_id) if isinstance(base_id, (list, tuple, set)) else [base_id]
    answered = func.coalesce(func.sum(case((PipedriveActivity.result == "atendida", 1), else_=0)), 0)
    rows = db.session.execute(
        select(Contact.id, Contact.phone, Contact.email, func.count(Activity.id), func.max(Activity.contact_date),
               answered)
        .select_from(Contact)
        .outerjoin(Activity, match_condition())
        .outerjoin(PipedriveActivity, PipedriveActivity.id == Activity.pd_activity_id)
        .where(Contact.base_id.in_(base_ids or [0]))
        .group_by(Contact.id, Contact.phone, Contact.email))
    deal_signals, phones, emails, outcomes = context or signals_context()
    result = {}
    for contact_id, phone, email, attempts, last, answered_count in rows:
        signals = Signals(attempts=attempts or 0, last_contact=last, answered=int(answered_count or 0))
        people = phones.get(phone, set()) | (emails.get(email, set()) if email else set())
        found = [deal_signals[p] for p in people if p in deal_signals]
        if found:
            signals.converted = any(f.converted for f in found)
            signals.interest = next((f.interest for f in found if f.interest), None)
            signals.stage = next((f.stage for f in found if f.converted and f.stage), None) or found[0].stage
            signals.lost = all(f.lost for f in found) and not signals.converted
        signals.outcome = outcomes.get(phone)
        result[contact_id] = signals
    return result


def latest_outcomes() -> dict[str, ContactOutcome]:
    """Último resultado registrado de cada telefone."""
    latest = {}
    for outcome in ContactOutcome.query.order_by(ContactOutcome.created_at, ContactOutcome.id):
        latest[outcome.phone] = outcome
    return latest


def contact_tiers(base: Base, signals: dict | None = None) -> dict[int, Tier]:
    from .cadence import max_attempts

    limit = max_attempts()
    signals = contact_signals(base.id) if signals is None else signals
    return {cid: classify(sig, base, limit) for cid, sig in signals.items()}


# ------------------------------------------------------------ pirâmide

@dataclass
class PyramidLevel:
    key: str
    label: str
    total: int = 0
    worked: int = 0

    @property
    def percent(self) -> float:
        return 100.0 * self.worked / self.total if self.total else 0.0


@dataclass
class Pyramid:
    levels: dict = field(default_factory=dict)
    discarded_attempts: list = field(default_factory=list)  # tentativas de cada descartado/perdido

    @property
    def avg_attempts_before_discard(self) -> float | None:
        values = self.discarded_attempts
        return sum(values) / len(values) if values else None

    @property
    def total(self) -> int:
        return sum(level.total for level in self.levels.values())


def pyramid(tiers: dict[int, Tier], signals: dict[int, Signals]) -> Pyramid:
    result = Pyramid({key: PyramidLevel(key, label) for key, label in TIERS.items()})
    for contact_id, tier in tiers.items():
        level = result.levels[tier.key]
        level.total += 1
        if signals[contact_id].attempts:
            level.worked += 1
        if tier.key == "descartado" or signals[contact_id].lost:
            result.discarded_attempts.append(signals[contact_id].attempts)
    return result

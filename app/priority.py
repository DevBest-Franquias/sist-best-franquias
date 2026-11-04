"""Pirâmide de prospecção sem dados de perfil: prioridade (tier) de cada contato calculada com o
que o sistema já sabe — prioridade da base, foco do gestor, tentativas e sinais do Pipedrive.

Regra, nesta ordem:
  Convertido  já chegou na reunião (ou foi passado aos closers): sai da pirâmide
  C           perdido no Pipedrive
  A           mostrou interesse: atendeu ligação, respondeu, falou com o decisor
  C           6 ou mais tentativas sem nenhum sinal de interesse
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
    Activity,
    Base,
    Contact,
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
TIERS = {"A": "A", "B": "B", "C": "C", "convertido": "Convertido"}
TIER_FILTERS = [("A", "Prioridade A"), ("B", "Prioridade B"), ("C", "Prioridade C"), ("convertido", "Convertidos")]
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


@dataclass
class Tier:
    key: str  # A | B | C | convertido
    reason: str

    @property
    def label(self) -> str:
        return TIERS[self.key]


def classify(signals: Signals, base: Base) -> Tier:
    if signals.converted:
        return Tier("convertido", f"Já chegou na reunião ({signals.stage})" if signals.stage else "Já chegou na reunião")
    if signals.lost:
        return Tier("C", "Negócio perdido no Pipedrive")
    if signals.interest:
        return Tier("A", signals.interest)
    if signals.answered:
        return Tier("A", "Já atendeu uma ligação")
    if signals.attempts >= MAX_ATTEMPTS:
        return Tier("C", f"{signals.attempts} tentativas sem resposta")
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
    if not deals:
        return {}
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
                signals.interest = f"Falou com o decisor ({stage.name})" if stage else "Falou com o decisor"
            elif stage and any(word in _fold(stage.name or "") for word in INTEREST_WORDS) and deal.status != "lost":
                signals.interest = signals.interest or f"Está em \"{stage.name}\" no Pipedrive"
            if stage and (best is None or stage.order_nr > best.order_nr):
                best = stage
        signals.lost = all(d.status == "lost" for d in person_deals) and not signals.converted
        if not signals.stage and best:
            signals.stage = best.name
        result[person_id] = signals
    return result


def _people_index() -> tuple[dict[str, set[int]], dict[str, set[int]]]:
    phones, emails = defaultdict(set), defaultdict(set)
    for person in PipedrivePerson.query.all():
        for phone in person.phone_list:
            phones[phone].add(person.id)
        for email in person.email_list:
            emails[email].add(person.id)
    return phones, emails


def contact_signals(base_id: int) -> dict[int, Signals]:
    """Sinais de cada contato da base (pelo telefone e, sem telefone, pelo e-mail)."""
    answered = func.coalesce(func.sum(case((PipedriveActivity.result == "atendida", 1), else_=0)), 0)
    rows = db.session.execute(
        select(Contact.id, Contact.phone, Contact.email, func.count(Activity.id), func.max(Activity.contact_date),
               answered)
        .select_from(Contact)
        .outerjoin(Activity, match_condition())
        .outerjoin(PipedriveActivity, PipedriveActivity.id == Activity.pd_activity_id)
        .where(Contact.base_id == base_id)
        .group_by(Contact.id, Contact.phone, Contact.email))
    deal_signals = _deal_signals()
    phones, emails = _people_index() if deal_signals else ({}, {})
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
        result[contact_id] = signals
    return result


def contact_tiers(base: Base) -> dict[int, Tier]:
    return {cid: classify(signals, base) for cid, signals in contact_signals(base.id).items()}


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
    return result

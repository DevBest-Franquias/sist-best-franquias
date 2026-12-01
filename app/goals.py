"""Metas reversas: da meta de reuniões do mês até quantas ligações por dia cada SDR precisa fazer.

Conta: reuniões que faltam ÷ dias úteis que faltam = reuniões por dia;
reuniões por dia ÷ taxa ligação→reunião (últimos 90 dias) = ligações por dia.
"""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from .models import (
    PD_ROLES,
    AppSetting,
    DealStageChange,
    DealStatusChange,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePerson,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    SalesGoal,
    db,
    hidden_at,
    hidden_owner_ids,
    request_cache,
    utcnow,
)
from .lost_reasons import group_of
from .normalize import BRASILIA_OFFSET
from .pipedrive import brasilia_day_range_utc, milestone_stage

RATE_DAYS = 90
# Abaixo disso a taxa individual é pouco confiável: usa a do time
# A taxa ligação→reunião de cada SDR é misturada com a do time, com peso de PRIOR_CALLS ligações:
# com pouco volume (ou poucas reuniões creditadas) a taxa fica perto da do time em vez de "explodir"
# a meta de ligações; com muito volume, vale a do próprio SDR.
PRIOR_CALLS = 300
# Comparecimento (realizadas ÷ agendadas) de cada SDR, misturado com o do time com peso de PRIOR_SCHEDULED
# agendadas: quem agendou pouco fica perto do comparecimento do time.
PRIOR_SCHEDULED = 20
WORKDAY_START, WORKDAY_END = 9, 18  # expediente (Brasília), para o ritmo do dia
HOLIDAYS_KEY = "metas.feriados"


def today_br() -> date:
    return (utcnow() + BRASILIA_OFFSET).date()


def now_br() -> datetime:
    return utcnow() + BRASILIA_OFFSET


def month_start(day: date) -> date:
    return day.replace(day=1)


def month_end(day: date) -> date:
    following = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return following - timedelta(days=1)


# ------------------------------------------------------------ dias úteis

def holidays() -> set[date]:
    result = set()
    for part in (AppSetting.get(HOLIDAYS_KEY) or "").split(","):
        try:
            result.add(date.fromisoformat(part.strip()))
        except ValueError:
            continue
    return result


def easter(year: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def national_holidays(year: int) -> dict[date, str]:
    """Feriados nacionais (e os pontos facultativos que costumam parar o comercial)."""
    pascoa = easter(year)
    return {
        date(year, 1, 1): "Confraternização Universal",
        pascoa - timedelta(days=48): "Carnaval (segunda)",
        pascoa - timedelta(days=47): "Carnaval (terça)",
        pascoa - timedelta(days=2): "Sexta-feira Santa",
        date(year, 4, 21): "Tiradentes",
        date(year, 5, 1): "Dia do Trabalho",
        pascoa + timedelta(days=60): "Corpus Christi",
        date(year, 9, 7): "Independência",
        date(year, 10, 12): "Nossa Senhora Aparecida",
        date(year, 11, 2): "Finados",
        date(year, 11, 15): "Proclamação da República",
        date(year, 11, 20): "Consciência Negra",
        date(year, 12, 25): "Natal",
    }


def holiday_name(day: date) -> str:
    return national_holidays(day.year).get(day, "Feriado / sem expediente")


def add_holidays(days) -> int:
    current = holidays()
    new = set(days) - current
    AppSetting.put(HOLIDAYS_KEY, ",".join(d.isoformat() for d in sorted(current | new)) or None)
    return len(new)


def save_holidays(text: str) -> list[date]:
    """Aceita datas em 25/12/2026, 25/12 (ano corrente) ou 2026-12-25, separadas por vírgula ou linha."""
    days = set()
    year = today_br().year
    for raw in text.replace(";", ",").replace("\n", ",").split(","):
        raw = raw.strip()
        if not raw:
            continue
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
            try:
                days.add(datetime.strptime(raw, fmt).date())
                break
            except ValueError:
                continue
        else:
            try:
                days.add(datetime.strptime(f"{raw}/{year}", "%d/%m/%Y").date())
            except ValueError:
                raise ValueError(raw) from None
    ordered = sorted(days)
    AppSetting.put(HOLIDAYS_KEY, ",".join(d.isoformat() for d in ordered) if ordered else None)
    return ordered


def is_workday(day: date, off: set[date]) -> bool:
    return day.weekday() < 5 and day not in off


def workdays(start: date, end: date, off: set[date] | None = None) -> int:
    off = holidays() if off is None else off
    count, day = 0, start
    while day <= end:
        count += is_workday(day, off)
        day += timedelta(days=1)
    return count


def day_fraction(now: datetime) -> float:
    """Quanto do expediente de hoje já passou (0 a 1)."""
    hours = now.hour + now.minute / 60
    return min(max((hours - WORKDAY_START) / (WORKDAY_END - WORKDAY_START), 0.0), 1.0)


# ---------------------------------------------------------------- marcos

def milestone_dates(stage: PipedriveStage | None) -> dict[int, tuple[datetime, int | None]]:
    """Para cada negócio, a primeira vez (UTC) que chegou na etapa ou numa etapa depois dela
    no mesmo funil, e o dono do negócio naquele momento (calculado uma vez por requisição)."""
    cache = request_cache("milestones")
    key = ("dates", stage.id if stage else None)
    if key not in cache:
        cache[key] = _milestone_dates(stage)
    return cache[key]


def _milestone_dates(stage: PipedriveStage | None) -> dict[int, tuple[datetime, int | None]]:
    if stage is None:
        return {}
    later = select(PipedriveStage.id).where(PipedriveStage.pipeline_id == stage.pipeline_id,
                                             PipedriveStage.order_nr >= stage.order_nr)
    reached: dict[int, tuple[datetime, int | None]] = {}
    rows = db.session.execute(
        select(DealStageChange.deal_id, DealStageChange.changed_at, DealStageChange.owner_id)
        .where(DealStageChange.to_stage_id.in_(later)).order_by(DealStageChange.changed_at))
    for deal_id, changed_at, owner_id in rows:
        reached.setdefault(deal_id, (changed_at, owner_id))
    # Negócio ganho no funil de pré-vendas passou de todas as etapas (mesmo que depois a automação
    # tenha levado o negócio para outro funil): vale o ganho registrado com o funil daquele momento
    def keep_first(deal_id, when, owner_id):
        if when and (deal_id not in reached or when < reached[deal_id][0]):
            reached[deal_id] = (when, owner_id)

    won = db.session.execute(
        select(DealStatusChange.deal_id, DealStatusChange.changed_at, DealStatusChange.owner_id)
        .where(DealStatusChange.pipeline_id == stage.pipeline_id, DealStatusChange.status == "won"))
    for deal_id, when, owner_id in won:
        keep_first(deal_id, when, owner_id)
    # Negócios importados antes de existir o registro de ganhos: usa a data de ganho atual
    legacy = db.session.execute(
        select(PipedriveDeal.id, PipedriveDeal.won_time, PipedriveDeal.owner_id)
        .where(PipedriveDeal.pipeline_id == stage.pipeline_id, PipedriveDeal.status == "won",
               PipedriveDeal.won_time.isnot(None), PipedriveDeal.id.notin_(select(DealStatusChange.deal_id))))
    for deal_id, when, owner_id in legacy:
        keep_first(deal_id, when, owner_id)
    owners = {}
    for deal_id, owner_id, status in db.session.execute(
            select(PipedriveDeal.id, PipedriveDeal.owner_id, PipedriveDeal.status)
            .where(PipedriveDeal.id.in_(list(reached) or [0]))):
        owners[deal_id] = owner_id if status != "deleted" else False
    # negócio excluído no Pipedrive (duplicado, cadastro errado) ou que sumiu do espelho não conta mais
    return {deal_id: (when, owner or owners[deal_id]) for deal_id, (when, owner) in reached.items()
            if owners.get(deal_id, False) is not False}


def credited_dates(stage: PipedriveStage | None) -> dict[int, tuple[datetime, int | None]]:
    """Marcos creditados a SDRs: se quem era dono do negócio no momento não é SDR (closer, sem
    prospecção, desligado ou sem dono — comum nos negócios que passaram para o funil dos closers),
    o crédito vai para o SDR que fez a última ligação para a pessoa antes do marco."""
    cache = request_cache("milestones")
    key = ("credited", stage.id if stage else None)
    if key in cache:
        return cache[key]
    reached = milestone_dates(stage)
    # o papel que a pessoa tinha no dia do marco (quem virou closer depois mantém o que fez como SDR)
    loose = {deal_id for deal_id, (when, owner) in reached.items() if hidden_at(owner, when)}
    result = dict(reached)
    if loose:
        person_of = dict(db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                            .where(PipedriveDeal.id.in_(list(loose)))).all())
        people = {p for p in person_of.values() if p}
        calls: dict[int, list] = {}
        if people:
            for person, owner, occurred in db.session.execute(
                    select(PipedriveActivity.person_id, PipedriveActivity.owner_id, PipedriveActivity.occurred_at)
                    .where(PipedriveActivity.person_id.in_(list(people)), PipedriveActivity.channel == "ligacao",
                           PipedriveActivity.done.is_(True), PipedriveActivity.occurred_at.isnot(None))):
                if owner and not hidden_at(owner, occurred):
                    calls.setdefault(person, []).append((occurred, owner))
        for deal_id in loose:
            when = reached[deal_id][0]
            before = [c for c in calls.get(person_of.get(deal_id), []) if c[0] <= when + timedelta(hours=1)]
            if before:
                result[deal_id] = (when, max(before)[1])
    cache[key] = result
    return result


def held_dates() -> dict:
    """Reuniões realizadas (a meta dos SDRs), cada uma com a data e o SDR creditado.

    Fonte: negócios que chegaram na etapa "Reunião realizada" (ou depois dela, ou ganhos, no mesmo funil);
    sem essa etapa escolhida, as atividades do tipo Reunião concluídas no Pipedrive. Quando o dono não é
    SDR (o closer), o crédito vai para o SDR que agendou a reunião com a mesma pessoa (o agendamento mais
    recente até a reunião) ou, sem agendamento, para o SDR da última ligação para a pessoa."""
    cache = request_cache("milestones")
    if "held" in cache:
        return cache["held"]
    stage = milestone_stage("realizada")
    items: dict = {}
    if stage is not None:
        reached = milestone_dates(stage)
        person_of = dict(db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                            .where(PipedriveDeal.id.in_(list(reached) or [0]))).all())
        for deal_id, (when, owner) in reached.items():
            items[deal_id] = (when, owner, person_of.get(deal_id))
    else:
        for activity_id, when, owner, person in db.session.execute(
                select(PipedriveActivity.id, PipedriveActivity.occurred_at, PipedriveActivity.owner_id,
                       PipedriveActivity.person_id)
                .where(PipedriveActivity.channel == "reuniao", PipedriveActivity.done.is_(True),
                       PipedriveActivity.occurred_at.isnot(None))):
            items[-activity_id] = (when, owner, person)  # chave negativa: atividade, não negócio
    loose = {k for k, (when, owner, _person) in items.items() if hidden_at(owner, when)}
    result = {k: (when, owner) for k, (when, owner, _person) in items.items()}
    people = {items[k][2] for k in loose if items[k][2]}
    if people:
        scheduled: dict[int, list] = {}
        for booking in bookings():
            if booking.person_id in people and booking.sdr:
                scheduled.setdefault(booking.person_id, []).append((booking.when, booking.sdr))
        calls: dict[int, list] = {}
        for person, owner, occurred in db.session.execute(
                select(PipedriveActivity.person_id, PipedriveActivity.owner_id, PipedriveActivity.occurred_at)
                .where(PipedriveActivity.person_id.in_(list(people)), PipedriveActivity.channel == "ligacao",
                       PipedriveActivity.done.is_(True), PipedriveActivity.occurred_at.isnot(None))):
            if owner and not hidden_at(owner, occurred):
                calls.setdefault(person, []).append((occurred, owner))
        for k in loose:
            when, _owner, person = items[k]
            limit = when + timedelta(hours=1)
            before = [c for c in scheduled.get(person, []) if c[0] <= limit] or \
                [c for c in calls.get(person, []) if c[0] <= limit]
            if before:
                result[k] = (when, max(before)[1])
    cache["held"] = result
    return result


# ------------------------------------------------- agendamentos e desfechos

ATTRIBUTION = {
    "moveu": "Moveu o negócio para a etapa",
    "dono": "Dono do negócio",
    "ligacao": "Última ligação para a pessoa",
    "sem_sdr": "Sem SDR",
}


@dataclass
class Booking:
    """Uma entrada do negócio na etapa "Reunião agendada" e o SDR creditado."""
    deal_id: int
    when: datetime  # UTC
    from_stage_id: int | None
    person_id: int | None
    sdr: int | None  # SDR creditado (None: ninguém que fosse SDR naquele momento)
    reason: str  # chave de ATTRIBUTION
    deal_owner: int | None  # dono do negócio no momento
    moved_by: int | None

    @property
    def reschedule(self) -> bool:
        noshow = milestone_stage("noshow")
        return bool(noshow and self.from_stage_id == noshow.id)


def bookings() -> list[Booking]:
    """Todas as entradas na etapa de reunião agendada, em ordem. Crédito: quem moveu o negócio para a etapa
    (se era SDR naquele dia); senão o dono do negócio (se SDR); senão o SDR da última ligação para a pessoa
    até 1 h depois; senão ninguém."""
    cache = request_cache("milestones")
    if "bookings" in cache:
        return cache["bookings"]
    stage = milestone_stage("reuniao")
    result: list[Booking] = []
    if stage is not None:
        alive = {d: person for d, person in db.session.execute(
            select(PipedriveDeal.id, PipedriveDeal.person_id).where(PipedriveDeal.status != "deleted"))}
        rows = [r for r in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.changed_at, DealStageChange.from_stage_id,
                   DealStageChange.owner_id, DealStageChange.moved_by)
            .where(DealStageChange.to_stage_id == stage.id).order_by(DealStageChange.changed_at, DealStageChange.id))
            if r[0] in alive]
        rows = [r for r in rows if r[2] is not None or r[0] not in _automation_copies(stage)]
        people = {alive[r[0]] for r in rows if alive[r[0]]}
        calls: dict[int, list] = {}
        if people:
            for person, owner, occurred in db.session.execute(
                    select(PipedriveActivity.person_id, PipedriveActivity.owner_id, PipedriveActivity.occurred_at)
                    .where(PipedriveActivity.person_id.in_(list(people)), PipedriveActivity.channel == "ligacao",
                           PipedriveActivity.done.is_(True), PipedriveActivity.occurred_at.isnot(None))):
                if owner and not hidden_at(owner, occurred):
                    calls.setdefault(person, []).append((occurred, owner))
        for deal_id, when, from_stage, owner, mover in rows:
            person = alive[deal_id]
            if mover and not hidden_at(mover, when):
                sdr, reason = mover, "moveu"
            elif owner and not hidden_at(owner, when):
                sdr, reason = owner, "dono"
            else:
                before = [c for c in calls.get(person, []) if c[0] <= when + timedelta(hours=1)]
                sdr, reason = (max(before)[1], "ligacao") if before else (None, "sem_sdr")
            result.append(Booking(deal_id, when, from_stage, person, sdr, reason, owner, mover))
    cache["bookings"] = result
    return result


def _automation_copies(stage: PipedriveStage) -> set[int]:
    """Negócios que nasceram na etapa de reunião agendada por automação: quando o pré-vendas é ganho, o Pipedrive
    cria uma cópia no funil de vendas que nasce nesta etapa e muda de funil em seguida. Essa criação não é
    agendamento (o agendamento foi o do negócio original). Sem a origem gravada, reconhece pela mudança para
    outro funil em até 10 minutos."""
    cache = request_cache("milestones")
    if "copies" in cache:
        return cache["copies"]
    copies = {d for (d,) in db.session.execute(select(PipedriveDeal.id).where(
        PipedriveDeal.origin.in_(("Automation", "automation"))))}
    other = {s for (s,) in db.session.execute(select(PipedriveStage.id).where(
        PipedriveStage.pipeline_id != stage.pipeline_id))}
    born = dict(db.session.execute(select(DealStageChange.deal_id, DealStageChange.changed_at).where(
        DealStageChange.to_stage_id == stage.id, DealStageChange.from_stage_id.is_(None))).all())
    for deal_id, to_stage, when in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.to_stage_id, DealStageChange.changed_at).where(
                DealStageChange.deal_id.in_(list(born) or [0]), DealStageChange.from_stage_id == stage.id)):
        if to_stage in other and when - born[deal_id] <= timedelta(minutes=10):
            copies.add(deal_id)
    cache["copies"] = copies
    return copies


def scheduled_in(start: date, end: date) -> dict[int, Booking]:
    """Negócios únicos agendados no período: a primeira entrada de cada negócio na etapa dentro do período, vinda
    de uma etapa anterior (como o "progrediu para" do Insights). Voltas de "Reagendar" são reagendamentos e ficam
    à parte; reentradas no mesmo período não contam de novo. É o que a meta do dia de agendadas cobra."""
    begin, finish = brasilia_day_range_utc(start, end)
    result: dict[int, Booking] = {}
    for booking in bookings():
        if begin <= booking.when < finish and not booking.reschedule:
            result.setdefault(booking.deal_id, booking)
    return result


def bookings_in(start: date, end: date) -> list[Booking]:
    begin, finish = brasilia_day_range_utc(start, end)
    return [b for b in bookings() if begin <= b.when < finish]


def scheduled_dates(start: date, end: date) -> dict[int, tuple[datetime, int | None]]:
    """Agendadas únicas do período no formato dos outros marcos ({negócio: (quando, SDR)})."""
    return {deal_id: (b.when, b.sdr) for deal_id, b in scheduled_in(start, end).items()}


def conversation_dates(start: date, end: date) -> dict[int, tuple[datetime, int | None]]:
    """Conversaram com o cliente no período: negócios que chegaram na etapa de conversa (ou depois) no período,
    mais os agendados no período (todo agendado conversou). Assim a etapa nunca fica menor que a de agendadas."""
    begin, finish = brasilia_day_range_utc(start, end)
    result = {k: v for k, v in credited_dates(milestone_stage("decisor")).items() if begin <= v[0] < finish}
    for deal_id, value in scheduled_dates(start, end).items():
        result[deal_id] = value  # o mesmo SDR da agendada: a etapa por SDR também nunca passa de 100%
    return result


def _cutoff_utc(cutoff: date | None) -> datetime:
    """Fim do dia de corte (horário de Brasília) em UTC; sem corte, agora."""
    if cutoff is None:
        return utcnow()
    return min(brasilia_day_range_utc(cutoff, cutoff)[1], utcnow())


def _state_at(moment: datetime) -> tuple[dict, dict]:
    """Etapa e status de cada negócio num momento (UTC), pelo histórico."""
    cache = request_cache("milestones")
    key = ("state", moment)
    if key in cache:
        return cache[key]
    stage_at: dict = {}
    for deal_id, to_stage in db.session.execute(
            select(DealStageChange.deal_id, DealStageChange.to_stage_id).where(DealStageChange.changed_at <= moment)
            .order_by(DealStageChange.changed_at, DealStageChange.id)):
        stage_at[deal_id] = to_stage
    status_at: dict = {}
    for deal_id, status in db.session.execute(
            select(DealStatusChange.deal_id, DealStatusChange.status).where(DealStatusChange.changed_at <= moment)
            .order_by(DealStatusChange.changed_at, DealStatusChange.id)):
        status_at[deal_id] = status
    # negócios sem registro de status (importados antes): vale o status atual com a data dele
    for deal_id, status, won, lost in db.session.execute(
            select(PipedriveDeal.id, PipedriveDeal.status, PipedriveDeal.won_time, PipedriveDeal.lost_time)
            .where(PipedriveDeal.status.in_(("won", "lost")), PipedriveDeal.id.notin_(select(DealStatusChange.deal_id)))):
        when = won if status == "won" else lost
        if when and when <= moment:
            status_at[deal_id] = status
    cache[key] = (stage_at, status_at)
    return cache[key]


def _held_people_after(moment: datetime) -> dict[int, list]:
    """{pessoa: [datas de reuniões realizadas até o momento]}."""
    held = held_dates()
    deal_ids = [k for k in held if k > 0]
    person_of = dict(db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                        .where(PipedriveDeal.id.in_(deal_ids or [0]))).all())
    activity_people = dict(db.session.execute(select(PipedriveActivity.id, PipedriveActivity.person_id).where(
        PipedriveActivity.id.in_([-k for k in held if k < 0] or [0]))).all())
    result: dict[int, list] = {}
    for key, (when, _owner) in held.items():
        person = person_of.get(key) if key > 0 else activity_people.get(-key)
        if person and when <= moment:
            result.setdefault(person, []).append(when)
    return result


def _last_booking_before(deal_id: int, moment: datetime) -> Booking | None:
    found = None
    for booking in bookings():
        if booking.deal_id == deal_id and booking.when <= moment:
            found = booking
    return found


def noshow_dates(cutoff: date | None = None) -> dict:
    """No-shows pelo desfecho final: negócios que caíram em "Reagendar" e, no dia de corte (fim do período;
    sem corte, agora), continuam lá, sem ganho nem perda, e sem reunião realizada com a pessoa depois.
    Data = a última entrada em "Reagendar"; crédito = o SDR do agendamento anterior."""
    cache = request_cache("milestones")
    key = ("noshow", cutoff)
    if key in cache:
        return cache[key]
    stage = milestone_stage("noshow")
    result: dict = {}
    if stage is not None:
        moment = _cutoff_utc(cutoff)
        stage_at, status_at = _state_at(moment)
        held_people = _held_people_after(moment)
        alive = {d: (owner, person) for d, owner, person in db.session.execute(
            select(PipedriveDeal.id, PipedriveDeal.owner_id, PipedriveDeal.person_id)
            .where(PipedriveDeal.status != "deleted"))}
        last: dict = {}
        for deal_id, when, owner in db.session.execute(
                select(DealStageChange.deal_id, DealStageChange.changed_at, DealStageChange.owner_id)
                .where(DealStageChange.to_stage_id == stage.id, DealStageChange.changed_at <= moment)
                .order_by(DealStageChange.changed_at)):
            if deal_id in alive:
                last[deal_id] = (when, owner)
        for deal_id, (when, owner) in last.items():
            if stage_at.get(deal_id) != stage.id or status_at.get(deal_id, "open") != "open":
                continue  # voltou a ser agendado, foi ganho ou perdido: o desfecho final é outro
            person = alive[deal_id][1]
            if person and any(h >= when - timedelta(days=1) for h in held_people.get(person, [])):
                continue  # a reunião aconteceu depois (o negócio é que ficou parado em "Reagendar")
            booking = _last_booking_before(deal_id, when)
            if booking and booking.sdr:
                result[deal_id] = (when, booking.sdr)
            elif owner and not hidden_at(owner, when):
                result[deal_id] = (when, owner)
            else:
                result[deal_id] = (when, booking.sdr if booking else owner)
    cache[key] = result
    return result


def lost_dates(cutoff: date | None = None) -> dict:
    """Perdidos depois de agendar, pelo desfecho final: negócios do funil de pré-vendas que tiveram reunião
    agendada, foram perdidos e continuam perdidos no dia de corte, sem reunião realizada com a pessoa depois do
    agendamento. Data = a da perda; crédito = o SDR do agendamento. Um negócio é realizada, no-show ou
    perdido, nunca dois ao mesmo tempo."""
    cache = request_cache("milestones")
    key = ("lost", cutoff)
    if key in cache:
        return cache[key]
    stage = milestone_stage("reuniao")
    result: dict = {}
    if stage is not None:
        moment = _cutoff_utc(cutoff)
        _stage_at, status_at = _state_at(moment)
        held_people = _held_people_after(moment)
        lost_at: dict = {}
        for deal_id, when in db.session.execute(
                select(DealStatusChange.deal_id, DealStatusChange.changed_at)
                .where(DealStatusChange.status == "lost", DealStatusChange.pipeline_id == stage.pipeline_id,
                       DealStatusChange.changed_at <= moment)
                .order_by(DealStatusChange.changed_at)):
            lost_at[deal_id] = when  # a última perda até o corte
        for deal_id, when in db.session.execute(
                select(PipedriveDeal.id, PipedriveDeal.lost_time)
                .where(PipedriveDeal.pipeline_id == stage.pipeline_id, PipedriveDeal.status == "lost",
                       PipedriveDeal.lost_time.isnot(None), PipedriveDeal.lost_time <= moment,
                       PipedriveDeal.id.notin_(select(DealStatusChange.deal_id)))):
            lost_at.setdefault(deal_id, when)
        person_of = dict(db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                            .where(PipedriveDeal.id.in_(list(lost_at) or [0]))).all())
        for deal_id, when in lost_at.items():
            if status_at.get(deal_id) != "lost":
                continue  # reaberto ou ganho depois
            booking = _last_booking_before(deal_id, when + timedelta(hours=1))
            if booking is None:
                continue  # perdido sem nunca ter agendado
            person = person_of.get(deal_id)
            if person and any(h >= booking.when for h in held_people.get(person, [])):
                continue  # a reunião aconteceu: conta como realizada
            result[deal_id] = (when, booking.sdr)
    cache[key] = result
    return result


def _ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def show_rate_of(funnel: "Funnel", has_noshow: bool | None = None) -> float | None:
    """Comparecimento: realizadas ÷ (realizadas + no-shows + perdidos depois de agendar); sem a etapa de
    no-show, realizadas ÷ agendadas."""
    if has_noshow is None:
        has_noshow = milestone_stage("noshow") is not None
    base = funnel.meetings + funnel.noshow + funnel.lost if has_noshow else funnel.scheduled
    return min(funnel.meetings / base, 1.0) if base and funnel.meetings else (0.0 if base else None)


def held_source() -> str:
    """De onde vêm as reuniões realizadas (para explicar na tela)."""
    stage = milestone_stage("realizada")
    return f'etapa "{stage.name}"' if stage else "atividades do tipo Reunião concluídas"


def count_by_owner(reached: dict, start: date, end: date) -> dict[int | None, int]:
    begin, finish = brasilia_day_range_utc(start, end)
    counts: dict = {}
    for when, owner in reached.values():
        if begin <= when < finish:
            counts[owner] = counts.get(owner, 0) + 1
    return counts


def calls_by_owner(start: date, end: date) -> dict[int | None, list[int]]:
    """{dono: [ligações, atendidas]}"""
    begin, finish = brasilia_day_range_utc(start, end)
    rows = db.session.execute(
        select(PipedriveActivity.owner_id, func.count(),
               func.sum(db.case((PipedriveActivity.result == "atendida", 1), else_=0)))
        .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
               PipedriveActivity.redial.is_(False),
               PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)
        .group_by(PipedriveActivity.owner_id))
    return {owner: [int(total or 0), int(answered or 0)] for owner, total, answered in rows}


# ------------------------------------------------------------------ painel

@dataclass
class Funnel:
    calls: int = 0
    answered: int = 0
    decisor: int = 0
    meetings: int = 0  # reuniões realizadas (a meta)
    scheduled: int = 0  # reuniões agendadas (etapa do funil)
    noshow: int = 0  # no-shows (caiu em "Reagendar")
    lost: int = 0  # perdidos no pré-vendas depois de agendar
    messages: int = 0  # mensagens de WhatsApp
    reschedules: int = 0  # reentradas em "Reunião agendada" vindas de "Reagendar"
    bookings: int = 0  # todas as entradas em "Reunião agendada" no período
    by_call: int = 0  # agendadas creditadas pela regra da última ligação

    @property
    def touches(self) -> int:
        return self.calls + self.messages

    @property
    def show_rate(self) -> float | None:
        base = self.meetings + self.noshow + self.lost
        return self.meetings / base if base else None

    @staticmethod
    def pct(part: int, whole: int) -> float | None:
        return 100.0 * part / whole if whole else None

    @property
    def meetings_per_call(self) -> float | None:
        return self.meetings / self.calls if self.calls else None


REACH_FACTOR = 2  # ritmo acima do dobro da média do SDR = meta do mês fora de alcance
CONFORMITY_WARNING = 80.0  # abaixo disso o SDR (ou o time) está fora do ritmo


def conformity_level(value: float | None) -> str | None:
    """ok (no ritmo ou à frente) | atencao (80% a 99%) | fora (abaixo de 80%)."""
    if value is None:
        return None
    if value >= 100 - 1e-9:
        return "ok"
    return "atencao" if value >= CONFORMITY_WARNING else "fora"


@dataclass
class SdrPlan:
    owner_id: int
    name: str
    goal: int | None
    done: int = 0
    funnel: Funnel = field(default_factory=Funnel)
    team_rate_used: bool = False  # menos da metade do peso é do próprio SDR
    rate: float | None = None  # reuniões por ligação usada na conta (própria misturada com a do time)
    own_rate: float | None = None  # só do SDR, nos 90 dias
    own_weight: float = 0.0  # quanto da taxa usada é do próprio SDR (0 a 1)
    remaining: int = 0
    meetings_per_day: float | None = None
    calls_per_day: int | None = None
    # A conta pede mais que o dobro da média diária do SDR (ex.: muitas reuniões faltando e poucos dias):
    # a meta do mês ficou fora de alcance. O ritmo do dia passa a ser a média dele, e a conta fica só de aviso.
    out_of_reach: bool = False
    needed_calls: int | None = None  # ligações por dia que a conta pediria
    usual_calls: float | None = None  # média do SDR: ligações ÷ dias em que ligou
    today_calls: int = 0
    expected_now: int | None = None
    month_calls: int = 0
    month_messages: int = 0  # mensagens de WhatsApp no mês
    month_show: float | None = None  # comparecimento só do mês selecionado (sem misturar com o time)
    message_rate: float | None = None  # reuniões realizadas por mensagem de WhatsApp (90 dias, misturada com o time)
    messages_per_day: int | None = None  # WhatsApp por dia: mesma conta das ligações
    open_calls: int = 0  # ligações vencidas no mês e não concluídas (não contam)
    expected_done: float | None = None  # reuniões que já deveriam estar feitas, pelos dias úteis passados
    month_scheduled: int = 0  # reuniões agendadas no mês (etapa do funil, não é a meta)
    show_rate: float | None = None  # comparecimento usado na conta: realizadas ÷ agendadas (misturado com o time)
    scheduled_per_day: float | None = None  # agendadas por dia para chegar na meta de realizadas

    @property
    def conformity(self) -> float | None:
        """Conformidade: feitas ÷ esperadas até agora (100% = exatamente no ritmo da meta)."""
        if self.expected_done is None or not self.goal:
            return None
        return 100.0 * self.done / self.expected_done if self.expected_done else (100.0 if self.done else None)

    @property
    def conformity_level(self) -> str | None:
        return conformity_level(self.conformity)

    @property
    def progress(self) -> float | None:
        return min(100.0, 100.0 * self.done / self.goal) if self.goal else None

    @property
    def progress_raw(self) -> float | None:
        """Percentual real da meta (pode passar de 100: over meta)."""
        return 100.0 * self.done / self.goal if self.goal else None

    @property
    def over(self) -> int:
        return max(self.done - self.goal, 0) if self.goal else 0

    @property
    def calls_per_meeting(self) -> int | None:
        return round(1 / self.rate) if self.rate else None

    @property
    def pace(self) -> str | None:
        """ok | atras | None (sem meta ou sem conta possível)"""
        if self.expected_now is None:
            return None
        return "ok" if self.today_calls >= self.expected_now else "atras"


@dataclass
class Panel:
    month: date
    today: date
    is_current: bool
    is_future: bool
    decisor_stage: PipedriveStage | None
    meeting_stage: PipedriveStage | None  # reunião agendada (etapa do funil)
    workdays_total: int
    workdays_left: int
    workdays_passed: int
    team: Funnel
    team_rate: float | None
    sdrs: list
    rate_start: date
    rate_end: date
    holidays: list
    has_deals: bool
    has_calls: bool
    others: list = field(default_factory=list)
    held_stage: PipedriveStage | None = None  # reunião realizada (a meta); sem ela, atividades do tipo Reunião
    team_show: float | None = None  # comparecimento do time (realizadas ÷ agendadas, 90 dias)
    month_show: float | None = None  # comparecimento do time só no mês selecionado

    @property
    def scheduled_per_day_total(self) -> float | None:
        values = [s.scheduled_per_day for s in self.sdrs if s.scheduled_per_day is not None]
        return sum(values) if values else None

    @property
    def month_scheduled_total(self) -> int:
        return sum(s.month_scheduled for s in self.sdrs)

    @property
    def goal_total(self) -> int:
        return sum(s.goal or 0 for s in self.sdrs)

    @property
    def done_total(self) -> int:
        return sum(s.done for s in self.sdrs)

    @property
    def remaining_total(self) -> int:
        return sum(s.remaining for s in self.sdrs)

    @property
    def calls_per_day_total(self) -> int | None:
        values = [s.calls_per_day for s in self.sdrs if s.calls_per_day is not None]
        return sum(values) if values else None

    @property
    def messages_total(self) -> int:
        return sum(s.month_messages for s in self.sdrs)

    @property
    def today_calls_total(self) -> int:
        return sum(s.today_calls for s in self.sdrs)

    @property
    def progress(self) -> float | None:
        return min(100.0, 100.0 * self.done_total / self.goal_total) if self.goal_total else None

    @property
    def progress_raw(self) -> float | None:
        return 100.0 * self.done_total / self.goal_total if self.goal_total else None

    @property
    def over(self) -> int:
        return max(self.done_total - self.goal_total, 0) if self.goal_total else 0

    @property
    def expected_done_total(self) -> float | None:
        values = [s.expected_done for s in self.sdrs if s.expected_done is not None and s.goal]
        return sum(values) if values else None

    @property
    def conformity(self) -> float | None:
        expected = self.expected_done_total
        if expected is None:
            return None
        done = sum(s.done for s in self.sdrs if s.goal)
        return 100.0 * done / expected if expected else (100.0 if done else None)

    @property
    def conformity_level(self) -> str | None:
        return conformity_level(self.conformity)

    @property
    def behind_total(self) -> int:
        """Reuniões que faltam para o time voltar ao ritmo."""
        expected = self.expected_done_total or 0
        done = sum(s.done for s in self.sdrs if s.goal)
        return max(math.ceil(expected - done - 1e-9), 0)

    @property
    def expected_progress(self) -> float | None:
        """Quanto da meta já deveria estar feito, pelo número de dias úteis passados."""
        if not self.workdays_total:
            return None
        return 100.0 * self.workdays_passed / self.workdays_total


def build_panel(month: date) -> Panel:
    month = month_start(month)
    today = today_br()
    now = now_br()
    last_day = month_end(month)
    off = holidays()
    is_current = month == month_start(today)
    is_future = month > today
    total_days = workdays(month, last_day, off)
    if is_current:
        left = workdays(today, last_day, off)
        passed = workdays(month, today - timedelta(days=1), off) if today > month else 0
        # o dia de hoje conta como meio caminho andado, conforme o expediente
        passed_frac = passed + (day_fraction(now) if is_workday(today, off) else 0)
    elif is_future:
        left, passed_frac = total_days, 0
    else:
        left, passed_frac = 0, total_days

    decisor_stage = milestone_stage("decisor")
    meeting_stage = milestone_stage("reuniao")
    meeting_dates = held_dates()  # a meta é de reuniões realizadas

    # Taxas: últimos 90 dias até ontem (dia de hoje ainda incompleto)
    rate_end = today - timedelta(days=1)
    rate_start = rate_end - timedelta(days=RATE_DAYS - 1)
    calls = calls_by_owner(rate_start, rate_end)
    decisors = count_by_owner(conversation_dates(rate_start, rate_end), rate_start, rate_end)
    meetings = count_by_owner(meeting_dates, rate_start, rate_end)
    scheduled = count_by_owner(scheduled_dates(rate_start, rate_end), rate_start, rate_end)
    noshows = count_by_owner(noshow_dates(rate_end), rate_start, rate_end)
    losts = count_by_owner(lost_dates(rate_end), rate_start, rate_end)
    has_noshow = milestone_stage("noshow") is not None
    month_until = min(last_day, today) if not is_future else month
    month_scheduled = count_by_owner(scheduled_dates(month, month_until), month, month_until)
    month_meetings = count_by_owner(meeting_dates, month, min(last_day, today) if not is_future else month)
    month_calls = calls_by_owner(month, last_day)
    today_calls = calls_by_owner(today, today) if is_current else {}
    month_noshows = count_by_owner(noshow_dates(month_until), month, month_until)
    month_losts = count_by_owner(lost_dates(month_until), month, month_until)
    from .message_metrics import messages_by_owner_day
    rate_messages: dict = {}
    for (owner, _day), count in messages_by_owner_day(rate_start, rate_end).items():
        rate_messages[owner] = rate_messages.get(owner, 0) + count
    open_calls = dict(db.session.execute(  # vencidas no mês e não concluídas: não entram nas ligações
        select(PipedriveActivity.owner_id, func.count())
        .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(False),
               PipedriveActivity.occurred_at >= brasilia_day_range_utc(month, last_day)[0],
               PipedriveActivity.occurred_at < min(brasilia_day_range_utc(month, last_day)[1], utcnow()))
        .group_by(PipedriveActivity.owner_id)).all())
    goals = {g.owner_id: g.meetings for g in SalesGoal.query.filter_by(month=month)}

    owners = set(goals) | {o for o in calls if o} | {o for o in month_meetings if o} | {o for o in month_calls if o}
    # Só SDRs: closer, quem não prospecta e desligados saem (desligado fica se teve meta ou reunião no mês)
    # quem não foi SDR em nenhum dia do mês (o papel de cada época vale para aquela época)
    hidden = hidden_owner_ids(month, last_day)
    roles = dict(db.session.query(PipedriveUser.id, PipedriveUser.role).filter(PipedriveUser.id.in_(hidden or {0})))
    owners = {o for o in owners if o not in hidden
              or (roles.get(o) == "desligado" and (o in goals or month_meetings.get(o)))}
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    # Time = só os SDRs (closers e outros ficam de fora da taxa e do total)
    team = Funnel(calls=sum(calls.get(o, [0, 0])[0] for o in owners),
                  answered=sum(calls.get(o, [0, 0])[1] for o in owners),
                  decisor=sum(decisors.get(o, 0) for o in owners), meetings=sum(meetings.get(o, 0) for o in owners),
                  scheduled=sum(scheduled.get(o, 0) for o in owners),
                  noshow=sum(noshows.get(o, 0) for o in owners), lost=sum(losts.get(o, 0) for o in owners))
    team_rate = team.meetings_per_call
    team_show = show_rate_of(team, has_noshow)
    team_messages = sum(rate_messages.get(o, 0) for o in owners)
    team_message_rate = team.meetings / team_messages if team_messages else None
    from .call_metrics import overall_daily_average
    usual = overall_daily_average(list(owners))
    sdrs = []
    for owner in owners:
        own = calls.get(owner, [0, 0])
        plan = SdrPlan(owner_id=owner, name=names.get(owner, f"Usuário {owner}"), goal=goals.get(owner),
                       done=0 if is_future else month_meetings.get(owner, 0),
                       funnel=Funnel(own[0], own[1], decisors.get(owner, 0), meetings.get(owner, 0),
                                     scheduled.get(owner, 0), noshows.get(owner, 0), losts.get(owner, 0)),
                       month_scheduled=0 if is_future else month_scheduled.get(owner, 0),
                       today_calls=today_calls.get(owner, [0, 0])[0],
                       month_calls=month_calls.get(owner, [0, 0])[0])
        plan.own_rate = plan.funnel.meetings_per_call
        plan.funnel.messages = rate_messages.get(owner, 0)
        plan.open_calls = open_calls.get(owner, 0)
        month_base = month_meetings.get(owner, 0) + month_noshows.get(owner, 0) + month_losts.get(owner, 0)
        plan.month_show = month_meetings.get(owner, 0) / month_base if month_base else None
        if team_message_rate:
            plan.message_rate = ((plan.funnel.meetings + PRIOR_CALLS * team_message_rate)
                                 / (plan.funnel.messages + PRIOR_CALLS))
        if team_rate:
            plan.rate = (plan.funnel.meetings + PRIOR_CALLS * team_rate) / (plan.funnel.calls + PRIOR_CALLS)
            plan.own_weight = plan.funnel.calls / (plan.funnel.calls + PRIOR_CALLS)
        else:
            plan.rate, plan.own_weight = plan.own_rate, 1.0
        plan.team_rate_used = plan.own_weight < 0.5
        # base do comparecimento: realizadas + no-shows (reuniões que já tiveram desfecho) ou, sem a etapa
        # de no-show, as agendadas
        base = (plan.funnel.meetings + plan.funnel.noshow + plan.funnel.lost) if has_noshow \
            else plan.funnel.scheduled
        if team_show:
            plan.show_rate = min((plan.funnel.meetings + PRIOR_SCHEDULED * team_show) / (base + PRIOR_SCHEDULED), 1.0)
        elif base:
            plan.show_rate = min(plan.funnel.meetings / base, 1.0) or None
        if plan.goal is not None:
            plan.remaining = max(plan.goal - plan.done, 0)
            if not is_future and total_days:
                plan.expected_done = plan.goal * passed_frac / total_days
            if left and plan.remaining:
                plan.meetings_per_day = plan.remaining / left
                plan.scheduled_per_day = plan.meetings_per_day / (plan.show_rate or 1.0)
                if plan.rate:
                    plan.calls_per_day = math.ceil(plan.meetings_per_day / plan.rate - 1e-9)
                    plan.usual_calls = usual.get(owner)
                    if plan.usual_calls and plan.calls_per_day > REACH_FACTOR * plan.usual_calls:
                        plan.out_of_reach = True
                        plan.needed_calls = plan.calls_per_day
                        plan.calls_per_day = math.ceil(plan.usual_calls - 1e-9)
                        # o que dá para fazer no ritmo normal dele (não os números impossíveis da conta)
                        plan.meetings_per_day = plan.calls_per_day * plan.rate
                        plan.scheduled_per_day = plan.meetings_per_day / (plan.show_rate or 1.0)
            elif left:
                plan.meetings_per_day = plan.scheduled_per_day = 0.0
                plan.calls_per_day = 0
            if plan.meetings_per_day is not None and plan.message_rate:
                plan.messages_per_day = math.ceil(plan.meetings_per_day / plan.message_rate - 1e-9)
            if is_current and plan.calls_per_day is not None and is_workday(today, off):
                plan.expected_now = round(plan.calls_per_day * day_fraction(now))
        sdrs.append(plan)
    if not is_future:
        from .message_metrics import messages_by_owner_day
        month_messages: dict = {}
        for (owner, _day), count in messages_by_owner_day(month, min(last_day, today)).items():
            month_messages[owner] = month_messages.get(owner, 0) + count
        for plan in sdrs:
            plan.month_messages = month_messages.get(plan.owner_id, 0)
    sdrs.sort(key=lambda s: (s.goal is None, s.name.lower()))
    # Quem ficou com decisor/reuniões sem estar na lista (para o total do time bater e dar para conferir)
    other_ids = ({o for o in decisors} | {o for o in meetings} | {o for o in month_meetings}) - owners
    all_roles = dict(db.session.query(PipedriveUser.id, PipedriveUser.role))
    others = sorted(({"name": names.get(o, "Sem dono") if o else "Sem dono",
                      "role": PD_ROLES.get(all_roles.get(o), "") if o else "",
                      "calls": calls.get(o, [0, 0])[0], "decisor": decisors.get(o, 0), "meetings": meetings.get(o, 0),
                      "scheduled": scheduled.get(o, 0),
                      "month": month_meetings.get(o, 0)} for o in other_ids), key=lambda r: -r["meetings"])

    return Panel(
        month=month, today=today, is_current=is_current, is_future=is_future,
        decisor_stage=decisor_stage, meeting_stage=meeting_stage, held_stage=milestone_stage("realizada"),
        workdays_total=total_days, workdays_left=left, workdays_passed=passed_frac,
        team=team, team_rate=team_rate, team_show=team_show, sdrs=sdrs, rate_start=rate_start, rate_end=rate_end,
        month_show=_ratio(sum(month_meetings.get(o, 0) for o in owners),
                          sum(month_meetings.get(o, 0) + month_noshows.get(o, 0) + month_losts.get(o, 0)
                              for o in owners)),
        holidays=sorted(d for d in off if month <= d <= last_day),
        has_deals=db.session.query(PipedriveDeal.id).first() is not None,
        has_calls=db.session.query(PipedriveActivity.id).first() is not None,
        others=others,
    )


FUNNEL_PERIODS = ("mes", 7, 30, 90, 180, 365)
# padrão: o mês da meta, para o funil bater com os números da meta (a taxa da meta de ligações continua em 90 dias)
DEFAULT_FUNNEL_DAYS = "mes"


@dataclass
class FunnelTable:
    days: object  # "mes" (o mês da meta) ou um número de dias até ontem
    start: date
    end: date
    rows: list  # (nome, Funnel) por SDR
    team: Funnel
    others: list

    @property
    def label(self) -> str:
        if self.days == "mes":
            return "no mês da meta"
        return f"últimos {self.days} dias"


def funnel_table(panel: "Panel", days=RATE_DAYS) -> FunnelTable:
    """Funil por SDR num período. "mes" = o mesmo período da meta (do dia 1 até hoje), para os números
    baterem com os da meta; um número = os últimos N dias até ontem (90 = o período da taxa da meta)."""
    if days == "mes":
        start, end = panel.month, min(month_end(panel.month), panel.today)
    else:
        end = panel.today - timedelta(days=1)
        start = end - timedelta(days=days - 1)
    calls = calls_by_owner(start, end)
    decisors = count_by_owner(conversation_dates(start, end), start, end)
    meetings = count_by_owner(held_dates(), start, end)
    unique = scheduled_in(start, end)
    scheduled = count_by_owner({k: (b.when, b.sdr) for k, b in unique.items()}, start, end)
    noshows = count_by_owner(noshow_dates(end), start, end)
    losts = count_by_owner(lost_dates(end), start, end)
    from .message_metrics import messages_by_owner_day
    messages: dict = {}
    for (owner, _day), count in messages_by_owner_day(start, end).items():
        messages[owner] = messages.get(owner, 0) + count
    extra: dict = {}  # SDR -> [total de agendamentos, reagendamentos, pela última ligação]
    for booking in bookings_in(start, end):
        if booking.reschedule:
            item = extra.setdefault(booking.sdr, [0, 0, 0])
            item[0] += 1
            item[1] += 1
    for booking in unique.values():
        item = extra.setdefault(booking.sdr, [0, 0, 0])
        item[0] += 1
        item[2] += booking.reason == "ligacao"
    rows = []
    team = Funnel()
    owners = {s.owner_id for s in panel.sdrs}
    for plan in panel.sdrs:
        own = calls.get(plan.owner_id, [0, 0])
        more = extra.get(plan.owner_id, [0, 0, 0])
        funnel = Funnel(own[0], own[1], decisors.get(plan.owner_id, 0), meetings.get(plan.owner_id, 0),
                        scheduled.get(plan.owner_id, 0), noshows.get(plan.owner_id, 0),
                        losts.get(plan.owner_id, 0), messages.get(plan.owner_id, 0), more[1], more[0], more[2])
        rows.append((plan.name, funnel))
        for attr in ("calls", "answered", "decisor", "meetings", "scheduled", "noshow", "lost", "messages",
                     "reschedules", "bookings", "by_call"):
            setattr(team, attr, getattr(team, attr) + getattr(funnel, attr))
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    roles = dict(db.session.query(PipedriveUser.id, PipedriveUser.role))
    other_ids = ({o for o in decisors} | {o for o in meetings} | {o for o in scheduled}) - owners
    others = sorted(({"name": names.get(o, "Sem dono") if o else "Sem dono",
                      "role": PD_ROLES.get(roles.get(o), "") if o else "",
                      "calls": calls.get(o, [0, 0])[0], "decisor": decisors.get(o, 0),
                      "scheduled": scheduled.get(o, 0), "meetings": meetings.get(o, 0)} for o in other_ids),
                    key=lambda r: -r["meetings"])
    return FunnelTable(days, start, end, rows, team, others)


@dataclass
class FunnelStep:
    label: str
    value: int
    rate: float | None  # % sobre a etapa anterior
    width: float  # largura da barra (0 a 100)
    hint: str = ""


def funnel_steps(funnel: "Funnel") -> list[FunnelStep]:
    """Funil de prospecção com toques de todos os canais: Toques (ligações + WhatsApp) -> Conversaram com o
    cliente -> Reuniões agendadas (negócios únicos) -> Reuniões realizadas (a meta). Nenhuma etapa passa de 100%:
    toda conversa veio de um toque, todo agendado conversou, e as realizadas são medidas pelo comparecimento
    (realizadas ÷ realizadas + no-shows + perdidos), porque podem vir de agendamentos de meses anteriores."""
    values = [("Toques (ligações + WhatsApp)", funnel.touches, "", None),
              ("Conversaram com o cliente", funnel.decisor, "dos toques", None),
              ("Reuniões agendadas", funnel.scheduled, "das conversas", None),
              ("Reuniões realizadas", funnel.meetings, "de comparecimento", funnel.show_rate)]
    top = math.log10(max(funnel.touches, funnel.decisor, funnel.scheduled, funnel.meetings, 1) + 1)
    steps: list[FunnelStep] = []
    previous_width = 100.0
    for index, (label, value, hint, fixed_rate) in enumerate(values):
        width = 100.0 if index == 0 else 34 + 66 * math.log10(value + 1) / top
        width = min(width, previous_width - (7 if index else 0))
        if fixed_rate is not None or index == len(values) - 1:
            rate = None if fixed_rate is None else 100.0 * fixed_rate
        else:
            rate = None if index == 0 or not steps[-1].value else 100.0 * value / steps[-1].value
        steps.append(FunnelStep(label, value, rate, max(width, 26), hint))
        previous_width = steps[-1].width
    return steps


def suggested_goals(month: date, owner_ids) -> tuple[dict, date | None]:
    """Mês sem nenhuma meta para essas pessoas: as metas do último mês que teve, para o admin conferir e salvar
    (as metas não passam sozinhas de um mês para o outro)."""
    owner_ids = [o for o in owner_ids if o] or [0]
    if SalesGoal.query.filter(SalesGoal.month == month, SalesGoal.owner_id.in_(owner_ids)).first():
        return {}, None
    last = db.session.scalar(select(func.max(SalesGoal.month)).where(SalesGoal.month < month,
                                                                     SalesGoal.owner_id.in_(owner_ids)))
    if last is None:
        return {}, None
    goals = SalesGoal.query.filter(SalesGoal.month == last, SalesGoal.owner_id.in_(owner_ids))
    return {g.owner_id: g.meetings for g in goals}, last


def goal_candidates() -> list[PipedriveUser]:
    """SDRs que podem receber meta: quem fez ligação nos últimos 90 dias, é dono de negócio ou já tem meta."""
    since = utcnow() - timedelta(days=RATE_DAYS)
    ids = set(db.session.scalars(select(PipedriveActivity.owner_id).where(
        PipedriveActivity.channel == "ligacao", PipedriveActivity.occurred_at >= since).distinct()))
    ids |= set(db.session.scalars(select(PipedriveDeal.owner_id).distinct()))
    ids |= set(db.session.scalars(select(SalesGoal.owner_id).distinct()))
    ids.discard(None)
    ids -= hidden_owner_ids()
    return PipedriveUser.query.filter(PipedriveUser.id.in_(ids or [0])).order_by(PipedriveUser.name).all()



# ------------------------------------------------------------- dia a dia

@dataclass
class DaySdr:
    owner_id: int
    name: str
    calls: int = 0
    target: int | None = None  # ligações que precisava fazer naquele dia
    remaining: int = 0  # reuniões realizadas que faltavam para a meta do mês no começo do dia
    answered: int = 0
    meetings: int = 0  # reuniões agendadas naquele dia
    messages: int = 0  # mensagens de WhatsApp naquele dia
    meeting_target: float | None = None  # agendadas que precisava fazer no dia (a meta do dia)
    held: int = 0  # reuniões realizadas naquele dia (a meta do mês)

    @property
    def meeting_hit(self) -> bool | None:
        """Bateu a meta de reuniões do dia (a meta principal)."""
        if self.meeting_target is None:
            return None
        return self.meetings >= self.meeting_target - 1e-9

    @property
    def meeting_pct(self) -> float | None:
        return 100.0 * self.meetings / self.meeting_target if self.meeting_target else None

    @property
    def hit(self) -> bool | None:
        """Bateu as ligações que a conta reversa pedia (apoio)."""
        return None if self.target is None else self.calls >= self.target

    @property
    def pct(self) -> float | None:
        return 100.0 * self.calls / self.target if self.target else None


@dataclass
class DayRow:
    day: date
    sdrs: list = field(default_factory=list)

    @property
    def calls(self) -> int:
        return sum(s.calls for s in self.sdrs)

    @property
    def target(self) -> int | None:
        targets = [s.target for s in self.sdrs if s.target is not None]
        return sum(targets) if targets else None

    @property
    def answered(self) -> int:
        return sum(s.answered for s in self.sdrs)

    @property
    def meetings(self) -> int:
        return sum(s.meetings for s in self.sdrs)

    @property
    def messages(self) -> int:
        return sum(s.messages for s in self.sdrs)

    @property
    def held(self) -> int:
        return sum(s.held for s in self.sdrs)

    @property
    def meeting_target(self) -> float | None:
        targets = [s.meeting_target for s in self.sdrs if s.meeting_target is not None]
        return sum(targets) if targets else None

    @property
    def meeting_pct(self) -> float | None:
        return 100.0 * self.meetings / self.meeting_target if self.meeting_target else None

    @property
    def meeting_hit(self) -> bool | None:
        target = self.meeting_target
        return None if target is None else self.meetings >= target - 1e-9

    @property
    def pct(self) -> float | None:
        return 100.0 * self.calls / self.target if self.target else None


def daily_view(panel: Panel) -> list[DayRow]:
    """Cada dia útil do mês (até hoje), por SDR: a meta de reuniões do dia e as reuniões marcadas,
    e, de apoio, as ligações que isso pedia e as feitas.

    A meta de reuniões de cada dia é a conta como estava no começo daquele dia: reuniões que ainda
    faltavam para a meta do mês ÷ dias úteis que restavam (contando ele). As ligações do dia são essa
    meta ÷ a taxa ligação→reunião (a atual, 90 dias até ontem).
    """
    if panel.is_future:
        return []
    month, last_day = panel.month, month_end(panel.month)
    until = min(last_day, panel.today)
    off = holidays()
    owners = {s.owner_id: s for s in panel.sdrs}
    begin, finish = brasilia_day_range_utc(month, until)
    calls: dict[tuple[int, date], int] = {}
    answered: dict[tuple[int, date], int] = {}
    for owner, occurred, result in db.session.execute(
            select(PipedriveActivity.owner_id, PipedriveActivity.occurred_at, PipedriveActivity.result)
            .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
                   PipedriveActivity.redial.is_(False),
                   PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish,
                   PipedriveActivity.owner_id.in_(list(owners) or [0]))):
        key = (owner, (occurred + BRASILIA_OFFSET).date())
        calls[key] = calls.get(key, 0) + 1
        if result == "atendida":
            answered[key] = answered.get(key, 0) + 1
    from .message_metrics import messages_by_owner_day
    messages = messages_by_owner_day(month, until, list(owners))
    held_on: dict[int, list[date]] = {}
    for when, owner in held_dates().values():
        day = (when + BRASILIA_OFFSET).date()
        if month <= day <= last_day and owner in owners:
            held_on.setdefault(owner, []).append(day)
    scheduled_on: dict[int, list[date]] = {}
    for when, owner in scheduled_dates(month, last_day).values():  # negócios únicos: a meta do dia cobra estes
        day = (when + BRASILIA_OFFSET).date()
        if month <= day <= last_day and owner in owners:
            scheduled_on.setdefault(owner, []).append(day)

    rows = []
    day = month
    while day <= until:
        if is_workday(day, off):
            left = workdays(day, last_day, off)
            row = DayRow(day)
            for owner, plan in owners.items():
                item = DaySdr(owner, plan.name, calls=calls.get((owner, day), 0),
                              messages=messages.get((owner, day), 0),
                              answered=answered.get((owner, day), 0),
                              meetings=sum(1 for d in scheduled_on.get(owner, []) if d == day),
                              held=sum(1 for d in held_on.get(owner, []) if d == day))
                if plan.goal is not None:
                    done_before = sum(1 for d in held_on.get(owner, []) if d < day)
                    item.remaining = max(plan.goal - done_before, 0)
                    if left:
                        # agendadas do dia = realizadas que faltam ÷ dias úteis ÷ comparecimento
                        item.meeting_target = item.remaining / left / (plan.show_rate or 1.0)
                    if not item.remaining:
                        item.target = 0
                    elif left and plan.rate:
                        item.target = math.ceil(item.remaining / left / plan.rate - 1e-9)
                row.sdrs.append(item)
            rows.append(row)
        day += timedelta(days=1)
    return rows


@dataclass
class DayDeal:
    kind: str  # agendada | realizada | noshow | perdido | fora (mudou de etapa no dia, mas não contou no dia)
    when: datetime | None  # UTC
    deal_id: int | None
    title: str
    person: str
    credited_id: int | None
    credited: str
    owner: str  # dono do negócio no Pipedrive
    stage: str  # etapa atual
    exact: bool  # histórico exato buscado no Pipedrive (senão a data é aproximada)
    note: str = ""
    attribution: str = ""  # motivo do crédito (agendadas): quem moveu, dono do negócio ou última ligação

    @property
    def url(self) -> str | None:
        return f"https://app.pipedrive.com/deal/{self.deal_id}" if self.deal_id else None

    @property
    def date_label(self) -> str:
        return f"{self.when + BRASILIA_OFFSET:%d/%m %H:%M}" if self.when else "—"

    @property
    def hour(self) -> str:
        """Hora no horário de Brasília."""
        return f"{self.when + BRASILIA_OFFSET:%H:%M}" if self.when else "—"


def day_deals(panel: "Panel", day: date, only_owner: int | None = None) -> list[DayDeal]:
    """Os negócios por trás dos números de um dia: reuniões agendadas e realizadas que contaram (e para
    quem), e os negócios que mudaram de etapa no dia mas não contaram nele (com o motivo)."""
    begin, finish = brasilia_day_range_utc(day, day)
    sdr_ids = {s.owner_id for s in panel.sdrs}
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    hidden = hidden_owner_ids(day, day)
    day_bookings = scheduled_in(day, day)
    scheduled = {k: (b.when, b.sdr) for k, b in day_bookings.items()}
    first_booking: dict = {}
    for booking in bookings():
        first_booking.setdefault(booking.deal_id, (booking.when, booking.sdr))
    held = held_dates()
    picked: list[tuple[str, object, datetime, int | None]] = []
    for deal_id, (when, owner) in scheduled.items():
        if begin <= when < finish:
            picked.append(("agendada", deal_id, when, owner))
    for key, (when, owner) in held.items():
        if begin <= when < finish:
            picked.append(("realizada", key, when, owner))
    for key, (when, owner) in noshow_dates().items():  # desfecho final até agora
        if begin <= when < finish:
            picked.append(("noshow", key, when, owner))
    for key, (when, owner) in lost_dates().items():
        if begin <= when < finish:
            picked.append(("perdido", key, when, owner))
    counted = {key for kind, key, _w, _o in picked if kind == "agendada"}
    # Mudaram de etapa no dia (no funil da reunião agendada, na etapa dela ou depois) e não contaram no dia
    if panel.meeting_stage is not None:
        from .pipeline import closer_pipeline

        closer = closer_pipeline()
        later = select(PipedriveStage.id).where(
            (PipedriveStage.pipeline_id == panel.meeting_stage.pipeline_id)
            & (PipedriveStage.order_nr >= panel.meeting_stage.order_nr)
            | (PipedriveStage.pipeline_id == (closer.id if closer else -1)))
        for deal_id, when, owner in db.session.execute(
                select(PipedriveDeal.id, PipedriveDeal.stage_change_time, PipedriveDeal.owner_id)
                .where(PipedriveDeal.stage_id.in_(later), PipedriveDeal.status != "deleted",
                       PipedriveDeal.stage_change_time >= begin, PipedriveDeal.stage_change_time < finish)):
            if deal_id not in counted and deal_id not in {k for kind, k, _w, _o in picked
                                                          if kind in ("realizada", "noshow", "perdido")}:
                picked.append(("fora", deal_id, when, first_booking.get(deal_id, (None, owner))[1]))
    deal_ids = [k for _kind, k, _w, _o in picked if isinstance(k, int) and k > 0]
    activity_ids = [-k for _kind, k, _w, _o in picked if isinstance(k, int) and k < 0]
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_(deal_ids or [0]))}
    activities = {a.id: a for a in PipedriveActivity.query.filter(PipedriveActivity.id.in_(activity_ids or [0]))}
    people_ids = {d.person_id for d in deals.values() if d.person_id} | {a.person_id for a in activities.values()
                                                                          if a.person_id}
    people = dict(db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name)
                                     .where(PipedrivePerson.id.in_(list(people_ids) or [0]))).all())
    stages = {s.id: s for s in PipedriveStage.query.all()}
    pipelines = {p.id: p.name for p in PipedrivePipeline.query.all()}
    result = []
    for kind, key, when, owner in picked:
        if only_owner is not None and owner != only_owner:
            continue  # SDR vendo só os próprios números
        activity = activities.get(-key) if key < 0 else None
        deal = deals.get(key) if key > 0 else None
        stage = stages.get(deal.stage_id) if deal else None
        stage_label = ""
        if stage:
            stage_label = stage.name or ""
            if stage.pipeline_id != (panel.meeting_stage.pipeline_id if panel.meeting_stage else None):
                stage_label += f" ({pipelines.get(stage.pipeline_id) or 'outro funil'})"
        if deal and deal.status in ("won", "lost"):
            stage_label += " · ganho" if deal.status == "won" else " · perdido"
        note = ""
        if kind == "fora":
            recorded = first_booking.get(key)
            if recorded:
                note = f"Contou em {(recorded[0] + BRASILIA_OFFSET):%d/%m} (data registrada da reunião agendada)"
            else:
                note = ("Não passou pela etapa de reunião agendada no histórico registrado"
                        " (ex.: foi direto para o funil dos closers)")
            if deal and deal.history_at is None:
                note += "; histórico aproximado: rode Buscar histórico dos negócios"
        elif owner is None or owner in hidden or owner not in sdr_ids:
            note = "Creditada a quem não está na lista de SDRs"
        if kind == "perdido" and deal and deal.lost_reason:
            note = (note + "; " if note else "") + f"Motivo da perda: {group_of(deal.lost_reason)}"
        person_id = (deal.person_id if deal else activity.person_id if activity else None)
        result.append(DayDeal(
            kind=kind, when=when, deal_id=deal.id if deal else None,
            title=(deal.title if deal else (activity.subject if activity else "")) or f"Negócio {key}",
            person=people.get(person_id, "") if person_id else "",
            credited_id=owner, credited=names.get(owner, "Sem SDR") if owner else "Sem SDR",
            owner=names.get(deal.owner_id, "—") if deal and deal.owner_id else "—",
            stage=stage_label or ("Atividade de reunião" if activity else "—"),
            exact=bool(deal.history_at) if deal else True, note=note,
            attribution=ATTRIBUTION[day_bookings[key].reason] if kind == "agendada" and key in day_bookings else ""))
    order = {"agendada": 0, "realizada": 1, "noshow": 2, "perdido": 3, "fora": 4}
    return sorted(result, key=lambda d: (order[d.kind], d.credited.lower(), d.when or datetime.min))


def period_deals(start: date, end: date, kind: str = "noshow", only_owner: int | None = None) -> list[DayDeal]:
    """Negócios de um tipo (no-show) no período, mais recentes primeiro, para o relatório."""
    begin, finish = brasilia_day_range_utc(start, end)
    sources = {"noshow": noshow_dates(end), "perdido": lost_dates(end)}  # desfecho no fim do período
    kinds = ("noshow", "perdido") if kind == "ausencias" else (kind,)
    picked = [(k, when, owner, source_kind) for source_kind in kinds
              for k, (when, owner) in sources.get(source_kind, {}).items()
              if begin <= when < finish and (only_owner is None or owner == only_owner)]
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_([p[0] for p in picked] or [0]))}
    people = dict(db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name).where(
        PipedrivePerson.id.in_([d.person_id for d in deals.values() if d.person_id] or [0]))).all())
    names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
    stages = {st.id: st.name for st in PipedriveStage.query.all()}
    rows = []
    for key, when, owner, source_kind in picked:
        deal = deals.get(key)
        if deal is None:
            continue
        stage = stages.get(deal.stage_id, "—")
        if deal.status in ("won", "lost"):
            stage += " · ganho" if deal.status == "won" else " · perdido"
        rows.append(DayDeal(kind=source_kind, when=when, deal_id=deal.id, title=deal.title or f"Negócio {deal.id}",
                            person=people.get(deal.person_id, ""), credited_id=owner,
                            credited=names.get(owner, "Sem SDR") if owner else "Sem SDR",
                            owner=names.get(deal.owner_id, "—") if deal.owner_id else "—",
                            stage=stage, exact=bool(deal.history_at),
                            note=group_of(deal.lost_reason) if source_kind == "perdido" and deal.lost_reason else ""))
    return sorted(rows, key=lambda d: d.when or datetime.min, reverse=True)

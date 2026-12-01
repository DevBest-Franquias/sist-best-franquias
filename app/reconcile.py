"""Conferência com o Pipedrive: cada número do painel de Metas ao lado do equivalente no Insights do Pipedrive,
com a diferença e o motivo, e as listas de negócios que explicam cada diferença."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import func, select

from .goals import (
    held_dates,
    lost_dates,
    noshow_dates,
    scheduled_in,
    bookings,
    ATTRIBUTION,
)
from .models import (
    DealOwnerChange,
    DealStatusChange,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePerson,
    PipedriveStage,
    PipedriveUser,
    db,
    hidden_owner_ids,
)
from .normalize import BRASILIA_OFFSET
from .pipedrive import brasilia_day_range_utc, milestone_stage

PHONE_IN_TITLE = r"[0-9]{4}"


@dataclass
class DealLine:
    """Uma linha das listas de conferência."""
    deal_id: int
    title: str
    person: str
    sdr: str
    when: datetime | None  # UTC
    sales_stage: str  # etapa no funil de vendas (o da reunião realizada)
    pre_stage: str  # etapa no funil de pré-vendas
    note: str = ""

    @property
    def url(self) -> str:
        return f"https://app.pipedrive.com/deal/{self.deal_id}"

    @property
    def date_label(self) -> str:
        return f"{self.when + BRASILIA_OFFSET:%d/%m/%Y}" if self.when else "—"


@dataclass
class Check:
    """Uma linha da tabela de conferência."""
    indicator: str
    system: int
    pipedrive: int | None
    reason: str
    by_sdr: list = field(default_factory=list)  # (nome, sistema, pipedrive)
    anchor: str = ""

    @property
    def diff(self) -> int | None:
        return None if self.pipedrive is None else self.system - self.pipedrive


@dataclass
class Conference:
    start: date
    end: date
    checks: list
    held_without_win: list  # (a) realizada sem ganho no pré-vendas
    win_without_held: list  # (b) ganho no pré-vendas sem realizada
    scheduled_diff: list  # agendadas únicas que só um dos lados conta
    by_call: list  # agendadas creditadas pela última ligação
    leads_without_sdr: list
    reasons: list  # motivos de perda fora do padrão


def _sdr_ids(start: date, end: date) -> set[int]:
    hidden = hidden_owner_ids(start, end)
    return {u for (u,) in db.session.query(PipedriveUser.id)} - hidden


def _names() -> dict:
    return {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}


def _stage_label(deal: PipedriveDeal | None, stages: dict) -> str:
    if deal is None:
        return "—"
    label = stages.get(deal.stage_id, "—")
    if deal.status in ("won", "lost"):
        label += " · ganho" if deal.status == "won" else " · perdido"
    return label


def _deals_by_person(pipeline_id: int | None) -> dict:
    """{pessoa: negócio mais recente no funil}."""
    result: dict = {}
    if pipeline_id is None:
        return result
    for deal in PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == pipeline_id,
                                           PipedriveDeal.status != "deleted").order_by(PipedriveDeal.add_time):
        if deal.person_id:
            result[deal.person_id] = deal
    return result


def won_in_pre_sales(start: date, end: date) -> dict[int, datetime]:
    """Negócios ganhos no funil de pré-vendas no período (a definição de "realizada" do Insights)."""
    stage = milestone_stage("reuniao")
    if stage is None:
        return {}
    begin, finish = brasilia_day_range_utc(start, end)
    won: dict = {}
    for deal_id, when in db.session.execute(
            select(DealStatusChange.deal_id, DealStatusChange.changed_at)
            .where(DealStatusChange.status == "won", DealStatusChange.pipeline_id == stage.pipeline_id,
                   DealStatusChange.changed_at >= begin, DealStatusChange.changed_at < finish)):
        won.setdefault(deal_id, when)
    for deal_id, when in db.session.execute(
            select(PipedriveDeal.id, PipedriveDeal.won_time)
            .where(PipedriveDeal.status == "won", PipedriveDeal.won_time >= begin, PipedriveDeal.won_time < finish,
                   PipedriveDeal.id.notin_(select(DealStatusChange.deal_id)))):
        deal = db.session.get(PipedriveDeal, deal_id)
        if deal and deal.pipeline_id == stage.pipeline_id:
            won.setdefault(deal_id, when)
    # o Insights olha o status de hoje: ganho depois reaberto ou perdido não conta
    still_won = {d for (d,) in db.session.query(PipedriveDeal.id).filter(PipedriveDeal.status == "won")}
    return {k: v for k, v in won.items() if k in still_won}


def leads_without_sdr() -> list[PipedriveDeal]:
    """Negócios abertos no funil de pré-vendas cujo dono não é SDR (ninguém está prospectando)."""
    stage = milestone_stage("reuniao")
    if stage is None:
        return []
    hidden = hidden_owner_ids()
    return (PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == stage.pipeline_id, PipedriveDeal.status == "open")
            .filter(db.or_(PipedriveDeal.owner_id.is_(None), PipedriveDeal.owner_id.in_(hidden or {0})))
            .order_by(PipedriveDeal.owner_id, PipedriveDeal.add_time.desc()).all())


def leads_passed(start: date, end: date) -> dict[int, int]:
    """Leads passados aos SDRs no período: negócios do pré-vendas que passaram a ter um SDR como dono (troca de
    dono ou criação já com o SDR), contados uma vez por negócio e SDR."""
    stage = milestone_stage("reuniao")
    if stage is None:
        return {}
    begin, finish = brasilia_day_range_utc(start, end)
    sdrs = _sdr_ids(start, end)
    seen: set = set()
    counts: Counter = Counter()
    for deal_id, owner in db.session.execute(
            select(DealOwnerChange.deal_id, DealOwnerChange.to_owner_id)
            .where(DealOwnerChange.changed_at >= begin, DealOwnerChange.changed_at < finish,
                   DealOwnerChange.pipeline_id == stage.pipeline_id)):
        if owner in sdrs and (deal_id, owner) not in seen:
            seen.add((deal_id, owner))
            counts[owner] += 1
    return dict(counts)


def conference(start: date, end: date) -> Conference:
    names = _names()
    sdrs = _sdr_ids(start, end)
    stages = {s.id: s.name for s in PipedriveStage.query.all()}
    begin, finish = brasilia_day_range_utc(start, end)
    meeting = milestone_stage("reuniao")
    held_stage = milestone_stage("realizada")
    pre_id = meeting.pipeline_id if meeting else None
    sales_id = held_stage.pipeline_id if held_stage else None
    pre_by_person = _deals_by_person(pre_id)
    sales_by_person = _deals_by_person(sales_id)
    people = dict(db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name)).all())
    checks: list[Check] = []

    def line(deal: PipedriveDeal, sdr, when, note="") -> DealLine:
        person = deal.person_id
        return DealLine(deal.id, deal.title or f"Negócio {deal.id}", people.get(person, "—"),
                        names.get(sdr, "Sem SDR") if sdr else "Sem SDR", when,
                        _stage_label(sales_by_person.get(person) if person else None, stages),
                        _stage_label(pre_by_person.get(person) if person else None, stages), note)

    # 1. Realizadas: etapa de realizada (sistema) x ganho no pré-vendas (Insights)
    held = {k: v for k, v in held_dates().items() if k > 0 and begin <= v[0] < finish}
    held_sdr = {k: v for k, v in held.items() if v[1] in sdrs}
    won = won_in_pre_sales(start, end)
    deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_(list(held) + list(won) or [0]))}
    won_people = {deals[k].person_id for k in won if k in deals and deals[k].person_id}
    held_people = {deals[k].person_id for k in held_sdr if k in deals and deals[k].person_id}
    won_sdr = {k: v for k, v in won.items() if k in deals and deals[k].owner_id in sdrs}
    held_without_win = []
    for key, (when, sdr) in sorted(held_sdr.items(), key=lambda kv: kv[1][0]):
        deal = deals.get(key)
        if deal and deal.person_id not in won_people:
            pre = pre_by_person.get(deal.person_id)
            note = ("No pré-vendas: " + _stage_label(pre, stages)) if pre else "Sem negócio no pré-vendas"
            held_without_win.append(line(deal, sdr, when, note))
    win_without_held = []
    for key, when in sorted(won_sdr.items(), key=lambda kv: kv[1]):
        deal = deals[key]
        if deal.person_id not in held_people:
            sales = sales_by_person.get(deal.person_id)
            note = ("Em vendas: " + _stage_label(sales, stages)) if sales else "Sem negócio no funil de vendas"
            win_without_held.append(line(deal, deal.owner_id, when, note))
    held_count = Counter(v[1] for v in held_sdr.values())
    won_count = Counter(deals[k].owner_id for k in won_sdr)
    checks.append(Check(
        "Reuniões realizadas", len(held_sdr), len(won_sdr),
        f"O sistema conta a etapa \"{held_stage.name if held_stage else 'realizada'}\" (creditada a quem agendou); "
        f"o Insights conta negócio ganho no pré-vendas. {len(held_without_win)} realizada(s) sem ganho no "
        f"pré-vendas e {len(win_without_held)} ganho(s) sem realizada explicam a diferença "
        f"({len(held_without_win)} − {len(win_without_held)} = {len(held_without_win) - len(win_without_held)}).",
        [(names.get(o, "?"), held_count.get(o, 0), won_count.get(o, 0)) for o in sorted(sdrs, key=lambda o: names.get(o, ""))
         if held_count.get(o) or won_count.get(o)], "realizadas"))

    # 2. Agendadas únicas: sistema (crédito pela regra) x Insights (entrou na etapa, dono atual, funil atual)
    unique = scheduled_in(start, end)
    system_ids = {k for k, b in unique.items() if b.sdr in sdrs}
    all_deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_(list(unique) or [0]))}
    pd_ids = {k for k in unique if k in all_deals and all_deals[k].owner_id in sdrs and all_deals[k].pipeline_id == pre_id}
    scheduled_diff = []
    for key in sorted(system_ids ^ pd_ids, key=lambda k: unique[k].when):
        deal, booking = all_deals.get(key), unique[key]
        if deal is None:
            continue
        if key in system_ids:
            if deal.pipeline_id != pre_id:
                note = "Só no sistema: o negócio saiu do pré-vendas (o Insights filtra pelo funil atual)"
            else:
                note = (f"Só no sistema: o dono atual é {names.get(deal.owner_id, 'outro')}, que não é SDR "
                        f"(o Insights agrupa pelo dono atual); crédito: {ATTRIBUTION[booking.reason].lower()}")
        else:
            note = "Só no Insights: no sistema o crédito foi para quem não é SDR naquele dia"
        scheduled_diff.append(line(deal, booking.sdr, booking.when, note))
    sys_count = Counter(unique[k].sdr for k in system_ids)
    pd_count = Counter(all_deals[k].owner_id for k in pd_ids)
    reschedules = sum(1 for b in bookings() if begin <= b.when < finish and b.reschedule and b.sdr in sdrs)
    # voltas de "Reagendar" não contam como "progrediu para" no Insights nem como agendada única aqui
    checks.append(Check(
        "Reuniões agendadas (negócios únicos)", len(system_ids), len(pd_ids),
        f"Os dois contam negócios únicos que entraram em \"{meeting.name if meeting else 'reunião agendada'}\" no "
        f"período vindo de uma etapa anterior. O Insights agrupa pelo dono e pelo funil de hoje; o sistema credita "
        f"quem agendou. "
        f"{len(scheduled_diff)} negócio(s) na lista explicam a diferença. Reagendamentos à parte: {reschedules}.",
        [(names.get(o, "?"), sys_count.get(o, 0), pd_count.get(o, 0)) for o in sorted(sdrs, key=lambda o: names.get(o, ""))
         if sys_count.get(o) or pd_count.get(o)], "agendadas"))
    by_call = [line(all_deals[k], b.sdr, b.when, f"Quem moveu: {names.get(b.moved_by, '—')}; dono: "
                                                 f"{names.get(b.deal_owner, '—')}")
               for k, b in sorted(unique.items(), key=lambda kv: kv[1].when)
               if b.reason == "ligacao" and k in all_deals]

    # 3. Perdidas após agendar: no-show + perdido (desfecho final) x perdidos nas etapas de agendada/reagendar
    noshow = {k: v for k, v in noshow_dates(end).items() if begin <= v[0] < finish and v[1] in sdrs}
    lost = {k: v for k, v in lost_dates(end).items() if begin <= v[0] < finish and v[1] in sdrs}
    noshow_stage = milestone_stage("noshow")
    late_stages = {s for s in (meeting.id if meeting else None, noshow_stage.id if noshow_stage else None) if s}
    pd_lost = {}
    for deal_id, stage_id, when in db.session.execute(
            select(DealStatusChange.deal_id, DealStatusChange.stage_id, DealStatusChange.changed_at)
            .where(DealStatusChange.status == "lost", DealStatusChange.pipeline_id == pre_id,
                   DealStatusChange.changed_at >= begin, DealStatusChange.changed_at < finish)):
        if stage_id in late_stages:
            pd_lost[deal_id] = when
    lost_deals = {d.id: d for d in PipedriveDeal.query.filter(PipedriveDeal.id.in_(list(pd_lost) or [0]))}
    pd_lost = {k: v for k, v in pd_lost.items() if k in lost_deals and lost_deals[k].owner_id in sdrs
               and lost_deals[k].status == "lost"}
    still_open = len([k for k in noshow if k not in pd_lost])
    lost_held = len([k for k in pd_lost if k not in lost and k not in noshow])
    sys_lost = Counter(v[1] for v in list(noshow.values()) + list(lost.values()))
    pd_lost_count = Counter(lost_deals[k].owner_id for k in pd_lost)
    checks.append(Check(
        "Perdidas após agendar (no-show + perdidos)", len(noshow) + len(lost), len(pd_lost),
        f"O sistema soma {len(noshow)} no-show(s) (ainda em reagendar, sem perda marcada: {still_open} não estão "
        f"no Insights) e {len(lost)} perdido(s) pelo desfecho final. O Insights conta só os marcados como perdidos "
        f"nas etapas de agendada e reagendar; {lost_held} deles não entram no sistema porque a reunião foi "
        f"realizada ou o negócio foi reaberto.",
        [(names.get(o, "?"), sys_lost.get(o, 0), pd_lost_count.get(o, 0)) for o in sorted(sdrs, key=lambda o: names.get(o, ""))
         if sys_lost.get(o) or pd_lost_count.get(o)], "perdidas"))

    # 4. Ligações: o Insights conta toda atividade da telefonia (com rediscagens); o sistema junta rediscagens
    base = (PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
            PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish,
            PipedriveActivity.owner_id.in_(sdrs or {0}))
    counted = dict(db.session.execute(select(PipedriveActivity.owner_id, func.count())
                                      .where(*base, PipedriveActivity.redial.is_(False))
                                      .group_by(PipedriveActivity.owner_id)).all())
    redials = dict(db.session.execute(select(PipedriveActivity.owner_id, func.count())
                                      .where(*base, PipedriveActivity.redial.is_(True))
                                      .group_by(PipedriveActivity.owner_id)).all())
    manual = _manual_calls(base)
    total = sum(counted.values())
    pd_calls = {o: counted.get(o, 0) + redials.get(o, 0) - manual.get(o, 0) for o in set(counted) | set(redials)}
    checks.append(Check(
        "Ligações", total, sum(pd_calls.values()),
        f"Os dois contam atividades de ligação concluídas da telefonia pela data de vencimento. O sistema junta "
        f"{sum(redials.values())} rediscagem(ns) em até 2 min numa tentativa só e conta "
        f"{sum(manual.values())} registro(s) feitos à mão (ex.: \"CAIXA POSTAL\") que o Insights não conta.",
        [(names.get(o, "?"), counted.get(o, 0), pd_calls.get(o, 0)) for o in sorted(sdrs, key=lambda o: names.get(o, ""))
         if counted.get(o) or pd_calls.get(o)], "ligacoes"))

    # 5. Leads passados aos SDRs
    passed = leads_passed(start, end)
    checks.append(Check(
        "Leads passados aos SDRs", sum(passed.values()), None,
        "Negócios do pré-vendas que passaram a ter um SDR como dono no período (troca de dono ou criação já com o "
        "SDR), uma vez por negócio. O Insights não traz esse número com a mesma definição: compare com o relatório "
        "de negócios por dono do pré-vendas.",
        [(names.get(o, "?"), passed.get(o, 0), None) for o in sorted(passed, key=lambda o: names.get(o, ""))],
        "leads"))

    from .lost_reasons import out_of_standard
    reasons = out_of_standard(r for (r,) in db.session.query(PipedriveDeal.lost_reason)
                              .filter(PipedriveDeal.status == "lost"))
    orphans = [line(d, d.owner_id, d.add_time, f"Dono atual: {names.get(d.owner_id, 'ninguém')}")
               for d in leads_without_sdr()]
    return Conference(start, end, checks, held_without_win, win_without_held, scheduled_diff, by_call, orphans,
                      reasons)


def _manual_calls(base) -> dict:
    """Ligações registradas à mão: título sem número de telefone (a telefonia sempre escreve o número)."""
    import re

    counts: Counter = Counter()
    for owner, subject in db.session.execute(select(PipedriveActivity.owner_id, PipedriveActivity.subject)
                                             .where(*base, PipedriveActivity.redial.is_(False))):
        if not re.search(PHONE_IN_TITLE, subject or ""):
            counts[owner] += 1
    return dict(counts)

"""Golden hour e Power Hour da 2.0 (2.0.0-alfa.165), com as ligações da API4COM.

- Golden hour: a hora do dia em que mais atendem, nos últimos 30 dias.
- Power Hour: bloco de 60 minutos só para ligar; o resultado são as ligações feitas pela pessoa dentro dele.

O histórico de antes da API4COM vem do sistema atual (ligações do Pipedrive e blocos da Fila), só lido. A mesma ligação
pode estar nos dois lados: as do Pipedrive valem até a primeira ligação da pessoa pela API4COM; depois, só as daqui.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from sqlalchemy import and_, case, extract, func, or_

from .. import power_hours as antigo
from ..goals import now_br
from ..models import PipedriveActivity, User, db
from ..normalize import BRASILIA_OFFSET
from .espelho import safe
from .models import V2Call, V2PowerHour

DAYS = 30
METRICS_START = datetime(2027, 1, 1)  # as métricas da 2.0 contam daqui; a partir dessa data, nada de antes nem do Pipedrive
MIN_CALLS = 5  # hora com menos ligações que isso não disputa a melhor faixa (1 de 1 atendida seria 100%)


def _made():
    return V2Call.direction == "saida", V2Call.status == "encerrada"


def _owners(user_id: int | None) -> dict[int, int]:
    """Usuário do Pipedrive -> login, de uma pessoa ou de todas."""
    from ..fila_views import pd_user_of

    users = [db.session.get(User, user_id)] if user_id else User.query.filter(User.pd_user_id.isnot(None)).all()
    return {pd.id: u.id for u in users if u is not None for pd in [pd_user_of(u)] if pd is not None}


# ------------------------------------------------------------------ golden hour

@dataclass
class Golden:
    hours: list  # (hora, ligações, atendidas, taxa), como o gráfico do sistema atual espera

    @property
    def best(self):
        return max((h for h in self.hours if h[1] >= MIN_CALLS), key=lambda h: (h[3], h[1]), default=None)


def golden(user_id: int | None) -> Golden:
    """Atendimento por hora (Brasília) nos últimos 30 dias, da pessoa ou do time."""
    started = now_br() >= METRICS_START
    since = datetime.combine(now_br().date() - timedelta(days=DAYS - 1), time())
    since = max(since, METRICS_START) if started else since
    hour = extract("hour", V2Call.started_at)
    query = (db.session.query(hour, func.count(V2Call.id), func.sum(case((V2Call.answered.is_(True), 1), else_=0)))
             .filter(*_made(), V2Call.started_at >= since).group_by(hour))
    if user_id:
        query = query.filter(V2Call.user_id == user_id)
    sums: dict[int, list[int]] = {}
    for h, total, answered in list(query) + ([] if started else safe(lambda: _old_hours(user_id, since)) or []):
        row = sums.setdefault(int(h), [0, 0])
        row[0] += int(total)
        row[1] += int(answered or 0)
    return Golden([(h, n, a, 100.0 * a / n) for h, (n, a) in sorted(sums.items()) if n])


def _old_hours(user_id: int | None, since: datetime) -> list[tuple[int, int, int]]:
    owners = _owners(user_id)
    if user_id and not owners:
        return []
    first = dict(db.session.query(V2Call.user_id, func.min(V2Call.started_at)).group_by(V2Call.user_id))
    when = PipedriveActivity.occurred_at  # UTC
    until = [and_(PipedriveActivity.owner_id == owner, when >= first[user] - BRASILIA_OFFSET)
             for owner, user in owners.items() if user in first]
    hour = extract("hour", when)
    query = (db.session.query(hour, func.count(PipedriveActivity.id),
                              func.sum(case((PipedriveActivity.result == "atendida", 1), else_=0)))
             .filter(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
                     PipedriveActivity.redial.is_(False), when >= since - BRASILIA_OFFSET).group_by(hour))
    if user_id:
        query = query.filter(PipedriveActivity.owner_id.in_(owners))
    if until:
        query = query.filter(or_(PipedriveActivity.owner_id.is_(None), ~or_(*until)))
    shift = int(BRASILIA_OFFSET.total_seconds() // 3600)
    return [((int(h) + shift) % 24, n, a) for h, n, a in query]


# ------------------------------------------------------------------ Power Hour

def running(user_id: int) -> V2PowerHour | None:
    return (V2PowerHour.query.filter(V2PowerHour.user_id == user_id, V2PowerHour.ended_at.is_(None),
                                     V2PowerHour.started_at > now_br() - V2PowerHour.BLOCK)
            .order_by(V2PowerHour.started_at.desc()).first())


def start(user_id: int) -> V2PowerHour:
    """Começa um bloco (ou devolve o que já está rodando)."""
    block = running(user_id)
    if block is None:
        block = V2PowerHour(user_id=user_id, started_at=now_br())
        db.session.add(block)
        db.session.commit()
    return block


def stop(user_id: int) -> V2PowerHour | None:
    block = running(user_id)
    if block is not None:
        block.ended_at = now_br()
        db.session.commit()
    return block


def result(block: V2PowerHour) -> tuple[int, int]:
    """(ligações, conversas) dentro do bloco."""
    total, answered = (db.session.query(func.count(V2Call.id),
                                        func.sum(case((V2Call.answered.is_(True), 1), else_=0)))
                       .filter(*_made(), V2Call.user_id == block.user_id, V2Call.started_at >= block.started_at,
                               V2Call.started_at < block.end).one())
    return total, int(answered or 0)


def state(user_id: int) -> dict | None:
    """O bloco em andamento, para o cronômetro: segundos que faltam, ligações e conversas."""
    block = running(user_id)
    if block is None:
        return None
    calls, answered = result(block)
    return {"left": max(int((block.end - now_br()).total_seconds()), 0), "calls": calls, "answered": answered}


@dataclass
class Summary:
    blocks: int
    calls: int
    answered: int
    slots: list  # antigo.Slot, por hora de início

    @property
    def best(self):
        """A hora de início que mais rende conversas por bloco."""
        return max(self.slots, key=lambda s: (s.answered_per_block, s.rate), default=None)


def summary(user_id: int | None) -> Summary:
    """Blocos terminados dos últimos 30 dias (os daqui e os da Fila), com 15 minutos ou mais."""
    now = now_br()
    started = now >= METRICS_START
    since = now - timedelta(days=DAYS)
    query = V2PowerHour.query.filter(V2PowerHour.started_at >= (max(since, METRICS_START) if started else since))
    if user_id:
        query = query.filter(V2PowerHour.user_id == user_id)
    blocks = [b for b in query if b.end <= now and b.end - b.started_at >= timedelta(minutes=antigo.MIN_MINUTES)]
    slots: dict[int, antigo.Slot] = {}
    if blocks:
        calls = (db.session.query(V2Call.user_id, V2Call.started_at, V2Call.answered)
                 .filter(*_made(), V2Call.user_id.in_({b.user_id for b in blocks}),
                         V2Call.started_at >= min(b.started_at for b in blocks)).all())
        for block in blocks:
            mine = [answered for user, at, answered in calls
                    if user == block.user_id and block.started_at <= at < block.end]
            slot = slots.setdefault(block.started_at.hour, antigo.Slot(block.started_at.hour))
            slot.blocks += 1
            slot.calls += len(mine)
            slot.answered += sum(mine)
    for old in [] if started else safe(lambda: _old_slots(user_id)) or []:
        slot = slots.setdefault(old.hour, antigo.Slot(old.hour))
        slot.blocks, slot.calls, slot.answered = (slot.blocks + old.blocks, slot.calls + old.calls,
                                                  slot.answered + old.answered)
    rows = sorted(slots.values(), key=lambda s: s.hour)
    return Summary(sum(s.blocks for s in rows), sum(s.calls for s in rows), sum(s.answered for s in rows), rows)


def _old_slots(user_id: int | None) -> list:
    owners = list(_owners(user_id)) if user_id else None
    return [] if user_id and not owners else antigo.summary(owners, DAYS).slots

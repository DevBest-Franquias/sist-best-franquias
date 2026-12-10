"""Power Hours: o resultado de cada bloco de 60 minutos e a média de eficiência por faixa de horário."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select

from .models import PipedriveActivity, PowerHour, db, utcnow
from .normalize import BRASILIA_OFFSET

MIN_MINUTES = 15  # blocos encerrados antes disso não entram nas médias


@dataclass
class Block:
    power_hour: PowerHour
    calls: int = 0
    answered: int = 0
    people: set = field(default_factory=set)

    @property
    def minutes(self) -> int:
        return int((self.power_hour.end - self.power_hour.started_at).total_seconds() // 60)

    @property
    def rate(self) -> float:
        return 100.0 * self.answered / self.calls if self.calls else 0.0

    @property
    def hour(self) -> int:
        """Hora de início no horário de Brasília."""
        return (self.power_hour.started_at + BRASILIA_OFFSET).hour


@dataclass
class Slot:
    hour: int
    blocks: int = 0
    calls: int = 0
    answered: int = 0

    @property
    def calls_per_block(self) -> float:
        return self.calls / self.blocks if self.blocks else 0.0

    @property
    def answered_per_block(self) -> float:
        """Conversas por bloco: eficácia × eficiência do bloco."""
        return self.answered / self.blocks if self.blocks else 0.0

    @property
    def rate(self) -> float:
        return 100.0 * self.answered / self.calls if self.calls else 0.0


@dataclass
class Summary:
    blocks: list
    slots: list  # por hora de início

    @property
    def done(self) -> list:
        return [b for b in self.blocks if b.minutes >= MIN_MINUTES and b.power_hour.end <= utcnow()]

    @property
    def calls_per_block(self) -> float:
        return sum(b.calls for b in self.done) / len(self.done) if self.done else 0.0

    @property
    def answered_per_block(self) -> float:
        return sum(b.answered for b in self.done) / len(self.done) if self.done else 0.0

    @property
    def rate(self) -> float:
        calls = sum(b.calls for b in self.done)
        return 100.0 * sum(b.answered for b in self.done) / calls if calls else 0.0

    @property
    def best(self) -> Slot | None:
        """A faixa com mais conversas por bloco (o desempenho do Power Hour)."""
        return max(self.slots, key=lambda s: (s.answered_per_block, s.rate), default=None)


def start(user_id: int, owner_id: int | None) -> PowerHour:
    """Começa um bloco (ou devolve o que já está rodando)."""
    now = utcnow()
    running = (PowerHour.query.filter(PowerHour.user_id == user_id, PowerHour.ended_at.is_(None),
                                      PowerHour.started_at > now - PowerHour.BLOCK)
               .order_by(PowerHour.started_at.desc()).first())
    if running:
        return running
    block = PowerHour(user_id=user_id, owner_id=owner_id, started_at=now)
    db.session.add(block)
    db.session.commit()
    return block


def stop(user_id: int) -> PowerHour | None:
    now = utcnow()
    block = (PowerHour.query.filter(PowerHour.user_id == user_id, PowerHour.ended_at.is_(None),
                                    PowerHour.started_at > now - PowerHour.BLOCK)
             .order_by(PowerHour.started_at.desc()).first())
    if block:
        block.ended_at = now
        db.session.commit()
    return block


def summary(owner_ids=None, days: int = 30) -> Summary:
    """Blocos dos últimos `days` dias (de um SDR, de vários, ou de todos) e a média por hora de início."""
    since = utcnow() - timedelta(days=days)
    query = PowerHour.query.filter(PowerHour.started_at >= since, PowerHour.owner_id.isnot(None))
    if owner_ids:
        query = query.filter(PowerHour.owner_id.in_(owner_ids))
    blocks = [Block(p) for p in query.order_by(PowerHour.started_at)]
    if blocks:
        owners = {b.power_hour.owner_id for b in blocks}
        first = min(b.power_hour.started_at for b in blocks) - timedelta(minutes=1)
        calls = db.session.execute(
            select(PipedriveActivity.owner_id, PipedriveActivity.occurred_at, PipedriveActivity.result,
                   PipedriveActivity.person_id)
            .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
                   PipedriveActivity.redial.is_(False), PipedriveActivity.owner_id.in_(owners),
                   PipedriveActivity.occurred_at >= first)).all()
        for block in blocks:
            # a telefonia grava a hora sem segundos: o minuto do início já é do bloco
            begin = block.power_hour.started_at.replace(second=0, microsecond=0)
            for owner, when, result, person in calls:
                if owner == block.power_hour.owner_id and begin <= when < block.power_hour.end:
                    block.calls += 1
                    block.answered += result == "atendida"
                    if person:
                        block.people.add(person)
    slots: dict[int, Slot] = {}
    done_ids = {id(b) for b in Summary(blocks, []).done}
    for block in blocks:
        if id(block) not in done_ids:
            continue
        slot = slots.setdefault(block.hour, Slot(block.hour))
        slot.blocks += 1
        slot.calls += block.calls
        slot.answered += block.answered
    return Summary(blocks, sorted(slots.values(), key=lambda s: s.hour))

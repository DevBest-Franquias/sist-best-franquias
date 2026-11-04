"""Fila diária do SDR: uma lista só, de todas as bases, sem repetir telefone, do topo da pirâmide
para baixo, respeitando a cadência e os retornos agendados."""

from dataclasses import dataclass, field
from datetime import date

from .cadence import NextTouch, next_touch, steps
from .goals import today_br
from .models import Base, Contact
from .priority import contact_signals, contact_tiers, signals_context

TIER_RANK = {"A": 0, "B": 1, "C": 2}


@dataclass
class QueueItem:
    phone: str
    name: str
    email: str | None
    tier: object
    attempts: int
    last_contact: date | None
    touch: NextTouch
    contact_id: int
    base_id: int
    bases: list = field(default_factory=list)  # [(id, nome, em foco)]
    focus: bool = False
    callback: date | None = None
    outcome: object = None
    channels: set = field(default_factory=set)  # abordagens das bases em que o contato está

    @property
    def section(self) -> str:
        return "retorno" if self.callback else "fila"


@dataclass
class Queue:
    items: list
    today: date
    skipped_today: int = 0  # já tocados hoje
    waiting: int = 0  # esperando o intervalo da cadência ou um retorno futuro

    @property
    def callbacks(self) -> list:
        return [i for i in self.items if i.callback]


def build_queue(today: date | None = None) -> Queue:
    today = today or today_br()
    cadence = steps()
    context = signals_context()
    bases = {b.id: b for b in Base.query.all()}
    contacts = {c.id: c for c in Contact.query.all()}
    by_phone: dict[str, QueueItem] = {}
    queue = Queue(items=[], today=today)
    blocked: set[str] = set()

    all_signals = contact_signals(list(bases), context)  # uma consulta para todas as bases
    base_of = {c.id: c.base_id for c in contacts.values()}
    for base in bases.values():
        signals = {cid: sig for cid, sig in all_signals.items() if base_of.get(cid) == base.id}
        tiers = contact_tiers(base, signals)
        for contact_id, tier in tiers.items():
            contact = contacts.get(contact_id)
            sig = signals[contact_id]
            if contact is None or contact.phone in blocked:
                continue
            if tier.key in ("convertido", "descartado"):
                blocked.add(contact.phone)
                by_phone.pop(contact.phone, None)
                continue
            item = by_phone.get(contact.phone)
            if item is None:
                outcome = sig.outcome
                callback = outcome.callback_on if outcome and outcome.outcome == "retornar" else None
                item = QueueItem(phone=contact.phone, name=contact.full_name, email=contact.email, tier=tier,
                                 attempts=sig.attempts, last_contact=sig.last_contact,
                                 touch=next_touch(sig.attempts, sig.last_contact, cadence),
                                 contact_id=contact.id, base_id=base.id, callback=callback, outcome=outcome)
                by_phone[contact.phone] = item
            elif TIER_RANK.get(tier.key, 9) < TIER_RANK.get(item.tier.key, 9):
                item.tier, item.contact_id, item.base_id = tier, contact.id, base.id
                item.name = contact.full_name
            item.email = item.email or contact.email
            item.bases.append((base.id, base.name, base.is_focus))
            item.channels |= set(base.channel_list)
            item.focus = item.focus or base.is_focus

    for item in by_phone.values():
        if item.last_contact == today:
            queue.skipped_today += 1
            continue
        if item.callback:
            if item.callback > today:
                queue.waiting += 1
                continue
        elif item.touch.due and item.touch.due > today:
            queue.waiting += 1
            continue
        queue.items.append(item)

    queue.items.sort(key=lambda i: (
        0 if i.callback else 1,
        0 if i.focus else 1,
        TIER_RANK.get(i.tier.key, 9),
        1 if i.touch.nurture else 0,
        0 if not i.attempts else 1,
        i.attempts,
        i.last_contact or date.min,
        i.name.lower(),
    ))
    return queue


def contacts_for_phone(phone: str) -> list[Contact]:
    return Contact.query.filter_by(phone=phone).all()


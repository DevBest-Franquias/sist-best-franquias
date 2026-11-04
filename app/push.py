"""Abastecer o Pipedrive: enviar leads das bases para o funil de pré-vendas (pessoa + negócio),
sem duplicar quem já está lá. Só roda quando um admin manda, com confirmação."""

import time
from dataclasses import dataclass, field

from .models import Base, Contact, PipedrivePush, db
from .pipedrive import PipedriveAPIError, _api_post, upsert_deal, upsert_person
from .priority import _people_index, contact_signals, contact_tiers

MAX_PER_SEND = 100


@dataclass
class PushPlan:
    eligible: list = field(default_factory=list)  # contatos que podem ir
    in_pipedrive: int = 0  # já existem como pessoa no Pipedrive
    already_sent: int = 0  # enviados antes pelo sistema
    by_tier: dict = field(default_factory=dict)


def plan(base: Base, tiers: set[str], signals: dict | None = None, tier_of: dict | None = None) -> PushPlan:
    signals = contact_signals(base.id) if signals is None else signals
    tier_of = contact_tiers(base, signals) if tier_of is None else tier_of
    phones, emails = _people_index()
    sent = {p for (p,) in db.session.query(PipedrivePush.phone)}
    result = PushPlan(by_tier={key: 0 for key in ("A", "B", "C")})
    order = {"A": 0, "B": 1, "C": 2}
    contacts = Contact.query.filter_by(base_id=base.id).all()
    for contact in sorted(contacts, key=lambda c: (order.get(tier_of[c.id].key, 9), signals[c.id].attempts,
                                                  c.full_name.lower())):
        tier = tier_of[contact.id]
        if tier.key not in order:
            continue
        if contact.phone in phones or (contact.email and contact.email in emails):
            result.in_pipedrive += 1
            continue
        if contact.phone in sent:
            result.already_sent += 1
            continue
        result.by_tier[tier.key] += 1
        if tier.key in tiers:
            result.eligible.append(contact)
    return result


def send(base: Base, contacts: list[Contact], owner_id: int, stage_id: int, user_id: int,
         budget_seconds: float = 40) -> dict:
    """Cria pessoa + negócio no Pipedrive para cada contato, até o limite e o orçamento de tempo."""
    deadline = time.monotonic() + budget_seconds
    created = 0
    error = None
    for contact in contacts[:MAX_PER_SEND]:
        if time.monotonic() > deadline:
            break
        try:
            person = _api_post("/persons", {
                "name": contact.full_name,
                "owner_id": owner_id,
                "phone": [{"value": f"+55{contact.phone}", "primary": True, "label": "work"}],
                **({"email": [{"value": contact.email, "primary": True, "label": "work"}]} if contact.email else {}),
            }).get("data") or {}
            deal = _api_post("/deals", {
                "title": f"{contact.full_name} — {base.name}"[:255],
                "person_id": person.get("id"),
                "user_id": owner_id,
                "stage_id": stage_id,
            }).get("data") or {}
        except PipedriveAPIError as exc:
            error = str(exc)
            break
        if person:
            upsert_person(person)
        if deal:
            upsert_deal(deal, created=True)
        db.session.add(PipedrivePush(phone=contact.phone, base_id=base.id, person_id=person.get("id"),
                                     deal_id=deal.get("id"), owner_id=owner_id, user_id=user_id))
        db.session.commit()
        created += 1
    return {"created": created, "error": error, "remaining": max(len(contacts) - created, 0)}

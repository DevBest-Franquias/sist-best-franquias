"""Abastecer o Pipedrive: enviar leads das bases para o funil de pré-vendas (pessoa + negócio),
sem duplicar quem já está lá. Só roda quando um admin manda, com confirmação."""

import time
from dataclasses import dataclass, field

from .models import AppSetting, Base, Contact, PipedrivePush, db
from .pipedrive import PipedriveAPIError, _api_get, _api_post, _api_put, upsert_deal, upsert_person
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


LABEL_COLOR = "purple"


def label_name(base: Base) -> str:
    return " ".join((base.name or f"Base {base.id}").split())[:60]


def ensure_base_label(base: Base) -> int | None:
    """Etiqueta do negócio com o nome da base: usa a que já existe no Pipedrive ou cria uma nova
    (a etiqueta de negócio é o campo "label" de /dealFields)."""
    key = f"pipedrive.etiqueta_base.{base.id}"
    cached = AppSetting.get(key)
    if cached and str(cached).isdigit():
        return int(cached)
    name = label_name(base)
    field = next((f for f in (_api_get("/dealFields", {"limit": 500}).get("data") or []) if f.get("key") == "label"),
                 None)
    if field is None:
        return None
    options = field.get("options") or []
    found = next((o for o in options if (o.get("label") or "").strip().lower() == name.lower()), None)
    if found is None:
        kept = [{k: o[k] for k in ("id", "label", "color") if o.get(k) is not None} for o in options]
        updated = _api_put(f"/dealFields/{field['id']}", {"options": kept + [{"label": name, "color": LABEL_COLOR}]})
        found = next((o for o in ((updated.get("data") or {}).get("options") or [])
                      if (o.get("label") or "").strip().lower() == name.lower()), None)
    if found is None or found.get("id") is None:
        return None
    AppSetting.put(key, found["id"])
    db.session.commit()
    return int(found["id"])


def distribute(contacts: list[Contact], quotas: dict[int, int]) -> list[tuple[Contact, int]]:
    """Reparte os contatos (já na ordem da pirâmide) entre os SDRs, um para cada por vez, até a cota de
    cada um: todo mundo recebe leads da mesma qualidade."""
    left = {owner: amount for owner, amount in quotas.items() if amount > 0}
    owners = list(left)
    result: list[tuple[Contact, int]] = []
    turn = 0
    for contact in contacts:
        if not owners or len(result) >= MAX_PER_SEND:
            break
        owner = owners[turn % len(owners)]
        result.append((contact, owner))
        left[owner] -= 1
        if left[owner] == 0:
            owners.remove(owner)
        else:
            turn += 1
    return result


def send(base: Base, assignments: list[tuple[Contact, int]], stage_id: int, user_id: int,
         budget_seconds: float = 40) -> dict:
    """Cria no Pipedrive, para cada (contato, SDR), a pessoa e o negócio do SDR (com a etiqueta da base),
    até o limite e o orçamento de tempo."""
    deadline = time.monotonic() + budget_seconds
    created = 0
    by_owner: dict[int, int] = {}
    error = None
    warning = None
    try:
        label_id = ensure_base_label(base)
        if label_id is None:
            warning = "não achei o campo de etiquetas de negócio no Pipedrive; os negócios foram sem etiqueta"
    except PipedriveAPIError as exc:
        label_id, warning = None, f"não consegui criar a etiqueta da base ({exc}); os negócios foram sem etiqueta"
    for contact, owner_id in assignments[:MAX_PER_SEND]:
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
                **({"label": [label_id]} if label_id else {}),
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
        by_owner[owner_id] = by_owner.get(owner_id, 0) + 1
    return {"created": created, "by_owner": by_owner, "error": error, "warning": warning,
            "label": label_name(base) if label_id else None, "remaining": max(len(assignments) - created, 0)}

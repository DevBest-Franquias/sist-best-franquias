"""Busca de uma pessoa do Pipedrive (2.0.0-alfa.204), esteja ou não numa base, para trazer ao BestPipe com o histórico.

Procura na cópia que o sistema já tem. A pedido, procura também direto no Pipedrive e copia o cadastro que faltava."""

import re
from types import SimpleNamespace

from sqlalchemy import func, or_, select

from .. import pipedrive as pd
from ..models import PipedriveActivity, PipedriveDeal, PipedrivePerson, db
from . import crm, pipe_historico
from .busca_leads import MIN, match
from .models import V2Lead

LIMIT = 30
MAX_THERE = 10  # pessoas por busca direto no Pipedrive


def _found_by(text: str):
    digits = re.sub(r"\D", "", text)
    if len(digits) in (12, 13) and digits.startswith("55"):
        digits = digits[2:]
    if len(digits.lstrip("0")) in (10, 11) and not re.search(r"[^\W\d_]|@", text):  # a pessoa pode ter vários telefones
        return or_(*(PipedrivePerson.phones.contains(n, autoescape=True) for n in crm._same_phones(digits.lstrip("0"))))
    deals = select(PipedriveDeal.person_id).where(PipedriveDeal.person_id.isnot(None), PipedriveDeal.status != "deleted",
                                                  match(text, PipedriveDeal.title, PipedriveDeal.title, PipedriveDeal.title))
    return or_(match(text, PipedrivePerson.name, PipedrivePerson.emails, PipedrivePerson.phones), PipedrivePerson.id.in_(deals))


def _there(text: str) -> list[int]:
    """Procura no próprio Pipedrive e copia quem ainda não estava aqui."""
    body = pd._api_get("/persons/search", {"term": text, "fields": "name,phone,email", "limit": MAX_THERE}, timeout=10)
    items = (body.get("data") or {}).get("items") or []
    ids = [i for i in (pd._int((item.get("item") or {}).get("id")) for item in items) if i][:MAX_THERE]
    known = {i for (i,) in db.session.query(PipedrivePerson.id).filter(PipedrivePerson.id.in_(ids or [0]))}
    for person_id in ids:
        if person_id not in known:
            pd.fetch_person(person_id)
    db.session.commit()
    return ids


def search(raw: str | None, there: bool = False) -> SimpleNamespace:
    text = " ".join((raw or "").split())[:80]
    out = SimpleNamespace(text=text, rows=[], more=False, error="", there=there, can_ask=bool(pd.api_token()),
                          short=bool(text) and len(re.sub(r"[\W_]", "", text)) < MIN)
    if not text or out.short:
        return out
    wanted = _found_by(text)
    if there:
        try:
            wanted = or_(wanted, PipedrivePerson.id.in_(_there(text) or [0]))
        except pd.PipedriveAPIError:
            db.session.rollback()
            out.error = "O Pipedrive não respondeu agora. Abaixo, só quem já está na cópia do sistema."
    people = PipedrivePerson.query.filter(wanted).order_by(func.lower(PipedrivePerson.name), PipedrivePerson.id).limit(LIMIT + 1).all()
    out.more, people = len(people) > LIMIT, people[:LIMIT]
    ids = [p.id for p in people]
    names, stages, deals = pipe_historico._users()[0], pipe_historico.stage_names(), {}
    for deal in pipe_historico._deals(ids):
        deals.setdefault(deal.person_id, []).append(_deal_text(deal, stages, names))
    last = dict(db.session.query(PipedriveActivity.person_id, func.max(PipedriveActivity.occurred_at))
                .filter(PipedriveActivity.person_id.in_(ids or [0]), PipedriveActivity.done.is_(True))
                .group_by(PipedriveActivity.person_id))
    numbers = {n for p in people for phone in p.phone_list for n in crm._same_phones(phone)}
    cards = {lead.phone: lead for lead in V2Lead.query.filter(V2Lead.phone.in_(numbers or {""})).order_by(V2Lead.id)}
    for p in people:
        card = next((cards[n] for phone in p.phone_list for n in crm._same_phones(phone) if n in cards), None)
        at = last.get(p.id)
        out.rows.append({"id": p.id, "name": p.name or f"Pessoa {p.id}", "phones": p.phone_list, "emails": p.email_list,
                         "deals": deals.get(p.id, [])[::-1][:3], "last": pd.to_brasilia(at) if at else None, "card": card,
                         "onboarding": bool(card and not card.onb_stage and crm.is_team())})
    return out


def _deal_text(deal: PipedriveDeal, stages: dict, names: dict) -> tuple[str, str]:
    """(situação, texto) do negócio."""
    if deal.status == "won":
        when, state = deal.won_time, "Ganho"
    elif deal.status == "lost":
        when, state = deal.lost_time, "Perdido"
    else:
        when, state = None, "Aberto"
    parts = [stages.get(deal.stage_id), f"em {pd.to_brasilia(when):%d/%m/%Y}" if when else "", names.get(deal.owner_id)]
    return state, " · ".join(p for p in parts if p)

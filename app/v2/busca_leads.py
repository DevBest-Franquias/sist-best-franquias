"""Busca de leads em Bases de leads (2.0.0-alfa.177): por nome, e-mail ou telefone, em todas as bases de uma vez.

Traz os contatos das bases e os leads que não estão em nenhuma (inseridos individualmente)."""

from __future__ import annotations

import re
from types import SimpleNamespace

from sqlalchemy import and_, func, or_

from ..models import Base, Contact, db
from ..normalize import normalize_name
from . import crm
from .models import V2Lead

LIMIT = 50
MIN = 3  # letras ou números para começar a buscar (telefone: 4)
WITH = "ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑáàâãäéèêëíìîïóòôõöúùûüçñ"
WITHOUT = "AAAAAEEEEIIIIOOOOOUUUUCNaaaaaeeeeiiiiooooouuuucn"
_PLAIN = str.maketrans(WITH, WITHOUT)
_SAME = {b: b + "".join(x for x, y in zip(WITH, WITHOUT) if y.lower() == b) for b in WITHOUT.lower()}  # a -> aÁÀÂ...


def _has_word(column, word: str):
    """A coluna tem a palavra (minúscula, sem acento), com ou sem acento. No Postgres, por expressão regular: umas cinco
    vezes mais rápido que tirar o acento de 90 mil nomes."""
    if db.session.get_bind().dialect.name == "postgresql":
        return column.op("~*")("".join(f"[{_SAME[c]}]" if c in _SAME else re.escape(c) for c in word))
    for a, b in zip(WITH, WITHOUT):
        column = func.replace(column, a, b)
    return func.lower(column).contains(word, autoescape=True)


def match(text: str, name, email, phone):
    """Condição da busca por nome (sem depender de acento nem da ordem das palavras), e-mail ou telefone."""
    digits = re.sub(r"\D", "", text)
    if digits and not re.search(r"[^\W\d_]|@", text):  # só números: telefone, inteiro ou uma parte
        if len(digits) in (12, 13) and digits.startswith("55"):
            digits = digits[2:]
        digits = digits.lstrip("0")
        if len(digits) in (10, 11):
            return phone.in_(crm._same_phones(digits))
        if len(digits) >= 4:
            return or_(phone.contains(digits, autoescape=True), name.contains(text, autoescape=True))
        return name.contains(text, autoescape=True)
    return or_(and_(*(_has_word(name, word) for word in text.translate(_PLAIN).lower().split())),
               func.lower(email).contains(text.lower(), autoescape=True))


def search(raw: str | None) -> SimpleNamespace:
    text = " ".join((raw or "").split())[:80]
    out = SimpleNamespace(text=text, rows=[], more=False, short=bool(text) and len(re.sub(r"[\W_]", "", text)) < MIN)
    if not text or out.short:
        return out
    contacts = (db.session.query(Contact, Base).join(Base, Base.id == Contact.base_id)
                .filter(match(text, Contact.full_name, Contact.email, Contact.phone))
                .order_by(Contact.full_name, Contact.id).limit(LIMIT + 1).all())
    leads = (crm.visible().filter(match(text, V2Lead.name, V2Lead.email, V2Lead.phone))
             .order_by(V2Lead.name, V2Lead.id).limit(LIMIT + 1).all())
    ids, phones = [c.id for c, _ in contacts], [c.phone for c, _ in contacts]
    cards = crm.visible().filter(or_(V2Lead.contact_id.in_(ids), V2Lead.phone.in_(phones))).all() if ids else []
    by_contact, by_phone = {l.contact_id: l for l in cards if l.contact_id}, {l.phone: l for l in cards}
    shown = set()
    for contact, base in contacts:
        lead = by_contact.get(contact.id) or by_phone.get(contact.phone)
        if lead:
            shown.add(lead.id)
        out.rows.append({"name": contact.full_name, "email": contact.email, "phone": contact.phone, "base": base.name,
                         "base_id": base.id, "search": contact.phone, "lead_id": lead.id if lead else None})
    # leads que não apareceram pelo contato: fora das bases, ou com o dado diferente do que está na base
    rest = [lead for lead in leads if lead.id not in shown]
    names = crm.base_names(rest)
    for lead in rest:
        out.rows.append({"name": lead.name, "email": lead.email, "phone": lead.phone, "base": names[lead.id],
                         "base_id": None, "search": "", "lead_id": lead.id})
    out.rows.sort(key=lambda r: normalize_name(r["name"]).translate(_PLAIN).lower())
    out.more, out.rows = len(out.rows) > LIMIT, out.rows[:LIMIT]
    return out

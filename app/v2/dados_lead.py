"""Dados do potencial franqueado na ficha, juntos com a base de leads (2.0.0-alfa.176).

- Telefone novo que já está no sistema (em outro lead ou numa base de leads): não troca; o campo
  fica em vermelho e diz de quem é.
- Nome, telefone ou e-mail alterado: o contato dessa pessoa em Bases de leads muda junto. Antes de salvar, a tela avisa e
  pede a confirmação.
- Base de leads trocada: o contato sai da base antiga e entra na nova, também com confirmação. Ele nunca é apagado.
"""

from dataclasses import dataclass, field

from ..goals import now_br
from ..models import Base, Contact, db
from ..normalize import first_name_of, normalize_email, normalize_name
from . import crm
from .models import V2Lead

LABELS = {"name": "Nome", "phone": "Telefone", "email": "E-mail", "category": "Categoria", "origin": "Origem"}
SHARED = ("name", "phone", "email")  # o que o contato da base também tem


@dataclass
class Plan:
    """O que muda ao salvar: campo → (de, para), a base (de, para) e as bases em que o contato muda junto."""
    fields: dict = field(default_factory=dict)
    old_base: Base | None = None
    new_base: Base | None = None  # preenchida só quando a base foi trocada
    contacts: list = field(default_factory=list)
    home: Contact | None = None
    base_names: list = field(default_factory=list)

    @property
    def shared(self) -> dict:
        """O que muda também em Bases de leads. Vale para todo lead: o inserido individualmente está lá, no quadro dele."""
        return {k: v for k, v in self.fields.items() if k in SHARED}

    @property
    def asks(self) -> bool:
        return bool(self.shared or self.new_base)


class NeedsConfirm(crm.Refused):
    """A mudança mexe em Bases de leads: a tela mostra o que muda e pede a confirmação."""

    def __init__(self, plan: Plan):
        super().__init__("Essa mudança também altera a base de leads. Confirme para salvar.")
        self.plan = plan


def home_base(lead: V2Lead) -> Base | None:
    """Base de leads em que o lead está (None: inserido individualmente, ou a base foi excluída)."""
    place = crm.origin_place(lead)
    return db.session.get(Base, place["base_id"]) if place and place["base_id"] else None


def _own_contacts(lead: V2Lead, base: Base | None) -> tuple[list, Contact | None]:
    """Os contatos do lead nas bases (o mesmo telefone pode estar em mais de uma) e o da base dele."""
    same = Contact.query.filter(Contact.phone.in_(crm._same_phones(lead.phone))).order_by(Contact.id).all() if lead.phone else []
    linked = db.session.get(Contact, lead.contact_id) if lead.contact_id else None
    home = linked if linked is not None and base is not None and linked.base_id == base.id else None
    if home is None and base is not None:
        home = crm._contact_in(base.id, lead)
        # achado só pelo e-mail ou pelo nome: não vale se o telefone dele é de outro lead
        if home is not None and home not in same and V2Lead.query.filter(
                V2Lead.phone.in_(crm._same_phones(home.phone)), V2Lead.id != lead.id).first():
            home = None
    return list(dict.fromkeys(c for c in (home, linked, *same) if c is not None)), home


def _typed(lead: V2Lead, form) -> dict:
    name = normalize_name(form.get("nome"))[:255]
    if not name:
        raise crm.Refused("Informe o nome do potencial franqueado.", "nome")
    phone = crm.typed_phone(form.get("telefone"))
    if not phone:
        raise crm.Refused("Telefone inválido: use DDD + número (10 ou 11 dígitos).", "telefone")
    raw_email = (form.get("email") or "").strip()
    email = normalize_email(raw_email)
    if raw_email and not email:
        raise crm.Refused("E-mail inválido.", "email")
    category = form.get("categoria", lead.category)
    if category not in crm.CATEGORIES:
        raise crm.Refused("Escolha a categoria do lead (inbound ou outbound).")
    origin = " ".join((form.get("origem") or lead.origin or "").split())[:120] or lead.origin
    return {"name": name, "phone": phone, "email": email, "category": category, "origin": origin}


def _chosen_base(form, current: Base | None) -> Base | None:
    """A base escolhida, só se for outra. Sem o campo (ou sem escolha), a base não muda."""
    choice = (form.get("base") or "").strip()
    if not choice:
        return None
    base = db.session.get(Base, int(choice)) if choice.isdigit() else None
    if base is None:
        raise crm.Refused("Essa base não existe mais. Escolha outra.", "base")
    return base if current is None or base.id != current.id else None


def plan(lead: V2Lead, form) -> Plan:
    """Confere os dados digitados e diz o que muda. Recusa telefone que já está no sistema (crm.Refused)."""
    values = _typed(lead, form)
    base = home_base(lead)
    contacts, home = _own_contacts(lead, base)
    result = Plan(old_base=base, new_base=_chosen_base(form, base), contacts=contacts, home=home)
    if values["phone"] != lead.phone:
        own = {c.id for c in contacts}
        found = [item for item in crm.registered(values["phone"])
                 if (item["lead"].id != lead.id if item["lead"] else item["contact_id"] not in own)]
        if found:
            raise crm.Refused(f"Esse telefone já é de {found[0]['name']}, em {found[0]['base']}. Use outro número.", "telefone")
    if result.new_base is not None:
        there = Contact.query.filter(Contact.base_id == result.new_base.id,
                                     Contact.phone.in_(crm._same_phones(values["phone"]))).first()
        if there is not None:
            raise crm.Refused(f"Esse telefone já está na base {result.new_base.name}, no nome de {there.full_name}. O lead "
                              "não pode ser migrado para ela.", "base")
        # a origem de quem veio de uma base é o nome dela: acompanha a troca, se a pessoa não escolheu outra
        came_from = {"cadastro manual"} | ({base.name.lower()[:120]} if base is not None else set())
        if values["origin"] == lead.origin and (lead.origin or "").lower() in came_from | {""}:
            values["origin"] = " ".join(result.new_base.name.split())[:120]
    result.fields = {k: (getattr(lead, k), v) for k, v in values.items() if (getattr(lead, k) or None) != (v or None)}
    ids = {c.base_id for c in contacts}
    result.base_names = [b.name for b in Base.query.filter(Base.id.in_(ids)).order_by(Base.name)] if ids else \
        [crm.INDIVIDUAL] if base is None else []
    return result


def email_in_bases(lead: V2Lead, email: str) -> None:
    """E-mail mudado ao agendar a reunião (2.0.0-alfa.189): o contato da pessoa em Bases de leads muda junto."""
    for contact in _own_contacts(lead, home_base(lead))[0]:
        contact.email = email


def _update_contacts(change: Plan) -> None:
    shared = change.shared
    for contact in change.contacts if shared else ():
        if "name" in shared:
            contact.full_name = shared["name"][1]
            contact.first_name = first_name_of(contact.full_name)[:120]
        if "email" in shared:
            contact.email = shared["email"][1]
        if "phone" in shared:
            phone = shared["phone"][1]
            taken = Contact.query.filter(Contact.base_id == contact.base_id, Contact.phone == phone,
                                         Contact.id != contact.id).first()
            if taken is None:  # o mesmo número com e sem o 9 na mesma base: um deles já ficou certo
                contact.phone = phone
                db.session.flush()


def save(lead: V2Lead, form, user_id: int, confirmed: bool = False) -> list[str]:
    """Salva os dados; cada campo alterado fica no registro (de → para)."""
    change = plan(lead, form)
    if change.asks and not confirmed:
        raise NeedsConfirm(change)
    changes = []
    for key, (old, new) in change.fields.items():
        changes.append(f"{LABELS[key]}: {old or '—'} → {new or '—'}")
        setattr(lead, key, new)
    _update_contacts(change)
    if change.shared:
        changes.append("Alterado também em Bases de leads" + "".join(f" · {name}" for name in change.base_names))
    if change.new_base is not None:
        old = change.old_base.name if change.old_base is not None else crm.INDIVIDUAL
        changes.append(f"Base de leads: {old} → {change.new_base.name}")
        if change.home is not None:
            change.home.base_id = change.new_base.id
        else:
            crm._add_contact(change.new_base, lead)
        lead.base_id, lead.lead_base_id = change.new_base.id, None
    if changes:
        lead.updated_at = now_br()
        crm._log(lead, "dados", text="; ".join(changes), user_id=user_id)
        db.session.commit()
    return changes

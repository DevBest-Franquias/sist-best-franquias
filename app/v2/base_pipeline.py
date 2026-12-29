"""Da base de leads para o Pipeline SDR (2.0.0-alfa.75).

As bases de leads do menu são as do sistema atual (tabelas base e contact), que a 2.x só lê. Um contato "já foi
trabalhado" quando o telefone dele (ou o próprio contato) já tem card no CRM (v2_lead), em qualquer etapa ou funil.

- Criar cards no Pipeline: dos contatos sem card, filtrados pelos DDDs escolhidos (nenhum = todos), os N primeiros
  na ordem da pirâmide da base (A, depois B, depois C, depois o resto) viram leads em Lead novo, com o nome, o
  telefone e o e-mail do contato. Sem SDR (o time direciona depois) ou já repartidos entre os SDRs, com quantos
  para cada (a soma tem de dar o total), um para cada por vez.
- Devolver para a base: os cards que vieram de uma base e ainda estão parados em Lead novo, sem nada feito, são
  desfeitos (o contato continua na base, sem card, e volta a ficar disponível).
"""

from sqlalchemy import func, or_, select

from ..goals import now_br
from ..models import Base, Contact, db
from . import crm
from .models import V2Cadence, V2Call, V2Lead, V2LeadEvent

MAX_RETURN = 2000  # cards devolvidos de uma vez
TIER_ORDER = {"A": 0, "B": 1, "C": 2}


def _has_card():
    """Condição "o contato já tem card": o telefone ou o próprio contato já é de um lead do CRM."""
    return select(V2Lead.id).where(or_(V2Lead.phone == Contact.phone, V2Lead.contact_id == Contact.id)).exists()


def _free(base_id: int, ddds=()):
    query = Contact.query.filter(Contact.base_id == base_id, ~_has_card())
    if ddds:
        query = query.filter(or_(*[Contact.phone.like(f"{d}%") for d in ddds]))
    return query


def summary(base_id: int) -> dict:
    """Quantos contatos a base tem, quantos já têm card e quantos estão livres, com os livres por DDD."""
    total = db.session.scalar(select(func.count(Contact.id)).where(Contact.base_id == base_id)) or 0
    ddd = func.substr(Contact.phone, 1, 2)
    by_ddd = dict(db.session.query(ddd, func.count(Contact.id))
                  .filter(Contact.base_id == base_id, ~_has_card()).group_by(ddd).all())
    free = sum(by_ddd.values())
    return {"total": total, "free": free, "with_card": total - free, "ddds": sorted(by_ddd.items()),
            "pct": 100.0 * (total - free) / total if total else 0.0}


def with_card_by_base() -> dict[int, int]:
    """Quantos contatos de cada base já têm card no CRM (para a lista de bases)."""
    return dict(db.session.query(Contact.base_id, func.count(Contact.id)).filter(_has_card())
                .group_by(Contact.base_id).all())


def cards_by_contact(contacts) -> dict[int, V2Lead]:
    """Card de cada contato da lista (pelo contato ou pelo telefone), para marcar na tabela da base."""
    contacts = list(contacts)
    if not contacts:
        return {}
    phones = {c.phone for c in contacts}
    ids = {c.id for c in contacts}
    leads = V2Lead.query.filter(or_(V2Lead.phone.in_(phones), V2Lead.contact_id.in_(ids))).all()
    by_contact = {l.contact_id: l for l in leads if l.contact_id}
    by_phone = {l.phone: l for l in leads}
    return {c.id: by_contact.get(c.id) or by_phone.get(c.phone) for c in contacts
            if c.id in by_contact or c.phone in by_phone}


def _int(value) -> int:
    try:
        return int(str(value or "0").strip() or 0)
    except ValueError:
        raise crm.Refused("Use só números nas quantidades.") from None


def chosen_cadence(value) -> V2Cadence | None:
    """Cadência escolhida no Criar cards no Pipeline (vazio = a padrão)."""
    from . import atividades

    if not str(value or "").strip():
        return atividades.default_cadence()
    cadence = next((c for c in atividades.cadences() if str(c.id) == str(value).strip()), None)
    if cadence is None:
        raise crm.Refused("Essa cadência não existe mais. Escolha outra.")
    return cadence


def transfer(base, ddds, quantity, distribute: bool, quotas: dict, user_id: int,
             cadence: V2Cadence | None = None) -> dict[int | None, int]:
    """Cria os cards em Lead novo. Devolve quantos ficaram com cada SDR (None = sem SDR). A cadência começa quando o
    SDR dá o play no card (2.0.0-alfa.129)."""
    from ..priority import contact_tiers

    # DDD escolhido sem contato livre não vira "todos os DDDs": a conta dá zero e o pedido é recusado
    ddds = sorted({str(d).strip() for d in ddds if str(d).strip().isdigit() and len(str(d).strip()) == 2})
    quantity = _int(quantity)
    available = _free(base.id, ddds).count()
    if available == 0:
        raise crm.Refused("Não há contatos sem card nesta base" + (" nesses DDDs." if ddds else "."))
    if quantity < 1:
        raise crm.Refused("Informe quantos leads vão para o Pipeline.")
    if quantity > available:
        raise crm.Refused(f"Só há {available} contato(s) sem card{' nesses DDDs' if ddds else ''}.")
    owners: list[int | None] = [None] * quantity
    if distribute:
        sdrs = {u.id: u for u in crm.sdr_choices()}
        wanted = {}
        for key, raw in quotas.items():
            n = _int(raw)
            if n < 0:
                raise crm.Refused("As quantidades não podem ser negativas.")
            if n and key not in sdrs:
                raise crm.Refused("Escolha só SDRs da lista.")
            if n:
                wanted[key] = n
        given = sum(wanted.values())
        if given != quantity:
            raise crm.Refused(f"A soma das quantidades dos SDRs ({given}) precisa ser igual ao total de leads "
                              f"({quantity}).")
        owners = []
        left = dict(wanted)
        while left:  # um para cada por vez: todos recebem contatos do topo da pirâmide
            for uid in list(left):
                owners.append(uid)
                left[uid] -= 1
                if not left[uid]:
                    del left[uid]

    tiers = contact_tiers(base)
    contacts = sorted(_free(base.id, ddds).all(),
                      key=lambda c: (TIER_ORDER.get(getattr(tiers.get(c.id), "key", ""), 3), c.id))[:quantity]
    names = crm.people()
    now = now_br()
    origin = " ".join(base.name.split())[:120]
    leads = [V2Lead(name=c.full_name[:255], phone=c.phone, email=c.email, category="outbound", origin=origin,
                    base_id=base.id, contact_id=c.id, sdr_id=owner, cadence_id=cadence.id if cadence else None, sdr_stage="novo", sdr_stage_at=now,
                    created_at=now, created_by=user_id, updated_at=now)
             for c, owner in zip(contacts, owners)]
    db.session.add_all(leads)
    db.session.flush()
    events = []
    for lead in leads:
        who = names.get(lead.sdr_id)
        text = f"origem {origin} · card criado a partir da base" + (f" · SDR {who.display_name}" if who else "")
        text += f" · cadência {cadence.name}" if cadence else ""
        events.append(V2LeadEvent(lead_id=lead.id, kind="criado", funnel="sdr", to_stage="novo", text=text,
                                  user_id=user_id, at=now))
    db.session.add_all(events)
    db.session.commit()
    result: dict[int | None, int] = {}
    for owner in owners[:len(leads)]:
        result[owner] = result.get(owner, 0) + 1
    return result


def card_of(contact_id: int, sdr_id: int, user_id: int) -> V2Lead:
    """Card em Lead novo de um contato só (2.0.0-alfa.165), do SDR que ligou para ele. Não faz commit."""
    contact = db.session.get(Contact, contact_id)
    names, now = crm.people(), now_br()
    origin = " ".join(db.session.get(Base, contact.base_id).name.split())[:120]
    owner = sdr_id if sdr_id in {u.id for u in crm.sdr_choices()} else None
    lead = V2Lead(name=contact.full_name[:255], phone=contact.phone, email=contact.email, category="outbound",
                  origin=origin, base_id=contact.base_id, contact_id=contact.id, sdr_id=owner, sdr_stage="novo",
                  sdr_stage_at=now, created_at=now, created_by=user_id, updated_at=now)
    db.session.add(lead)
    db.session.flush()
    text = f"origem {origin} · card criado a partir de uma ligação"
    text += f" · SDR {names[owner].display_name}" if owner in names else ""
    db.session.add(V2LeadEvent(lead_id=lead.id, kind="criado", funnel="sdr", to_stage="novo", text=text,
                               user_id=user_id, at=now))
    return lead


def returnable_ids(leads) -> set[int]:
    """Dos leads dados, os que podem voltar para a base: vieram de uma base e ainda não andaram (crm.delete_blocker,
    em poucas consultas)."""
    from .cof_models import V2CofEnvio
    from .models import V2Activity, V2LeadFile, V2Meeting

    ids = {l.id for l in leads if l.base_id and l.sdr_stage == "novo" and not l.sales_stage and not l.onb_stage}
    if not ids:
        return set()
    for model in (V2Activity, V2Meeting, V2LeadFile, V2CofEnvio, V2Call):
        ids -= {i for (i,) in db.session.query(model.lead_id).filter(model.lead_id.in_(ids)).distinct()}
    worked = db.session.query(V2LeadEvent.lead_id).filter(V2LeadEvent.lead_id.in_(ids),
                                                          V2LeadEvent.kind.notin_(crm._SETUP_EVENTS)).distinct()
    return ids - {i for (i,) in worked}


def return_to_base(raw_ids) -> tuple[int, int]:
    """Desfaz os cards escolhidos. Devolve (quantos voltaram, quantos ficaram porque já andaram ou não vieram de
    base)."""
    try:
        ids = sorted({int(i) for i in raw_ids})[:MAX_RETURN]
    except (TypeError, ValueError):
        ids = []
    if not ids:
        raise crm.Refused("Marque os cards de Lead novo que voltam para a base.")
    leads = V2Lead.query.filter(V2Lead.id.in_(ids)).all()
    ok = returnable_ids(leads)
    if ok:
        V2LeadEvent.query.filter(V2LeadEvent.lead_id.in_(ok)).delete(synchronize_session=False)
        V2Lead.query.filter(V2Lead.id.in_(ok)).delete(synchronize_session=False)
        db.session.commit()
    return len(ok), len(leads) - len(ok)

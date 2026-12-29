"""Da base de leads para o Pipeline SDR (2.0.0-alfa.75).

As bases de leads do menu são as do sistema atual (tabelas base e contact), que a 2.x só lê. Um contato "já foi
trabalhado" quando o telefone dele (ou o próprio contato) já tem card no CRM (v2_lead), em qualquer etapa ou funil.

- Criar cards no Pipeline: dos contatos sem card, filtrados pelos DDDs escolhidos (nenhum = todos), os N primeiros
  na ordem da pirâmide da base (A, depois B, depois C, depois o resto) viram leads em Lead novo, com o nome, o
  telefone e o e-mail do contato. Sem SDR (o time direciona depois) ou já repartidos entre os SDRs, com quantos
  para cada (a soma tem de dar o total), um para cada por vez.
- Já abordado (2.0.0-alfa.171): contato que já recebeu ligação, WhatsApp ou LinkedIn (tabela activity: época do
  Pipedrive, planilhas e Fila). Fica fora do Criar cards, para ninguém ser abordado de novo, a não ser que o time marque
  para incluir. E-mail não conta, porque o disparo vai para a base inteira. Desde a 2.0.0-alfa.175 olha também o espelho
  do Pipedrive (no_pipe.py): todos os telefones da pessoa e quem só tem negócio aberto lá.
- Devolver para a base: os cards que vieram de uma base e ainda estão parados em Lead novo, sem nada feito, são
  desfeitos (o contato continua na base, sem card, e volta a ficar disponível).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, func, or_, select

from ..goals import now_br
from ..models import Activity, Base, Contact, db, request_cache
from . import crm, no_pipe
from .models import V2Cadence, V2Call, V2Lead, V2LeadEvent

MAX_RETURN = 2000  # cards devolvidos de uma vez
TIER_ORDER = {"A": 0, "B": 1, "C": 2}


def _has_card():
    """Condição "o contato já tem card": o telefone ou o próprio contato já é de um lead do CRM."""
    return select(V2Lead.id).where(or_(V2Lead.phone == Contact.phone, V2Lead.contact_id == Contact.id)).exists()


def _touched():
    """Condição "o contato já foi abordado". O e-mail só identifica atividade que veio sem telefone, como em metrics.py."""
    human = Activity.channel != "email"
    return or_(select(Activity.id).where(Activity.phone == Contact.phone, human).exists(),
               select(Activity.id).where(Activity.phone.is_(None), Activity.email == Contact.email, human).exists())


def _groups(base_id: int):
    """Cada contato da base: (id, telefone, tem card, situação). Situação: "again" já foi abordado (aqui ou no Pipedrive),
    "deal" só tem negócio aberto no Pipedrive, "fresh" ninguém trabalhou."""
    pipe = no_pipe.index()
    for cid, phone, email, card, touched in db.session.query(
            Contact.id, Contact.phone, Contact.email, case((_has_card(), 1), else_=0),
            case((_touched(), 1), else_=0)).filter(Contact.base_id == base_id):
        mark = pipe.find(phone, email)
        yield cid, phone, bool(card), ("again" if touched or mark and mark.worked else "deal" if mark else "fresh")


def _free(base_id: int, ddds=(), groups=("fresh",)) -> set[int]:
    return {cid for cid, phone, card, group in _groups(base_id)
            if not card and group in groups and (not ddds or phone[:2] in ddds)}


def summary(base_id: int) -> dict:
    """Quantos contatos a base tem, quantos já têm card, quantos já foram abordados e quantos estão livres. Dos sem card,
    por DDD: (DDD, ninguém trabalhou, já abordados, com negócio aberto no Pipedrive)."""
    cache = request_cache("base_summary")
    if base_id in cache:
        return cache[base_id]
    out = {"total": 0, "with_card": 0, "touched": 0, "fresh": 0, "again": 0, "deal": 0}
    ddds: dict[str, dict] = {}
    for _cid, phone, card, group in _groups(base_id):
        out["total"] += 1
        out["touched"] += group == "again"
        if card:
            out["with_card"] += 1
            continue
        out[group] += 1
        row = ddds.setdefault(phone[:2], {"fresh": 0, "again": 0, "deal": 0})
        row[group] += 1
    total = out["total"]
    out.update(free=total - out["with_card"], ddds=[(d, n["fresh"], n["again"], n["deal"]) for d, n in sorted(ddds.items())],
               pct=100.0 * out["with_card"] / total if total else 0.0,
               touched_pct=100.0 * out["touched"] / total if total else 0.0)
    cache[base_id] = out
    return out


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
             cadence: V2Cadence | None = None, touched: bool = False, deals: bool = False) -> dict[int | None, int]:
    """Cria os cards em Lead novo. Devolve quantos ficaram com cada SDR (None = sem SDR). A cadência começa quando o
    SDR dá o play no card (2.0.0-alfa.129). Quem já foi abordado só entra com touched; quem tem negócio aberto
    no Pipedrive, só com deals."""
    from ..priority import contact_tiers

    # DDD escolhido sem contato livre não vira "todos os DDDs": a conta dá zero e o pedido é recusado
    ddds = sorted({str(d).strip() for d in ddds if str(d).strip().isdigit() and len(str(d).strip()) == 2})
    quantity = _int(quantity)
    groups = ("fresh",) + (("again",) if touched else ()) + (("deal",) if deals else ())
    free = _free(base.id, ddds, groups)
    available = len(free)
    if available == 0:
        if len(groups) < 3 and _free(base.id, ddds, ("fresh", "again", "deal")):
            raise crm.Refused("Todos os contatos sem card" + (" desses DDDs" if ddds else " desta base")
                              + " já foram abordados ou estão no Pipedrive. Marque a opção de incluir se quiser abordar "
                              "assim mesmo.")
        raise crm.Refused("Não há contatos sem card nesta base" + (" nesses DDDs." if ddds else "."))
    if quantity < 1:
        raise crm.Refused("Informe quantos leads vão para o Pipeline.")
    if quantity > available:
        raise crm.Refused(f"Só há {available} contato(s) sem card{'' if len(groups) == 3 else ' para abordar'}"
                          f"{' nesses DDDs' if ddds else ''}.")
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
    contacts = sorted((c for c in Contact.query.filter_by(base_id=base.id) if c.id in free),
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


# etapas em que um contato da base pode entrar (2.0.0-alfa.202). Depois de Aguardando COF, só com a COF enviada por aqui
SDR_ENTRIES = ("novo", "tentativa", "retorno", "reagendar")
SALES_ENTRY = "aguarda_cof"
RESUME = "Retomar contato"
ONB_ENTRY = "inicio"  # contrato já ganho no Pipedrive: direto ao onboarding, só líderes e administradores (2.0.0-alfa.204)


@dataclass
class Source:
    """Quem vai para o pipeline sem estar numa base (vem do Pipedrive). Tem os mesmos campos que se usam do Contact."""
    full_name: str
    phone: str | None
    email: str | None = None
    base_id: int | None = None
    id: int | None = None


def entries(user) -> list[tuple[str, str, str]]:
    """(funil, etapa, nome) que a pessoa pode escolher: o time, todas; SDR e closer, as do próprio pipeline."""
    functions, team = crm.secoes.functions_of(user), crm.is_team(user)
    out = [("sdr", k, crm.SDR_LABEL[k]) for k in SDR_ENTRIES] if team or "sdr" in functions else []
    if team or "closer" in functions:
        out.append(("vendas", SALES_ENTRY, crm.SALES_LABEL[SALES_ENTRY]))
    if team:
        out.append(("onboarding", ONB_ENTRY, crm.ONB_LABEL[ONB_ENTRY]))
    return out


def card_for(contact) -> V2Lead | None:
    """Card que já existe para o contato (pelo contato ou pelo telefone, com ou sem o 9)."""
    same = [V2Lead.phone.in_(crm._same_phones(contact.phone))] if contact.phone else []
    same += [V2Lead.contact_id == contact.id] if contact.id else []
    return V2Lead.query.filter(or_(*same)).order_by(V2Lead.id.desc()).first() if same else None


def _day(value, missing: str, future: bool) -> date:
    try:
        day = date.fromisoformat(value or "")
    except ValueError:
        raise crm.Refused(missing) from None
    today = now_br().date()
    if day < today - timedelta(days=3650) or day > today + timedelta(days=365 if future else 0):
        raise crm.Refused(missing)
    return day


def to_onboarding(lead: V2Lead, form, user) -> None:
    """Contrato ganho fora daqui: o card vai para Início do onboarding. O ganho fica com a data informada, que é a que conta nas
    metas do closer. Vale para card novo ou para o que já estava em outro pipeline. Não faz commit."""
    if not crm.is_team(user):
        raise crm.Refused("Só líderes e administradores levam direto para o onboarding.")
    if lead.onb_stage:
        raise crm.Refused(f"{lead.name} já está no onboarding.")
    if crm.open_meeting(lead) is not None:
        raise crm.Refused("Há uma reunião em aberto: registre o resultado dela ou cancele antes, na ficha.")
    impl = crm._pick(form.get("implantador"), crm.implantador_choices(), "Escolha o implantador que vai cuidar do onboarding.")
    won = _day(form.get("ganho_em"), "Informe a data do contrato ganho (até hoje).", False)
    starts = _day(form.get("inicio_em"), "Informe o início do cronograma.", True)
    if form.get("closer"):
        lead.closer_id = crm._pick(form.get("closer"), crm.closer_choices(), "Escolha um closer da lista.").id
    lead.entrada = lead.entrada or crm.ENTRY_PIPE
    lead.lost_reason = lead.sales_lost_reason = None
    if lead.sdr_stage != crm.SDR_WIN:
        crm._set_sdr(lead, crm.SDR_WIN, user.id, "Contrato já ganho no Pipedrive")
    if lead.sales_stage != "ganho":
        crm._set_sales(lead, "ganho", user.id, "Contrato ganho no Pipedrive", min(datetime.combine(won, time(12)), now_br()))
    crm.start_onboarding(lead, impl, user.id, starts)


def add_contact(contact, stage: str, sdr_id, closer_id, user, history=None, form=None) -> tuple[V2Lead, int]:
    """Leva um contato da base, ou uma pessoa do Pipedrive (Source), para o pipeline, na etapa em que a negociação está, com o
    histórico do Pipedrive (pipe_historico.Found). form: os campos do onboarding. Devolve (lead, registros trazidos)."""
    from sqlalchemy.exc import IntegrityError

    from .. import ver_como
    from . import atividades, pipe_historico

    funnel = next((f for f, key, _label in entries(user) if key == stage), None)
    if funnel is None:
        raise crm.Refused("Escolha a etapa em que o contato entra.", "etapa")
    if card_for(contact) is not None:
        raise crm.Refused(f"{contact.full_name} já tem card no Pipeline.")
    me, team = ver_como.person_id(user.id), crm.is_team(user)
    if not team:
        sdr_id, closer_id = (me, None) if funnel == "sdr" else (None, me)
    sdr = crm._pick(sdr_id, crm.sdr_choices(), "Escolha um SDR da lista.").id if sdr_id else None
    closer = None
    if funnel == "sdr" and stage != "novo" and sdr is None:
        raise crm.Refused("Escolha o SDR que cuida do contato.", "sdr")
    if funnel == "vendas":
        closer = crm._pick(closer_id, crm.closer_choices(), "Escolha o closer que cuida do contato.").id
    now, names = now_br(), crm.people()
    origin = " ".join(db.session.get(Base, contact.base_id).name.split())[:120] if contact.base_id else "Pipedrive"
    lead = V2Lead(name=contact.full_name[:255], phone=contact.phone, email=contact.email, category="outbound",
                  origin=origin, base_id=contact.base_id, contact_id=contact.id, sdr_id=sdr, closer_id=closer,
                  sdr_stage="novo" if funnel == "sdr" else crm.SDR_WIN, sdr_stage_at=now,
                  entrada=None if funnel == "sdr" else crm.ENTRY_PIPE, created_at=now, created_by=user.id, updated_at=now)
    db.session.add(lead)
    try:
        db.session.flush()
    except IntegrityError:  # duas pessoas ao mesmo tempo
        db.session.rollback()
        raise crm.Refused("Esse contato já tem card no Pipeline.") from None
    who = names.get(sdr if funnel == "sdr" else closer)
    text = f"origem {origin} · " + ("contato levado da base para o pipeline" if contact.base_id else "trazido do Pipedrive")
    text += f" · {'SDR' if funnel == 'sdr' else 'closer'} {who.display_name}" if who else ""
    db.session.add(V2LeadEvent(lead_id=lead.id, kind="criado", funnel="sdr" if funnel == "sdr" else "vendas", to_stage="novo" if funnel == "sdr" else None,
                               text=text, user_id=user.id, at=now))
    brought = pipe_historico.save(lead, history) if history is not None else 0
    if funnel == "vendas":
        crm._set_sales(lead, stage, user.id, "Reunião realizada antes de entrar no BestPipe", now)
        atividades.after_held(lead, None, user.id)
    elif funnel == "onboarding":
        to_onboarding(lead, form or {}, user)
    elif stage != "novo":
        crm._set_sdr(lead, stage, user.id, "Etapa em que a negociação estava", now)
    db.session.flush()
    if stage != "novo" and not atividades.open_of(lead):  # card em andamento não fica sem próximo passo
        atividades.create(lead, "ligacao_whatsapp", RESUME, now + timedelta(minutes=10), closer or sdr, user.id, auto=True)
    db.session.commit()
    return lead, brought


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

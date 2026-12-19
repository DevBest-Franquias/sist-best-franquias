"""As bases da prospecção ativa e o Pipedrive alimentando o CRM próprio (2.0.0-alfa.7).

O que faz, sempre só lendo as tabelas do sistema atual e do espelho do Pipedrive:
1. todo contato das bases vira lead (um por telefone: o mesmo número em duas bases é um lead só);
2. toda pessoa com negócio no Pipedrive que ainda não é lead também entra (origem "Pipedrive");
3. cada lead recebe o que já foi feito com ele fora do CRM: quantos contatos (atividades das planilhas e do
   Pipedrive, pela mesma regra das bases: telefone, ou e-mail quando a atividade não tem telefone), o último
   contato e a situação do negócio no Pipedrive;
4. com isso a etapa anda sozinha, para ninguém abordar de novo quem já foi trabalhado:
   - Lead novo já contatado (ou com negócio) vai para Tentativa de contato;
   - negócio que chegou à reunião (ou foi ganho) leva o lead para Reunião agendada, se o CRM não tem reunião dele;
   - negócio perdido (sem outro aberto) leva o lead para Perdido, com o motivo do Pipedrive.
   Os movimentos automáticos só andam para frente, ficam no registro do lead como feitos pelo sistema e cada um é
   aplicado uma vez só (pd_mark): se o time mexer depois, o sistema não desfaz.
5. o SDR do lead, quando vazio, vem do dono do negócio ou da última atividade no Pipedrive.

Roda sozinho ao abrir as telas do CRM (no máximo a cada INTERVAL), pelo botão "Atualizar com o Pipedrive" e na
conferência diária do Pipedrive (/tarefas/pipedrive).
"""

import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import case, exists, func, insert, literal, select, update

from ..goals import milestone_dates, now_br
from ..models import Activity, Base, Contact, PipedriveActivity, PipedriveDeal, PipedrivePerson, User, db
from ..pipedrive import milestone_stage
from .models import V2Document, V2Lead, V2LeadEvent, V2Meeting

INTERVAL = timedelta(minutes=10)
STATE = ("crm", "sync", "estado")  # space, collection, doc_id em v2_document
PD_STATUS = {"aberto": "Negócio aberto", "reuniao": "Reunião no Pipedrive", "ganho": "Ganho no Pipedrive",
             "perdido": "Perdido no Pipedrive"}
EARLY = ("novo", "tentativa", "retorno")  # etapas que o Pipedrive ainda pode empurrar para Perdido
BEFORE_MEETING = ("novo", "tentativa", "retorno", "reagendar")


@dataclass
class Result:
    from_bases: int = 0
    from_pipedrive: int = 0
    updated: int = 0
    to_tentativa: int = 0
    to_reuniao: int = 0
    to_perdido: int = 0
    sdr_filled: int = 0

    @property
    def created(self) -> int:
        return self.from_bases + self.from_pipedrive

    @property
    def moved(self) -> int:
        return self.to_tentativa + self.to_reuniao + self.to_perdido


# ------------------------------------------------------------------ quando rodar

def _state_doc() -> V2Document | None:
    space, collection, doc_id = STATE
    return V2Document.query.filter_by(space=space, collection=collection, doc_id=doc_id).first()


def last_run() -> dict:
    """Quando rodou por último e o que fez ({} = nunca)."""
    doc = _state_doc()
    return doc.as_dict() if doc else {}


def last_run_at() -> datetime | None:
    try:
        return datetime.fromisoformat(last_run().get("at", ""))
    except (TypeError, ValueError):
        return None


def _save_state(result: Result | None, at: datetime, user_id: int | None) -> None:
    doc = _state_doc()
    if doc is None:
        space, collection, doc_id = STATE
        doc = V2Document(space=space, collection=collection, doc_id=doc_id)
        db.session.add(doc)
    data = {"at": at.isoformat(timespec="seconds")}
    if result is not None:
        data["result"] = asdict(result)
    doc.data, doc.updated_by = json.dumps(data), user_id
    db.session.commit()


def maybe_sync(force: bool = False) -> Result | None:
    """Ao abrir as telas do CRM: roda se a última vez foi há mais de INTERVAL. Erro aqui não derruba a tela."""
    at = last_run_at()
    if not force and at is not None and now_br() - at < INTERVAL:
        return None
    try:
        return sync()
    except Exception:  # noqa: BLE001 - a tela abre com os dados de antes; o erro fica no log
        db.session.rollback()
        import logging

        logging.getLogger(__name__).exception("Sincronização do CRM falhou")
        return None


# ------------------------------------------------------------------ sincronização

def sync(user_id: int | None = None) -> Result:
    now = now_br()
    _save_state(None, now, user_id)  # marca o início: outra tela aberta agora não roda junto
    result = Result()
    result.from_bases = _import_contacts(now)
    persons = _person_index()
    result.from_pipedrive = _import_pipedrive_persons(now, persons)
    _refresh(now, persons, result)
    db.session.commit()
    _save_state(result, now, user_id)
    return result


def _import_contacts(now: datetime) -> int:
    """Contatos das bases que ainda não são leads (um por telefone), num INSERT … SELECT só."""
    first_of_phone = select(func.min(Contact.id)).group_by(Contact.phone)
    taken_phones = select(V2Lead.phone).where(V2Lead.phone.isnot(None))
    taken_contacts = select(V2Lead.contact_id).where(V2Lead.contact_id.isnot(None))
    origin = case((func.lower(Base.name).like("base%"), Base.name), else_=literal("Base ") + Base.name)
    stamp = literal(now, type_=db.DateTime)
    source = (
        select(Contact.full_name, Contact.phone, Contact.email, literal("outbound"), func.substr(origin, 1, 120),
               Contact.base_id, Contact.id, literal("novo"), stamp, stamp, stamp, literal(0))
        .join(Base, Base.id == Contact.base_id)
        .where(Contact.id.in_(first_of_phone), Contact.phone.notin_(taken_phones),
               Contact.id.notin_(taken_contacts))
    )
    columns = ["name", "phone", "email", "category", "origin", "base_id", "contact_id", "sdr_stage",
               "sdr_stage_at", "created_at", "updated_at", "touch_count"]
    in_crm = select(func.count(V2Lead.id)).where(V2Lead.contact_id.isnot(None))
    before = db.session.execute(in_crm).scalar()
    db.session.execute(insert(V2Lead).from_select(columns, source))
    created = db.session.execute(in_crm).scalar() - before  # (o rowcount do INSERT … SELECT nem sempre vem)
    if created:
        # Registro de criação de cada lead novo vindo de base (os que ainda não têm registro nenhum)
        no_event = ~exists().where(V2LeadEvent.lead_id == V2Lead.id)
        events = (
            select(V2Lead.id, stamp, literal("criado"), literal("sdr"), literal("novo"),
                   literal("Veio da base ") + Base.name)
            .join(Base, Base.id == V2Lead.base_id)
            .where(V2Lead.contact_id.isnot(None), no_event)
        )
        db.session.execute(insert(V2LeadEvent).from_select(
            ["lead_id", "at", "kind", "funnel", "to_stage", "text"], events))
    return created


@dataclass
class _Persons:
    by_phone: dict  # telefone → {person_id}
    by_email: dict
    deals: dict  # person_id → [PipedriveDeal (colunas)]
    names: dict  # person_id → (nome, telefone, e-mail)


def _person_index() -> _Persons:
    by_phone, by_email, names = {}, {}, {}
    rows = db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name, PipedrivePerson.phones,
                                     PipedrivePerson.emails))
    for pid, name, phones, emails in rows:
        phone_list = [p for p in (phones or "").split(",") if p]
        email_list = [e for e in (emails or "").split(",") if e]
        for phone in phone_list:
            by_phone.setdefault(phone, set()).add(pid)
        for email in email_list:
            by_email.setdefault(email.lower(), set()).add(pid)
        names[pid] = (name, phone_list[0] if phone_list else None, email_list[0].lower() if email_list else None)
    deals = {}
    rows = db.session.execute(
        select(PipedriveDeal.id, PipedriveDeal.person_id, PipedriveDeal.status, PipedriveDeal.owner_id,
               PipedriveDeal.lost_reason, PipedriveDeal.add_time)
        .where(PipedriveDeal.person_id.isnot(None), PipedriveDeal.status != "deleted"))
    for row in rows:
        deals.setdefault(row.person_id, []).append(row)
    return _Persons(by_phone, by_email, deals, names)


def _import_pipedrive_persons(now: datetime, persons: _Persons) -> int:
    """Pessoas com negócio no Pipedrive que não são leads ainda (nem pelo telefone, nem pelo e-mail)."""
    phones = {p for (p,) in db.session.execute(select(V2Lead.phone).where(V2Lead.phone.isnot(None)))}
    emails = {e.lower() for (e,) in db.session.execute(select(V2Lead.email).where(V2Lead.email.isnot(None)))}
    rows = []
    for pid in sorted(persons.deals):
        name, phone, email = persons.names.get(pid, (None, None, None))
        if not (phone or email) or (phone and phone in phones) or (email and email in emails):
            continue
        if phone:
            phones.add(phone)
        if email:
            emails.add(email)
        rows.append({"name": (name or "Sem nome")[:255], "phone": phone, "email": email, "category": "outbound",
                     "origin": "Pipedrive", "sdr_stage": "novo", "sdr_stage_at": now, "created_at": now,
                     "updated_at": now, "touch_count": 0})
    if not rows:
        return 0
    db.session.execute(insert(V2Lead), rows)
    ids = db.session.execute(select(V2Lead.id).where(V2Lead.origin == "Pipedrive", V2Lead.created_at == now,
                                                     ~exists().where(V2LeadEvent.lead_id == V2Lead.id))).scalars()
    db.session.execute(insert(V2LeadEvent), [
        {"lead_id": i, "at": now, "kind": "criado", "funnel": "sdr", "to_stage": "novo",
         "text": "Veio do Pipedrive (pessoa com negócio)"} for i in ids])
    return len(rows)


def _touches() -> tuple[dict, dict]:
    """Atividades por telefone e, as sem telefone, por e-mail: (quantas, último dia)."""
    by_phone = {p: (n, d) for p, n, d in db.session.execute(
        select(Activity.phone, func.count(Activity.id), func.max(Activity.contact_date))
        .where(Activity.phone.isnot(None)).group_by(Activity.phone))}
    by_email = {e.lower(): (n, d) for e, n, d in db.session.execute(
        select(Activity.email, func.count(Activity.id), func.max(Activity.contact_date))
        .where(Activity.phone.is_(None), Activity.email.isnot(None)).group_by(Activity.email))}
    return by_phone, by_email


def _as_date(value) -> date | None:
    if value is None or isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _fmt(day: date | None) -> str:
    return day.strftime("%d/%m/%Y") if day else ""


def _refresh(now: datetime, persons: _Persons, result: Result) -> None:
    by_phone, by_email = _touches()
    reached = milestone_dates(milestone_stage("reuniao"))
    users = {pd: uid for uid, pd in db.session.execute(
        select(User.id, User.pd_user_id).where(User.pd_user_id.isnot(None), User.active.is_(True)))}
    activity_owner = {}
    for pid, owner in db.session.execute(
            select(PipedriveActivity.person_id, PipedriveActivity.owner_id)
            .where(PipedriveActivity.person_id.isnot(None), PipedriveActivity.owner_id.isnot(None))
            .order_by(PipedriveActivity.add_time, PipedriveActivity.id)):
        activity_owner[pid] = owner  # fica a mais recente
    with_meeting = set(db.session.execute(select(V2Meeting.lead_id).distinct()).scalars())

    updates, events = [], []
    leads = db.session.execute(select(
        V2Lead.id, V2Lead.phone, V2Lead.email, V2Lead.sdr_stage, V2Lead.sdr_id, V2Lead.touch_count,
        V2Lead.last_contact_on, V2Lead.pd_deal_id, V2Lead.pd_status, V2Lead.pd_mark)).all()
    for lead in leads:
        count, last = 0, None
        for found in (by_phone.get(lead.phone), by_email.get((lead.email or "").lower()) if lead.email else None):
            if found:
                count += found[0]
                day = _as_date(found[1])
                last = max(last, day) if last and day else (last or day)
        pids = set(persons.by_phone.get(lead.phone, ())) if lead.phone else set()
        if lead.email:
            pids |= persons.by_email.get(lead.email.lower(), set())
        deals = [d for pid in pids for d in persons.deals.get(pid, ())]
        deals.sort(key=lambda d: (d.add_time or datetime.min, d.id))
        met = [d for d in deals if d.id in reached or d.status == "won"]
        open_deals = [d for d in deals if d.status == "open"]
        latest = deals[-1] if deals else None
        if met:
            deal = met[-1]
            status = "ganho" if deal.status == "won" else "reuniao"
        elif open_deals:
            deal, status = open_deals[-1], "aberto"
        elif latest is not None and latest.status == "lost":
            deal, status = latest, "perdido"
        else:
            deal, status = latest, None

        change = {}
        if count != (lead.touch_count or 0):
            change["touch_count"] = count
        if last != _as_date(lead.last_contact_on):
            change["last_contact_on"] = last
        if (deal.id if deal else None) != lead.pd_deal_id:
            change["pd_deal_id"] = deal.id if deal else None
        if status != lead.pd_status:
            change["pd_status"] = status

        # Etapa: só para frente, uma vez por negócio, sem passar por cima de reunião registrada no CRM
        stage, to, text, mark = lead.sdr_stage, None, None, None
        if status in ("reuniao", "ganho") and stage in BEFORE_MEETING and lead.id not in with_meeting \
                and lead.pd_mark != f"reuniao:{deal.id}":
            when = reached.get(deal.id, (None,))[0]
            to, mark = "reuniao", f"reuniao:{deal.id}"
            text = f"Reunião agendada no Pipedrive (negócio {deal.id}" + (
                f", em {_fmt(when.date())})" if when else ")")
            result.to_reuniao += 1
        elif status == "perdido" and stage in EARLY and lead.pd_mark != f"perdido:{deal.id}":
            to, mark = "perdido", f"perdido:{deal.id}"
            reason = (deal.lost_reason or "").strip() or "Perdido no Pipedrive"
            change["lost_reason"] = reason[:80]
            text = f"Negócio {deal.id} perdido no Pipedrive · Motivo: {reason[:200]}"
            result.to_perdido += 1
        elif stage == "novo" and (count or deals):
            to = "tentativa"
            text = (f"Já teve contato: {count} {'atividade' if count == 1 else 'atividades'}, a última em {_fmt(last)}"
                    if count else "Já tem negócio no Pipedrive")
            result.to_tentativa += 1
        if to:
            change.update(sdr_stage=to, sdr_stage_at=now)
            if mark:
                change["pd_mark"] = mark
            events.append({"lead_id": lead.id, "at": now, "kind": "etapa", "funnel": "sdr", "from_stage": stage,
                           "to_stage": to, "text": f"Automático: {text}"})

        if lead.sdr_id is None and (to or stage) != "novo":  # Lead novo só cai para o SDR direcionado pelo time
            owner = (reached.get(deal.id, (None, None))[1] if deal and deal.id in reached else None) \
                or (deal.owner_id if deal else None)
            if owner not in users:
                owner = next((activity_owner[p] for p in sorted(pids) if activity_owner.get(p) in users), owner)
            if owner in users:
                change["sdr_id"] = users[owner]
                events.append({"lead_id": lead.id, "at": now, "kind": "responsavel",
                               "text": "Automático: SDR definido pelo dono no Pipedrive"})
                result.sdr_filled += 1

        if change:
            change["id"] = lead.id
            change["updated_at"] = now
            updates.append(change)

    # Atualização em lote por chave primária, agrupada pelas mesmas colunas (o executemany pede o mesmo formato)
    groups = {}
    for change in updates:
        groups.setdefault(tuple(sorted(change)), []).append(change)
    for rows in groups.values():
        db.session.execute(update(V2Lead), rows)
    if events:
        for event in events:
            event.setdefault("from_stage", None)
            event.setdefault("to_stage", None)
            event.setdefault("funnel", None)
        db.session.execute(insert(V2LeadEvent), events)
    result.updated = len(updates)


def describe(result: Result | dict | None) -> str:
    """Resumo para a pessoa ("12 leads novos, 30 mudaram de etapa")."""
    if result is None:
        return ""
    data = asdict(result) if isinstance(result, Result) else result
    created = data.get("from_bases", 0) + data.get("from_pipedrive", 0)
    moved = data.get("to_tentativa", 0) + data.get("to_reuniao", 0) + data.get("to_perdido", 0)
    parts = []
    if created:
        parts.append(f"{created} {'lead novo' if created == 1 else 'leads novos'}")
    if moved:
        parts.append(f"{moved} {'mudou' if moved == 1 else 'mudaram'} de etapa")
    if data.get("updated", 0) and not parts:
        parts.append(f"{data['updated']} {'lead atualizado' if data['updated'] == 1 else 'leads atualizados'}")
    return ", ".join(parts) or "nada mudou"


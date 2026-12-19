"""As bases da prospecção ativa e o Pipedrive alimentando o CRM próprio (2.0.0-alfa.7; espelho dos funis na alfa.9).

O que faz, sempre só lendo as tabelas do sistema atual e do espelho do Pipedrive:
1. todo contato das bases vira lead (um por telefone: o mesmo número em duas bases é um lead só);
2. quem tem negócio no funil de pré-vendas (fora da etapa de entrada) ou no funil dos closers e ainda não é lead
   também entra (origem "Pipedrive");
3. cada lead recebe o que já foi feito com ele fora do CRM: quantos contatos (atividades das planilhas e do
   Pipedrive, pela mesma regra das bases; e-mail não conta, é opcional como o LinkedIn), o último contato e onde
   está o negócio no Pipedrive;
4. carga dos funis do Pipedrive, UMA VEZ SÓ (2.0.0-alfa.9): na primeira atualização depois do deploy, cada lead vai
   para onde o Pipedrive diz que ele está; cada lead que entrar depois é colocado assim uma vez, quando entra. Daí
   em diante a etapa é do CRM: o Pipedrive só atualiza contatos, último contato e a situação mostrada no lead.
   - funil de pré-vendas: a etapa do negócio vira a etapa do funil de prospecção do CRM e o dono do negócio vira o
     SDR. A etapa de entrada (o "novo" do Pipedrive, cheio de sujeira) não conta: negócio parado nela é ignorado;
   - funil dos closers (novas franquias): o lead fica em Reunião agendada na prospecção, a etapa do negócio vira a
     etapa do funil de vendas e o dono vira o closer;
   - ganho no pré-vendas = Reunião agendada; perdido (sem outro aberto) = Perdido, com o motivo de lá;
   - sem negócio que conte: contatado vai para Tentativa de contato (sem SDR: só cai para alguém direcionado);
   - lead em que o time já mexeu pelo CRM só é movido se tiver negócio que conte, e nunca por cima de reunião
     registrada no CRM.
Roda sozinho ao abrir as telas do CRM (no máximo a cada INTERVAL), pelo botão "Atualizar com o Pipedrive" e na
conferência diária do Pipedrive (/tarefas/pipedrive).

sync_lead (2.0.0-alfa.10): o botão "Sincronizar agora" da ficha do lead busca na API do Pipedrive a pessoa, os
negócios e as atividades dela (o mesmo que o webhook grava no espelho) e atualiza as informações daquele lead.
status() alimenta o indicador "Sincronizado com o Pipedrive" das telas.
"""

import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import case, exists, func, insert, literal, select, true, update

from ..goals import now_br
from ..models import (Activity, AppSetting, Base, Contact, PipedriveDeal, PipedriveEvent, PipedrivePerson,
                      PipedrivePipeline, PipedriveStage, User, db)
from ..pipedrive import _fold
from .models import V2Document, V2Lead, V2LeadEvent, V2Meeting

INTERVAL = timedelta(minutes=10)
STATE = ("crm", "sync", "estado")  # space, collection, doc_id em v2_document
LOAD = ("crm", "sync", "carga_funis")  # carga única dos funis do Pipedrive já feita (quando)
PD_STATUS = {"aberto": "No pré-vendas", "reuniao": "Com os closers", "ganho": "Ganho no Pipedrive",
             "perdido": "Perdido no Pipedrive", "entrada": "Entrada do Pipedrive"}
NO_EMAIL = "email"  # canal que não conta como contato (é opcional, como o LinkedIn)
HUMAN_KINDS = ("etapa", "responsavel", "reuniao", "resultado")


@dataclass
class Result:
    from_bases: int = 0
    from_pipedrive: int = 0
    updated: int = 0
    moved: int = 0  # mudaram de etapa no funil de prospecção
    sales_moved: int = 0  # mudaram de etapa no funil de vendas
    sdr_filled: int = 0  # ganharam (ou trocaram) SDR ou closer pelo dono no Pipedrive

    @property
    def created(self) -> int:
        return self.from_bases + self.from_pipedrive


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

def _doc(key) -> V2Document | None:
    space, collection, doc_id = key
    return V2Document.query.filter_by(space=space, collection=collection, doc_id=doc_id).first()


def funnels_loaded() -> bool:
    return _doc(LOAD) is not None


def _mark_loaded(at: datetime, user_id: int | None) -> None:
    if _doc(LOAD) is None:
        space, collection, doc_id = LOAD
        db.session.add(V2Document(space=space, collection=collection, doc_id=doc_id, updated_by=user_id,
                                  data=json.dumps({"at": at.isoformat(timespec="seconds")})))


def sync(user_id: int | None = None) -> Result:
    now = now_br()
    _save_state(None, now, user_id)  # marca o início: outra tela aberta agora não roda junto
    result = Result()
    result.from_bases = _import_contacts(now)
    persons = _person_index()
    funnels = _funnels()
    result.from_pipedrive = _import_pipedrive_persons(now, persons, funnels)
    _refresh(now, persons, funnels, result, initial=not funnels_loaded())
    _mark_loaded(now, user_id)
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


# ------------------------------------------------------------------ os funis do Pipedrive

def sdr_stage_for(name: str) -> str:
    """Etapa do funil de pré-vendas do Pipedrive -> etapa do funil de prospecção do CRM (pelo nome)."""
    text = _fold(name)
    if "reuni" in text and ("agend" in text or "marc" in text):
        return "reuniao"
    if "reagend" in text or "no show" in text or "noshow" in text or "no-show" in text:
        return "reagendar"
    if any(w in text for w in ("conect", "convers", "decisor", "retorno", "qualific", "interess", "follow")):
        return "retorno"
    return "tentativa"


def sales_stage_for(name: str) -> str:
    """Etapa do funil dos closers do Pipedrive -> etapa do funil de vendas do CRM (pelo nome)."""
    text = _fold(name)
    if "cof" in text:
        return "cof"
    if "cfe" in text or "apto" in text:
        return "apto_cfe"
    if "alinha" in text:
        return "alinhamentos"
    if "assina" in text or "contrato" in text:
        return "assinatura"
    return "reuniao"


@dataclass
class _Funnels:
    presales: set  # funis de pré-vendas: o da etapa que conta como reunião e os outros dos SDRs (um por SDR)
    closer: int | None  # funil dos closers (novas franquias)
    stages: dict  # stage_id -> (pipeline_id, nome)
    entry: set  # etapa de entrada de cada funil (a primeira): negócio parado nela não conta
    pipelines: dict  # pipeline_id -> nome

    def kind(self, deal) -> str | None:
        """'vendas' (closers), 'pre' (pré-vendas fora da entrada), 'entrada' ou None (outro funil)."""
        if self.closer is not None and deal.pipeline_id == self.closer:
            return "vendas"
        if deal.pipeline_id not in self.presales:
            return None
        if deal.status == "open" and deal.stage_id in self.entry:
            return "entrada"
        return "pre"

    def where(self, deal) -> str:
        pipeline, stage = self.stages.get(deal.stage_id, (deal.pipeline_id, None))
        return " · ".join(x for x in (self.pipelines.get(pipeline), stage) if x) or f"negócio {deal.id}"


PRESALES_WORDS = ("pre-venda", "pre venda", "prevenda", "pre-vendas", "pre vendas", "prevendas", "sdr", "prospec")


def presales_pipelines(closer: int | None = None) -> set:
    """Funis de pré-vendas. Pode haver um por SDR (o do Paulo Victor, o do Mikael…): conta o funil da etapa de
    reunião e todo outro funil (fora o dos closers) que tenha pré-venda, SDR ou prospecção no nome, ou em que a
    maioria dos negócios é de usuários do Pipedrive marcados como SDR."""
    from ..models import PipedriveUser
    from ..pipeline import presales_pipeline_id

    found = set()
    try:
        main = presales_pipeline_id()
    except Exception:  # noqa: BLE001 - sem funil configurado
        main = None
    if main is not None:
        found.add(main)
    for pipeline in PipedrivePipeline.query:
        name = _fold(pipeline.name or "").replace("_", " ")
        if any(word in name for word in PRESALES_WORDS):
            found.add(pipeline.id)
    sdr_owners = select(PipedriveUser.id).where(PipedriveUser.role == "sdr")
    for pipeline_id, total, by_sdr in db.session.execute(
            select(PipedriveDeal.pipeline_id, func.count(PipedriveDeal.id),
                   func.sum(case((PipedriveDeal.owner_id.in_(sdr_owners), 1), else_=0)))
            .where(PipedriveDeal.pipeline_id.isnot(None)).group_by(PipedriveDeal.pipeline_id)):
        if total and (by_sdr or 0) * 2 > total:
            found.add(pipeline_id)
    found.discard(closer)
    found.discard(None)
    return found


def _funnels() -> _Funnels:
    from ..pipeline import closer_pipeline

    closer = closer_pipeline()
    closer_id = closer.id if closer else None
    stages, first = {}, {}
    for stage in PipedriveStage.query.order_by(PipedriveStage.pipeline_id, PipedriveStage.order_nr, PipedriveStage.id):
        stages[stage.id] = (stage.pipeline_id, stage.name)
        first.setdefault(stage.pipeline_id, stage.id)
    pipelines = {p.id: p.name for p in PipedrivePipeline.query}
    return _Funnels(presales_pipelines(closer_id), closer_id, stages, set(first.values()), pipelines)


def owner_logins() -> dict:
    """Usuário do Pipedrive → login do sistema. Pelo vínculo salvo em Usuários; sem vínculo, pelo e-mail; sem
    e-mail que bata, pelo nome (o mesmo critério dos perfis do time: "Mikael" casa com "Mikael Fernandes").
    Quem casa com mais de um login fica de fora."""
    from ..models import PipedriveUser
    from .migrations import _same_person

    logins = User.query.filter(User.active.is_(True)).all()
    linked = {u.pd_user_id: u.id for u in logins if u.pd_user_id}
    taken = set(linked)
    out = dict(linked)
    for pd_user in PipedriveUser.query:
        if pd_user.id in taken:
            continue
        free = [u for u in logins if not u.pd_user_id]
        email = (pd_user.email or "").lower()
        match = [u for u in free if email and (u.email or "").lower() == email]
        if not match:
            match = [u for u in free if _same_person(u.display_name, pd_user.name)
                     or _same_person(u.username, pd_user.name)]
        if len(match) == 1:
            out[pd_user.id] = match[0].id
    return out


@dataclass
class _Persons:
    by_phone: dict  # telefone → {person_id}
    by_email: dict
    deals: dict  # person_id → [PipedriveDeal (colunas)]
    names: dict  # person_id → (nome, telefone, e-mail)


def _matching_persons(phone: str | None, email: str | None):
    """Pessoas do espelho com esse telefone ou e-mail (para um lead só)."""
    conds = []
    if phone:
        conds.append(PipedrivePerson.phones.contains(phone))
    if email:
        conds.append(func.lower(PipedrivePerson.emails).contains(email.lower()))
    if not conds:
        return []
    from sqlalchemy import or_

    rows = PipedrivePerson.query.filter(or_(*conds)).all()
    return [p for p in rows if (phone and phone in p.phone_list) or
            (email and email.lower() in [e.lower() for e in p.email_list])]


def _person_index(phone: str | None = None, email: str | None = None, only: bool = False) -> _Persons:
    """Pessoas e negócios do espelho do Pipedrive. only=True: só os do telefone/e-mail de um lead."""
    by_phone, by_email, names = {}, {}, {}
    query = select(PipedrivePerson.id, PipedrivePerson.name, PipedrivePerson.phones, PipedrivePerson.emails)
    if only:
        query = query.where(PipedrivePerson.id.in_([p.id for p in _matching_persons(phone, email)] or [-1]))
    rows = db.session.execute(query)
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
               PipedriveDeal.lost_reason, PipedriveDeal.add_time, PipedriveDeal.pipeline_id, PipedriveDeal.stage_id)
        .where(PipedriveDeal.person_id.isnot(None), PipedriveDeal.status != "deleted",
               PipedriveDeal.person_id.in_(list(names) or [-1]) if only else true()))
    for row in rows:
        deals.setdefault(row.person_id, []).append(row)
    return _Persons(by_phone, by_email, deals, names)


def _import_pipedrive_persons(now: datetime, persons: _Persons, funnels: _Funnels) -> int:
    """Pessoas com negócio que conta (pré-vendas fora da entrada, ou closers) que ainda não são leads."""
    phones = {p for (p,) in db.session.execute(select(V2Lead.phone).where(V2Lead.phone.isnot(None)))}
    emails = {e.lower() for (e,) in db.session.execute(select(V2Lead.email).where(V2Lead.email.isnot(None)))}
    rows = []
    for pid in sorted(persons.deals):
        if not any(funnels.kind(d) in ("pre", "vendas") for d in persons.deals[pid]):
            continue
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


def _touches(lead=None) -> tuple[dict, dict]:
    """Atividades por telefone e, as sem telefone, por e-mail: (quantas, último dia). E-mail não conta.
    lead: só as do telefone/e-mail desse lead."""
    real = Activity.channel != NO_EMAIL
    phone_q = (select(Activity.phone, func.count(Activity.id), func.max(Activity.contact_date))
               .where(Activity.phone.isnot(None), real))
    email_q = (select(Activity.email, func.count(Activity.id), func.max(Activity.contact_date))
               .where(Activity.phone.is_(None), Activity.email.isnot(None), real))
    if lead is not None:
        phone_q = phone_q.where(Activity.phone == (lead.phone or ""))
        email_q = email_q.where(func.lower(Activity.email) == (lead.email or "").lower())
    by_phone = {p: (n, d) for p, n, d in db.session.execute(phone_q.group_by(Activity.phone))}
    by_email = {e.lower(): (n, d) for e, n, d in db.session.execute(email_q.group_by(Activity.email))}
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


def _latest(deals):
    return max(deals, key=lambda d: (d.add_time or datetime.min, d.id)) if deals else None


@dataclass
class _Target:
    """Onde o Pipedrive diz que o lead está."""
    key: str  # muda quando muda algo no Pipedrive (negócio, etapa, status) ou o lead recebe o primeiro contato
    sdr_stage: str
    sales_stage: str | None = None
    sdr_owner: int | None = None  # dono no Pipedrive (PipedriveUser.id)
    closer_owner: int | None = None
    lost_reason: str | None = None
    sales_lost_reason: str | None = None
    deal_id: int | None = None
    status: str | None = None  # PD_STATUS
    where: str | None = None  # "Pré-vendas · Conectados"
    text: str = ""


def _target(deals, count: int, funnels: _Funnels) -> _Target:
    kinds = {}
    for deal in deals:
        kinds.setdefault(funnels.kind(deal), []).append(deal)
    pre, closer = kinds.get("pre", []), kinds.get("vendas", [])
    pre_owner = next((d.owner_id for d in sorted(pre, key=lambda d: (d.add_time or datetime.min, d.id),
                                                 reverse=True) if d.owner_id), None)
    if closer:
        deal = _latest([d for d in closer if d.status == "open"] or closer)
        where = funnels.where(deal)
        target = _Target(key=f"v{deal.id}:{deal.stage_id}:{deal.status}", sdr_stage="reuniao", deal_id=deal.id,
                         closer_owner=deal.owner_id, sdr_owner=pre_owner, where=where)
        if deal.status == "won":
            target.sales_stage, target.status, target.text = "ganho", "ganho", f"Ganho no Pipedrive ({where})"
        elif deal.status == "lost":
            target.sales_stage, target.status = "perda", "perdido"
            target.sales_lost_reason = ((deal.lost_reason or "").strip() or "Perda no Pipedrive")[:80]
            target.text = f"Perdido no Pipedrive ({where}) · Motivo: {target.sales_lost_reason}"
        else:
            target.sales_stage = sales_stage_for(funnels.stages.get(deal.stage_id, (None, ""))[1] or "")
            target.status, target.text = "reuniao", f"No Pipedrive: {where}"
        return target
    if pre:
        open_deals = [d for d in pre if d.status == "open"]
        won = [d for d in pre if d.status == "won"]
        deal = _latest(open_deals) or _latest(won) or _latest(pre)
        where = funnels.where(deal)
        target = _Target(key=f"p{deal.id}:{deal.stage_id}:{deal.status}", sdr_stage="tentativa", deal_id=deal.id,
                         sdr_owner=deal.owner_id or pre_owner, where=where)
        if deal.status == "open":
            target.sdr_stage = sdr_stage_for(funnels.stages.get(deal.stage_id, (None, ""))[1] or "")
            target.status, target.text = "aberto", f"No Pipedrive: {where}"
        elif deal.status == "won":
            target.sdr_stage, target.status, target.text = "reuniao", "reuniao", f"Reunião no Pipedrive ({where})"
        else:
            target.sdr_stage, target.status = "perdido", "perdido"
            target.lost_reason = ((deal.lost_reason or "").strip() or "Perdido no Pipedrive")[:80]
            target.text = f"Perdido no Pipedrive ({where}) · Motivo: {target.lost_reason}"
        return target
    entry = kinds.get("entrada", [])
    status = "entrada" if entry else None
    where = funnels.where(_latest(entry)) if entry else None
    if count:
        return _Target(key="contato", sdr_stage="tentativa", status=status, where=where,
                       text=f"Já teve contato ({count} {'atividade' if count == 1 else 'atividades'})")
    return _Target(key="", sdr_stage="novo", status=status, where=where, text="Sem contato nem negócio que conte")


def _human_leads() -> set[int]:
    """Leads em que alguém mexeu pelo CRM (direcionou, moveu, agendou) ou que foram cadastrados à mão."""
    touched = set(db.session.execute(select(V2LeadEvent.lead_id).where(
        V2LeadEvent.user_id.isnot(None), V2LeadEvent.kind.in_(HUMAN_KINDS)).distinct()).scalars())
    touched |= set(db.session.execute(select(V2Lead.id).where(V2Lead.created_by.isnot(None))).scalars())
    return touched


def _refresh(now: datetime, persons: _Persons, funnels: _Funnels, result: Result, initial: bool = False,
             only: V2Lead | None = None) -> None:
    """initial: a carga única dos funis (todos os leads). Fora dela, só os leads que nunca foram colocados
    (pd_mark vazio: acabaram de entrar) recebem a etapa do Pipedrive; os outros, só as informações.
    only: atualiza só esse lead (botão "Sincronizar agora" da ficha)."""
    by_phone, by_email = _touches(only)
    users = owner_logins()
    with_meeting = set(db.session.execute(select(V2Meeting.lead_id).distinct()).scalars())
    human = _human_leads()

    updates, events = [], []
    leads = db.session.execute(select(
        V2Lead.id, V2Lead.phone, V2Lead.email, V2Lead.sdr_stage, V2Lead.sdr_id, V2Lead.closer_id,
        V2Lead.sales_stage, V2Lead.touch_count, V2Lead.last_contact_on, V2Lead.pd_deal_id, V2Lead.pd_status,
        V2Lead.pd_mark, V2Lead.pd_stage, V2Lead.lost_reason, V2Lead.sales_lost_reason)
        .where(V2Lead.id == only.id if only is not None else true())).all()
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
        target = _target([d for pid in pids for d in persons.deals.get(pid, ())], count, funnels)

        change = {}
        for attr, value in (("touch_count", count), ("pd_deal_id", target.deal_id), ("pd_status", target.status),
                            ("pd_stage", (target.where or None) and target.where[:160])):
            if value != getattr(lead, attr):
                change[attr] = value
        if last != _as_date(lead.last_contact_on):
            change["last_contact_on"] = last

        mirror = lead.id not in human  # ninguém mexeu pelo CRM: vai para onde o Pipedrive diz
        place = initial or lead.pd_mark is None  # carga única, ou lead que acabou de entrar
        apply = place and (mirror or (target.deal_id and lead.id not in with_meeting))
        if place:
            change["pd_mark"] = (target.key or "-")[:40]  # colocado: daqui em diante a etapa é do CRM
        if apply:
            stage = target.sdr_stage
            if not mirror and target.deal_id is None and stage == "novo":
                stage = lead.sdr_stage  # o time já mexeu: sem negócio, o Pipedrive não devolve para Lead novo
            if stage != lead.sdr_stage:
                change.update(sdr_stage=stage, sdr_stage_at=now)
                events.append({"lead_id": lead.id, "at": now, "kind": "etapa", "funnel": "sdr",
                               "from_stage": lead.sdr_stage, "to_stage": stage, "text": f"Automático: {target.text}"})
                result.moved += 1
            if stage == "perdido" and target.lost_reason and target.lost_reason != lead.lost_reason:
                change["lost_reason"] = target.lost_reason
            if target.sales_stage or mirror:
                if target.sales_stage != lead.sales_stage:
                    change.update(sales_stage=target.sales_stage, sales_stage_at=now if target.sales_stage else None)
                    events.append({"lead_id": lead.id, "at": now, "kind": "etapa", "funnel": "vendas",
                                   "from_stage": lead.sales_stage, "to_stage": target.sales_stage,
                                   "text": f"Automático: {target.text}" if target.sales_stage
                                   else "Automático: saiu do funil de vendas (sem negócio com os closers)"})
                    result.sales_moved += 1
                if target.sales_lost_reason and target.sales_lost_reason != lead.sales_lost_reason:
                    change["sales_lost_reason"] = target.sales_lost_reason
            for attr, owner, label in (("sdr_id", target.sdr_owner, "SDR"), ("closer_id", target.closer_owner, "Closer")):
                new_id = users.get(owner)
                if attr == "sdr_id" and stage == "novo":
                    new_id = None if mirror else lead.sdr_id  # Lead novo só cai para quem o time direcionar
                if new_id is None and not mirror:
                    continue  # o time já mexeu: sem dono no Pipedrive, fica quem está
                if new_id != getattr(lead, attr):
                    change[attr] = new_id
                    events.append({"lead_id": lead.id, "at": now, "kind": "responsavel",
                                   "text": f"Automático: {label} pelo dono do negócio no Pipedrive" if new_id
                                   else f"Automático: sem {label} (nada no Pipedrive que conte)"})
                    result.sdr_filled += 1

        if change.get("pd_mark") == lead.pd_mark:
            del change["pd_mark"]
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


# ------------------------------------------------------------------ conferência da carga

def load_report() -> dict:
    """Para o time conferir a carga: quais funis contam e, por dono no Pipedrive, quantos negócios e o login do
    sistema ligado a ele (sem login, os leads dele ficam sem SDR/closer)."""
    from ..models import PipedriveUser

    funnels = _funnels()
    counted = funnels.presales | ({funnels.closer} if funnels.closer else set())
    logins = owner_logins()
    names = {u.id: u.display_name for u in User.query}
    rows = []
    for owner, pipeline, total, entry in db.session.execute(
            select(PipedriveDeal.owner_id, PipedriveDeal.pipeline_id, func.count(PipedriveDeal.id),
                   func.sum(case((PipedriveDeal.stage_id.in_(funnels.entry or {0}), 1), else_=0)))
            .where(PipedriveDeal.pipeline_id.in_(counted or {0}), PipedriveDeal.status == "open")
            .group_by(PipedriveDeal.owner_id, PipedriveDeal.pipeline_id)):
        pd_user = db.session.get(PipedriveUser, owner) if owner else None
        uid = logins.get(owner)
        rows.append({"owner": pd_user.name if pd_user else "Sem dono", "pipeline": funnels.pipelines.get(pipeline, "?"),
                     "kind": "Closers" if pipeline == funnels.closer else "Pré-vendas", "open": total,
                     "entry": entry or 0, "login": names.get(uid)})
    rows.sort(key=lambda r: (r["kind"] != "Pré-vendas", r["owner"], r["pipeline"]))
    leads = dict(db.session.execute(select(V2Lead.sdr_id, func.count(V2Lead.id)).group_by(V2Lead.sdr_id)).all())
    return {"pipelines": [funnels.pipelines.get(p, str(p)) for p in sorted(funnels.presales)],
            "closer": funnels.pipelines.get(funnels.closer), "rows": rows,
            "leads_by_sdr": [(names.get(uid, "Sem SDR"), n) for uid, n in sorted(
                leads.items(), key=lambda kv: (kv[0] is None, names.get(kv[0], "")))]}


# ------------------------------------------------------------------ um lead, agora

@dataclass
class LeadSync:
    api: bool = False  # buscou direto na API (há chave configurada)
    persons: int = 0
    deals: int = 0
    activities: int = 0
    changed: list = None
    error: str | None = None

    def text(self) -> str:
        if self.error:
            head = "Não deu para falar com o Pipedrive agora; o lead foi atualizado com o que já tinha chegado"
        elif not self.api:
            head = "Lead atualizado com o que já chegou do Pipedrive (sem a chave da API para buscar direto)"
        elif not self.persons:
            head = "Nenhuma pessoa com esse telefone ou e-mail no Pipedrive"
        else:
            head = (f"Sincronizado com o Pipedrive: {self.persons} {'pessoa' if self.persons == 1 else 'pessoas'}, "
                    f"{self.deals} {'negócio' if self.deals == 1 else 'negócios'} e {self.activities} "
                    f"{'atividade' if self.activities == 1 else 'atividades'}")
        return head + (f" ({', '.join(self.changed)} mudou)" if self.changed else "") + "."


def _search_persons(term: str, field: str) -> list[int]:
    from .. import pipedrive as pd

    body = pd._api_get("/persons/search", {"term": term, "fields": field, "limit": 10}, timeout=10)
    return [item["item"]["id"] for item in ((body.get("data") or {}).get("items") or [])
            if (item.get("item") or {}).get("id")]


def _fetch_lead(lead: V2Lead, out: LeadSync) -> None:
    """Busca na API do Pipedrive a pessoa do lead, os negócios e as atividades dela e grava no espelho (como o
    webhook faria). Pessoa achada pela busca só conta se o telefone/e-mail bater de verdade."""
    from .. import pipedrive as pd

    pids = [p.id for p in _matching_persons(lead.phone, lead.email)]
    if not pids:
        candidates = []
        if lead.phone:
            candidates += _search_persons(lead.phone, "phone") or _search_persons(lead.phone[-8:], "phone")
        if lead.email:
            candidates += _search_persons(lead.email, "email")
        pids = list(dict.fromkeys(candidates))
    pd.ensure_defaults()
    rules = pd._rules()
    for pid in pids[:5]:
        body = pd._api_get(f"/persons/{int(pid)}", timeout=10)
        person = pd.upsert_person(body.get("data") or {}) if body.get("data") else None
        if person is None or not ((lead.phone and lead.phone in person.phone_list) or
                                  (lead.email and lead.email.lower() in [e.lower() for e in person.email_list])):
            continue  # a busca do Pipedrive é aproximada: só fica quem bate
        out.persons += 1
        deals = pd._api_get(f"/persons/{int(pid)}/deals", {"status": "all_not_deleted", "limit": 100}, timeout=10)
        for data in deals.get("data") or []:
            if pd.upsert_deal(data):
                out.deals += 1
        acts = pd._api_get(f"/persons/{int(pid)}/activities", {"limit": 300}, timeout=10)
        for data in acts.get("data") or []:
            if pd.upsert_activity(data, rules):
                out.activities += 1
        db.session.flush()


SHOWN = {"touch_count": "contatos", "last_contact_on": "último contato", "pd_status": "situação no Pipedrive",
         "pd_stage": "etapa no Pipedrive", "pd_deal_id": "negócio"}


def sync_lead(lead_id: int, user_id: int | None = None) -> LeadSync:
    """Botão "Sincronizar agora" da ficha: traz do Pipedrive o que há desse lead e atualiza as informações dele.
    A etapa do lead no CRM não muda (é do CRM desde a carga única)."""
    from .. import pipedrive as pd

    out = LeadSync(changed=[])
    lead = db.session.get(V2Lead, lead_id)
    if pd.api_token():
        out.api = True
        try:
            _fetch_lead(lead, out)
            db.session.commit()
        except pd.PipedriveAPIError as exc:
            db.session.rollback()
            out.error = str(exc)
            lead = db.session.get(V2Lead, lead_id)
    before = {k: getattr(lead, k) for k in SHOWN}
    now = now_br()
    _refresh(now, _person_index(lead.phone, lead.email, only=True), _funnels(), Result(), only=lead)
    db.session.execute(update(V2Lead).where(V2Lead.id == lead.id).values(pd_synced_at=now))
    db.session.expire(lead)
    out.changed = [label for k, label in SHOWN.items() if getattr(lead, k) != before[k]]
    db.session.add(V2LeadEvent(lead_id=lead.id, at=now, kind="pipedrive", user_id=user_id, text=out.text()))
    db.session.commit()
    return out


# ------------------------------------------------------------------ indicador

def ago_text(at: datetime | None, now: datetime | None = None) -> str:
    if at is None:
        return "nunca"
    seconds = max(((now or now_br()) - at).total_seconds(), 0)
    if seconds < 60:
        return "agora"
    if seconds < 3600:
        return f"há {int(seconds // 60)} min"
    if seconds < 86400:
        return f"há {int(seconds // 3600)} h"
    days = int(seconds // 86400)
    return f"há {days} {'dia' if days == 1 else 'dias'}"


def status() -> dict:
    """Situação da sincronia, para o indicador das telas: quando o CRM leu o espelho do Pipedrive pela última vez e
    quando chegou o último dado do Pipedrive (webhook ou conferência diária). level: ok, atrasado ou nunca."""
    from ..pipedrive import to_brasilia

    now = now_br()
    crm_at = last_run_at()
    arrived = [db.session.query(func.max(PipedriveEvent.received_at)).scalar()]
    try:
        arrived.append(datetime.fromisoformat(AppSetting.get("pipedrive.ultima_conferencia") or ""))
    except ValueError:
        pass
    arrived = [to_brasilia(a) for a in arrived if a]
    pd_at = max(arrived) if arrived else None
    level = "nunca" if crm_at is None else ("ok" if now - crm_at <= timedelta(minutes=30) else "atrasado")
    return {"level": level, "crm_at": crm_at, "pd_at": pd_at, "crm_ago": ago_text(crm_at, now),
            "pd_ago": ago_text(pd_at, now)}


def describe(result: Result | dict | None) -> str:
    """Resumo para a pessoa ("12 leads novos, 30 mudaram de etapa")."""
    if result is None:
        return ""
    data = asdict(result) if isinstance(result, Result) else result
    created = data.get("from_bases", 0) + data.get("from_pipedrive", 0)
    moved = data.get("moved", 0) + data.get("sales_moved", 0) + data.get("to_tentativa", 0) + \
        data.get("to_reuniao", 0) + data.get("to_perdido", 0)
    parts = []
    if created:
        parts.append(f"{created} {'lead novo' if created == 1 else 'leads novos'}")
    if moved:
        parts.append(f"{moved} {'mudou' if moved == 1 else 'mudaram'} de etapa")
    if data.get("updated", 0) and not parts:
        parts.append(f"{data['updated']} {'lead atualizado' if data['updated'] == 1 else 'leads atualizados'}")
    return ", ".join(parts) or "nada mudou"


"""Histórico da negociação no Pipedrive levado para o card do BestPipe (2.0.0-alfa.202).

Junta o que já está copiado aqui (negócios, mudanças de etapa e atividades concluídas) com as anotações, que só existem no
Pipedrive e são lidas na hora pela API. Só lê o Pipedrive; grava apenas no registro do lead (v2_lead_event), com a data
original. Os tipos pd_* não entram em métrica nenhuma nem contam como trabalho feito no BestPipe.
"""

import html
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import or_

from .. import pipedrive as pd
from ..models import (
    CALL_RESULTS,
    CHANNELS,
    DealStageChange,
    PipedriveActivity,
    PipedriveActivityType,
    PipedriveDeal,
    PipedrivePerson,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    User,
    db,
)
from .models import V2Lead, V2LeadEvent

log = logging.getLogger(__name__)

ACTIVITY, DEAL, NOTE = "pd_ativ", "pd_neg", "pd_nota"
KINDS = (ACTIVITY, DEAL, NOTE)
SEEN = "pd_historico"  # V2Lead.data: o que já foi trazido, para trazer de novo sem repetir
MAX_TEXT = 5000
MAX_FULL_NOTES = 15  # notas de atividade relidas inteiras (a cópia guarda só o começo)
BUDGET = 20  # segundos falando com o Pipedrive


@dataclass
class Item:
    key: str
    at: datetime  # horário de Brasília
    kind: str
    text: str
    user_id: int | None = None  # pessoa do BestPipe, quando é a mesma


@dataclass
class Found:
    items: list = field(default_factory=list)
    warning: str = ""  # por que as anotações não vieram

    def count(self, kind: str) -> int:
        return sum(1 for i in self.items if i.kind == kind)


def plain(text) -> str:
    """Nota do Pipedrive (HTML) em texto, com as quebras de linha."""
    if not isinstance(text, str):
        return ""
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d)>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in text.splitlines())).strip()


def person_ids(phone: str | None, email: str | None = None) -> list[int]:
    """Cadastros do Pipedrive com esse telefone (com ou sem o 9) ou e-mail."""
    from .crm import _same_phones

    numbers = {p for p in _same_phones(phone) if p}
    mail = (email or "").strip().lower()
    wanted = [PipedrivePerson.phones.contains(n, autoescape=True) for n in numbers]
    if mail:
        wanted.append(PipedrivePerson.emails.icontains(mail, autoescape=True))
    if not wanted:
        return []
    return [p.id for p in PipedrivePerson.query.filter(or_(*wanted)).order_by(PipedrivePerson.id)
            if numbers & set(p.phone_list) or (mail and mail in {e.lower() for e in p.email_list})]


def _deals(people: list[int]) -> list[PipedriveDeal]:
    return (PipedriveDeal.query.filter(PipedriveDeal.person_id.in_(people),
                                       or_(PipedriveDeal.status.is_(None), PipedriveDeal.status != "deleted"))
            .order_by(PipedriveDeal.id).all()) if people else []


def _users() -> tuple[dict, dict]:
    """(nome no Pipedrive, pessoa do BestPipe) de cada usuário do Pipedrive."""
    names, mails = {}, {}
    for u in PipedriveUser.query:
        names[u.id] = u.name or f"Usuário {u.id}"
        if u.email:
            mails[u.email.lower()] = u.id
    ours = {}
    for user in User.query.order_by(User.id):
        pid = user.pd_user_id or mails.get((user.email or "").lower())
        if pid:
            ours.setdefault(pid, user.id)
    return names, ours


def owner_of(phone: str | None, email: str | None = None, person_id: int | None = None) -> int | None:
    """Pessoa do BestPipe que cuida do negócio de lá (o aberto mais novo ou, sem nenhum, o contrato ganho)."""
    people = _with(person_ids(phone, email), person_id)
    opened = [d for d in _deals(people) if d.status not in ("won", "lost")]
    deal = opened[-1] if opened else won_deal(people)
    return _users()[1].get(deal.owner_id) if deal else None


def _with(people: list[int], person_id: int | None) -> list[int]:
    return people if person_id is None or person_id in people else [*people, person_id]


def won_deal(people: list[int]) -> PipedriveDeal | None:
    """Contrato ganho mais novo. O ganho no funil de pré-vendas é só a reunião agendada: não conta."""
    meeting = pd.milestone_stage("reuniao")
    won = [d for d in _deals(people) if d.status == "won" and not (meeting and d.pipeline_id == meeting.pipeline_id)]
    return max(won, key=lambda d: d.won_time or datetime.min, default=None)


def stage_names() -> dict[int, str]:
    pipes = dict(db.session.query(PipedrivePipeline.id, PipedrivePipeline.name))
    return {i: f"{pipes[p]} · {name}" if pipes.get(p) else (name or "") for i, p, name in
            db.session.query(PipedriveStage.id, PipedriveStage.pipeline_id, PipedriveStage.name)}


def collect(phone: str | None, email: str | None = None, remote: bool = True, person_id: int | None = None) -> Found:
    """Tudo o que há no Pipedrive desse contato, do mais antigo ao mais novo. remote=False: só o que já está copiado."""
    people, found = _with(person_ids(phone, email), person_id), Found()
    if not people:
        return found
    deals = _deals(people)
    names, ours = _users()
    stages = stage_names()
    ids = [d.id for d in deals]
    deadline = time.monotonic() + BUDGET

    def add(key, at, kind, parts, owner=None, note=""):
        if at is None:
            return
        text = " · ".join(p for p in parts if p)
        if owner in names and owner not in ours:
            text += f" · com {names[owner]}"
        text = f"{text}\n{note}" if note and text else text or note
        found.items.append(Item(key, pd.to_brasilia(at), kind, text[:MAX_TEXT], ours.get(owner)))

    for d in deals:
        title = f"Negócio no Pipedrive: {d.title or d.id}"
        add(f"d{d.id}", d.add_time, DEAL, [title, "criado"], d.owner_id)
        if d.status == "won":
            add(f"g{d.id}", d.won_time or d.update_time, DEAL, [title, "ganho"], d.owner_id)
        elif d.status == "lost":
            add(f"p{d.id}", d.lost_time or d.update_time, DEAL,
                [title, "perdido", f"motivo: {d.lost_reason}" if d.lost_reason else ""], d.owner_id)
    for c in DealStageChange.query.filter(DealStageChange.deal_id.in_(ids or [0])):
        before, after = stages.get(c.from_stage_id), stages.get(c.to_stage_id) or "etapa excluída"
        add(f"e{c.id}", c.changed_at, DEAL,
            [f"Etapa no Pipedrive: {before} → {after}" if before else f"Etapa no Pipedrive: {after}"], c.moved_by or c.owner_id)

    activities = (PipedriveActivity.query
                  .filter(or_(PipedriveActivity.person_id.in_(people), PipedriveActivity.deal_id.in_(ids or [0])),
                          PipedriveActivity.done.is_(True)).order_by(PipedriveActivity.id.desc()).all())
    there = _activities(people, deadline) if remote else {}
    long_ones = [a.id for a in activities if len(a.note_excerpt or "") >= 250 and a.id not in there][:MAX_FULL_NOTES]
    full = _full_notes(long_ones, deadline) if remote and long_ones else {}
    for a in activities:
        what = CHANNELS.get(pd.base_channel(a), "Atividade")
        if a.channel == "ligacao" and a.result in ("atendida", "nao_atendida"):
            what += f" {CALL_RESULTS[a.result].lower()}"
        length = f"{a.duration_seconds // 60}min{a.duration_seconds % 60:02d}" if a.duration_seconds else ""
        add(f"a{a.id}", a.occurred_at or a.add_time, ACTIVITY, [f"{what} no Pipedrive", a.subject, length], a.owner_id,
            plain(there.get(a.id, {}).get("note")) or full.get(a.id) or plain(a.note_excerpt))
    # atividades antigas, de antes da cópia: entram só no card, sem gravar no espelho (não mudam os números do 1.x)
    copied, types = {a.id for a in activities}, dict(db.session.query(PipedriveActivityType.key, PipedriveActivityType.channel))
    for key, data in there.items():
        if key not in copied:
            what = CHANNELS.get(types.get(data.get("type")), "Atividade")
            add(f"a{key}", pd._occurred_at(data), ACTIVITY, [f"{what} no Pipedrive", pd._scalar(data.get("subject"))],
                pd._int(data.get("user_id")), plain(data.get("note")))

    if remote:
        try:
            for note in _notes(people, ids, deadline):
                owner = pd._int(note.get("user_id"))
                who = pd._scalar((note.get("user") or {}).get("name")) if isinstance(note.get("user"), dict) else None
                names.setdefault(owner, who or "autor não informado")
                add(f"n{note['id']}", pd.parse_datetime(note.get("add_time")), NOTE, ["Anotação do Pipedrive"], owner,
                    plain(note.get("content")))
        except pd.PipedriveAPIError:
            found.warning = "O Pipedrive não respondeu e as anotações de lá não vieram todas. Abra a ficha e tente de novo."
    found.items.sort(key=lambda i: i.at)
    return found


def fetch_activities(people: list[int], deadline: float) -> dict[int, dict]:
    """Atividades concluídas da pessoa, direto do Pipedrive."""
    out = {}
    for person in people:
        start = 0
        while start is not None and time.monotonic() < deadline:
            body = pd._api_get(f"/persons/{person}/activities", {"done": 1, "start": start, "limit": 100}, timeout=8)
            out.update({a["id"]: a for a in body.get("data") or [] if a.get("id") and a.get("done")})
            page = (body.get("additional_data") or {}).get("pagination") or {}
            start = (page.get("next_start") or start + 100) if page.get("more_items_in_collection") else None
    return out


def _activities(people: list[int], deadline: float) -> dict[int, dict]:
    """O mesmo, sem parar o histórico: se o Pipedrive não responder, vale o que já está copiado."""
    try:
        return fetch_activities(people, deadline)
    except pd.PipedriveAPIError as exc:
        log.warning("histórico do Pipedrive: atividades só da cópia (%s)", exc)
        return {}


def _full_notes(ids: list[int], deadline: float) -> dict[int, str]:
    out = {}
    for activity_id in ids:
        if time.monotonic() > deadline:
            break
        try:
            out[activity_id] = plain((pd._api_get(f"/activities/{activity_id}", timeout=5).get("data") or {}).get("note"))
        except pd.PipedriveAPIError:
            break  # fica o começo da nota, que já está copiado
    return out


def _notes(people: list[int], deals: list[int], deadline: float) -> list[dict]:
    """Anotações da pessoa e dos negócios dela (as mesmas podem vir nas duas buscas)."""
    notes = {}
    for key, value in [("person_id", i) for i in people] + [("deal_id", i) for i in deals]:
        start = 0
        while start is not None:
            if time.monotonic() > deadline:
                raise pd.PipedriveAPIError("tempo esgotado")
            body = pd._api_get("/notes", {key: value, "start": start, "limit": 100}, timeout=8)
            for note in body.get("data") or []:
                if note.get("id") and note.get("active_flag", True):
                    notes[note["id"]] = note
            page = (body.get("additional_data") or {}).get("pagination") or {}
            start = (page.get("next_start") or start + 100) if page.get("more_items_in_collection") else None
    return list(notes.values())


def save(lead: V2Lead, found: Found) -> int:
    """Grava no registro do lead o que ainda não tinha vindo. Devolve quantos. Não faz commit."""
    data = lead.fields()
    seen = set(data.get(SEEN) or [])
    new = [i for i in found.items if i.key not in seen]
    db.session.add_all([V2LeadEvent(lead_id=lead.id, at=i.at, user_id=i.user_id, kind=i.kind, text=i.text) for i in new])
    if new:
        lead.set_fields({**data, SEEN: sorted(seen | {i.key for i in new})})
    return len(new)


def said(count: int, found: Found) -> str:
    if count:
        text = f"{count} registro{'s' if count > 1 else ''} do Pipedrive em Registros."
    else:
        text = "Nada novo no Pipedrive para trazer."
    return f"{text} {found.warning}".strip()

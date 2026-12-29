"""Quem está sendo trabalhado no Pipedrive (2.0.0-alfa.175), para o BestPipe não abordar a mesma pessoa. Só leitura.

- Trabalhado: tem atividade concluída lá (ligação, WhatsApp, reunião, tarefa; e-mail não) ou negócio ganho ou perdido.
- Negócio aberto: está no funil de alguém lá, mesmo sem nenhuma atividade ainda.
Vale para todos os telefones e e-mails da pessoa. Quem não tem nada disso (só cadastrado lá) não aparece aqui.
"""

from dataclasses import dataclass, replace
from datetime import date

from sqlalchemy import func, or_

from ..models import (
    Contact,
    PipedriveActivity,
    PipedriveDeal,
    PipedriveEvent,
    PipedrivePerson,
    PipedriveStage,
    PipedriveUser,
    db,
    request_cache,
)
from ..pipedrive import to_brasilia
from .models import V2Lead

LIST_LIMIT = 200


@dataclass(frozen=True)
class Mark:
    person_id: int
    name: str
    worked: bool = False
    open_deal: bool = False
    last: date | None = None  # última atividade concluída
    stage: str = ""  # etapa do negócio aberto
    owner: str = ""  # dono do negócio aberto

    @property
    def text(self) -> str:
        parts = []
        if self.open_deal:
            parts.append("negócio aberto" + (f" em {self.stage}" if self.stage else "")
                         + (f", com {self.owner}" if self.owner else ""))
        if self.last:
            parts.append(f"último contato em {self.last:%d/%m/%Y}")
        elif self.worked:
            parts.append("já trabalhado")
        return " · ".join(parts)


@dataclass
class Index:
    people: list  # [(Mark, telefones, e-mails)]
    phones: dict
    emails: dict

    def find(self, phone: str | None, email: str | None = None) -> Mark | None:
        from .crm import _same_phones

        for number in _same_phones(phone) if phone else ():
            if number in self.phones:
                return self.phones[number]
        return self.emails.get(email.lower()) if email else None


def _merge(a: Mark | None, b: Mark) -> Mark:
    """Dois cadastros com o mesmo telefone lá: vale o que tem negócio aberto, com o último contato dos dois."""
    if a is None:
        return b
    main = b if b.open_deal and not a.open_deal else a
    return replace(main, worked=a.worked or b.worked, last=max(filter(None, (a.last, b.last)), default=None))


def index() -> Index:
    cache = request_cache("no_pipe")
    if "index" not in cache:
        cache["index"] = _index()
    return cache["index"]


def _index() -> Index:
    last = {pid: to_brasilia(at).date() if at else None for pid, at in
            db.session.query(PipedriveActivity.person_id, func.max(PipedriveActivity.occurred_at))
            .filter(PipedriveActivity.person_id.isnot(None), PipedriveActivity.done.is_(True),
                    or_(PipedriveActivity.channel.is_(None), PipedriveActivity.channel != "email"))
            .group_by(PipedriveActivity.person_id)}
    stages = dict(db.session.query(PipedriveStage.id, PipedriveStage.name))
    owners = dict(db.session.query(PipedriveUser.id, PipedriveUser.name))
    closed, opened = set(), {}
    for pid, status, stage, owner in (
            db.session.query(PipedriveDeal.person_id, PipedriveDeal.status, PipedriveDeal.stage_id, PipedriveDeal.owner_id)
            .filter(PipedriveDeal.person_id.isnot(None)).order_by(PipedriveDeal.id)):
        if status in ("won", "lost"):
            closed.add(pid)
        elif status != "deleted":
            opened[pid] = (stages.get(stage) or "", owners.get(owner) or "")
    result = Index([], {}, {})
    wanted = set(last) | closed | set(opened)
    for pid, name, phones, emails in db.session.query(PipedrivePerson.id, PipedrivePerson.name, PipedrivePerson.phones,
                                                      PipedrivePerson.emails):
        if pid not in wanted:
            continue
        stage, owner = opened.get(pid, ("", ""))
        mark = Mark(pid, name or f"Pessoa {pid}", pid in last or pid in closed, pid in opened, last.get(pid), stage, owner)
        numbers, mails = [p for p in (phones or "").split(",") if p], [e for e in (emails or "").split(",") if e]
        result.people.append((mark, numbers, mails))
        for number in numbers:
            result.phones[number] = _merge(result.phones.get(number), mark)
        for mail in mails:
            result.emails[mail.lower()] = _merge(result.emails.get(mail.lower()), mark)
    return result


def of_lead(lead: V2Lead) -> Mark | None:
    return index().find(lead.phone, lead.email)


# ------------------------------------------------------------------ conferência

@dataclass
class Check:
    people: int  # trabalhadas ou com negócio aberto lá
    open_deals: int
    in_bases: int
    both: list  # [(card aberto daqui, Mark)] com negócio aberto lá: risco de duas pessoas abordarem
    worked_cards: int  # cards abertos daqui já trabalhados lá, sem negócio aberto
    no_contact: list  # sem telefone nem e-mail lá: não dá para reconhecer
    unknown: int  # aparecem em atividade ou negócio, mas o cadastro ainda não foi copiado
    errors: int  # mensagens do Pipedrive que não puderam ser aplicadas


def check() -> Check:
    from ..pipedrive import missing_people

    found = index()
    phones = {p for (p,) in db.session.query(Contact.phone).distinct()}
    leads = V2Lead.query.filter(or_(V2Lead.sales_stage.is_(None) & (V2Lead.sdr_stage != "perdido"),
                                    V2Lead.sales_stage.notin_(("ganho", "perda")))).order_by(V2Lead.id.desc())
    marked = [(lead, mark) for lead in leads for mark in [found.find(lead.phone, lead.email)] if mark]
    return Check(
        people=len(found.people), open_deals=sum(1 for m, _p, _e in found.people if m.open_deal),
        in_bases=sum(1 for _m, numbers, _e in found.people if phones.intersection(numbers)),
        both=[(lead, m) for lead, m in marked if m.open_deal], worked_cards=sum(1 for _l, m in marked if not m.open_deal),
        no_contact=[m for m, numbers, mails in found.people if not numbers and not mails],
        unknown=missing_people().count(), errors=PipedriveEvent.query.filter(PipedriveEvent.processed.is_(False)).count())

"""Agenda dos closers (2.0.0-alfa.189): quem está livre num horário e a semana em formato de calendário, para marcar a
reunião. Ocupam a agenda as reuniões marcadas e as atividades de videoconferência em aberto, e só vale o horário de
operação de cada um."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from flask_login import current_user

from ..models import User, db
from . import atividades, crm
from .models import V2Activity, V2Lead, V2Meeting

MEETING = timedelta(hours=1)  # quanto tempo cada reunião ocupa: o sistema só guarda o início


@dataclass
class Busy:
    closer_id: int
    start: datetime
    label: str  # nome do lead, quando quem olha pode ver o lead

    @property
    def end(self) -> datetime:
        return self.start + MEETING


def _busy(closer_ids, start: datetime, end: datetime, skip: int | None = None) -> list[Busy]:
    """O que ocupa a agenda dessas pessoas entre start e end. skip: a reunião que está sendo remarcada."""
    first = start - MEETING  # a que começou antes e ainda não terminou
    meetings = db.session.query(V2Meeting.closer_id, V2Meeting.starts_at, V2Lead).join(
        V2Lead, V2Lead.id == V2Meeting.lead_id).filter(
        V2Meeting.closer_id.in_(closer_ids), V2Meeting.status == "agendada", V2Meeting.starts_at > first,
        V2Meeting.starts_at < end)
    if skip:
        meetings = meetings.filter(V2Meeting.id != skip)
    # a atividade da própria reunião (kind meeting) já entrou pela reunião
    videos = db.session.query(V2Activity.owner_id, V2Activity.due_at, V2Lead).join(
        V2Lead, V2Lead.id == V2Activity.lead_id).filter(
        V2Activity.owner_id.in_(closer_ids), V2Activity.type == "video", V2Activity.meeting_id.is_(None),
        V2Activity.done.is_(False), V2Activity.cancelled.is_(False), V2Activity.due_at > first, V2Activity.due_at < end)
    seen = crm.can_see if current_user.is_authenticated else (lambda _lead: False)
    rows = [Busy(owner, at, lead.name if seen(lead) else "Reunião") for owner, at, lead in [*meetings, *videos]]
    return sorted(rows, key=lambda b: (b.start, b.closer_id))


def _works(op: dict, when: datetime) -> bool:
    return when.weekday() in op["days"] and op["start"] <= when.strftime("%H:%M") < op["end"]


def split(when: datetime, skip: int | None = None) -> tuple[list[User], list[User], list[User]]:
    """Closers livres nesse horário, os que têm reunião e os que estão fora do horário de operação."""
    closers = crm.closers_only()
    taken = {b.closer_id for b in _busy([u.id for u in closers], when, when + MEETING, skip)}
    free, busy, off = [], [], []
    for user in closers:
        (busy if user.id in taken else free if _works(atividades.op_of(user.id), when) else off).append(user)
    return free, busy, off


def refuse(closer: User, when: datetime, skip: int | None = None) -> None:
    """Recusa a reunião com quem não está livre. A linha do closer fica travada até gravar: com dois agendamentos
    juntos no mesmo horário, o segundo já vê o primeiro."""
    db.session.query(User.id).filter_by(id=closer.id).with_for_update().first()
    free, busy, _off = split(when, skip)
    if closer.id in {u.id for u in free}:
        return
    why = "já tem reunião nesse horário" if closer.id in {u.id for u in busy} else "está fora do horário de operação"
    raise crm.Refused(f"{closer.display_name} {why} ({when:%d/%m/%Y às %H:%M}). Escolha outro horário ou outro closer.")


def week(day: date, skip: int | None = None) -> dict:
    """A semana do dia pedido: uma coluna por dia e uma linha por hora, com quem está ocupado e quem está livre."""
    closers, now = crm.closers_only(), crm.now_br()
    monday = day - timedelta(days=day.weekday())
    begin = datetime.combine(monday, time())
    busy = _busy([u.id for u in closers], begin, begin + timedelta(days=7), skip) if closers else []
    ops = {u.id: atividades.op_of(u.id) for u in closers}
    weekdays = {d for op in ops.values() for d in op["days"]} | {b.start.weekday() for b in busy} or set(range(5))
    first = min([int(op["start"][:2]) for op in ops.values()] + [b.start.hour for b in busy], default=9)
    last = max([(int(op["end"][:2]) if op["end"][3:] != "00" else int(op["end"][:2]) - 1) for op in ops.values()]
               + [b.start.hour for b in busy], default=17)
    days = [monday + timedelta(days=d) for d in sorted(weekdays)]
    rows = []
    for hour in range(first, last + 1):
        cells = []
        for d in days:
            at = datetime.combine(d, time(hour))
            here = [b for b in busy if b.start < at + MEETING and b.end > at]
            taken = {b.closer_id for b in here}
            free = [u for u in closers if at > now and u.id not in taken and _works(ops[u.id], at)]
            cells.append({"at": at, "busy": here, "free": free, "past": at <= now})
        rows.append({"hour": hour, "cells": cells})
    return {"closers": closers, "who": {u.id: u for u in closers}, "days": days, "rows": rows, "now": now, "monday": monday,
            "prev": monday - timedelta(days=7) if monday > now.date() else None, "next": monday + timedelta(days=7)}

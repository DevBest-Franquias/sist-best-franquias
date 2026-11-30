"""Tela "Ligações": métricas das ligações espelhadas do Pipedrive."""

import csv
import io
from datetime import date, datetime, timedelta

from flask import Blueprint, Response, render_template, request
from flask_login import login_required

from .permissions import sdr_owner_id
from sqlalchemy import func, or_, select

from .call_metrics import call_stats, calls_query, owner_names
from .models import (
    CALL_RESULTS,
    PipedriveActivity,
    PipedrivePerson,
    PipedriveUser,
    db,
    hidden_owner_ids,
    sdr_users,
    utcnow,
)
from .normalize import BRASILIA_OFFSET, format_phone
from .pipedrive import to_brasilia, touch_prefix
from .touches import touch_stats

bp = Blueprint("calls", __name__, url_prefix="/ligacoes")

PERIODS = [("hoje", "Hoje"), ("7", "Últimos 7 dias"), ("30", "Últimos 30 dias"), ("90", "Últimos 90 dias"),
           ("mes", "Este mês")]


@bp.before_request
@login_required
def require_login():
    """Todas as telas exigem login."""


def _filters():
    today = (utcnow() + BRASILIA_OFFSET).date()
    period = request.args.get("periodo", "7")
    start = end = today
    if period == "hoje":
        pass
    elif period == "dia":
        try:
            start = end = min(datetime.strptime(request.args.get("dia", ""), "%Y-%m-%d").date(), today)
        except ValueError:
            period = "hoje"
    elif period == "mes":
        start = today.replace(day=1)
    elif period == "custom":
        try:
            start = datetime.strptime(request.args.get("de", ""), "%Y-%m-%d").date()
            end = datetime.strptime(request.args.get("ate", ""), "%Y-%m-%d").date()
        except ValueError:
            period, start = "7", today - timedelta(days=6)
        if end < start:
            start, end = end, start
        start = max(start, end - timedelta(days=366))
    else:
        period = period if period in ("7", "30", "90") else "7"
        start = today - timedelta(days=int(period) - 1)
    owners = [int(o) for o in request.args.getlist("sdr") if o.isdigit()]
    own = sdr_owner_id()
    if own is not None:
        owners = [own]  # SDR vê só os próprios números
    return period, start, end, owners


def _scope(owners: list, start: date | None = None, end: date | None = None) -> list | None:
    """De quem são as ligações nas telas: os escolhidos no filtro; sem escolha, só os SDRs (como em Metas),
    a não ser que o filtro "Incluir closers e outros" esteja marcado."""
    if owners:
        return owners
    if request.args.get("todos") == "1":
        return None
    hidden = hidden_owner_ids(start, end) if start else hidden_owner_ids()  # papel de cada época
    if not hidden:
        return None  # ninguém marcado como closer/outro/desligado: são todos SDRs
    # todo mundo que tem atividade, menos quem é closer, não prospecta ou está desligado (como em Metas)
    owners = set(db.session.scalars(select(PipedriveActivity.owner_id).where(
        PipedriveActivity.owner_id.isnot(None)).distinct())) - hidden
    return sorted(owners) or [0]


@bp.route("")
def index():
    period, start, end, owners = _filters()
    stats = call_stats(start, end, _scope(owners, start, end))
    sdr_options = _sdr_options(owners)
    has_data = db.session.query(PipedriveActivity.id).first() is not None
    return render_template("calls.html", stats=stats, period=period, periods=PERIODS, owners=owners,
                           sdr_options=sdr_options, has_data=has_data, start=start, end=end,
                           touches=touch_stats(start, end, _scope(owners, start, end)), touch_prefix=touch_prefix(),
                           today=(utcnow() + BRASILIA_OFFSET).date())


HISTORY_PAGE = 100


def _sdr_options(chosen) -> list:
    """SDRs no filtro (e quem já estiver escolhido, mesmo desligado). O SDR não escolhe: vê só ele."""
    if sdr_owner_id() is not None:
        return []
    options = sdr_users()
    known = {u.id for u in options}
    extra = PipedriveUser.query.filter(PipedriveUser.id.in_([o for o in chosen if o not in known] or [0])).all()
    return options + extra


def _history_query(start, end, owners, result: str, search: str):
    query = (select(PipedriveActivity, PipedrivePerson)
             .outerjoin(PipedrivePerson, PipedrivePerson.id == PipedriveActivity.person_id)
             .where(PipedriveActivity.id.in_(calls_query(start, end, owners).with_only_columns(PipedriveActivity.id))))
    if result in CALL_RESULTS:
        query = query.where(PipedriveActivity.result == result)
    search = (search or "").strip()
    if search:
        digits = "".join(ch for ch in search if ch.isdigit())
        conditions = [func.lower(PipedrivePerson.name).like(f"%{search.lower()}%"),
                      func.lower(PipedriveActivity.subject).like(f"%{search.lower()}%")]
        if digits:
            conditions.append(PipedrivePerson.phones.like(f"%{digits}%"))
        query = query.where(or_(*conditions))
    return query.order_by(PipedriveActivity.occurred_at.desc(), PipedriveActivity.id.desc())


@bp.route("/historico")
def history():
    """Histórico das ligações (de um SDR ou de todos) no período: pessoa, telefone, resultado e SDR."""
    period, start, end, owners = _filters()
    result = request.args.get("resultado", "")
    search = request.args.get("q", "")
    page = max(request.args.get("pagina", 1, type=int), 1)
    query = _history_query(start, end, _scope(owners, start, end), result, search)
    total = db.session.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.session.execute(query.limit(HISTORY_PAGE).offset((page - 1) * HISTORY_PAGE)).all()
    return render_template(
        "calls_history.html", rows=rows, total=total, page=page,
        pages=max((total + HISTORY_PAGE - 1) // HISTORY_PAGE, 1), names=owner_names(), period=period,
        periods=PERIODS, owners=owners, start=start, end=end, result=result, search=search,
        results=CALL_RESULTS, sdr_options=_sdr_options(owners),
        today=(utcnow() + BRASILIA_OFFSET).date(), to_brasilia=to_brasilia)


@bp.route("/exportar.csv")
def export():
    period, start, end, owners = _filters()
    names = owner_names()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Data", "Hora", "SDR", "Pessoa", "Telefone", "Título", "Resultado", "Motivo", "Duração (s)",
                     "ID atividade", "ID pessoa", "ID negócio"])
    query = _history_query(start, end, _scope(owners, start, end), request.args.get("resultado", ""), request.args.get("q", ""))
    for call, person in db.session.execute(query):
        local = to_brasilia(call.occurred_at)
        phones = person.phone_list if person else []
        writer.writerow([local.strftime("%d/%m/%Y"), local.strftime("%H:%M"), names.get(call.owner_id, ""),
                         person.name if person else "", format_phone(phones[0]) if phones else "",
                         call.subject, CALL_RESULTS.get(call.result, ""), call.reason or "",
                         call.duration_seconds if call.duration_seconds is not None else "",
                         call.id, call.person_id or "", call.deal_id or ""])
    filename = f"ligacoes-{start:%Y-%m-%d}-a-{end:%Y-%m-%d}.csv"
    # BOM para o Excel abrir acentos certos
    return Response("﻿" + buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


# ----------------------------------------------------------------- WhatsApp

@bp.route("/whatsapp")
def whatsapp():
    """Mensagens de WhatsApp: as mesmas visões das ligações (período, SDR, dia e horário)."""
    from .message_metrics import message_stats

    period, start, end, owners = _filters()
    return render_template("whatsapp.html", stats=message_stats(start, end, _scope(owners, start, end)), period=period, periods=PERIODS,
                           owners=owners, sdr_options=_sdr_options(owners), start=start, end=end,
                           today=(utcnow() + BRASILIA_OFFSET).date())


@bp.route("/por-dia")
def daily():
    """Atividade de cada SDR dia a dia no período do filtro."""
    from .call_metrics import daily_activity

    period, start, end, owners = _filters()
    rows = daily_activity(start, end, _scope(owners, start, end))
    totals = {"calls": sum(r.calls for r in rows), "answered": sum(r.answered for r in rows),
              "talk": sum(r.talk_seconds for r in rows), "messages": sum(r.messages for r in rows),
              "meetings": sum(r.meetings for r in rows),
              "held": sum(r.held for r in rows), "noshow": sum(r.noshow for r in rows), "days": len({r.day for r in rows})}
    return render_template("calls_daily.html", rows=rows, totals=totals, period=period, periods=PERIODS,
                           owners=owners, sdr_options=_sdr_options(owners), start=start, end=end,
                           today=(utcnow() + BRASILIA_OFFSET).date())


@bp.route("/por-dia/exportar.csv")
def daily_export():
    from .call_metrics import daily_activity

    period, start, end, owners = _filters()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Data", "SDR", "Ligações", "Atendidas", "Tempo falado (s)", "WhatsApp", "Reuniões agendadas",
                     "Reuniões realizadas", "No-shows"])
    for r in daily_activity(start, end, _scope(owners, start, end)):
        writer.writerow([r.day.strftime("%d/%m/%Y"), r.name, r.calls, r.answered, r.talk_seconds, r.messages,
                         r.meetings, r.held, r.noshow])
    filename = f"atividade-por-dia-{start:%Y-%m-%d}-a-{end:%Y-%m-%d}.csv"
    return Response("\ufeff" + buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@bp.route("/whatsapp/exportar.csv")
def whatsapp_export():
    from .message_metrics import messages

    period, start, end, owners = _filters()
    names = owner_names()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Data", "Hora", "SDR", "Pessoa (id Pipedrive) ou telefone", "Origem"])
    for message in sorted(messages(start, end, _scope(owners, start, end)), key=lambda m: (m.day, m.when or datetime.min)):
        writer.writerow([message.day.strftime("%d/%m/%Y"), message.when.strftime("%H:%M") if message.when else "",
                         names.get(message.owner_id, ""), message.person or "",
                         "Registro manual na Fila" if message.manual else "Pipedrive"])
    filename = f"whatsapp-{start:%Y-%m-%d}-a-{end:%Y-%m-%d}.csv"
    return Response("\ufeff" + buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})

"""Tela "Ligações": métricas das ligações espelhadas do Pipedrive."""

import csv
import io
from datetime import date, datetime, timedelta

from flask import Blueprint, Response, render_template, request
from flask_login import login_required

from .call_metrics import call_stats, calls_query, owner_names
from .models import CALL_RESULTS, PipedriveActivity, PipedriveUser, db, utcnow
from .normalize import BRASILIA_OFFSET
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
    return period, start, end, owners


@bp.route("")
def index():
    period, start, end, owners = _filters()
    stats = call_stats(start, end, owners)
    sdr_options = PipedriveUser.query.order_by(PipedriveUser.name).all()
    has_data = db.session.query(PipedriveActivity.id).first() is not None
    return render_template("calls.html", stats=stats, period=period, periods=PERIODS, owners=owners,
                           sdr_options=sdr_options, has_data=has_data, start=start, end=end,
                           touches=touch_stats(start, end, owners), touch_prefix=touch_prefix())


@bp.route("/exportar.csv")
def export():
    period, start, end, owners = _filters()
    names = owner_names()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Data", "Hora", "SDR", "Título", "Resultado", "Motivo", "Duração (s)",
                     "ID atividade", "ID pessoa", "ID negócio"])
    for call in db.session.scalars(calls_query(start, end, owners)):
        local = to_brasilia(call.occurred_at)
        writer.writerow([local.strftime("%d/%m/%Y"), local.strftime("%H:%M"), names.get(call.owner_id, ""),
                         call.subject, CALL_RESULTS.get(call.result, ""), call.reason or "",
                         call.duration_seconds if call.duration_seconds is not None else "",
                         call.id, call.person_id or "", call.deal_id or ""])
    filename = f"ligacoes-{start:%Y-%m-%d}-a-{end:%Y-%m-%d}.csv"
    # BOM para o Excel abrir acentos certos
    return Response("﻿" + buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})

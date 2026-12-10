"""Tela Pipeline: Lei da Substituição (entradas x saídas), cobertura e negócios parados."""

import csv
import io
import re
from datetime import datetime

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .models import AppSetting, PipedriveStage, PipedriveUser, db
from .pipedrive import to_brasilia
from .pipeline import (
    GOAL_KINDS,
    choose_pipeline,
    deal_value,
    default_deal_value,
    closer_pipeline,
    handoff_stats,
    presales_pipeline_id,
    DEFAULT_PERIOD,
    PERIODS,
    open_deals,
    pipeline_stats,
    pipelines_with_deals,
    revenue_goal_key,
    stage_progression,
    today_br,
)

bp = Blueprint("pipeline", __name__, url_prefix="/pipeline")


@bp.before_request
@login_required
def require_login():
    """Todos veem; só administradores mudam metas e limites."""


@bp.route("")
def index():
    pipeline = choose_pipeline(request.args.get("funil", type=int))
    raw = request.args.get("dias", "")
    days = int(raw) if raw.isdigit() else raw
    days = days if days in PERIODS else DEFAULT_PERIOD
    today = today_br()
    # "mes": do dia 1 até hoje (o período da meta)
    since_month = (today - today.replace(day=1)).days
    stats_days = since_month if days == "mes" else days
    stats = pipeline_stats(pipeline, days=stats_days) if pipeline else None
    closer = closer_pipeline()
    handoff = (handoff_stats(pipeline, since_month + 1 if days == "mes" else days)
               if pipeline and closer and closer.id == pipeline.id else None)
    presales_id = presales_pipeline_id()
    team = ("closers" if closer and pipeline and pipeline.id == closer.id
            else "sdrs" if pipeline and pipeline.id == presales_id else None)
    from datetime import timedelta
    start = today.replace(day=1) if days == "mes" else today - timedelta(days=days - 1)
    progression = stage_progression(pipeline, start, today) if pipeline else []
    return render_template("pipeline.html", progression=progression, progression_start=start, today=today,
                           goal_kinds=GOAL_KINDS, pipeline=pipeline, stats=stats, options=pipelines_with_deals(),
                           team=team, presales_id=presales_id, closer=closer,
                           handoff=handoff, periods=PERIODS, days=days, prospect=_prospect_funnel(days) if stats else None,
                           period_label="no mês" if days == "mes" else f"nos últimos {days} dias",
                           default_period=DEFAULT_PERIOD,
                           editing=current_user.is_admin and request.args.get("editar") == "1",
                           month=today_br().replace(day=1))


def _prospect_funnel(days):
    """Funil de prospecção do time (SDRs) no período: ligações, atendidas, agendadas e realizadas."""
    from .goals import build_panel, funnel_steps, funnel_table, held_source

    panel = build_panel(today_br())
    table = funnel_table(panel, days)
    t = table.team
    return {"table": table, "steps": funnel_steps(t),
            "held_source": held_source()}


def _number(raw: str) -> float | None:
    """'150.000', '150000', '150.000,50', '150 mil' ou '1,5 mi' -> número."""
    text = (raw or "").lower().replace("r$", "").replace(" ", "")
    match = re.fullmatch(r"([\d.,]*)(mil|mi|milhao|milhão|milhoes|milhões)?", text)
    if not match:
        raise ValueError(raw)
    digits, unit = match.groups()
    if not digits:
        return None
    if "," in digits:
        digits = digits.replace(".", "").replace(",", ".")
    elif "." in digits and len(digits.rsplit(".", 1)[1]) == 3:
        digits = digits.replace(".", "")
    multiplier = 1000 if unit == "mil" else 1_000_000 if unit else 1
    return float(digits) * multiplier


@bp.route("/salvar", methods=["POST"])
def save():
    if not current_user.is_admin:
        abort(403)
    pipeline = choose_pipeline(request.form.get("funil", type=int)) or abort(404)
    month = today_br().replace(day=1)
    try:
        goal = _number(request.form.get("meta", ""))
        target = _number(request.form.get("cobertura", "")) or 3
        days = int(request.form.get("dias", "") or 14)
        default_value = _number(request.form.get("valor_padrao", ""))
    except ValueError:
        flash("Confira os números: meta (negócios ou reais), cobertura (ex.: 3) e dias inteiros.", "error")
        return redirect(url_for("pipeline.index", funil=pipeline.id, editar=1))
    if days < 1 or target <= 0 or (goal is not None and goal < 0):
        flash("Os valores precisam ser positivos.", "error")
        return redirect(url_for("pipeline.index", funil=pipeline.id, editar=1))
    kind = request.form.get("tipo_meta", "")
    if kind in GOAL_KINDS:
        AppSetting.put(f"pipeline.meta_tipo.{pipeline.id}", kind)
    if goal is not None and kind == "volume":
        goal = float(round(goal))
    AppSetting.put(revenue_goal_key(pipeline.id, month), goal)
    AppSetting.put("pipeline.cobertura_alvo", target)
    AppSetting.put("pipeline.dias_parado", days)
    if default_value is not None and default_value >= 0:
        AppSetting.put("pipeline.valor_padrao", default_value)
    if request.form.get("padrao") == "1":
        AppSetting.put("pipeline.padrao", pipeline.id)
    db.session.commit()
    flash(f"Configuração do funil {pipeline.name} salva.", "success")
    return redirect(url_for("pipeline.index", funil=pipeline.id))


@bp.route("/exportar.csv")
def export():
    pipeline = choose_pipeline(request.args.get("funil", type=int)) or abort(404)
    stages = {s.id: s.name for s in PipedriveStage.query.filter_by(pipeline_id=pipeline.id)}
    names = {u.id: u.name for u in PipedriveUser.query.all()}
    today = today_br()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    fallback = default_deal_value()
    writer.writerow(["ID negócio", "Título", "Etapa", "Dono", "Valor no Pipedrive", "Valor considerado", "Moeda",
                     "Criado em", "Na etapa desde", "Dias na etapa"])
    for deal in open_deals(pipeline):
        since = to_brasilia(deal.stage_change_time or deal.add_time)
        writer.writerow([deal.id, deal.title, stages.get(deal.stage_id, ""), names.get(deal.owner_id, ""),
                         f"{deal.value:.2f}".replace(".", ",") if deal.value is not None else "",
                         f"{deal_value(deal, fallback):.2f}".replace(".", ","), deal.currency or "BRL",
                         to_brasilia(deal.add_time).strftime("%d/%m/%Y") if deal.add_time else "",
                         since.strftime("%d/%m/%Y") if since else "",
                         (today - since.date()).days if since else ""])
    filename = f"pipeline-{pipeline.id}-{datetime.now():%Y-%m-%d}.csv"
    return Response("﻿" + buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


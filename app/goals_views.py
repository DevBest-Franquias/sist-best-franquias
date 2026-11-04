"""Painel do gestor: metas de reuniões por SDR e a conta reversa até as ligações do dia."""

from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .goals import build_panel, goal_candidates, holidays, month_start, save_holidays, today_br
from .mix import channel_mix, fuel
from .models import CHANNELS, SalesGoal, db

bp = Blueprint("goals", __name__, url_prefix="/metas")

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
          "outubro", "novembro", "dezembro"]


@bp.before_request
@login_required
def require_login():
    """Todos veem o painel; só administradores editam metas."""


def _month_arg(value: str | None) -> date:
    try:
        return datetime.strptime(value or "", "%Y-%m").date()
    except ValueError:
        return month_start(today_br())


def _shift(month: date, delta: int) -> date:
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def meetings_held(month: date) -> int:
    """Atividades do tipo "Reunião" concluídas no mês (reuniões realizadas)."""
    from .goals import month_end
    from .models import PipedriveActivity
    from .pipedrive import brasilia_day_range_utc

    begin, finish = brasilia_day_range_utc(month, month_end(month))
    return PipedriveActivity.query.filter(PipedriveActivity.channel == "reuniao", PipedriveActivity.done.is_(True),
                                          PipedriveActivity.occurred_at >= begin,
                                          PipedriveActivity.occurred_at < finish).count()


def month_label(month: date) -> str:
    return f"{MONTHS[month.month - 1]} de {month.year}"


@bp.route("")
def index():
    month = _month_arg(request.args.get("mes"))
    panel = build_panel(month)
    return render_template(
        "goals.html", panel=panel, month_label=month_label(panel.month),
        prev_month=_shift(panel.month, -1), next_month=_shift(panel.month, 1),
        candidates=goal_candidates() if current_user.is_admin else [],
        editing=current_user.is_admin and request.args.get("editar") == "1",
        all_holidays=sorted(holidays()) if current_user.is_admin else [],
        mix=channel_mix(),
        meetings_held=meetings_held(panel.month),
        fuel=fuel() if panel.is_current else None,
        channels=CHANNELS,
    )


@bp.route("/salvar", methods=["POST"])
def save():
    if not current_user.is_admin:
        abort(403)
    month = _month_arg(request.form.get("mes"))
    goals = {g.owner_id: g for g in SalesGoal.query.filter_by(month=month)}
    changed = 0
    for key, raw in request.form.items():
        if not key.startswith("meta_"):
            continue
        try:
            owner_id = int(key.removeprefix("meta_"))
        except ValueError:
            continue
        raw = raw.strip()
        goal = goals.get(owner_id)
        if raw == "":
            if goal:
                db.session.delete(goal)
                changed += 1
            continue
        if not raw.isdigit() or int(raw) > 10000:
            flash(f"Meta inválida: \"{raw}\". Use um número inteiro.", "error")
            return redirect(url_for("goals.index", mes=f"{month:%Y-%m}", editar=1))
        if goal is None:
            db.session.add(SalesGoal(owner_id=owner_id, month=month, meetings=int(raw)))
            changed += 1
        elif goal.meetings != int(raw):
            goal.meetings = int(raw)
            changed += 1
    if "feriados" in request.form:
        try:
            save_holidays(request.form["feriados"])
        except ValueError as exc:
            db.session.rollback()
            flash(f"Data de feriado inválida: \"{exc}\". Use dd/mm/aaaa.", "error")
            return redirect(url_for("goals.index", mes=f"{month:%Y-%m}", editar=1))
    db.session.commit()
    flash(f"Metas de {month_label(month)} salvas.", "success")
    return redirect(url_for("goals.index", mes=f"{month:%Y-%m}"))

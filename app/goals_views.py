"""Painel do gestor: metas de reuniões por SDR e a conta reversa até as ligações do dia."""

from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .goals import (
    DEFAULT_FUNNEL_DAYS,
    FUNNEL_PERIODS,
    add_holidays,
    funnel_steps,
    held_source,
    period_deals,
    funnel_table,
    build_panel,
    daily_view,
    goal_candidates,
    holiday_name,
    suggested_goals,
    holidays,
    month_end,
    month_start,
    national_holidays,
    save_holidays,
    today_br,
)
from .mix import channel_mix, fuel
from .permissions import sdr_owner_id
from .pipedrive import milestone_stage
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


def _only_own(panel):
    """SDR vê só a própria linha (meta, conformidade e totais passam a ser dele)."""
    own = sdr_owner_id()
    if own is not None:
        panel.sdrs = [s for s in panel.sdrs if s.owner_id == own]
        panel.others = []
    return panel


def month_label(month: date) -> str:
    return f"{MONTHS[month.month - 1]} de {month.year}"


def _day_arg() -> date:
    today = today_br()
    try:
        return min(datetime.strptime(request.args.get("dia", ""), "%Y-%m-%d").date(), today)
    except ValueError:
        return today


def _day_context(day: date) -> dict:
    """Visão do dia: a linha daquele dia útil (meta x feito por SDR) e as colunas do mês."""
    from .goals import day_deals, is_workday

    panel = _only_own(build_panel(month_start(day)))
    days = daily_view(panel)
    off = holidays()
    prev_day = day - timedelta(days=1)
    while not is_workday(prev_day, off):
        prev_day -= timedelta(days=1)
    next_day = day + timedelta(days=1)
    while not is_workday(next_day, off):
        next_day += timedelta(days=1)
    return {"panel": panel, "days": days, "day": day, "row": next((d for d in days if d.day == day), None),
            "deals": day_deals(panel, day, sdr_owner_id()),
            "month_label": month_label(panel.month), "prev_day": prev_day,
            "next_day": next_day if next_day <= panel.today else None, "view": "dia"}


@bp.route("")
def index():
    if request.args.get("visao") == "dia":
        return render_template("goals_day.html", **_day_context(_day_arg()))
    month = _month_arg(request.args.get("mes"))
    if request.args.get("equipe") == "closers" and sdr_owner_id() is None:
        from .closers import build_closers_panel

        closers = build_closers_panel(month)
        suggested, suggested_from = suggested_goals(closers.month, [r.owner_id for r in closers.rows]) \
            if current_user.is_admin and (closers.is_current or closers.is_future) else ({}, None)
        return render_template(
            "goals_closers.html", panel=closers, month_label=month_label(closers.month),
            prev_month=_shift(closers.month, -1), next_month=_shift(closers.month, 1),
            editing=current_user.is_admin and request.args.get("editar") == "1",
            suggested=suggested, suggested_from=suggested_from,
            suggested_label=month_label(suggested_from) if suggested_from else None)
    panel = _only_own(build_panel(month))
    own = sdr_owner_id()
    raw_days = request.args.get("funil_dias", "")
    funnel_days = int(raw_days) if raw_days.isdigit() else raw_days
    funnel_days = funnel_days if funnel_days in FUNNEL_PERIODS else DEFAULT_FUNNEL_DAYS
    funnel = funnel_table(panel, funnel_days)
    if own is not None:
        funnel.others = []  # SDR vê só o próprio funil
    t = funnel.team
    steps = funnel_steps(t)
    candidates = goal_candidates() if current_user.is_admin else []
    suggested, suggested_from = ({}, None)
    if current_user.is_admin and panel.month >= month_start(today_br()):
        suggested, suggested_from = suggested_goals(panel.month, [u.id for u in candidates])
    return render_template(
        "goals.html", panel=panel, funnel=funnel, funnel_steps=steps, funnel_periods=FUNNEL_PERIODS,
        default_funnel_days=DEFAULT_FUNNEL_DAYS, held_source=held_source(),
        noshow_stage=milestone_stage("noshow"),
        noshow_list=period_deals(funnel.start, funnel.end, "ausencias", own), month_label=month_label(panel.month),
        prev_month=_shift(panel.month, -1), next_month=_shift(panel.month, 1),
        candidates=candidates,
        suggested=suggested, suggested_from=suggested_from,
        suggested_label=month_label(suggested_from) if suggested_from else None,
        editing=current_user.is_admin and request.args.get("editar") == "1",
        all_holidays=sorted(holidays()) if current_user.is_admin else [],
        mix=channel_mix(start=panel.month, end=min(month_end(panel.month), panel.today)) if own is None else None,
        days=daily_view(panel),
        month_holidays=[(d, holiday_name(d)) for d in sorted(holidays())
                        if panel.month <= d <= month_end(panel.month)],
        holiday_name=holiday_name,
        fuel=fuel() if panel.is_current and own is None else None,
        channels=CHANNELS,
    )


@bp.route("/conferencia")
def conference_view():
    """Conferência com o Pipedrive: cada número do painel ao lado do equivalente no Insights (admin)."""
    if not current_user.is_admin:
        abort(403)
    from .reconcile import conference

    month = _month_arg(request.args.get("mes"))
    end = min(month_end(month), today_br())
    return render_template("goals_conference.html", conf=conference(month, end), month=month,
                           month_label=month_label(month), prev_month=_shift(month, -1), next_month=_shift(month, 1))


@bp.route("/dia")
def day_card():
    """Só o conteúdo da visão do dia (para trocar o dia sem recarregar a página inteira)."""
    return render_template("_goals_day.html", **_day_context(_day_arg()))


@bp.route("/feriados", methods=["POST"])
def save_calendar():
    """Feriados e dias sem expediente (valem para metas, ritmo do dia, alertas e combustível)."""
    if not current_user.is_admin:
        abort(403)
    month = _month_arg(request.form.get("mes"))
    back = redirect(url_for("goals.index", mes=f"{month:%Y-%m}") + "#calendario")
    if request.form.get("acao") == "nacionais":
        year = request.form.get("ano", type=int) or month.year
        added = add_holidays(national_holidays(year))
        db.session.commit()
        flash(f"{added} feriado(s) nacional(is) de {year} adicionado(s). Remova os que a empresa não folga.", "success")
        return back
    try:
        save_holidays(request.form.get("feriados", ""))
    except ValueError as exc:
        db.session.rollback()
        flash(f"Data inválida: \"{exc}\". Use dd/mm/aaaa.", "error")
        return back
    db.session.commit()
    flash("Feriados salvos. As metas já contam só os dias úteis.", "success")
    return back


@bp.route("/recalcular", methods=["POST"])
def recalculate_route():
    """Refaz a leitura que alimenta as metas (as metas em si são calculadas na hora, a cada abertura)."""
    if not current_user.is_admin:
        abort(403)
    from .pipedrive import recalculate

    month = _month_arg(request.form.get("mes"))
    result = recalculate()
    parts = [f"{result['activities']} atividade(s) relidas", f"{result['repaired']} histórico(s) consertados",
             f"{result['orphans']} mudança(s) de etapa sem negócio apagadas",
             f"{result['histories']} histórico(s) de negócio buscados no Pipedrive"]
    message = "Recalculado: " + ", ".join(parts) + "."
    if result["histories_remaining"]:
        message += f" Ainda faltam {result['histories_remaining']} históricos: clique de novo para continuar."
    flash(message, "success")
    return redirect(url_for("goals.index", mes=f"{month:%Y-%m}"))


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
    if request.form.get("equipe") == "closers":
        return redirect(url_for("goals.index", mes=f"{month:%Y-%m}", equipe="closers"))
    return redirect(url_for("goals.index", mes=f"{month:%Y-%m}"))

"""Telas da implantação: painel por semana, cronograma (Gantt) do franqueado, etapas e modelos. Regras em
onboarding.py. O cronograma abre para quem vê o lead (closer, consultor e SDR só leem); mexe quem trabalha o onboarding
dele: o implantador e o time."""

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..models import db
from . import bp, crm
from . import onboarding as onb
from .crm_views import _act, _common, _lead, _owner_arg
from .models import V2Lead, V2OnbPlan, V2OnbStep


def _refuse(refused) -> None:
    db.session.rollback()
    flash(str(refused), "error")


def _plan_url(plan: V2OnbPlan, step_id: int | None = None) -> str:
    url = (url_for("v2.crm_onb_model", model_id=plan.id) if plan.lead_id is None
           else url_for("v2.crm_onb_plan", lead_id=plan.lead_id))
    return url + (f"#etapa-{step_id}" if step_id else "")


def _plan(plan_id: int, write: bool) -> V2OnbPlan:
    """O plano, se a pessoa pode ver (lead dela, ou modelos com o Onboarding no perfil) e, para gravar, mexer."""
    plan = db.session.get(V2OnbPlan, plan_id) or abort(404)
    if plan.lead_id is None:
        if not crm.secoes.can("onboarding"):
            abort(404)
    else:
        _lead(plan.lead_id)
    if write and not onb.can_edit(plan):
        abort(403)
    return plan


def _step(step_id: int, write: bool) -> tuple[V2OnbStep, V2OnbPlan]:
    step = db.session.get(V2OnbStep, step_id) or abort(404)
    return step, _plan(step.plan_id, write)


def _model(model_id: int, write: bool = False) -> V2OnbPlan:
    plan = _plan(model_id, write)
    if plan.lead_id is not None:
        abort(404)
    return plan


# ------------------------------------------------------------------ painel por semana

@bp.route("/onboarding/implantacao")
def crm_onb_board():
    owner, search = _owner_arg(), request.args.get("busca", "")
    columns = onb.board(owner, search)
    cards = [c for col in columns.values() for c in col]
    return render_template("v2/onb_painel.html", columns=columns, owner=owner, search=search, total=len(cards),
                           late=sum(1 for c in cards if c.sum.late or c.sum.over), choices=crm.implantador_choices(),
                           **_common())


@bp.route("/onboarding/implantacao/<int:lead_id>/semana", methods=["POST"])
def crm_onb_move(lead_id):
    lead = _act(lead_id, "onb")
    fetch = request.headers.get("X-Requested-With") == "fetch"
    try:
        plan = onb.move_week(lead, request.form.get("semana"), current_user.id)
    except crm.Refused as refused:
        if fetch:
            db.session.rollback()
            return jsonify({"error": str(refused)}), 400
        _refuse(refused)
    else:
        if fetch:
            return jsonify({"week": plan.week})
        flash(f"{lead.name} agora está na semana {plan.week}.", "success")
    return redirect(url_for("v2.crm_onb_board"))


# ------------------------------------------------------------------ cronograma do franqueado

@bp.route("/crm/leads/<int:lead_id>/cronograma")
def crm_onb_plan(lead_id):
    lead = _lead(lead_id)
    plan = onb.ensure_plan(lead)
    if plan is None:
        abort(404)
    db.session.commit()
    items = onb.steps(plan)
    return render_template("v2/onb_cronograma.html", lead=lead, plan=plan, g_=onb.gantt(plan, items), items=items,
                           sum=onb.summary(plan, items, crm.now_br().date()), can_edit=onb.can_edit(plan),
                           states=onb.STATES, unit=onb.unit_rows(lead), models=onb.models(), min_days=onb.MIN_DAYS,
                           max_days=onb.MAX_DAYS, tab="cronograma", **_common())


@bp.route("/crm/leads/<int:lead_id>/cronograma", methods=["POST"])
def crm_onb_plan_save(lead_id):
    lead = _act(lead_id, "onb")
    plan = onb.ensure_plan(lead) or abort(404)
    try:
        if request.form.get("acao") == "modelo":
            model = onb.apply_model(plan, request.form.get("modelo"), current_user.id)
            flash(f"Cronograma refeito pelo modelo {model.name}.", "success")
        else:
            onb.save_plan(plan, request.form, current_user.id)
            flash("Cronograma ajustado.", "success")
    except crm.Refused as refused:
        _refuse(refused)
    return redirect(url_for("v2.crm_onb_plan", lead_id=lead_id))


@bp.route("/crm/leads/<int:lead_id>/unidade", methods=["POST"])
def crm_onb_unit(lead_id):
    lead = _act(lead_id, "onb")
    try:
        changed = onb.save_unit(lead, request.form, current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
    else:
        flash("Dados da unidade salvos." if changed else "Nada mudou nos dados da unidade.", "success")
    return redirect(url_for("v2.crm_lead", lead_id=lead_id) + "#unidade")


# ------------------------------------------------------------------ etapas (do franqueado ou do modelo)

def _step_text(step: V2OnbStep, lead: V2Lead) -> str:
    who = crm.people().get(step.owner_id or lead.impl_id)
    return onb.step_text(step, lead, who.display_name if who else "")


def _step_page(plan: V2OnbPlan, step: V2OnbStep | None, week: int = 1):
    items = onb.steps(plan)
    lead = db.session.get(V2Lead, plan.lead_id) if plan.lead_id else None
    today = onb.date_day(plan, crm.now_br().date()) if plan.starts_on else None
    per, place = 5 if plan.workdays else 7, onb.clock(plan)[1]
    start, end = ((step.start_day, step.end_day) if step
                  else (place((week - 1) * per + 1), place(week * per)))
    return render_template("v2/onb_etapa.html", plan=plan, step=step, lead=lead, week=step.week if step else week,
                           start=start, end=end, start_date=onb.day_date(plan, start),
                           end_date=onb.day_date(plan, end), others=[s for s in items if not step or s.id != step.id],
                           state=onb.state(step, today) if step else "next", states=onb.STATES,
                           text=_step_text(step, lead) if step and lead else "",
                           can_edit=onb.can_edit(plan), notes=onb.notes(step) if step and lead else [],
                           back=_plan_url(plan), users=crm.team_choices(), min_date=plan.starts_on, **_common())


@bp.route("/onboarding/planos/<int:plan_id>/etapas/nova", methods=["GET", "POST"])
def crm_onb_step_new(plan_id):
    plan = _plan(plan_id, write=True)
    if request.method == "GET":
        week = request.args.get("semana", type=int)
        return _step_page(plan, None, week if week in onb.WEEKS else 1)
    try:
        step = onb.save_step(plan, None, request.form, current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
    else:
        flash(f"Etapa {step.title} criada.", "success")
    return redirect(_plan_url(plan))


@bp.route("/onboarding/etapas/<int:step_id>")
def crm_onb_step(step_id):
    step, plan = _step(step_id, write=False)
    return _step_page(plan, step)


@bp.route("/onboarding/etapas/<int:step_id>", methods=["POST"])
def crm_onb_step_save(step_id):
    step, plan = _step(step_id, write=True)
    try:
        if request.form.get("excluir"):
            title = step.title
            onb.delete_step(step, current_user.id)
            flash(f"Etapa {title} excluída.", "success")
        else:
            onb.save_step(plan, step, request.form, current_user.id)
            flash(f"Etapa {step.title} salva.", "success")
    except crm.Refused as refused:
        _refuse(refused)
        return redirect(_plan_url(plan, step_id))
    return redirect(_plan_url(plan))


@bp.route("/onboarding/etapas/<int:step_id>/concluir", methods=["POST"])
def crm_onb_step_done(step_id):
    step, plan = _step(step_id, write=True)
    done = request.form.get("feita") == "1"
    try:
        onb.set_done(step, done, current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
    else:
        flash(f"Etapa {step.title} {'concluída' if done else 'reaberta'}.", "success")
    return redirect(_plan_url(plan))


@bp.route("/onboarding/etapas/<int:step_id>/subtarefa", methods=["POST"])
def crm_onb_step_sub(step_id):
    step, plan = _step(step_id, write=True)
    try:
        onb.set_subtask(step, request.form.get("texto", ""), request.form.get("feita") == "1", current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
    return redirect(_plan_url(plan, step_id))


@bp.route("/onboarding/etapas/<int:step_id>/nota", methods=["POST"])
def crm_onb_step_note(step_id):
    step, plan = _step(step_id, write=True)
    try:
        onb.add_note(step, request.form.get("texto", ""), current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
    else:
        flash("Anotação registrada na etapa e no perfil do franqueado.", "success")
    return redirect(_plan_url(plan, step.id))


# ------------------------------------------------------------------ modelos

@bp.route("/onboarding/modelos")
def crm_onb_models():
    models = onb.models()
    return render_template("v2/onb_modelos.html", models=models, counts={m.id: len(onb.steps(m)) for m in models},
                           can_edit=onb.can_models(), **_common())


@bp.route("/onboarding/modelos", methods=["POST"])
def crm_onb_model_new():
    if not onb.can_models():
        abort(403)
    try:
        model = onb.create_model(request.form, current_user.id)
    except crm.Refused as refused:
        _refuse(refused)
        return redirect(url_for("v2.crm_onb_models"))
    flash(f"Modelo {model.name} criado.", "success")
    return redirect(_plan_url(model))


@bp.route("/onboarding/modelos/<int:model_id>")
def crm_onb_model(model_id):
    model = _model(model_id)
    items = onb.steps(model)
    return render_template("v2/onb_modelo.html", plan=model, g_=onb.gantt(model, items), items=items,
                           can_edit=onb.can_models(), states=onb.STATES, min_days=onb.MIN_DAYS,
                           max_days=onb.MAX_DAYS, **_common())


@bp.route("/onboarding/modelos/<int:model_id>", methods=["POST"])
def crm_onb_model_save(model_id):
    model = _model(model_id, write=True)
    try:
        if request.form.get("excluir"):
            onb.delete_model(model)
            flash("Modelo excluído. Os cronogramas que já existem não mudam.", "success")
            return redirect(url_for("v2.crm_onb_models"))
        onb.save_model(model, request.form)
        flash("Modelo salvo. Vale para os próximos franqueados.", "success")
    except crm.Refused as refused:
        _refuse(refused)
    return redirect(url_for("v2.crm_onb_model", model_id=model_id))

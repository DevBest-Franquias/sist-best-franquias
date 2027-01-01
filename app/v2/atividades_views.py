"""Telas de Atividades (lista e calendário), Cadências, Mensagens de WhatsApp e as ações de atividade do lead
(concluir, agendar, editar, enviar WhatsApp). As regras ficam em atividades.py; o acesso às telas, no perfil
(secoes.py: atividades, cadencias, mensagens). Editar cadências, mensagens, intensidade e horário de operação é do
time (líder, admin e admin master)."""

from datetime import date, datetime, time, timedelta

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..models import db
from . import atividades as at
from . import bp, cadencia, crm, power_hour
from .models import V2Activity, V2Cadence, V2CadenceTask, V2CallUser, V2Lead, V2LeadEvent, V2Meeting, V2Template


CALL_ON = "A ligação ainda está em andamento. Desligue e aguarde alguns segundos para salvar o resultado."


def _safe_back(default: str) -> str:
    target = request.form.get("voltar") or request.args.get("voltar") or ""
    return target if target.startswith("/v2/") and "//" not in target else default


def _activity(activity_id: int) -> tuple[V2Activity, V2Lead]:
    if not crm.can_open() and not crm.secoes.can("atividades"):
        abort(404)
    activity = db.session.get(V2Activity, activity_id)
    lead = db.session.get(V2Lead, activity.lead_id) if activity else None
    if activity is None or lead is None or not crm.can_see(lead):
        abort(404)
    return activity, lead


def _lead(lead_id: int) -> V2Lead:
    if not crm.can_open() and not crm.secoes.can("atividades"):
        abort(404)
    lead = db.session.get(V2Lead, lead_id)
    if lead is None or not crm.can_see(lead):
        abort(404)
    return lead


def _team_only():
    if not crm.is_team():
        abort(403)


def _common() -> dict:
    return {"now": crm.now_br(), "types": at.TYPES, "type_icons": at.TYPE_ICONS, "has_wa": at.HAS_WA, "has_call": at.HAS_CALL,
            "act_state": at.state, "act_line": at.line, "when_label": at.when_label, "people": crm.people(),
            "team": crm.is_team(), "sdr_label": crm.SDR_LABEL, "sales_label": crm.SALES_LABEL,
            "stage_label": crm.stage_label, "wa_locked": at.wa_locked, "lock_tip": at.lock_tip,
            "reply_status": at.reply_status, "answered": at.answered, "reply_tip": at.reply_tip,
            "crm_can": crm.secoes.can}


MONTH_NAMES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
               "novembro", "dezembro"]
ROLE_FUNCTIONS = {"sdr": ("sdr",), "closer": ("closer",), "onboarding": ("implantador",)}


def ops_people(role: str | None = None):
    """SDRs e closers (quem tem atividades e horário de operação); com a função, só quem trabalha nela."""
    users = crm.team_choices()
    functions = ROLE_FUNCTIONS[role] if role else ("sdr", "closer")
    ops = [u for u in users if set(crm.secoes.functions_of(u)) & set(functions)]
    return ops or users


# ------------------------------------------------------------------ Atividades

@bp.route("/crm/atividades")
def crm_atividades():
    """Uma tela só (2.0.0-alfa.165): métricas e listas de um lado, o calendário do mês do outro."""
    at.safe_expire()
    now = crm.now_br()
    team = crm.is_team()
    owner = request.args.get("pessoa", type=int) if team else current_user.id
    role = at.role_arg()
    common = dict(_common(), role=role)
    acts = at.visible_activities(owner).order_by(V2Activity.due_at, V2Activity.id).limit(2000).all()
    leads = crm.leads_by_id(a.lead_id for a in acts)
    acts = [a for a in acts if a.lead_id in leads and crm.can_see(leads[a.lead_id])
            and at.of_role(a, leads[a.lead_id], role)]
    end_today = datetime.combine(now.date() + timedelta(days=1), time())
    late = [a for a in acts if a.due_at < now]
    today = [a for a in acts if now <= a.due_at < end_today]
    upcoming = [a for a in acts if end_today <= a.due_at < end_today + timedelta(days=7)]
    meetings = _meetings_today(owner, now, role)
    stale = [lead for lead in at.stale_leads(owner) if at.lead_in_role(lead, role)]
    meeting_leads = crm.leads_by_id(m.lead_id for m in meetings)
    sdr = role == "sdr" and "sdr" in crm.secoes.functions_of(current_user)
    calendar = _calendar(owner, now, role)
    leads.update(calendar.pop("leads"))
    power = {"now": power_hour.state(current_user.id), "best": power_hour.golden(current_user.id).best} if sdr else None
    hour = now.hour
    return render_template("v2/crm_atividades.html", owner=owner, power=power, late=late, today=today,
                           upcoming=upcoming, meetings=meetings, meeting_leads=meeting_leads, stale=stale,
                           leads=leads, ops=ops_people(role) if team else [],
                           greeting="Bom dia" if hour < 12 else "Boa tarde" if hour < 18 else "Boa noite",
                           first_name=current_user.display_name.split()[0], time_in_stage=crm.time_in_stage,
                           **calendar, **common)


def _meetings_today(owner, now, role):
    """Reuniões de hoje: do SDR que agendou ou do closer que conduz (o onboarding não tem reuniões)."""
    if role == "onboarding":
        return []
    start = datetime.combine(now.date(), time())
    query = V2Meeting.query.filter(V2Meeting.status == "agendada", V2Meeting.starts_at >= start,
                                   V2Meeting.starts_at < start + timedelta(days=1))
    if owner:
        query = query.filter((V2Meeting.sdr_id if role == "sdr" else V2Meeting.closer_id) == owner)
    return query.order_by(V2Meeting.starts_at).all()


def _calendar(owner, now, role) -> dict:
    """O mês pedido (mes, dia no endereço) com as atividades de cada dia, feitas e abertas."""
    try:
        month = datetime.strptime(request.args.get("mes", ""), "%Y-%m").date()
    except ValueError:
        month = now.date().replace(day=1)
    try:
        selected = datetime.strptime(request.args.get("dia", ""), "%Y-%m-%d").date()
    except ValueError:
        selected = now.date() if (now.year, now.month) == (month.year, month.month) else month
    weeks = at.calendar_weeks(month.year, month.month)
    start = datetime.combine(weeks[0][0], time())
    end = datetime.combine(weeks[-1][-1] + timedelta(days=1), time())
    query = V2Activity.query.filter(V2Activity.cancelled.is_(False), V2Activity.due_at >= start,
                                    V2Activity.due_at < end)
    if owner:
        query = query.filter(V2Activity.owner_id == owner)
    elif not crm.is_team():
        query = query.filter(V2Activity.owner_id == current_user.id)
    acts = query.order_by(V2Activity.due_at).limit(3000).all()
    leads = crm.leads_by_id(a.lead_id for a in acts)
    by_day: dict[date, list] = {}
    for a in acts:
        if a.lead_id in leads and crm.can_see(leads[a.lead_id]) and at.of_role(a, leads[a.lead_id], role):
            by_day.setdefault(a.due_at.date(), []).append(a)
    prev_month = (month.replace(day=1) - timedelta(days=1)).replace(day=1)
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return {"weeks": weeks, "month": month, "selected": selected, "by_day": by_day, "leads": leads,
            "prev_month": prev_month, "next_month": next_month, "month_names": MONTH_NAMES,
            "weekdays_long": at.WEEKDAYS_LONG}


@bp.route("/crm/atividades/<int:activity_id>/concluir", methods=["GET", "POST"])
def crm_atividade_concluir(activity_id):
    from . import telefonia

    activity, lead = _activity(activity_id)
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id))
    dialing = request.method == "GET" and request.args.get("ligacao") == "1"
    if not at.can_report(activity, lead, dialing):
        if request.method == "POST":
            abort(403)
        flash("Somente o responsável pode concluir esta atividade.", "error")
        return redirect(back)
    if not activity.is_open:  # já concluída (em outra aba ou por outra pessoa): a janela fecha com o aviso
        flash("Essa atividade já foi concluída.", "info")
        return redirect(back)
    # 2.0.0-alfa.260: com a ligação em andamento ainda não há o que registrar (duração, atendida ou não, gravação)
    call = telefonia.last_of(activity)
    call_on = call is not None and (telefonia.check_end(call) if request.method == "POST" else telefonia.ongoing(call))
    if request.method == "POST" and call_on:
        flash(CALL_ON, "error")
        return redirect(back)
    if request.method == "POST":
        try:
            message = at.complete(activity, lead, request.form, current_user.id)
        except (at.Refused, crm.Refused) as refused:
            db.session.rollback()
            flash(str(refused), "error")
        else:
            flash(message, "success")
        return redirect(back)
    if activity.kind == "wa_send":
        return redirect(url_for("v2.crm_whatsapp", lead_id=lead.id, atividade=activity.id, voltar=back))
    # 2.0.0-alfa.256: ligação feita pela API4COM só sai da janela classificada, também ao abrir pela bolinha
    dialing = dialing or activity.id in telefonia.dialed()
    results = at.results_for(activity, lead)
    suggestions = {r.id: at.suggestion(r, activity, lead) for r in results}
    meeting = db.session.get(V2Meeting, activity.meeting_id) if activity.meeting_id else None
    return render_template("v2/atividade_concluir.html", activity=activity, lead=lead, results=results,
                           dialing=dialing, call=call, call_on=call_on, report=at.asks_report(results, lead),
                           plan=at.shows_schedule(activity, lead, results), data=lead.fields(),
                           qual_fields=crm.QUAL_FIELDS, reasons=at.REASONS, no_talk=at.NO_TALK,
                           suggestions=suggestions, stage_name=at.stage_name, back=back, meeting=meeting,
                           closers=crm.closers_only(), modes=crm.MODES,
                           picks={"implantador": ("Implantador do onboarding", crm.implantador_choices()),
                                  "consultor": ("Consultor estratégico (Ongoing)", crm.consultor_choices())},
                           can_record=crm.can_record(meeting) if meeting else False,
                           meeting_status=crm.MEETING_STATUS, **_common())


@bp.route("/crm/atividades/<int:activity_id>/detalhes")
def crm_atividade_detalhes(activity_id):
    """O que foi feito e salvo numa atividade já encerrada, só para leitura (2.0.0-alfa.260)."""
    from . import telefonia

    activity, lead = _activity(activity_id)
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id))
    if activity.is_open:
        return redirect(back)
    saved, meeting = activity.saved, None
    if activity.meeting_id:
        meeting = db.session.get(V2Meeting, activity.meeting_id)
    else:  # reunião agendada por esta atividade: o registro e a reunião são gravados no mesmo instante
        event = (V2LeadEvent.query.filter_by(lead_id=lead.id, activity_id=activity.id, kind="reuniao")
                 .order_by(V2LeadEvent.id.desc()).first())
        if event is not None:
            meeting = V2Meeting.query.filter_by(lead_id=lead.id, created_at=event.at).first()
    answers = saved.get("qual")
    now_answers = answers is None and activity.id in crm.qual_activities(lead)  # de antes da cópia: as atuais do lead
    if now_answers:
        answers = crm.qual_answers(lead)
    next_ = saved.get("next")
    calls = telefonia.of_activities(telefonia.of_lead(lead), at.closed_of(lead)).get(activity.id, [])
    return render_template("v2/atividade_detalhes.html", activity=activity, lead=lead, back=back, saved=saved, meeting=meeting,
                           answers=answers, now_answers=now_answers, qual_fields=crm.QUAL_FIELDS, calls=calls,
                           next_=next_, next_due=crm.parse_when(next_["due"]) if next_ else None, modes=crm.MODES,
                           template=db.session.get(V2Template, activity.template_id) if activity.template_id else None,
                           meeting_status=crm.MEETING_STATUS, neg_results=at.NEG_RESULTS, **_common())


@bp.route("/crm/atividades/<int:activity_id>/encerrar", methods=["POST"])
def crm_atividade_encerrar(activity_id):
    """Bolinha do WhatsApp já respondido: encerra direto, sem a janela do resultado (2.0.0-alfa.247)."""
    activity, lead = _activity(activity_id)
    if not at.can_complete(activity, lead):
        abort(403)
    try:
        flash(at.close_answered(activity, lead, current_user.id), "success")
    except at.Refused as refused:
        flash(str(refused), "error")
    return redirect(_safe_back(url_for("v2.crm_lead", lead_id=lead.id)))


@bp.route("/crm/atividades/nova", methods=["GET", "POST"])
def crm_atividade_nova():
    """Agendar atividade: de um lead (lead=) ou escolhendo o lead (calendário)."""
    lead_id = request.values.get("lead", type=int)
    lead = _lead(lead_id) if lead_id else None
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id) if lead else url_for("v2.crm_atividades"))
    if request.method == "POST":
        if lead is None:
            flash("Escolha o lead.", "error")
            return redirect(back)
        if not (crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead)):
            abort(403)
        try:
            activity = at.schedule_from_form(lead, request.form, current_user.id)
        except (at.Refused, crm.Refused) as refused:
            flash(str(refused), "error")
        else:
            flash(f"{at.TYPES[activity.type]} agendada para {at.when_label(activity.due_at)}.", "success")
        return redirect(back)
    day = request.args.get("dia", "")
    leads = [] if lead else crm.visible().filter(at.open_filter()).order_by(V2Lead.name).limit(500).all()
    start, now = at.parse_when(f"{day}T10:00"), crm.now_br()
    if start and start < now:  # hoje depois das 10h: a próxima meia hora; dia que já passou: a pessoa escolhe
        soon = now.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=30 if now.minute < 30 else 60)
        start = soon if start.date() == now.date() == soon.date() else None
    default_when = start.strftime("%Y-%m-%dT%H:%M") if start else ""
    return render_template("v2/atividade_form.html", lead=lead, leads=leads, activity=None, back=back,
                           default_when=default_when, templates=at.manual_templates(), users=crm.team_choices(), owner_of=crm.owner_of,
                           why=request.args.get("motivo", ""), **_common())


@bp.route("/crm/atividades/<int:activity_id>/editar", methods=["GET", "POST"])
def crm_atividade_editar(activity_id):
    activity, lead = _activity(activity_id)
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id))
    if not at.can_complete(activity, lead) or not activity.is_open:
        abort(403)
    if request.method == "POST":
        try:
            if request.form.get("excluir"):
                at.delete(activity, lead, current_user.id)
                flash("Atividade excluída.", "success")
            else:
                at.schedule_from_form(lead, request.form, current_user.id, activity)
                flash("Atividade reagendada.", "success")
        except (at.Refused, crm.Refused) as refused:
            flash(str(refused), "error")
        return redirect(back)
    manual = at.manual_templates()
    return render_template("v2/atividade_form.html", lead=lead, leads=[], activity=activity, back=back,
                           standard=at.slot_templates()[at.message_slot(activity, lead)],
                           default_when=activity.due_at.strftime("%Y-%m-%dT%H:%M"),
                           templates=[t for t in at.templates() if t.id == activity.template_id or t in manual],
                           users=crm.team_choices(), owner_of=crm.owner_of, why="", **_common())


# ------------------------------------------------------------------ WhatsApp

@bp.route("/crm/leads/<int:lead_id>/whatsapp", methods=["GET", "POST"])
def crm_whatsapp(lead_id):
    """Enviar mensagem (2.0.0-alfa.164): sorteia uma das variações da mensagem da atividade, registra e abre o WhatsApp com
    o texto pronto. O botão manda direto; o GET (a bolinha de Enviar WhatsApp) só explica o prazo e tem o mesmo botão."""
    lead = _lead(lead_id)
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id))
    act_id = request.values.get("atividade", type=int)
    activity = db.session.get(V2Activity, act_id) if act_id else \
        next((a for a in at.open_of(lead) if a.kind == "wa_send"), None)
    if (act_id and activity is None) or (activity and activity.lead_id != lead.id):
        abort(404)
    if not (crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead)):
        abort(403)
    if activity and activity.is_open and not at.can_complete(activity, lead):
        abort(403)  # a mensagem muda o status da atividade: só o responsável por ela, líder ou admin
    if activity is not None and at.cof_hold(activity, lead):
        flash(at.COF_HELD, "error")
        return redirect(back)
    if at.wa_locked(lead, activity):
        if request.method == "POST":
            abort(403)
        flash(at.lock_tip(lead) + ".", "error")
        return redirect(back)
    if activity is None:
        abort(404)  # a mensagem é sempre a de uma atividade
    template = None if activity.free_text else at.template_for(activity, lead)
    if request.method == "GET":
        return render_template("v2/whatsapp.html", lead=lead, activity=activity, template=template, back=back,
                               loses=at.loses_without_reply(activity, lead), **_common())
    try:
        if template is None and not activity.free_text:
            raise at.Refused("Nenhuma mensagem de WhatsApp cadastrada. Cadastre em Mensagens.")
        if not lead.phone:
            raise at.Refused("Este lead não tem telefone.")
        # Texto livre (2.0.0-alfa.258): só abre a conversa, sem nada escrito
        url = at.wa_link(lead.phone, at.draw(template, activity, lead, current_user) if template is not None else "")
        message = at.register_whatsapp(lead, activity, template, current_user.id, again=request.form.get("reenviar") == "1")
    except at.Refused as refused:
        flash(str(refused), "error")
        return redirect(back)
    flash(message, "success")
    if request.headers.get("X-Modal-Form") == "1":
        return jsonify(whatsapp=url, location=back)
    return redirect(url)


@bp.route("/crm/leads/<int:lead_id>/mensagem", methods=["GET", "POST"])
def crm_contato_mensagem(lead_id):
    """Ícone do WhatsApp ao lado do telefone (2.0.0-alfa.208): a pessoa escolhe a mensagem, e o envio fica registrado como
    uma atividade concluída."""
    lead = _lead(lead_id)
    back = _safe_back(url_for("v2.crm_lead", lead_id=lead.id))
    if not (crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead)):
        abort(403)
    if at.wa_locked(lead):
        flash(at.lock_tip(lead) + ".", "error")
        return redirect(back)
    if request.method == "GET":
        return render_template("v2/contato_mensagem.html", lead=lead, back=back,
                               messages=at.contact_messages(lead, current_user),
                               variables=at.contact_variables(lead, current_user), **_common())
    try:
        if not lead.phone:
            raise at.Refused("Este lead não tem telefone.")
        chosen, _, pick = request.form.get("mensagem", "").partition(":")  # a variação que a pessoa viu na janela
        template = db.session.get(V2Template, int(chosen)) if chosen.isdecimal() else None
        if "texto" in request.form:  # 2.0.0-alfa.218: vai o texto que ficou na janela, editado ou escrito do zero
            text = at.contact_text(request.form["texto"], lead, current_user)
        elif template is None:
            raise at.Refused("Escolha a mensagem.")
        else:
            text = at.draw(template, None, lead, current_user, int(pick) if pick.isdecimal() else None)
        url = at.wa_link(lead.phone, text)
    except at.Refused as refused:
        if request.headers.get("X-Modal-Form") == "1":  # a janela fica aberta, com o texto
            return jsonify(errors=[str(refused)])
        flash(str(refused), "error")
        return redirect(back)
    at.log_contact(lead, "whatsapp", current_user.id, template)
    db.session.commit()
    flash("Mensagem registrada em Atividades concluídas.", "success")
    if request.headers.get("X-Modal-Form") == "1":
        return jsonify(whatsapp=url, location=back)
    return redirect(url)


@bp.route("/crm/atividades/<int:activity_id>/resposta", methods=["POST"])
def crm_atividade_resposta(activity_id):
    """Status da mensagem enviada: Aguardando resposta, Respondido (2.0.0-alfa.87) ou Não existe (2.0.0-alfa.166)."""
    activity, lead = _activity(activity_id)
    if not at.can_complete(activity, lead):
        abort(403)
    try:
        flash(at.set_reply(activity, lead, request.form.get("status", ""), current_user.id), "success")
    except at.Refused as refused:
        flash(str(refused), "error")
    return redirect(_safe_back(url_for("v2.crm_lead", lead_id=lead.id)))


# ------------------------------------------------------------------ Cadências e horário de operação

def _pipeline(value) -> str:
    return value if value in cadencia.PIPELINES else "sdr"


@bp.route("/crm/cadencias")
def crm_cadencias():
    """Atividades da cadência de cada pipeline, por etapa (2.0.0-alfa.268); embaixo, as cadências anteriores e o horário."""
    cadence_id = request.args.get("editar", type=int)
    editing = db.session.get(V2Cadence, cadence_id) if cadence_id else None
    people = ops_people()
    pipe = _pipeline(request.args.get("pipeline"))
    return render_template("v2/crm_cadencias.html", cadences=at.cadences(), templates=at.templates(), cad=cadencia, pipe=pipe,
                           board=cadencia.board(pipe, crm.is_team()),
                           editing=editing, new=request.args.get("nova") == "1", ops=people, op_of=at.op_of,
                           op_summary=at.op_summary, weekdays=at.WEEKDAYS, wa_every=at.wa_every(), **_common())


@bp.route("/crm/cadencias/atividade", methods=["GET", "POST"])
def crm_cadencia_atividade():
    """Janela de Nova atividade da cadência e de edição (id)."""
    _team_only()
    task_id = request.values.get("id", type=int)
    task = db.session.get(V2CadenceTask, task_id) or abort(404) if task_id else None
    if request.method == "POST":
        try:
            saved = cadencia.save(task, request.form, current_user.id)
        except at.Refused as refused:
            db.session.rollback()
            flash(str(refused), "error")
            return redirect(url_for("v2.crm_cadencia_atividade", id=task_id, pipeline=_pipeline(request.form.get("pipeline"))))
        flash(f"{saved.title}: atividade {'atualizada' if task_id else 'criada'}.", "success")
        return redirect(url_for("v2.crm_cadencias", pipeline=saved.funnel))
    after = db.session.get(V2CadenceTask, request.args.get("depois", type=int) or 0)
    pipe = task.funnel if task else after.funnel if after else _pipeline(request.args.get("pipeline"))
    return render_template("v2/cadencia_atividade.html", task=task, pipe=pipe, after=after, stage=request.args.get("etapa", ""),
                           cad=cadencia, others={k: [t for t in cadencia.tasks(k) if t.id != task_id] for k in cadencia.PIPELINES},
                           templates=at.templates(), choices=crm.team_choices(), **_common())


@bp.route("/crm/cadencias/atividade/<int:task_id>/situacao", methods=["POST"])
def crm_cadencia_situacao(task_id):
    _team_only()
    task = db.session.get(V2CadenceTask, task_id) or abort(404)
    try:
        cadencia.set_status(task, request.form.get("situacao", ""), current_user.id)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"{task.title}: {cadencia.STATUS[task.status].lower()}.", "success")
    return redirect(url_for("v2.crm_cadencias", pipeline=task.funnel))


@bp.route("/crm/cadencias/atividade/<int:task_id>/excluir", methods=["POST"])
def crm_cadencia_atividade_excluir(task_id):
    _team_only()
    task = db.session.get(V2CadenceTask, task_id) or abort(404)
    pipe = task.funnel
    try:
        cadencia.delete(task)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        flash("Atividade da cadência excluída. As que já foram criadas nos leads continuam.", "success")
    return redirect(url_for("v2.crm_cadencias", pipeline=pipe))


@bp.route("/crm/cadencias/mensagem/<int:template_id>", methods=["GET", "POST"])
def crm_cadencia_mensagem(template_id):
    """Janela para editar o texto da mensagem sem sair das Cadências (2.0.0-alfa.272)."""
    _team_only()
    template, pipe = db.session.get(V2Template, template_id) or abort(404), _pipeline(request.values.get("pipeline"))
    if request.method == "POST":
        try:
            at.save_template(template, request.form, current_user.id)
        except at.Refused as refused:
            db.session.rollback()
            flash(str(refused), "error")
            return redirect(url_for("v2.crm_cadencia_mensagem", template_id=template_id, pipeline=pipe))
        flash(f"Mensagem {template.title} salva.", "success")
        return redirect(url_for("v2.crm_cadencias", pipeline=pipe))
    uses = at.auto_uses().get(template.id, [])
    uses += [t.title for t in cadencia.tasks() if t.template_id == template.id and t.type in at.HAS_WA and t.title not in uses]
    return render_template("v2/cadencia_mensagem.html", template=template, pipe=pipe, uses=uses, variables=at.VARS, **_common())


@bp.route("/crm/cadencias/tentativa/<int:index>", methods=["GET", "POST"])
def crm_cadencia_tentativa(index):
    """Janela da T1 (0) e da T2 (1), que são do sistema: dá para mudar o tipo, o nome e a mensagem."""
    _team_only()
    default = at.default_cadence()
    steps = (default.steps if default else [])[:2]
    if index >= len(steps):
        abort(404)
    if request.method == "POST":
        try:
            step = at.save_attempt(index, request.form, current_user.id)
        except at.Refused as refused:
            flash(str(refused), "error")
            return redirect(url_for("v2.crm_cadencia_tentativa", index=index))
        flash(f"{step['title']}: atividade atualizada.", "success")
        return redirect(url_for("v2.crm_cadencias"))
    return render_template("v2/cadencia_tentativa.html", index=index, step=steps[index], templates=at.templates(), **_common())


@bp.route("/crm/cadencias/salvar", methods=["POST"])
def crm_cadencia_salvar():
    _team_only()
    cadence = db.session.get(V2Cadence, request.form.get("id", type=int) or 0)
    try:
        cadence = at.save_cadence(cadence, request.form, current_user.id)
    except at.Refused as refused:
        flash(str(refused), "error")
        return redirect(url_for("v2.crm_cadencias", **({"editar": cadence.id} if cadence else {"nova": 1})))
    flash(f"Cadência {cadence.name} salva.", "success")
    return redirect(url_for("v2.crm_cadencias"))


@bp.route("/crm/cadencias/<int:cadence_id>/excluir", methods=["POST"])
def crm_cadencia_excluir(cadence_id):
    _team_only()
    cadence = db.session.get(V2Cadence, cadence_id) or abort(404)
    try:
        at.delete_cadence(cadence)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        flash("Cadência excluída.", "success")
    return redirect(url_for("v2.crm_cadencias"))


@bp.route("/crm/cadencias/horario/<int:user_id>", methods=["POST"])
def crm_horario(user_id):
    _team_only()
    try:
        op = at.set_op(user_id, request.form.getlist("dia"), request.form.get("inicio", ""),
                       request.form.get("fim", ""), current_user.id)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        names = crm.people()
        who = names[user_id].display_name if user_id in names else "a pessoa"
        flash(f"Horário de {who} atualizado: {at.op_summary(op)}.", "success")
    return redirect(url_for("v2.crm_cadencias") + "#horario")


# ------------------------------------------------------------------ Mensagens

@bp.route("/crm/mensagens")
def crm_mensagens():
    template_id = request.args.get("editar", type=int)
    editing = db.session.get(V2Template, template_id) if template_id else None
    sdrs = crm.sdr_choices()
    links = at.message_links()
    return render_template("v2/crm_mensagens.html", templates=at.templates(), editing=editing, links=links,
                           uses=at.auto_uses(links),
                           new=request.args.get("nova") == "1", wa_every=at.wa_every(), choices=at.WA_CHOICES,
                           progress=at.wa_progress(sdrs) if crm.is_team() else [], template_vars=at.template_vars,
                           variables=at.VARS,
                           variations=at.variations, **_common())


@bp.route("/crm/mensagens/atividades", methods=["POST"])
def crm_mensagens_atividades():
    """Qual mensagem sai em cada atividade."""
    _team_only()
    at.save_slots(request.form, current_user.id)
    flash("Mensagem da atividade atualizada.", "success")
    return redirect(_safe_back(url_for("v2.crm_mensagens")))


@bp.route("/crm/mensagens/<int:template_id>/variacoes", methods=["GET", "POST"])
def crm_mensagem_variacoes(template_id):
    template = db.session.get(V2Template, template_id) or abort(404)
    if request.method == "POST":
        _team_only()
        total = at.renew_variations(template, current_user.id)
        flash(f"{total} variações novas em {template.title}.", "success")
        return redirect(url_for("v2.crm_mensagens"))
    return render_template("v2/mensagem_variacoes.html", template=template, items=at.variations(template), **_common())


@bp.route("/crm/mensagens/salvar", methods=["POST"])
def crm_mensagem_salvar():
    _team_only()
    template = db.session.get(V2Template, request.form.get("id", type=int) or 0)
    try:
        template = at.save_template(template, request.form, current_user.id)
    except at.Refused as refused:
        flash(str(refused), "error")
        return redirect(url_for("v2.crm_mensagens", **({"editar": template.id} if template else {"nova": 1})))
    flash(f"Mensagem {template.title} salva com {len(at.variations(template))} variações.", "success")
    return redirect(url_for("v2.crm_mensagens"))


@bp.route("/crm/mensagens/<int:template_id>/excluir", methods=["POST"])
def crm_mensagem_excluir(template_id):
    _team_only()
    template = db.session.get(V2Template, template_id) or abort(404)
    try:
        at.delete_template(template)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        flash("Mensagem excluída.", "success")
    return redirect(url_for("v2.crm_mensagens"))


@bp.route("/crm/mensagens/intensidade", methods=["POST"])
def crm_intensidade():
    _team_only()
    try:
        at.set_wa_every(request.form.get("tentativas"), current_user.id)
    except at.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Intensidade atualizada: 1 envio de WhatsApp a cada {at.wa_every()} tentativas da T2.", "success")
    return redirect(url_for("v2.crm_mensagens"))


# ------------------------------------------------------------------ Metas e KPI’s

def _metas_month() -> tuple[date, list[date], date]:
    """Hoje, os três meses da lista e o escolhido no endereço (sem ele, o atual)."""
    today = crm.now_br().date()
    months = [today.replace(day=1)]
    for _ in range(2):
        months.append((months[-1] - timedelta(days=1)).replace(day=1))
    try:
        month = datetime.strptime(request.args.get("mes", ""), "%Y-%m").date()
    except ValueError:
        month = months[0]
    return today, months, month if month in months else months[0]


@bp.route("/onboarding/metas")
def crm_onb_metas():
    """Metas e KPI’s do Onboarding (2.0.0-alfa.219), definidas em Liderança → Metas e KPI’s: o time vê todos os implantadores;
    cada implantador, só os próprios números."""
    from . import kpis
    from . import resultados as rs

    team, area = crm.is_team(), "onboarding"
    today, months, month = _metas_month()
    who = (request.args.get("pessoa", type=int) if team else current_user.id) or None
    views, period = kpis.load(month.year, area)[area], kpis.Period(month, today)
    people = kpis.people_of(area, views, month.month)
    goals = period.cards(views, f"u{who}" if who else None)
    cards = goals + period.measured(area, views, goals, f"u{who}" if who else None)
    return render_template("v2/crm_metas.html", role=area, people_list=[p["user"] for p in people if p["user"]], who=who, cols=[],
                           cards=cards, no_goal=not goals, table=None, totals={}, months=months, month=month,
                           people_table_data=period.table(area, views, people) if team and not who and len(people) > 1 else None,
                           month_names=rs.MONTHS, today=today, **_common())


@bp.route("/crm/metas")
def crm_metas():
    from . import kpis
    from . import resultados as rs

    team = crm.is_team()
    today, months, month = _metas_month()
    cfg = rs.config()
    # SDR ou closer: cada um tem a sua tela de metas no menu (grupos SDR e Closer, 2.0.0-alfa.22)
    # quem é SDR e closer (2.0.0-alfa.51) vê as metas de cada função pela tela dela (funcao no endereço)
    functions = crm.secoes.functions_of(current_user)
    asked = request.args.get("funcao")
    role = (asked if asked in rs.IND else "sdr") if team else \
        (asked if asked in ("sdr", "closer") and asked in functions
         else "closer" if "closer" in functions and "sdr" not in functions else "sdr")
    if request.args.get("funcao") == "operacao" and crm.secoes.can("gestao"):  # tela única em Liderança (alfa.169)
        return redirect(url_for("v2.block_tab", block="gestao", tab="metas", mes=request.args.get("mes") or None))
    # as metas e o que cada função vê se definem em Liderança → Metas e KPI’s
    people_list = crm.sdr_choices() if role == "sdr" else crm.closer_choices()
    who = (request.args.get("pessoa", type=int) if team else current_user.id) or None
    group = {who} if who else {u.id for u in people_list}
    vis = cfg["vis"][role]
    cols = [x for x in rs.IND[role] if team or vis.get(x["k"], True)]
    rows = rs.compute(role, group, month)
    shown_days = [d for d in rs.month_days(month) if d <= today]
    table = [(d, rows[d]) for d in shown_days
             if rs.is_business(d) or any((rows[d][x["k"]].d if x.get("pct") else rows[d][x["k"]]) for x in rs.IND[role])]
    # as metas do mês, da função inteira ou da pessoa escolhida (kpis.py)
    views, period = kpis.load(month.year, role)[role], kpis.Period(month, today)
    cards = period.cards(views, f"u{who}" if who else None)
    totals = {x["k"]: rs.total([r for _d, r in table], x["k"]) for x in cols}
    table_people = period.table(role, views, kpis.people_of(role, views, month.month)) \
        if team and not who and len(people_list) > 1 else None
    return render_template("v2/crm_metas.html", role=role, people_list=people_list, who=who, cols=cols,
                           cards=cards, no_goal=not cards, table=list(reversed(table)), totals=totals, people_table_data=table_people, months=months, month=month, month_names=rs.MONTHS,
                           today=today, fmt=rs.fmt, value_of=rs.value_of, weekdays=rs.WEEKDAYS, ind=rs.IND,
                           indk=rs.INDK, is_business=rs.is_business, **_common())


# ------------------------------------------------------------------ Configurações → Dados e integrações

@bp.route("/configuracoes/dados")
def data_integrations():
    from . import resultados  # noqa: F401

    counts = {"leads": V2Lead.query.count(), "atividades": V2Activity.query.count(),
              "reunioes": V2Meeting.query.count(), "mensagens": V2Template.query.count(),
              "cadencias": V2Cadence.query.count()}
    from . import cof_views, com_views

    return render_template("v2/dados_integracoes.html", counts=counts, com=com_views.quadro(),
                           calls_on=V2CallUser.query.filter_by(active=True).count(),
                           can_pipedrive=crm.secoes.can("integracao"), cof=cof_views.status(),
                           virada=cof_views.virada() if current_user.is_master else None,
                           email=cof_views.email_quadro() if current_user.is_master else None)


@bp.route("/configuracoes/dados/exportar")
def data_export():
    """Os dados do CRM da 2.0 em JSON (leads, atividades, reuniões, cadências e mensagens)."""
    import json

    from flask import Response

    def row(obj, cols):
        out = {}
        for col in cols:
            value = getattr(obj, col)
            out[col] = value.isoformat() if isinstance(value, (date, datetime)) else value
        return out

    lead_cols = ["id", "name", "phone", "email", "category", "origin", "sdr_id", "closer_id", "sdr_stage",
                 "sdr_stage_at", "sales_stage", "sales_stage_at", "lost_reason", "sales_lost_reason", "lead_base_id",
                 "created_at", "updated_at"]
    act_cols = ["id", "lead_id", "owner_id", "type", "title", "due_at", "kind", "meeting_id", "done", "cancelled",
                "done_at", "done_by", "result", "result_label", "note", "created_at", "wait_from", "replied_at", "no_wa_at"]
    meet_cols = ["id", "lead_id", "sdr_id", "closer_id", "starts_at", "mode", "rescheduled", "status", "created_at",
                 "result_at"]
    data = {"exportado_em": crm.now_br().isoformat(),
            "leads": [dict(row(l, lead_cols), dados=l.fields()) for l in V2Lead.query.order_by(V2Lead.id)],
            "atividades": [row(a, act_cols) for a in V2Activity.query.order_by(V2Activity.id)],
            "reunioes": [row(m, meet_cols) for m in V2Meeting.query.order_by(V2Meeting.id)],
            "cadencias": [{"id": c.id, "nome": c.name, "padrao": c.is_default, "passos": c.steps} for c in at.cadences()],
            "atividades_da_cadencia": [row(t, ["id", "funnel", "type", "title", "template_id", "owner_rule", "owner_id", "trigger",
                                               "stage", "after_id", "days", "business_days", "time_rule", "time_value", "status"]) for t in cadencia.tasks()],
            "mensagens": [{"id": t.id, "titulo": t.title, "texto": t.text} for t in at.templates()]}
    body = json.dumps(data, ensure_ascii=False, indent=1)
    name = f"bestpipe-dados-{crm.now_br():%Y-%m-%d}.json"
    return Response(body, mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})

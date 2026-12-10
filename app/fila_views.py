"""Tela Fila: a tela de trabalho do SDR (fila priorizada, meta do dia, Power Hour, registro em 1 clique)."""

from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from . import cadence, power_hours
from .call_metrics import call_stats
from .fila import build_queue
from .goals import build_panel, month_start, today_br
from .models import (
    CHANNELS,
    OUTCOMES,
    Activity,
    ActivityUpload,
    Contact,
    ContactOutcome,
    PipedriveActivity,
    PipedriveUser,
    PowerHour,
    db,
    utcnow,
)
from .pipedrive import brasilia_day_range_utc

bp = Blueprint("fila", __name__, url_prefix="/fila")
PAGE = 30
MANUAL_PREFIX = "manual:"


@bp.before_request
@login_required
def require_login():
    """Todos usam a fila; a cadência só o admin muda."""


def pd_user_of(user) -> PipedriveUser | None:
    """Usuário do Pipedrive da pessoa: o escolhido pelo admin ou, sem escolha, o de mesmo e-mail."""
    if user.pd_user_id:
        return db.session.get(PipedriveUser, user.pd_user_id)
    if user.email:
        return PipedriveUser.query.filter(func.lower(PipedriveUser.email) == user.email.lower()).first()
    return None


def golden_hours(owner_id: int | None, days: int = 30):
    """Atendimento por hora do SDR (ou do time) nos últimos `days` dias: o mesmo gráfico de golden hours da tela
    de Ligações. Enquanto não há registro de desempenho por Power Hour, é a melhor referência para escolher a faixa."""
    today = today_br()
    return call_stats(today - timedelta(days=days - 1), today, [owner_id] if owner_id else None)


@bp.route("")
def index():
    queue = build_queue()
    pd_user = pd_user_of(current_user)
    panel = build_panel(month_start(today_br()))
    plan = next((s for s in panel.sdrs if pd_user and s.owner_id == pd_user.id), None)
    shown = max(PAGE, request.args.get("mostrar", PAGE, type=int))
    return render_template(
        "fila.html", queue=queue, items=queue.items[:shown], shown=shown, pd_user=pd_user, plan=plan,
        panel=panel, golden=golden_hours(pd_user.id if pd_user else None), outcomes=OUTCOMES,
        power=power_hours.summary([pd_user.id] if pd_user else None), running=_running(),
        channels=CHANNELS, cadence_steps=cadence.steps(), today=queue.today,
    )


def _running():
    """Bloco do usuário rodando agora (para o cronômetro continuar em outro aparelho)."""
    block = (PowerHour.query.filter(PowerHour.user_id == current_user.id, PowerHour.ended_at.is_(None),
                                    PowerHour.started_at > utcnow() - PowerHour.BLOCK)
             .order_by(PowerHour.started_at.desc()).first())
    return block.started_at.isoformat() + "Z" if block else ""


@bp.route("/power-hour/iniciar", methods=["POST"])
def power_hour_start():
    pd_user = pd_user_of(current_user)
    block = power_hours.start(current_user.id, pd_user.id if pd_user else None)
    return jsonify(id=block.id, started_at=block.started_at.isoformat() + "Z")


@bp.route("/power-hour/encerrar", methods=["POST"])
def power_hour_stop():
    block = power_hours.stop(current_user.id)
    return jsonify(ok=True, id=block.id if block else None)


def _back():
    anchor = request.form.get("ancora", "")
    return redirect(url_for("fila.index", mostrar=request.form.get("mostrar", PAGE)) + (f"#{anchor}" if anchor else ""))


@bp.route("/registrar", methods=["POST"])
def register_outcome():
    phone = request.form.get("phone", "")
    outcome = request.form.get("outcome", "")
    contact = Contact.query.filter_by(phone=phone).first()
    if contact is None or outcome not in OUTCOMES:
        flash("Escolha o resultado do contato.", "error")
        return _back()
    callback = None
    if outcome == "retornar":
        try:
            callback = datetime.strptime(request.form.get("data", ""), "%Y-%m-%d").date()
        except ValueError:
            flash("Informe a data do retorno.", "error")
            return _back()
    note = " ".join(request.form.get("obs", "").split())[:255] or None
    db.session.add(ContactOutcome(phone=phone, base_id=request.form.get("base_id", type=int), user_id=current_user.id,
                                  outcome=outcome, note=note, callback_on=callback))
    db.session.commit()
    text = OUTCOMES[outcome] if outcome != "retornar" else f"Retornar em {callback:%d/%m/%Y}"
    flash(f"{contact.full_name}: {text}.", "success")
    return _back()


def _manual_upload(channel: str) -> ActivityUpload:
    file_hash = f"{MANUAL_PREFIX}{current_user.id}:{channel}"
    upload = ActivityUpload.query.filter_by(file_hash=file_hash).first()
    if upload is None:
        upload = ActivityUpload(channel=channel, filename=f"Registro manual na fila ({current_user.display_name})",
                                file_hash=file_hash, uploaded_by_id=current_user.id)
        db.session.add(upload)
        db.session.flush()
    return upload


@bp.route("/toque", methods=["POST"])
def register_touch():
    """Toque feito fora do Pipedrive (WhatsApp ou e-mail) em 1 clique: conta nas bases como atividade."""
    phone = request.form.get("phone", "")
    channel = request.form.get("canal", "")
    contact = Contact.query.filter_by(phone=phone).first()
    if contact is None or channel not in CHANNELS:
        abort(400)
    upload = _manual_upload(channel)
    upload.total_rows += 1
    upload.valid_rows += 1
    db.session.add(Activity(upload_id=upload.id, channel=channel, phone=phone,
                            email=contact.email if channel == "email" else None, contact_date=today_br()))
    db.session.commit()
    flash(f"{CHANNELS[channel]} para {contact.full_name} registrado.", "success")
    return _back()


@bp.route("/progresso.json")
def progress():
    """Ligações de hoje do SDR e as feitas desde o início do Power Hour (para o cronômetro)."""
    pd_user = pd_user_of(current_user)
    begin, finish = brasilia_day_range_utc(today_br(), today_br())
    query = PipedriveActivity.query.filter(PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
                                           PipedriveActivity.redial.is_(False),
                                           PipedriveActivity.occurred_at >= begin,
                                           PipedriveActivity.occurred_at < finish)
    if pd_user:
        query = query.filter(PipedriveActivity.owner_id == pd_user.id)
    since = None
    try:  # o navegador manda o início do bloco em UTC ("...Z")
        parsed = datetime.fromisoformat(request.args.get("desde", "").replace("Z", "+00:00"))
        since = parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
    except ValueError:
        since = None
    total = query.count()
    in_block = query.filter(PipedriveActivity.occurred_at >= since).count() if since else 0
    outcomes = ContactOutcome.query.filter(ContactOutcome.user_id == current_user.id,
                                           ContactOutcome.created_at >= begin).count()
    return jsonify(calls_today=total, calls_in_block=in_block, outcomes_today=outcomes,
                   server_time=utcnow().isoformat())


@bp.route("/cadencia", methods=["POST"])
def save_cadence():
    if not current_user.is_admin:
        abort(403)
    channels = request.form.getlist("canal")
    waits = request.form.getlist("espera")
    try:
        cadence.save([(c, int(w or 0)) for c, w in zip(channels, waits) if c])
    except ValueError as exc:
        flash(str(exc) if "cadência" in str(exc) else "Os dias de espera precisam ser números inteiros.", "error")
        return redirect(url_for("fila.index") + "#cadencia")
    db.session.commit()
    flash("Cadência salva. A fila e a prioridade já seguem a nova sequência.", "success")
    return redirect(url_for("fila.index") + "#cadencia")


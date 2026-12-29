"""Integração com o Pipedrive: webhook, conferência diária e tela de configuração (admin)."""

import hmac
import os
import time
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import case, func, select

from .models import (
    CALL_RESULTS,
    RULE_RESULTS,
    CHANNELS,
    AppSetting,
    CallTitleRule,
    DealStageChange,
    PipedriveActivity,
    PipedriveActivityType,
    PipedriveDeal,
    PipedriveEvent,
    PipedrivePerson,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    db,
    utcnow,
)
from .normalize import BRASILIA_OFFSET
from .permissions import admin_required
from .pipeline import closer_pipeline
from .pipedrive import (
    PipedriveAPIError,
    _api_get,
    upsert_activity,
    api_token,
    clear_all,
    clear_period,
    daily_sync,
    events_keep_days,
    model_label,
    title_model,
    ANSWERED_SECONDS_KEY,
    answered_seconds,
    fetch_deal_histories,
    ensure_defaults,
    fetch_missing_persons,
    phones_reread,
    reread_phones,
    handle_webhook,
    MILESTONES,
    import_activities,
    import_deals,
    import_pipelines_and_stages,
    import_users_and_types,
    milestone_stage,
    mirror_range,
    process_event,
    reclassify_all,
    DURATION_FORMATS,
    MEETING_TYPE,
    TOUCH_PREFIX_KEY,
    touch_prefix,
    duration_format,
    read_duration,
    reread_durations,
)

bp = Blueprint("integrations", __name__)


def webhook_secret() -> str:
    return os.environ.get("PIPEDRIVE_WEBHOOK_SECRET", "").strip()


def _same(a: str | None, b: str) -> bool:
    return bool(a) and hmac.compare_digest(a.encode(), b.encode())


# ------------------------------------------------------------------ webhook

REFUSED_KEY = "webhook.recusado"


def _remember_refused(reason: str) -> None:
    """Guarda a última mensagem recusada (no máximo uma gravação por minuto), para a tela Integração."""
    last = AppSetting.get(REFUSED_KEY)
    try:
        if last and utcnow() - datetime.fromisoformat(last.split("|")[0]) < timedelta(minutes=1):
            return
    except ValueError:
        pass
    AppSetting.put(REFUSED_KEY, f"{utcnow().isoformat(timespec='seconds')}|{reason}")
    db.session.commit()


def last_refused() -> dict | None:
    value = AppSetting.get(REFUSED_KEY)
    if not value or "|" not in value:
        return None
    when, reason = value.split("|", 1)
    try:
        return {"when": datetime.fromisoformat(when), "reason": reason}
    except ValueError:
        return None


@bp.route("/webhooks/pipedrive", methods=["POST"])
def pipedrive_webhook():
    """Recebe as mensagens do Pipedrive, autenticadas por usuário/senha HTTP (senha = segredo).

    O segredo não é aceito no endereço (?token=): links ficam em logs e históricos.
    """
    secret = webhook_secret()
    if not secret:
        return jsonify(ok=False, error="webhook não configurado"), 503
    auth = request.authorization
    if not (auth and _same((auth.password or "").strip(), secret)):
        if not auth:
            reason = "chegou sem usuário/senha HTTP"
        else:
            # só tamanhos, nunca o valor: mostra se chegou outra coisa (ex.: senha preenchida pelo navegador)
            got = (auth.password or "").strip()
            reason = (f"senha HTTP diferente da PIPEDRIVE_WEBHOOK_SECRET (chegou uma senha de {len(got)} caractere(s); "
                      f"o segredo tem {len(secret)}{'; o segredo apareceu no campo de usuário' if _same((auth.username or '').strip(), secret) else ''})")
        _remember_refused(reason)
        return jsonify(ok=False, error="não autorizado"), 401
    event = handle_webhook(request.get_data() or b"")
    # Sempre 200: o Pipedrive desliga webhooks que falham muito. O erro fica no log do evento.
    return jsonify(ok=True, processed=event.processed)


@bp.route("/webhooks/api4com/<key>", methods=["POST"])
def api4com_webhook(key):
    """Aviso de ligação atendida ou terminada (v2/telefonia.py). A API4COM não assina o aviso nem manda cabeçalho nosso:
    o que o autentica é a chave aleatória do endereço, uma por pessoa, trocada a cada conexão."""
    from .v2 import telefonia

    if request.content_length is None or request.content_length > 64_000:
        return jsonify(ok=False), 413
    known = telefonia.receive(key, request.get_json(force=True, silent=True))
    if known is None:
        return jsonify(ok=False), 404
    return jsonify(ok=True)


# --------------------------------------------------------- conferência diária

@bp.route("/tarefas/ligacoes", methods=["GET", "POST"])
def api4com_cron():
    """Agendador da Vercel: traz as ligações de todos os conectados (Authorization: Bearer CRON_SECRET)."""
    from .v2 import telefonia

    cron_secret = os.environ.get("CRON_SECRET", "").strip()
    header = request.headers.get("Authorization", "")
    if not (cron_secret and _same(header.removeprefix("Bearer ").strip(), cron_secret)):
        abort(401)
    return jsonify(ok=True, **telefonia.sync_all())


@bp.route("/tarefas/pipedrive", methods=["GET", "POST"])
def pipedrive_cron():
    """Chamado pelo agendador da Vercel (Authorization: Bearer CRON_SECRET)."""
    cron_secret = os.environ.get("CRON_SECRET", "").strip()
    header = request.headers.get("Authorization", "")
    allowed = cron_secret and _same(header.removeprefix("Bearer ").strip(), cron_secret)
    if not allowed and not (current_user.is_authenticated and current_user.is_admin):
        abort(401)
    try:
        result = daily_sync()
        from .alerts import refresh
        refresh(force=True)  # o sino amanhece com os alertas do dia
    except PipedriveAPIError as exc:
        return jsonify(ok=False, error=str(exc)), 502
    return jsonify(ok=True, **result)


# ------------------------------------------------------ tela de integração

admin = Blueprint("integration_admin", __name__, url_prefix="/integracao")


@admin.before_request
@login_required
@admin_required
def require_admin():
    """Configuração da integração: só administradores."""


@admin.route("")
def index():
    ensure_defaults()
    db.session.commit()
    secret = webhook_secret()
    webhook_url = url_for("integrations.pipedrive_webhook", _external=True) if secret else None
    last_event = PipedriveEvent.query.order_by(PipedriveEvent.received_at.desc()).first()
    since = utcnow() - timedelta(days=1)
    unclassified = unclassified_breakdown()
    type_counts = dict(db.session.execute(
        select(PipedriveActivity.type, func.count()).group_by(PipedriveActivity.type)).all())
    title_rows = title_table()
    durations = db.session.execute(
        select(PipedriveActivity.duration_raw, func.count())
        .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.result == "atendida")
        .group_by(PipedriveActivity.duration_raw).order_by(func.count().desc()).limit(8)).all()
    stages = PipedriveStage.query.order_by(PipedriveStage.pipeline_id, PipedriveStage.order_nr).all()
    pipelines = []
    for pipeline in PipedrivePipeline.query.order_by(PipedrivePipeline.id):
        own = [stage for stage in stages if stage.pipeline_id == pipeline.id]
        if own:
            pipelines.append((pipeline, own))
    stage_counts = dict(db.session.execute(
        select(PipedriveDeal.stage_id, func.count()).where(PipedriveDeal.status == "open")
        .group_by(PipedriveDeal.stage_id)).all())
    return render_template(
        "integration.html",
        webhook_url=webhook_url,
        has_secret=bool(secret),
        has_token=bool(api_token()),
        has_cron=bool(os.environ.get("CRON_SECRET", "").strip()),
        last_event=last_event,
        by_entity=last_by_entity(),
        refused=last_refused(),
        events_24h=PipedriveEvent.query.filter(PipedriveEvent.received_at >= since).count(),
        errors=PipedriveEvent.query.filter(PipedriveEvent.error.isnot(None))
        .order_by(PipedriveEvent.received_at.desc()).limit(10).all(),
        error_count=PipedriveEvent.query.filter(PipedriveEvent.error.isnot(None)).count(),
        activity_count=PipedriveActivity.query.count(),
        call_count=PipedriveActivity.query.filter_by(channel="ligacao").count(),
        person_count=PipedrivePerson.query.count(),
        phones_reread=phones_reread(),
        missing_persons=db.session.query(PipedriveActivity.person_id)
        .filter(PipedriveActivity.person_id.isnot(None),
                PipedriveActivity.person_id.notin_(select(PipedrivePerson.id))).distinct().count(),
        types=PipedriveActivityType.query.order_by(PipedriveActivityType.name).all(),
        type_counts=type_counts,
        rules=CallTitleRule.query.order_by(CallTitleRule.priority, CallTitleRule.id).all(),
        unclassified=unclassified,
        title_rows=title_rows,
        call_results=RULE_RESULTS,
        channels=CHANNELS,
        offset_hours=int(BRASILIA_OFFSET.total_seconds() // 3600),
        mirror_first=mirror_range()[0],
        mirror_last=mirror_range()[1],
        today=(utcnow() + BRASILIA_OFFSET).date(),
        pipelines=pipelines,
        stage_counts=stage_counts,
        milestone_labels={key: label for key, (label, _) in MILESTONES.items()},
        milestones={key: milestone_stage(key) for key in MILESTONES},
        closer=closer_pipeline(),
        deal_count=PipedriveDeal.query.count(),
        durations=durations,
        note_samples=PipedriveActivity.query.filter(
            PipedriveActivity.channel == "ligacao", PipedriveActivity.note_excerpt.isnot(None))
        .order_by(PipedriveActivity.occurred_at.desc()).limit(5).all(),
        with_seconds=PipedriveActivity.query.filter(PipedriveActivity.channel == "ligacao",
                                                    PipedriveActivity.duration_raw.like("nota:%")).count(),
        duration_formats=DURATION_FORMATS,
        current_duration_format=duration_format(),
        read_duration=read_duration,
        sdr_today=sdr_today(_chosen_day()),
        log_days=events_keep_days(),
        answered_limit=answered_seconds(),
        answered_by_duration=PipedriveActivity.query.filter(
            PipedriveActivity.channel == "ligacao", PipedriveActivity.result == "atendida",
            PipedriveActivity.duration_seconds >= max(answered_seconds(), 1),
            PipedriveActivity.duration_seconds < 120).count() if answered_seconds() else 0,
        event_count=PipedriveEvent.query.count(),
        sdr_day=_chosen_day(),
        touch_prefix=touch_prefix(),
        touch_counts=dict(db.session.execute(
            select(PipedriveActivity.touch_number, func.count()).where(PipedriveActivity.touch_number.isnot(None))
            .group_by(PipedriveActivity.touch_number)).all()),
        meeting_type=MEETING_TYPE,
        history_missing=PipedriveDeal.query.filter(PipedriveDeal.history_at.is_(None)).count(),
        change_count=DealStageChange.query.count(),
    )


@admin.route("/tipos", methods=["POST"])
def save_types():
    for activity_type in PipedriveActivityType.query.all():
        value = request.form.get(f"channel_{activity_type.key}")
        if value is not None:
            activity_type.channel = value if value in CHANNELS or value == MEETING_TYPE else None
    db.session.commit()
    count = reclassify_all()
    flash(f"Tipos salvos. {count} atividade(s) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#tipos")


@admin.route("/regras", methods=["POST"])
def add_rule():
    contains = " ".join(request.form.get("contains", "").split())[:120]
    result = request.form.get("result", "")
    if not contains or result not in RULE_RESULTS:
        flash("Informe o texto do título e o resultado.", "error")
        return redirect(url_for("integration_admin.index") + "#titulos")
    priority = request.form.get("priority", type=int) or 30
    db.session.add(CallTitleRule(contains=contains, result=result, priority=priority))
    db.session.commit()
    count = reclassify_all()
    flash(f"Regra \"{contains}\" → {RULE_RESULTS[result]} criada. {count} atividade(s) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#titulos")


FIX_PRIORITY = 1  # correção de um título específico: vale antes de qualquer regra


def _person_names(ids) -> dict[int, str]:
    ids = [i for i in set(ids) if i]
    names: dict[int, str] = {}
    for chunk in range(0, len(ids), 900):
        names.update(db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name)
                                        .where(PipedrivePerson.id.in_(ids[chunk:chunk + 900]))).all())
    return names


def _model_row(rows: dict, subject: str | None, person_name: str | None) -> dict:
    """Linha do modelo do título (agrupa "Ligar para Ana" e "Ligar para João")."""
    model = title_model(subject or "", person_name)
    row = rows.get(model)
    if row is None:
        row = rows[model] = {"model": model, "subject": subject or "", "subjects": set(), "count": 0}
    row["subjects"].add(subject or "")
    return row


def _finish_model_row(row: dict) -> dict:
    variable = "{" in row["model"]
    # campo do formulário: o modelo quando há parte variável; senão o próprio título (correção exata)
    row["key"] = row["model"] if variable else row["subject"]
    row["label"] = model_label(row["model"]) if variable else (row["subject"] or "(sem título)")
    row["variations"] = len(row.pop("subjects"))
    # busca no histórico: o título inteiro, ou as palavras antes da parte variável
    fixed_words = len(row["model"].split("{")[0].split())
    row["search"] = row["subject"] if row["variations"] == 1 or not variable else " ".join(
        row["subject"].split()[:fixed_words])
    return row


ENTITY_LABELS = {"activity": "Atividades", "deal": "Negócios", "person": "Pessoas", "user": "Usuários"}


def last_by_entity() -> list[dict]:
    """Última mensagem recebida de cada objeto do webhook (atividade, negócio, pessoa, usuário): mostra
    quando um dos webhooks do Pipedrive parou de mandar."""
    since = utcnow() - timedelta(days=1)
    found = {entity: (last, total) for entity, last, total in db.session.execute(
        select(PipedriveEvent.entity, func.max(PipedriveEvent.received_at),
               func.sum(case((PipedriveEvent.received_at >= since, 1), else_=0)))
        .group_by(PipedriveEvent.entity))}
    from .pipedrive import SEEN_KEY
    rows = []
    for key, label in ENTITY_LABELS.items():
        last, total = found.get(key, (None, 0))
        seen = AppSetting.get(SEEN_KEY + key)  # alterações sem efeito também mostram que o webhook está vivo
        if seen:
            try:
                last = max(filter(None, (last, datetime.fromisoformat(seen))))
            except ValueError:
                pass
        hours = (utcnow() - last).total_seconds() / 3600 if last else None
        rows.append({"key": key, "label": label, "last": last, "today": int(total or 0),
                     "stale": key in ("activity", "deal") and (hours is None or hours > 4)})
    return rows


def unclassified_breakdown(limit: int = 20) -> dict:
    """De onde vêm as ligações "sem classificação": por modelo de título, com tipo, SDRs, quantas têm
    duração (vieram da telefonia) e a causa provável de cada um."""
    base = (PipedriveActivity.channel == "ligacao", PipedriveActivity.result == "sem_classificacao")
    total = db.session.scalar(select(func.count()).where(*base)) or 0
    calls = db.session.scalar(select(func.count()).where(PipedriveActivity.channel == "ligacao")) or 0
    if not total:
        return {"total": 0, "calls": calls, "rows": [], "owners": [], "manual": 0, "phone": 0}
    timed_flag = case((func.coalesce(PipedriveActivity.duration_seconds, 0) > 0, 1), else_=0)
    found = db.session.execute(
        select(PipedriveActivity.subject, PipedriveActivity.person_id, PipedriveActivity.owner_id,
               PipedriveActivity.type, timed_flag, func.count())
        .where(*base).group_by(PipedriveActivity.subject, PipedriveActivity.person_id, PipedriveActivity.owner_id,
                               PipedriveActivity.type, timed_flag)).all()
    people = _person_names(r[1] for r in found)
    type_names = {t.key: t.name for t in PipedriveActivityType.query}
    rows: dict = {}
    for subject, person_id, owner_id, type_key, timed, count in found:
        row = _model_row(rows, subject, people.get(person_id))
        row["count"] += count
        row["timed"] = row.get("timed", 0) + (count if timed else 0)
        row.setdefault("owner_ids", set()).add(owner_id)
        row.setdefault("type_set", set()).add(type_names.get(type_key, type_key or "?"))
    result = sorted(rows.values(), key=lambda r: -r["count"])[:limit]
    for row in result:
        _finish_model_row(row)
        row["owners"] = len(row.pop("owner_ids"))
        row["types"] = ", ".join(sorted(row.pop("type_set")))
        # telefonia grava duração; atividade criada e concluída à mão não tem
        row["cause"] = "telefonia" if row["timed"] * 2 >= row["count"] else "manual"
    users = {u.id: u.name for u in PipedriveUser.query}
    owners = [{"id": owner_id, "name": users.get(owner_id) or ("Sem dono" if owner_id is None else f"Usuário {owner_id}"),
               "count": count}
              for owner_id, count in db.session.execute(
                  select(PipedriveActivity.owner_id, func.count()).where(*base)
                  .group_by(PipedriveActivity.owner_id).order_by(func.count().desc()))]
    phone = db.session.scalar(select(func.count()).where(*base, PipedriveActivity.duration_seconds > 0)) or 0
    return {"total": total, "calls": calls, "rows": result, "owners": owners, "phone": phone, "manual": total - phone}


def title_table(limit: int = 60, days: int = 180) -> list[dict]:
    """Modelos de título de ligação mais comuns (últimos `days` dias) e os corrigidos à mão, com a
    leitura atual de cada um."""
    fixes = {r.contains: r.result for r in CallTitleRule.query.filter_by(priority=FIX_PRIORITY)}
    since = utcnow() - timedelta(days=days)
    found = db.session.execute(
        select(PipedriveActivity.subject, PipedriveActivity.person_id, PipedriveActivity.result, func.count())
        .where(PipedriveActivity.channel == "ligacao", PipedriveActivity.occurred_at >= since)
        .group_by(PipedriveActivity.subject, PipedriveActivity.person_id, PipedriveActivity.result)).all()
    people = _person_names(r[1] for r in found)
    rows: dict = {}
    for subject, person_id, result, count in found:
        row = _model_row(rows, subject, people.get(person_id))
        row["count"] += count
        row.setdefault("results", {})
        row["results"][result] = row["results"].get(result, 0) + count
    result = sorted(rows.values(), key=lambda r: -r["count"])[:limit]
    for row in result:
        _finish_model_row(row)
        row["result"] = max(row.pop("results").items(), key=lambda kv: kv[1])[0]
    keys = {r["key"] for r in result}
    for contains, fixed in fixes.items():
        if contains not in keys:
            variable = "{" in contains
            count = 0 if variable else PipedriveActivity.query.filter(PipedriveActivity.subject == contains).count()
            result.append({"model": contains, "key": contains, "subject": contains, "count": count, "result": fixed,
                           "label": model_label(contains) if variable else contains, "variations": 1})
    for row in result:
        row["fix"] = fixes.get(" ".join(row["key"].split())[:120])
    return result


def _set_title_fix(subject: str, result: str | None) -> None:
    """Correção de um título exato; result None remove a correção (volta a valer as regras)."""
    rule = CallTitleRule.query.filter_by(contains=subject, priority=FIX_PRIORITY).first()
    if result is None:
        if rule:
            db.session.delete(rule)
        return
    if rule is None:
        rule = CallTitleRule(contains=subject, priority=FIX_PRIORITY)
        db.session.add(rule)
    rule.result = result
    rule.exact = True


def _subjects_like(*titles: str) -> list[str]:
    """Títulos gravados iguais a estes, ignorando espaços repetidos (a correção vale para todos)."""
    wanted = {" ".join(t.split()).lower() for t in titles}
    found = [s for (s,) in db.session.query(PipedriveActivity.subject)
             .filter(func.lower(PipedriveActivity.subject).in_(list(wanted))).distinct()]
    return found + list(titles)


@admin.route("/titulos/massa", methods=["POST"])
def bulk_titles():
    """Salva de uma vez a leitura de vários títulos e recalcula só as atividades desses títulos."""
    back = "#sem-classificacao" if request.form.get("voltar") == "sem-classificacao" else "#titulos"
    changed = []
    for key, original in request.form.items():
        if not key.startswith("titulo_"):
            continue
        index = key.removeprefix("titulo_")
        new = request.form.get(f"leitura_{index}", "")
        old = request.form.get(f"atual_{index}", "")
        if new == old or (new and new not in RULE_RESULTS):
            continue
        subject = " ".join(original.split())[:120]
        if subject:
            _set_title_fix(subject, new or None)
            changed.append(subject)
    if not changed:
        flash("Nenhum título mudou.", "success")
        return redirect(url_for("integration_admin.index") + back)
    db.session.commit()
    # modelo com parte variável ({pessoa}, {n}) pega vários títulos: relê tudo
    count = (reclassify_all() if any("{" in c for c in changed)
             else reclassify_all(subjects=_subjects_like(*changed)))
    flash(f"{len(changed)} título(s) salvos. {count} atividade(s) recalculadas (só as desses títulos).", "success")
    return redirect(url_for("integration_admin.index") + back)


@admin.route("/titulos/corrigir", methods=["POST"])
def fix_title():
    """Corrige a leitura de um título: cria (ou troca) uma regra com o título inteiro."""
    subject = " ".join(request.form.get("subject", "").split())[:120]
    result = request.form.get("result", "")
    if not subject or result not in RULE_RESULTS:
        flash("Escolha como o título deve ser lido.", "error")
        return redirect(url_for("integration_admin.index") + "#titulos")
    _set_title_fix(subject, result)
    db.session.commit()
    count = reclassify_all(subjects=_subjects_like(subject))
    flash(f"\"{subject}\" agora é lido como {RULE_RESULTS[result]}. {count} atividade(s) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#titulos")


@admin.route("/regras/<int:rule_id>/excluir", methods=["POST"])
def delete_rule(rule_id):
    rule = db.session.get(CallTitleRule, rule_id) or abort(404)
    db.session.delete(rule)
    db.session.commit()
    count = reclassify_all()
    flash(f"Regra excluída. {count} atividade(s) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#titulos")


ALL_HISTORY_START = date(2000, 1, 1)


def _import_range(form) -> tuple[date, date, str]:
    """Período da importação: últimos N dias, de/até ou tudo. Devolve (início, fim, descrição)."""
    today = (utcnow() + BRASILIA_OFFSET).date()
    mode = form.get("modo", "dias")
    if mode == "tudo":
        return ALL_HISTORY_START, today, "todo o histórico"
    if mode == "periodo":
        try:
            start = datetime.strptime(form.get("de", ""), "%Y-%m-%d").date()
            end = datetime.strptime(form.get("ate", ""), "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("Informe as datas do período a importar.") from None
        start, end = min(start, end), max(start, end)
        return start, min(end, today), f"{start:%d/%m/%Y} a {min(end, today):%d/%m/%Y}"
    days = max(1, min(form.get("days", 30, type=int), 3650))
    return today - timedelta(days=days), today, f"últimos {days} dias"


@admin.route("/importar", methods=["POST"])
def import_history():
    start = request.form.get("start", 0, type=int)
    try:
        start_date, end_date, label = _import_range(request.form)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("integration_admin.index") + "#historico")
    try:
        if start == 0:
            import_users_and_types()
        result = import_activities(start_date, end_date, start=start)
    except PipedriveAPIError as exc:
        flash(str(exc), "error")
        return redirect(url_for("integration_admin.index") + "#historico")
    if result["next_start"]:
        flash(f"{result['imported']} atividade(s) importadas. Ainda há mais: clique em \"Continuar importação\".",
              "success")
        return redirect(url_for("integration_admin.index", continuar=result["next_start"], modo="periodo",
                                de=start_date.isoformat(), ate=end_date.isoformat()) + "#historico")
    flash(f"Histórico importado ({label}): {result['imported']} atividade(s). "
          "Agora busque os telefones para ligar as atividades às bases.", "success")
    return redirect(url_for("integration_admin.index") + "#historico")


@admin.route("/toques", methods=["POST"])
def save_touch_prefix():
    prefix = " ".join(request.form.get("prefixo", "").split())[:10]
    AppSetting.put(TOUCH_PREFIX_KEY, prefix or "-")
    db.session.commit()
    count = reclassify_all()
    flash((f"Títulos \"{prefix}1\", \"{prefix}2\"… agora são toques da cadência. " if prefix else
           "Toques pelo título desligados. ") + f"{count} atividade(s) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#toques")


@admin.route("/log", methods=["POST"])
def save_log_retention():
    from .pipedrive import EVENTS_KEEP_KEY, purge_old_events

    days = request.form.get("dias", type=int)
    if days is None or days < 0 or days > 3650:
        flash("Informe quantos dias guardar (0 = nunca apagar).", "error")
        return redirect(url_for("integration_admin.index") + "#limpeza")
    AppSetting.put(EVENTS_KEEP_KEY, days)
    db.session.commit()
    removed = purge_old_events(days)
    flash((f"Log guardado por {days} dias. {removed} mensagem(ns) antiga(s) apagada(s) agora; "
           "a conferência diária apaga as próximas sozinha.") if days else "Log guardado para sempre.", "success")
    return redirect(url_for("integration_admin.index") + "#limpeza")


@admin.route("/duracao", methods=["POST"])
def save_duration_format():
    fmt = request.form.get("formato", "")
    if fmt not in DURATION_FORMATS:
        flash("Escolha o formato da duração.", "error")
        return redirect(url_for("integration_admin.index") + "#duracao")
    AppSetting.put("ligacao.formato_duracao", fmt)
    db.session.commit()
    count = reread_durations()
    reclassify_all()  # a duração decide "atendida" a partir do limite
    flash(f"Duração relida como {DURATION_FORMATS[fmt].split(' (')[0]}: {count} ligação(ões) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#duracao")


@admin.route("/atendida", methods=["POST"])
def save_answered_seconds():
    """Tempo falado a partir do qual a ligação conta como atendida."""
    raw = request.form.get("segundos", "").strip()
    if not raw.isdigit() or int(raw) > 3600:
        flash("Informe os segundos (0 a 3600).", "error")
        return redirect(url_for("integration_admin.index") + "#duracao")
    AppSetting.put(ANSWERED_SECONDS_KEY, int(raw))
    db.session.commit()
    count = reclassify_all()
    label = "desligado" if raw == "0" else f"{int(raw)} segundos"
    flash(f"Limite de atendida: {label}. {count} ligação(ões) recalculadas.", "success")
    return redirect(url_for("integration_admin.index") + "#duracao")


def _chosen_day() -> date:
    today = (utcnow() + BRASILIA_OFFSET).date()
    try:
        return min(datetime.strptime(request.values.get("dia", ""), "%Y-%m-%d").date(), today)
    except ValueError:
        return today


def sdr_today(day: date | None = None) -> list[dict]:
    """Atividades do dia de cada usuário do Pipedrive, como chegaram ao espelho (diagnóstico)."""
    day = day or (utcnow() + BRASILIA_OFFSET).date()
    begin = datetime.combine(day, datetime.min.time()) - BRASILIA_OFFSET
    finish = begin + timedelta(days=1)
    rows = {}
    for owner_id, done, channel, result, redial, count, last in db.session.execute(
            select(PipedriveActivity.owner_id, PipedriveActivity.done, PipedriveActivity.channel,
                   PipedriveActivity.result, PipedriveActivity.redial, func.count(),
                   func.max(PipedriveActivity.update_time))
            .where(PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)
            .group_by(PipedriveActivity.owner_id, PipedriveActivity.done, PipedriveActivity.channel,
                      PipedriveActivity.result, PipedriveActivity.redial)):
        row = rows.setdefault(owner_id, {"owner_id": owner_id, "total": 0, "calls": 0, "open": 0, "ignored": 0,
                                         "unclassified": 0, "redials": 0, "last": None})
        row["total"] += count
        if not done:
            row["open"] += count
        elif channel == "ligacao" and redial:
            row["redials"] += count  # rediscagem em até 2 min: não conta como ligação
        elif channel == "ligacao":
            row["calls"] += count
            if result == "sem_classificacao":
                row["unclassified"] += count
        elif channel is None:
            row["ignored"] += count
        if last and (row["last"] is None or last > row["last"]):
            row["last"] = last
    users = PipedriveUser.query.order_by(PipedriveUser.name).all()
    result = []
    for user in users:
        if not user.is_sdr and user.id not in rows:
            continue  # quem não é SDR só aparece se teve atividade no dia
        row = rows.pop(user.id, {"owner_id": user.id, "total": 0, "calls": 0, "open": 0, "ignored": 0,
                                 "unclassified": 0, "redials": 0, "last": None})
        row["name"] = user.name or f"Usuário {user.id}"
        result.append(row)
    for row in rows.values():
        row["name"] = "Sem dono" if row["owner_id"] is None else f"Usuário {row['owner_id']}"
        result.append(row)
    return result


@admin.route("/sdr/<int:owner_id>/conferir", methods=["POST"])
def check_sdr_today(owner_id):
    """Busca no Pipedrive as atividades do dia do usuário e traz o que faltar no espelho."""
    today = _chosen_day()
    try:
        # a data final não entra na busca do Pipedrive: até o dia seguinte para trazer o dia escolhido
        body = _api_get("/activities", {"user_id": owner_id, "start_date": today.isoformat(),
                                        "end_date": (today + timedelta(days=1)).isoformat(), "limit": 500})
    except PipedriveAPIError as exc:
        flash(str(exc), "error")
        return redirect(url_for("integration_admin.index") + "#sdr-hoje")
    items = body.get("data") or []
    missing = [a for a in items if not db.session.get(PipedriveActivity, int(a.get("id") or 0))]
    for data in items:
        upsert_activity(data)
    db.session.commit()
    done = sum(1 for a in items if a.get("done"))
    types = sorted({str(a.get("type")) for a in items})
    user = db.session.get(PipedriveUser, owner_id)
    name = user.name if user else owner_id
    if not items:
        flash(f"O Pipedrive não mostrou nenhuma atividade em {today:%d/%m/%Y} para {name} pela chave da API. Se ele está ligando, "
              "a chave (e provavelmente o webhook) é de um usuário que não enxerga as atividades dele.", "error")
    else:
        flash(f"{name}: o Pipedrive tem {len(items)} atividade(s) em {today:%d/%m/%Y} ({done} concluída(s); tipos: {', '.join(types)}). "
              f"{len(missing)} não tinham chegado pelo webhook e foram trazidas agora.", "success")
    return redirect(url_for("integration_admin.index", dia=today.isoformat()) + "#sdr-hoje")


@admin.route("/negocios/importar", methods=["POST"])
def import_deals_route():
    start = request.form.get("start", 0, type=int)
    try:
        if start == 0:
            import_users_and_types()
            import_pipelines_and_stages()
        result = import_deals(start=start)
    except PipedriveAPIError as exc:
        flash(str(exc), "error")
        return redirect(url_for("integration_admin.index") + "#funil")
    if result["next_deal_start"]:
        flash(f"{result['deals']} negócio(s) importados. Ainda há mais: clique em \"Continuar importação de negócios\".",
              "success")
        return redirect(url_for("integration_admin.index", continuar_negocios=result["next_deal_start"]) + "#funil")
    flash(f"Funis e negócios importados: {result['deals']} negócio(s). Confira as etapas de conversa com o cliente e de reunião.",
          "success")
    return redirect(url_for("integration_admin.index") + "#funil")


@admin.route("/negocios/historico", methods=["POST"])
def fetch_histories():
    try:
        result = fetch_deal_histories()
    except PipedriveAPIError as exc:
        db.session.rollback()
        flash(f"{exc}. O que já foi buscado ficou salvo; tente de novo em instantes.", "error")
        return redirect(url_for("integration_admin.index") + "#funil")
    message = f"Histórico exato de {result['histories']} negócio(s) buscado."
    if result["histories_remaining"]:
        message += f" Faltam {result['histories_remaining']}: clique de novo para continuar."
    flash(message, "success")
    return redirect(url_for("integration_admin.index") + "#funil")


@admin.route("/funil", methods=["POST"])
def save_funnel():
    for key in MILESTONES:
        value = request.form.get(key, "")
        stage = db.session.get(PipedriveStage, int(value)) if value.isdigit() else None
        # "Não contar" fica guardado como 0, para o sistema não voltar a adivinhar pelo nome
        AppSetting.put(f"funil.{key}", stage.id if stage else 0)
    if "closer" in request.form:
        value = request.form.get("closer", "")
        pipeline = db.session.get(PipedrivePipeline, int(value)) if value.isdigit() else None
        AppSetting.put("funil.closer", pipeline.id if pipeline else 0)
    db.session.commit()
    flash("Etapas do funil salvas. As metas e o pipeline já usam a escolha nova.", "success")
    return redirect(url_for("integration_admin.index") + "#funil")


@admin.route("/telefones", methods=["POST"])
def fetch_phones():
    try:
        until = time.monotonic() + 40
        result = fetch_missing_persons()
        result.update(reread_phones(until - time.monotonic()))
    except PipedriveAPIError as exc:
        flash(str(exc), "error")
        return redirect(url_for("integration_admin.index") + "#historico")
    message = f"{result['fetched']} pessoa(s) atualizadas."
    if result["phones_fixed"]:
        message += f" {result['phones_fixed']} com o telefone corrigido."
    if not phones_reread():
        message += " Ainda há telefones para conferir: clique de novo para continuar."
    elif result["remaining"]:
        message += f" Faltam {result['remaining']}: clique de novo para continuar."
    flash(message, "success")
    return redirect(url_for("integration_admin.index") + "#historico")


@admin.route("/limpar", methods=["POST"])
def clear_mirror():
    """Desfaz a sincronização no nosso sistema (o Pipedrive não é alterado)."""
    if request.form.get("confirm", "").strip().upper() != "APAGAR":
        flash('Para confirmar, digite APAGAR no campo de confirmação.', "error")
        return redirect(url_for("integration_admin.index") + "#desfazer")
    if request.form.get("mode") == "tudo":
        counts = clear_all(clear_log=request.form.get("clear_log") == "1")
        message = (f"Espelho apagado: {counts['activities']} atividade(s), {counts['persons']} pessoa(s) "
                   f"e {counts['deals']} negócio(s) "
                   "saíram do sistema, junto com a contagem nas bases.")
        if counts["events"]:
            message += f" Log de {counts['events']} mensagem(ns) apagado."
        flash(message + " O webhook continua ligado: as novas atividades voltam a chegar normalmente.", "success")
        return redirect(url_for("integration_admin.index") + "#desfazer")
    try:
        start = datetime.strptime(request.form.get("de", ""), "%Y-%m-%d").date()
        end = datetime.strptime(request.form.get("ate", ""), "%Y-%m-%d").date()
    except ValueError:
        flash("Informe as datas do período a apagar.", "error")
        return redirect(url_for("integration_admin.index") + "#desfazer")
    if end < start:
        start, end = end, start
    removed = clear_period(start, end)
    flash(f"{removed} atividade(s) de {start:%d/%m/%Y} a {end:%d/%m/%Y} apagadas do sistema. "
          "Para trazer de volta, é só importar o histórico de novo.", "success")
    return redirect(url_for("integration_admin.index") + "#desfazer")


@admin.route("/reprocessar", methods=["POST"])
def reprocess():
    events = PipedriveEvent.query.filter(PipedriveEvent.processed.is_(False)).order_by(PipedriveEvent.id).limit(500).all()
    fixed = sum(1 for event in events if process_event(event).processed)
    flash(f"{fixed} de {len(events)} mensagem(ns) com erro foram reprocessadas com sucesso.", "success")
    return redirect(url_for("integration_admin.index") + "#erros")

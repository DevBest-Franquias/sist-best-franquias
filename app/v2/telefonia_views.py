"""Ligações: conectar a API4COM, ligar para o lead, acompanhar a chamada e os números de cada pessoa. As regras ficam em
telefonia.py. Cada um vê as próprias ligações; líder, admin e admin master veem as do time."""

from datetime import timedelta

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from .. import ver_como
from ..models import db
from . import atividades as at
from . import base_pipeline, bp, crm, power_hour
from . import telefonia as tel
from .atividades_views import _activity, _lead, _safe_back
from .crm_views import _can_create_lead
from .models import V2Call, V2CallUser, V2Dial, V2Lead

PERIODS = {"hoje": "Hoje", "7dias": "7 dias", "mes": "Este mês", "30dias": "30 dias"}


def _range(key: str):
    today = crm.now_br().date()
    return {"hoje": today, "7dias": today - timedelta(days=6), "mes": today.replace(day=1),
            "30dias": today - timedelta(days=29)}[key], today


def _call(call_id: int) -> V2Call:
    """Ligação que a pessoa vê: a dela, as do time (líder) ou a de um lead que ela vê."""
    call = db.session.get(V2Call, call_id)
    if call is None or not crm.can_open() and not crm.secoes.can("atividades"):
        abort(404)
    if not ver_como.is_me(call.user_id) and not crm.is_team():
        lead = db.session.get(V2Lead, call.lead_id) if call.lead_id else None
        if lead is None or not crm.can_see(lead):
            abort(404)
    return call


def _own(call_id: int) -> V2Call:
    """Para mexer na ligação: quem ligou ou o time."""
    call = _call(call_id)
    if not ver_como.is_me(call.user_id) and not crm.is_team():
        abort(403)
    return call


@bp.route("/crm/ligacoes")
def crm_ligacoes():
    team = crm.is_team()
    who = request.args.get("pessoa", type=int) if team else current_user.id
    period = request.args.get("periodo") if request.args.get("periodo") in PERIODS else "hoje"
    start, end = _range(period)
    loose = tel.loose(who)
    if tel.rematch(loose):
        db.session.commit()
        loose = tel.loose(who)
    calls, rows = tel.listed(start, end, who), tel.numbers(start, end, who)
    known = tel.known(loose + [c for c in calls if not c.lead_id])
    loose = [c for c in loose if c.phone not in known]
    ids = {c.lead_id for c in calls if c.lead_id}
    leads = {l.id: l for l in V2Lead.query.filter(V2Lead.id.in_(ids))} if ids else {}
    on = {u for (u,) in db.session.query(V2CallUser.user_id).filter(V2CallUser.active.is_(True))}
    return render_template("v2/crm_ligacoes.html", link=tel.link_of(current_user.id), team=team, who=who,
                           period=period, periods=PERIODS, calls=calls, rows=rows, sum=tel.total(rows), known=known,
                           loose=loose[:100], loose_total=len(loose), golden=power_hour.golden(who),
                           power=power_hour.summary(who), power_now=power_hour.state(current_user.id),
                           can_create=_can_create_lead(),
                           leads=leads, people=crm.people(), choices=crm.team_choices() if team else [], on=on,
                           can_see=crm.can_see)


@bp.route("/crm/ligacoes/conectar", methods=["POST"])
def crm_ligacoes_conectar():
    try:
        link = tel.connect(current_user.id, request.form.get("token", ""), lambda key: url_for(
            "integrations.api4com_webhook", key=key, _external=True, _scheme="https"))
        flash(f"API4COM conectada: ramal {link.extension}.", "success")
    except crm.Refused as refused:
        flash(str(refused), "error")
    return redirect(url_for("v2.crm_ligacoes"))


@bp.route("/crm/ligacoes/desconectar", methods=["POST"])
def crm_ligacoes_desconectar():
    clean = tel.disconnect(current_user.id)
    flash("API4COM desconectada. As ligações já registradas continuam aqui." if clean else
          "API4COM desconectada por aqui, mas ela não respondeu. Apague também o token no portal dela.",
          "success" if clean else "info")
    return redirect(url_for("v2.crm_ligacoes"))


@bp.route("/crm/ligacoes/<int:call_id>/vincular", methods=["POST"])
def crm_ligacoes_vincular(call_id):
    call, text = _own(call_id), " ".join((request.form.get("lead") or "").split())
    back = redirect(url_for("v2.crm_ligacoes", pessoa=request.form.get("pessoa") or None) + "#sem-lead")
    if call.lead_id:
        return back
    phone, where = tel.dialed_phone(text), []
    if text.lstrip("#").isdigit() and len(text) < 10:
        where.append(V2Lead.id == int(text.lstrip("#")))
    elif phone:
        where.append(V2Lead.phone.in_(tel.phone_variants(phone)))
    elif len(text) >= 3:
        safe = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append(V2Lead.name.ilike(f"%{safe}%", escape="\\"))
    found = crm.visible().filter(or_(*where)).limit(6).all() if where else []
    exact = [l for l in found if l.name.casefold() == text.casefold()]
    if len(found) != 1 and len(exact) == 1:
        found = exact
    if len(found) == 1:
        tel.attach(call, found[0])
        db.session.commit()
        flash(f"Ligação vinculada a {found[0].name}.", "success")
    elif found:
        flash("Mais de um lead com esse nome: " + ", ".join(f"{l.name} (#{l.id})" for l in found[:5])
              + ". Vincule pelo número do lead.", "error")
    else:
        flash("Nenhum lead encontrado. Use o nome, o telefone ou o número do lead.", "error")
    return back


@bp.route("/crm/ligacoes/<int:call_id>/ignorar", methods=["POST"])
def crm_ligacoes_ignorar(call_id):
    _own(call_id).hidden = True
    db.session.commit()
    return redirect(url_for("v2.crm_ligacoes", pessoa=request.form.get("pessoa") or None) + "#sem-lead")


@bp.route("/crm/ligacoes/<int:call_id>/card", methods=["POST"])
def crm_ligacoes_card(call_id):
    """Cria o card do contato da base para quem a pessoa ligou; a ligação (e as outras do número) entra nele."""
    call = _own(call_id)
    if not _can_create_lead():
        abort(403)
    back = redirect(_safe_back(url_for("v2.crm_ligacoes")))
    if call.lead_id or tel.rematch([call]):  # já tem card (criado em outra aba)
        db.session.commit()
        return back
    who = tel.known([call]).get(call.phone)
    if who is None or not who.contact_id:
        flash("Esse telefone não está em nenhuma base.", "error")
        return back
    lead = base_pipeline.card_of(who.contact_id, call.user_id, current_user.id)
    tel.rematch(tel.loose(call.user_id))
    db.session.commit()
    flash(f"Card de {lead.name} criado em Lead novo, já com as ligações feitas.", "success")
    return back


# ------------------------------------------------------------------ Power Hour

@bp.route("/crm/ligacoes/power-hour", methods=["POST"])
def crm_ligacoes_power():
    """Começa ou encerra o bloco de 60 minutos da pessoa."""
    if request.form.get("acao") == "encerrar":
        block = power_hour.stop(current_user.id)
        if block is not None:
            calls, answered = power_hour.result(block)
            flash(f"Power Hour encerrado: {calls} {'ligação' if calls == 1 else 'ligações'} e {answered} "
                  f"{'conversa' if answered == 1 else 'conversas'}.", "success")
    else:
        power_hour.start(current_user.id)
    return redirect(_safe_back(url_for("v2.crm_ligacoes")))


@bp.route("/crm/ligacoes/power-hour")
def crm_ligacoes_power_agora():
    return jsonify(power_hour.state(current_user.id) or {})


# ------------------------------------------------------------------ chamada em andamento (respostas em JSON)

def _state(call: V2Call) -> dict:
    ended = not tel.ongoing(call)
    lead = db.session.get(V2Lead, call.lead_id) if call.lead_id else None
    activity = db.session.get(at.V2Activity, call.activity_id) if call.activity_id else None
    finish = (url_for("v2.crm_atividade_concluir", activity_id=activity.id, ligacao=1)
              if call.status != "falhou" and activity is not None and activity.is_open and activity.kind != "meeting"
              and lead is not None and (ver_como.is_me(call.user_id) or at.can_report(activity, lead)) else None)
    talking = int((crm.now_br() - call.answered_at).total_seconds()) if call.status == "falando" else None
    return {"id": call.id, "status": call.status, "label": tel.result_label(call), "ended": ended,
            "lead": lead.name if lead else "", "clock": tel.clock(call.duration) if call.duration else "",
            "talking": talking,
            "record": url_for("v2.crm_ligar_gravacao", call_id=call.id) if call.record_url else None,
            "record_state": tel.record_state(call), "finish": finish, "reason": tel.no_talk_reason(call), "hangup": bool(call.api_id) and not ended,
            "url": url_for("v2.crm_ligar_estado", call_id=call.id),
            "hangup_url": url_for("v2.crm_ligar_desligar", call_id=call.id)}


@bp.route("/crm/leads/<int:lead_id>/ligar", methods=["POST"])
def crm_ligar(lead_id):
    lead, activity = _lead(lead_id), None
    if request.form.get("atividade", type=int):
        activity, owner = _activity(request.form.get("atividade", type=int))
        if owner.id != lead.id:
            abort(404)
    from . import atividades

    if activity is not None and atividades.cof_hold(activity, lead):
        return jsonify(error=atividades.COF_HELD), 409
    # 2.0.0-alfa.256: uma ligação por atividade; para ligar de novo, só com uma atividade nova
    if activity is not None and not activity.is_open:
        return jsonify(error="Essa atividade já foi concluída. Crie uma atividade nova para ligar de novo."), 409
    if activity is not None and activity.id in tel.dialed():
        return jsonify(error="A ligação desta atividade já foi feita. Atualize a página e registre o resultado."), 409
    try:
        return jsonify(_state(tel.dial(current_user.id, lead, activity)))
    except crm.Refused as refused:
        return jsonify(error=str(refused)), 409


def _click(lead: V2Lead, activity) -> None:
    """Clique em Ligar pelo aparelho da pessoa. Dois seguidos na mesma atividade são o mesmo clique."""
    now = crm.now_br()
    if V2Dial.query.filter(V2Dial.user_id == current_user.id, V2Dial.activity_id == activity.id,
                           V2Dial.at > now - timedelta(seconds=5)).first() is None:
        db.session.add(V2Dial(user_id=current_user.id, lead_id=lead.id, activity_id=activity.id, at=now))


@bp.route("/crm/leads/<int:lead_id>/ligar/clique", methods=["POST"])
def crm_ligar_clique(lead_id):
    """Botão Ligar de uma atividade, de quem não usa a API4COM: registra a tentativa (2.0.0-alfa.223)."""
    lead = _lead(lead_id)
    activity, owner = _activity(request.form.get("atividade", type=int) or 0)
    if owner.id != lead.id or activity.type not in at.HAS_CALL or at.cof_hold(activity, lead):
        abort(404)
    _click(lead, activity)
    db.session.commit()
    return jsonify(ok=True)


@bp.route("/crm/leads/<int:lead_id>/ligar/contato", methods=["POST"])
def crm_contato_ligar(lead_id):
    """Ícone de ligar ao lado do telefone (2.0.0-alfa.208): liga pela API4COM (ou só registra, quando quem liga é o
    aparelho da pessoa) e deixa uma atividade concluída com a ligação. Se a ligação não sai, não fica atividade."""
    lead = _lead(lead_id)
    if not (crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead)):
        abort(403)
    if not lead.phone:
        return jsonify(error="O lead está sem telefone."), 409
    state = {"ok": True}
    if tel.is_on(current_user.id):
        try:
            call = tel.dial(current_user.id, lead, None)
        except crm.Refused as refused:
            return jsonify(error=str(refused)), 409
        call.activity_id = at.log_contact(lead, "ligacao", current_user.id).id
        db.session.commit()
        state = _state(call)
    else:
        _click(lead, at.log_contact(lead, "ligacao", current_user.id))
        db.session.commit()
    return jsonify(state)


@bp.route("/crm/ligacoes/<int:call_id>/estado")
def crm_ligar_estado(call_id):
    call = _own(call_id)
    tel.check_end(call)
    return jsonify(_state(call))


@bp.route("/crm/ligacoes/<int:call_id>/desligar", methods=["POST"])
def crm_ligar_desligar(call_id):
    call = _call(call_id)
    if not ver_como.is_me(call.user_id):
        abort(403)
    try:
        tel.hangup(call)
    except crm.Refused as refused:
        return jsonify(error=str(refused)), 409
    return jsonify(ok=True)


@bp.route("/crm/ligacoes/<int:call_id>/gravacao")
def crm_ligar_gravacao(call_id):
    """Leva ao áudio na API4COM. O link só sai daqui para quem pode ver a ligação."""
    call = _call(call_id)
    if not call.record_url:
        abort(404)
    answer = redirect(call.record_url)
    answer.headers["Cache-Control"] = "no-store"
    answer.headers["Referrer-Policy"] = "no-referrer"
    return answer


@bp.route("/crm/ligacoes/sincronizar", methods=["POST"])
def crm_ligar_sync():
    """Chamado em segundo plano pelas telas: traz as ligações discadas direto no Webphone."""
    try:
        return jsonify(new=tel.sync(current_user.id, force=request.form.get("agora") == "1"))
    except (tel.ApiError, crm.Refused):
        db.session.rollback()
        return jsonify(new=0, error="A API4COM não respondeu agora. Tente de novo em alguns minutos."), 502

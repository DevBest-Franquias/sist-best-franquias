"""Telas do CRM próprio (/v2/crm/...): painel, leads, funil de prospecção, funil de vendas, reuniões e a ficha do
lead. As regras ficam em crm.py; o acesso às telas, no perfil de cada pessoa (secoes.py: crm, funil_sdr,
funil_vendas, reunioes). A ficha do lead e as ações abrem para quem tem alguma tela do CRM e vê aquele lead."""

from datetime import timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..goals import today_br
from ..models import db
from . import bp, crm, crm_sync, espelho
from .models import V2Lead, V2LeadEvent, V2Meeting


def _lead(lead_id: int) -> V2Lead:
    if not crm.can_open():
        abort(404)
    lead = db.session.get(V2Lead, lead_id)
    if lead is None or not crm.can_see(lead):
        abort(404)
    return lead


def _back(lead: V2Lead, anchor: str = ""):
    return redirect(url_for("v2.crm_lead", lead_id=lead.id) + anchor)


def _month():
    return espelho.month_arg(request.args.get("mes"))


def _owner_arg() -> int | None:
    return request.args.get("pessoa", type=int) if crm.is_team() else None


def _common() -> dict:
    return {"sdr_label": crm.SDR_LABEL, "sales_label": crm.SALES_LABEL, "meeting_status": crm.MEETING_STATUS,
            "modes": crm.MODES, "categories": crm.CATEGORIES, "people": crm.people(), "team": crm.is_team(),
            "now": crm.now_br(), "crm_can": crm.secoes.can,
            "pd_status": crm_sync.PD_STATUS}


def _by_person(per: dict) -> list:
    """Linhas por pessoa, em ordem de nome (sem responsável por último)."""
    names = crm.people()
    return sorted(per.items(), key=lambda item: (item[0] is None, (names[item[0]].display_name.lower()
                                                                   if item[0] in names else "")))


def _fresh() -> None:
    """Bases e Pipedrive em dia ao abrir as telas do CRM (no máximo a cada crm_sync.INTERVAL)."""
    if crm.can_open():
        crm_sync.maybe_sync()


@bp.route("/crm/")
def crm_painel():
    _fresh()
    month = _month()
    total, by_sdr = crm.rates(month, "sdr_id")
    _total, by_closer = crm.rates(month, "closer_id")
    this_month = today_br().replace(day=1)
    return render_template("v2/crm_painel.html", month=month, prev_month=espelho.shift_month(month, -1),
                           next_month=espelho.shift_month(month, 1) if month < this_month else None,
                           rates=total, by_sdr=_by_person(by_sdr), by_closer=_by_person(by_closer), sdr_counts=crm.stage_counts("sdr"),
                           sales_counts=crm.stage_counts("vendas"), won=crm.won_in(month),
                           created=crm.created_in(month), load=crm_sync.load_report() if crm.is_team() else None,
                           **_common())


@bp.route("/crm/leads")
def crm_leads():
    """As bases são os leads: a mesma lista, agrupada por base (padrão) ou em tabela."""
    _fresh()
    filters = ("base", "busca", "etapa", "pessoa", "pipedrive", "pagina")
    if request.args.get("ver") != "tabela" and not any(request.args.get(k) for k in filters):
        return _leads_by_base()
    common = dict(pd_filters=crm.PD_FILTERS, sdr_stages=crm.SDR_STAGES, sdrs=crm.sdr_choices(), **_common())
    if not any(request.args.get(k) for k in filters):
        return _leads_sections(common)  # tabela em seções, uma por base (abre e carrega ao clicar)
    page = max(request.args.get("pagina", type=int) or 1, 1)
    stage = request.args.get("etapa", "")
    search = request.args.get("busca", "")
    base_id = request.args.get("base", type=int)
    pd = request.args.get("pipedrive", "")
    owner = _owner_arg()
    rows, total = crm.leads_page(stage, owner, search, page, base_id=base_id, pd=pd)
    bases = crm.base_choices()
    names = {b.id: b.name for b in bases}
    table = dict(rows=rows, total=total, page=page, per_page=50, stage=stage, search=search, owner=owner,
                 base_id=base_id, pd=pd, key=f"b{base_id}" if base_id else "todos")
    if request.args.get("parcial"):  # só a tabela, para a seção da base que a pessoa abriu
        return render_template("v2/_crm_leads_table.html", **table, **common)
    return render_template("v2/crm_leads.html", sections=None, bases=bases, base_names=names,
                           sync=crm_sync.last_run(), sync_text=crm_sync.describe(crm_sync.last_run().get("result")),
                           **table, **common)


def _leads_sections(common):
    """Tabela sem filtro: em vez de uma tabelona, uma seção por base, que carrega os leads ao abrir."""
    groups = crm.leads_by_base()
    bases = crm.base_choices()
    focus = {b.id for b in bases if b.is_focus}
    sections = [(b, groups[b.id]) for b in sorted(bases, key=lambda b: b.id not in focus) if b.id in groups]
    return render_template("v2/crm_leads.html", sections=sections, no_base=groups.get(None), bases=bases,
                           base_names={b.id: b.name for b in bases}, rows=[], total=sum(g.total for g in groups.values()),
                           page=1, per_page=50, stage="", search="", owner=None, base_id=None, pd="",
                           sync=crm_sync.last_run(), sync_text=crm_sync.describe(crm_sync.last_run().get("result")),
                           **common)


@bp.route("/crm/leads/novo", methods=["POST"])
def crm_lead_new():
    if not (crm.can_open() and (crm.is_team() or crm.secoes.can("funil_sdr") or crm.secoes.can("crm"))):
        abort(404)
    try:
        lead = crm.create(request.form, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
        return redirect(request.referrer or url_for("v2.crm_leads"))
    flash(f"Lead {lead.name} criado em Lead novo.", "success")
    return _back(lead)


def _leads_by_base():
    from ..metrics import base_summaries

    summaries = sorted(base_summaries(), key=lambda s: not s.base.is_focus)  # foco do gestor primeiro
    groups = crm.leads_by_base()
    return render_template("v2/crm_bases.html", summaries=summaries, groups=groups, empty=crm.BaseLeads(),
                           no_base=groups.get(None), sdrs=crm.sdr_choices(), max_direct=crm.MAX_DIRECT,
                           sync=crm_sync.last_run(), sync_text=crm_sync.describe(crm_sync.last_run().get("result")),
                           undirected_total=sum(g.undirected for g in groups.values()), **_common())


def _given_text(given: dict) -> str:
    names = crm.people()
    return ", ".join(f"{names[uid].display_name if uid in names else 'não direcionado'}: {n}"
                     for uid, n in given.items())


@bp.route("/crm/bases/<int:base_id>/direcionar", methods=["POST"])
def crm_direct_base(base_id):
    """Reparte os leads não direcionados da base entre os SDRs (quantos para cada)."""
    if not crm.is_team():
        abort(403)
    quotas = {}
    for key, raw in request.form.items():
        if key.startswith("qtd_") and key[4:].isdigit():
            try:
                quotas[int(key[4:])] = max(int(raw or 0), 0)
            except ValueError:
                continue
    try:
        given = crm.direct_base(base_id, quotas, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        total = sum(given.values())
        asked = sum(quotas.values())
        rest = f" A base só tinha {total} para direcionar." if total < asked else ""
        flash(f"{total} lead(s) direcionado(s) ({_given_text(given)}). Já estão no funil de prospecção, em Lead novo."
              f"{rest}", "success")
    return redirect(url_for("v2.crm_leads") + f"#base-{base_id}")


@bp.route("/crm/leads/direcionar", methods=["POST"])
def crm_direct_leads():
    """Direciona os leads marcados na tabela para um SDR (ou tira o SDR dos que estão em Lead novo)."""
    if not crm.is_team():
        abort(403)
    try:
        given, skipped = crm.direct_leads(request.form.getlist("lead"), request.form.get("sdr"), current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        total = sum(given.values())
        text = f"{total} lead(s) atualizado(s)" + (f" ({_given_text(given)})" if total else "") + "."
        if skipped:
            text += f" {skipped} ficaram com o SDR: só lead em Lead novo volta para não direcionado."
        flash(text, "success" if total else "info")
    return redirect(request.referrer or url_for("v2.crm_leads", ver="tabela"))


@bp.route("/crm/atualizar", methods=["POST"])
def crm_sync_now():
    """Botão "Atualizar com o Pipedrive" (e o indicador do topo): traz contatos novos das bases e o que mudou no
    Pipedrive. Qualquer pessoa do CRM pode pedir."""
    if not crm.can_open():
        abort(403)
    try:
        result = crm_sync.sync(current_user.id)
    except Exception:  # noqa: BLE001 - a pessoa vê o aviso; o detalhe fica no log
        db.session.rollback()
        import logging

        logging.getLogger(__name__).exception("Atualização do CRM falhou")
        flash("Não deu para atualizar agora. Tente de novo em alguns minutos.", "error")
    else:
        flash(f"CRM atualizado com as bases e o Pipedrive: {crm_sync.describe(result)}.", "success")
    return redirect(request.referrer or url_for("v2.crm_leads"))


@bp.route("/crm/leads/<int:lead_id>")
def crm_lead(lead_id):
    lead = _lead(lead_id)
    meetings = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id.desc()).all()
    show = {"sdr": crm.can_work_sdr(lead), "sales": crm.can_work_sales(lead)}
    times = {"sdr": crm.stage_times(lead, "sdr"), "vendas": crm.stage_times(lead, "vendas")} if crm.is_team() else None
    events = crm.events(lead)
    return render_template("v2/crm_lead.html", lead=lead, events=events, journey=crm.journey(events), meetings=meetings,
                           open_meeting=crm.open_meeting(lead), sdr_targets=crm.sdr_targets(lead),
                           sales_targets=crm.sales_targets(lead), sdr_stages=crm.SDR_STAGES,
                           sales_stages=crm.SALES_STAGES, sdr_lost=crm.SDR_LOST, sales_lost=crm.SALES_LOST,
                           closers=crm.closer_choices(), sdrs=crm.sdr_choices(), show=show, times=times,
                           can_record=crm.can_record, results=crm.RESULTS, lead_sync=_lead_sync(lead),
                           **_common())


def _lead_sync(lead: V2Lead) -> dict:
    """Quando o lead foi conferido com o Pipedrive: no botão da ficha ou na atualização geral (a mais recente)."""
    general = crm_sync.last_run_at()
    at = max([t for t in (lead.pd_synced_at, general) if t], default=None)
    fresh = at is not None and crm.now_br() - at <= timedelta(minutes=30)
    return {"at": at, "ago": crm_sync.ago_text(at), "level": "ok" if fresh else ("atrasado" if at else "nunca"),
            "direct": lead.pd_synced_at is not None and lead.pd_synced_at == at}


@bp.route("/crm/leads/<int:lead_id>/sincronizar", methods=["POST"])
def crm_lead_sync(lead_id):
    """Botão "Sincronizar agora" da ficha: busca no Pipedrive o que há desse lead e atualiza as informações."""
    lead = _lead(lead_id)
    try:
        out = crm_sync.sync_lead(lead.id, current_user.id)
    except Exception:  # noqa: BLE001 - a pessoa vê o aviso; o detalhe fica no log
        db.session.rollback()
        import logging

        logging.getLogger(__name__).exception("Sincronizar lead %s falhou", lead_id)
        flash("Não deu para sincronizar agora. Tente de novo em alguns minutos.", "error")
    else:
        flash(out.text(), "error" if out.error else "success")
    return _back(lead)


def _act(lead_id: int, who: str):
    lead = _lead(lead_id)
    allowed = crm.can_work_sdr(lead) if who == "sdr" else crm.can_work_sales(lead) if who == "sales" else (
        crm.can_work_sdr(lead) or crm.can_work_sales(lead))
    if not allowed:
        abort(403)
    return lead


@bp.route("/crm/leads/<int:lead_id>/etapa", methods=["POST"])
def crm_move_sdr(lead_id):
    lead = _act(lead_id, "sdr")
    try:
        crm.move_sdr(lead, request.form.get("etapa", ""), current_user.id, request.form.get("motivo", ""),
                     request.form.get("obs", ""))
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"{lead.name} agora está em {crm.SDR_LABEL[lead.sdr_stage]}.", "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/reuniao", methods=["POST"])
def crm_schedule(lead_id):
    lead = _act(lead_id, "sdr")
    try:
        meeting = crm.schedule(lead, request.form, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
        return _back(lead, "#agendar")
    flash(f"Reunião agendada para {meeting.starts_at:%d/%m/%Y %H:%M}: ganho do SDR.", "success")
    return _back(lead)


@bp.route("/crm/reunioes/<int:meeting_id>/resultado", methods=["POST"])
def crm_meeting_result(meeting_id):
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if not crm.can_record(meeting):
        abort(403)
    try:
        crm.record_result(meeting, request.form.get("resultado", ""), request.form.get("obs", ""), current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Resultado registrado: {crm.MEETING_STATUS[meeting.status]}.", "success")
    if request.form.get("voltar") == "reunioes":
        return redirect(url_for("v2.crm_reunioes"))
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/vendas", methods=["POST"])
def crm_move_sales(lead_id):
    lead = _act(lead_id, "sales")
    try:
        crm.move_sales(lead, request.form.get("etapa", ""), current_user.id, request.form.get("motivo", ""),
                       request.form.get("obs", ""))
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"{lead.name} agora está em {crm.SALES_LABEL[lead.sales_stage]} no funil de vendas.", "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/dados", methods=["POST"])
def crm_edit(lead_id):
    lead = _act(lead_id, "sdr")
    try:
        changes = crm.update_data(lead, request.form, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash("Dados salvos." if changes else "Nada mudou nos dados.", "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/responsavel", methods=["POST"])
def crm_owner(lead_id):
    lead = _lead(lead_id)
    if not crm.is_team():
        abort(403)
    changed = crm.set_owner(lead, request.form.get("papel", ""), request.form.get("pessoa"), current_user.id)
    flash("Responsável trocado." if changed else "Nada mudou.", "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/nota", methods=["POST"])
def crm_note(lead_id):
    lead = _act(lead_id, "any")
    try:
        when = crm.parse_past(request.form.get("quando")) if current_user.is_master else None
        crm.add_note(lead, request.form.get("texto", ""), current_user.id, at=when)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash("Anotação registrada.", "success")
    return _back(lead, "#registros")


@bp.route("/crm/leads/<int:lead_id>/registros/<int:event_id>/data", methods=["POST"])
def crm_event_date(lead_id, event_id):
    """Admin master: muda a data de um acontecimento (para lançar dados antigos no sistema)."""
    if not current_user.is_master:
        abort(403)
    lead = _lead(lead_id)
    event = db.session.get(V2LeadEvent, event_id)
    if event is None or event.lead_id != lead.id:
        abort(404)
    try:
        when = crm.parse_past(request.form.get("quando"))
        if when is None:
            raise crm.Refused("Escolha a data e a hora.")
        crm.change_event_date(lead, event, when, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Data do registro alterada para {when:%d/%m/%Y às %H:%M}.", "success")
    return _back(lead, "#registros")


def _board(funnel: str, template: str):
    _fresh()
    owner = _owner_arg()
    search = request.args.get("busca", "")
    columns = crm.board(funnel, owner, search)
    ids = [lead.id for col in columns for lead in col.leads]
    choices = crm.sdr_choices() if funnel == "sdr" else crm.closer_choices()
    return render_template(template, columns=columns, owner=owner, search=search, choices=choices,
                           open_meetings=crm.meetings_by_lead(ids), max_cards=crm.MAX_CARDS, funnel=funnel,
                           me=current_user, **_common())


@bp.route("/crm/funil-prospeccao")
def crm_sdr():
    return _board("sdr", "v2/crm_funil.html")


@bp.route("/crm/funil-vendas")
def crm_vendas():
    return _board("vendas", "v2/crm_funil.html")


@bp.route("/crm/reunioes")
def crm_reunioes():
    month = _month()
    total, by_sdr = crm.rates(month, "sdr_id")
    _t, by_closer = crm.rates(month, "closer_id")
    lists = crm.meeting_lists()
    ids = [m.lead_id for group in lists.values() for m in group]
    this_month = today_br().replace(day=1)
    return render_template("v2/crm_reunioes.html", month=month, prev_month=espelho.shift_month(month, -1),
                           next_month=espelho.shift_month(month, 1) if month < this_month else None, rates=total,
                           by_sdr=_by_person(by_sdr), by_closer=_by_person(by_closer), lists=lists, leads=crm.leads_by_id(ids),
                           can_record=crm.can_record, results=crm.RESULTS, **_common())

"""Telas do CRM próprio (/v2/crm/...): painel, leads, funil de prospecção, funil de vendas, reuniões e a ficha do
lead. As regras ficam em crm.py; o acesso às telas, no perfil de cada pessoa (secoes.py: crm, funil_sdr,
funil_vendas, reunioes). A ficha do lead e as ações abrem para quem tem alguma tela do CRM e vê aquele lead."""

import io
from urllib.parse import urlsplit
from dataclasses import dataclass
from datetime import datetime

from flask import abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user

from .. import ver_como
from ..goals import today_br
from ..models import db
from ..pipedrive import to_brasilia
from . import atividades, bp, crm, duracao_reuniao, fotos, no_pipe, onboarding, resumo_reuniao, telefonia
from .models import V2Lead, V2LeadEvent, V2LeadFile, V2Meeting


def _lead(lead_id: int) -> V2Lead:
    if not crm.can_open():
        abort(404)
    lead = db.session.get(V2Lead, lead_id)
    if lead is None or not crm.can_see(lead):
        abort(404)
    return lead


def _back(lead: V2Lead, anchor: str = ""):
    if crm.waiting(lead) and not crm.is_team():  # em Lead novo a ficha só abre para líder e admin
        return redirect(url_for("v2.crm_sdr"))
    return redirect(url_for("v2.crm_lead", lead_id=lead.id) + anchor)


def _owner_arg() -> int | None:
    return request.args.get("pessoa", type=int) if crm.is_team() else None


def _common() -> dict:
    return {"sdr_label": crm.SDR_LABEL, "sales_label": crm.SALES_LABEL, "onb_label": crm.ONB_LABEL,
            "meeting_status": crm.MEETING_STATUS,
            "modes": crm.MODES, "origin_options": crm.origin_options, "lead_sdrs": crm.sdrs_only, "people": crm.people(), "team": crm.is_team(),
            "now": crm.now_br(), "crm_can": crm.secoes.can, "type_icons": atividades.TYPE_ICONS,
            "types": atividades.TYPES, "act_state": atividades.state, "act_line": atividades.line,
            "has_wa": atividades.HAS_WA, "has_call": atividades.HAS_CALL, "when_label": atividades.when_label}


@bp.route("/crm/")
def crm_painel():
    """Painel do Comercial (2.0.0-alfa.223): a produção dos SDRs (ligações, reuniões e no show), por dia, hora e pessoa. O líder
    vê o time; o SDR, só os próprios números. As contas ficam em painel.py."""
    from . import painel

    key, start, end = painel.period(request.args.get("periodo"), request.args.get("de"), request.args.get("ate"))
    section = request.args.get("parte") if request.args.get("parte") in painel.SECTIONS else painel.SECTIONS[0]
    people = painel.sdrs()
    if not crm.is_team():
        people = [u for u in people if u.id == current_user.id]
    chosen = next((u for u in people if u.id == request.args.get("sdr", type=int)), None)
    shown = [chosen] if chosen else people
    data = painel.compute({u.id for u in shown}, start, end)
    main = painel.MAIN[section]
    rows = [u for u in shown if u.active or u.id in data.by_sdr]
    rows.sort(key=lambda u: -(getattr(data.by_sdr[u.id], main) or 0) if u.id in data.by_sdr else 0)
    here = {"periodo": key, "sdr": chosen.id if chosen else None, "parte": section,
            "de": start.isoformat() if key == "datas" else None, "ate": end.isoformat() if key == "datas" else None}

    def link(**change):
        return url_for("v2.crm_painel", **{**here, **change})

    hours = painel.hour_chart(data, rows, people) if section == "ligacoes" else None
    waiting = data.waiting if section in ("realizadas", "noshow") else []
    return render_template("v2/crm_painel.html", d=data, n=data.total, section=section, period=key, periods=painel.PERIODS,
                           columns=painel.COLUMNS[section], table=painel.TABLE, charts=painel.slot_charts(data, section), slots=data.slots(section), cell=painel.cell, with_rate=painel.with_rate,
                           hours=hours, rows=rows, choices=[u for u in people if u.active],
                           chosen=chosen, link=link, today=today_br(), empty=painel.Num(), waiting=waiting, for_today=painel.for_today({u.id for u in shown}),
                           leads=crm.leads_by_id([m.lead_id for m in waiting]), **_common())


@bp.route("/crm/leads")
def crm_leads():
    """A tela Leads saiu na 2.0.0-alfa.57. O endereço antigo leva ao lugar certo: os inseridos individualmente para a
    tela deles (em Bases de leads) e o resto para o pipeline do funil pedido, com a etapa aberta inteira."""
    search = request.args.get("busca", "")
    if request.args.get("base") == "avulsos":
        return redirect(url_for("v2.crm_manual_leads", **({"busca": search} if search else {})))
    kind, _, stage = request.args.get("funil", "").partition(":")
    stage = stage or request.args.get("etapa", "")
    endpoint = {"vendas": "v2.crm_vendas", "onboarding": "v2.crm_onboarding"}.get(kind, "v2.crm_sdr")
    args = {k: v for k, v in (("busca", search), ("etapa", stage), ("pessoa", request.args.get("pessoa", "")))
            if v and v != "-1"}
    if endpoint == "v2.crm_onboarding" and stage not in ("ganho", "perda"):
        endpoint = "v2.crm_onb_board"  # quem está em implantação fica no painel (2.0.0-alfa.192)
        args.pop("etapa", None)
    return redirect(url_for(endpoint, **args))


@bp.route("/crm/bases/pipedrive", methods=["GET", "POST"])
def crm_conferencia_pipedrive():
    """Conferência com o Pipedrive (2.0.0-alfa.175): se o que o time faz lá está chegando e quem está nos dois lados."""
    if not crm.is_team():
        abort(403)
    from ..integrations import last_by_entity
    from ..pipedrive import PipedriveAPIError, daily_sync

    if request.method == "POST":
        if not (current_user.is_admin or current_user.is_master):
            abort(403)
        try:
            done = daily_sync()
        except PipedriveAPIError as exc:
            db.session.rollback()
            flash(str(exc), "error")
        else:
            flash(f"Conferido com o Pipedrive: {done['imported']} atividade(s) dos últimos dias, {done['deals']} negócio(s) e "
                  f"{done['fetched'] + done.get('phones_fixed', 0)} cadastro(s) trazidos ou corrigidos."
                  + (f" {done['base_fixed']} atividade(s) que faltavam passaram a contar nas bases." if done.get("base_fixed") else ""), "success")
        return redirect(url_for("v2.crm_conferencia_pipedrive"))
    return render_template("v2/crm_conferencia_pipedrive.html", check=no_pipe.check(), limit=no_pipe.LIST_LIMIT,
                           entities=[e for e in last_by_entity() if e["key"] in ("activity", "deal", "person")],
                           stage_label=crm.stage_label, **_common())


@bp.route("/crm/bases/inseridos")
def crm_manual_leads():
    """Inseridos individualmente no sistema (2.0.0-alfa.57): os leads do Novo lead que não estão em nenhuma base, com
    busca, etapa, responsável e próximo passo. Abre pelo quadro deles em Bases de leads."""
    page = max(request.args.get("pagina", type=int) or 1, 1)
    search = request.args.get("busca", "")
    rows, total = crm.leads_page(search, page=page, manual=True)
    now = crm.now_br()
    nexts = atividades.next_by_lead([l.id for l in rows])
    meetings = crm.meetings_by_lead([l.id for l in rows])
    steps = {l.id: atividades.next_step(nexts.get(l.id), now) or crm.next_step(meetings.get(l.id), now) for l in rows}
    return render_template("v2/crm_inseridos.html", rows=rows, total=total, page=page, per_page=50, search=search,
                           blockers={l.id: crm.delete_blocker(l) for l in rows},
                           steps=steps, now=now, stage_label=crm.stage_label, owner_of=crm.owner_of,
                           time_in_stage=crm.time_in_stage, sdrs=crm.sdr_choices(),
                           **{k: v for k, v in _common().items() if k != "now"})


@bp.route("/crm/bases/buscar")
def crm_base_search():
    """Só o resultado da busca de Bases de leads (2.0.0-alfa.177), sem recalcular os números das bases a cada letra."""
    from . import busca_leads

    return render_template("v2/_busca_leads.html", found=busca_leads.search(request.args.get("busca")))


@bp.route("/crm/leads/novo", methods=["POST"])
def crm_lead_new():
    if not (crm.can_open() and (crm.is_team() or crm.secoes.can("funil_sdr") or crm.secoes.can("crm"))):
        abort(404)
    try:
        lead = crm.create(request.form, current_user.id)
    except crm.Duplicate as same:
        db.session.rollback()
        # da janela do Novo lead: outra janela por cima mostra o cadastro que já existe, e o formulário fica como estava
        view = {"same": same, "can_see": crm.can_see, "stage_label": crm.stage_label, **_common()}
        if request.headers.get("X-Modal-Form") == "1":
            return jsonify({"dialog": render_template("v2/_lead_duplicado.html", janela=True, **view)})
        return render_template("v2/lead_duplicado.html", **view)
    except crm.Refused as refused:
        flash(str(refused), "error")
        return redirect(request.referrer or url_for("v2.crm_sdr"))
    mark = no_pipe.of_lead(lead)
    if mark:
        flash(f"Atenção: {lead.name} também está no Pipedrive: {mark.text}. Confira antes de abordar.", "error")
    # cadastro pelo pipeline (2.0.0-alfa.54): volta para ele; o lead fica na base Inseridos individualmente no sistema
    voltar = request.form.get("voltar", "")
    if voltar.startswith("/v2/") and "//" not in voltar:
        base = lead.origin if lead.base_id else crm.INDIVIDUAL
        flash(f"Lead {lead.name} criado em Lead novo, na base {base}.", "success")
        return redirect(voltar)
    flash(f"Lead {lead.name} criado em Lead novo.", "success")
    return redirect(url_for("v2.crm_sdr")) if crm.waiting(lead) else _back(lead)  # em Lead novo, volta para o pipeline


@bp.route("/crm/leads/novo", methods=["GET"])
def crm_lead_new_page():
    return redirect(url_for("v2.crm_cadastrar_lead"))


def _given_text(given: dict) -> str:
    names = crm.people()
    return ", ".join(f"{names[uid].display_name if uid in names else 'não direcionado'}: {n}"
                     for uid, n in given.items())


def _can_create_lead() -> bool:
    return crm.can_open() and (crm.is_team() or crm.secoes.can("funil_sdr") or crm.secoes.can("crm"))


def _opened_base():
    """Base em que o Importar contatos foi aberto (?base=, 2.0.0-alfa.83) e para onde a janela volta: a própria base,
    ou Bases de leads quando aberto de lá."""
    from ..models import Base

    if not request.args.get("base"):
        return None, url_for("v2_main.dashboard")
    base = db.session.get(Base, request.args.get("base", type=int) or 0) or abort(404)
    return base, url_for("v2_main.base_detail", base_id=base.id)


@bp.route("/crm/bases/cadastrar-lead")
def crm_cadastrar_lead():
    """Importar contatos → Lead individualmente (Bases de leads, 2.0.0-alfa.60): o Novo lead numa janela; ao salvar,
    volta para Bases de leads ou, aberto dentro de uma base, para ela (o lead já entra nela)."""
    fixed, back = _opened_base()
    return render_template("v2/bases_cadastrar_lead.html", back=back, can_create=_can_create_lead(), fixed=fixed,
                           **_common())


@bp.route("/crm/bases/importar")
def crm_importar_base():
    """Importar contatos → Importar base (Bases de leads, 2.0.0-alfa.60): planilha padrão para baixar, a planilha para
    anexar e a base que recebe os contatos (ou uma nova; aberto dentro de uma base, é ela). Envia para a importação de
    sempre (main.new_base)."""
    fixed, back = _opened_base()
    return render_template("v2/bases_importar.html", back=back, fixed=fixed, bases=crm.origin_bases(), **_common())


@bp.route("/crm/leads/<int:lead_id>/excluir", methods=["POST"])
def crm_lead_delete(lead_id):
    """Exclui um lead inserido individualmente que ainda não andou (2.0.0-alfa.59): pela tela dele em Bases de leads."""
    lead = db.session.get(V2Lead, lead_id)
    if lead is None or not crm.can_see(lead):
        abort(404)
    name = lead.name
    try:
        crm.delete_lead(lead)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Lead {name} excluído.", "success")
    return redirect(url_for("v2.crm_manual_leads", **({"busca": request.form["busca"]} if request.form.get("busca") else {})))


@bp.route("/crm/leads/<int:lead_id>/excluir-de-vez", methods=["POST"])
def crm_lead_delete_any(lead_id):
    """Exclui o lead em qualquer etapa, pela ficha (2.0.0-alfa.186): só admin e admin master."""
    lead = _lead(lead_id)
    if not crm.can_delete_any():
        abort(403)
    if request.form.get("confirmo") != "1":
        flash("Marque a confirmação para excluir o lead.", "error")
        return _back(lead)
    name = lead.name
    # 2.0.0-alfa.250: volta para o pipeline em que a ficha estava aberta; sem ele, o da etapa do lead
    boards = {"sdr": "v2.crm_sdr", "vendas": "v2.crm_vendas", "onboarding": "v2.crm_onb_board"}
    board = boards.get(request.form.get("funil")) or \
        boards["onboarding" if lead.onb_stage else "vendas" if lead.sales_stage else "sdr"]
    crm.delete_any(lead)
    current_app.logger.info("Lead %s excluído por %s", lead_id, current_user.id)
    flash(f"Lead {name} excluído.", "success")
    return redirect(url_for(board))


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
    return redirect(request.referrer or url_for("v2.lead_bases"))


@bp.route("/crm/bases-de-leads/<int:base_id>/pipeline", methods=["POST"])
def crm_base_pipeline(base_id):
    """Criar cards no Pipeline (2.0.0-alfa.75): contatos sem card da base viram leads em Lead novo."""
    from ..models import Base
    from . import base_pipeline

    if not crm.is_team():
        abort(403)
    base = db.session.get(Base, base_id) or abort(404)
    back = url_for("v2_main.base_detail", base_id=base.id)
    quotas = {}
    for key, raw in request.form.items():
        if key.startswith("qtd_") and key[4:].isdigit():
            quotas[int(key[4:])] = raw
    try:
        cadence = base_pipeline.chosen_cadence(request.form.get("cadencia"))
        given = base_pipeline.transfer(base, request.form.getlist("ddd"), request.form.get("quantidade"),
                                       request.form.get("distribuir") == "sim", quotas, current_user.id, cadence,
                                       touched=request.form.get("ja_abordados") == "1",
                                       deals=request.form.get("no_pipedrive") == "1")
    except crm.Refused as refused:
        flash(str(refused), "error")
        return redirect(back)
    total = sum(given.values())
    to_sdr = {uid: n for uid, n in given.items() if uid}
    detail = f" ({_given_text(to_sdr)})" if to_sdr else ", sem SDR (direcione no Pipeline SDR)"
    flash(f"{total} card(s) criado(s) em Lead novo no Pipeline SDR{detail}."
          + (f" Cadência: {cadence.name}." if cadence else ""), "success")
    return redirect(back)


def _came_from(path: str) -> str:
    """O endereço, com o filtro em que a pessoa estava quando abriu a janela."""
    came = urlsplit(request.referrer or "")
    return f"{path}?{came.query}" if came.path == path and came.query else path


@bp.route("/crm/contatos/<int:contact_id>/pipeline", methods=["GET", "POST"])
def crm_contact_pipeline(contact_id):
    """Um contato da base vai para o pipeline, com o histórico dele no Pipedrive (2.0.0-alfa.202)."""
    from ..models import Contact

    contact = db.session.get(Contact, contact_id) or abort(404)
    return _to_pipeline(contact, _came_from(url_for("v2_main.base_detail", base_id=contact.base_id)))


@bp.route("/crm/contatos/<int:contact_id>/feitos", methods=["GET", "POST"])
def crm_contact_done(contact_id):
    """Contatos feitos com um lead da base: ver, trazer do Pipedrive o que falta e registrar à mão (2.0.0-alfa.206)."""
    from ..metrics import contact_history
    from ..models import Base, Contact
    from . import contato_historico as done

    contact = db.session.get(Contact, contact_id) or abort(404)
    back, form = _came_from(url_for("v2_main.base_detail", base_id=contact.base_id)), request.form
    if request.method == "GET":
        others = (db.session.query(Base.name).join(Contact, Contact.base_id == Base.id)
                  .filter(Contact.phone == contact.phone, Base.id != contact.base_id).order_by(Base.name))
        return render_template("v2/contato_historico.html", contact=contact, back=back, history=contact_history(contact),
                               manual=done.manual_rows(contact), other_bases=[n for (n,) in others], today=today_br(),
                               action=url_for("v2.crm_contact_done", contact_id=contact.id), **_common())
    try:
        if form.get("acao") == "pipedrive":
            flash(done.refresh(contact), "success")
        elif form.get("acao") == "apagar":
            done.remove(contact, form.get("registro"))
            flash("Registro apagado.", "success")
        else:
            times = done.add(contact, form.get("canal", ""), form.get("data"), form.get("vezes"), current_user.id)
            flash(f"{times} contato{'s registrados' if times > 1 else ' registrado'} em {contact.full_name}.", "success")
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    return redirect(back)


@bp.route("/crm/pipedrive")
def crm_pipe_search():
    """Buscar no Pipedrive (2.0.0-alfa.204): uma pessoa de lá, esteja ou não numa base, para trazer com o histórico."""
    from . import base_pipeline, pipe_busca

    if not crm.can_open() or not base_pipeline.entries(current_user):
        abort(403)
    return render_template("v2/crm_pipe_busca.html",
                           found=pipe_busca.search(request.args.get("busca"), request.args.get("la") == "1"),
                           stage_label=crm.stage_label, **_common())


@bp.route("/crm/pipedrive/<int:person_id>/pipeline", methods=["GET", "POST"])
def crm_pipe_person(person_id):
    from ..models import Contact, PipedrivePerson
    from . import base_pipeline

    person = db.session.get(PipedrivePerson, person_id) or abort(404)
    phones = person.phone_list
    phone = crm.typed_phone(request.form.get("telefone")) if request.method == "POST" else (phones[0] if phones else None)
    back = _came_from(url_for("v2.crm_pipe_search"))
    if request.method == "POST" and not phone:
        flash("Telefone inválido: use DDD + número (10 ou 11 dígitos).", "error")
        return redirect(back)
    # se algum telefone da pessoa já tem card ou está numa base, é esse cadastro que vale
    numbers = [n for p in [phone, *phones] if p for n in crm._same_phones(p)]
    card = V2Lead.query.filter(V2Lead.phone.in_(numbers)).order_by(V2Lead.id.desc()).first() if numbers else None
    source = Contact.query.filter(Contact.phone.in_(numbers)).order_by(Contact.id).first() if numbers else None
    if source is None:
        source = base_pipeline.Source(person.name or f"Pessoa {person.id}", phone, next(iter(person.email_list), None))
    return _to_pipeline(source, back, person, card)


def _to_pipeline(source, back, person=None, card=None):
    """Janela Levar para o pipeline e o envio dela. source: Contact ou base_pipeline.Source."""
    from . import base_pipeline, pipe_historico

    options = base_pipeline.entries(current_user)
    if not crm.can_open() or not options:
        abort(403)
    pid = person.id if person is not None else None
    card = card or base_pipeline.card_for(source)
    if card is not None:  # quem já tem card só pode ir para o onboarding (contrato ganho fora daqui)
        options = [o for o in options if o[0] == "onboarding" and not card.onb_stage]
    if request.method == "GET":
        people = pipe_historico._with(pipe_historico.person_ids(source.phone, source.email), pid)
        won = pipe_historico.won_deal(people)
        won_on = to_brasilia(won.won_time).date() if won is not None and won.won_time else None
        mark = no_pipe.index().find(source.phone, source.email)
        first = "onboarding" if won is not None and not (mark and mark.open_deal) else ""
        return render_template("v2/contato_pipeline.html", contact=source, options=options, back=back, card=card,
                               action=url_for("v2.crm_pipe_person", person_id=pid) if pid else
                               url_for("v2.crm_contact_pipeline", contact_id=source.id),
                               phones=person.phone_list if pid else None, won=won, won_on=won_on, today=today_br(),
                               start=next((f for f, _k, _l in options if f == first), options[0][0] if options else ""),
                               found=pipe_historico.collect(source.phone, source.email, remote=False, person_id=pid),
                               pipe=pipe_historico, mark=mark, stage_label=crm.stage_label,
                               owner=pipe_historico.owner_of(source.phone, source.email, pid), sdrs=crm.sdr_choices(),
                               closers=crm.closer_choices(), impls=crm.implantador_choices(), **_common())
    form = request.form
    if card is not None and (form.get("etapa") != base_pipeline.ONB_ENTRY or not options):
        flash(f"{card.name} já tem card no Pipeline.", "error")
        return redirect(back)
    history = pipe_historico.collect(source.phone, source.email, person_id=pid) if form.get("historico") == "1" else None
    try:
        if card is not None:
            # travado até gravar: com dois cliques juntos, o segundo já vê o card no onboarding
            lead = V2Lead.query.filter_by(id=card.id).with_for_update().populate_existing().one()
            base_pipeline.to_onboarding(lead, form, current_user)
            brought = pipe_historico.save(lead, history) if history is not None else 0
            db.session.commit()
        else:
            lead, brought = base_pipeline.add_contact(source, form.get("etapa", ""), form.get("sdr"), form.get("closer"),
                                                      current_user, history, form)
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
        return redirect(back)
    text = f"{lead.name} agora está em {crm.stage_label(lead)}."
    if history is not None and (brought or history.warning):
        text += " " + pipe_historico.said(brought, history)
    flash(text, "success")
    return redirect(back)


@bp.route("/crm/leads/<int:lead_id>/historico-pipedrive", methods=["POST"])
def crm_lead_pipe_history(lead_id):
    """Traz para um card que já existe o histórico do Pipedrive; de novo, só o que falta (2.0.0-alfa.202)."""
    from . import pipe_historico

    lead = _lead(lead_id)
    found = pipe_historico.collect(lead.phone, lead.email)
    # a linha fica travada até gravar: com dois cliques juntos, o segundo já vê o que o primeiro trouxe
    lead = V2Lead.query.filter_by(id=lead.id).with_for_update().populate_existing().one()
    brought = pipe_historico.save(lead, found)
    db.session.commit()
    flash(pipe_historico.said(brought, found), "error" if found.warning else "success")
    return redirect(url_for("v2.crm_lead", lead_id=lead.id) + "#registros")


@bp.route("/crm/funil-prospeccao/devolver", methods=["POST"])
def crm_devolver_base():
    """Desfaz cards de Lead novo que vieram de uma base e ainda não foram trabalhados (voltam para a base)."""
    from . import base_pipeline

    if not crm.is_team():
        abort(403)
    try:
        done, kept = base_pipeline.return_to_base(request.form.getlist("lead"))
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        text = f"{done} card(s) desfeito(s): os contatos voltaram a ficar só na base."
        if kept:
            text += (f" {kept} ficaram no Pipeline: só volta o card que veio de uma base e ainda não teve nada "
                     "feito (atividade, anotação, mudança de etapa).")
        flash(text, "success" if done else "info")
    back = request.form.get("voltar") or ""
    return redirect(back if back.startswith("/v2/") else url_for("v2.crm_sdr"))


@dataclass
class _Done:
    """Atividade concluída ou cancelada no registro do lead (entra nas fases da jornada como os outros registros)."""
    act: object
    at: object
    kind: str = "atividade"
    funnel: str | None = None
    to_stage: str | None = None
    id: int = 0


SDR_BAR = ["novo", "tentativa", "retorno", "reagendar", "reuniao", "realizada"]  # realizada: 2.0.0-alfa.74
SALES_BAR = ["reuniao", "aguarda_cof", "cof", "apto_cfe", "alinhamentos", "assinatura"]
ONB_BAR = ["inicio", "implantacao"]
BARS = {"sdr": SDR_BAR, "vendas": SALES_BAR, "onboarding": ONB_BAR}
NEG_RESULTS = ("nao_con", "nao_confirmou", "nao_atendeu", "wa_nao", "meet_noshow_lead", "meet_noshow_closer")


KEPT_FUNNEL = "v2_lead_funil"


def _kept_funnel(lead: V2Lead) -> str | None:
    """Pipeline em que a ficha estava, quando a pessoa volta para ela depois de uma ação feita nela (agendar,
    concluir atividade, salvar dados…): a ação redireciona para a ficha sem o ?funil=."""
    came_from = urlsplit(request.referrer or "").path
    if came_from.rstrip("/").endswith(f"/crm/leads/{lead.id}"):
        return dict(_kept()).get(lead.id)
    return None


def _kept() -> list:
    """[lead, pipeline] das últimas fichas abertas: cada aba do navegador continua no pipeline dela (2.0.0-alfa.250)."""
    kept = session.get(KEPT_FUNNEL)
    return kept if isinstance(kept, list) else []


@bp.route("/crm/leads/<int:lead_id>")
def crm_lead(lead_id):
    lead = _lead(lead_id)
    is_new = crm.waiting(lead)
    if is_new and not crm.is_team():
        flash(f"{lead.name} está em Lead novo. Dê o play no card para iniciar o contato e abrir a ficha.", "info")
        return redirect(url_for("v2.crm_sdr", busca=lead.phone or lead.name))
    atividades.safe_expire()
    meetings = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id).all()
    qual_acts = crm.qual_activities(lead)
    show = {"sdr": crm.can_work_sdr(lead), "sales": crm.can_work_sales(lead), "onb": crm.can_work_onb(lead)}
    team = crm.is_team()
    funnel = "vendas" if lead.sales_stage and (show["sales"] or team) else "sdr"
    if lead.onb_stage and (show["onb"] or team or not show["sales"]):
        funnel = "onboarding"
    # líder e admin trocam entre os funis por onde o lead passou; o closer vê o lead (leitura) no Ganho
    wanted = request.args.get("funil")
    if wanted is None:
        wanted = _kept_funnel(lead)  # depois de uma ação na ficha, continua no pipeline em que estava (2.0.0-alfa.68)
    passed = {"sdr": True, "vendas": bool(lead.sales_stage), "onboarding": bool(lead.onb_stage)}
    who = {"sdr": "sdr", "vendas": "sales", "onboarding": "onb"}
    if wanted in passed and passed[wanted] and (team or show[who[wanted]]):
        funnel = wanted
    session[KEPT_FUNNEL] = [*(k for k in _kept() if k[0] != lead.id), [lead.id, funnel]][-10:]
    events = crm.events(lead)
    done = atividades.closed_of(lead)
    calls = telefonia.of_lead(lead)
    items = sorted(events + [_Done(a, a.done_at or a.due_at) for a in done], key=lambda e: e.at, reverse=True)
    finished = [i for i in items if i.kind == "atividade" and not i.act.cancelled]  # de qualquer responsável
    pending = atividades.shown_of(lead)  # cada um vê só as próprias atividades (2.0.0-alfa.147)
    files = {}
    for f in V2LeadFile.query.filter_by(lead_id=lead.id).order_by(V2LeadFile.id).all():
        files.setdefault(f.event_id, []).append(f)
    acts_kinds = ("agenda", "whatsapp", "ligacao", "pd_ativ")
    counts = {"all": len(items), "act": sum(1 for i in items if i.kind == "atividade" or i.kind in acts_kinds),
              "note": sum(1 for i in items if i.kind in ("nota", "pd_nota")),
              "sys": sum(1 for i in items if i.kind not in ("atividade", "nota", "pd_nota") + acts_kinds)}
    totals = crm.stage_totals(lead, funnel)
    bar_keys = BARS[funnel]
    current = {"sdr": lead.sdr_stage, "vendas": lead.sales_stage, "onboarding": lead.onb_stage}[funnel]
    targets = dict({"sdr": crm.sdr_targets, "vendas": crm.sales_targets, "onboarding": crm.onb_targets}[funnel](lead))
    can_move = show[{"sdr": "sdr", "vendas": "sales", "onboarding": "onb"}[funnel]]
    if funnel == "vendas" and lead.onb_stage:
        can_move = False  # depois do ganho o funil de vendas fica só para leitura
    cof_wait = crm.cof_wait(lead) if funnel == "vendas" else ""
    labels = crm.FUNNEL_LABELS[funnel]
    index = bar_keys.index(current) if current in bar_keys else len(bar_keys)
    bar = [{"key": k, "label": labels[k], "time": atividades.duration(totals[k]).split(" ")[0] if k in totals else "",
            "full": atividades.duration(totals[k]) if k in totals else "", "current": k == current,
            "done": i < index and k in totals,
            "can": can_move and not is_new and (k in targets or (funnel == "sdr" and k == "reuniao" and current in
                                                  crm.CAN_SCHEDULE
                                                  and crm.open_meeting(lead) is None)),
            "why": (cof_wait if k in crm.AFTER_COF else crm.ONLY_FORWARD if i < index and current != "perda" else "")
            if funnel == "vendas" and can_move and k not in targets and k != current else
            crm.ONLY_AFTER_MEETING if (funnel, k) == ("sdr", "reagendar") and k not in targets and current in ("tentativa", "retorno")
            else ""}
           for i, k in enumerate(bar_keys)]
    # no onboarding, as etapas são as semanas do painel de implantação (2.0.0-alfa.192)
    if funnel == "onboarding" and (plan := onboarding.ensure_plan(lead)) is not None and lead.onb_stage in crm.ONB_OPEN:
        db.session.commit()
        bar = [{"key": w, "label": f"Semana {w}", "full": "", "current": w == plan.week, "done": w < plan.week,
                "can": can_move and w != plan.week} for w in onboarding.WEEKS]
    data = lead.fields()
    cliente_req = [lead.name, lead.phone, lead.email, lead.origin]
    origins = list(dict.fromkeys(crm.ORIGINS + ([lead.origin] if lead.origin else [])))
    times = {f: crm.stage_times(lead, f) for f in ("sdr", "vendas", "onboarding")} \
        if current_user.is_admin or current_user.is_master else None  # só o admin (2.0.0-alfa.85)
    open_lead = atividades.is_open_lead(lead)
    if funnel != "onboarding" and lead.onb_stage:
        open_lead = False  # a visão de um funil anterior fica só para leitura
    from . import cof_telas

    cof_pode = crm.secoes.can("cof")
    cofs = cof_telas.do_lead(lead) if cof_pode else []
    from . import cof_publico, cof_views, dados_lead, ficha_status, pagamento

    from .cof_envio import no_pipeline

    # o menu fica no pipeline mostrado (2.0.0-alfa.68); no Onboarding, também ao abrir o perfil pelo painel
    g.v2_menu_key = {"sdr": "crm.sdr", "vendas": "crm.vendas", "onboarding": "onboarding.implantacao"}[funnel]

    can_delete = crm.can_delete_any()
    return render_template("v2/crm_lead.html", lead=lead, can_delete=can_delete,
                           delete_summary=crm.delete_summary(lead) if can_delete else [], no_pipe=no_pipe.of_lead(lead) if atividades.is_open_lead(lead) else None, has_plan=onboarding.has_plan(lead),
                           unit=onboarding.unit_rows(lead), step_titles=onboarding.step_titles(lead), cofs=cofs, cof=cof_telas, cof_pode=cof_pode,
                           cof_ficha=cof_views.da_ficha(lead, cofs) if cof_pode else {},
                           cof_no_pipeline=no_pipeline(lead),
                           pagamento=pagamento.da_ficha(lead) if funnel != "sdr" and lead.sales_stage and show["sales"] else None,
                           status_qual=ficha_status.qualificacao(lead), status_meet=ficha_status.agendamento(lead, meetings),
                           cof_ligado=cof_pode and cof_publico.ligado(), items=items, journey=crm.journey(items),
                           finished=finished, notes=[i for i in items if i.kind in ("nota", "pd_nota")],
                           meetings=meetings, open_meeting=crm.open_meeting(lead), funnel=funnel, bar=bar,
                           sdr_targets=crm.sdr_targets(lead),
                           origin_place=crm.origin_place(lead) if current_user.is_admin else None,
                           home_base=dados_lead.home_base(lead), bases=crm.origin_bases(), individual=crm.INDIVIDUAL,
                           held_by_meeting=crm.MEETING_HOLDS if crm.open_meeting(lead) is not None and current == "reuniao"
                           else "",
                           sales_targets=[] if lead.onb_stage else crm.sales_targets(lead),
                           onb_targets=crm.onb_targets(lead), onb_lost=crm.ONB_LOST,
                           implantadores=crm.implantador_choices(), consultores=crm.consultor_choices(),
                           sdr_lost=crm.SDR_LOST, sales_lost=crm.SALES_LOST, closers=crm.closers_only(),
                           sdrs=crm.sdr_choices(), show=show, times=times, can_record=crm.can_record,
                           can_change_meeting=_shows_change, results=crm.RESULTS, pending=pending,
                           has_activity=bool(pending or atividades.with_activity([lead.id])), files=files, counts=counts, data=data,
                           qual_fields=crm.QUAL_FIELDS,
                           qual_left=crm.qual_missing(lead), qual_acts=qual_acts, qual_call=telefonia.of_qualification(lead, qual_acts),
                           act_calls=telefonia.of_activities(calls, done), talked=telefonia.talked(calls),
                           live_call=next((c for c in calls if telefonia.record_state(c) == "andamento"), None), call_at={(c.user_id, c.started_at): c for c in calls}, cliente_count=sum(1 for v in cliente_req if v),
                           origins=origins, open_lead=open_lead, is_new=is_new, play_blocker=crm.play_blocker(lead, current_user) if is_new else None,
                           templates=atividades.templates(),
                           can_act=(show["sdr"] or show["sales"] or show["onb"]) and (team or show["onb"]
                                                                                       or not lead.onb_stage),
                           neg_results=NEG_RESULTS,
                           users=crm.team_choices(), can_complete=atividades.can_complete,
                           wa_locked=atividades.wa_locked, lock_tip=atividades.lock_tip,
                           reply_status=atividades.reply_status, answered=atividades.answered, reply_tip=atividades.reply_tip,
                           duration=atividades.duration, **_common())


@bp.route("/crm/leads/<int:lead_id>/arquivos/<int:file_id>")
def crm_lead_file(lead_id, file_id):
    lead = _lead(lead_id)
    item = db.session.get(V2LeadFile, file_id)
    if item is None or item.lead_id != lead.id:
        abort(404)
    return send_file(io.BytesIO(item.content), download_name=item.filename, as_attachment=True)


@bp.route("/crm/leads/<int:lead_id>/qualificacao", methods=["POST"])
def crm_qualificacao(lead_id):
    lead = _act(lead_id, "sdr")
    try:
        crm.save_qualification(lead, request.form, current_user.id,
                               activity=crm.activity_of(lead, request.form.get("atividade")))
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Qualificação salva: {crm.qual_count(lead)} de {len(crm.QUAL_REQUIRED)} respostas.", "success")
    return _back(lead)


def _act(lead_id: int, who: str):
    lead = _lead(lead_id)
    allowed = crm.can_work_sdr(lead) if who == "sdr" else crm.can_work_sales(lead) if who == "sales" else \
        crm.can_work_onb(lead) if who == "onb" else (
            crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead))
    if not allowed:
        abort(403)
    return lead


@bp.route("/crm/leads/<int:lead_id>/play", methods=["POST"])
def crm_play(lead_id):
    """Play do card em Lead novo: leva para Tentativa de contato com o SDR que clicou e continua no pipeline."""
    try:
        seen = ver_como.seen()  # admin master vendo como o SDR: o lead fica com o SDR, e o registro, no nome do admin
        lead = crm.play(lead_id, seen if seen is not None and crm.is_sdr(seen) else current_user, by=current_user.id)
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        flash(f"{lead.name} agora está em {crm.SDR_LABEL[lead.sdr_stage]}.", "success")
    back = request.form.get("voltar") or ""
    return redirect(back if back.startswith("/v2/") and "//" not in back else url_for("v2.crm_sdr"))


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
        meeting = crm.schedule(lead, request.form, current_user.id,
                               activity=crm.activity_of(lead, request.form.get("atividade")))
    except crm.Refused as refused:
        flash(str(refused), "error")
        return _back(lead, "#agendar")
    flash(f"Reunião agendada para {meeting.starts_at:%d/%m/%Y %H:%M}.", "success")
    return _back(lead)


@bp.route("/crm/agenda-closers/livres")
def crm_closers_livres():
    """Closers livres na data e hora escolhidas (2.0.0-alfa.189): as opções do campo Closer e por que os outros não estão."""
    from . import agenda

    if not crm.can_open():
        abort(404)
    when, skip = crm.parse_when(request.args.get("quando")), request.args.get("reuniao", type=int)
    if when is None:
        abort(400)
    if when <= crm.now_br():
        return jsonify(options="", note="Escolha uma data e hora futuras.", closed=True)
    free, busy, off = agenda.split(when, skip)
    why = [f"{label}: {', '.join(u.display_name for u in who)}" for label, who in
           (("Em reunião", busy), ("Fora do horário de operação", off)) if who]
    return jsonify(options="".join(fotos.person_option(u) for u in free), note=" · ".join(why))


@bp.route("/crm/agenda-closers")
def crm_agenda_closers():
    """A semana dos closers em calendário, por cima do agendamento da reunião (2.0.0-alfa.189)."""
    from . import agenda

    if not crm.can_open():
        abort(404)
    try:
        day = datetime.strptime(request.args.get("dia", ""), "%Y-%m-%d").date()
    except ValueError:
        day = today_br()
    return render_template("v2/_agenda_closers.html", weekdays=atividades.WEEKDAYS, months=atividades.MONTHS,
                           **agenda.week(day, request.args.get("reuniao", type=int)))


def _can_change_meeting(meeting: V2Meeting, lead: V2Lead) -> bool:
    """Remarcar e cancelar são do SDR do lead, do closer da reunião e do time (2.0.0-alfa.91)."""
    return meeting.status == "agendada" and (crm.can_work_sdr(lead) or crm.can_record(meeting))


def _shows_change(meeting: V2Meeting, lead: V2Lead) -> bool:
    return _can_change_meeting(meeting, lead) and not crm.meeting_passed(meeting)


def _refuse_passed(meeting: V2Meeting) -> None:
    """A ficha pode ter sido aberta antes do horário: a API também recusa."""
    if meeting.status == "agendada" and crm.meeting_passed(meeting):
        raise crm.Refused(crm.MEETING_PASSED)


@bp.route("/crm/reunioes/<int:meeting_id>/remarcar", methods=["POST"])
def crm_meeting_reschedule(meeting_id):
    old = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(old.lead_id)
    if old.status == "agendada" and not _can_change_meeting(old, lead):
        abort(403)
    try:
        _refuse_passed(old)
        meeting = crm.schedule(lead, request.form, current_user.id, replacing=old)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Reunião remarcada para {meeting.starts_at:%d/%m/%Y às %H:%M}.", "success")
    return _back(lead)


@bp.route("/crm/reunioes/<int:meeting_id>/cancelar", methods=["POST"])
def crm_meeting_cancel(meeting_id):
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if meeting.status == "agendada" and not _can_change_meeting(meeting, lead):
        abort(403)
    try:
        _refuse_passed(meeting)
        crm.cancel_meeting(meeting, request.form, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Reunião cancelada: {lead.name} voltou para {crm.SDR_LABEL[lead.sdr_stage]}, com o SDR.", "success")
    return _back(lead)


@bp.route("/crm/reunioes/<int:meeting_id>/resultado", methods=["POST"])
def crm_meeting_result(meeting_id):
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if not crm.can_record(meeting):
        abort(403)
    try:
        crm.record_result(meeting, request.form.get("resultado", ""), request.form.get("obs", ""), current_user.id,
                          form=request.form)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        flash(f"Resultado registrado: {crm.MEETING_STATUS[meeting.status]}.", "success")
        if meeting.status == "compareceu" and meeting.granola_link:
            _summarize(meeting)
    return _back(lead)


NOT_RECORDED = "Registrado: a reunião não foi gravada."


def _summarize(meeting: V2Meeting) -> None:
    """Lê o Granola depois do resultado gravado: se o site falhar, o resultado fica e dá para tentar de novo."""
    try:
        resumo_reuniao.generate(meeting, current_user.id)
    except resumo_reuniao.SummaryError as error:
        db.session.rollback()
        flash(f"O resumo da reunião não foi criado. {error}", "warning")
    else:
        flash("Resumo da reunião criado. Ele fica na seção Reunião da ficha do lead.", "success")


@bp.route("/crm/reunioes/<int:meeting_id>/granola", methods=["POST"])
def crm_meeting_granola(meeting_id):
    """Informar ou trocar o link do Granola depois do resultado (e tentar de novo, se o site não respondeu)."""
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if not crm.can_record(meeting):
        abort(403)
    if meeting.status != "compareceu" or meeting.mode != "presencial":
        abort(404)
    try:
        crm.set_held_link(meeting, request.form)
        db.session.commit()
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        if meeting.no_record:
            flash(NOT_RECORDED, "success")
        else:
            _summarize(meeting)
    return _back(lead, "#agendamento")


@bp.route("/crm/reunioes/<int:meeting_id>/gravacao", methods=["POST"])
def crm_meeting_recording(meeting_id):
    """Informar ou trocar o link da reunião online gravada depois do resultado (2.0.0-alfa.98)."""
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if not crm.can_record(meeting):
        abort(403)
    if meeting.status != "compareceu" or meeting.mode != "online":
        abort(404)
    try:
        crm.set_held_link(meeting, request.form)
        db.session.commit()
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        if meeting.no_record:
            flash(NOT_RECORDED, "success")
            return _back(lead, "#agendamento")
        time_ = f" Duração da reunião: {telefonia.clock(meeting.record_seconds)}." if meeting.record_seconds else ""
        flash(f"Link da reunião gravada salvo.{time_}", "success")
    return _back(lead, "#agendamento")


@bp.route("/crm/reunioes/<int:meeting_id>/duracao", methods=["POST"])
def crm_meeting_duration(meeting_id):
    """Lê a duração do link que acabou de ser colado (2.0.0-alfa.101). Nada é gravado: quem grava é Salvar. Em site que o
    servidor não conhece, `navegador` pede para a tela tentar abrir o vídeo direto."""
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    _lead(meeting.lead_id)
    if not crm.can_record(meeting):
        abort(403)
    link = (request.form.get("link") or "").strip()[:crm.MAX_PASTED_LINK]
    if not duracao_reuniao.knows(link):
        return jsonify(segundos=0, navegador=True, aviso=duracao_reuniao.UNREADABLE)
    video = duracao_reuniao.browser_video(link)  # Teams: se o servidor não abrir, o navegador tenta (2.0.0-alfa.108)
    tip = duracao_reuniao.TEAMS_TIP if duracao_reuniao.is_sharepoint(link) else \
        duracao_reuniao.DRIVE_TIP if duracao_reuniao.is_drive(link) else duracao_reuniao.UNREADABLE
    return jsonify(segundos=duracao_reuniao.seconds(link) or 0, navegador=bool(video), video=video, aviso=tip)


@bp.route("/crm/reunioes/<int:meeting_id>/resumo.pdf")
def crm_meeting_summary(meeting_id):
    meeting = db.session.get(V2Meeting, meeting_id) or abort(404)
    lead = _lead(meeting.lead_id)
    if not meeting.summary:
        abort(404)
    closer = crm.people().get(meeting.closer_id)
    content = resumo_reuniao.pdf(meeting, lead.name, closer.display_name if closer else "—")
    response = send_file(io.BytesIO(content), mimetype="application/pdf",
                         download_name=f"Resumo da reunião - {lead.name}.pdf")
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.route("/crm/leads/<int:lead_id>/vendas", methods=["POST"])
def crm_move_sales(lead_id):
    lead = _act(lead_id, "sales")
    try:
        crm.move_sales(lead, request.form.get("etapa", ""), current_user.id, request.form.get("motivo", ""),
                       request.form.get("obs", ""), implantador=request.form.get("implantador"))
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        message = f"{lead.name} agora está em {crm.SALES_LABEL[lead.sales_stage]} no funil de vendas."
        if lead.sales_stage == "ganho" and lead.impl_id:
            message += f" O onboarding começou com {crm.people()[lead.impl_id].display_name}."
        flash(message, "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/onboarding", methods=["POST"])
def crm_move_onb(lead_id):
    lead = _act(lead_id, "onb")
    try:
        crm.move_onb(lead, request.form.get("etapa", ""), current_user.id, request.form.get("motivo", ""),
                     request.form.get("obs", ""), consultor=request.form.get("consultor"))
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        message = f"{lead.name} agora está em {crm.ONB_LABEL[lead.onb_stage]} no onboarding."
        if lead.onb_stage == "ganho" and lead.consultor_id:
            message += f" Segue para o Ongoing com {crm.people()[lead.consultor_id].display_name}."
        flash(message, "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/dados", methods=["POST"])
def crm_edit(lead_id):
    lead = _lead(lead_id)
    if not (crm.can_work_sdr(lead) or crm.can_work_onb(lead)):  # no onboarding, o implantador também corrige os dados
        abort(403)
    from . import dados_lead

    modal = request.headers.get("X-Modal-Form") == "1"
    try:
        changes = dados_lead.save(lead, request.form, current_user.id, confirmed=request.form.get("confirmado") == "1")
        if crm.is_team():
            for role in crm.OWNER_ROLES:
                if role in request.form and crm.set_owner(lead, role, request.form.get(role), current_user.id):
                    changes.append(role)
    except dados_lead.NeedsConfirm as ask:
        view = {"plan": ask.plan, "lead": lead, "labels": dados_lead.LABELS, "individual": crm.INDIVIDUAL,
                "sent": [(k, v) for k, v in request.form.items(multi=True) if k not in ("csrf_token", "confirmado")]}
        if modal:
            return jsonify({"dialog": render_template("v2/_lead_dados_confirma.html", janela=True, **view)})
        return render_template("v2/lead_dados_confirma.html", **view)
    except crm.Refused as refused:
        if modal and refused.field:  # a mensagem vai para baixo do campo, em vermelho; o formulário fica como está
            db.session.rollback()
            return jsonify({"errors": [str(refused)], "field": refused.field})
        flash(str(refused), "error")
    else:
        flash("Dados salvos." if changes else "Nada mudou nos dados.", "success")
    return _back(lead)


@bp.route("/crm/leads/<int:lead_id>/pagamento", methods=["POST"])
def crm_pagamento(lead_id):
    from . import pagamento

    lead = _act(lead_id, "sales")
    if not lead.sales_stage:
        abort(404)
    try:
        changed = pagamento.save(lead, request.form, current_user.id)
    except crm.Refused as refused:
        db.session.rollback()
        flash(str(refused), "error")
    else:
        flash("Pagamento salvo." if changed else "Nada mudou no pagamento.", "success")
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
        # a data é a do registro (2.0.0-alfa.62); o master ainda corrige depois em Alterar data, no registro
        crm.add_note(lead, request.form.get("texto", ""), current_user.id, files=request.files.getlist("arquivos"))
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
    atividades.safe_expire()  # antes de montar as colunas: o card que venceu já aparece na etapa nova
    owner = _owner_arg()
    search = request.args.get("busca", "")
    columns = crm.board(funnel, owner, search, full=request.args.get("etapa", ""))
    ids = [lead.id for col in columns for lead in col.leads]
    choices = {"sdr": crm.sdr_choices, "vendas": crm.closer_choices, "onboarding": crm.implantador_choices}[funnel]()
    waiting = [lead for col in columns for lead in col.leads if crm.waiting(lead)]
    cards = onboarding.cards([l for col in columns for l in col.leads]) if funnel == "onboarding" else {}
    return render_template(template, columns=columns, onb_cards=cards, base_of=crm.base_names(waiting),
                           play_blockers={lead.id: crm.play_blocker(lead, current_user) for lead in waiting}, owner=owner, search=search, choices=choices,
                           open_meetings=crm.meetings_by_lead(ids), meeting_modes=crm.modes_by_lead(ids),
                           moves=crm.board_moves(funnel, [l for col in columns for l in col.leads], current_user), waiting=crm.waiting,
                           nexts=atividades.next_by_lead(ids), busy=atividades.with_activity(ids), max_cards=crm.MAX_CARDS, funnel=funnel,
                           me=current_user, **_common())


@bp.route("/crm/funil-prospeccao")
def crm_sdr():
    return _board("sdr", "v2/crm_funil.html")


@bp.route("/crm/funil-vendas")
def crm_vendas():
    return _board("vendas", "v2/crm_funil.html")


@bp.route("/onboarding/funil")
def crm_onboarding():
    return _board("onboarding", "v2/crm_funil.html")


@bp.route("/crm/reunioes")
def crm_reunioes():
    """A tela Reuniões saiu na 2.0.0-alfa.28: o endereço antigo leva às reuniões realizadas do Painel."""
    return redirect(url_for("v2.crm_painel", parte="realizadas", periodo="mes"))

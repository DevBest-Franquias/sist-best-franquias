import io
from datetime import date, datetime

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from openpyxl import Workbook
from sqlalchemy import func, select

from .importers import clean_description, create_base, import_activities, import_contacts
from .metrics import base_summaries, base_summary, contact_history, contacts_query, ddd_counts
from .models import (
    CHANNELS,
    DEFAULT_BASE_CHANNELS,
    PipedriveStage,
    PipedriveUser,
    sdr_users,
    PIPEDRIVE_UPLOAD_PREFIX,
    UNDO_WINDOW,
    Activity,
    ActivityUpload,
    Base,
    BaseFile,
    Contact,
    db,
    utcnow,
)
from .normalize import (
    first_name_of,
    format_datetime_br,
    format_phone,
    normalize_email,
    normalize_name,
    normalize_phone,
)
from .permissions import admin_required
from .cadence import max_attempts
from .priority import BASE_PRIORITIES, TIER_FILTERS, TIERS, contact_signals, contact_tiers, pyramid
from .spreadsheet import SpreadsheetError, read_spreadsheet

bp = Blueprint("main", __name__)

PAGE_SIZE = 50


@bp.before_request
@login_required
def require_login():
    """Todas as páginas deste blueprint exigem login."""


def _read_uploaded_sheet():
    file = request.files.get("file")
    if not file or not file.filename:
        raise SpreadsheetError("Selecione uma planilha.")
    return read_spreadsheet(file.filename, file.read())


# ---------------------------------------------------------------------- dashboard


@bp.route("/")
def dashboard():
    # Bases em foco do gestor primeiro (a ordem entre as demais continua a mesma)
    summaries = sorted(base_summaries(), key=lambda s: not s.base.is_focus)
    totals = {
        "bases": len(summaries),
        "contacts": sum(s.total for s in summaries),
        "worked": sum(s.worked_any for s in summaries),
    }
    totals["worked_percent"] = 100.0 * totals["worked"] / totals["contacts"] if totals["contacts"] else 0.0
    return render_template("dashboard.html", summaries=summaries, totals=totals)


# -------------------------------------------------------------------------- bases


@bp.route("/bases/nova", methods=["GET", "POST"])
def new_base():
    """Adicionar contatos: criando uma base nova ou numa base já existente."""
    bases = db.session.scalars(select(Base).order_by(Base.name)).all()
    form = {
        # a janela Importar base da 2.x (2.0.0-alfa.60) manda só a base: "nova" cria uma, um número usa a que existe
        "mode": request.values.get("mode") or ("existente" if request.values.get("base_id", "nova") != "nova" else "nova"),
        "name": request.form.get("name", ""),
        "description": request.form.get("description", ""),
        "base_id": request.values.get("base_id", type=int),
        "channels": request.form.getlist("canais") if request.method == "POST" else list(DEFAULT_BASE_CHANNELS),
    }
    if request.method == "POST":
        try:
            sheet = _read_uploaded_sheet()
            if form["mode"] == "existente":
                base = db.session.get(Base, form["base_id"]) if form["base_id"] else None
                if base is None:
                    raise SpreadsheetError("Selecione a base que vai receber os contatos.")
                # Telefones que já estão na base são ignorados; entram só os novos
                report = import_contacts(base, sheet, user=current_user)
                db.session.commit()
                title = "Contatos adicionados"
            else:
                base, report = create_base(form["name"], sheet, user=current_user, description=form["description"])
                base.set_channels(form["channels"])
                db.session.commit()
                title = "Base criada"
        except SpreadsheetError as exc:
            db.session.rollback()
            flash(str(exc), "error")
            return render_template("base_new.html", form=form, bases=bases), 400
        return render_template("import_result.html", base=base, report=report, title=title)
    return render_template("base_new.html", form=form, bases=bases)


# Opções do filtro de contatos (múltipla escolha)
STATUS_OPTIONS = [("nao_contatados", "Nunca contatados"), ("contatados", "Já contatados")] + [
    (key, f"Sem {label}") for key, label in CHANNELS.items()
]


def _contact_filters() -> tuple[str, list[str], list[str], list[str]]:
    valid = {key for key, _ in STATUS_OPTIONS}
    statuses = [s for s in request.args.getlist("status") if s in valid]
    ddds = [d for d in request.args.getlist("ddd") if len(d) == 2 and d.isdigit()]
    tiers = [t for t in request.args.getlist("prioridade") if t in TIERS]
    return request.args.get("q", "").strip(), statuses, ddds, tiers


def _tier_ids(tiers_by_contact: dict, chosen: list[str]):
    return None if not chosen else [cid for cid, tier in tiers_by_contact.items() if tier.key in chosen]


@bp.route("/bases/<int:base_id>")
def base_detail(base_id):
    summary = base_summary(base_id) or abort(404)
    search, statuses, ddds, tiers = _contact_filters()
    page = max(request.args.get("pagina", 1, type=int), 1)
    signals = contact_signals(base_id)
    tiers_by_contact = contact_tiers(summary.base, signals)

    query = contacts_query(base_id, search, statuses, ddds, _tier_ids(tiers_by_contact, tiers))
    filtered_total = db.session.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.session.execute(query.limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE)).all()
    pages = max((filtered_total + PAGE_SIZE - 1) // PAGE_SIZE, 1)

    return render_template(
        "base_detail.html",
        summary=summary,
        base=summary.base,
        rows=rows,
        search=search,
        statuses=statuses,
        status_options=[o for o in STATUS_OPTIONS if o[0] not in CHANNELS or o[0] in summary.base.channel_list],
        ddds=ddds,
        ddd_options=ddd_counts(base_id),
        tiers=tiers,
        tier_options=TIER_FILTERS,
        tiers_by_contact=tiers_by_contact,
        signals=signals,
        pyramid=pyramid(tiers_by_contact, signals),
        base_priorities=BASE_PRIORITIES,
        max_attempts=max_attempts(),
        **(_push_context(summary.base, signals, tiers_by_contact)
           if current_user.is_admin and PUSH_TO_PIPEDRIVE else {}),
        page=page,
        pages=pages,
        filtered_total=filtered_total,
    )


@bp.route("/bases/<int:base_id>/importar", methods=["POST"])
def base_import(base_id):
    base = db.session.get(Base, base_id) or abort(404)
    try:
        sheet = _read_uploaded_sheet()
        report = import_contacts(base, sheet, user=current_user)
        db.session.commit()
    except SpreadsheetError as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return redirect(url_for("main.base_detail", base_id=base.id))
    return render_template("import_result.html", base=base, report=report, title="Contatos adicionados")


@bp.route("/bases/<int:base_id>/renomear", methods=["POST"])
def base_rename(base_id):
    """Edita o nome e a descrição da base."""
    base = db.session.get(Base, base_id) or abort(404)
    name = " ".join(request.form.get("name", "").split())
    if not name or len(name) > 200:
        flash("Informe um nome de até 200 caracteres.", "error")
    elif Base.query.filter(func.lower(Base.name) == name.lower(), Base.id != base.id).first():
        flash(f"Já existe uma base chamada '{name}'.", "error")
    else:
        try:
            base.description = clean_description(request.form.get("description"))
        except SpreadsheetError as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.base_detail", base_id=base.id))
        base.name = name
        if "canais" in request.form or request.form.get("canais_enviados"):
            base.set_channels(request.form.getlist("canais"))
        db.session.commit()
        flash("Dados da base salvos.", "success")
    return redirect(url_for("main.base_detail", base_id=base.id))


# Distribuição de leads: o sistema escolhe e manda para o Pipedrive com a etiqueta da base; os SDRs
# trabalham no Pipedrive e o sistema só espelha (sem digitar a mesma coisa duas vezes)
PUSH_TO_PIPEDRIVE = True


def _push_context(base, signals, tiers_by_contact) -> dict:
    from .pipedrive import api_token, milestone_stage
    from .push import plan

    meeting = milestone_stage("reuniao")
    stages = (PipedriveStage.query.filter_by(pipeline_id=meeting.pipeline_id).order_by(PipedriveStage.order_nr).all()
              if meeting else PipedriveStage.query.order_by(PipedriveStage.pipeline_id, PipedriveStage.order_nr).all())
    return {
        "push_plan": plan(base, {"A", "B", "C"}, signals, tiers_by_contact),
        "push_owners": sdr_users(),
        "push_stages": stages,
        "has_token": bool(api_token()),
    }


@bp.route("/bases/<int:base_id>/pipedrive", methods=["POST"])
@admin_required
def base_push(base_id):
    """Envia leads da base para o Pipedrive (pessoa + negócio). Ação do admin, com confirmação."""
    from .pipedrive import PipedriveAPIError
    from .push import MAX_PER_SEND, distribute, plan, send

    if not PUSH_TO_PIPEDRIVE:
        abort(404)
    base = db.session.get(Base, base_id) or abort(404)
    back = redirect(url_for("main.base_detail", base_id=base.id) + "#enviar")
    tiers = {t for t in request.form.getlist("prioridade") if t in ("A", "B", "C")}
    quotas, names = _push_quotas(request.form)
    stage = db.session.get(PipedriveStage, request.form.get("etapa", type=int) or 0)
    if request.form.get("confirmar", "").strip().upper() != "ENVIAR":
        flash("Para confirmar, digite ENVIAR.", "error")
        return back
    if not tiers or not quotas or stage is None:
        flash("Escolha as prioridades, quantos leads cada SDR recebe e a etapa do funil.", "error")
        return back
    if sum(quotas.values()) > MAX_PER_SEND:
        flash(f"No máximo {MAX_PER_SEND} leads por envio (somando todos os SDRs).", "error")
        return back
    assignments = distribute(plan(base, tiers).eligible, quotas)
    if not assignments:
        flash("Nenhum contato dessas prioridades para enviar (os que já estão no Pipedrive ficam de fora).", "error")
        return back
    try:
        result = send(base, assignments, stage.id, current_user.id)
    except PipedriveAPIError as exc:
        flash(str(exc), "error")
        return back
    split = ", ".join(f"{names[o]}: {n}" for o, n in result["by_owner"].items())
    message = f"{result['created']} lead(s) enviado(s) ao Pipedrive na etapa {stage.name}"
    message += f" ({split})" if split else ""
    message += f", com a etiqueta \"{result['label']}\"." if result.get("label") else "."
    if len(assignments) < sum(quotas.values()):
        message += f" Só havia {len(assignments)} contato(s) disponível(is) nessas prioridades."
    if result.get("warning"):
        message += f" Atenção: {result['warning']}."
    if result["error"]:
        flash(message + f" Parou com erro: {result['error']}", "error")
    else:
        flash(message, "success")
    return back


def _push_quotas(form) -> tuple[dict[int, int], dict[int, str]]:
    """Quantos leads cada SDR recebe (campos qtd_<id do Pipedrive>)."""
    quotas, names = {}, {}
    for key, raw in form.items():
        if not key.startswith("qtd_") or not key[4:].isdigit():
            continue
        try:
            amount = int(raw or 0)
        except ValueError:
            continue
        owner = db.session.get(PipedriveUser, int(key[4:])) if amount > 0 else None
        if owner:
            quotas[owner.id] = amount
            names[owner.id] = owner.name or f"Usuário {owner.id}"
    return quotas, names


@bp.route("/bases/<int:base_id>/pipedrive.xlsx")
@admin_required
def base_push_sheet(base_id):
    """Planilha para importar no Pipedrive (Importar dados), com a etiqueta da base. Alternativa ao envio
    pela API: não marca os contatos como enviados."""
    from .push import distribute, label_name, plan

    base = db.session.get(Base, base_id) or abort(404)
    tiers = {t for t in request.args.getlist("prioridade") if t in ("A", "B", "C")} or {"A"}
    quotas, names = _push_quotas(request.args)
    stage = db.session.get(PipedriveStage, request.args.get("etapa", type=int) or 0)
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Pipedrive")
    ws.append(["Pessoa - Nome", "Pessoa - Telefone", "Pessoa - E-mail", "Negócio - Título", "Negócio - Etiqueta",
               "Negócio - Proprietário", "Negócio - Etapa"])
    eligible = plan(base, tiers).eligible
    rows = distribute(eligible, quotas) if quotas else [(c, None) for c in eligible[:20]]
    for contact, owner_id in rows:
        ws.append([contact.full_name, f"+55{contact.phone}", contact.email or "",
                   f"{contact.full_name} — {base.name}"[:255], label_name(base),
                   names.get(owner_id, ""), stage.name if stage else ""])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"{base.name} - para o Pipedrive.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/bases/<int:base_id>/prioridade", methods=["POST"])
@admin_required
def base_priority(base_id):
    base = db.session.get(Base, base_id) or abort(404)
    value = request.form.get("prioridade", "")
    if value not in BASE_PRIORITIES:
        flash("Escolha a prioridade A, B ou C.", "error")
    else:
        base.priority = value
        db.session.commit()
        flash(f"'{base.name}' agora é prioridade {value}. A prioridade dos contatos já foi recalculada.", "success")
    return redirect(url_for("main.base_detail", base_id=base.id))


@bp.route("/bases/<int:base_id>/foco", methods=["POST"])
@admin_required
def base_focus(base_id):
    """Marca (ou tira) a base como foco do gestor, com um recado opcional para o time."""
    base = db.session.get(Base, base_id) or abort(404)
    if request.form.get("acao") == "tirar":
        base.is_focus, base.focus_note, base.focus_by_id, base.focus_at = False, None, None, None
        flash(f"'{base.name}' saiu do foco.", "success")
    else:
        note = " ".join(request.form.get("recado", "").split())
        if len(note) > 200:
            flash("O recado pode ter até 200 caracteres.", "error")
            return redirect(url_for("main.base_detail", base_id=base.id))
        base.is_focus = True
        base.focus_note = note or None
        base.focus_by_id = current_user.id
        base.focus_at = utcnow()
        flash(f"'{base.name}' está em foco: aparece em destaque para todo o time.", "success")
    db.session.commit()
    return redirect(url_for("main.base_detail", base_id=base.id))


@bp.route("/bases/<int:base_id>/excluir", methods=["POST"])
@admin_required
def base_delete(base_id):
    base = db.session.get(Base, base_id) or abort(404)
    if request.form.get("confirm_name", "").strip() != base.name:
        flash("Digite o nome exato da base para confirmar a exclusão.", "error")
        return redirect(url_for("main.base_detail", base_id=base.id))
    Contact.query.filter_by(base_id=base.id).delete()
    BaseFile.query.filter_by(base_id=base.id).delete()
    db.session.delete(base)
    db.session.commit()
    flash(f"Base '{base.name}' excluída. As atividades enviadas continuam salvas.", "success")
    return redirect(url_for("main.dashboard"))


@bp.route("/bases/<int:base_id>/arquivos")
def base_files(base_id):
    """Planilhas originais importadas na base (lista para o modal)."""
    base = db.session.get(Base, base_id) or abort(404)
    files = db.session.scalars(
        select(BaseFile).where(BaseFile.base_id == base.id).order_by(BaseFile.uploaded_at.desc())
    ).all()
    return jsonify({
        "base": base.name,
        "files": [
            {
                "name": f.filename,
                "date": format_datetime_br(f.uploaded_at),
                "by": f.uploaded_by.display_name if f.uploaded_by else None,
                "size": f.size,
                "imported": f.imported,
                "total_rows": f.total_rows,
                "url": url_for("main.base_file_download", file_id=f.id),
            }
            for f in files
        ],
    })


@bp.route("/arquivos/<int:file_id>/baixar")
def base_file_download(file_id):
    file = db.session.get(BaseFile, file_id) or abort(404)
    return send_file(io.BytesIO(file.content), as_attachment=True, download_name=file.filename)


@bp.route("/bases/<int:base_id>/exportar.xlsx")
def base_export(base_id):
    """Exporta os contatos da base; com filtro/busca, só os que estão filtrados."""
    base = db.session.get(Base, base_id) or abort(404)
    search, statuses, ddds, tiers = _contact_filters()
    tiers_by_contact = contact_tiers(base)
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(base.name[:31])
    channels = base.channel_list
    ws.append(["Nome completo", "Primeiro nome", "DDD", "Telefone", "E-mail", "Prioridade", "Motivo da prioridade",
               *[CHANNELS[c] for c in channels], "Total", "Último contato"])
    for row in db.session.execute(contacts_query(base.id, search, statuses, ddds, _tier_ids(tiers_by_contact, tiers))):
        c = row.Contact
        tier = tiers_by_contact.get(c.id)
        ws.append([c.full_name, c.first_name, c.phone[:2], c.phone, c.email,
                   tier.label if tier else "", tier.reason if tier else "",
                   *[row._mapping[ch] for ch in channels], row.total, row.last_contact])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    suffix = " (filtrado)" if search or statuses or ddds or tiers else ""
    filename = f"{base.name}{suffix} - {date.today():%Y-%m-%d}.xlsx"
    return send_file(buffer, as_attachment=True, download_name=filename,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _back_to_base(base_id: int):
    """Volta para a mesma página/filtro da base (só caminhos internos da própria base)."""
    next_url = request.args.get("next", "")
    if not next_url.startswith(f"/bases/{base_id}"):
        next_url = url_for("main.base_detail", base_id=base_id)
    return redirect(next_url)


@bp.route("/contatos/<int:contact_id>/editar", methods=["POST"])
def contact_edit(contact_id):
    """Corrige nome, telefone e e-mail de um contato (com o mesmo tratamento da importação)."""
    contact = db.session.get(Contact, contact_id) or abort(404)
    full_name = normalize_name(request.form.get("full_name"))[:255]
    raw_phone = request.form.get("phone", "")
    phone = normalize_phone(raw_phone)
    raw_email = request.form.get("email", "").strip()
    email = normalize_email(raw_email) if raw_email else None
    if not full_name:
        flash("Informe o nome do contato.", "error")
    elif not phone:
        flash(f"Telefone inválido: '{raw_phone}'. Use DDD + número.", "error")
    elif raw_email and not email:
        flash(f"E-mail inválido: '{raw_email}'.", "error")
    elif Contact.query.filter(Contact.base_id == contact.base_id, Contact.phone == phone,
                              Contact.id != contact.id).first():
        flash(f"Já existe outro contato com o telefone {format_phone(phone)} nesta base.", "error")
    else:
        contact.full_name = full_name
        contact.first_name = first_name_of(full_name)[:120]
        contact.phone = phone
        contact.email = email
        db.session.commit()
        flash(f"Contato '{full_name}' atualizado.", "success")
    return _back_to_base(contact.base_id)


@bp.route("/contatos/<int:contact_id>/excluir", methods=["POST"])
@admin_required
def contact_delete(contact_id):
    """Exclui um contato da base. As atividades (ligadas ao telefone) continuam salvas."""
    contact = db.session.get(Contact, contact_id) or abort(404)
    base_id, name = contact.base_id, contact.full_name
    db.session.delete(contact)
    db.session.commit()
    flash(f"Contato '{name}' excluído da base.", "success")
    return _back_to_base(base_id)


@bp.route("/contatos/<int:contact_id>/historico")
def contact_history_json(contact_id):
    contact = db.session.get(Contact, contact_id) or abort(404)
    history = contact_history(contact)
    other_bases = db.session.scalars(
        select(Base.name).join(Contact, Contact.base_id == Base.id)
        .where(Contact.phone == contact.phone, Base.id != contact.base_id)
        .order_by(Base.name)
    ).all()
    return jsonify({
        "name": contact.full_name,
        "phone": format_phone(contact.phone),
        "email": contact.email,
        "other_bases": other_bases,
        "channels": [
            {
                "key": key,
                "label": label,
                "total": sum(count for _, count in history.get(key, [])),
                "entries": [
                    {"date": day.strftime("%d/%m/%Y"), "count": count}
                    for day, count in history.get(key, [])
                ],
            }
            for key, label in CHANNELS.items()
        ],
    })


# --------------------------------------------------------------------- atividades


@bp.route("/atividades/subir", methods=["GET", "POST"])
def upload_activity():
    form = {"channel": request.form.get("channel", ""), "default_date": request.form.get("default_date", "")}
    if request.method == "POST":
        try:
            if form["channel"] not in CHANNELS:
                raise SpreadsheetError("Selecione o canal da atividade.")
            default_date = None
            if form["default_date"]:
                default_date = datetime.strptime(form["default_date"], "%Y-%m-%d").date()
            sheet = _read_uploaded_sheet()
            report = import_activities(form["channel"], sheet, default_date, user=current_user)
        except SpreadsheetError as exc:
            db.session.rollback()
            flash(str(exc), "error")
            return render_template("activity_upload.html", form=form), 400
        return render_template("activity_result.html", report=report, channel=CHANNELS[form["channel"]],
                               filename=sheet.filename)
    return render_template("activity_upload.html", form=form)


@bp.route("/atividades")
def activity_uploads():
    uploads = db.session.scalars(
        select(ActivityUpload)
        .where(~ActivityUpload.file_hash.startswith(PIPEDRIVE_UPLOAD_PREFIX))
        .order_by(ActivityUpload.uploaded_at.desc())
    ).all()
    return render_template("activity_uploads.html", uploads=uploads,
                           undo_hours=int(UNDO_WINDOW.total_seconds() // 3600))


@bp.route("/atividades/<int:upload_id>/excluir", methods=["POST"])
def activity_upload_delete(upload_id):
    upload = db.session.get(ActivityUpload, upload_id) or abort(404)
    if upload.file_hash.startswith(PIPEDRIVE_UPLOAD_PREFIX):
        abort(404)  # atividades do Pipedrive são mantidas pelo espelho, não por envio
    if not upload.can_be_undone_by(current_user):
        hours = int(UNDO_WINDOW.total_seconds() // 3600)
        flash(f"Você pode desfazer só os seus envios, até {hours}h depois. "
              "Para os demais, peça a um administrador.", "error")
        return redirect(url_for("main.activity_uploads"))
    Activity.query.filter_by(upload_id=upload.id).delete()
    db.session.delete(upload)
    db.session.commit()
    flash(f"Envio '{upload.filename}' desfeito: as atividades dele saíram da contagem.", "success")
    return redirect(url_for("main.activity_uploads"))


# ------------------------------------------------------------------------ modelos


TEMPLATES = {
    "base": (
        ["Nome completo", "Telefone", "E-mail"],
        [["Maria da Silva", "(11) 98765-4321", "maria@exemplo.com"],
         ["João Souza", "21 8765-4321", ""]],
    ),
    "atividade": (
        ["Telefone", "E-mail", "Data"],
        [["11987654321", "", "09/10/2026"], ["(21) 98765-4321", "", "09/10/2026"]],
    ),
}


@bp.route("/modelos/<kind>.xlsx")
def template_download(kind):
    if kind not in TEMPLATES:
        abort(404)
    headers, examples = TEMPLATES[kind]
    wb = Workbook()
    ws = wb.active
    ws.title = "Modelo"
    ws.append(headers)
    for example in examples:
        ws.append(example)
    for col in "ABCD":
        ws.column_dimensions[col].width = 24
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"modelo-{kind}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

"""Telas das Bases de leads da 2.0 (/v2/crm/bases/...). Regras em lead_bases.py; quem abre é o perfil de acesso
(seção crm_bases). Prioridade, foco, excluir e direcionar ficam com o time (líder, admin e admin master)."""

import io
from datetime import date

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from openpyxl import Workbook

from ..models import CHANNELS, db
from ..priority import BASE_PRIORITIES
from ..spreadsheet import SpreadsheetError, read_spreadsheet
from . import atividades, bp, crm
from . import lead_bases as lb
from .models import V2LeadBase, V2LeadBaseFile


def _base(base_id: int) -> V2LeadBase:
    return db.session.get(V2LeadBase, base_id) or abort(404)


def _team():
    if not crm.is_team():
        abort(403)


def _sheet():
    file = request.files.get("file")
    if not file or not file.filename:
        raise SpreadsheetError("Selecione uma planilha.")
    return read_spreadsheet(file.filename, file.read())


def _back(base: V2LeadBase | None = None):
    return redirect(url_for("v2.lead_base", base_id=base.id) if base else url_for("v2.lead_bases"))


def _report(report: lb.ImportReport, title: str) -> None:
    flash(f"{title}: {report.text()}", "success" if report.imported else "info")


def _context() -> dict:
    return {"categories": crm.CATEGORIES, "channels": CHANNELS, "team": crm.is_team(), "people": crm.people(),
            "sdrs": crm.sdr_choices(), "max_direct": crm.MAX_DIRECT, "priorities": BASE_PRIORITIES,
            "sheet_columns": lb.SHEET_COLUMNS, "sdr_label": crm.SDR_LABEL, "sales_label": crm.SALES_LABEL}


@bp.route("/crm/bases")
def lead_bases():
    bases = lb.all_bases()
    groups = crm.leads_by_base()
    undirected_total = sum(groups[b.id].undirected for b in bases if b.id in groups)
    legacy = lb.legacy_overview() if crm.is_team() else []
    return render_template("v2/lead_bases.html", bases=bases, groups=groups, empty=crm.BaseLeads(),
                           undirected_total=undirected_total, legacy=legacy, **_context())


@bp.route("/crm/bases/sistema-atual", methods=["POST"])
def lead_bases_legacy():
    """Traz as bases do sistema atual para as Bases de leads (2.0.0-alfa.44): uma (base) ou todas, aos pedaços para
    caber no tempo de uma requisição; o que faltar vai no clique seguinte."""
    import time

    _team()
    started, done, left_total, names = time.monotonic(), 0, 0, []
    wanted = request.form.get("base", type=int)
    ids = [wanted] if wanted else [row["base"].id for row in lb.legacy_overview() if row["pending"]]
    for legacy_id in ids:
        if time.monotonic() - started > 20:
            left_total += sum(row["pending"] for row in lb.legacy_overview() if row["base"].id == legacy_id)
            continue
        try:
            base, count, left = lb.legacy_import(legacy_id, current_user.id)
        except crm.Refused as refused:
            flash(str(refused), "error")
            continue
        while left and count and time.monotonic() - started < 20:
            _, more, left = lb.legacy_import(legacy_id, current_user.id)
            count += more
        done += count
        left_total += left
        names.append(base.name)
    if not ids:
        flash("Nada a trazer: os contatos das bases do sistema atual já estão no CRM.", "info")
    else:
        text = f"{done} lead(s) trazido(s) do sistema atual"
        if names:
            text += " para " + ", ".join(names[:5]) + ("…" if len(names) > 5 else "")
        if left_total:
            text += f". Faltam {left_total}: clique de novo para continuar."
        flash(text + ("" if left_total else "."), "success" if done else "info")
    return redirect(url_for("v2.lead_bases") + "#sistema-atual")


@bp.route("/crm/bases/nova", methods=["POST"])
def lead_base_new():
    try:
        sheet = _sheet()
        base, report = lb.create(request.form, sheet, current_user.id)
    except (SpreadsheetError, crm.Refused) as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return redirect(url_for("v2.lead_bases") + "#nova")
    _report(report, f"Base {base.name} criada")
    return _back(base)


@bp.route("/crm/bases/modelo.xlsx")
def lead_base_model():
    buffer = io.BytesIO()
    lb.model_workbook().save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="modelo-base-de-leads.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/crm/bases/<int:base_id>")
def lead_base(base_id):
    base = _base(base_id)
    page = max(request.args.get("pagina", type=int) or 1, 1)
    search = request.args.get("busca", "")
    funnel = request.args.get("funil", "")
    owner = request.args.get("pessoa", type=int) if crm.is_team() else None
    rows, total = crm.leads_page(search, funnel, "", owner, page, lead_base_id=base.id)
    now = crm.now_br()
    meetings = crm.meetings_by_lead([l.id for l in rows])
    nexts = atividades.next_by_lead([l.id for l in rows])
    group = crm.leads_by_base().get(base.id, crm.BaseLeads())
    return render_template("v2/lead_base.html", base=base, g=group, files=lb.files(base), rows=rows,
                           total=total, page=page, per_page=50, search=search, funnel=funnel, owner=owner,
                           funnels=crm.funnel_choices(), owners=crm.owner_choices() if crm.is_team() else [],
                           steps={l.id: atividades.next_step(nexts.get(l.id), now) or crm.next_step(meetings.get(l.id), now)
                                  for l in rows},
                           stage_label=crm.stage_label, owner_of=crm.owner_of, time_in_stage=crm.time_in_stage,
                           now=now, filtered=bool(search or funnel or owner), **_context())


@bp.route("/crm/bases/<int:base_id>/importar", methods=["POST"])
def lead_base_import(base_id):
    base = _base(base_id)
    try:
        report = lb.add_sheet(base, _sheet(), current_user.id)
    except SpreadsheetError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    else:
        _report(report, "Planilha importada")
    return _back(base)


@bp.route("/crm/bases/<int:base_id>/editar", methods=["POST"])
def lead_base_edit(base_id):
    base = _base(base_id)
    try:
        lb.edit(base, request.form)
    except crm.Refused as exc:
        db.session.rollback()
        flash(str(exc), "error")
    else:
        flash("Dados da base salvos.", "success")
    return _back(base)


@bp.route("/crm/bases/<int:base_id>/prioridade", methods=["POST"])
def lead_base_priority(base_id):
    _team()
    base = _base(base_id)
    try:
        lb.set_priority(base, request.form.get("prioridade", ""))
    except crm.Refused as exc:
        flash(str(exc), "error")
    else:
        flash(f"{base.name} agora é prioridade {base.priority}.", "success")
    return _back(base)


@bp.route("/crm/bases/<int:base_id>/foco", methods=["POST"])
def lead_base_focus(base_id):
    _team()
    base = _base(base_id)
    on = request.form.get("acao") != "tirar"
    try:
        lb.set_focus(base, on, request.form.get("recado", ""), current_user.id)
    except crm.Refused as exc:
        flash(str(exc), "error")
    else:
        flash(f"{base.name} está em foco: aparece em destaque para todo o time." if on
              else f"{base.name} saiu do foco.", "success")
    return _back(base)


@bp.route("/crm/bases/<int:base_id>/excluir", methods=["POST"])
def lead_base_delete(base_id):
    _team()
    base = _base(base_id)
    name = base.name
    try:
        removed, kept = lb.delete(base, request.form.get("confirm_name", ""))
    except crm.Refused as exc:
        flash(str(exc), "error")
        return _back(base)
    extra = f" {kept} lead(s) já trabalhado(s) continuam no CRM, sem base." if kept else ""
    flash(f"Base {name} excluída com {removed} lead(s) que ninguém tinha trabalhado.{extra}", "success")
    return _back()


@bp.route("/crm/bases/<int:base_id>/direcionar", methods=["POST"])
def lead_base_direct(base_id):
    """Reparte os leads sem SDR da base entre os SDRs (quantos para cada)."""
    _team()
    base = _base(base_id)
    quotas = {}
    for key, raw in request.form.items():
        if key.startswith("qtd_") and key[4:].isdigit():
            try:
                quotas[int(key[4:])] = max(int(raw or 0), 0)
            except ValueError:
                continue
    try:
        given = lb.direct(base, quotas, current_user.id)
    except crm.Refused as refused:
        flash(str(refused), "error")
    else:
        names = crm.people()
        total = sum(given.values())
        detail = ", ".join(f"{names[uid].display_name if uid in names else 'sem SDR'}: {n}" for uid, n in given.items())
        rest = f" A base só tinha {total} para direcionar." if total < sum(quotas.values()) else ""
        flash(f"{total} lead(s) direcionado(s) ({detail}). Já estão no funil de prospecção, em Lead novo.{rest}",
              "success")
    return redirect(request.form.get("voltar") == "lista" and url_for("v2.lead_bases") + f"#base-{base.id}"
                    or url_for("v2.lead_base", base_id=base.id))


@bp.route("/crm/bases/<int:base_id>/arquivos")
def lead_base_files(base_id):
    base = _base(base_id)
    names = crm.people()
    return jsonify({"base": base.name, "files": [
        {"name": f.filename, "date": f.uploaded_at.strftime("%d/%m/%Y %H:%M"),
         "by": names[f.uploaded_by].display_name if f.uploaded_by in names else None, "size": f.size,
         "imported": f.imported, "total_rows": f.total_rows,
         "url": url_for("v2.lead_base_file_download", file_id=f.id)} for f in lb.files(base)]})


@bp.route("/crm/bases/arquivos/<int:file_id>/baixar")
def lead_base_file_download(file_id):
    file = db.session.get(V2LeadBaseFile, file_id) or abort(404)
    return send_file(io.BytesIO(file.content), as_attachment=True, download_name=file.filename)


@bp.route("/crm/bases/<int:base_id>/exportar.xlsx")
def lead_base_export(base_id):
    """Os leads da base (os que a pessoa vê) numa planilha, com funil, etapa e responsável."""
    base = _base(base_id)
    names = crm.people()
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(lb.safe_filename(base.name)[:31])
    ws.append(["Nome", "Telefone", "E-mail", "Categoria", "Origem", "Funil · etapa", "Responsável", "Na etapa há",
               "Criado em"])
    now = crm.now_br()
    for lead in crm.visible().filter_by(lead_base_id=base.id).order_by(crm.V2Lead.id):
        owner = names.get(crm.owner_of(lead))
        ws.append([lead.name, lead.phone, lead.email, crm.CATEGORIES.get(lead.category, lead.category), lead.origin,
                   crm.stage_label(lead), owner.display_name if owner else "", crm.time_in_stage(lead, now),
                   lead.created_at.strftime("%d/%m/%Y %H:%M")])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True,
                     download_name=f"{lb.safe_filename(base.name)} - {date.today():%Y-%m-%d}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

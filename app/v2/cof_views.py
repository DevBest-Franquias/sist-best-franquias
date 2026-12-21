"""Envio de COF no BestPipe. Fase 1: trazer os dados do envio-cof e conferir o acesso aos arquivos no R2
(Configurações → Dados e integrações). Fase 2: as telas do time, só para consulta (Comercial → COF; regras em
cof_telas.py). As páginas do candidato e o envio chegam na virada."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from . import bp, cof_arquivos, cof_copia, cof_telas


def status() -> dict:
    """Para o quadro do envio de COF em Dados e integrações."""
    report = cof_copia.last_report()
    for item in (report, (report or {}).get("files")):
        if item and item.get("when"):
            item["when_br"] = _br(item["when"])
    return {"source": bool(cof_copia.source_url()), "env": cof_copia.ENV, "r2": cof_arquivos.configured(),
            "bucket": cof_arquivos.settings()["bucket"], "report": report,
            "can_copy": bool(current_user.is_authenticated and current_user.is_master)}


def _br(iso: str) -> str:
    from datetime import datetime

    from ..pipedrive import to_brasilia

    try:
        return to_brasilia(datetime.fromisoformat(iso)).strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        return iso


@bp.route("/configuracoes/dados/cof/copiar", methods=["POST"])
def data_cof_copy():
    """Traz (de novo) os dados do envio-cof. Só o admin master: lê o banco antigo e grava nas tabelas v2_cof_."""
    if not current_user.is_master:
        abort(403)
    from . import cof_publico

    if cof_publico.ligado():  # depois da virada o BestPipe é que grava: a cópia de lá sobrescreveria o que veio
        flash("As páginas do candidato já estão ligadas no BestPipe: a cópia do envio-cof não roda mais.", "error")
        return redirect(url_for("v2.data_integrations") + "#cof")
    try:
        report = cof_copia.copy(user_id=current_user.id)
    except cof_copia.CopyError as exc:
        flash(str(exc), "error")
    else:
        total = sum(t["added"] for t in report["tables"])
        changed = sum(t["updated"] for t in report["tables"])
        if report["ok"]:
            flash(f"Dados do envio-cof trazidos e conferidos: {total} linha(s) nova(s), {changed} atualizada(s).",
                  "success")
        else:
            flash(f"Dados trazidos, mas a conferência achou {len(report['problems'])} diferença(s). Veja em "
                  "Configurações → Dados e integrações.", "error")
    if request.form.get("voltar") == "cof":
        return redirect(url_for("v2.cof_envios"))
    return redirect(url_for("v2.data_integrations") + "#cof")


@bp.route("/configuracoes/dados/cof/arquivos", methods=["POST"])
def data_cof_files():
    """Testa o acesso ao bucket e confere se os PDFs das tabelas existem no R2."""
    if not (current_user.is_admin or current_user.is_master):
        abort(403)
    ok, message = cof_arquivos.check()
    if not ok:
        flash(message, "error")
        return redirect(url_for("v2.data_integrations") + "#cof")
    try:
        files = cof_copia.check_files()
    except cof_arquivos.R2Error as exc:
        flash(str(exc), "error")
    else:
        if files["missing_count"]:
            flash(f"{message} Faltam {files['missing_count']} de {files['checked']} arquivo(s) conferido(s).", "error")
        else:
            flash(f"{message} Os {files['checked']} arquivo(s) conferido(s) estão no bucket.", "success")
    return redirect(url_for("v2.data_integrations") + "#cof")


# ------------------------------------------------------------------ telas do time (fase 2, só consulta)

def _envio(envio_id: str):
    item = cof_telas.envio(envio_id)
    if item is None:
        abort(404)
    return item


@bp.route("/cof/")
def cof_envios():
    f = cof_telas.filtros(request.args)
    rows, total = cof_telas.listar(f)
    return render_template("v2/cof_envios.html", rows=rows, total=total, f=f, resumo=cof_telas.resumo(f),
                           people=cof_telas.pessoas(), remetentes=cof_telas.remetentes(), t=cof_telas,
                           per_page=cof_telas.POR_PAGINA, report=cof_copia.last_report(), status=status(),
                           filtered=any(v for k, v in f.items() if k != "pagina"))


@bp.route("/cof/envios/<envio_id>")
def cof_envio(envio_id):
    item = _envio(envio_id)
    people = cof_telas.pessoas()
    from .models import V2Lead
    from ..models import db

    lead = db.session.get(V2Lead, item.lead_id) if item.lead_id else None
    return render_template("v2/cof_envio.html", e=item, modelo=db.session.get(cof_telas.V2CofModelo, item.modelo_cof_id),
                           eventos=cof_telas.eventos(item), documentos=cof_telas.documentos(item, people),
                           people=people, t=cof_telas, lead=lead)


@bp.route("/cof/envios/<envio_id>/respostas")
def cof_respostas(envio_id):
    item = _envio(envio_id)
    return render_template("v2/cof_respostas.html", e=item, dados=cof_telas.respostas(item), t=cof_telas)


def _pdf(key: str, filename: str):
    if not cof_arquivos.configured():
        flash("O acesso aos arquivos da COF (R2) não está configurado.", "error")
        return redirect(request.referrer or url_for("v2.cof_envios"))
    return redirect(cof_arquivos.url(key, seconds=120, filename=filename))


@bp.route("/cof/envios/<envio_id>/pdf")
def cof_pdf(envio_id):
    """A COF enviada ao candidato (link do R2 que vence em 2 minutos). Só o time: a página do candidato só serve o
    PDF depois da confirmação."""
    item = _envio(envio_id)
    return _pdf(item.pdf_r2_key, f"COF-{cof_telas.arquivo(item.nome_completo)}.pdf")


@bp.route("/cof/<tipo>/<doc_id>/pdf")
def cof_documento_pdf(tipo, doc_id):
    found = cof_telas.pdf_do_documento({"contratos": "contrato", "aditivos": "aditivo"}.get(tipo, ""), doc_id)
    if found is None:
        abort(404)
    return _pdf(*found)

"""Envio de COF no BestPipe, fase 1: trazer os dados do envio-cof e conferir o acesso aos arquivos no R2
(Configurações → Dados e integrações). As telas do time e do candidato chegam nas próximas fases."""

from flask import abort, flash, redirect, url_for
from flask_login import current_user

from . import bp, cof_arquivos, cof_copia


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
            flash(f"Dados trazidos, mas a conferência achou {len(report['problems'])} diferença(s). Veja abaixo.",
                  "error")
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

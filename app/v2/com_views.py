"""Comissões no BestPipe. Fase 1: trazer os dados do sistema de comissões e conferir os arquivos no R2, em
Configurações → Dados e integrações. São dados financeiros: por enquanto só o admin master vê e usa este quadro."""

from flask import abort, flash, redirect, url_for
from flask_login import current_user

from . import bp, cof_arquivos, com_copia


def reais(centavos: int) -> str:
    texto = f"{abs(centavos) / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{'-' if centavos < 0 else ''}R$ {texto}"


def quadro() -> dict | None:
    """Para Dados e integrações (None: a pessoa não vê o quadro)."""
    from .cof_views import _br

    if not (current_user.is_authenticated and current_user.is_master):
        return None
    relatorio = com_copia.ultimo_relatorio()
    for item in (relatorio, (relatorio or {}).get("files")):
        if item and item.get("when"):
            item["when_br"] = _br(item["when"])
    return {"d1": com_copia.configurado(), "env": com_copia.ENV_TOKEN, "r2": cof_arquivos.configured("com"),
            "bucket": cof_arquivos.settings("com")["bucket"], "report": relatorio, "reais": reais}


def _voltar():
    return redirect(url_for("v2.data_integrations") + "#comissoes")


@bp.route("/configuracoes/dados/comissoes/copiar", methods=["POST"])
def data_com_copiar():
    if not current_user.is_master:
        abort(403)
    try:
        r = com_copia.copiar(user_id=current_user.id)
    except com_copia.ErroCopia as exc:
        flash(str(exc), "error")
        return _voltar()
    if r["ok"]:
        novas, mudaram, sairam = (sum(t[k] for t in r["tables"]) for k in ("added", "updated", "removed"))
        flash(f"Dados de comissões trazidos e conferidos: {novas} linha(s) nova(s), {mudaram} atualizada(s) e "
              f"{sairam} retirada(s).", "success")
    else:
        flash(f"Dados trazidos, mas a conferência achou {r['problems_count']} diferença(s). Se alguém estava usando o "
              "sistema de comissões na hora, traga de novo.", "error")
    return _voltar()


@bp.route("/configuracoes/dados/comissoes/arquivos", methods=["POST"])
def data_com_arquivos():
    if not current_user.is_master:
        abort(403)
    try:
        f = com_copia.conferir_arquivos(user_id=current_user.id)
    except cof_arquivos.R2Error as exc:
        flash(str(exc), "error")
        return _voltar()
    ruins = f["missing_count"] + f["different_count"]
    if ruins:
        flash(f"De {f['total']} arquivo(s), faltam {f['missing_count']} no bucket e {f['different_count']} estão com "
              "outro tamanho.", "error")
    else:
        flash(f"Os {f['total']} arquivo(s) de comissões estão no bucket, com o tamanho certo.", "success")
    return _voltar()

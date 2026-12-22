"""Páginas de comissões sem login. Por enquanto só o anexo da nota, pelo link que vai no PDF de solicitação de pagamento
(o financeiro abre sem entrar no sistema). O token só abre aquele arquivo."""

from flask import Blueprint, abort

from . import com_escrita

bp = Blueprint("com_publico", __name__)


@bp.route("/comissoes/anexo/<token>")
def anexo(token):
    from .com_views import servir_arquivo

    a = com_escrita.anexo_publico(token)
    if a is None:
        abort(404)
    resposta = servir_arquivo(a)
    resposta.headers["X-Robots-Tag"] = "noindex"
    return resposta

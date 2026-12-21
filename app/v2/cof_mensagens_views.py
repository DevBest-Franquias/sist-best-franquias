"""Tela Mensagens padrão do envio de COF (regras em cof_mensagens.py). Todos do time veem; só o admin master edita,
e só depois da virada (antes dela os textos ainda vêm do envio-cof com Trazer os dados)."""

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from . import bp, cof_mensagens, cof_telas
from .cof_envio import pessoa_de
from .cof_views import _ligado


def _pode_editar() -> bool:
    return current_user.is_master and _ligado()


@bp.route("/cof/mensagens")
def cof_mensagens_padrao():
    return render_template("v2/cof_mensagens.html", info=cof_mensagens.info(), variaveis=cof_mensagens.variaveis(),
                           m=cof_mensagens, pode=_pode_editar(), ligado=_ligado(), people=cof_telas.pessoas(),
                           t=cof_telas)


@bp.route("/cof/mensagens/previa", methods=["POST"])
def cof_mensagem_previa():
    dados = request.get_json(silent=True) or {}
    chave = str(dados.get("chave") or "")
    if chave not in cof_mensagens.CHAVES:
        return jsonify(erro="Mensagem inválida."), 400
    return jsonify(cof_mensagens.previa(chave, str(dados.get("texto") or "")[:8000], str(dados.get("assunto") or ""),
                                        cof_mensagens.variaveis()))


@bp.route("/cof/mensagens/<chave>", methods=["POST"])
def cof_mensagem_salvar(chave):
    if chave not in cof_mensagens.CHAVES:
        abort(404)
    if not _pode_editar():
        abort(403)
    problemas = cof_mensagens.salvar(chave, request.form.get("texto", ""), request.form.get("assunto"),
                                     pessoa_de(current_user))
    if problemas:
        flash(" ".join(problemas), "error")
    else:
        flash(f"{cof_mensagens.TITULOS[chave][0]} salva. Os próximos envios já usam o texto novo.", "success")
    return redirect(url_for("v2.cof_mensagens_padrao") + f"#{chave}")


@bp.route("/cof/mensagens/variaveis", methods=["POST"])
def cof_variavel_salvar():
    if not _pode_editar():
        abort(403)
    acao, nome = request.form.get("acao", ""), request.form.get("nome", "")
    texto, url = request.form.get("texto", ""), request.form.get("url", "")
    pessoa = pessoa_de(current_user)
    if acao == "criar":
        problemas, ok = cof_mensagens.criar_variavel(nome, texto, url, pessoa), "criada"
        nome = cof_mensagens.normalizar_nome_variavel(nome)
    elif acao == "atualizar":
        problemas, ok = cof_mensagens.atualizar_variavel(nome, texto, url, pessoa), "atualizada"
    elif acao == "excluir":
        problemas, ok = cof_mensagens.excluir_variavel(nome, pessoa), "excluída"
    else:
        abort(400)
    if problemas:
        flash(" ".join(problemas), "error")
    else:
        flash(f"Variável {{{nome}}} {ok}.", "success")
    return redirect(url_for("v2.cof_mensagens_padrao") + "#variaveis")

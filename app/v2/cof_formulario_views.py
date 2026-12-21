"""Tela Formulário de qualificação da COF (editor; regras em cof_formulario_editor.py). Todos do time veem e
pré-visualizam; só o admin master publica, e só depois da virada (antes dela o formulário em uso é o do envio-cof)."""

from types import SimpleNamespace

from flask import abort, jsonify, render_template, request
from flask_login import current_user

from . import bp, cof_formulario, cof_telas
from . import cof_formulario_editor as editor
from .cof_envio import pessoa_de
from .cof_views import _ligado

VAZIO = {"titulo": "Formulário de qualificação", "descricao": "", "mensagemFinal": "",
         "secoes": [{"id": "s_inicio", "titulo": "", "perguntas": []}]}


def _pode_publicar() -> bool:
    return current_user.is_master and _ligado()


@bp.route("/cof/formulario")
def cof_formulario_editar():
    atual = editor.atual()
    return render_template("v2/cof_formulario.html", estrutura=atual.estrutura_dict if atual else VAZIO,
                           versao=atual.versao if atual else 0, versoes=editor.versoes(), pode=_pode_publicar(),
                           ligado=_ligado(), people=cof_telas.pessoas(), t=cof_telas, ed=editor)


@bp.route("/cof/formulario/previa", methods=["POST"])
def cof_formulario_previa():
    """A página do candidato com a estrutura do editor (ainda não publicada), para abrir num quadro. Nada é gravado."""
    dados = request.get_json(silent=True) or {}
    try:
        e = editor.validar_estrutura(dados.get("estrutura"))
    except editor.EstruturaInvalida as erro:
        return render_template("v2/cof_publico_aviso.html", titulo="Prévia indisponível",
                               texto=f"Corrija antes de pré-visualizar: {erro}"), 200
    return render_template("v2/cof_publico_formulario.html", concluido=False, inicio=0, previa=True, editor=True,
                           nome="Maria", token="previa-do-editor", formulario=SimpleNamespace(id=""), e=e, valores={},
                           erros={}, erro_geral=None, aceite=False, F=cof_formulario,
                           titulo=cof_formulario.titulo_curto(e.get("titulo") or "Formulário de qualificação"))


@bp.route("/cof/formulario/publicar", methods=["POST"])
def cof_formulario_publicar():
    if not _pode_publicar():
        abort(403)
    dados = request.get_json(silent=True) or {}
    try:
        versao = editor.publicar(dados.get("estrutura"), pessoa_de(current_user), int(dados.get("versao") or 0))
    except (editor.EstruturaInvalida, ValueError, TypeError) as erro:
        return jsonify(ok=False, erro=str(erro) if isinstance(erro, editor.EstruturaInvalida) else "Versão inválida.")
    return jsonify(ok=True, versao=versao)

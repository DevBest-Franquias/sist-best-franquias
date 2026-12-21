"""Telas dos contratos (Comercial → COF → Contratos; regras em regras.py). Antes da virada a lista e os
modelos são só consulta e "Gerar contrato" devolve a prévia do PDF, sem gravar."""

from flask import abort, flash, jsonify, make_response, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from ..models import db
from . import bp, cof_arquivos, cof_telas
from . import cof_contratos as regras
from .cof_envio import ErroEnvio, pessoa_de
from .cof_views import _ligado, _pdf

PREFIXO = "v__"  # nome dos campos das variáveis no formulário (não colide com csrf_token e companhia)


@bp.route("/cof/contratos")
def cof_contratos():
    q = request.args.get("q", "")[:100]
    gerado = regras.contrato(request.args.get("gerado", ""))
    return render_template("v2/cof_contratos.html", lista=regras.listar(q), q=q, gerado=gerado,
                           versoes=regras.versoes(), people=cof_telas.pessoas(), t=cof_telas,
                           ct=regras, ligado=_ligado(), r2=cof_arquivos.configured())


def _form(envio, sem, tipo_param, q, base=None, erro=None, enviados=None, status=200):
    """Passos 1 (candidato), 2 (tipo) e 3 (variáveis) de "Gerar contrato"."""
    ctx = {"envio": envio, "sem": sem, "q": q, "erro": erro, "ligado": _ligado(), "t": cof_telas}
    if envio is None and not sem:
        return render_template("v2/cof_contrato_novo.html", candidatos=regras.buscar_candidatos(q),
                               nao_encontrado=bool(request.values.get("envio")), **ctx), status
    padrao = (regras.tipo_da_cof(envio) if envio else None) or "home_office"
    tipo = tipo_param if tipo_param in regras.TIPOS else padrao
    modelo = regras.modelo_atual(tipo)
    if modelo is None and tipo_param not in regras.TIPOS:  # sem modelo do tipo da COF: tenta o outro
        outro = next(t for t in regras.TIPOS if t != tipo)
        if (do_outro := regras.modelo_atual(outro)) is not None:
            tipo, modelo = outro, do_outro
    campos = regras.campos_com_valores(modelo, tipo, envio, base) if modelo else []
    if enviados is not None:  # erro ao gerar: a tela volta com o que foi digitado
        for c in campos:
            c["valor"] = enviados.get(c["chave"], "")
    paragrafo = regras.paragrafo_do_modelo(regras.campos(modelo)) if modelo else None
    return render_template("v2/cof_contrato_novo.html", tipo=tipo, modelo=modelo, campos=campos,
                           paragrafo=paragrafo, base_qs={"envio": envio.id} if envio else {"sem": 1}, **ctx), status


@bp.route("/cof/contratos/novo", methods=["GET", "POST"])
def cof_contrato_novo():
    envio = regras.envio_para_contrato(request.values.get("envio"))
    sem = request.values.get("sem") == "1" and envio is None
    q = request.values.get("q", "")[:100]
    tipo = request.values.get("tipo", "")
    if request.method == "GET":
        base = None
        anterior = regras.contrato(request.args.get("de", ""))
        if anterior is not None and anterior.envio_id == (envio.id if envio else None):
            base = regras.valores(anterior)
        return _form(envio, sem, tipo, q, base)

    if request.form.get("envio") and envio is None:
        return _form(None, False, tipo, q, erro="Candidato não encontrado.", status=400)
    enviados = {k[len(PREFIXO):]: v for k, v in request.form.items() if k.startswith(PREFIXO)}
    try:
        modelo, envio, valores = regras.preparar(tipo, request.form.get("modelo_id", ""),
                                                        envio.id if envio else None, enviados)
        if not _ligado():
            pdf = regras.previa(modelo, valores)
            resp = make_response(pdf)
            resp.headers["Content-Type"] = "application/pdf"
            nome = regras.nome_arquivo(regras.nome_do_franqueado(valores), tipo)
            resp.headers["Content-Disposition"] = f'inline; filename="previa-{nome}"'
            resp.headers["Cache-Control"] = "no-store"
            return resp
        contrato = regras.gerar(modelo, envio, valores, pessoa_de(current_user))
    except ErroEnvio as exc:
        db.session.rollback()
        return _form(envio, sem, tipo, q, erro=str(exc), enviados=enviados, status=400)
    flash(f"Contrato de {contrato.nome_franqueado} gerado.", "success")
    return redirect(url_for("v2.cof_contratos", gerado=contrato.id))


@bp.route("/cof/contratos/<contrato_id>/excluir", methods=["POST"])
def cof_contrato_excluir(contrato_id):
    if not current_user.is_master:
        abort(403)
    item = regras.contrato(contrato_id)
    if item is None or not _ligado():
        abort(404)
    regras.excluir(item, pessoa_de(current_user))
    flash(f"Contrato de {item.nome_franqueado} excluído. O registro e o PDF ficam guardados.", "success")
    return redirect(request.form.get("voltar") or url_for("v2.cof_contratos"))


# ------------------------------------------------------------------ modelos de contrato

@bp.route("/cof/contratos/modelos/<modelo_id>/pdf")
def cof_contrato_modelo_pdf(modelo_id):
    modelo = (db.session.get(regras.V2CofModeloContrato, modelo_id)
              if cof_telas.UUID.match(modelo_id or "") else None)
    if modelo is None:
        abort(404)
    return _pdf(modelo.r2_key, f"Modelo-contrato-{modelo.tipo}-v{modelo.versao}.pdf")


def _upload_permitido():
    if not current_user.is_master:
        return jsonify(erro="Só o admin master sobe modelos de contrato."), 403
    if not _ligado():
        return jsonify(erro="A troca de modelo abre na virada. Até lá, suba o PDF no envio-cof."), 409
    return None


@bp.route("/cof/contratos/modelos/upload", methods=["POST"])
def cof_contrato_modelo_upload():
    if (negado := _upload_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    try:
        chave, link = regras.iniciar_upload(str(dados.get("tipo") or ""), int(dados.get("tamanho") or 0))
    except (TypeError, ValueError):
        return jsonify(erro="Arquivo inválido."), 400
    except ErroEnvio as exc:
        return jsonify(erro=str(exc)), 400
    return jsonify(key=chave, url=link)


@bp.route("/cof/contratos/modelos/concluir", methods=["POST"])
def cof_contrato_modelo_concluir():
    if (negado := _upload_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    tipo = str(dados.get("tipo") or "")
    try:
        modelo, paginas, nomes = regras.concluir_upload(tipo, str(dados.get("key") or ""),
                                                               str(dados.get("nome") or ""), pessoa_de(current_user))
    except ErroEnvio as exc:
        db.session.rollback()
        return jsonify(erro=str(exc)), 400
    except IntegrityError:
        db.session.rollback()
        return jsonify(erro="Outra versão foi enviada ao mesmo tempo. Recarregue a página e tente de novo."), 409
    flash(f"Modelo de contrato {cof_telas.MODELO[tipo]} versão {modelo.versao} no ar: {paginas} página(s), "
          f"{len(nomes)} variável(is). Os próximos contratos já saem com ele.", "success")
    return jsonify(ok=True, versao=modelo.versao)

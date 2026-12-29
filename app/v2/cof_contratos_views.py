"""Telas dos contratos e aditivos (Comercial → COF → Contratos e Aditivos; regras em cof_contratos.py). Antes da virada a lista e os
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


@bp.route("/cof/contratos/modelos")
def cof_contrato_modelos():
    """Os arquivos base de cada tipo de contrato (2.0.0-alfa.50): antes no fim da lista de contratos."""
    return render_template("v2/cof_contrato_modelos.html", versoes=regras.versoes(), people=cof_telas.pessoas(),
                           t=cof_telas, ct=regras, ligado=_ligado(), r2=cof_arquivos.configured())


def _closers(candidatos) -> dict:
    """Closer de cada candidato da lista (2.0.0-alfa.72): o closer do lead da COF; COF sem lead, quem a enviou."""
    from ..models import User
    from .cof_models import V2CofPessoa
    from .models import V2Lead

    envios = [e for e, _tipo in candidatos]
    leads = {lead.id: lead.closer_id for lead in V2Lead.query.filter(
        V2Lead.id.in_([e.lead_id for e in envios if e.lead_id])).all()} if any(e.lead_id for e in envios) else {}
    senders = {p.id: p.user_id for p in V2CofPessoa.query.filter(
        V2CofPessoa.id.in_({e.enviado_por for e in envios})).all()} if envios else {}
    wanted = {e.id: leads.get(e.lead_id) or senders.get(e.enviado_por) for e in envios}
    users = {u.id: u for u in User.query.filter(User.id.in_({i for i in wanted.values() if i})).all()} \
        if any(wanted.values()) else {}
    return {envio_id: users.get(user_id) for envio_id, user_id in wanted.items() if users.get(user_id)}


def _ficha():
    """Lead da ficha de onde "Gerar contrato" ou "Gerar aditivo" foi aberto (2.0.0-alfa.170): depois de gerar, volta para lá."""
    from . import crm
    from .cof_views import _lead

    lead = _lead(request.values.get("lead"))
    return lead if lead is not None and crm.can_see(lead) else None


def _qs(envio, ficha) -> dict:
    return dict({"envio": envio.id} if envio else {"sem": 1}, **({"lead": ficha.id} if ficha else {}))


def _form(envio, sem, tipo_param, q, base=None, erro=None, enviados=None, status=200):
    """Passos 1 (candidato), 2 (tipo) e 3 (variáveis) de "Gerar contrato"."""
    ctx = {"envio": envio, "sem": sem, "q": q, "erro": erro, "ligado": _ligado(), "t": cof_telas, "doc": "contrato", "ficha": _ficha(),
           "novo_ep": "v2.cof_contrato_novo", "lista_ep": "v2.cof_contratos", "extra_qs": {}, "so_formulario": True,
           "sem_pdf": [t for t in regras.TIPOS if regras.modelo_atual(t) is None]}
    if envio is None and not sem:
        candidatos = regras.buscar_candidatos(q, so_com_formulario=True)
        return render_template("v2/cof_contrato_novo.html", candidatos=candidatos, closers=_closers(candidatos),
                               nao_encontrado=bool(request.values.get("envio")), **ctx), status
    padrao = (regras.tipo_da_cof(envio) if envio else None) or "home_office"
    tipo = tipo_param if tipo_param in regras.TIPOS else padrao
    if envio is not None and envio.qualificacao_preenchida_em is None:  # só avisa, sem as variáveis (2.0.0-alfa.173)
        return render_template("v2/cof_contrato_novo.html", tipo=tipo, modelo=None, pendente=True,
                               base_qs=_qs(envio, ctx["ficha"]), **ctx), status
    if (da_cof := regras.tipo_sem_pdf(envio)) is not None:  # 2.0.0-alfa.219: avisa e não gera, nem do outro tipo
        return render_template("v2/cof_contrato_novo.html", tipo=None, modelo=None, travado=da_cof,
                               base_qs=_qs(envio, ctx["ficha"]), **ctx), status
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
                           paragrafo=paragrafo, base_qs=_qs(envio, ctx["ficha"]), **ctx), status


SEM_FORMULARIO = ("O contrato só é gerado para quem preencheu o formulário de qualificação. Escolha um candidato "
                  "da lista.")


@bp.route("/cof/contratos/novo", methods=["GET", "POST"])
def cof_contrato_novo():
    envio = regras.envio_para_contrato(request.values.get("envio"))
    sem = False  # sem candidato não gera contrato desde a 2.0.0-alfa.53 (só quem preencheu o formulário)
    if envio is not None and envio.qualificacao_preenchida_em is None:
        return _form(envio, False, request.values.get("tipo", ""), "", status=400 if request.method == "POST" else 200)
    if envio is None and request.method == "POST":
        return _form(None, False, "", "", erro=SEM_FORMULARIO if not request.form.get("envio") else
                     "Candidato não encontrado.", status=400)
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
    if (ficha := _ficha()) is not None:
        return redirect(url_for("v2.crm_lead", lead_id=ficha.id, _anchor="contratos"))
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


# ------------------------------------------------------------------ aditivos

@bp.route("/cof/aditivos")
def cof_aditivos():
    q = request.args.get("q", "")[:100]
    gerado = regras.aditivo_gerado(request.args.get("gerado", ""))
    modelo_gerado = db.session.get(regras.V2CofModeloAditivo, gerado.modelo_aditivo_id) if gerado else None
    return render_template("v2/cof_aditivos.html", lista=regras.listar_aditivos_gerados(q), q=q, gerado=gerado,
                           gerado_aditivo_id=modelo_gerado.aditivo_id if modelo_gerado else "",
                           aditivos=regras.listar_aditivos(), people=cof_telas.pessoas(), t=cof_telas, ct=regras,
                           ligado=_ligado(), r2=cof_arquivos.configured())


def _form_aditivo(envio, sem, aditivo_id, q, base=None, erro=None, enviados=None, status=200):
    """Passos 1 (candidato), 2 (qual aditivo) e 3 (variáveis) de "Gerar aditivo"."""
    ctx = {"envio": envio, "sem": sem, "q": q, "erro": erro, "ligado": _ligado(), "t": cof_telas, "doc": "aditivo", "ficha": _ficha(),
           "novo_ep": "v2.cof_aditivo_novo", "lista_ep": "v2.cof_aditivos",
           "extra_qs": {"aditivo": aditivo_id} if aditivo_id else {}}
    if envio is None and not sem:
        candidatos = regras.buscar_candidatos(q)
        return render_template("v2/cof_contrato_novo.html", candidatos=candidatos, closers=_closers(candidatos),
                               nao_encontrado=bool(request.values.get("envio")), **ctx), status
    disponiveis = [x["a"] for x in regras.listar_aditivos() if x["atual"]]
    escolhido = next((a for a in disponiveis if a.id == aditivo_id), None)
    if escolhido is None and len(disponiveis) == 1:
        escolhido = disponiveis[0]
    atual = regras.aditivo_com_modelo_atual(escolhido.id) if escolhido else None
    modelo = atual[1] if atual else None
    tipo = regras.tipo_da_cof(envio) if envio else None
    campos = regras.campos_com_valores(modelo, tipo, envio, base) if modelo else []
    if enviados is not None:
        for c in campos:
            c["valor"] = enviados.get(c["chave"], "")
    paragrafo = regras.paragrafo_do_modelo(regras.campos(modelo)) if modelo else None
    return render_template("v2/cof_contrato_novo.html", aditivos=disponiveis, aditivo=escolhido, modelo=modelo,
                           campos=campos, paragrafo=paragrafo,
                           base_qs=_qs(envio, ctx["ficha"]), **ctx), status


@bp.route("/cof/aditivos/novo", methods=["GET", "POST"])
def cof_aditivo_novo():
    envio = regras.envio_para_contrato(request.values.get("envio"))
    sem = request.values.get("sem") == "1" and envio is None
    q = request.values.get("q", "")[:100]
    aditivo_id = request.values.get("aditivo", "")
    if request.method == "GET":
        base = None
        anterior = regras.aditivo_gerado(request.args.get("de", ""))
        if anterior is not None and anterior.envio_id == (envio.id if envio else None):
            base = regras.valores(anterior)
        return _form_aditivo(envio, sem, aditivo_id, q, base)

    if request.form.get("envio") and envio is None:
        return _form_aditivo(None, False, aditivo_id, q, erro="Candidato não encontrado.", status=400)
    enviados = {k[len(PREFIXO):]: v for k, v in request.form.items() if k.startswith(PREFIXO)}
    try:
        aditivo, modelo, envio, valores = regras.preparar_aditivo(aditivo_id, request.form.get("modelo_id", ""),
                                                                  envio.id if envio else None, enviados)
        if not _ligado():
            resp = make_response(regras.previa(modelo, valores))
            resp.headers["Content-Type"] = "application/pdf"
            nome = regras.nome_arquivo_aditivo(aditivo.nome, regras.nome_do_franqueado(valores))
            resp.headers["Content-Disposition"] = f'inline; filename="previa-{nome}"'
            resp.headers["Cache-Control"] = "no-store"
            return resp
        doc = regras.gerar_aditivo(modelo, envio, valores, pessoa_de(current_user))
    except ErroEnvio as exc:
        db.session.rollback()
        return _form_aditivo(envio, sem, aditivo_id, q, erro=str(exc), enviados=enviados, status=400)
    flash(f"Aditivo de {doc.nome_franqueado} gerado.", "success")
    if (ficha := _ficha()) is not None:
        return redirect(url_for("v2.crm_lead", lead_id=ficha.id, _anchor="contratos"))
    return redirect(url_for("v2.cof_aditivos", gerado=doc.id))


@bp.route("/cof/aditivos/<doc_id>/excluir", methods=["POST"])
def cof_aditivo_gerado_excluir(doc_id):
    if not current_user.is_master:
        abort(403)
    item = regras.aditivo_gerado(doc_id)
    if item is None or not _ligado():
        abort(404)
    regras.excluir_aditivo_gerado(item, pessoa_de(current_user))
    flash(f"Aditivo de {item.nome_franqueado} excluído. O registro e o PDF ficam guardados.", "success")
    return redirect(url_for("v2.cof_aditivos"))


@bp.route("/cof/aditivos/modelos/<aditivo_id>/excluir", methods=["POST"])
def cof_aditivo_excluir(aditivo_id):
    if not current_user.is_master:
        abort(403)
    aditivo = (db.session.get(regras.V2CofAditivo, aditivo_id) if cof_telas.UUID.match(aditivo_id or "") else None)
    if aditivo is None or aditivo.excluido_em is not None or not _ligado():
        abort(404)
    regras.excluir_aditivo(aditivo, pessoa_de(current_user))
    flash(f"Aditivo {aditivo.nome} excluído. As versões e os aditivos já gerados ficam guardados.", "success")
    return redirect(url_for("v2.cof_aditivos"))


@bp.route("/cof/aditivos/modelos/<modelo_id>/pdf")
def cof_aditivo_modelo_pdf(modelo_id):
    modelo = (db.session.get(regras.V2CofModeloAditivo, modelo_id)
              if cof_telas.UUID.match(modelo_id or "") else None)
    if modelo is None:
        abort(404)
    return _pdf(modelo.r2_key, f"Modelo-aditivo-v{modelo.versao}.pdf")


def _upload_aditivo_permitido():
    if not current_user.is_master:
        return jsonify(erro="Só o admin master cria e atualiza aditivos."), 403
    if not _ligado():
        return jsonify(erro="Os aditivos abrem na virada. Até lá, use o envio-cof."), 409
    return None


@bp.route("/cof/aditivos/modelos/upload", methods=["POST"])
def cof_aditivo_modelo_upload():
    if (negado := _upload_aditivo_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    try:
        chave, link = regras.iniciar_upload_aditivo(int(dados.get("tamanho") or 0))
    except (TypeError, ValueError):
        return jsonify(erro="Arquivo inválido."), 400
    except ErroEnvio as exc:
        return jsonify(erro=str(exc)), 400
    return jsonify(key=chave, url=link)


@bp.route("/cof/aditivos/modelos/concluir", methods=["POST"])
def cof_aditivo_modelo_concluir():
    if (negado := _upload_aditivo_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    try:
        modelo, aditivo, nomes = regras.concluir_upload_aditivo(
            str(dados.get("nome_aditivo") or "") or None, str(dados.get("aditivo_id") or "") or None,
            str(dados.get("key") or ""), str(dados.get("nome") or ""), pessoa_de(current_user))
    except ErroEnvio as exc:
        db.session.rollback()
        return jsonify(erro=str(exc)), 400
    except IntegrityError:
        db.session.rollback()
        return jsonify(erro="Outra versão foi enviada ao mesmo tempo. Recarregue a página e tente de novo."), 409
    flash(f"Aditivo {aditivo.nome} versão {modelo.versao} no ar: {len(nomes)} variável(is).", "success")
    return jsonify(ok=True, versao=modelo.versao, aditivo_id=aditivo.id)

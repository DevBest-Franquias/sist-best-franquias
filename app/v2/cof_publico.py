"""Páginas do candidato da COF (fase 3): a COF com a confirmação de recebimento e o formulário de qualificação.

Os endereços são os mesmos do envio-cof (/cof/{token} e /qualificacao/{token}), para que na virada o endereço antigo
só precise redirecionar com o mesmo token. Até a virada o envio-cof continua no ar e é ele que grava as confirmações e
as respostas: aqui as páginas ficam desligadas (chave `cof.paginas_candidato`). Desligadas, quem está logado com a
seção COF vê uma prévia, que não grava nada; para os outros o link não existe (404).

Regras que vêm do envio-cof:
- o PDF só é entregue depois da confirmação de recebimento (data, hora, IP e navegador ficam registrados, Lei
  13.966/2019);
- a abertura do link é registrada pelo navegador (não conta a pré-visualização automática de filtros de e-mail);
- envio excluído (`excluido_em`) não abre;
- cada link de formulário aceita um único envio de respostas.
"""

from __future__ import annotations

import json
import re
import time
from datetime import timedelta

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..models import AppSetting, db, utcnow
from ..pipedrive import to_brasilia
from . import cof_arquivos, cof_formulario
from .cof_models import V2CofEnvio, V2CofEvento, V2CofFormulario, V2CofResposta

bp = Blueprint("cof_publico", __name__)

CHAVE = "cof.paginas_candidato"
TOKEN_COF = re.compile(r"^[A-Za-z0-9_-]{43}$")
TOKEN_FORM = re.compile(r"^[0-9a-f]{64}$")
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


# --- chave da virada -------------------------------------------------------------------------------------------

def ligado() -> bool:
    return AppSetting.get(CHAVE) == "ligado"


def ligar(on: bool) -> None:
    AppSetting.put(CHAVE, "ligado" if on else "")
    db.session.commit()


def modo() -> str:
    """"real" (páginas ligadas), "previa" (desligadas, pessoa do time) ou 404."""
    if ligado():
        return "real"
    if current_user.is_authenticated:
        from . import secoes

        if secoes.can("cof"):
            return "previa"
    abort(404)


# --- quem acessa -----------------------------------------------------------------------------------------------

def origem() -> tuple[str | None, str | None]:
    xff = request.headers.get("X-Forwarded-For")
    ip = (xff.split(",")[0] if xff else request.headers.get("X-Real-Ip") or request.remote_addr or "").strip()
    ua = (request.headers.get("User-Agent") or "")[:500]
    return ip[:64] or None, ua or None


_janelas: dict[str, list[float]] = {}


def permitir(rota: str, limite: int = 60, janela: int = 60) -> bool:
    """Limite simples por IP, em memória (vale por instância da função, como no envio-cof)."""
    agora = time.monotonic()
    chave = f"{rota}:{origem()[0] or 'sem-ip'}"
    lista = [t for t in _janelas.get(chave, []) if t > agora - janela]
    if len(_janelas) > 5000:
        _janelas.clear()
    if len(lista) >= limite:
        _janelas[chave] = lista
        return False
    lista.append(agora)
    _janelas[chave] = lista
    return True


def extenso(dt) -> str:
    """"2 de dezembro de 2026 às 14:05" no horário de Brasília."""
    d = to_brasilia(dt)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year} às {d:%H:%M}"


def primeiro_nome(nome: str) -> str:
    return (nome or "").strip().split()[0] if (nome or "").strip() else ""


# --- dados -----------------------------------------------------------------------------------------------------

def envio_por_token(token: str) -> V2CofEnvio | None:
    if not TOKEN_COF.match(token or ""):
        return None
    return V2CofEnvio.query.filter_by(token=token).filter(V2CofEnvio.excluido_em.is_(None)).first()


def envio_por_token_formulario(token: str) -> V2CofEnvio | None:
    if not TOKEN_FORM.match(token or ""):
        return None
    return (V2CofEnvio.query.filter_by(token_qualificacao=token).filter(V2CofEnvio.excluido_em.is_(None))
            .first())


def _evento(envio: V2CofEnvio, tipo: str, ip, ua) -> None:
    db.session.add(V2CofEvento(envio_id=envio.id, tipo=tipo, ip=ip, user_agent=ua, criado_em=utcnow()))


def _recente(envio: V2CofEnvio, tipo: str, minutos: int = 5) -> bool:
    desde = utcnow() - timedelta(minutes=minutos)
    return db.session.query(V2CofEvento.id).filter(V2CofEvento.envio_id == envio.id, V2CofEvento.tipo == tipo,
                                                   V2CofEvento.criado_em > desde).first() is not None


def registrar_abertura(envio: V2CofEnvio) -> None:
    """Cada abertura do link vira um registro; a primeira também preenche aberto_em."""
    ip, ua = origem()
    _evento(envio, "aberto", ip, ua)
    if envio.aberto_em is None:
        envio.aberto_em, envio.aberto_ip, envio.aberto_user_agent = utcnow(), ip, ua
        if envio.status in ("enviado", "falha_envio"):
            envio.status = "aberto"
    db.session.commit()


def confirmar(envio: V2CofEnvio):
    """Confirma o recebimento (uma vez só, mesmo com dois cliques ao mesmo tempo). Devolve a data da confirmação."""
    if envio.confirmado_em:
        return envio.confirmado_em
    ip, ua = origem()
    agora = utcnow()
    feito = (V2CofEnvio.query.filter(V2CofEnvio.id == envio.id, V2CofEnvio.confirmado_em.is_(None))
             .update({"confirmado_em": agora, "confirmado_ip": ip, "confirmado_user_agent": ua, "status": "confirmado",
                      "aberto_em": db.func.coalesce(V2CofEnvio.aberto_em, agora),
                      "aberto_ip": db.func.coalesce(V2CofEnvio.aberto_ip, ip),
                      "aberto_user_agent": db.func.coalesce(V2CofEnvio.aberto_user_agent, ua)},
                     synchronize_session=False))
    if feito:
        _evento(envio, "confirmado", ip, ua)
    db.session.commit()
    db.session.refresh(envio)
    return envio.confirmado_em


def registrar_visualizacao(envio: V2CofEnvio) -> None:
    """O leitor de PDF pode pedir o arquivo várias vezes: no máximo um registro a cada 5 minutos."""
    if _recente(envio, "visualizado"):
        return
    ip, ua = origem()
    _evento(envio, "visualizado", ip, ua)
    if envio.visualizado_em is None:
        envio.visualizado_em = utcnow()
    db.session.commit()


def formulario_atual() -> V2CofFormulario | None:
    return V2CofFormulario.query.filter_by(atual=True).order_by(V2CofFormulario.versao.desc()).first()


def estrutura(formulario: V2CofFormulario) -> dict:
    try:
        return json.loads(formulario.estrutura or "{}")
    except ValueError:
        return {}


def registrar_abertura_formulario(envio: V2CofEnvio) -> None:
    if envio.qualificacao_preenchida_em or _recente(envio, "qualificacao_aberta"):
        return
    ip, ua = origem()
    _evento(envio, "qualificacao_aberta", ip, ua)
    if envio.qualificacao_aberta_em is None:
        agora = utcnow()
        envio.qualificacao_aberta_em = agora
        if envio.status_qualificacao == "nao_enviada":  # se o candidato abriu, o link foi enviado
            envio.status_qualificacao = "enviada"
        envio.qualificacao_enviada_em = envio.qualificacao_enviada_em or agora
    db.session.commit()


def salvar_respostas(envio: V2CofEnvio, formulario: V2CofFormulario, respostas: dict) -> bool:
    """Grava as respostas, a marcação no envio e o registro juntos. False: o formulário já tinha sido enviado."""
    if envio.qualificacao_preenchida_em or V2CofResposta.query.filter_by(envio_id=envio.id).first():
        return False
    ip, ua = origem()
    agora = utcnow()
    db.session.add(V2CofResposta(envio_id=envio.id, formulario_id=formulario.id, preenchido_em=agora, ip=ip,
                                 user_agent=ua, respostas=json.dumps(respostas, ensure_ascii=False)))
    envio.qualificacao_preenchida_em = agora
    envio.qualificacao_aberta_em = envio.qualificacao_aberta_em or agora
    if envio.status_qualificacao == "nao_enviada":
        envio.status_qualificacao = "enviada"
    envio.qualificacao_enviada_em = envio.qualificacao_enviada_em or agora
    _evento(envio, "qualificacao_preenchida", ip, ua)
    try:
        db.session.commit()
    except Exception:  # outro envio gravou ao mesmo tempo (resposta única por envio)
        db.session.rollback()
        return False
    return True


# --- páginas ---------------------------------------------------------------------------------------------------

@bp.after_request
def _sem_indice(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _muitas():
    return render_template("v2/cof_publico_aviso.html", titulo="Muitas tentativas",
                           texto="Muitas tentativas em pouco tempo. Aguarde um minuto e recarregue a página."), 429


@bp.route("/cof/<token>")
def cof(token):
    m = modo()
    if not permitir("cof-pagina"):
        return _muitas()
    envio = envio_por_token(token)
    if envio is None:
        abort(404)
    return render_template("v2/cof_publico_cof.html", envio=envio, previa=m == "previa", token=token,
                           nome=primeiro_nome(envio.nome_completo),
                           confirmado=extenso(envio.confirmado_em) if envio.confirmado_em else None)


@bp.route("/cof/<token>/aberto", methods=["POST"])
def cof_aberto(token):
    m = modo()
    if not permitir("cof-aberto", 20):
        return jsonify(erro="Muitas requisições."), 429
    envio = envio_por_token(token)
    if envio is None:
        return jsonify(erro="Link inválido."), 404
    if m == "real":
        registrar_abertura(envio)
    return jsonify(ok=True)


@bp.route("/cof/<token>/confirmar", methods=["POST"])
def cof_confirmar(token):
    m = modo()
    if not permitir("cof-confirmar", 10):
        return _muitas()
    envio = envio_por_token(token)
    if envio is None:
        abort(404)
    if m == "previa":
        flash("Prévia: a confirmação não foi gravada. Com as páginas ligadas, o candidato passa a ver a COF.", "info")
        return redirect(url_for("cof_publico.cof", token=token))
    confirmar(envio)
    return redirect(url_for("cof_publico.cof", token=token))


@bp.route("/cof/<token>/pdf")
def cof_pdf(token):
    m = modo()
    if not permitir("cof-pdf", 30):
        return _muitas()
    envio = envio_por_token(token)
    if envio is None:
        abort(404)
    if not envio.confirmado_em:  # o PDF só sai depois da confirmação de recebimento
        return redirect(url_for("cof_publico.cof", token=token))
    if not cof_arquivos.configured():
        return render_template("v2/cof_publico_aviso.html", titulo="Documento indisponível",
                               texto="Não foi possível abrir o documento agora. Tente de novo em instantes."), 503
    if m == "real":
        registrar_visualizacao(envio)
    baixar = request.args.get("download") == "1"
    return redirect(cof_arquivos.url(envio.pdf_r2_key, 120, filename="COF-Best-Franquias.pdf",
                                     disposition="attachment" if baixar else "inline"))


@bp.route("/qualificacao/<token>", methods=["GET", "POST"])
def qualificacao(token):
    m = modo()
    if not permitir("qualificacao-pagina" if request.method == "GET" else "qualificacao-enviar",
                    60 if request.method == "GET" else 10):
        return _muitas()
    envio = envio_por_token_formulario(token)
    if envio is None:
        abort(404)
    nome = primeiro_nome(envio.nome_completo)

    if envio.qualificacao_preenchida_em:
        resposta = V2CofResposta.query.filter_by(envio_id=envio.id).first()
        form = db.session.get(V2CofFormulario, resposta.formulario_id) if resposta else None
        e = estrutura(form) if form else {}
        return render_template("v2/cof_publico_formulario.html", concluido=True, previa=m == "previa", nome=nome,
                               token=token,
                               titulo=cof_formulario.titulo_curto(e.get("titulo") or "Formulário de qualificação"),
                               mensagem=e.get("mensagemFinal") or "",
                               recebido=extenso(envio.qualificacao_preenchida_em))

    formulario = None
    if request.method == "POST":
        formulario = db.session.get(V2CofFormulario, request.form.get("formulario_id", "")[:36])
    formulario = formulario or formulario_atual()
    if formulario is None:
        return render_template("v2/cof_publico_aviso.html", titulo="Formulário indisponível",
                               texto="O formulário ainda não está disponível. Fale com o seu consultor.")
    e = estrutura(formulario)
    valores, erros, erro_geral = {}, {}, None

    if request.method == "POST":
        valores, erros = cof_formulario.validar(e, cof_formulario.do_formulario(e, request.form))
        if erros:
            erro_geral = "Confira as respostas destacadas."
        elif request.form.get("aceite") != "1":
            erro_geral = "Para enviar, marque a declaração no fim da página."
        elif m == "previa":
            flash("Prévia: as respostas não foram gravadas.", "info")
            return redirect(url_for("cof_publico.qualificacao", token=token))
        else:
            salvar_respostas(envio, formulario, valores)
            return redirect(url_for("cof_publico.qualificacao", token=token))
        # mostra o que foi digitado (também as perguntas que ficaram ocultas, se o candidato mudar de ideia)
        bruto = cof_formulario.do_formulario(e, request.form)
        valores = {**{k: v for k, v in bruto.items() if cof_formulario.respondida(v)}, **valores}

    inicio = 0  # etapa aberta: a primeira com erro (ou a última, se o erro for só o aceite)
    if request.method == "POST":
        inicio = len(e.get("secoes") or [])
        for i, s in enumerate(e.get("secoes") or [], 1):
            if any(p.get("id") in erros for p in s.get("perguntas") or []):
                inicio = i
                break
    return render_template("v2/cof_publico_formulario.html", concluido=False, inicio=inicio, previa=m == "previa",
                           nome=nome,
                           token=token, formulario=formulario, e=e, valores=valores, erros=erros,
                           erro_geral=erro_geral, aceite=request.form.get("aceite") == "1", F=cof_formulario,
                           titulo=cof_formulario.titulo_curto(e.get("titulo") or "Formulário de qualificação"))


@bp.route("/qualificacao/<token>/aberto", methods=["POST"])
def qualificacao_aberta(token):
    m = modo()
    if not permitir("qualificacao-aberto", 20):
        return jsonify(erro="Muitas requisições."), 429
    envio = envio_por_token_formulario(token)
    if envio is None:
        return jsonify(erro="Link inválido."), 404
    if m == "real":
        registrar_abertura_formulario(envio)
    return jsonify(ok=True)


@bp.app_errorhandler(404)
def _nao_encontrado(error):
    """404 das páginas do candidato com a moldura delas (as outras telas seguem com o 404 padrão)."""
    if request.blueprint == "cof_publico":
        return render_template("v2/cof_publico_aviso.html", titulo="Link não encontrado",
                               texto="Este link não existe ou não está mais ativo. Fale com o seu consultor."), 404
    return error

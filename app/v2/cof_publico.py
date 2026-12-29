"""Páginas do candidato da COF (fase 3): a COF e o formulário de qualificação.

Os endereços são os mesmos do envio-cof (/cof/{token} e /qualificacao/{token}), para que na virada o endereço antigo
só precise redirecionar com o mesmo token. Até a virada o envio-cof continua no ar e é ele que grava as aberturas e
as respostas: aqui as páginas ficam desligadas (chave `cof.paginas_candidato`). Desligadas, quem está logado com a
seção COF vê uma prévia, que não grava nada; para os outros o link não existe (404).

Regras que vêm do envio-cof:
- o link abre direto o documento, com a data de envio no topo (2.0.0-alfa.201: não há mais o botão de confirmar o
  recebimento; os 10 dias da Lei 13.966/2019 contam do envio);
- a abertura do link é registrada pelo navegador (não conta a pré-visualização automática do WhatsApp e de filtros de
  e-mail) e fica com data, hora, IP e navegador. Pessoa do time logada não conta;
- envio excluído (`excluido_em`) não abre;
- cada link de formulário aceita um único envio de respostas;
- link de cadastro (/c/{codigo}): o próprio candidato preenche os dados e recebe a COF na hora, em nome do dono do
  link (origem "link_cadastro"). Aceite da LGPD obrigatório, campo-armadilha para robôs e no máximo 5 cadastros por
  IP e 40 por link a cada hora. `?m=home_office` ou `?m=sala_comercial` fixa o modelo.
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
from .cof_models import V2CofEnvio, V2CofEvento, V2CofFormulario, V2CofPessoa, V2CofResposta

bp = Blueprint("cof_publico", __name__)

CHAVE = "cof.paginas_candidato"
TOKEN_COF = re.compile(r"^[A-Za-z0-9_-]{43}$")
TOKEN_FORM = re.compile(r"^[0-9a-f]{64}$")
CODIGO_LINK = re.compile(r"^[A-Za-z0-9]{12}$")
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
    return permitir_chave(f"{rota}:{origem()[0] or 'sem-ip'}", limite, janela)


def permitir_chave(chave: str, limite: int, janela: int) -> bool:
    agora = time.monotonic()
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
    return V2CofEnvio.query.filter_by(token=token).filter(V2CofEnvio.excluido_em.is_(None),
                                                          V2CofEnvio.cancelada_em.is_(None)).first()


def _sem_cof(token: str):
    """O link não abre COF. Se ela foi cancelada por uma nova (2.0.0-alfa.183), o candidato é avisado."""
    if TOKEN_COF.match(token or "") and V2CofEnvio.query.filter_by(token=token).filter(
            V2CofEnvio.excluido_em.is_(None), V2CofEnvio.cancelada_em.isnot(None)).first() is not None:
        return render_template("v2/cof_publico_aviso.html", titulo="Este link foi desativado",
                               texto="Uma nova COF foi gerada para você e substitui esta. Use o link mais recente que "
                                     "você recebeu ou fale com o seu consultor."), 410
    abort(404)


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


def registrar_visualizacao(envio: V2CofEnvio) -> None:
    """O leitor de PDF pode pedir o arquivo várias vezes: no máximo um registro a cada 5 minutos. Quem chegou ao PDF abriu a
    COF, mesmo que o aviso do navegador não tenha chegado."""
    if envio.aberto_em is None:
        registrar_abertura(envio)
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


def _tempos(raw, etapas: int) -> list[int]:
    """Segundos em cada etapa, medidos pelo navegador (cof-publico.js). Vazio se não veio ou não faz sentido."""
    try:
        lista = json.loads(raw or "")
    except ValueError:
        return []
    if not isinstance(lista, list) or len(lista) != etapas + 1 or not all(
            type(s) in (int, float) and 0 <= s <= 30 * 86400 for s in lista):
        return []
    return [round(s) for s in lista]


def salvar_respostas(envio: V2CofEnvio, formulario: V2CofFormulario, respostas: dict, tempos: list[int] = ()) -> bool:
    """Grava as respostas, a marcação no envio e o registro juntos. False: o formulário já tinha sido enviado."""
    if envio.qualificacao_preenchida_em or V2CofResposta.query.filter_by(envio_id=envio.id).first():
        return False
    ip, ua = origem()
    agora = utcnow()
    db.session.add(V2CofResposta(envio_id=envio.id, formulario_id=formulario.id, preenchido_em=agora, ip=ip,
                                 user_agent=ua, respostas=json.dumps(respostas, ensure_ascii=False),
                                 tempos=json.dumps(tempos) if tempos else None))
    envio.qualificacao_preenchida_em = agora
    # o aviso de abertura pode não ter chegado: vale o tempo que o navegador mediu
    envio.qualificacao_aberta_em = envio.qualificacao_aberta_em or agora - timedelta(seconds=sum(tempos))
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
        return _sem_cof(token)
    return render_template("v2/cof_publico_cof.html", envio=envio, previa=m == "previa", token=token,
                           enviada=extenso(envio.mandado_em) if envio.mandado_em else None)


@bp.route("/cof/<token>/aberto", methods=["POST"])
def cof_aberto(token):
    m = modo()
    if not permitir("cof-aberto", 20):
        return jsonify(erro="Muitas requisições."), 429
    envio = envio_por_token(token)
    if envio is None:
        return jsonify(erro="Link inválido."), 404
    if m == "real" and not current_user.is_authenticated:
        registrar_abertura(envio)
    return jsonify(ok=True)


@bp.route("/cof/<token>/confirmar", methods=["POST"])
def cof_confirmar(token):
    """O botão saiu na 2.0.0-alfa.201. Quem estava com a página antiga aberta vai para o documento."""
    modo()
    if envio_por_token(token) is None:
        return _sem_cof(token)
    return redirect(url_for("cof_publico.cof", token=token))


@bp.route("/cof/<token>/pdf")
def cof_pdf(token):
    from . import cof_envio

    m = modo()
    if not permitir("cof-pdf", 30):
        return _muitas()
    envio = envio_por_token(token)
    if envio is None:
        return _sem_cof(token)
    if not cof_arquivos.configured():
        return render_template("v2/cof_publico_aviso.html", titulo="Documento indisponível",
                               texto="Não foi possível abrir o documento agora. Tente de novo em instantes."), 503
    if m == "real" and not current_user.is_authenticated:
        registrar_visualizacao(envio)
    baixar = request.args.get("download") == "1"
    return redirect(cof_arquivos.url(cof_envio.documento(envio), 120, filename="COF-Best-Franquias.pdf",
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
                               # o título já agradece (2.0.0-alfa.214): "Obrigado!" no começo da mensagem sairia repetido
                               mensagem=re.sub(r"^\s*obrigad[oa]\s*[!.]\s*", "", e.get("mensagemFinal") or "", flags=re.I),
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
            salvar_respostas(envio, formulario, valores,
                             _tempos(request.form.get("tempos"), len(e.get("secoes") or [])))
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


@bp.route("/qualificacao/cep/<cep>")
def qualificacao_cep(cep):
    """Endereço do CEP, para preencher os outros campos (2.0.0-alfa.213). Não achou ou serviço fora do ar: digita à mão."""
    from .cep import Indisponivel, buscar

    modo()
    if not re.fullmatch(r"[0-9]{8}", cep):
        abort(404)
    if not permitir("qualificacao-cep", 20):
        return jsonify(erro="Muitas requisições."), 429
    try:
        found = buscar(cep)
    except Indisponivel:
        return jsonify(erro="indisponivel"), 503
    return jsonify(endereco=found) if found else (jsonify(erro="nao_existe"), 404)


@bp.route("/qualificacao/<token>/aberto", methods=["POST"])
def qualificacao_aberta(token):
    m = modo()
    if not permitir("qualificacao-aberto", 20):
        return jsonify(erro="Muitas requisições."), 429
    envio = envio_por_token_formulario(token)
    if envio is None:
        return jsonify(erro="Link inválido."), 404
    if m == "real" and not current_user.is_authenticated:  # o time conferindo o link não conta (2.0.0-alfa.207)
        registrar_abertura_formulario(envio)
    return jsonify(ok=True)


# --- link de cadastro ------------------------------------------------------------------------------------------

def dono_do_link(codigo: str) -> V2CofPessoa | None:
    if not CODIGO_LINK.match(codigo or ""):
        return None
    return V2CofPessoa.query.filter_by(codigo_link=codigo, ativo=True).first()


@bp.route("/c/<codigo>", methods=["GET", "POST"])
def cadastro(codigo):
    """O candidato preenche os próprios dados e recebe a COF na hora (link de cadastro de um closer)."""
    from . import cof_envio
    from .cof_telas import MODELO

    m = modo()
    if not permitir("cadastro-pagina"):
        return _muitas()
    dono = dono_do_link(codigo)
    if dono is None:
        abort(404)
    disponiveis = cof_envio.disponiveis()
    fixo = request.args.get("m")
    fixo = fixo if fixo in MODELO and disponiveis.get(fixo) else None
    dados, erros, erro = {"modelo": fixo or ""}, {}, None
    if request.method == "POST":
        form = request.form.to_dict()
        if fixo:
            form["modelo"] = fixo
        dados, erros = cof_envio.validar(form)
        dados["cpf"], dados["telefone"] = form.get("cpf", ""), form.get("telefone", "")
        if not (permitir_chave(f"cadastro-ip:{origem()[0] or 'sem-ip'}", 5, 3600)
                and permitir_chave(f"cadastro-link:{codigo}", 40, 3600)):
            erro = "Muitos cadastros em pouco tempo. Tente de novo mais tarde ou fale com o seu consultor."
        elif form.get("site"):  # campo invisível: pessoas não preenchem, robôs sim
            erro = "Não foi possível concluir o cadastro."
        elif not form.get("aceite"):
            erro = "Para continuar, aceite o uso dos seus dados no processo de franquia."
        elif erros:
            erro = "Confira os campos destacados."
        elif m == "previa":
            flash("Prévia: os dados estão certos, mas a COF não foi gerada (as páginas do candidato ainda estão "
                  "desligadas).", "info")
        else:
            limpos, _ = cof_envio.validar(form)
            try:
                envio = cof_envio.criar(limpos, dono, origem="link_cadastro", quem=origem())
            except cof_envio.ErroEnvio:
                db.session.rollback()
                erro = "Não foi possível gerar a sua COF agora. Tente de novo em instantes."
            else:
                return redirect(url_for("cof_publico.cof", token=envio.token))
    return render_template("v2/cof_publico_cadastro.html", previa=m == "previa", dono=dono, codigo=codigo,
                           disponiveis=disponiveis, fixo=fixo, modelos=MODELO, dados=dados, erros=erros, erro=erro,
                           primeiro=primeiro_nome(dono.nome or "")), (400 if erro else 200)


@bp.app_errorhandler(404)
def _nao_encontrado(error):
    """404 das páginas do candidato com a moldura delas (as outras telas seguem com o 404 padrão)."""
    if request.blueprint == "cof_publico":
        return render_template("v2/cof_publico_aviso.html", titulo="Link não encontrado",
                               texto="Este link não existe ou não está mais ativo. Fale com o seu consultor."), 404
    return error


# --- endereços antigos do envio-cof -----------------------------------------------------------------------------
# Com o domínio do envio-cof apontando para o BestPipe, os links já mandados (/cof, /qualificacao, /c) abrem direto,
# com o mesmo token. Os endereços do painel de lá (favoritos, atalhos na tela inicial) levam à tela equivalente.

ENDERECO_LINKS = "cof.endereco_links"


def endereco_links() -> str:
    """Domínio dos links mandados ao candidato (ex.: https://cof.seudominio.com.br); vazio = o endereço aberto."""
    return (AppSetting.get(ENDERECO_LINKS) or "").rstrip("/")


def _para(endpoint: str, **valores):
    alvo = url_for(endpoint, **valores)
    if request.query_string:
        alvo += "?" + request.query_string.decode("latin-1")
    return redirect(alvo)


ANTIGOS = [
    ("/mobile", "v2.cof_nova"), ("/rapido", "v2.cof_nova"), ("/envios", "v2.cof_envios"),
    ("/contratos", "v2.cof_contratos"), ("/contratos/novo", "v2.cof_contrato_novo"), ("/aditivos", "v2.cof_aditivos"),
    ("/aditivos/novo", "v2.cof_aditivo_novo"), ("/modelos", "v2.cof_modelos"), ("/mensagens", "v2.cof_mensagens_padrao"),
    ("/formulario", "v2.cof_formulario_editar"), ("/minha-conta", "v2.account"),
]


def _registrar_antigos():
    for caminho, endpoint in ANTIGOS:
        bp.add_url_rule(caminho, f"antigo{caminho.replace('/', '_').replace('-', '_')}",
                        lambda endpoint=endpoint: _para(endpoint))


_registrar_antigos()


@bp.route("/envios/<envio_id>")
def antigo_envio(envio_id):
    return _para("v2.cof_envio", envio_id=envio_id)


@bp.route("/envios/<envio_id>/qualificacao")
def antigo_respostas(envio_id):
    return _para("v2.cof_respostas", envio_id=envio_id)


@bp.route("/api/cof/<token>/pdf")
def antigo_cof_pdf(token):
    return _para("cof_publico.cof_pdf", token=token)


@bp.route("/api/envios/<envio_id>/pdf")
def antigo_envio_pdf(envio_id):
    return _para("v2.cof_pdf", envio_id=envio_id)


@bp.route("/api/envios/<envio_id>/qualificacao/pdf")
def antigo_respostas_pdf(envio_id):
    return _para("v2.cof_respostas_pdf", envio_id=envio_id)


@bp.route("/api/<tipo>/<doc_id>/pdf")
def antigo_documento_pdf(tipo, doc_id):
    if tipo not in ("contratos", "aditivos"):
        abort(404)
    return _para("v2.cof_documento_pdf", tipo=tipo, doc_id=doc_id)

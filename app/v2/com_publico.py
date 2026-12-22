"""Comissões fora do BestPipe: o franqueado e os links públicos (fase 4). Responde em /comissoes/api/..., com os mesmos
caminhos da API de origem: na virada, o endereço de sempre (comissoes-best-franquias.vercel.app) passa a buscar aqui.

- **Franqueado:** conta própria (v2_com_usuarios + v2_com_senhas) e sessão própria, num cookie que não é o do BestPipe:
  entrar aqui não abre nada de lá, e o login do BestPipe não vale aqui. Só alcança a própria unidade: cada rota usa a
  unidade da sessão, nunca a que vier na requisição.
- **Sem login:** link de venda da unidade e anexo da nota.

Fechado até a virada: antes disso responde "em atualização" (é o que o franqueado vê nos minutos entre o endereço
antigo passar a buscar aqui e a cópia final terminar). Só o
anexo da nota abre também no teste de gravação, porque o PDF gerado nele leva o link.
"""

import base64
import hashlib
import hmac
import secrets
import time
from functools import wraps

from flask import Blueprint, Response, abort, g, request
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from ..models import db
from . import com_api, com_escrita
from .com_escrita import TIPOS_FOTO, Erro, _achar, _arquivo_ou_nada, _inserir, _mudar, _texto, _um
from .com_tabelas import SENHAS, SESSOES, TABELAS

bp = Blueprint("com_publico", __name__)

BESTPIPE, ENDERECO = "https://sist-bestpipe.vercel.app", "https://comissoes-best-franquias.vercel.app"
SITES = (BESTPIPE, ENDERECO)  # as duas páginas que mandam arquivo direto ao bucket
MARCA = "X-Comissoes"  # por ela a virada sabe que o endereço antigo já busca aqui
FECHADO = "O sistema está em atualização. Volte daqui a alguns minutos."
COOKIE = "com_sid"
SESSAO_SEGUNDOS = 7 * 86400
ESPERA = 15 * 60
PEDE_LOGIN = (f"Para abrir este arquivo, entre com a conta da sua unidade em {ENDERECO} e abra o link de novo.\n"
              "Equipe da Best Franquias: abra o arquivo pela venda, no sistema interno.")
ACEITOS = ("application/pdf", *TIPOS_FOTO)
VENDAS_POR_DIA = 50


@bp.after_request
def _cabecalhos(resposta):
    resposta.headers["Cache-Control"] = "private, no-store"
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["X-Robots-Tag"] = "noindex, nofollow"
    resposta.headers[MARCA] = "bestpipe"
    return resposta


# ------------------------------------------------------------------ sessão do franqueado

def _resumo(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _da_sessao() -> dict | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    t = TABELAS["usuarios"]
    linha = db.session.execute(
        select(t).join(SESSOES, SESSOES.c.usuario_id == t.c.id)
        .where(SESSOES.c.id == _resumo(token), SESSOES.c.expira_em > int(time.time()), t.c.ativo == 1,
               t.c.perfil == "franqueado", t.c.franquia_id.is_not(None))).mappings().first()
    return {k: linha[k] for k in ("id", "nome", "email", "perfil", "franquia_id", "foto_id")} if linha else None


def _confere(guardada: str, senha: str) -> bool:
    """Confere a senha; a que veio do sistema de origem está no formato de lá (pbkdf2$voltas$sal$código)."""
    if not guardada.startswith("pbkdf2$"):
        return check_password_hash(guardada, senha)
    _, voltas, sal, codigo = guardada.split("$")
    calculado = hashlib.pbkdf2_hmac("sha256", senha.encode(), base64.b64decode(sal), int(voltas))
    return hmac.compare_digest(calculado, base64.b64decode(codigo))


def _abrir_sessao(usuario_id: str) -> str:
    token, agora = secrets.token_urlsafe(32), int(time.time())
    db.session.execute(SESSOES.delete().where(SESSOES.c.expira_em < agora))
    db.session.execute(SESSOES.insert().values(id=_resumo(token), usuario_id=usuario_id,
                                               expira_em=agora + SESSAO_SEGUNDOS))
    return token


def _rota(metodo: str, caminho: str, login: bool = True, trava: bool = True):
    """Rota da API de fora. `login`: exige a sessão do franqueado. `trava`: entra na fila das gravações (conferir senha
    demora e não pode segurar a fila)."""
    def decorar(fn):
        @wraps(fn)
        def rota(**args):
            from .com_views import _responder

            try:
                if com_escrita.situacao() != com_escrita.LIGADO:
                    raise Erro(503, FECHADO)
                if metodo != "GET":
                    # outro site não consegue mandar este cabeçalho (e o cookie é SameSite=Lax)
                    if request.headers.get("X-Requested-With") != "comissoes":
                        raise Erro(403, "Requisição recusada.")
                    if trava:
                        com_escrita.travar()
                    if com_escrita.situacao() != com_escrita.LIGADO:
                        raise Erro(503, FECHADO)
                g.com_franqueado = _da_sessao()
                if login and g.com_franqueado is None:
                    if metodo == "GET" and "text/html" in request.headers.get("Accept", ""):
                        # link de arquivo aberto direto, como nos PDFs de análise já enviados
                        return Response(PEDE_LOGIN, 401, mimetype="text/plain")
                    raise Erro(401, "Sua sessão expirou. Faça login de novo." if request.cookies.get(COOKIE)
                               else "Faça login.")
                saida = fn(**args)
                db.session.commit()
            except Erro as exc:
                db.session.rollback()
                return _responder({"erro": exc.mensagem}, exc.status)
            return saida if isinstance(saida, Response) else _responder(saida)

        return bp.route(f"/comissoes/api{caminho}", methods=[metodo])(rota)
    return decorar


def _corpo() -> dict:
    corpo = request.get_json(silent=True) if request.data else {}
    if not isinstance(corpo, dict):
        raise Erro(400, "Requisição inválida.")
    return corpo


@bp.route("/comissoes/api/<path:_caminho>", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def nao_existe(_caminho):
    """O que não é do franqueado (nem existe aqui): recusa em JSON, como as telas esperam."""
    from .com_views import _responder

    if com_escrita.situacao() != com_escrita.LIGADO:
        return _responder({"erro": FECHADO}, 503)
    if _da_sessao():
        return _responder({"erro": "Seu acesso é só de consulta da sua unidade."}, 403)
    return _responder({"erro": "Não encontrado."}, 404)


@_rota("GET", "/sessao", login=False)
def sessao():
    return {"usuario": g.com_franqueado}


@_rota("POST", "/login", login=False, trava=False)
def entrar():
    from .com_views import _responder

    b = _corpo()
    email, senha = _texto(b.get("email"), 200, True).lower(), b.get("senha")
    senha = senha if isinstance(senha, str) else ""
    t, agora = TABELAS["usuarios"], int(time.time())
    u = db.session.execute(
        select(t.c.id, t.c.ativo, t.c.franquia_id, SENHAS.c.senha_hash, SENHAS.c.falhas, SENHAS.c.bloqueado_ate)
        .join(SENHAS, SENHAS.c.usuario_id == t.c.id)
        .where(func.lower(t.c.email) == email, t.c.perfil == "franqueado")).mappings().first()
    if u is None:
        generate_password_hash(senha[:200])  # mesmo tempo de resposta de quando o e-mail existe
        raise Erro(401, "E-mail ou senha incorretos.")
    if u["bloqueado_ate"] > agora:
        raise Erro(429, "Muitas tentativas. Espere 15 minutos e tente de novo.")
    conta = SENHAS.update().where(SENHAS.c.usuario_id == u["id"])
    if len(senha) > 200 or not _confere(u["senha_hash"], senha):
        falhas = u["falhas"] + 1
        db.session.execute(conta.values(falhas=0, bloqueado_ate=agora + ESPERA) if falhas >= 5
                           else conta.values(falhas=falhas))
        db.session.commit()  # a contagem vale mesmo com a recusa
        raise Erro(401, "E-mail ou senha incorretos.")
    if not u["ativo"] or not u["franquia_id"]:
        raise Erro(403, "Este acesso está desativado. Fale com a Best Franquias.")
    db.session.execute(conta.values(falhas=0, bloqueado_ate=0))
    resposta = _responder(com_escrita.OK)
    resposta.set_cookie(COOKIE, _abrir_sessao(u["id"]), max_age=SESSAO_SEGUNDOS, httponly=True, samesite="Lax",
                        secure=request.is_secure)
    return resposta


@_rota("POST", "/logout", login=False, trava=False)
def sair():
    from .com_views import _responder

    db.session.execute(SESSOES.delete().where(SESSOES.c.id == _resumo(request.cookies.get(COOKIE) or "")))
    resposta = _responder(com_escrita.OK)
    resposta.delete_cookie(COOKIE)
    return resposta


@_rota("PUT", "/minha-senha")
def minha_senha():
    b, u = _corpo(), g.com_franqueado
    atual = db.session.execute(select(SENHAS.c.senha_hash).where(SENHAS.c.usuario_id == u["id"])).scalar()
    if not atual or not _confere(atual, str(b.get("atual") or "")[:200]):
        raise Erro(400, "A senha atual está errada.")
    from .com_views import _responder

    com_escrita.definir_senha(u["id"], b.get("nova"))  # derruba as outras sessões; esta continua, com cookie novo
    resposta = _responder(com_escrita.OK)
    resposta.set_cookie(COOKIE, _abrir_sessao(u["id"]), max_age=SESSAO_SEGUNDOS, httponly=True, samesite="Lax",
                        secure=request.is_secure)
    return resposta


@_rota("PUT", "/minha-foto")
def minha_foto():
    """A foto do franqueado é a da unidade dele. Só vale arquivo que ele enviou: a foto da unidade ele pode abrir, e
    apontar para outro arquivo seria um jeito de ler o que não é dele."""
    u, aid = g.com_franqueado, _corpo().get("arquivoId")
    if aid and _um("arquivos", id=_texto(aid, 40), criado_por=u["id"]) is None:
        raise Erro(400, "Envie a foto de novo.")
    _mudar("franquias", {"id": u["franquia_id"]}, foto_id=com_escrita._foto(u, aid))
    return com_escrita.OK


# ------------------------------------------------------------------ a unidade do franqueado

@_rota("GET", "/dados")
def dados():
    return com_api.dados(g.com_franqueado)


@_rota("GET", "/vendas/<id_>/regra-comissao")
def regra(id_):
    if _um("vendas", id=id_, franquia_id=g.com_franqueado["franquia_id"]) is None:
        raise Erro(404, "Venda não encontrada.")
    return com_api.regra_da_venda(id_)


@_rota("PATCH", "/vendas/<id_>/apolice")
def apolice(id_):
    """Só insere: arquivo enviado por ele, numa venda da unidade que ainda não tem apólice."""
    u, aid = g.com_franqueado, _texto(_corpo().get("apoliceId"), 40)
    if not aid or _um("arquivos", id=aid, criado_por=u["id"]) is None:
        raise Erro(400, "Envie o arquivo da apólice.")
    if not _mudar("vendas", {"id": id_, "franquia_id": u["franquia_id"], "apolice_id": None}, apolice_id=aid):
        raise Erro(409, "Esta venda já tem apólice ou não é da sua unidade.")
    return com_escrita.OK


def _analise_dele(id_: str) -> None:
    if _um("analises", id=id_, franquia_id=g.com_franqueado["franquia_id"]) is None:
        raise Erro(404, "Análise não encontrada.")


@_rota("POST", "/analises")
def analise_nova():
    u = g.com_franqueado
    return com_escrita.analise_nova(u, {**_corpo(), "franquiaId": u["franquia_id"]})


@_rota("PUT", "/analises/<id_>")
def analise_editar(id_):
    u = g.com_franqueado
    _analise_dele(id_)
    return com_escrita.analise_editar(u, {**_corpo(), "franquiaId": u["franquia_id"]}, id_)


@_rota("DELETE", "/analises/<id_>")
def analise_excluir(id_):
    _analise_dele(id_)
    return com_escrita.analise_excluir(g.com_franqueado, {}, id_)


@_rota("POST", "/arquivos")
def arquivo_enviar():
    return com_escrita.receber_arquivo(g.com_franqueado, request.files.get("arquivo"), ACEITOS)


@_rota("POST", "/arquivos/envio")
def arquivo_iniciar():
    return com_escrita.arquivo_iniciar(g.com_franqueado, _corpo(), ACEITOS)


@_rota("POST", "/arquivos/pronto")
def arquivo_concluir():
    return com_escrita.arquivo_concluir(g.com_franqueado, _corpo())


@_rota("GET", "/arquivos/<id_>")
def arquivo(id_):
    """Os arquivos da unidade: apólice e regra das vendas, anexo das notas, a foto e o que ele mesmo enviou."""
    from .com_views import servir_arquivo

    u = g.com_franqueado
    unidade = {"franquia_id": u["franquia_id"]}
    a = _achar("arquivos", id_, 404, "Arquivo não encontrado.")
    if not (a["criado_por"] == u["id"] or id_ == u["foto_id"] or _um("vendas", apolice_id=id_, **unidade)
            or _um("vendas", regra_id=id_, **unidade) or _um("notas", anexo_id=id_, **unidade)
            or _um("franquias", foto_id=id_, id=u["franquia_id"])):
        raise Erro(404, "Arquivo não encontrado.")
    return servir_arquivo(a, baixar=bool(request.args.get("baixar")))


# ------------------------------------------------------------------ links sem login

def _unidade_do_link(token: str) -> dict:
    f = _um("franquias", link_token=token, ativa=1) if token else None
    if f is None:
        raise Erro(404, "Este link não está mais ativo. Peça um novo à Best Franquias.")
    return f


@_rota("GET", "/publico/<token>", login=False)
def link(token):
    f = _unidade_do_link(token)
    produtos = sorted(com_api._linhas("produtos"), key=lambda p: p["ordem"])
    nomes = {x["id"]: x["nome"] for x in com_api._linhas("fornecedores", ativo=1)}
    fornecedores: dict[str, list] = {}
    for x in com_api._linhas("produto_fornecedor"):
        if x["fornecedor_id"] in nomes:
            fornecedores.setdefault(x["produto_id"], []).append(nomes[x["fornecedor_id"]])
    return {"unidade": {"codigo": f["codigo"], "nome": f["responsavel"] or f["nome"], "temFoto": bool(f["foto_id"])},
            "produtos": [{"id": p["id"], "nome": p["nome"]} for p in produtos],
            "fornecedores": {k: sorted(v, key=com_api._nocase) for k, v in fornecedores.items()}}


@_rota("GET", "/publico/<token>/foto", login=False)
def link_foto(token):
    from .com_views import servir_arquivo

    f = _unidade_do_link(token)
    return servir_arquivo(_achar("arquivos", f["foto_id"], 404, "Sem foto."))


@_rota("POST", "/publico/<token>/envio", login=False)
def link_envio(token):
    """Apólice acima do limite da Vercel: sobe direto no R2, e a venda leva o recibo no campo "envio"."""
    f = _unidade_do_link(token)
    _limite_do_dia(f)
    return com_escrita.arquivo_iniciar({"id": "link:" + f["id"]}, _corpo(), ACEITOS)


def _limite_do_dia(f: dict) -> None:
    t = TABELAS["vendas"]
    hoje = db.session.execute(select(func.count()).select_from(t).where(
        t.c.franquia_id == f["id"], t.c.origem == "link", t.c.criado_em == com_escrita._hoje())).scalar()
    if hoje >= VENDAS_POR_DIA:
        raise Erro(429, "Muitas vendas registradas hoje por este link. Fale com a Best Franquias.")


@_rota("POST", "/publico/<token>/vendas", login=False)
def link_venda(token):
    """Venda registrada pelo franqueado: entra como "nova", sem parcelas, para o time conferir."""
    f = _unidade_do_link(token)
    _limite_do_dia(f)
    b = request.form
    produto = _achar("produtos", _texto(b.get("produtoId"), 40, True), 400, "Produto inválido.")
    v = {"id": com_escrita._id(), "franquia_id": f["id"], "produto_id": produto["id"],
         "fornecedor": com_escrita._fornecedor(
             {"fornecedor": b.get("fornecedor"), "fornecedorOutro": b.get("fornecedorOutro") == "1"}, produto["id"]),
         "data": com_escrita._data(b.get("data")), "cliente": _texto(b.get("cliente"), 160, True),
         "bitrix": "" if produto["id"] == "cambio" else com_escrita._link(_texto(b.get("bitrix"), 500, True)),
         "observacoes": _texto(b.get("observacoes"), 2000), "pct": f["comissao"], "criado_em": com_escrita._hoje(),
         "criado_por": "Link do franqueado", "nova": 1, "origem": "link"}
    quem, envio = {"id": "link:" + f["id"]}, request.files.get("apolice")
    if b.get("envio"):
        a = com_escrita.arquivo_concluir(quem, {"envio": b["envio"]})
    elif envio is None:
        raise Erro(400, "Envie a apólice ou o documento da negociação.")
    else:
        a = com_escrita.receber_arquivo(quem, envio, ACEITOS)
    _inserir("vendas", {**v, "apolice_id": _arquivo_ou_nada(a["id"])})
    return com_escrita.OK


@bp.route("/comissoes/anexo/<token>")
@bp.route("/comissoes/api/publico/anexo/<token>")
def anexo(token):
    """Anexo da nota, pelo link que vai no PDF de solicitação de pagamento (o financeiro abre sem entrar no sistema)."""
    from .com_views import servir_arquivo

    a = com_escrita.anexo_publico(token)
    if a is None:
        abort(404)
    return servir_arquivo(a)

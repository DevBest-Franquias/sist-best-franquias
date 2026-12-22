"""Comissões no BestPipe. Fase 1: trazer os dados do sistema de comissões e conferir os arquivos no R2, em
Configurações → Dados e integrações (só o admin master). Fase 2: as telas do time em Ongoing → Comissões, só consulta.

As telas são as do sistema de comissões (scripts/comissoes_telas.py), abertas num quadro dentro da moldura do BestPipe
para os estilos não se misturarem; elas leem a API daqui (com_api.py). Fase 3: gravação (com_escrita.py), travada até a
virada, com um modo de teste só para o admin master; a trava é daqui e não depende da tela. São dados financeiros: além da seção Comissões no perfil, a pessoa precisa ter acesso ativo de administrador ou
operador no sistema de comissões (com_api.pessoa). Franqueado não entra."""

import gzip
import json
from functools import wraps
from urllib.parse import quote

from flask import Response, abort, current_app, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from ..version import NEXT
from .. import csrf
from ..models import AppSetting, db
from . import bp, cof_arquivos, com_api, com_copia, com_escrita

SISTEMA_ATUAL = "https://comissoes-best-franquias.vercel.app/"
SO_CONSULTA = "Aqui é só consulta por enquanto. Para alterar, use o sistema de comissões atual."
MAX_RESPOSTA = 4_000_000  # a Vercel corta respostas acima de 4,5 MB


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
            "bucket": cof_arquivos.settings("com")["bucket"], "report": relatorio, "reais": reais,
            "situacao": com_escrita.situacao()}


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


@bp.route("/configuracoes/dados/comissoes/teste", methods=["POST"])
def data_com_teste():
    """Abre o teste de gravação, só para o admin master. Quem encerra é a cópia, que também desfaz o que foi gravado."""
    if not current_user.is_master:
        abort(403)
    com_escrita.travar()
    if com_escrita.situacao() == com_escrita.CONSULTA and com_copia.ultimo_relatorio():
        AppSetting.put(com_escrita.CHAVE, com_escrita.TESTE)
        flash("Teste de gravação aberto: só você grava. Para encerrar e desfazer tudo, use Encerrar teste.", "success")
    db.session.commit()
    return _voltar()


# ------------------------------------------------------------------ telas do time

@bp.route("/comissoes/")
def com_inicio():
    pessoa = com_api.pessoa(current_user)
    relatorio = com_copia.ultimo_relatorio() or {}
    if relatorio.get("when"):
        from .cof_views import _br

        relatorio["when_br"] = _br(relatorio["when"])
    return render_template("v2/comissoes.html", pessoa=pessoa, relatorio=relatorio, sistema=SISTEMA_ATUAL,
                           situacao=com_escrita.situacao(), grava=com_escrita.pode_gravar(current_user))


@bp.route("/comissoes/telas")
def com_telas():
    if com_api.pessoa(current_user) is None:
        abort(403)
    return render_template("v2/comissoes_telas.html", versao=NEXT,
                           config={"consulta": "" if com_escrita.pode_gravar(current_user) else SO_CONSULTA,
                                   "publico": SISTEMA_ATUAL})


def _responder(dados, status: int = 200) -> Response:
    corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode()
    resp = Response(status=status, mimetype="application/json")
    if len(corpo) > 100_000 and "gzip" in request.headers.get("Accept-Encoding", ""):
        corpo = gzip.compress(corpo, 6)
        resp.headers["Content-Encoding"] = "gzip"
        resp.headers["Vary"] = "Accept-Encoding"
    resp.set_data(corpo)
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


def _api(caminho: str, so_admin: bool = False):
    """Rota de leitura da API: confere o acesso e responde em JSON, com os mesmos erros do sistema de comissões. O que
    a função devolve como None vira 404."""
    def decorar(fn):
        @wraps(fn)
        def rota(**args):
            g.com_pessoa = com_api.pessoa(current_user)
            if g.com_pessoa is None:
                return _responder({"erro": "Seu login não tem acesso ao sistema de comissões."}, 403)
            if so_admin and g.com_pessoa["perfil"] != "admin":
                return _responder({"erro": "Só administradores podem fazer isso."}, 403)
            saida = fn(**args)
            if saida is None:
                return _responder({"erro": "Não encontrado."}, 404)
            return saida if isinstance(saida, Response) else _responder(saida)

        return bp.route(f"/comissoes/api{caminho}")(rota)
    return decorar


@_api("/sessao")
def com_api_sessao():
    return {"usuario": g.com_pessoa}


@_api("/dados")
def com_api_dados():
    return com_api.dados(g.com_pessoa)


@_api("/splitc")
def com_api_splitc():
    return com_api.splitc()


@_api("/splitc/<mes_id>")
def com_api_splitc_mes(mes_id):
    return com_api.splitc_mes(mes_id)


@_api("/splitc-analises")
def com_api_splitc_analises():
    return com_api.splitc_analises()


@_api("/produtos-parceiro")
def com_api_produtos_parceiro():
    return com_api.produtos_parceiro()


@_api("/regras-comissao", so_admin=True)
def com_api_regras():
    return com_api.regras_comissao()


@_api("/vendas/<venda_id>/regra-comissao")
def com_api_regra_da_venda(venda_id):
    return com_api.regra_da_venda(venda_id)


@_api("/arquivos/<arquivo_id>")
def com_api_arquivo(arquivo_id):
    a = com_api.arquivo(arquivo_id)
    return a and servir_arquivo(a, baixar=bool(request.args.get("baixar")))


def servir_arquivo(a: dict, baixar: bool = False) -> Response:
    """Apólice, nota, planilha ou foto. O arquivo passa por aqui (as telas também leem planilhas e desenham fotos no
    PDF); só o que não cabe na resposta da Vercel vai por link assinado do R2, que vence em 2 minutos."""
    na_pagina = not baixar and (a["tipo"] == "application/pdf" or a["tipo"].startswith("image/"))
    disposicao = "inline" if na_pagina else "attachment"
    try:
        if a["tamanho"] > MAX_RESPOSTA:
            nome = a["nome"].encode("ascii", "ignore").decode().replace('"', "") or "arquivo"
            return redirect(cof_arquivos.url(a["chave"], 120, filename=nome, disposition=disposicao, origem="com"))
        corpo = cof_arquivos.read(a["chave"], origem="com")
    except (cof_arquivos.R2Error, OSError):
        return _responder({"erro": "Não foi possível abrir o arquivo agora."}, 502)
    resp = Response(corpo, mimetype=a["tipo"])
    resp.headers["Content-Disposition"] = f"{disposicao}; filename*=UTF-8''{quote(a['nome'])}"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Security-Policy"] = "sandbox"
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


# ------------------------------------------------------------------ gravação (fase 3)

def _gravar(fn, so_admin: bool = False):
    """Rota que grava. Não usa o csrf_token dos formulários, que vence em 1 hora com a tela aberta: exige, como no
    sistema de comissões, um cabeçalho próprio, que outro site não consegue mandar (e o cookie é SameSite=Lax)."""
    @wraps(fn)
    def rota(**args):
        if request.headers.get("X-Requested-With") != "comissoes":
            return _responder({"erro": "Requisição recusada."}, 403)
        u = com_api.pessoa(current_user)
        if u is None:
            return _responder({"erro": "Seu login não tem acesso ao sistema de comissões."}, 403)
        if so_admin and u["perfil"] != "admin":
            return _responder({"erro": "Só administradores podem fazer isso."}, 403)
        try:
            com_escrita.travar()
            if not com_escrita.pode_gravar(current_user):
                raise com_escrita.Erro(409, SO_CONSULTA)
            saida, soltos = fn(u, **args), []
            if isinstance(saida, tuple):
                saida, soltos = saida
            db.session.commit()
        except com_escrita.Erro as exc:
            db.session.rollback()
            return _responder({"erro": exc.mensagem}, exc.status)
        except IntegrityError:
            db.session.rollback()
            return _responder({"erro": "Outra pessoa alterou isso agora. Atualize a página e tente de novo."}, 409)
        for chave in soltos:  # só depois de valer; se falhar, sobra um arquivo sem dono no bucket e nada se perde
            try:
                cof_arquivos.delete(chave, origem="com")
            except (cof_arquivos.R2Error, OSError) as exc:
                current_app.logger.warning("Arquivo de comissões não apagado: %s", exc)
        return _responder(saida)

    return csrf.exempt(rota)


def _registrar(metodo: str, caminho: str, so_admin: bool, fn) -> None:
    @wraps(fn)
    def com_corpo(u, **args):
        corpo = request.get_json(silent=True) if request.data else {}
        if not isinstance(corpo, dict):
            raise com_escrita.Erro(400, "Requisição inválida.")
        return fn(u, corpo, **args)

    bp.add_url_rule(f"/comissoes/api{caminho}", endpoint=f"com_grava_{fn.__name__}",
                    view_func=_gravar(com_corpo, so_admin), methods=[metodo])


for _rota in com_escrita.ROTAS:
    _registrar(*_rota)


@bp.route("/comissoes/api/arquivos", methods=["POST"])
@_gravar
def com_grava_arquivo(u):
    return com_escrita.receber_arquivo(u, request.files.get("arquivo"))

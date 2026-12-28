"""Gravações da API de comissões (fase 3), com as mesmas regras e mensagens do sistema de origem (api/src/index.ts).

Situação (AppSetting v2.comissoes):
- consulta (vazio): o sistema atual continua valendo e nada grava aqui;
- teste: só o admin master grava, para experimentar. A próxima cópia (com_copia.copiar) desfaz tudo e volta à consulta.
  Nunca mexe nos arquivos que o sistema atual usa: o que sobe vai para a pasta teste/ do bucket e só ela é apagada;
- ligado: valendo. A cópia passa a ser recusada, porque apagaria o que foi criado aqui. Quem liga é a virada (fase 5).

Cada rota roda numa transação só, uma por vez (trava no Postgres), então nada fica pela metade. O D1 confere as ligações
entre tabelas no banco; aqui, onde as tabelas são um espelho, quem confere é o código.

Diferenças de propósito em relação à origem: o time entra com o login do BestPipe (senha aqui é só a do franqueado), e a data de "hoje" é a de Brasília (lá é a de Londres).
"""

import json
import math
import re
import secrets
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func, select, text
from werkzeug.security import generate_password_hash

from ..models import AppSetting, db, find_user_by_email, request_cache
from . import cof_arquivos, com_api
from .com_api import _linhas, _nocase
from .com_tabelas import SENHAS, SESSOES, TABELAS

CHAVE = "v2.comissoes"
CONSULTA, TESTE, LIGADO = "", "teste", "ligado"
MAX_ARQUIVO = 10 * 1024 * 1024
MAX_ARTE = 50 * 1024 * 1024  # a arte de produtos e fornecedores costuma ser pesada; sobe direto no R2
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TIPOS_ARQUIVO = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp",
                 "application/xml": "xml", "text/xml": "xml", XLSX: "xlsx", "text/csv": "csv"}
TIPOS_FOTO = ("image/png", "image/jpeg", "image/webp")
TIPOS_ARTE = ("application/pdf", *TIPOS_FOTO)
MAX_LINHAS_SPLITC = 6000
JANELAS_SPLITC, MAX_POR_JANELA = (1, 2, 3, 4), 4  # janelas de pagamento do mês: dias 15, 20, 25 e 29
ETAPAS_NOTA = {"faturamento": ("", "solicitado_cliente", "enviado_cliente", "pag_solicitado", "pag_realizado"),
               "royalty": ("", "solicitada_fin", "enviada_fin", "enviada_franq")}
AUSENTE = object()  # campo que não veio (em JavaScript, undefined: não é o mesmo que null)

ROTAS = []  # (método, caminho, só administrador, função); com_views.py registra cada uma


class Erro(Exception):
    def __init__(self, status: int, mensagem: str):
        super().__init__(mensagem)
        self.status, self.mensagem = status, mensagem


def rota(metodo: str, caminho: str, admin: bool = False):
    def decorar(fn):
        ROTAS.append((metodo, caminho, admin, fn))
        return fn
    return decorar


# ------------------------------------------------------------------ situação

def situacao() -> str:
    return AppSetting.get(CHAVE) or CONSULTA


def pode_gravar(user) -> bool:
    agora = situacao()
    return agora == LIGADO or (agora == TESTE and user.is_master)


def travar() -> None:
    """Uma gravação de cada vez, e nunca junto com a cópia: vale até o fim da transação."""
    if db.engine.dialect.name == "postgresql":
        db.session.execute(text("SELECT pg_advisory_xact_lock(820036)"))
    db.session.execute(select(AppSetting).where(AppSetting.key == CHAVE)
                       .execution_options(populate_existing=True)).scalar_one_or_none()
    request_cache("settings").pop(CHAVE, None)  # esquece o que a requisição leu antes da trava


# ------------------------------------------------------------------ validação das entradas

def _texto(v, maximo=200, obrigatorio=False) -> str:
    if v is None or v is AUSENTE:
        s = ""
    elif isinstance(v, bool):
        s = "true" if v else "false"
    else:
        s = str(v).strip()
    if obrigatorio and not s:
        raise Erro(400, "Preencha todos os campos obrigatórios.")
    if len(s) > maximo:
        raise Erro(400, "Texto muito longo.")
    if "\x00" in s:  # o Postgres não guarda
        raise Erro(400, "Requisição inválida.")
    return s


def _numero(v, minimo=-math.inf, maximo=math.inf) -> float:
    if v is None:
        n = 0.0
    elif isinstance(v, (bool, int, float)):
        n = float(v)
    elif isinstance(v, str) and re.fullmatch(r"\s*([+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?)?\s*", v, re.ASCII):
        n = float(v.strip() or 0)
    else:
        n = math.nan
    if not math.isfinite(n) or n < minimo or n > maximo:
        raise Erro(400, "Número inválido.")
    return n


def _arredonda(v: float) -> int:
    return math.floor(v + 0.5)  # como o Math.round (o round do Python leva 0,5 para o par)


def _cent(v: float) -> int:
    return _arredonda(v * 100)


def _vazio(v) -> bool:
    return v is None or v is AUSENTE or v == ""


def _cent_opc(v, minimo=0.0, maximo=1e12) -> int | None:
    return None if _vazio(v) else _cent(_numero(v, minimo, maximo))


def _mes(v) -> str:
    s = _texto(v, 7, True)
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", s):
        raise Erro(400, "Mês inválido.")
    return s


def _data(v) -> str:
    s = _texto(v, 10, True)
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
            raise ValueError
        date.fromisoformat(s)
    except ValueError:
        raise Erro(400, "Data inválida.") from None
    return s


def _link(v) -> str:
    s = _texto(v, 500)
    if s and not re.match(r"https?://", s, re.I):
        raise Erro(400, "O link precisa começar com http:// ou https://")
    return s


def _email(v) -> str:
    s = _texto(v, 200, True).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", s):
        raise Erro(400, "E-mail inválido.")
    return s


def _telefone(v) -> str:
    bruto = _texto(v)
    d = re.sub(r"[^0-9]", "", bruto)
    if re.search(r"[^0-9\s()+-]", bruto):
        raise Erro(400, "O telefone só pode ter números.")
    if d and len(d) not in (10, 11):
        raise Erro(400, "O telefone precisa ter DDD e número: 10 ou 11 números.")
    return f"({d[:2]}) {d[2:-4]}-{d[-4:]}" if d else ""


def _cnpj(v, obrigatorio=False) -> str:
    d = re.sub(r"[^0-9]", "", _texto(v))
    if not d:
        if obrigatorio:
            raise Erro(400, "Informe o CNPJ.")
        return ""
    if len(d) != 14:
        raise Erro(400, "O CNPJ precisa ter 14 números.")
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def _lista(v) -> list:
    return v if isinstance(v, list) else []


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


# ------------------------------------------------------------------ banco

def _agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _hoje() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=3)).date().isoformat()


def _id() -> str:
    return str(uuid.uuid4())


def _onde(nome: str, filtros: dict):
    t = TABELAS[nome]
    return [t.c[k] == v for k, v in filtros.items()]


def _um(nome: str, /, **filtros) -> dict | None:
    linha = db.session.execute(select(TABELAS[nome]).where(*_onde(nome, filtros)).limit(1)).mappings().first()
    return dict(linha) if linha else None


def _achar(nome: str, id_, status: int, mensagem: str) -> dict:
    linha = _um(nome, id=id_)
    if linha is None:
        raise Erro(status, mensagem)
    return linha


def _inserir(nome: str, *linhas: dict) -> None:
    """Coluna obrigatória que não veio fica vazia ou zero, como o padrão de lá (o que foge disso vai no insert)."""
    t = TABELAS[nome]
    padrao = {c.name: "" if isinstance(c.type, db.Text) else 0 for c in t.columns if not c.nullable}
    nulas = {c.name: None for c in t.columns if c.nullable}
    if linhas:
        db.session.execute(t.insert(), [{**nulas, **padrao, **linha} for linha in linhas])


def _mudar(nome: str, filtros: dict, /, **valores) -> int:
    return db.session.execute(TABELAS[nome].update().where(*_onde(nome, filtros)).values(**valores)).rowcount


def _apagar(nome: str, /, **filtros) -> int:
    return db.session.execute(TABELAS[nome].delete().where(*_onde(nome, filtros))).rowcount


def _repetido(nome: str, coluna: str, valor: str, fora: str | None = None) -> bool:
    """COLLATE NOCASE: nome ou e-mail que já existe em outra linha, sem diferenciar maiúsculas de A a Z."""
    t = TABELAS[nome]
    return any(_nocase(v) == _nocase(valor) for i, v in db.session.execute(select(t.c.id, t.c[coluna])) if i != fora)


def _json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def _arquivo_ou_nada(v, mensagem="Arquivo não encontrado.") -> str | None:
    aid = _texto(v, 40) or None
    if aid:
        _achar("arquivos", aid, 400, mensagem)
    return aid


def _foto(u: dict, v) -> str | None:
    """A imagem precisa ter sido enviada pela própria pessoa. Vazio: tirar a foto."""
    if not v:
        return None
    a = _um("arquivos", id=_texto(v, 40))
    if a is None or a["criado_por"] != u["id"] or a["tipo"] not in TIPOS_FOTO:
        raise Erro(400, "Envie uma imagem PNG, JPG ou WEBP.")
    return a["id"]


OK = {"ok": True}


# ------------------------------------------------------------------ configurações e categorias

@rota("PUT", "/config", admin=True)
def config(u, b):
    f = b.get("franqueadora")
    if f is not None:
        f = _dict(f)
        valor = _json({"nome": _texto(f.get("nome"), 120, True), "cnpj": _cnpj(f.get("cnpj"), True)})
        if not _mudar("config", {"chave": "franqueadora"}, valor=valor):
            _inserir("config", {"chave": "franqueadora", "valor": valor})
    return OK


@rota("PUT", "/arte", admin=True)
def arte(u, b):
    """Arte de produtos e fornecedores (o botão de baixar na Regra de comissões): um arquivo só, trocado em
    Configurações → Arte. Sem arquivoId: tira. O arquivo anterior sai do bucket."""
    id_, antes = _texto(b.get("arquivoId"), 40) or None, com_api.arte_id()
    if id_ == antes:
        return OK
    if id_:
        a = _um("arquivos", id=id_)
        if a is None or a["criado_por"] != u["id"] or a["tipo"] not in TIPOS_ARTE:
            raise Erro(400, "Envie PDF ou imagem (PNG, JPG ou WEBP).")
    _apagar("config", chave="arte")
    if id_:
        _inserir("config", {"chave": "arte", "valor": _json({"arquivoId": id_, "em": _agora()})})
    return OK, _soltar_planilhas([antes]) if antes else []


@rota("POST", "/arte/envio", admin=True)
def arte_iniciar(u, b):
    return arquivo_iniciar(u, b, TIPOS_ARTE, MAX_ARTE)


@rota("PUT", "/produtos", admin=True)
def impostos(u, b):
    if not isinstance(b.get("produtos"), list):
        raise Erro(400, "Requisição inválida.")
    for p in map(_dict, b["produtos"]):
        _mudar("produtos", {"id": _texto(p.get("id"), 40, True)},
               imposto=_numero(p.get("imposto", AUSENTE), 0, 99.99))
    return OK


def _dados_produto(b: dict, id_: str | None = None) -> dict:
    sem_nota = b.get("semNota") is True
    imposto = b.get("imposto")
    p = {"nome": _texto(b.get("nome"), 80, True), "imposto": _numero(21 if imposto is None else imposto, 0, 99.99),
         "sem_nota": int(sem_nota), "cnpj_id": None if sem_nota else _texto(b.get("cnpjId"), 40) or None}
    _confere_cnpj(p["cnpj_id"])
    if _repetido("produtos", "nome", p["nome"], id_):
        raise Erro(409, "Já existe uma categoria com esse nome.")
    return p


@rota("POST", "/produtos", admin=True)
def produto_novo(u, b):
    t = TABELAS["produtos"]
    n, ordem = db.session.execute(select(func.count(), func.coalesce(func.max(t.c.ordem), 0)).select_from(t)).one()
    p = {"id": _id(), **_dados_produto(b), "cor": f"var(--s{n % 8 + 1})", "ordem": ordem + 1, "pct": 65}
    _inserir("produtos", p)
    return {"id": p["id"]}


@rota("PUT", "/produtos/<id_>", admin=True)
def produto_editar(u, b, id_):
    _achar("produtos", id_, 404, "Categoria não encontrada.")
    _mudar("produtos", {"id": id_}, **_dados_produto(b, id_))
    return OK


@rota("DELETE", "/produtos/<id_>", admin=True)
def produto_excluir(u, b, id_):
    if _um("vendas", produto_id=id_):
        raise Erro(409, "Esta categoria já tem vendas e não pode ser removida.")
    _apagar("produto_fornecedor", produto_id=id_)
    _apagar("produtos", id=id_)
    return OK


# ------------------------------------------------------------------ fornecedores

def _dados_fornecedor(b: dict, id_: str | None = None) -> tuple[dict, list[str]]:
    produtos = list(dict.fromkeys(_texto(x, 40, True) for x in _lista(b.get("produtos"))))
    for p in produtos:
        _achar("produtos", p, 400, "Categoria não encontrada.")
    f = {"nome": _texto(b.get("nome"), 120, True), "ativo": int(b.get("ativo") is not False)}
    if _repetido("fornecedores", "nome", f["nome"], id_):
        raise Erro(409, "Já existe um fornecedor com esse nome.")
    return f, produtos


def _ligar_produtos(id_: str, produtos: list[str]) -> None:
    """Mantém as ligações que continuam (com o "habilitado" de cada uma); tira as que saíram e acrescenta as novas."""
    t = TABELAS["produto_fornecedor"]
    atuais = set(db.session.execute(select(t.c.produto_id).where(t.c.fornecedor_id == id_)).scalars())
    for p in atuais - set(produtos):
        _apagar("produto_fornecedor", fornecedor_id=id_, produto_id=p)
    _inserir("produto_fornecedor", *({"produto_id": p, "fornecedor_id": id_, "habilitado": 1}
                                     for p in produtos if p not in atuais))


@rota("POST", "/fornecedores", admin=True)
def fornecedor_novo(u, b):
    f, produtos = _dados_fornecedor(b)
    id_ = _id()
    _inserir("fornecedores", {"id": id_, **f, "criado_em": _agora()})
    _ligar_produtos(id_, produtos)
    return {"id": id_}


@rota("PUT", "/fornecedores/<id_>", admin=True)
def fornecedor_editar(u, b, id_):
    f, produtos = _dados_fornecedor(b, id_)
    antes = _achar("fornecedores", id_, 404, "Fornecedor não encontrado.")
    _mudar("fornecedores", {"id": id_}, **f)
    # a venda guarda o nome do fornecedor: ao renomear, as vendas acompanham
    _mudar("vendas", {"fornecedor": antes["nome"]}, fornecedor=f["nome"])
    _ligar_produtos(id_, produtos)
    return OK


@rota("PATCH", "/fornecedores/<id_>/habilitado", admin=True)
def fornecedor_habilitado(u, b, id_):
    if not _mudar("produto_fornecedor", {"fornecedor_id": id_, "produto_id": _texto(b.get("produtoId"), 40, True)},
                  habilitado=int(b.get("habilitado") is not False)):
        raise Erro(404, "Fornecedor não ligado a essa categoria.")
    return OK


@rota("PUT", "/fornecedores/<id_>/logo", admin=True)
def fornecedor_logo(u, b, id_):
    logo = _foto(u, b.get("arquivoId"))
    # sem arquivo, sai também o logo padrão que veio com o sistema
    if not _mudar("fornecedores", {"id": id_}, logo_id=logo, **({} if logo else {"logo_padrao": ""})):
        raise Erro(404, "Fornecedor não encontrado.")
    return OK


@rota("DELETE", "/fornecedores/<id_>", admin=True)
def fornecedor_excluir(u, b, id_):
    _apagar("produto_fornecedor", fornecedor_id=id_)
    _apagar("fornecedores", id=id_)
    return OK


# ------------------------------------------------------------------ CNPJs da Be.Smart

def _confere_cnpj(cnpj_id: str | None) -> None:
    if cnpj_id:
        _achar("cnpjs", cnpj_id, 400, "Escolha um CNPJ da lista para a nota fiscal.")


def _dados_cnpj(b: dict) -> dict:
    return {"empresa": _texto(b.get("empresa"), 120, True), "nome": _texto(b.get("nome"), 160, True),
            "fantasia": _texto(b.get("fantasia"), 120), "cnpj": _cnpj(b.get("cnpj"), True)}


@rota("POST", "/cnpjs", admin=True)
def cnpj_novo(u, b):
    id_ = _id()
    _inserir("cnpjs", {"id": id_, **_dados_cnpj(b)})
    return {"id": id_}


@rota("PUT", "/cnpjs/<id_>", admin=True)
def cnpj_editar(u, b, id_):
    if not _mudar("cnpjs", {"id": id_}, **_dados_cnpj(b)):
        raise Erro(404, "CNPJ não encontrado.")
    return OK


@rota("DELETE", "/cnpjs/<id_>", admin=True)
def cnpj_excluir(u, b, id_):
    # as vendas e as categorias que apontavam para este CNPJ ficam sem CNPJ da nota
    _mudar("vendas", {"cnpj_id": id_}, cnpj_id=None)
    _mudar("produtos", {"cnpj_id": id_}, cnpj_id=None)
    _apagar("cnpjs", id=id_)
    return OK


# ------------------------------------------------------------------ acessos

def definir_senha(usuario_id: str, senha) -> None:
    """Senha do franqueado (o time usa o login do BestPipe). Troca derruba as sessões abertas."""
    senha = senha if isinstance(senha, str) else ""
    if len(senha) < 8:
        raise Erro(400, "A senha precisa ter pelo menos 8 caracteres.")
    if len(senha) > 200:
        raise Erro(400, "Senha muito longa.")
    tirar_acesso(usuario_id)
    db.session.execute(SENHAS.insert().values(usuario_id=usuario_id, senha_hash=generate_password_hash(senha),
                                              falhas=0, bloqueado_ate=0))


def tirar_acesso(usuario_id: str, senha: bool = True) -> None:
    db.session.execute(SESSOES.delete().where(SESSOES.c.usuario_id == usuario_id))
    if senha:
        db.session.execute(SENHAS.delete().where(SENHAS.c.usuario_id == usuario_id))


def _unidade(v) -> str:
    fid = _texto(v, 40)
    if not fid:
        raise Erro(400, "Escolha a unidade do franqueado.")
    return _achar("franquias", fid, 400, "Unidade não encontrada.")["id"]


def _login(email: str, id_: str | None = None) -> int:
    """Administrador e operador entram com o login do BestPipe de mesmo e-mail."""
    user = find_user_by_email(email)
    if user is None:
        raise Erro(400, "Essa pessoa ainda não tem login no BestPipe com esse e-mail. Crie o login primeiro.")
    return user.id


@rota("POST", "/usuarios", admin=True)
def usuario_novo(u, b):
    perfil = b.get("perfil") if b.get("perfil") in ("admin", "operador", "franqueado") else "operador"
    franqueado = perfil == "franqueado"
    nome, email = _texto(b.get("nome"), 120, True), _email(b.get("email"))
    if _repetido("usuarios", "email", email):
        raise Erro(409, "Já existe um acesso com esse e-mail.")
    id_ = _id()
    _inserir("usuarios", {"id": id_, "nome": nome, "email": email, "perfil": perfil, "ativo": 1,
                          "franquia_id": _unidade(b.get("franquiaId")) if franqueado else None,
                          "criado_em": _agora(), "user_id": None if franqueado else _login(email)})
    if franqueado:
        definir_senha(id_, b.get("senha"))
    return {"id": id_}


@rota("PUT", "/usuarios/<id_>", admin=True)
def usuario_editar(u, b, id_):
    antes = _achar("usuarios", id_, 404, "Acesso não encontrado.")
    novo = {}
    if b.get("nome") is not None:
        novo["nome"] = _texto(b["nome"], 120, True)
    if b.get("email") is not None:
        novo["email"] = _email(b["email"])
        if _repetido("usuarios", "email", novo["email"], id_):
            raise Erro(409, "Já existe um acesso com esse e-mail.")
    if b.get("perfil") is not None and id_ != u["id"]:
        novo["perfil"] = b["perfil"] if b["perfil"] in ("admin", "operador", "franqueado") else "operador"
        novo["franquia_id"] = _unidade(b.get("franquiaId")) if novo["perfil"] == "franqueado" else None
    if b.get("ativo") is not None:
        if id_ == u["id"]:
            raise Erro(400, "Você não pode desativar o próprio acesso.")
        novo["ativo"] = int(bool(b["ativo"]))
    depois = {**antes, **novo}
    if depois["perfil"] == "franqueado":
        novo["user_id"] = None
        if b.get("senha"):
            definir_senha(id_, b["senha"])
        elif not depois["ativo"]:
            tirar_acesso(id_, senha=False)
    elif depois["ativo"] and (novo.keys() & {"email", "perfil", "ativo"}):
        novo["user_id"] = _login(depois["email"])
    if depois["perfil"] != "franqueado":
        tirar_acesso(id_)
    if novo:
        _mudar("usuarios", {"id": id_}, **novo)
    return OK


@rota("PUT", "/usuarios/<id_>/foto", admin=True)
def usuario_foto(u, b, id_):
    foto = _foto(u, b.get("arquivoId"))
    alvo = _um("usuarios", id=id_)
    if alvo is None or alvo["perfil"] == "master":
        raise Erro(404, "Acesso não encontrado.")
    if alvo["perfil"] == "franqueado" and alvo["franquia_id"]:  # a foto do franqueado é a da unidade dele
        _mudar("franquias", {"id": alvo["franquia_id"]}, foto_id=foto)
    else:
        _mudar("usuarios", {"id": id_}, foto_id=foto)
    return OK


# ------------------------------------------------------------------ master franqueados e unidades

def _dados_master(b: dict) -> dict:
    return {"nome": _texto(b.get("nome"), 120, True), "cnpj": _cnpj(b.get("cnpj"), True),
            "email": _email(b["email"]) if b.get("email") else "",
            "royalties": _numero(b.get("royalties", AUSENTE), 0, 100), "ativo": int(b.get("ativo") is not False)}


@rota("POST", "/masters", admin=True)
def master_novo(u, b):
    id_ = _id()
    _inserir("masters", {"id": id_, **_dados_master(b), "criado_em": _agora()})
    return {"id": id_}


@rota("PUT", "/masters/<id_>", admin=True)
def master_editar(u, b, id_):
    if not _mudar("masters", {"id": id_}, **_dados_master(b)):
        raise Erro(404, "Master franqueado não encontrado.")
    return OK


def _dados_franquia(b: dict, id_: str | None = None) -> dict:
    sigla = _texto(b.get("sigla"), 12).upper()
    if sigla and not re.fullmatch("[A-Z0-9]+", sigla):
        raise Erro(400, "A sigla aceita só letras e números, sem espaço.")
    comissao = b.get("comissao")
    d = {"codigo": _texto(b.get("codigo"), 20, True), "nome": _texto(b.get("nome"), 120), "sigla": sigla,
         "responsavel": _texto(b.get("responsavel"), 120, True), "cnpj": _cnpj(b.get("cnpj")),
         "email": _texto(b.get("email")), "telefone": _telefone(b.get("telefone")),
         "ativa": int(b.get("ativa") is not False), "comissao": _numero(65 if comissao is None else comissao, 0, 100),
         "data_contrato": _data(b["dataContrato"]) if b.get("dataContrato") else None,
         "taxa_franquia": _cent_opc(b.get("taxaFranquia")),
         "investimento_inicial": _cent_opc(b.get("investimentoInicial")),
         "tem_master": int(bool(b.get("masterId"))), "master_id": _texto(b.get("masterId"), 40) or None}
    if d["master_id"]:
        _achar("masters", d["master_id"], 400, "Master franqueado não encontrado.")
    outra = _um("franquias", sigla=sigla) if sigla else None
    if outra and outra["id"] != id_:
        raise Erro(409, f"A sigla {sigla} já é da unidade {outra['codigo']}.")
    igual = _um("franquias", codigo=d["codigo"])
    if igual and igual["id"] != id_:
        raise Erro(409, "Já existe uma franquia com esse número de unidade.")
    return d


@rota("POST", "/franquias", admin=True)
def franquia_nova(u, b):
    id_ = _id()
    _inserir("franquias", {"id": id_, **_dados_franquia(b), "pct_json": "{}", "master_pct": 5,
                           "link_token": secrets.token_hex(16)})
    return {"id": id_}


@rota("PUT", "/franquias/<id_>", admin=True)
def franquia_editar(u, b, id_):
    _achar("franquias", id_, 404, "Unidade não encontrada.")
    _mudar("franquias", {"id": id_}, **_dados_franquia(b, id_))
    return OK


@rota("PUT", "/franquias/<id_>/foto", admin=True)
def franquia_foto(u, b, id_):
    if not _mudar("franquias", {"id": id_}, foto_id=_foto(u, b.get("arquivoId"))):
        raise Erro(404, "Unidade não encontrada.")
    return OK


@rota("POST", "/franquias/<id_>/novo-link", admin=True)
def franquia_link(u, b, id_):
    token = secrets.token_hex(16)
    if not _mudar("franquias", {"id": id_}, link_token=token):
        raise Erro(404, "Unidade não encontrada.")
    return {"linkToken": token}


# ------------------------------------------------------------------ vendas e parcelas

def _status_parcela(p: dict) -> dict:
    status = p.get("status")
    if status not in ("pago", "pendente", "nao_pago"):
        status = "pago" if p.get("pago") else "pendente"
    motivo = _texto(p.get("motivo"), 500) if status == "nao_pago" else ""
    if status == "nao_pago" and not motivo:
        raise Erro(400, "Informe o motivo do não pagamento.")
    pago_em = (_data(p["pagoEm"]) if p.get("pagoEm") else _hoje()) if status == "pago" else None
    return {"status": status, "motivo": motivo, "pago": int(status == "pago"), "pago_em": pago_em}


def _ler_parcelas(v) -> list[dict]:
    lista = _lista(v)
    if len(lista) > 120:
        raise Erro(400, "Parcelas demais.")
    return sorted(({
        "mes": _mes(p.get("mes")), "bruto": _cent(_numero(p.get("bruto"), 0, 1e12)),
        "liquido": _cent(_numero(p.get("liquido", AUSENTE), 0.01, 1e12)), **_status_parcela(p),
        "cnpj_id": _texto(p["cnpjId"], 40) if p.get("cnpjId") else None, "na_nota": int(bool(p.get("naNota"))),
        "tipo": "recorrencia" if p.get("tipo") == "recorrencia" else "fechamento",
        "comentario": _texto(p.get("comentario"), 500), "recebida": _cent_opc(p.get("recebida")),
    } for p in map(_dict, lista)), key=lambda p: p["mes"])


def _ler_recorrencia(v, parcelas: list[dict]) -> dict:
    """Recorrência por %: valor-base mensal × % = bruto mensal (só vale se a venda tiver parcela de recorrência)."""
    r = _dict(v)
    if not any(p["tipo"] == "recorrencia" for p in parcelas) or _vazio(r.get("pct")) or _vazio(r.get("base")):
        return {"rec_pct": None, "rec_base": None}
    return {"rec_pct": _numero(r["pct"], 0.01, 100), "rec_base": _cent(_numero(r["base"], 0.01, 1e12))}


def _gravar_parcelas(venda_id: str, parcelas: list[dict]) -> None:
    """Troca a lista inteira, na ordem recebida."""
    _apagar("parcelas", venda_id=venda_id)
    _inserir("parcelas", *({**p, "venda_id": venda_id, "ordem": i} for i, p in enumerate(parcelas)))


def _fornecedor(b: dict, produto_id: str, atual: dict | None = None) -> str:
    """O fornecedor precisa ser um dos ligados à categoria (ativo). Categoria sem fornecedor: fica em branco. Ao editar,
    o que já estava na venda continua valendo. "Outros": vale o nome digitado."""
    nome = _texto(b.get("fornecedor"), 120)
    if b.get("fornecedorOutro"):
        if not nome:
            raise Erro(400, "Escreva o nome do fornecedor.")
        return nome
    if atual and atual["produto_id"] == produto_id and nome and atual["fornecedor"] == nome:
        return nome
    f, pf = TABELAS["fornecedores"], TABELAS["produto_fornecedor"]
    lista = db.session.execute(select(f.c.nome).join(pf, pf.c.fornecedor_id == f.c.id)
                               .where(pf.c.produto_id == produto_id, f.c.ativo == 1)).scalars().all()
    if not lista:
        return ""
    achado = next((n for n in lista if n.lower() == nome.lower()), None)
    if achado is None:
        raise Erro(400, "Escolha um fornecedor da lista deste produto." if nome else "Escolha o fornecedor.")
    return achado


def _ler_venda(b: dict, atual: dict | None = None) -> tuple[dict, list[dict], dict]:
    franquia = _achar("franquias", _texto(b.get("franquiaId"), 40, True), 400, "Unidade não encontrada.")
    produto = _achar("produtos", _texto(b.get("produtoId"), 40, True), 400, "Categoria não encontrada.")
    apolice = _texto(b.get("numeroApolice"), 40)
    if any(not (c.isalpha() or c in "0123456789 .-/") for c in apolice):
        raise Erro(400, "O número da apólice aceita letras, números, ponto, hífen e barra.")
    parcelas = _ler_parcelas(b.get("parcelas"))
    v = {"franquia_id": franquia["id"], "produto_id": produto["id"], "valor": _cent(_numero(b.get("valor"), 0, 1e12)),
         "data": _data(b.get("data")), "cliente": _texto(b.get("cliente"), 160, True),
         # câmbio não tem card no Bitrix: o link é ignorado; nas outras categorias é obrigatório
         "bitrix": "" if produto["id"] == "cambio" else _link(_texto(b.get("bitrix"), 500, True)),
         "observacoes": _texto(b.get("observacoes"), 2000), "numero_apolice": apolice,
         "regra_id": _arquivo_ou_nada(b.get("regraId")), "apolice_id": _arquivo_ou_nada(b.get("apoliceId")),
         "produto_parceiro": _texto(b.get("produtoParceiro"), 160), "cnpj_id": _texto(b.get("cnpjId"), 40) or None,
         "fornecedor": _fornecedor(b, produto["id"], atual), **_ler_recorrencia(b.get("recorrencia"), parcelas)}
    _confere_cnpj(v["cnpj_id"])
    return v, parcelas, franquia


@rota("POST", "/vendas")
def venda_nova(u, b):
    v, parcelas, franquia = _ler_venda(b)
    id_ = _id()
    # a comissão vem da unidade e fica gravada na venda
    _inserir("vendas", {"id": id_, **v, "pct": franquia["comissao"], "criado_em": _hoje(), "criado_por": u["nome"],
                        "origem": "sistema"})
    _gravar_parcelas(id_, parcelas)
    return {"id": id_}


@rota("PUT", "/vendas/<id_>")
def venda_editar(u, b, id_):
    v, parcelas, _franquia = _ler_venda(b, _achar("vendas", id_, 404, "Venda não encontrada."))
    _mudar("vendas", {"id": id_}, **v, nova=0)
    _gravar_parcelas(id_, parcelas)
    return OK


@rota("DELETE", "/vendas/<id_>")
def venda_excluir(u, b, id_):
    _apagar("parcelas", venda_id=id_)
    _apagar("vendas", id=id_)
    return OK


@rota("PATCH", "/vendas/<id_>/apolice")
def venda_apolice(u, b, id_):
    if not _mudar("vendas", {"id": id_}, apolice_id=_arquivo_ou_nada(b.get("apoliceId"))):
        raise Erro(404, "Venda não encontrada.")
    return OK


@rota("PATCH", "/vendas/<id_>/regra")
def venda_regra(u, b, id_):
    if not _mudar("vendas", {"id": id_}, regra_id=_arquivo_ou_nada(b.get("regraId"))):
        raise Erro(404, "Venda não encontrada.")
    return OK


@rota("PUT", "/vendas/<id_>/parcelas")
def venda_parcelas(u, b, id_):
    parcelas = _ler_parcelas(b.get("parcelas"))
    if not _mudar("vendas", {"id": id_}, nova=0, **_ler_recorrencia(b.get("recorrencia"), parcelas)):
        raise Erro(404, "Venda não encontrada.")
    _gravar_parcelas(id_, parcelas)
    return OK


@rota("POST", "/vendas/<id_>/parcela")
def venda_parcela(u, b, id_):
    """Uma parcela de fechamento a mais (Comparativo SplitC → Criar parcela): o líquido sai do imposto da categoria."""
    mes, bruto = _mes(b.get("mes")), _cent(_numero(b.get("bruto", AUSENTE), 0.01, 1e12))
    venda = _achar("vendas", id_, 404, "Venda não encontrada.")
    produto = _um("produtos", id=venda["produto_id"])
    imposto = produto["imposto"] if produto else 21
    t = TABELAS["parcelas"]
    atuais = [dict(p) for p in db.session.execute(select(t).where(t.c.venda_id == id_).order_by(t.c.ordem)).mappings()]
    if len(atuais) >= 120:
        raise Erro(400, "Parcelas demais.")
    atuais.append({"mes": mes, "bruto": bruto, "liquido": _arredonda(bruto * (100 - imposto) / 100),
                   "tipo": "fechamento", "status": "pendente", "comentario": _texto(b.get("comentario"), 500)})
    _gravar_parcelas(id_, sorted(atuais, key=lambda p: p["mes"]))
    return OK


@rota("PATCH", "/parcelas/<venda_id>/<int:ordem>")
def parcela_editar(u, b, venda_id, ordem):
    """Altera só o que vier: status de pagamento, "naNota" (aparece no PDF da nota) e/ou a comissão recebida."""
    novo = {}
    if "status" in b or "pago" in b:
        novo.update(_status_parcela({k: b.get(k) for k in ("status", "pago", "motivo")}))
    if "naNota" in b:
        novo["na_nota"] = int(bool(b["naNota"]))
    if "recebida" in b:
        novo["recebida"] = _cent_opc(b["recebida"])
    if not novo:
        raise Erro(400, "Nada para alterar.")
    if not _mudar("parcelas", {"venda_id": venda_id, "ordem": ordem}, **novo):
        raise Erro(404, "Parcela não encontrada.")
    return OK


# ------------------------------------------------------------------ documento de análise

def _dados_analise(b: dict) -> dict:
    franquia = _achar("franquias", _texto(b.get("franquiaId"), 40, True), 400, "Unidade não encontrada.")
    lista = _lista(b.get("itens"))
    if not lista:
        raise Erro(400, "Escolha ao menos uma venda para a análise.")
    if len(lista) > 50:
        raise Erro(400, "A análise aceita até 50 vendas.")
    itens = [{"vendaId": _texto(i.get("vendaId"), 40, True), "comentario": _texto(i.get("comentario"), 2000)}
             for i in map(_dict, lista)]
    if any(not i["comentario"] for i in itens):
        raise Erro(400, "Escreva o comentário de cada venda.")
    if len({i["vendaId"] for i in itens}) != len(itens):
        raise Erro(400, "A mesma venda foi escolhida mais de uma vez.")
    if any(not _um("vendas", id=i["vendaId"], franquia_id=franquia["id"]) for i in itens):
        raise Erro(400, "Venda não encontrada nesta unidade.")
    return {"franquia_id": franquia["id"], "mes": _mes(b.get("mes")), "itens": _json(itens)}


@rota("POST", "/analises")
def analise_nova(u, b):
    id_ = _id()
    _inserir("analises", {"id": id_, **_dados_analise(b), "criado_em": _agora(), "criado_por": u["nome"]})
    return {"id": id_}


@rota("PUT", "/analises/<id_>")
def analise_editar(u, b, id_):
    if not _mudar("analises", {"id": id_}, **_dados_analise(b), atualizado_em=_agora(), atualizado_por=u["nome"]):
        raise Erro(404, "Análise não encontrada.")
    return OK


@rota("DELETE", "/analises/<id_>")
def analise_excluir(u, b, id_):
    if not _apagar("analises", id=id_):
        raise Erro(404, "Análise não encontrada.")
    return OK


# ------------------------------------------------------------------ Comparativo SplitC

def _chave_linha(linha: dict) -> tuple:
    """Identidade de uma linha da planilha, para comparar um envio novo com o que o mês já tem. A tela usa a mesma."""
    cliente = "".join(c for c in unicodedata.normalize("NFD", str(linha.get("cliente") or ""))
                      if not "\u0300" <= c <= "\u036f")
    return (re.sub("[^A-Z0-9]", "", str(linha.get("contrato") or "").upper()).lstrip("0"),
            str(linha.get("parcela") or "").strip(), linha.get("competencia") or "", linha.get("bruto"),
            str(linha.get("sigla") or "").upper(), re.sub(r"\s+", " ", cliente.lower()).strip())


def _linha_splitc(v) -> dict:
    v = _dict(v)
    return {"sigla": _texto(v.get("sigla"), 20), "competencia": _mes(v["competencia"]) if v.get("competencia") else "",
            "cliente": _texto(v.get("cliente")), "contrato": _texto(v.get("contrato"), 60),
            "fornecedor": _texto(v.get("fornecedor"), 120), "parcela": _texto(v.get("parcela"), 20),
            "produto": _texto(v.get("produto"), 120), "bruto": _cent_opc(v.get("bruto"), -1e12)}


def _apagar_mes(mes_id: str) -> list[str]:
    """Tira o mês com as planilhas e as classificações; devolve os arquivos que ele usava."""
    t = TABELAS["splitc_planilhas"]
    arquivos = set(db.session.execute(select(t.c.arquivo_id).where(t.c.mes_id == mes_id)).scalars())
    arquivos.add((_um("splitc_meses", id=mes_id) or {}).get("arquivo_id"))
    _apagar("splitc_marcas", mes_id=mes_id)
    _apagar("splitc_planilhas", mes_id=mes_id)
    _apagar("splitc_meses", id=mes_id)
    return sorted(a for a in arquivos if a)


def _soltar_planilhas(ids: list[str]) -> list[str]:
    """Tira da tabela os arquivos que nenhum registro usa mais; devolve os caminhos no R2, para apagar depois que a
    gravação valer. No teste, só o que subiu no teste: o resto ainda é do sistema atual."""
    chaves = []
    for id_ in ids:
        a = _um("arquivos", id=id_)
        usos = [(t, "arquivo_id") for t in ("splitc_meses", "splitc_planilhas", "comparativos")]
        usos += [("vendas", "apolice_id"), ("vendas", "regra_id"), ("notas", "anexo_id")]
        if a is None or id_ == com_api.arte_id() or any(_um(t, **{coluna: id_}) for t, coluna in usos):
            continue
        _apagar("arquivos", id=id_)
        if situacao() == LIGADO or a["chave"].startswith("teste/"):
            chaves.append(a["chave"])
    return chaves


def _janela(v, obrigatoria=False) -> int | None:
    if _vazio(v) and not obrigatoria:
        return None
    if isinstance(v, bool) or v not in JANELAS_SPLITC:
        raise Erro(400, "Escolha a janela de pagamento.")
    return int(v)


def _cabe_na_janela(mes_id: str, janela: int) -> None:
    if len(_linhas("splitc_planilhas", mes_id=mes_id, janela=janela)) >= MAX_POR_JANELA:
        raise Erro(409, f"A janela {janela} já tem {MAX_POR_JANELA} arquivos.")


def _tirar_planilhas(mes: dict, saem: set[str]) -> list[str]:
    """Tira planilhas do mês com as linhas que só elas trouxeram. As outras linhas ficam, com a classificação de cada
    uma (a chave dela é a posição na lista, por isso é refeita). Devolve os arquivos que as planilhas usavam."""
    todas = com_api.planilhas_do_mes(mes["id"])
    linhas = com_api.com_origem(json.loads(mes["linhas"] or "[]"), todas)
    ficam = [p for p in todas if p["id"] not in saem]
    nomes = {p["id"]: p["arquivo_nome"] or "planilha nova" for p in ficam}
    resto, posicao = [], {}
    for i, linha in enumerate(linhas):
        antes, linha["pls"] = linha["pls"], [p for p in linha["pls"] if p not in saem]
        if antes and not linha["pls"]:
            continue
        if antes and antes[0] != linha["pls"][0]:
            linha["entrou"] = nomes[linha["pls"][0]]
            if linha["pls"][0] == ficam[0]["id"]:
                linha.pop("entrou")
        posicao[f"p{i}"] = f"p{len(resto)}"
        resto.append(linha)
    marcas = _linhas("splitc_marcas", mes_id=mes["id"])
    _apagar("splitc_marcas", mes_id=mes["id"])
    _inserir("splitc_marcas", *({**m, "chave": posicao.get(m["chave"], m["chave"])} for m in marcas
                                if m["chave"] in posicao or m["chave"].startswith("s:")))
    for id_ in saem:
        _apagar("splitc_planilhas", id=id_)
    novo = {"linhas": _json(resto)}
    if ficam:
        novo |= {"arquivo_id": ficam[0]["arquivo_id"], "arquivo_nome": ficam[0]["arquivo_nome"]}
    _mudar("splitc_meses", {"id": mes["id"]}, **novo)
    return sorted({p["arquivo_id"] for p in todas if p["id"] in saem and p["arquivo_id"]})


@rota("POST", "/splitc")
def splitc_enviar(u, b):
    """Mês novo: cria. Mês que já tem planilha: "adicionar" soma (só entra a linha que o mês ainda não tem, marcada com
    "entrou"; classificações mantidas) e "substituir" apaga o que havia e grava a nova. Os arquivos se completam, por
    isso linha que não vem na planilha nova não é aviso (2.0.0-alfa.114). Com a janela de pagamento, "substituir" troca
    só as planilhas dela."""
    mes, agora, nome = _mes(b.get("mes")), _agora(), _texto(b.get("arquivoNome"))
    lista = _lista(b.get("linhas"))
    if not lista:
        raise Erro(400, "A planilha não tem linhas com dados.")
    if len(lista) > MAX_LINHAS_SPLITC:
        raise Erro(400, f"A planilha passa de {MAX_LINHAS_SPLITC} linhas.")
    linhas = [_linha_splitc(v) for v in lista]
    arquivo_id = _arquivo_ou_nada(b.get("arquivoId"), "Arquivo da planilha não encontrado.")
    antiga, janela = _um("splitc_meses", mes=mes), _janela(b.get("janela"))
    modo = ("substituir" if b.get("modo") == "substituir" or b.get("substituir") is True
            else "adicionar" if b.get("modo") == "adicionar" else "")
    if antiga and not modo:
        raise Erro(409, "Este mês já tem planilha. Escolha adicionar ou substituir.")
    velhos: list[str] = []
    if antiga and janela and modo == "substituir":
        da_janela = {p["id"] for p in _linhas("splitc_planilhas", mes_id=antiga["id"], janela=janela)}
        if len(da_janela) < len(_linhas("splitc_planilhas", mes_id=antiga["id"])):  # as outras janelas ficam como estão
            velhos = _tirar_planilhas(antiga, da_janela) if da_janela else []
            antiga, modo = _um("splitc_meses", mes=mes), "adicionar"
    elif antiga and janela:
        _cabe_na_janela(antiga["id"], janela)
    envio = {"id": _id(), "janela": janela, "arquivo_id": arquivo_id, "arquivo_nome": nome, "n": len(linhas), "criado_em": agora,
             "criado_por": u["nome"]}
    if antiga and modo == "adicionar":
        planilhas = com_api.planilhas_do_mes(antiga["id"])
        atuais = com_api.com_origem(json.loads(antiga["linhas"] or "[]"), planilhas)
        livres: dict[tuple, list[int]] = {}
        for i, linha in enumerate(atuais):
            livres.setdefault(_chave_linha(linha), []).append(i)
        usadas, novas = set(), []
        for linha in linhas:
            fila = livres.get(_chave_linha(linha))
            if fila:
                usadas.add(fila.pop(0))
            else:
                novas.append({**linha, "entrou": nome or "planilha nova", "pls": [envio["id"]]})
        for i in usadas:
            atuais[i]["pls"].append(envio["id"])
        if len(atuais) + len(novas) > MAX_LINHAS_SPLITC:
            raise Erro(400, f"O mês passaria de {MAX_LINHAS_SPLITC} linhas.")
        _mudar("splitc_meses", {"id": antiga["id"]}, linhas=_json(atuais + novas))
        _inserir("splitc_planilhas", {**envio, "mes_id": antiga["id"], "novas": len(novas), "saiu": 0})
        return {"id": antiga["id"], "adicionou": True, "novas": len(novas)}, _soltar_planilhas(velhos)
    velhos = _apagar_mes(antiga["id"]) if antiga else []
    id_ = _id()
    linhas = [{**linha, "pls": [envio["id"]]} for linha in linhas]
    _inserir("splitc_meses", {"id": id_, "mes": mes, "arquivo_id": arquivo_id, "arquivo_nome": nome,
                              "linhas": _json(linhas), "criado_em": agora, "criado_por": u["nome"]})
    _inserir("splitc_planilhas", {**envio, "mes_id": id_, "novas": len(linhas), "saiu": 0})
    return {"id": id_, "substituiu": bool(antiga)}, _soltar_planilhas(velhos)


@rota("DELETE", "/splitc/<id_>", admin=True)
def splitc_excluir(u, b, id_):
    _achar("splitc_meses", id_, 404, "Planilha do mês não encontrada.")
    return OK, _soltar_planilhas(_apagar_mes(id_))


def _achar_planilha(mes_id: str, id_: str) -> dict:
    planilha = _um("splitc_planilhas", id=id_, mes_id=mes_id)
    if planilha is None:
        raise Erro(404, "Planilha não encontrada.")
    return planilha


@rota("DELETE", "/splitc/<id_>/planilhas/<planilha_id>", admin=True)
def splitc_excluir_planilha(u, b, id_, planilha_id):
    """Uma planilha só. Era a única do mês: o mês sai junto, com as classificações."""
    mes = _achar("splitc_meses", id_, 404, "Planilha do mês não encontrada.")
    _achar_planilha(id_, planilha_id)
    linhas = com_api.com_origem(json.loads(mes["linhas"] or "[]"), com_api.planilhas_do_mes(id_))
    if all(linha["pls"] == [planilha_id] for linha in linhas) and len(_linhas("splitc_planilhas", mes_id=id_)) == 1:
        return {**OK, "mes": False}, _soltar_planilhas(_apagar_mes(id_))
    return {**OK, "mes": True}, _soltar_planilhas(_tirar_planilhas(mes, {planilha_id}))


@rota("PUT", "/splitc/<id_>/planilhas/<planilha_id>")
def splitc_mudar_janela(u, b, id_, planilha_id):
    """Põe a planilha em outra janela (é como as enviadas antes das janelas ganham a delas)."""
    janela = _janela(b.get("janela"), obrigatoria=True)
    if _achar_planilha(id_, planilha_id)["janela"] != janela:
        _cabe_na_janela(id_, janela)
        _mudar("splitc_planilhas", {"id": planilha_id}, janela=janela)
    return OK


@rota("PUT", "/splitc/<id_>/marcas")
def splitc_marcar(u, b, id_):
    """Classificação de uma linha: "confere", "divergente" (motivo obrigatório) ou "" (volta para "a classificar")."""
    _achar("splitc_meses", id_, 404, "Planilha do mês não encontrada.")
    chave, situ = _texto(b.get("chave"), 120, True), str(b.get("situacao") or "")
    if not re.fullmatch(r"p[0-9]{1,5}|s:[^:]{1,40}:[0-9]{1,4}", chave):
        raise Erro(400, "Linha inválida.")
    if situ not in ("confere", "divergente", ""):
        raise Erro(400, "Classificação inválida.")
    motivo = _texto(b.get("motivo"), 1000) if situ == "divergente" else ""
    if situ == "divergente" and not motivo:
        raise Erro(400, "Escreva o motivo da divergência.")
    _apagar("splitc_marcas", mes_id=id_, chave=chave)
    if situ:
        _inserir("splitc_marcas", {"mes_id": id_, "chave": chave, "situacao": situ, "motivo": motivo,
                                   "atualizado_em": _agora(), "atualizado_por": u["nome"]})
    return OK


@rota("POST", "/splitc-analises")
def splitc_analise_nova(u, b):
    """Retrato das linhas da unidade classificadas como Divergente no mês; o PDF é montado na tela."""
    mes, franquia_id = _mes(b.get("mes")), _unidade(b.get("franquiaId"))
    lista = _lista(b.get("itens"))
    if not lista:
        raise Erro(400, "Nenhuma linha classificada como Divergente.")
    if len(lista) > 500:
        raise Erro(400, "Linhas demais para uma análise.")
    itens = []
    for i in map(_dict, lista):
        comentario = _texto(i.get("comentario"), 1000)
        if i.get("vendaId"):
            itens.append({"vendaId": _texto(i["vendaId"], 40, True), "comentario": comentario})
            continue
        p = _dict(i.get("plan"))
        itens.append({"plan": {
            "cliente": _texto(p.get("cliente")), "contrato": _texto(p.get("contrato"), 60),
            "fornecedor": _texto(p.get("fornecedor"), 120), "produto": _texto(p.get("produto"), 120),
            "bruto": None if _vazio(p.get("bruto")) else _numero(p["bruto"], -1e12, 1e12)}, "comentario": comentario})
    a = {"id": _id(), "mes": mes, "franquia_id": franquia_id, "criado_em": _agora(), "criado_por": u["nome"]}
    _inserir("splitc_analises", {**a, "itens": _json(itens)})
    return {"id": a["id"], "mes": mes, "franquiaId": franquia_id, "itens": itens, "criadoEm": a["criado_em"],
            "criadoPor": u["nome"]}


@rota("DELETE", "/splitc-analises/<id_>")
def splitc_analise_excluir(u, b, id_):
    if not _apagar("splitc_analises", id=id_):
        raise Erro(404, "Análise não encontrada.")
    return OK


# ------------------------------------------------------------------ notas fiscais

def _ler_nota(b: dict) -> dict:
    tipo = b.get("tipo")
    if tipo not in ("faturamento", "royalty", "master", "taxa"):
        raise Erro(400, "Tipo de nota inválido.")
    franquia = _achar("franquias", _texto(b.get("franquiaId"), 40, True), 400, "Unidade inválida.")
    valor, comissao = _cent(_numero(b.get("valor", AUSENTE), 0, 1e12)), None
    if tipo == "faturamento" and b.get("splitc") is True:
        # vindo do Comparativo SplitC (parcelas Confere): valor e comissão já vêm calculados
        comissao = _cent(_numero(b.get("comissao", AUSENTE), 0, 1e12))
    elif tipo == "faturamento" and not _vazio(b.get("comissao")):
        # digita-se a comissão do franqueado; o valor da nota (líquido) sai da % da unidade
        comissao = _cent(_numero(b["comissao"], 0, 1e12))
        valor = _arredonda(comissao * 100 / (franquia["comissao"] or 65))
    return {"franquia_id": franquia["id"], "mes": _mes(b.get("mes")), "tipo": tipo, "valor": valor,
            "comissao": comissao, "cnpj_emit": _texto(b.get("cnpjEmit"), 20), "cnpj_tom": _texto(b.get("cnpjTom"), 20),
            "anexo_id": _arquivo_ou_nada(b.get("anexoId"))}


@rota("POST", "/notas")
def nota_nova(u, b):
    id_ = _id()
    _inserir("notas", {"id": id_, **_ler_nota(b), "criado_em": _hoje()})
    return {"id": id_}


@rota("PUT", "/notas/<id_>")
def nota_editar(u, b, id_):
    if not _mudar("notas", {"id": id_}, **_ler_nota(b)):
        raise Erro(404, "Nota não encontrada.")
    return OK


@rota("DELETE", "/notas/<id_>")
def nota_excluir(u, b, id_):
    _apagar("notas", id=id_)
    return OK


def _pagar_parcelas(nota: dict, lista: list) -> dict:
    """Marca como Pago as parcelas da nota que ainda não estão: [{vendaId, idx, mes}], com idx = a posição na venda. A
    tela sabe quais são (as linhas Confere do Comparativo SplitC, do CNPJ da nota); aqui se confere que são da unidade
    e que nada mudou desde que ela abriu. A comissão recebida que está vazia fica igual à provisionada; a digitada não
    muda. Devolve quantas passaram para Pago e quantas tiveram a comissão preenchida."""
    if len(lista) > MAX_LINHAS_SPLITC:
        raise Erro(400, "Parcelas demais.")
    t, das_vendas, pagas, preenchidas = TABELAS["parcelas"], {}, 0, 0
    vendas = {v["id"]: v["pct"] for v in _linhas("vendas", franquia_id=nota["franquia_id"])}
    for p in map(_dict, lista):
        venda_id, idx = _texto(p.get("vendaId"), 40, True), int(_numero(p.get("idx", AUSENTE), 0, 1000))
        if venda_id not in vendas:
            raise Erro(400, "Há parcela que não é da unidade da nota.")
        if venda_id not in das_vendas:
            das_vendas[venda_id] = db.session.execute(
                select(t).where(t.c.venda_id == venda_id).order_by(t.c.ordem)).mappings().all()
        parcelas = das_vendas[venda_id]
        if idx >= len(parcelas) or parcelas[idx]["mes"] != p.get("mes"):
            raise Erro(409, "As parcelas mudaram. Atualize a página e tente de novo.")
        atual, novo = parcelas[idx], {}
        if atual["status"] != "pago":
            novo, pagas = _status_parcela({"status": "pago"}), pagas + 1
        if atual["recebida"] is None:  # a mesma conta da tela (divide, no app.js), para dar o mesmo centavo
            novo["recebida"], preenchidas = _cent(atual["liquido"] / 100 * vendas[venda_id] / 100), preenchidas + 1
        if novo:
            _mudar("parcelas", {"venda_id": venda_id, "ordem": atual["ordem"]}, **novo)
    return {"pagas": pagas, "preenchidas": preenchidas}


@rota("PATCH", "/notas/<id_>/solicitacao")
def nota_solicitacao(u, b, id_):
    """Etapa da nota. Em "Pagamento realizado", as parcelas da nota (depois do aviso na tela) passam para Pago junto,
    com a comissão recebida."""
    n = _achar("notas", id_, 404, "Nota não encontrada.")
    etapa = b.get("solicitacao") if isinstance(b.get("solicitacao"), str) else ""
    if etapa not in ETAPAS_NOTA.get(n["tipo"], ("", "solicitado", "enviado")):
        raise Erro(400, "Opção inválida.")
    parcelas = _lista(b.get("parcelas"))
    if parcelas and etapa != "pag_realizado":
        raise Erro(400, "Só o pagamento realizado muda as parcelas.")
    _mudar("notas", {"id": id_}, etapa=etapa)
    return {**OK, **_pagar_parcelas(n, parcelas)}


@rota("POST", "/notas/<id_>/link-anexo")
def nota_link(u, b, id_):
    """Link público do anexo (vai no PDF de solicitação de pagamento, para o financeiro abrir sem login)."""
    n = _achar("notas", id_, 404, "Nota não encontrada.")
    if not n["anexo_id"]:
        raise Erro(400, "Esta nota ainda não tem anexo.")
    token = n["link_token"]
    if not token:
        token = secrets.token_hex(16)
        _mudar("notas", {"id": id_}, link_token=token)
    return {"token": token}


def anexo_publico(token: str) -> dict | None:
    """O arquivo do link público; None se o link não vale (ou se ainda é só consulta)."""
    if situacao() == CONSULTA or not re.fullmatch("[0-9a-f]{32}", token or ""):
        return None
    n = _um("notas", link_token=token)
    return _um("arquivos", id=n["anexo_id"]) if n and n["anexo_id"] else None


# ------------------------------------------------------------------ arquivos

def _tipo_arquivo(nome: str, tipo: str) -> str:
    """O navegador nem sempre manda o tipo certo da planilha: nela vale a extensão."""
    ext = nome.lower().rsplit(".", 1)[-1] if "." in nome else ""
    return {"xlsx": XLSX, "csv": "text/csv"}.get(ext) or (tipo or "").split(";")[0].strip().lower()


def _novo_arquivo(u: dict, nome: str, tipo: str, tamanho: int, maximo: int = MAX_ARQUIVO) -> dict:
    if tamanho <= 0:
        raise Erro(400, "O arquivo está vazio.")
    if tamanho > maximo:
        raise Erro(413, f"O arquivo passa de {maximo // 1024 // 1024} MB.")
    tipo = _tipo_arquivo(nome, tipo)
    ext = TIPOS_ARQUIVO.get(tipo)
    if not ext:
        raise Erro(415, "Envie PDF, imagem (PNG, JPG, WEBP), XML ou planilha (XLSX ou CSV).")
    limpo = "".join(c if c in "._ -" or unicodedata.category(c)[0] in "LN" else "_" for c in nome)[:120]
    id_ = _id()
    return {"id": id_, "chave": f"{'teste' if situacao() == TESTE else 'anexos'}/{id_}.{ext}",
            "nome": limpo or f"arquivo.{ext}", "tamanho": tamanho, "tipo": tipo, "criado_por": u["id"]}


def _conferir_tipo(nome, tipo, aceitos: tuple) -> None:
    if aceitos and _tipo_arquivo(nome or "", tipo or "") not in aceitos:
        raise Erro(415, "Envie PDF ou imagem (PNG, JPG ou WEBP).")


def _guardar_arquivo(a: dict) -> dict:
    _inserir("arquivos", {**a, "criado_em": _agora()})
    return {"id": a["id"], "nome": a["nome"], "tamanho": _arredonda(a["tamanho"] / 1024)}


def _r2(fn, *args):
    try:
        return fn(*args, origem="com")
    except (cof_arquivos.R2Error, OSError) as exc:
        current_app.logger.warning("Arquivo de comissões: %s", exc)
        raise Erro(502, "O arquivo não foi guardado: o armazenamento recusou. Confira se a chave do R2 tem permissão "
                        "de escrita.") from exc


def receber_arquivo(u: dict, envio, aceitos: tuple = ()) -> dict:
    """Arquivo que veio na própria requisição (até o limite da Vercel). `aceitos`: só estes tipos."""
    if envio is None:
        raise Erro(400, "Nenhum arquivo enviado.")
    _conferir_tipo(envio.filename, envio.mimetype, aceitos)
    corpo = envio.read()
    a = _novo_arquivo(u, envio.filename or "", envio.mimetype or "", len(corpo))
    _r2(cof_arquivos.save, a["chave"], corpo, a["tipo"])
    return _guardar_arquivo(a)


def _assinador() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.secret_key, salt="comissoes-arquivo")


@rota("POST", "/arquivos/envio")
def arquivo_iniciar(u, b, aceitos: tuple = (), maximo: int = MAX_ARQUIVO):
    """Arquivo grande demais para passar pela Vercel: link para o navegador subir direto no R2. O bucket precisa
    liberar (CORS) o PUT vindo do endereço da tela."""
    _conferir_tipo(_texto(b.get("nome"), 500), _texto(b.get("tipo")), aceitos)
    a = _novo_arquivo(u, _texto(b.get("nome"), 500), _texto(b.get("tipo")),
                      int(_numero(b.get("tamanho", AUSENTE), 0, 1e12)), maximo)
    if not cof_arquivos.configured("com"):
        raise Erro(502, "O acesso aos arquivos de comissões (R2) não está configurado.")
    return {"url": cof_arquivos.url(a["chave"], 600, method="PUT", origem="com"), "tipo": a["tipo"],
            "envio": _assinador().dumps(a)}


@rota("POST", "/arquivos/pronto")
def arquivo_concluir(u, b):
    try:
        a = _assinador().loads(_texto(b.get("envio"), 4000), max_age=900)
    except BadSignature:  # inclui o vencido
        raise Erro(400, "O envio venceu. Mande o arquivo de novo.") from None
    if a["criado_por"] != u["id"] or _um("arquivos", id=a["id"]):
        raise Erro(400, "Envio inválido.")
    if _r2(cof_arquivos.size, a["chave"]) != a["tamanho"]:
        raise Erro(400, "O arquivo não chegou inteiro. Mande de novo.")
    return _guardar_arquivo(a)

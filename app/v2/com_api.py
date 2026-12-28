"""Leituras da API de comissões (fase 2), iguais às do sistema de origem (api/src/index.ts), para as telas de lá
funcionarem sem mudança. O time entra por com_views.py; o franqueado, por com_publico.py, só com a própria unidade.

Os dados vêm das tabelas v2_com_ (cópia, com_copia.py). A ordenação é feita aqui e não no banco: o Postgres ordena texto
diferente do D1.
"""

import json
import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select, text

from ..models import db
from .com_tabelas import PREFIXO, TABELAS

PERFIS = ("admin", "operador")
CAT_REGRAS = {"consorcio": "consorcio", "credito": "credito", "cambio": "cambio", "saude": "saude", "vida": "vida",
              "re": "seguros", "previdencia": "previdencia"}
# mesmo fornecedor com outro nome na tabela de regras
ALIAS_FORNECEDOR = {"porto": "Porto Seguro", "porto saude": "Porto Seguro"}
NOMES_CATEGORIA = {"ramos elementares", "cambio", "consorcio", "credito", "plano de saude", "seguro de vida",
                   "previdencia", "seguros"}
PALAVRAS_GERAIS = {"banco", "seguros", "seguradora", "saude", "sa", "de", "do", "da", "e"}


def pessoa(user) -> dict | None:
    """Quem é a pessoa logada no sistema de comissões: administrador ou operador ativo lá, ligado pela cópia ao login
    do BestPipe. O admin master entra como administrador mesmo sem cadastro lá. None: sem acesso."""
    t = TABELAS["usuarios"]
    linha = db.session.execute(select(t).where(t.c.user_id == user.id, t.c.ativo == 1, t.c.perfil.in_(PERFIS))
                               .order_by(t.c.perfil)).mappings().first()
    if linha:
        return {k: linha[k] for k in ("id", "nome", "email", "perfil", "franquia_id", "foto_id")}
    if user.is_master:
        return {"id": f"bestpipe-{user.id}", "nome": user.display_name, "email": user.email or "", "perfil": "admin",
                "franquia_id": None, "foto_id": None}
    return None


def _linhas(nome: str, **filtros) -> list[dict]:
    t = TABELAS[nome]
    return [dict(r) for r in db.session.execute(select(t).where(*(t.c[k] == v for k, v in filtros.items()))).mappings()]


def _reais(centavos):
    return None if centavos is None else centavos / 100


def _json(valor, padrao="[]"):
    return json.loads(valor or padrao)


def _recentes(linhas: list[dict], *campos: str) -> list[dict]:
    """Do mais novo para o mais antigo; empate fica na ordem em que foi criado, como lá."""
    linhas = sorted(linhas, key=lambda x: (x["criado_em"], x["id"]))
    return sorted(linhas, key=lambda x: tuple(x[c] for c in campos), reverse=True)


def _nocase(nome: str) -> str:
    """COLLATE NOCASE do SQLite: só A-Z viram minúsculas."""
    return re.sub("[A-Z]", lambda m: m.group().lower(), nome)


def _inicio_operacao(contrato: str | None) -> str:
    try:
        return (date.fromisoformat(contrato or "") + timedelta(days=30)).isoformat()
    except ValueError:
        return ""


def arte_id() -> str | None:
    """O arquivo da arte de produtos e fornecedores (Configurações → Arte)."""
    linha = next(iter(_linhas("config", chave="arte")), None)
    return json.loads(linha["valor"]).get("arquivoId") if linha else None


def dados(u: dict) -> dict:
    """GET /dados: tudo o que as telas usam, de uma vez. O franqueado recebe só o que é da unidade dele."""
    admin = u["perfil"] == "admin"
    fq = u["perfil"] == "franqueado"
    da_unidade = {"franquia_id": u["franquia_id"]} if fq else {}
    franquias = _linhas("franquias", **({"id": u["franquia_id"]} if fq else {}))
    vendas = _linhas("vendas", **da_unidade)
    masters = [m for m in _linhas("masters") if not fq or m["id"] in {f["master_id"] for f in franquias}]
    arq = {a["id"]: {"id": a["id"], "nome": a["nome"], "tamanho": int(a["tamanho"] / 1024 + 0.5)}
           for a in _linhas("arquivos")}
    parcelas: dict[str, list] = {}
    for p in sorted(_linhas("parcelas"), key=lambda p: (p["venda_id"], p["ordem"])):
        parcelas.setdefault(p["venda_id"], []).append({
            "mes": p["mes"], "bruto": _reais(p["bruto"]), "liquido": _reais(p["liquido"]), "cnpjId": p["cnpj_id"],
            "pago": bool(p["pago"]), "pagoEm": p["pago_em"], "naNota": bool(p["na_nota"]),
            "status": p["status"] or ("pago" if p["pago"] else "pendente"), "motivo": p["motivo"],
            "tipo": "recorrencia" if p["tipo"] == "recorrencia" else "fechamento", "comentario": p["comentario"],
            "recebida": _reais(p["recebida"])})
    produtos = sorted(_linhas("produtos"), key=lambda p: p["ordem"])
    ordem = {p["id"]: i for i, p in enumerate(produtos)}
    ligacoes: dict[str, list] = {}
    for x in sorted(_linhas("produto_fornecedor"), key=lambda x: ordem.get(x["produto_id"], 99)):
        ligacoes.setdefault(x["fornecedor_id"], []).append(x)

    def franquia(f):
        out = {"id": f["id"], "codigo": f["codigo"], "sigla": f["sigla"], "nome": f["nome"],
               "responsavel": f["responsavel"], "cnpj": f["cnpj"], "email": f["email"], "telefone": f["telefone"],
               "ativa": bool(f["ativa"]), "comissao": f["comissao"], "dataContrato": f["data_contrato"] or "",
               "dataInicio": _inicio_operacao(f["data_contrato"]), "taxaFranquia": _reais(f["taxa_franquia"]),
               "investimentoInicial": _reais(f["investimento_inicial"]),
               "masterId": f["master_id"] if f["tem_master"] else None, "fotoId": f["foto_id"]}
        return {**out, "linkToken": f["link_token"]} if admin or fq else out

    usuarios = [x for x in _linhas("usuarios") if (x["perfil"] != "master" if admin else x["id"] == u["id"])]
    cnpjs = sorted(_linhas("cnpjs"), key=lambda x: (x["empresa"], x["nome"]))
    config = {c["chave"]: json.loads(c["valor"]) for c in _linhas("config")}
    arte = config.pop("arte", None)
    if arte and admin and arte["arquivoId"] in arq:  # só quem vê a Regra de comissões
        config["arte"] = {**arq[arte["arquivoId"]], "em": arte["em"]}
    return {
        "me": {"id": u["id"], "nome": u["nome"], "email": u["email"], "perfil": u["perfil"],
               "franquiaId": u["franquia_id"], "fotoId": u["foto_id"]},
        "config": {**config, "cnpjs": [{k: c[k] for k in ("id", "empresa", "nome", "fantasia", "cnpj")} for c in cnpjs]},
        "produtos": [{"id": p["id"], "nome": p["nome"], "cor": p["cor"], "imposto": p["imposto"],
                      "cnpjId": None if p["sem_nota"] else p["cnpj_id"] or None, "semNota": bool(p["sem_nota"])}
                     for p in produtos],
        "franquias": [franquia(f) for f in sorted(franquias, key=lambda f: f["codigo"])],
        "vendas": [{
            "id": v["id"], "franquiaId": v["franquia_id"], "produtoId": v["produto_id"], "fornecedor": v["fornecedor"],
            "valor": _reais(v["valor"]), "data": v["data"], "cliente": v["cliente"], "bitrix": v["bitrix"],
            "numeroApolice": v["numero_apolice"], "observacoes": v["observacoes"], "regra": arq.get(v["regra_id"]),
            "nova": bool(v["nova"]), "origem": v["origem"], "apolice": arq.get(v["apolice_id"]), "pct": v["pct"],
            "produtoParceiro": v["produto_parceiro"], "cnpjId": v["cnpj_id"] or None, "recPct": v["rec_pct"],
            "recBase": _reais(v["rec_base"]), "criadoEm": v["criado_em"], "criadoPor": v["criado_por"],
            "parcelas": parcelas.get(v["id"], [])} for v in _recentes(vendas, "data")],
        "notas": [{
            "id": n["id"], "franquiaId": n["franquia_id"], "mes": n["mes"], "tipo": n["tipo"],
            "valor": _reais(n["valor"]), "cnpjEmit": n["cnpj_emit"], "cnpjTom": n["cnpj_tom"],
            "anexo": arq.get(n["anexo_id"]), "criadoEm": n["criado_em"], "solicitacao": n["etapa"],
            "comissao": _reais(n["comissao"])} for n in _recentes(_linhas("notas", **da_unidade), "mes", "criado_em")],
        "usuarios": [{"id": x["id"], "nome": x["nome"], "email": x["email"], "perfil": x["perfil"],
                      "ativo": bool(x["ativo"]), "franquiaId": x["franquia_id"], "fotoId": x["foto_id"]}
                     for x in sorted(usuarios, key=lambda x: x["nome"])],
        "masters": [{**{k: x[k] for k in ("id", "nome", "cnpj", "email", "royalties")}, "ativo": bool(x["ativo"])}
                    for x in sorted(masters, key=lambda x: x["nome"])],
        "fornecedores": [{
            "id": f["id"], "nome": f["nome"], "ativo": bool(f["ativo"]), "logoId": f["logo_id"],
            "logoPadrao": f["logo_padrao"], "produtos": [x["produto_id"] for x in ligacoes.get(f["id"], [])],
            "desabilitado": [x["produto_id"] for x in ligacoes.get(f["id"], []) if not x["habilitado"]]}
            for f in sorted(_linhas("fornecedores"), key=lambda f: _nocase(f["nome"]))],
        "analises": [{
            "id": a["id"], "franquiaId": a["franquia_id"], "mes": a["mes"], "itens": _json(a["itens"]),
            "criadoEm": a["criado_em"], "criadoPor": a["criado_por"], "atualizadoEm": a["atualizado_em"],
            "atualizadoPor": a["atualizado_por"]} for a in _recentes(_linhas("analises", **da_unidade), "mes", "criado_em")],
    }


# ------------------------------------------------------------------ Comparativo SplitC

def com_origem(linhas: list[dict], planilhas: list[dict]) -> list[dict]:
    """Garante em cada linha do mês os ids das planilhas em que ela veio ("pls"): é o que diz a janela da linha. Linha
    gravada antes das janelas não tem: vale a planilha em que entrou e, se não falta na última, a última."""
    if not planilhas:  # mês de antes do registro das planilhas: as linhas não têm origem conhecida
        return [{**linha, "pls": linha.get("pls", [])} for linha in linhas]
    por_nome = {p["arquivo_nome"]: p["id"] for p in reversed(planilhas[1:])}
    for linha in linhas:
        if "pls" not in linha:
            primeira = por_nome.get(linha.get("entrou"), planilhas[0]["id"])
            ultima = planilhas[-1]["id"]
            linha["pls"] = [primeira] + ([ultima] if ultima != primeira and not linha.get("ausente") else [])
    return linhas


def planilhas_do_mes(mes_id: str) -> list[dict]:
    """Da primeira enviada para a última."""
    return sorted(_linhas("splitc_planilhas", mes_id=mes_id), key=lambda p: (p["criado_em"], p["id"]))


def splitc() -> list[dict]:
    """GET /splitc: os meses e as planilhas de cada um, sem as linhas (que são pesadas)."""
    lista = "CAST(linhas AS json)" if db.engine.dialect.name == "postgresql" else "linhas"
    meses = db.session.execute(text(
        f"SELECT id, mes, arquivo_id, arquivo_nome, criado_em, criado_por, json_array_length({lista}) AS n, "
        f"(SELECT COUNT(*) FROM {PREFIXO}splitc_marcas k WHERE k.mes_id = m.id) AS marcas "
        f"FROM {PREFIXO}splitc_meses m ORDER BY mes DESC")).mappings().all()
    planilhas: dict[str, list] = {}
    for p in sorted(_linhas("splitc_planilhas"), key=lambda p: p["criado_em"]):
        planilhas.setdefault(p["mes_id"], []).append({
            "id": p["id"], "arquivoId": p["arquivo_id"] or None, "arquivoNome": p["arquivo_nome"], "n": p["n"],
            "novas": p["novas"], "saiu": p["saiu"], "janela": p["janela"], "criadoEm": p["criado_em"], "criadoPor": p["criado_por"]})
    return [{"id": x["id"], "mes": x["mes"], "arquivoId": x["arquivo_id"] or None, "arquivoNome": x["arquivo_nome"],
             "n": x["n"], "marcas": x["marcas"], "criadoEm": x["criado_em"], "criadoPor": x["criado_por"],
             "planilhas": planilhas.get(x["id"], [])} for x in meses]


def splitc_mes(mes_id: str) -> dict | None:
    t, k = TABELAS["splitc_meses"], TABELAS["splitc_marcas"]
    x = db.session.execute(select(t).where(t.c.id == mes_id)).mappings().first()
    if x is None:
        return None
    marcas = db.session.execute(select(k).where(k.c.mes_id == mes_id)).mappings()
    return {"id": x["id"], "mes": x["mes"], "arquivoId": x["arquivo_id"] or None, "arquivoNome": x["arquivo_nome"],
            "criadoEm": x["criado_em"], "criadoPor": x["criado_por"],
            "linhas": [{**linha, "bruto": _reais(linha.get("bruto"))} 
                       for linha in com_origem(_json(x["linhas"]), planilhas_do_mes(mes_id))],
            "marcas": {m["chave"]: {"situacao": m["situacao"], "motivo": m["motivo"], "em": m["atualizado_em"],
                                    "por": m["atualizado_por"]} for m in marcas}}


def splitc_analises() -> list[dict]:
    return [{"id": x["id"], "mes": x["mes"], "franquiaId": x["franquia_id"], "itens": _json(x["itens"]),
             "criadoEm": x["criado_em"], "criadoPor": x["criado_por"]}
            for x in _recentes(_linhas("splitc_analises"), "criado_em")]


# ------------------------------------------------------------------ regras de comissão (confidencial: só administrador)

def _norm(texto) -> str:
    sem = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", str(texto)))
    return re.sub(r"\s+", " ", sem.lower()).strip()


@lru_cache(maxsize=1)
def _tabela() -> dict:
    data = json.loads((Path(__file__).parent / "com_regras.json").read_text(encoding="utf-8"))
    for regras in data["regras"].values():
        if isinstance(regras, list):
            for r in regras:
                r["fornecedor"] = ALIAS_FORNECEDOR.get(_norm(r.get("fornecedor") or ""), r.get("fornecedor"))
    return data


def regras_comissao() -> dict:
    return {**_tabela()["regras"], "guia": _tabela()["guia"]}


def _nome_de_categoria(produto) -> bool:
    return not produto or _norm(produto) in NOMES_CATEGORIA


def produtos_parceiro() -> dict:
    """Só categoria, fornecedor e nome do produto (sem percentuais), para o campo Produto da venda."""
    out, unica = {}, {}
    for cat, pid in CAT_REGRAS.items():
        regras = [r for r in _tabela()["regras"].get(cat) or [] if r.get("fornecedor")]
        unica[pid] = list(dict.fromkeys(r["fornecedor"] for r in regras if _nome_de_categoria(r.get("produto"))))
        pares = dict.fromkeys((r["fornecedor"], str(r["produto"])) for r in regras
                              if not _nome_de_categoria(r.get("produto")))
        out[pid] = [{"fornecedor": f, "produto": p} for f, p in pares]
    return {**out, "_regraUnica": unica}


def _sem_parenteses(nome) -> str:
    return re.sub(r"\([^)]*\)", " ", _norm(nome))


def _palavras(nome) -> list[str]:
    return [p for p in re.split(r"[^a-z0-9]+", _sem_parenteses(nome)) if p and p not in PALAVRAS_GERAIS]


def _base(nome) -> str:
    return re.sub(r"\s+", " ", _sem_parenteses(nome)).strip()


def regra_da_venda(venda_id: str) -> dict | None:
    """Regra de UMA venda (categoria, fornecedor e produto do parceiro), para o quadro Regra de pagamento."""
    t = TABELAS["vendas"]
    v = db.session.execute(select(t).where(t.c.id == venda_id)).mappings().first()
    if v is None:
        return None
    cat = next((c for c, pid in CAT_REGRAS.items() if pid == v["produto_id"]), "")
    guia = _tabela()["guia"]["categorias"].get(cat)
    categoria = ({k: guia[k] for k in ("nome", "base", "como", "recorrenteTexto", "quando") if k in guia}
                 if guia else None)
    todas = (_tabela()["regras"].get(cat) or []) if cat else []
    nome, a = v["fornecedor"], _palavras(v["fornecedor"])
    do_forn = [r for r in todas if _base(r.get("fornecedor") or "") == _base(nome)] if nome else []
    if not do_forn and a:
        for r in todas:
            b = _palavras(r.get("fornecedor") or "")
            if b and (b[0] == a[0] or "".join(b) == "".join(a)):
                do_forn.append(r)
    # o produto gravado é o nome da regra, às vezes com "(Fornecedor)" no fim
    pp = _norm(v["produto_parceiro"])
    do_produto = [r for r in do_forn if r.get("produto")
                  and pp in (_norm(r["produto"]), _norm(f"{r['produto']} ({r['fornecedor']})"))] if pp else []
    unica = not do_produto and bool(do_forn) and all(_nome_de_categoria(r.get("produto")) for r in do_forn)
    return {"cat": cat, "categoria": categoria, "fornecedor": do_forn[0]["fornecedor"] if do_forn else nome,
            "achouProduto": bool(do_produto) or unica, "regras": do_produto or do_forn}


def arquivo(arquivo_id: str) -> dict | None:
    t = TABELAS["arquivos"]
    linha = db.session.execute(select(t).where(t.c.id == arquivo_id)).mappings().first()
    return dict(linha) if linha else None

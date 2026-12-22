"""Cópia dos dados do sistema de comissões para as tabelas v2_com_ do BestPipe (fase 1).

O banco de lá é um Cloudflare D1, que não aceita conexão direta: é lido pela API do Cloudflare, só com SELECT e com
um token que só tem leitura (D1 Read). Senhas e sessões não são pedidas, com uma exceção: na virada vêm os
códigos (hash) das senhas dos franqueados, para ninguém precisar trocar a sua.

É um espelho, diferente da cópia da COF: além de trazer o que é novo e atualizar o que mudou, tira daqui o que foi
excluído lá. Lá as parcelas são regravadas a cada edição da venda; uma que sobrasse aqui estragaria os totais. Se havia
um teste de gravação (com_escrita.py), a cópia desfaz o que foi gravado nele e o encerra. Depois da virada ela é
recusada, porque apagaria o que foi criado aqui. Ou entra tudo ou não entra nada: se a
leitura falhar no meio, o que já estava aqui fica como estava.

No fim confere com contas feitas lá, separadas da cópia: linhas de cada tabela, e quantidade e soma em centavos das
vendas, parcelas (por unidade, mês e status) e notas (por unidade, mês e tipo). Se alguém mexer lá durante a cópia,
a conferência acusa e basta repetir. O relatório fica em v2_document (space "comissoes").
"""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import and_, select, text

from ..models import db, find_user_by_email
from .com_tabelas import CHAVES, ESQUEMA, PREFIXO, ROTULOS, SENHAS, TABELAS, colunas
from .models import V2Document

ENV_TOKEN, ENV_CONTA, ENV_BANCO = "COM_D1_TOKEN", "COM_CF_ACCOUNT_ID", "COM_D1_DATABASE_ID"
BANCO_PADRAO = "7ba7a2f3-987c-4bec-b305-df9b63fd2443"  # comissoes-best (não é segredo: está no wrangler.toml de lá)
RELATORIO = ("comissoes", "copia", "ultima")
PAGINA = 1000
VIRADA_EM, VIRADA_POR = "v2.comissoes_virada_em", "v2.comissoes_virada_por"
PAGINA_PESADA = 5  # tabelas com uma planilha inteira em cada linha
PESADAS = {"splitc_meses", "comparativos"}
# tabelas de lá que não vêm de propósito
IGNORADAS = {"sessoes", "d1_migrations"}
COLUNAS_IGNORADAS = {"usuarios": {"senha_hash", "falhas", "bloqueado_ate"}}

# Contas iguais nos dois lados ({p} = prefixo das tabelas): rótulo, consulta, quantas colunas são o grupo
CONTAS = [
    ("Vendas por unidade",
     "SELECT franquia_id, COUNT(*) AS n, COALESCE(SUM(valor), 0) AS a FROM {p}vendas GROUP BY franquia_id", 1),
    ("Parcelas por unidade, mês e status",
     "SELECT v.franquia_id, p.mes, p.status, COUNT(*) AS n, SUM(p.bruto) AS a, SUM(p.liquido) AS b, "
     "COALESCE(SUM(p.recebida), 0) AS c FROM {p}parcelas p JOIN {p}vendas v ON v.id = p.venda_id "
     "GROUP BY v.franquia_id, p.mes, p.status", 3),
    ("Notas por unidade, mês e tipo",
     "SELECT franquia_id, mes, tipo, COUNT(*) AS n, SUM(valor) AS a, COALESCE(SUM(comissao), 0) AS b "
     "FROM {p}notas GROUP BY franquia_id, mes, tipo", 3),
]


class ErroCopia(Exception):
    pass


def acesso() -> dict:
    def var(nome):
        return os.environ.get(nome, "").strip()

    return {"token": var(ENV_TOKEN), "conta": var(ENV_CONTA) or var("R2_ACCOUNT_ID"),
            "banco": var(ENV_BANCO) or BANCO_PADRAO}


def configurado() -> bool:
    a = acesso()
    return bool(a["token"] and a["conta"])


def consultar(sql: str, params: list | None = None) -> list[dict]:
    """Uma consulta no D1 pela API do Cloudflare."""
    a = acesso()
    request = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{a['conta']}/d1/database/{a['banco']}/query",
        data=json.dumps({"sql": sql, "params": params or []}).encode(), method="POST",
        headers={"Authorization": f"Bearer {a['token']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        dica = " Confira se o token tem a permissão D1 Read nesta conta." if exc.code in (400, 401, 403, 404) else ""
        raise ErroCopia(f"O Cloudflare respondeu {exc.code} ao ler o banco de comissões.{dica}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ErroCopia(f"Não foi possível ler o banco de comissões ({exc.__class__.__name__}).") from exc
    if not data.get("success") or not data.get("result"):
        motivo = "; ".join(str(e.get("message", "")) for e in data.get("errors") or [])[:200]
        raise ErroCopia(f"O Cloudflare recusou a leitura do banco de comissões: {motivo or 'sem motivo informado'}")
    return data["result"][0].get("results") or []


def _ler(nome: str) -> list[dict]:
    # em usuarios, só as colunas do cadastro: a senha nem sai de lá
    campos = ", ".join(colunas(nome)) if nome in COLUNAS_IGNORADAS else "*"
    pagina = PAGINA_PESADA if nome in PESADAS else PAGINA
    linhas: list[dict] = []
    while True:
        parte = consultar(f"SELECT {campos} FROM {nome} ORDER BY {', '.join(CHAVES[nome])} LIMIT ? OFFSET ?",
                          [pagina, len(linhas)])
        linhas += parte
        if len(parte) < pagina:
            return linhas


def _novidades(origem: dict[str, list[dict]]) -> list[str]:
    """O sistema de lá ainda recebe mudanças: tabela ou coluna que apareceu depois e a cópia não conhece."""
    la = {r["name"] for r in consultar("SELECT name FROM sqlite_master WHERE type = 'table'")}
    novas = [f"Tabela nova lá, que não vem: {t}" for t in sorted(la - set(ESQUEMA) - IGNORADAS)
             if not t.startswith(("sqlite_", "_cf_"))]
    for nome, linhas in origem.items():
        if linhas:
            extras = set(linhas[0]) - set(colunas(nome))
            novas += [f"Coluna nova lá, que não vem: {nome}.{c}" for c in sorted(extras)]
    return novas


def _espelhar(nome: str, linhas: list[dict]) -> dict:
    tabela, chave, cols = TABELAS[nome], CHAVES[nome], colunas(nome)
    aqui = {tuple(r[k] for k in chave): r for r in db.session.execute(tabela.select()).mappings()}
    la = {tuple(r[k] for k in chave): {c: r[c] for c in cols if c in r} for r in linhas}

    def onde(pk):
        return and_(*(tabela.c[k] == v for k, v in zip(chave, pk)))

    # primeiro sai o que não existe mais, para não esbarrar em nada do que entra
    sairam = [pk for pk in aqui if pk not in la]
    for pk in sairam:
        db.session.execute(tabela.delete().where(onde(pk)))
    mudaram = 0
    for pk, linha in la.items():
        if pk in aqui and any(aqui[pk][c] != v for c, v in linha.items()):
            db.session.execute(tabela.update().where(onde(pk)).values(**linha))
            mudaram += 1
    novas = [linha for pk, linha in la.items() if pk not in aqui]
    if novas:
        db.session.execute(tabela.insert(), novas)
    return {"table": nome, "label": ROTULOS[nome], "source": len(linhas), "added": len(novas), "updated": mudaram,
            "removed": len(sairam)}


def _ligar_pessoas() -> list[dict]:
    """Liga administradores e operadores ao login do BestPipe de mesmo e-mail. Franqueado nunca é ligado: ele não é
    usuário do BestPipe, mesmo que alguém daqui tenha o mesmo e-mail."""
    tabela, pessoas = TABELAS["usuarios"], []
    for u in db.session.execute(tabela.select().order_by(tabela.c.nome)).mappings().all():
        do_time = u["perfil"] in ("admin", "operador")
        login = find_user_by_email(u["email"]) if do_time else None
        user_id = login.id if login else None
        if user_id != u["user_id"]:
            db.session.execute(tabela.update().where(tabela.c.id == u["id"]).values(user_id=user_id))
        if do_time and u["ativo"]:
            pessoas.append({"nome": u["nome"], "email": u["email"], "perfil": u["perfil"], "user_id": user_id})
    return pessoas


def _trazer_senhas() -> list[str]:
    """Só na virada: o código da senha de cada franqueado (com_publico.py confere nesse formato). Devolve o que falta;
    faltando alguma, não traz nenhuma."""
    linhas = consultar("SELECT id, nome, ativo, senha_hash FROM usuarios WHERE perfil = 'franqueado'")
    boas = [x for x in linhas if str(x["senha_hash"] or "").startswith("pbkdf2$")]
    faltam = [f"Franqueado sem senha válida lá: {x['nome']}" for x in linhas if x["ativo"] and x not in boas]
    if faltam:
        return faltam
    db.session.execute(SENHAS.delete())
    if boas:
        db.session.execute(SENHAS.insert(), [{"usuario_id": x["id"], "senha_hash": x["senha_hash"], "falhas": 0,
                                              "bloqueado_ate": 0} for x in boas])
    return []


def _limpar_senhas() -> None:
    """Fica só a senha de quem continua franqueado (some a de um acesso criado no teste de gravação)."""
    t = TABELAS["usuarios"]
    db.session.execute(SENHAS.delete().where(
        SENHAS.c.usuario_id.not_in(select(t.c.id).where(t.c.perfil == "franqueado"))))


def _agrupar(linhas, grupo: int) -> dict:
    out = {}
    for linha in linhas:
        valores = list(linha.values())
        out[tuple(valores[:grupo])] = [int(v or 0) for v in valores[grupo:]]
    return out


def _conferir() -> list[str]:
    problemas = []
    for nome in ESQUEMA:
        la = int(consultar(f"SELECT COUNT(*) AS n FROM {nome}")[0]["n"])
        aqui = db.session.execute(text(f"SELECT COUNT(*) FROM {PREFIXO}{nome}")).scalar()
        if la != aqui:
            problemas.append(f"{ROTULOS[nome]}: {la} lá, {aqui} aqui")
    unidades = {i: f"{c} {n}" for i, c, n in db.session.execute(
        text(f"SELECT id, codigo, nome FROM {PREFIXO}franquias"))}
    for rotulo, sql, grupo in CONTAS:
        la = _agrupar(consultar(sql.format(p="")), grupo)
        aqui = _agrupar(db.session.execute(text(sql.format(p=PREFIXO))).mappings(), grupo)
        for chave in sorted(set(la) | set(aqui)):
            if la.get(chave) != aqui.get(chave):
                nome = " · ".join([unidades.get(chave[0], str(chave[0])), *map(str, chave[1:])])
                problemas.append(f"{rotulo}: {nome} diferente")
    return problemas


def totais() -> dict:
    """Totais em centavos do que está no BestPipe, para comparar de olho com as telas do sistema atual."""
    linha = db.session.execute(text(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(bruto), 0) AS bruto, COALESCE(SUM(liquido), 0) AS liquido "
        f"FROM {PREFIXO}parcelas WHERE status <> 'nao_pago'")).mappings().one()
    return {k: int(v) for k, v in linha.items()}


def copiar(user_id: int | None = None, virada: bool = False) -> dict:
    """Espelha tudo e devolve (e guarda) o relatório. `virada`: é a cópia final; se tudo conferir, traz as senhas dos
    franqueados e liga as comissões no BestPipe na mesma transação. Se não, fica como uma cópia comum."""
    if not configurado():
        raise ErroCopia(f"Falta a variável {ENV_TOKEN} na Vercel (e {ENV_CONTA}, se a conta do Cloudflare não for a "
                        "mesma do R2 da COF).")
    from . import com_escrita

    valendo = "As comissões já valem no BestPipe: trazer os dados de novo apagaria o que foi criado aqui."
    if com_escrita.situacao() == com_escrita.LIGADO:
        raise ErroCopia(valendo)
    inicio = datetime.now(timezone.utc).replace(tzinfo=None)
    origem = {nome: _ler(nome) for nome in ESQUEMA}
    if not origem["franquias"] and db.session.execute(TABELAS["franquias"].select().limit(1)).first():
        # espelhar um banco vazio apagaria tudo aqui: é quase certo que o endereço do banco está errado
        raise ErroCopia("O banco de comissões veio sem nenhuma unidade, então nada foi mudado aqui. Confira "
                        f"{ENV_BANCO}.")
    avisos = _novidades(origem)
    try:
        com_escrita.travar()
        if com_escrita.situacao() == com_escrita.LIGADO:
            raise ErroCopia(valendo)
        tabelas = [_espelhar(nome, linhas) for nome, linhas in origem.items()]
        pessoas = _ligar_pessoas()
        _limpar_senhas()
        problemas = _conferir()
        if virada:  # coluna que a cópia não conhece seria dado perdido
            problemas += avisos
            problemas += [] if problemas else _trazer_senhas()
        ligar = virada and not problemas
        # fora da virada, encerra o teste, se havia
        com_escrita.AppSetting.put(com_escrita.CHAVE, com_escrita.LIGADO if ligar else com_escrita.CONSULTA)
        com_escrita.AppSetting.put(VIRADA_EM, inicio.isoformat(timespec="seconds") if ligar else "")
        com_escrita.AppSetting.put(VIRADA_POR, str(user_id or "") if ligar else "")
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    relatorio = {"when": inicio.isoformat(timespec="seconds"), "by": user_id, "tables": tabelas, "people": pessoas,
                 "problems": problemas[:50], "problems_count": len(problemas), "warnings": avisos,
                 "totals": totais(), "ok": not problemas}
    anterior = ultimo_relatorio() or {}
    if anterior.get("files"):
        relatorio["files"] = anterior["files"]
    _guardar(relatorio, user_id)
    return relatorio


def _guardar(relatorio: dict, user_id: int | None) -> None:
    space, collection, doc_id = RELATORIO
    doc = V2Document.query.filter_by(space=space, collection=collection, doc_id=doc_id).first()
    if doc is None:
        doc = V2Document(space=space, collection=collection, doc_id=doc_id)
        db.session.add(doc)
    doc.data, doc.updated_by = json.dumps(relatorio, ensure_ascii=False), user_id
    db.session.commit()


def ultimo_relatorio() -> dict | None:
    space, collection, doc_id = RELATORIO
    doc = V2Document.query.filter_by(space=space, collection=collection, doc_id=doc_id).first()
    return doc.as_dict() if doc else None


def _chave_grava() -> bool:
    from . import cof_arquivos

    try:
        cof_arquivos.save("teste/conferencia.txt", b"ok", "text/plain", origem="com")
        cof_arquivos.delete("teste/conferencia.txt", origem="com")
    except (cof_arquivos.R2Error, OSError):
        return False
    return True


def conferir_arquivos(user_id: int | None = None) -> dict:
    """Compara a tabela de arquivos com o que está no bucket (se existe e se tem o mesmo tamanho) e testa se a chave
    grava e se os dois endereços podem mandar arquivo grande direto."""
    from . import cof_arquivos
    from .com_publico import SITES

    no_bucket = cof_arquivos.listar("com")
    tabela = TABELAS["arquivos"]
    linhas = db.session.execute(tabela.select()).mappings().all()
    faltam = [a["nome"] for a in linhas if a["chave"] not in no_bucket]
    diferentes = [a["nome"] for a in linhas if a["chave"] in no_bucket and no_bucket[a["chave"]] != a["tamanho"]]
    relatorio = ultimo_relatorio() or {}
    relatorio["files"] = {"when": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"),
                          "total": len(linhas), "missing": faltam[:50], "missing_count": len(faltam),
                          "different": diferentes[:50], "different_count": len(diferentes),
                          "grava": _chave_grava(),
                          "sem_cors": [s for s in SITES if not cof_arquivos.aceita_envio_de(s, "com")]}
    _guardar(relatorio, user_id)
    return relatorio["files"]

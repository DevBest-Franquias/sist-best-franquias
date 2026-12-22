"""Comissões no BestPipe: cópia espelho do D1 e conferência (fase 1), telas do time (fase 2) e gravação (fase 3)."""

import base64
import hashlib
import io
import re
import sqlite3
from email.message import Message
from pathlib import Path

import pytest

from app.models import AppSetting, User, db
from app.v2 import cof_arquivos, com_copia, com_escrita
from app.v2.com_tabelas import ESQUEMA, TABELAS

from .conftest import login
from .test_v2 import make_master

COPIAR = "/v2/configuracoes/dados/comissoes/copiar"


class _Banco:
    """O banco de lá: um SQLite com o mesmo esquema (o D1 é um SQLite), no lugar da API do Cloudflare."""

    def __init__(self):
        self.con, self.consultas = sqlite3.connect(":memory:"), []
        self.con.row_factory = sqlite3.Row
        tipos = {"t": "TEXT", "i": "INTEGER", "r": "REAL"}
        for nome, (_rotulo, chave, cols) in ESQUEMA.items():
            campos = [f"{c.split(':')[0]} {tipos[c.split(':')[1][0]]}" for c in cols.split()]
            if nome == "usuarios":
                campos += ["senha_hash TEXT", "falhas INTEGER", "bloqueado_ate INTEGER"]
            self.con.execute(f"CREATE TABLE {nome} ({', '.join(campos)}, PRIMARY KEY ({', '.join(chave)}))")
        self.con.execute("CREATE TABLE sessoes (id TEXT PRIMARY KEY)")

    def inserir(self, tabela, **valores):
        for item in ESQUEMA[tabela][2].split():  # obrigatória sem valor: vazio ou zero, como o padrão de lá
            coluna, tipo = item.split(":")
            if tipo.endswith("!"):
                valores.setdefault(coluna, "" if tipo[0] == "t" else 0)
        self.con.execute(f"INSERT INTO {tabela} ({', '.join(valores)}) VALUES ({', '.join('?' * len(valores))})",
                         list(valores.values()))

    def consultar(self, sql, params=None):
        self.consultas.append(sql)
        return [dict(r) for r in self.con.execute(sql, params or [])]


@pytest.fixture
def origem(monkeypatch):
    con = _Banco()
    con.inserir("franquias", id="f1", codigo="0411", nome="Unidade Um", comissao=65, ativa=1)
    con.inserir("franquias", id="f2", codigo="0412", nome="Unidade Dois", comissao=65, ativa=1)
    con.inserir("produtos", id="saude", nome="Plano de saúde", imposto=21)
    con.inserir("usuarios", id="u1", nome="Ana", email="Admin@Best.com", perfil="admin", ativo=1, senha_hash="segredo")
    con.inserir("usuarios", id="u2", nome="Beto", email="beto@x.com", perfil="operador", ativo=1)
    con.inserir("usuarios", id="u3", nome="Franqueado", email="franq@x.com", perfil="franqueado", ativo=1,
                franquia_id="f1")
    con.inserir("vendas", id="v1", franquia_id="f1", produto_id="saude", data="2026-11-03", cliente="Carla", pct=65)
    con.inserir("vendas", id="v2", franquia_id="f2", produto_id="saude", data="2026-11-04", cliente="Davi", pct=65)
    for ordem, mes in ((1, "2026-11"), (2, "2026-12")):
        con.inserir("parcelas", venda_id="v1", ordem=ordem, mes=mes, bruto=10001, liquido=7901, status="pendente")
    con.inserir("parcelas", venda_id="v2", ordem=1, mes="2026-12", bruto=5000, liquido=3950, status="nao_pago")
    con.inserir("notas", id="n1", franquia_id="f1", mes="2026-11", tipo="faturamento", valor=7901, comissao=5136)
    con.inserir("arquivos", id="a1", chave="anexos/a1.pdf", nome="apolice.pdf", tamanho=100, tipo="application/pdf")
    monkeypatch.setattr(com_copia, "consultar", con.consultar)
    monkeypatch.setenv(com_copia.ENV_TOKEN, "token")
    monkeypatch.setenv(com_copia.ENV_CONTA, "conta")
    return con


def _linhas(nome):
    return [dict(r) for r in db.session.execute(TABELAS[nome].select()).mappings()]


def test_espelho_e_conferencia(app, origem):
    with app.app_context():
        User.query.filter_by(username="admin").one().email = "admin@best.com"
        db.session.add(User(username="franq", email="franq@x.com", name="Outro", password_hash="x"))
        db.session.commit()
        r = com_copia.copiar()
        assert r["ok"], r["problems"]
        assert r["warnings"] == []
        assert r["totals"] == {"n": 2, "bruto": 20002, "liquido": 15802}  # a parcela não paga fica de fora
        # senha não é pedida nem guardada; franqueado não é ligado a login daqui, mesmo com e-mail igual
        assert "senha_hash" not in TABELAS["usuarios"].columns
        assert not any("senha" in sql or "SELECT * FROM usuarios" in sql for sql in origem.consultas)
        pessoas = {u["id"]: u["user_id"] for u in _linhas("usuarios")}
        assert pessoas["u1"] and pessoas["u2"] is None and pessoas["u3"] is None
        assert [p["nome"] for p in r["people"]] == ["Ana", "Beto"]

        # lá a venda foi editada (parcelas regravadas, uma a menos) e outra foi excluída com as parcelas dela
        origem.con.execute("DELETE FROM parcelas WHERE venda_id = 'v1' AND ordem = 2")
        origem.con.execute("UPDATE parcelas SET bruto = 20000, liquido = 15800 WHERE venda_id = 'v1'")
        origem.con.execute("DELETE FROM parcelas WHERE venda_id = 'v2'")
        origem.con.execute("DELETE FROM vendas WHERE id = 'v2'")
        r = com_copia.copiar()
        por = {t["table"]: t for t in r["tables"]}
        assert r["ok"] and por["parcelas"]["removed"] == 2 and por["parcelas"]["updated"] == 1
        assert [v["id"] for v in _linhas("vendas")] == ["v1"] and r["totals"]["bruto"] == 20000
        assert sum(t["added"] + t["updated"] + t["removed"] for t in com_copia.copiar()["tables"]) == 0


def test_conferencia_acusa_mudanca_durante_a_copia(app, origem, monkeypatch):
    ler = com_copia._ler

    def ler_e_mudar(nome):
        linhas = ler(nome)
        if nome == "parcelas":  # alguém edita o valor lá logo depois da leitura
            origem.con.execute("UPDATE parcelas SET bruto = bruto + 1 WHERE venda_id = 'v1' AND ordem = 1")
        return linhas

    monkeypatch.setattr(com_copia, "_ler", ler_e_mudar)
    with app.app_context():
        r = com_copia.copiar()
        assert not r["ok"] and r["problems"] == [
            "Parcelas por unidade, mês e status: 0411 Unidade Um · 2026-11 · pendente diferente"]


def test_falha_ou_banco_vazio_nao_apaga_nada(app, origem, monkeypatch):
    with app.app_context():
        com_copia.copiar()

        def falha():
            raise com_copia.ErroCopia("caiu")

        with monkeypatch.context() as m:  # cai depois de espelhar, antes de gravar
            origem.con.execute("DELETE FROM notas")
            m.setattr(com_copia, "_conferir", falha)
            with pytest.raises(com_copia.ErroCopia):
                com_copia.copiar()
        assert len(_linhas("notas")) == 1
        for nome in ESQUEMA:
            origem.con.execute(f"DELETE FROM {nome}")
        with pytest.raises(com_copia.ErroCopia, match="sem nenhuma unidade"):
            com_copia.copiar()
        assert len(_linhas("franquias")) == 2


def test_avisa_o_que_apareceu_la(app, origem):
    origem.con.execute("ALTER TABLE vendas ADD COLUMN bonus INTEGER")
    origem.con.execute("CREATE TABLE metas (id TEXT)")
    with app.app_context():
        r = com_copia.copiar()
        assert r["ok"] and r["warnings"] == ["Tabela nova lá, que não vem: metas",
                                             "Coluna nova lá, que não vem: vendas.bonus"]


def test_leitura_em_paginas(app, origem, monkeypatch):
    monkeypatch.setattr(com_copia, "PAGINA", 2)
    with app.app_context():
        r = com_copia.copiar()
        assert r["ok"] and len(_linhas("parcelas")) == 3


def test_quadro_so_para_o_master(app, client, origem):
    assert 'id="comissoes"' not in client.get("/v2/configuracoes/dados").get_data(as_text=True)
    client.post(COPIAR)  # administrador comum
    with app.app_context():
        assert _linhas("vendas") == []
    make_master(app)
    master = login(app, "admin")
    tela = master.post(COPIAR, follow_redirects=True).get_data(as_text=True)
    assert "trazidos e conferidos" in tela and "R$ 200,02" in tela and "beto@x.com" in tela
    assert "franq@x.com" not in tela


def test_arquivos_do_bucket(app, origem, monkeypatch):
    paginas = [("anexos/a1.pdf", 100, "true"), ("anexos/a2.pdf", 7, "false")]
    pedidos = []

    def abrir(url, timeout=None):
        chave, tamanho, tem_mais = paginas[len(pedidos)]
        pedidos.append(url)
        return io.BytesIO((f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>{tem_mais}'
                           f"</IsTruncated><Contents><Key>{chave}</Key><Size>{tamanho}</Size></Contents>"
                           "<NextContinuationToken>prox</NextContinuationToken></ListBucketResult>").encode())

    monkeypatch.setattr(cof_arquivos.urllib.request, "urlopen", abrir)
    monkeypatch.setattr(com_copia, "_chave_grava", lambda: False)
    monkeypatch.setattr(cof_arquivos, "aceita_envio_de", lambda site, origem: "bestpipe" in site)
    for nome, valor in (("R2_ACCOUNT_ID", "conta"), ("R2_ACCESS_KEY_ID", "k"), ("R2_SECRET_ACCESS_KEY", "s"),
                        ("R2_BUCKET", "bucket-da-cof")):
        monkeypatch.setenv(nome, valor)
    origem.inserir("arquivos", id="a2", chave="anexos/a2.pdf", nome="cortado.pdf", tamanho=8)
    origem.inserir("arquivos", id="a3", chave="anexos/a3.pdf", nome="sumiu.pdf", tamanho=8)
    with app.app_context():
        com_copia.copiar()
        f = com_copia.conferir_arquivos()
        assert (f["total"], f["missing"], f["different"]) == (3, ["sumiu.pdf"], ["cortado.pdf"])
        assert not f["grava"] and f["sem_cors"] == ["https://comissoes-best-franquias.vercel.app"]
        assert com_copia.copiar()["files"]["missing_count"] == 1  # a conferência sobrevive a uma cópia nova
    assert "/comissoes-best-arquivos?" in pedidos[0] and "continuation-token=prox" in pedidos[1]
    # as chaves próprias valem no lugar das da COF, sem mexer nas da COF
    monkeypatch.setenv("COM_R2_ACCESS_KEY_ID", "outra")
    assert cof_arquivos.settings("com")["key"] == "outra" and cof_arquivos.settings()["key"] == "k"
    assert cof_arquivos.settings()["bucket"] == "bucket-da-cof"


# ------------------------------------------------------------------ fase 2: telas do time, só consulta

API = "/v2/comissoes/api"
FRONT = {"X-Requested-With": "comissoes"}


def _situacao(app, valor):
    with app.app_context():
        AppSetting.put(com_escrita.CHAVE, valor)
        db.session.commit()


def _com_dados(app, papel="admin"):
    """Traz os dados com o admin dos testes ligado a um acesso de lá (Ana, com o papel pedido)."""
    with app.app_context():
        User.query.filter_by(username="admin").one().email = "admin@best.com"
        db.session.commit()
        com_copia.copiar()
        db.session.execute(TABELAS["usuarios"].update().where(TABELAS["usuarios"].c.id == "u1").values(perfil=papel))
        db.session.commit()


def test_dados_no_formato_das_telas(app, client, origem):
    origem.con.execute("UPDATE vendas SET apolice_id = 'a1' WHERE id = 'v1'")
    origem.con.execute("UPDATE franquias SET link_token = 'segredo', data_contrato = '2026-01-31' WHERE id = 'f1'")
    _com_dados(app)
    d = client.get(f"{API}/dados").json
    assert d["me"]["perfil"] == "admin" and [v["id"] for v in d["vendas"]] == ["v2", "v1"]
    v1 = d["vendas"][1]
    assert v1["apolice"] == {"id": "a1", "nome": "apolice.pdf", "tamanho": 0}
    assert [(p["mes"], p["bruto"], p["liquido"]) for p in v1["parcelas"]] == [("2026-11", 100.01, 79.01),
                                                                            ("2026-12", 100.01, 79.01)]
    assert d["franquias"][0]["dataInicio"] == "2026-03-02" and d["franquias"][0]["linkToken"] == "segredo"
    assert len(d["usuarios"]) == 3 and "senha" not in client.get(f"{API}/dados").get_data(as_text=True)


def test_operador_nao_ve_o_que_e_do_administrador(app, client, origem):
    _com_dados(app, papel="operador")
    d = client.get(f"{API}/dados").json
    assert [u["id"] for u in d["usuarios"]] == ["u1"] and "linkToken" not in d["franquias"][0]
    assert client.get(f"{API}/regras-comissao").status_code == 403
    assert client.get(f"{API}/produtos-parceiro").status_code == 200


@pytest.mark.parametrize("mudanca", [{"ativo": 0}, {"perfil": "franqueado"}, {"user_id": None}])
def test_sem_acesso_ativo_do_time_nao_abre(app, client, origem, mudanca):
    """Nem crachá de administrador do BestPipe abre: vale o acesso no sistema de comissões. Franqueado nunca entra."""
    _com_dados(app)
    with app.app_context():
        db.session.execute(TABELAS["usuarios"].update().where(TABELAS["usuarios"].c.id == "u1").values(**mudanca))
        db.session.commit()
    _situacao(app, com_escrita.LIGADO)
    rotas = [(m, r.rule) for r in app.url_map.iter_rules() if r.rule.startswith("/v2/comissoes/") and
             r.rule != "/v2/comissoes/" for m in r.methods - {"HEAD", "OPTIONS"}]
    assert len(rotas) >= 50
    for metodo, rota in rotas:
        resposta = client.open(re.sub("<.*?>", "1", rota), method=metodo, headers=FRONT)
        assert resposta.status_code == (403 if "/api/" in rota else 302), rota  # a página volta para o início
    tela = client.get("/v2/comissoes/").get_data(as_text=True)
    assert "Sem acesso" in tela and "iframe" not in tela


def test_sem_a_secao_no_perfil_nao_abre(app, user_client, origem):
    _com_dados(app)
    with app.app_context():
        comum = User.query.filter(User.is_admin.is_(False)).first().id
        db.session.execute(TABELAS["usuarios"].update().where(TABELAS["usuarios"].c.id == "u1").values(user_id=comum))
        db.session.commit()
    assert user_client.get(f"{API}/dados").status_code != 200


def test_nada_grava_ate_a_virada(app, client, origem):
    """Em consulta, toda rota que grava é recusada, seja qual for a tela que chame, e nada muda."""
    _com_dados(app)
    with app.app_context():
        antes = {nome: _linhas(nome) for nome in ESQUEMA}
    rotas = [(m, re.sub("<int:.*?>", "1", re.sub("<(?!int).*?>", "v1", r.rule))) for r in app.url_map.iter_rules()
             if r.rule.startswith("/v2/comissoes/") for m in r.methods - {"GET", "HEAD", "OPTIONS"}]
    assert len(rotas) > 40
    for metodo, rota in rotas:
        r = client.open(rota, method=metodo, json={}, headers=FRONT)
        assert r.status_code == 409 and "só consulta" in r.json["erro"], rota
    with app.app_context():
        assert antes == {nome: _linhas(nome) for nome in ESQUEMA}


def test_master_entra_sem_cadastro_la(app, origem):
    with app.app_context():
        com_copia.copiar()
    make_master(app)
    master = login(app, "admin")
    assert master.get(f"{API}/dados").json["me"]["perfil"] == "admin"
    tela = master.get("/v2/comissoes/").get_data(as_text=True)
    assert "Só consulta" in tela and "/v2/comissoes/telas" in tela
    assert "comissoes/app.js" in master.get("/v2/comissoes/telas").get_data(as_text=True)
    assert master.get("/v2/comercial/comissoes").headers["Location"].endswith("/v2/comissoes/")


def test_arquivo(app, client, origem, monkeypatch):
    lidos = []
    monkeypatch.setattr(cof_arquivos, "read", lambda chave, origem="cof": lidos.append((chave, origem)) or b"%PDF")
    for nome in ("COM_R2_ACCOUNT_ID", "COM_R2_ACCESS_KEY_ID", "COM_R2_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(nome, "x")
    _com_dados(app)
    r = client.get(f"{API}/arquivos/a1")
    assert r.data == b"%PDF" and r.headers["Content-Disposition"].startswith("inline")
    assert lidos == [("anexos/a1.pdf", "com")]
    assert client.get(f"{API}/arquivos/a1?baixar=1").headers["Content-Disposition"].startswith("attachment")
    assert client.get(f"{API}/arquivos/nada").status_code == 404
    with app.app_context():  # grande demais para passar pela Vercel: link assinado do bucket certo
        db.session.execute(TABELAS["arquivos"].update().values(tamanho=9_000_000))
        db.session.commit()
    destino = client.get(f"{API}/arquivos/a1").headers["Location"]
    assert "/comissoes-best-arquivos/anexos/a1.pdf?" in destino and "X-Amz-Expires=120" in destino


def test_regras_ficam_no_servidor():
    """A tabela de percentuais é confidencial: só sai pela rota de administrador, nunca nos arquivos públicos."""

    from app.v2 import com_api

    publico = Path(__file__).parent.parent / "public" / "static" / "comissoes"
    js = (publico / "app.js").read_text(encoding="utf-8")
    assert 'fetch("/api' not in js and "BESTPIPE.consulta" in js
    assert not list(publico.rglob("*regras*"))
    assert com_api.regras_comissao()["consorcio"][0]["parcelas"] and str(
        com_api.regras_comissao()["consorcio"][0]["parcelas"][0]) not in js
    assert "parcelas" not in str(com_api.produtos_parceiro())


# ------------------------------------------------------------------ fase 3: gravação

VENDA = {"franquiaId": "f1", "produtoId": "saude", "valor": 1000, "data": "2026-12-01", "cliente": "Eva",
         "bitrix": "https://b.x/1", "parcelas": [{"mes": "2027-01", "bruto": 10.125, "liquido": 8},
                                                 {"mes": "2026-12", "bruto": 100, "liquido": 79, "status": "pago"}]}


def test_teste_so_do_master_e_a_copia_desfaz(app, client, origem):
    _com_dados(app)
    assert client.post("/v2/configuracoes/dados/comissoes/teste").status_code in (302, 403)
    with app.app_context():
        assert com_escrita.situacao() == com_escrita.CONSULTA  # administrador comum não abre
    _situacao(app, com_escrita.TESTE)
    assert client.post(f"{API}/vendas", json=VENDA, headers=FRONT).status_code == 409
    assert "teste em andamento" in client.get("/v2/comissoes/").get_data(as_text=True)
    _situacao(app, com_escrita.CONSULTA)
    make_master(app)
    master = client
    master.post("/v2/configuracoes/dados/comissoes/teste")
    assert "Teste de gravação." in master.get("/v2/comissoes/").get_data(as_text=True)
    assert "Encerrar teste" in master.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert master.post(f"{API}/vendas", json=VENDA, headers=FRONT).status_code == 200
    with app.app_context():
        assert len(_linhas("vendas")) == 3
    master.post(COPIAR)
    with app.app_context():
        assert len(_linhas("vendas")) == 2 and com_escrita.situacao() == com_escrita.CONSULTA


def test_copia_recusada_depois_de_ligado(app, client, origem):
    _com_dados(app)
    _situacao(app, com_escrita.LIGADO)
    assert client.post(f"{API}/vendas", json=VENDA, headers=FRONT).status_code == 200
    with app.app_context():
        with pytest.raises(com_copia.ErroCopia):
            com_copia.copiar()
        assert len(_linhas("vendas")) == 3


def test_venda_e_parcelas(app, client, origem):
    _com_dados(app, papel="operador")
    _situacao(app, com_escrita.LIGADO)
    sem_cabecalho = client.post(f"{API}/vendas", json=VENDA)  # outro site não consegue mandar o cabeçalho
    assert sem_cabecalho.status_code == 403
    id_ = client.post(f"{API}/vendas", json=VENDA, headers=FRONT).json["id"]
    v = next(x for x in client.get(f"{API}/dados").json["vendas"] if x["id"] == id_)
    assert v["pct"] == 65 and [(p["mes"], p["bruto"], p["status"]) for p in v["parcelas"]] == [
        ("2026-12", 100, "pago"), ("2027-01", 10.13, "pendente")]
    # uma parcela inválida: nada muda, nem a venda
    ruim = {**VENDA, "cliente": "Outra", "parcelas": [{"mes": "2026-12", "liquido": 0}]}
    r = client.put(f"{API}/vendas/{id_}", json=ruim, headers=FRONT)
    assert (r.status_code, r.json["erro"]) == (400, "Número inválido.")
    with app.app_context():
        assert {x["cliente"] for x in _linhas("vendas")} == {"Carla", "Davi", "Eva"}
    assert client.put(f"{API}/config", json={}, headers=FRONT).status_code == 403  # só administrador


def test_acesso_novo_usa_o_login_do_bestpipe(app, client, origem):
    _com_dados(app)
    _situacao(app, com_escrita.LIGADO)

    def criar(**dados):
        return client.post(f"{API}/usuarios", json={"nome": "Nova", "perfil": "operador", **dados}, headers=FRONT)

    assert "login no BestPipe" in criar(email="ninguem@x.com").json["erro"]
    franqueado = {"email": "f@x.com", "perfil": "franqueado", "franquiaId": "f1"}  # conta própria, com senha
    assert criar(**franqueado).status_code == criar(**franqueado, senha="curta").status_code == 400
    id_ = criar(**franqueado, senha="senha-do-franqueado").json["id"]
    with app.app_context():
        assert next(x for x in _linhas("usuarios") if x["id"] == id_)["user_id"] is None
    with app.app_context():
        user = User(username="nova", name="Nova", email="nova@x.com")
        user.set_password("senha123")
        db.session.add(user)
        db.session.commit()
        uid = user.id
    id_ = criar(email="Nova@x.com").json["id"]
    with app.app_context():
        assert next(x for x in _linhas("usuarios") if x["id"] == id_)["user_id"] == uid


def test_arquivos_no_teste_nao_tocam_nos_do_sistema_atual(app, origem, monkeypatch):
    bucket, apagados = {}, []
    monkeypatch.setattr(cof_arquivos, "save", lambda k, b, t, origem="cof": bucket.update({(origem, k): b}))
    monkeypatch.setattr(cof_arquivos, "delete", lambda k, origem="cof": apagados.append(k))
    monkeypatch.setattr(cof_arquivos, "size", lambda k, origem="cof": 9_000_000)
    for nome in ("COM_R2_ACCOUNT_ID", "COM_R2_ACCESS_KEY_ID", "COM_R2_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(nome, "x")
    origem.inserir("splitc_meses", id="s1", mes="2026-11", arquivo_id="a1", linhas="[]")
    with app.app_context():
        com_copia.copiar()
    make_master(app)
    master = login(app, "admin")
    _situacao(app, com_escrita.TESTE)

    def subir():
        return master.post(f"{API}/arquivos", data={"arquivo": (io.BytesIO(b"abc"), "p.xlsx")}, headers=FRONT).json

    novo = subir()["id"]
    assert list(bucket) == [("com", f"teste/{novo}.xlsx")]
    corpo = {"mes": "2026-11", "modo": "substituir", "linhas": [{"contrato": "1", "bruto": 1}]}
    assert master.post(f"{API}/splitc", json={**corpo, "arquivoId": novo}, headers=FRONT).json["substituiu"]
    assert apagados == []  # a planilha a1 ainda é do sistema atual
    master.post(f"{API}/splitc", json={**corpo, "arquivoId": subir()["id"]}, headers=FRONT)
    assert apagados == [f"teste/{novo}.xlsx"]
    # acima do limite da Vercel: sobe direto no R2 e só entra depois de conferido o tamanho
    s = master.post(f"{API}/arquivos/envio", json={"nome": "g.pdf", "tipo": "application/pdf", "tamanho": 9_000_000},
                    headers=FRONT).json
    assert "/comissoes-best-arquivos/teste/" in s["url"]
    assert master.post(f"{API}/arquivos/pronto", json={"envio": s["envio"]}, headers=FRONT).json["nome"] == "g.pdf"
    assert master.post(f"{API}/arquivos/pronto", json={"envio": s["envio"] + "x"}, headers=FRONT).status_code == 400
    grande = {"nome": "g.pdf", "tipo": "application/pdf", "tamanho": 11_000_000}
    assert master.post(f"{API}/arquivos/envio", json=grande, headers=FRONT).status_code == 413


def test_anexo_da_nota_por_link(app, client, origem, monkeypatch):
    monkeypatch.setattr(cof_arquivos, "read", lambda chave, origem="cof": b"%PDF")
    origem.con.execute("UPDATE notas SET anexo_id = 'a1'")
    _com_dados(app)
    _situacao(app, com_escrita.LIGADO)
    token = client.post(f"{API}/notas/n1/link-anexo", json={}, headers=FRONT).json["token"]
    fora = app.test_client()  # sem login
    assert fora.get(f"/comissoes/anexo/{token}").data == b"%PDF"
    assert fora.get(f"/comissoes/anexo/{'0' * 32}").status_code == 404
    _situacao(app, com_escrita.CONSULTA)
    assert fora.get(f"/comissoes/anexo/{token}").status_code == 404


# ------------------------------------------------------------------ fase 4: franqueado e links sem login

FORA = "/comissoes/api"
DADOS_VENDA = {"produtoId": "saude", "fornecedor": "", "data": "2026-12-01", "cliente": "Gil",
               "bitrix": "https://b.x/2"}


@pytest.fixture
def franqueado(app, client, origem, monkeypatch):
    """Tudo ligado e o franqueado da unidade f1 dentro, com o que é da f2 para tentar alcançar."""
    monkeypatch.setattr(cof_arquivos, "read", lambda chave, origem="cof": chave.encode())
    monkeypatch.setattr(cof_arquivos, "save", lambda *a, **k: None)
    origem.inserir("arquivos", id="a2", chave="anexos/a2.pdf", nome="outra.pdf", tamanho=9, tipo="application/pdf")
    origem.con.execute("UPDATE vendas SET apolice_id = CASE id WHEN 'v2' THEN 'a2' END")
    origem.con.execute("UPDATE franquias SET link_token = ? WHERE id = 'f1'", ["a" * 32])
    origem.inserir("notas", id="n2", franquia_id="f2", mes="2026-11", tipo="faturamento", valor=1, comissao=1)
    for id_, unidade in (("an1", "f1"), ("an2", "f2")):
        origem.inserir("analises", id=id_, franquia_id=unidade, mes="2026-11", itens="[]")
    _com_dados(app)
    _situacao(app, com_escrita.LIGADO)
    client.put(f"{API}/usuarios/u3", json={"senha": "senha-boa"}, headers=FRONT)
    fora = app.test_client()
    assert _entrar(fora).status_code == 200
    return fora


def _entrar(cliente, senha="senha-boa", email="Franq@x.com"):
    return cliente.post(f"{FORA}/login", json={"email": email, "senha": senha}, headers=FRONT)


def test_fora_do_ar_ate_a_virada(app, client, origem):
    _com_dados(app)
    fora = app.test_client()
    for situacao in (com_escrita.CONSULTA, com_escrita.TESTE):
        _situacao(app, situacao)
        assert _entrar(fora).status_code == 503
        for caminho in ("/sessao", "/dados", f"/publico/{'a' * 32}", "/arquivos/a1"):
            assert fora.get(FORA + caminho).status_code == 503


def test_franqueado_so_ve_a_propria_unidade(franqueado):
    d = franqueado.get(f"{FORA}/dados").json
    assert [f["id"] for f in d["franquias"]] == ["f1"] and [v["id"] for v in d["vendas"]] == ["v1"]
    assert [n["id"] for n in d["notas"]] == ["n1"] and [a["id"] for a in d["analises"]] == ["an1"]
    assert [u["id"] for u in d["usuarios"]] == ["u3"] and d["me"]["franquiaId"] == "f1"
    assert "Davi" not in str(d) and "Unidade Dois" not in str(d)


@pytest.mark.parametrize("metodo, caminho, corpo", [
    ("GET", "/arquivos/a2", None), ("GET", "/vendas/v2/regra-comissao", None),
    ("PATCH", "/vendas/v2/apolice", {"apoliceId": "$meu"}), ("PATCH", "/vendas/v1/apolice", {"apoliceId": "a2"}),
    ("PUT", "/analises/an2", {"mes": "2026-11", "itens": [{"vendaId": "v1", "comentario": "x"}]}),
    ("PUT", "/analises/an1", {"mes": "2026-11", "itens": [{"vendaId": "v2", "comentario": "x"}]}),
    ("POST", "/analises", {"franquiaId": "f2", "mes": "2026-11", "itens": [{"vendaId": "v2", "comentario": "x"}]}),
    ("DELETE", "/analises/an2", None), ("PUT", "/minha-foto", {"arquivoId": "a2"}),
])
def test_franqueado_nao_alcanca_outra_unidade(app, franqueado, metodo, caminho, corpo):
    meu = franqueado.post(f"{FORA}/arquivos", data={"arquivo": (io.BytesIO(b"x"), "a.pdf")}, headers=FRONT).json["id"]
    if corpo and corpo.get("apoliceId") == "$meu":
        corpo = {"apoliceId": meu}
    with app.app_context():
        antes = {t: _linhas(t) for t in ("vendas", "analises", "franquias")}
    r = franqueado.open(FORA + caminho, method=metodo, json=corpo, headers=FRONT)
    assert r.status_code in (400, 404, 409), r.data
    with app.app_context():
        assert {t: _linhas(t) for t in antes} == antes


def test_franqueado_nao_tem_o_resto(app, franqueado):
    """Nenhuma rota do time responde para ele: nem no endereço de fora, nem no do BestPipe."""
    livres = {(m, c) for m, c in (("PATCH", "/vendas/<id_>/apolice"), ("POST", "/analises"), ("PUT", "/analises/<id_>"),
                                  ("DELETE", "/analises/<id_>"), ("POST", "/arquivos/envio"),
                                  ("POST", "/arquivos/pronto"))}
    do_time = [(r[0], r[1]) for r in com_escrita.ROTAS]
    assert len(do_time) > 40 and livres <= set(do_time)
    for metodo, caminho in do_time:
        endereco = re.sub("<.*?>", "1", caminho)
        if (metodo, caminho) not in livres:
            assert franqueado.open(FORA + endereco, method=metodo, json={}, headers=FRONT).status_code == 403, caminho
        assert franqueado.open(API + endereco, method=metodo, json={}, headers=FRONT).status_code == 302, caminho
    for caminho in ("/splitc", "/comissoes", "/produtos-parceiro"):
        assert franqueado.get(FORA + caminho).status_code == 403
    for caminho in ("/v2/", "/v2/comissoes/", f"{API}/dados"):
        assert "/login" in franqueado.get(caminho).headers["Location"]


def test_login_do_bestpipe_nao_vale_fora(client, franqueado):
    assert client.get(f"{FORA}/sessao").json == {"usuario": None}
    assert client.get(f"{FORA}/dados").status_code == 401


def test_franqueado_insere_apolice_e_analise(app, franqueado):
    def subir(nome="ap.pdf"):
        return franqueado.post(f"{FORA}/arquivos", data={"arquivo": (io.BytesIO(b"x"), nome)}, headers=FRONT)

    assert subir("p.xlsx").status_code == 415
    id_ = subir().json["id"]
    assert franqueado.patch(f"{FORA}/vendas/v1/apolice", json={"apoliceId": id_}, headers=FRONT).status_code == 200
    assert franqueado.patch(f"{FORA}/vendas/v1/apolice", json={"apoliceId": id_}, headers=FRONT).status_code == 409
    assert franqueado.get(f"{FORA}/arquivos/{id_}").status_code == 200
    # a unidade é sempre a da sessão, mesmo pedindo outra
    corpo = {"franquiaId": "f2", "mes": "2026-12", "itens": [{"vendaId": "v1", "comentario": "revisar"}]}
    nova = franqueado.post(f"{FORA}/analises", json=corpo, headers=FRONT).json["id"]
    with app.app_context():
        assert next(a for a in _linhas("analises") if a["id"] == nova)["franquia_id"] == "f1"


def test_senha_do_franqueado(app, client, franqueado, monkeypatch):
    outro = app.test_client()
    assert _entrar(outro, "errada").json["erro"] == _entrar(outro, email="nao@existe.com").json["erro"]
    assert _entrar(outro, email="admin@best.com").status_code == 401  # o time não entra por aqui
    for _ in range(4):
        _entrar(outro, "errada")
    assert _entrar(outro).status_code == 429  # cinco erros: espera, mesmo com a senha certa
    r = franqueado.put(f"{FORA}/minha-senha", json={"atual": "senha-boa", "nova": "outra-senha"}, headers=FRONT)
    assert r.status_code == 200 and franqueado.get(f"{FORA}/dados").status_code == 200
    assert _entrar(outro, "outra-senha").status_code == 200
    client.put(f"{API}/usuarios/u3", json={"ativo": False}, headers=FRONT)  # desativar derruba na hora
    assert franqueado.get(f"{FORA}/dados").status_code == outro.get(f"{FORA}/dados").status_code == 401
    assert _entrar(outro, "outra-senha").status_code == 403


def test_link_de_venda(app, client, franqueado, monkeypatch):
    fora, link = app.test_client(), f"{FORA}/publico/{'a' * 32}"
    assert fora.get(link).json["unidade"]["codigo"] == "0411"
    assert fora.get(f"{FORA}/publico/{'b' * 32}").status_code == 404

    def registrar(**dados):
        return fora.post(f"{link}/vendas", data={**DADOS_VENDA, "apolice": (io.BytesIO(b"x"), "a.pdf"), **dados},
                         headers=FRONT)

    assert registrar(apolice=(io.BytesIO(b"x"), "a.xlsx")).status_code == 415
    assert registrar(cliente="").status_code == registrar(bitrix="http//x").status_code == 400
    assert registrar(franquiaId="f2").status_code == 200
    with app.app_context():
        v = next(x for x in _linhas("vendas") if x["cliente"] == "Gil")
        assert (v["franquia_id"], v["nova"], v["origem"], v["pct"]) == ("f1", 1, "link", 65) and v["apolice_id"]
    monkeypatch.setattr("app.v2.com_publico.VENDAS_POR_DIA", 1)
    assert registrar().status_code == 429
    assert client.post(f"{link}/vendas", data=DADOS_VENDA).status_code == 403  # sem o cabeçalho das telas


def test_copia_guarda_so_senha_de_franqueado(app, client, origem):
    from app.v2.com_tabelas import SENHAS

    _com_dados(app)
    with app.app_context():
        com_escrita.definir_senha("u3", "senha-boa")
        com_escrita.definir_senha("do-teste", "senha-boa")
        db.session.commit()
        com_copia.copiar()
        assert [r.usuario_id for r in db.session.execute(SENHAS.select())] == ["u3"]


# ------------------------------------------------------------------ fase 5: a virada

VIRADA = "/v2/configuracoes/dados/comissoes/virada"


def _codigo_de_la(senha):
    """Como o sistema de origem guarda a senha (hashSenha, em api/src/index.ts)."""
    sal = b"0123456789abcdef"
    codigo = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, 100_000)
    return f"pbkdf2$100000${base64.b64encode(sal).decode()}${base64.b64encode(codigo).decode()}"


@pytest.fixture
def pronto(app, client, origem, monkeypatch):
    """Tudo certo para virar; cada teste estraga uma coisa. Devolve o que muda de um para outro."""
    estado = {"antigo": True, "grava": True, "bucket": {"anexos/a1.pdf": 100}}
    origem.con.execute("UPDATE usuarios SET senha_hash = ? WHERE id = 'u3'", [_codigo_de_la("senha-de-lá")])
    monkeypatch.setattr("app.v2.com_views._endereco_antigo_aponta_para_ca", lambda: estado["antigo"])
    monkeypatch.setattr(com_copia, "_chave_grava", lambda: estado["grava"])
    monkeypatch.setattr(cof_arquivos, "listar", lambda origem: estado["bucket"])
    monkeypatch.setattr(cof_arquivos, "aceita_envio_de", lambda site, origem: True)
    _com_dados(app)
    make_master(app)
    return estado


def _situacao_agora(app):
    with app.app_context():
        return com_escrita.situacao()


def test_virada(app, client, origem, pronto):
    origem.inserir("vendas", id="v3", franquia_id="f1", produto_id="saude", data="2026-12-20", cliente="Última", pct=65)
    client.post(VIRADA, data={"acao": "ligar", "confirmo": "1"})
    assert _situacao_agora(app) == com_escrita.LIGADO
    pagina = client.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert "Virada feita" in pagina and "Desligar e voltar ao sistema antigo" in pagina
    assert COPIAR not in pagina  # trazer de novo apagaria o que foi criado aqui
    # o franqueado entra com a mesma senha, e a última venda de lá veio
    fora = app.test_client()
    assert _entrar(fora, "errada").status_code == 401
    assert _entrar(fora, "senha-de-lá").status_code == 200
    assert {v["id"] for v in fora.get(f"{FORA}/dados").json["vendas"]} == {"v1", "v3"}
    troca = {"atual": "senha-de-lá", "nova": "senha-nova-1"}
    assert fora.put(f"{FORA}/minha-senha", json=troca, headers=FRONT).status_code == 200
    assert _entrar(app.test_client(), "senha-nova-1").status_code == 200
    # desligar volta para consulta e avisa que a próxima cópia apaga o que foi gravado aqui
    client.post(VIRADA, data={"acao": "desligar"})
    assert _situacao_agora(app) == com_escrita.CONSULTA and fora.get(f"{FORA}/dados").status_code == 503
    assert "apaga o que foi gravado aqui" in client.get("/v2/configuracoes/dados").get_data(as_text=True)
    client.post(COPIAR)
    assert "apaga o que foi gravado aqui" not in client.get("/v2/configuracoes/dados").get_data(as_text=True)


@pytest.mark.parametrize("estraga", ["antigo", "grava", "bucket", "confirmo", "coluna", "senha", "copia"])
def test_virada_nao_liga_pela_metade(app, client, origem, pronto, estraga, monkeypatch):
    from app.v2.com_tabelas import SENHAS

    if estraga in pronto:
        pronto[estraga] = type(pronto[estraga])()
    elif estraga == "coluna":
        origem.con.execute("ALTER TABLE vendas ADD COLUMN nova_coluna TEXT")
    elif estraga == "senha":
        origem.con.execute("UPDATE usuarios SET senha_hash = 'x' WHERE id = 'u3'")
    elif estraga == "copia":
        monkeypatch.setattr(com_copia, "_conferir", lambda: ["Vendas: 3 lá, 2 aqui"])
    client.post(VIRADA, data={"acao": "ligar", "confirmo": "" if estraga == "confirmo" else "1"})
    assert _situacao_agora(app) == com_escrita.CONSULTA
    assert "ada foi ligado" in (pagina := client.get("/v2/configuracoes/dados").get_data(as_text=True)) \
        or "Confirme que o time" in pagina
    with app.app_context():
        assert not db.session.execute(SENHAS.select()).first()


def test_virada_so_do_master(app, client, origem):
    _com_dados(app)
    client.post(VIRADA, data={"acao": "ligar", "confirmo": "1"})
    assert _situacao_agora(app) == com_escrita.CONSULTA


@pytest.mark.parametrize("marca, esperado", [("bestpipe", True), (None, False)])
def test_reconhece_o_endereco_antigo(app, origem, monkeypatch, marca, esperado):
    """Já apontando para cá, ele responde 503 (fechado) com a marca; o sistema antigo responde 200 sem ela."""
    from app.v2 import com_views

    r = app.test_client().get(f"{FORA}/sessao")
    assert (r.status_code, r.headers["X-Comissoes"]) == (503, "bestpipe")

    def abrir(url, timeout=None):
        assert url == "https://comissoes-best-franquias.vercel.app/api/sessao"
        cabecalhos = Message()
        if marca:
            cabecalhos["X-Comissoes"] = marca
            raise com_views.urllib.error.HTTPError(url, 503, "", cabecalhos, io.BytesIO())
        resposta = io.BytesIO(b"{}")
        resposta.headers = cabecalhos
        return resposta

    monkeypatch.setattr(com_views.urllib.request, "urlopen", abrir)
    assert com_views._endereco_antigo_aponta_para_ca() is esperado


def test_link_de_arquivo_sem_login_explica(app, client, franqueado):
    r = app.test_client().get(f"{FORA}/arquivos/a1", headers={"Accept": "text/html"})
    assert r.status_code == 401 and "entre com a conta da sua unidade" in r.get_data(as_text=True)


def test_visual_nos_dois_temas():
    """Toda cor da folha clara que muda no escuro existe nas duas, os PDFs ficam no claro e nenhum fundo branco fixo
    volta para os componentes (no escuro, o texto claro sumiria nele)."""
    estaticos = Path(__file__).parent.parent / "public" / "static"
    css = (estaticos / "comissoes" / "styles.css").read_text()
    claro = re.search(r":root,\.pdf-rel\{(.*?)\}", css, re.S)[1]
    escuro = re.search(r':root\[data-theme="dark"\]\{(.*?)\}', css, re.S)[1]
    nomes = lambda bloco: set(re.findall(r"(--[\w-]+):", bloco))  # noqa: E731
    assert {"--pagina", "--card", "--acao", "--roxo-escuro", "--neutral-900", "--danger-ink"} <= nomes(escuro) <= nomes(claro)
    fixos = [linha for linha in css.splitlines() if re.search(r"background(-color)?:#fff\b", linha)
             and not linha.startswith(".switch")]
    assert fixos == []
    usadas = set(re.findall(r"var\((--[\w-]+)\)", css + (estaticos / "comissoes.css").read_text()))
    assert usadas - nomes(claro) - set(re.findall(r"(--[\w-]+):", css)) == set()

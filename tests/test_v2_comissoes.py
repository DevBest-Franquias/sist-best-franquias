"""Comissões no BestPipe, fase 1: tabelas v2_com_, cópia espelho do D1, conferência em centavos e bucket do R2."""

import io
import sqlite3

import pytest

from app.models import User, db
from app.v2 import cof_arquivos, com_copia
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
    for nome, valor in (("R2_ACCOUNT_ID", "conta"), ("R2_ACCESS_KEY_ID", "k"), ("R2_SECRET_ACCESS_KEY", "s"),
                        ("R2_BUCKET", "bucket-da-cof")):
        monkeypatch.setenv(nome, valor)
    origem.inserir("arquivos", id="a2", chave="anexos/a2.pdf", nome="cortado.pdf", tamanho=8)
    origem.inserir("arquivos", id="a3", chave="anexos/a3.pdf", nome="sumiu.pdf", tamanho=8)
    with app.app_context():
        com_copia.copiar()
        f = com_copia.conferir_arquivos()
        assert (f["total"], f["missing"], f["different"]) == (3, ["sumiu.pdf"], ["cortado.pdf"])
        assert com_copia.copiar()["files"]["missing_count"] == 1  # a conferência sobrevive a uma cópia nova
    assert "/comissoes-best-arquivos?" in pedidos[0] and "continuation-token=prox" in pedidos[1]
    # as chaves próprias valem no lugar das da COF, sem mexer nas da COF
    monkeypatch.setenv("COM_R2_ACCESS_KEY_ID", "outra")
    assert cof_arquivos.settings("com")["key"] == "outra" and cof_arquivos.settings()["key"] == "k"
    assert cof_arquivos.settings()["bucket"] == "bucket-da-cof"

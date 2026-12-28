"""2.0.0-alfa.113: janelas de pagamento do mês no Comparativo SplitC (4 janelas, até 4 arquivos em cada)."""

import json

import pytest

from app.models import db
from app.v2 import com_escrita
from app.v2.com_tabelas import TABELAS

from .test_v2_comissoes import API, FRONT, _com_dados, _situacao, origem  # noqa: F401 (fixture)

MES = "2026-11"


@pytest.fixture
def tela(app, client, origem):  # noqa: F811
    _com_dados(app)
    _situacao(app, com_escrita.LIGADO)
    return client


def _linha(contrato, bruto=100):
    return {"contrato": contrato, "cliente": f"Cliente {contrato}", "bruto": bruto, "sigla": "AAA"}


def _envia(tela, janela, nome, *contratos, modo="adicionar"):
    corpo = {"mes": MES, "janela": janela, "arquivoNome": nome, "linhas": [_linha(c) for c in contratos], "modo": modo}
    return tela.post(f"{API}/splitc", json=corpo, headers=FRONT)


def _mes(tela):
    lista = tela.get(f"{API}/splitc").json
    return (lista[0], tela.get(f"{API}/splitc/{lista[0]['id']}").json) if lista else (None, None)


def _contratos(mes, **campos):
    return {x["contrato"]: x.get(next(iter(campos))) if campos else True for x in mes["linhas"]}


def _marca(tela, mes_id, chave):
    assert tela.put(f"{API}/splitc/{mes_id}/marcas", json={"chave": chave, "situacao": "confere"},
                    headers=FRONT).status_code == 200


def test_linha_so_falta_na_propria_janela(tela):
    _envia(tela, 1, "um.xlsx", "1", "2")
    r = _envia(tela, 2, "dois.xlsx", "2", "3").json
    assert (r["novas"], r["saiu"]) == (1, 0)  # a 1 é do dia 15: não tinha que vir no dia 20
    resumo, mes = _mes(tela)
    assert [(p["arquivoNome"], p["janela"]) for p in resumo["planilhas"]] == [("um.xlsx", 1), ("dois.xlsx", 2)]
    assert len(mes["linhas"]) == 3 and not any("ausente" in x for x in mes["linhas"])
    r = _envia(tela, 1, "tres.xlsx", "1").json
    assert (r["novas"], r["saiu"]) == (0, 1)
    assert {c for c, falta in _contratos(_mes(tela)[1], ausente=1).items() if falta} == {"2"}


def test_quatro_arquivos_por_janela(tela):
    for n in range(4):
        assert _envia(tela, 3, f"a{n}.xlsx", str(n + 1)).status_code == 200
    cheia = _envia(tela, 3, "a5.xlsx", "9")
    assert cheia.status_code == 409 and "já tem 4 arquivos" in cheia.json["erro"]
    assert _envia(tela, 4, "a5.xlsx", "9").status_code == 200
    for janela in (0, 5, "1", True, 1.5):
        assert _envia(tela, janela, "x.xlsx", "1").status_code == 400
    resumo, _ = _mes(tela)
    ultima = resumo["planilhas"][-1]["id"]
    mover = f"{API}/splitc/{resumo['id']}/planilhas/{ultima}"
    assert tela.put(mover, json={"janela": 3}, headers=FRONT).status_code == 409
    assert tela.put(mover, json={}, headers=FRONT).status_code == 400
    assert tela.put(mover, json={"janela": 2}, headers=FRONT).status_code == 200
    assert _mes(tela)[0]["planilhas"][-1]["janela"] == 2


def test_excluir_um_arquivo_mantem_o_resto(tela):
    _envia(tela, 1, "um.xlsx", "1", "2")
    _envia(tela, 2, "dois.xlsx", "2", "3")
    resumo, mes = _mes(tela)
    for chave in ("p0", "p1", "p2", "s:v1:0"):
        _marca(tela, mes["id"], chave)
    um, dois = (p["id"] for p in resumo["planilhas"])
    assert tela.delete(f"{API}/splitc/{mes['id']}/planilhas/outra", headers=FRONT).status_code == 404
    assert tela.delete(f"{API}/splitc/{mes['id']}/planilhas/{um}", headers=FRONT).json["mes"] is True
    resumo, mes = _mes(tela)
    assert _contratos(mes, entrou=1) == {"2": None, "3": "dois.xlsx"} and resumo["arquivoNome"] == "dois.xlsx"
    assert set(mes["marcas"]) == {"p0", "p1", "s:v1:0"}  # a classificação acompanha a linha
    assert tela.delete(f"{API}/splitc/{mes['id']}/planilhas/{dois}", headers=FRONT).json["mes"] is False
    assert _mes(tela) == (None, None)


def test_excluir_tira_o_aviso_de_que_nao_veio(tela):
    _envia(tela, 1, "um.xlsx", "1", "2")
    _envia(tela, 1, "parcial.xlsx", "1")
    resumo, mes = _mes(tela)
    assert _contratos(mes, ausente=1)["2"] == "parcial.xlsx"
    tela.delete(f"{API}/splitc/{mes['id']}/planilhas/{resumo['planilhas'][1]['id']}", headers=FRONT)
    assert _contratos(_mes(tela)[1], ausente=1) == {"1": None, "2": None}


def test_substituir_troca_so_a_janela(tela):
    _envia(tela, 1, "um.xlsx", "1")
    _envia(tela, 2, "dois.xlsx", "2")
    assert _envia(tela, 2, "certa.xlsx", "3", modo="substituir").status_code == 200
    resumo, mes = _mes(tela)
    assert [p["arquivoNome"] for p in resumo["planilhas"]] == ["um.xlsx", "certa.xlsx"]
    assert set(_contratos(mes)) == {"1", "3"}


def test_planilhas_de_antes_das_janelas(app, tela):
    """As linhas gravadas antes não dizem em que planilha vieram: sai pela planilha em que entraram."""
    _envia(tela, None, "um.xlsx", "1", "2")
    _envia(tela, None, "dois.xlsx", "2", "3")
    with app.app_context():
        t = TABELAS["splitc_meses"]
        linhas = json.loads(db.session.execute(t.select()).mappings().one()["linhas"])
        for linha in linhas:
            linha.pop("pls")
        db.session.execute(t.update().values(linhas=json.dumps(linhas)))
        db.session.commit()
    resumo, mes = _mes(tela)
    um, dois = (p["id"] for p in resumo["planilhas"])
    assert [p["janela"] for p in resumo["planilhas"]] == [None, None]
    assert _contratos(mes, pls=1) == {"1": [um], "2": [um, dois], "3": [dois]}
    tela.put(f"{API}/splitc/{mes['id']}/planilhas/{um}", json={"janela": 1}, headers=FRONT)
    assert _envia(tela, 2, "tres.xlsx", "4").json["saiu"] == 0
    tela.delete(f"{API}/splitc/{mes['id']}/planilhas/{dois}", headers=FRONT)
    assert set(_contratos(_mes(tela)[1])) == {"1", "2", "4"}


def test_so_administrador_exclui_arquivo(app, client, origem):  # noqa: F811
    _com_dados(app, papel="operador")
    _situacao(app, com_escrita.LIGADO)
    _envia(client, 1, "um.xlsx", "1")
    resumo, _ = _mes(client)
    alvo = f"{API}/splitc/{resumo['id']}/planilhas/{resumo['planilhas'][0]['id']}"
    assert client.delete(alvo, headers=FRONT).status_code == 403
    assert client.put(alvo, json={"janela": 2}, headers=FRONT).status_code == 200

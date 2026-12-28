"""2.0.0-alfa.120: nota de faturamento em Pagamento realizado marca as parcelas dela como Pago."""

import pytest

from app.v2 import com_escrita

from .test_v2_comissoes import API, FRONT, _com_dados, _situacao, origem  # noqa: F401


@pytest.fixture
def tela(app, client, origem):  # noqa: F811
    _com_dados(app, "operador")
    _situacao(app, com_escrita.LIGADO)
    return client


def _etapa(tela, etapa, *parcelas, nota="n1"):
    corpo = {"solicitacao": etapa, "parcelas": [dict(zip(("vendaId", "idx", "mes"), p)) for p in parcelas]}
    return tela.patch(f"{API}/notas/{nota}/solicitacao", json=corpo, headers=FRONT)


def _estado(tela):
    d = tela.get(f"{API}/dados").json
    return (next(n for n in d["notas"] if n["id"] == "n1")["solicitacao"],
            {(v["id"], i): p["status"] for v in d["vendas"] for i, p in enumerate(v["parcelas"])})


ANTES = {("v1", 0): "pendente", ("v1", 1): "pendente", ("v2", 0): "nao_pago"}


def test_marca_so_as_parcelas_da_nota(tela):
    r = _etapa(tela, "pag_realizado", ("v1", 0, "2026-11"))
    assert (r.status_code, r.json["pagas"]) == (200, 1)
    assert _estado(tela) == ("pag_realizado", {**ANTES, ("v1", 0): "pago"})
    parcela = next(v for v in tela.get(f"{API}/dados").json["vendas"] if v["id"] == "v1")["parcelas"][0]
    assert parcela["pago"] and parcela["pagoEm"]
    # de novo: a que já está paga não conta; voltar a etapa não desfaz a parcela
    r = _etapa(tela, "pag_realizado", ("v1", 0, "2026-11")).json
    assert (r["pagas"], r["preenchidas"]) == (0, 0)
    assert _etapa(tela, "pag_solicitado").status_code == 200
    assert _estado(tela) == ("pag_solicitado", {**ANTES, ("v1", 0): "pago"})


@pytest.mark.parametrize("etapa, parcelas, status", [
    ("pag_realizado", [("v1", 0, "2026-11"), ("v2", 0, "2026-12")], 400),  # v2 é de outra unidade
    ("pag_realizado", [("v1", 0, "2026-11"), ("v1", 1, "2026-11")], 409),  # o mês mudou desde que a tela abriu
    ("pag_realizado", [("v1", 5, "2026-11")], 409),
    ("pag_solicitado", [("v1", 0, "2026-11")], 400),
])
def test_com_erro_nada_muda(tela, etapa, parcelas, status):
    antes = _estado(tela)
    assert _etapa(tela, etapa, *parcelas).status_code == status
    assert _estado(tela) == antes and antes[1] == ANTES


def test_sem_parcelas_muda_so_a_etapa(tela):
    assert _etapa(tela, "pag_realizado").json["pagas"] == 0
    assert _estado(tela) == ("pag_realizado", ANTES)


def _recebidas(tela):
    v1 = next(v for v in tela.get(f"{API}/dados").json["vendas"] if v["id"] == "v1")
    return [p["recebida"] for p in v1["parcelas"]]


def test_preenche_a_comissao_recebida_so_onde_esta_vazia(tela):
    r = _etapa(tela, "pag_realizado", ("v1", 0, "2026-11"))
    assert r.json["preenchidas"] == 1
    assert _recebidas(tela) == [51.36, None]  # 79,01 x 65%, como na tela; a parcela de fora da nota segue vazia


def test_comissao_digitada_nao_muda_e_a_paga_vazia_e_preenchida(tela):
    # a fixture numera as parcelas a partir de 1
    for ordem, corpo in ((1, {"recebida": 40}), (2, {"status": "pago"})):
        assert tela.patch(f"{API}/parcelas/v1/{ordem}", json=corpo, headers=FRONT).status_code == 200
    r = _etapa(tela, "pag_realizado", ("v1", 0, "2026-11"), ("v1", 1, "2026-12")).json
    assert (r["pagas"], r["preenchidas"]) == (1, 1)
    assert _recebidas(tela) == [40, 51.36]

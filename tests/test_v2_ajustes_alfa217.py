"""2.0.0-alfa.217: no Pagamento, forma parcelada pede a quantidade de parcelas e mostra o valor de cada uma."""

import pytest

from app.v2 import pagamento

from .test_v2_ajustes_alfa99 import _scene
from .test_v2_ajustes_alfa205 import TUDO, _dados, _salvar, _secao
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


@pytest.mark.parametrize("valor,n,forma,texto", [
    ("45000.00", "12", "Crédito parcelado (recorrência)", "12x de R$ 3.750,00"),
    ("1000.00", "3", "Crédito parcelado (limite)", "2x de R$ 333,33 e a última de R$ 333,34"),
    ("1000.00", "3", "Boleto parcelado (gradativo)", "Em média R$ 333,33 por parcela"),
    ("1000.00", "3", "Pix à vista", ""), ("", "3", "Crédito parcelado (limite)", ""), ("1000.00", "", "Crédito parcelado (limite)", "")])
def test_valor_de_cada_parcela(valor, n, forma, texto):
    assert pagamento.por_parcela(valor, n, forma) == texto


def test_parcelas_na_entrada_e_no_restante(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    tudo = dict(TUDO, pag_negociado_valor="R$ 60.000,00", pag_entrada_forma="Crédito parcelado (limite)", pag_entrada_parcelas="5",
                pag_restante_forma="Crédito parcelado (recorrência)", pag_restante_parcelas="24")
    view = _secao(_salvar(closer, lead_id, **tudo)).split("<form")[0]
    assert "Preenchido" in view and "5x de R$ 2.500,00" in view and "23x R$ 1.979,16 + 1x R$ 1.979,32" in view
    assert "Incompleto" in _secao(_salvar(closer, lead_id, **dict(tudo, pag_entrada_parcelas=""))).split("<form")[0]
    gradativo = _secao(_salvar(closer, lead_id, **dict(tudo, pag_restante_forma="Boleto parcelado (gradativo)"))).split("<form")[0]
    assert "24x, média de R$ 1.979,17" in gradativo
    # à vista, a quantidade não fica
    _salvar(closer, lead_id, **dict(tudo, pag_entrada_forma="Pix à vista"))
    assert not _dados(app, lead_id).get("pag_entrada_parcelas") and _dados(app, lead_id)["pag_restante_parcelas"] == "24"
    for fora in ("1", "25", "x"):
        assert "escolha uma das opções" in _salvar(closer, lead_id, **dict(tudo, pag_restante_parcelas=fora))

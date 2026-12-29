"""2.0.0-alfa.216: no Pagamento, o valor restante é o negociado menos a entrada."""

import re

import pytest

from .conftest import login
from .test_v2_ajustes_alfa99 import _scene
from .test_v2_ajustes_alfa205 import TUDO, _dados, _salvar, _secao
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


@pytest.mark.parametrize("muda,restante", [
    ({}, "1047499.90"),  # o que veio digitado no restante não vale
    ({"pag_entrada": "Não"}, "1059999.90"),
    ({"pag_entrada_valor": ""}, None),
    ({"pag_entrada": ""}, None),
    ({"pag_negociado_valor": ""}, "5.00"),  # sem o negociado, vale o digitado
])
def test_restante_calculado(app, r2, muda, restante):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _salvar(closer, lead_id, **{**TUDO, "pag_restante_valor": "R$ 5,00", **muda})
    assert _dados(app, lead_id).get("pag_restante_valor") == restante


def test_entrada_maior_que_o_negociado(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    page = _salvar(closer, lead_id, **dict(TUDO, pag_negociado_valor="R$ 100,00"))
    assert "não pode ser maior que o valor negociado" in page and not _dados(app, lead_id)


def test_entrada_que_paga_tudo(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    view = _secao(_salvar(closer, lead_id, **dict(TUDO, pag_negociado_valor="R$ 12.500,00"))).split("<form")[0]
    assert "Preenchido" in view and "R$ 0,00" in view and "gradativo" not in view
    assert "pag_restante_forma" not in _dados(app, lead_id)


def test_funcoes_em_ordem_alfabetica(app):
    page = login(app, "admin").get("/v2/configuracoes/usuarios").get_data(as_text=True)
    lista = page.split('<select name="cargo" data-list>')[1].split("</select>")[0]
    assert re.findall(r">([^<]+)</option>", lista) == [
        "Acelerador", "Closer", "Consultor estratégico", "Gestor comercial", "Implantador", "SDR", "Usuário"]
    assert re.search(r'value="usuario" selected', lista)

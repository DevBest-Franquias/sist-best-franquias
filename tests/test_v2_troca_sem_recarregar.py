"""2.0.0-alfa.147: metas e bases são trocadas no lugar depois de um envio (v2.js). Um script solto no fim da página só não
obriga a recarregar quando está marcado com data-swap; tela nova com script sem a marca volta a recarregar."""

import re

import pytest

from .conftest import login

SCREENS = ["/v2/gestao/metas", "/v2/crm/bases", "/v2/comercial/bases/", "/v2/comercial/metas"]


@pytest.mark.parametrize("url", SCREENS)
def test_scripts_da_tela_sao_marcados(app, url):
    html = login(app, "admin").get(url).get_data(as_text=True)
    end = html.split('id="v2-fim"')
    assert len(end) == 2
    scripts = re.findall(r"<script[^>]*>", end[1])
    assert scripts and all("data-swap" in s for s in scripts)


def test_metas_guardam_o_que_nao_foi_salvo(app):
    html = login(app, "admin").get("/v2/gestao/metas").get_data(as_text=True)
    assert html.count("data-goals data-keep") == 2  # um formulário por time

"""2.0.0-alfa.233: Novo KPI e Nova meta só em Definir metas; as abas embaixo do título."""


def test_botoes_so_em_definir_metas(client):
    acompanhar = client.get("/v2/gestao/metas").get_data(as_text=True)
    definir = client.get("/v2/gestao/metas?ver=definir").get_data(as_text=True)
    for button in ("Novo KPI</a>", "Nova meta</a>"):
        assert button in definir and button not in acompanhar
    assert "Criar meta" not in acompanhar and "/v2/gestao/metas/nova" not in acompanhar  # 2.0.0-alfa.234
    assert "Nenhuma meta de" in client.get("/v2/gestao/metas?area=sdr").get_data(as_text=True)
    assert acompanhar.count("Definir metas</a>") == 1  # só a aba
    for page in (acompanhar, definir, client.get("/v2/gestao/simulador").get_data(as_text=True)):
        assert page.index("<h1>Metas e KPI’s</h1>") < page.index('class="kp-tabs"') < page.index(">Acompanhar<")

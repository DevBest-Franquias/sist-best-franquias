"""2.0.0-alfa.117: arte de produtos e fornecedores (baixar na Regra de comissões, trocar em Configurações → Arte)."""

import io

import pytest

from app.v2 import cof_arquivos, com_escrita

from .test_v2_comissoes import API, FRONT, _com_dados, _situacao, origem  # noqa: F401


@pytest.fixture
def bucket(monkeypatch):
    guardado = {}
    monkeypatch.setattr(cof_arquivos, "save", lambda k, b, t, origem="cof": guardado.update({k: b}))
    monkeypatch.setattr(cof_arquivos, "read", lambda k, origem="cof": guardado[k])
    monkeypatch.setattr(cof_arquivos, "delete", lambda k, origem="cof": guardado.pop(k))
    return guardado


def _subir(client, nome="arte.pdf", corpo=b"%PDF-1"):
    return client.post(f"{API}/arquivos", data={"arquivo": (io.BytesIO(corpo), nome)}, headers=FRONT).json["id"]


def _arte(client):
    return client.get(f"{API}/dados").json["config"].get("arte")


def _por(client, id_):
    return client.put(f"{API}/arte", json={"arquivoId": id_}, headers=FRONT)


def test_enviar_baixar_trocar_e_excluir(app, client, origem, bucket):  # noqa: F811
    _com_dados(app, "admin")
    _situacao(app, com_escrita.LIGADO)
    assert _arte(client) is None
    um = _subir(client)
    assert _por(client, um).status_code == 200
    assert _arte(client)["nome"] == "arte.pdf"
    baixado = client.get(f"{API}/arquivos/{um}?baixar=1")
    assert baixado.data == b"%PDF-1" and baixado.headers["Content-Disposition"].startswith("attachment")
    # trocar: o anterior sai do bucket e o botão passa a baixar o novo; mandar o mesmo de novo não apaga nada
    dois = _subir(client, "nova.png", b"png")
    assert _por(client, dois).status_code == _por(client, dois).status_code == 200
    assert _arte(client)["id"] == dois and list(bucket.values()) == [b"png"]
    assert client.get(f"{API}/arquivos/{um}").status_code == 404
    # salvar a franqueadora não mexe na arte
    client.put(f"{API}/config", json={"franqueadora": {"nome": "Best", "cnpj": "11.222.333/0001-81"}}, headers=FRONT)
    assert _arte(client)["id"] == dois
    assert _por(client, None).status_code == 200
    assert _arte(client) is None and bucket == {}


def test_so_pdf_ou_imagem_da_propria_pessoa(app, client, origem, bucket, monkeypatch):  # noqa: F811
    for nome in ("COM_R2_ACCOUNT_ID", "COM_R2_ACCESS_KEY_ID", "COM_R2_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(nome, "x")
    _com_dados(app, "admin")
    _situacao(app, com_escrita.LIGADO)
    assert _por(client, _subir(client, "p.xlsx")).status_code == 400
    assert _por(client, "a1").status_code == 400  # arquivo de outra pessoa
    assert _arte(client) is None

    def envio(mb, tipo="application/pdf"):
        return client.post(f"{API}/arte/envio", json={"nome": "g", "tipo": tipo, "tamanho": mb * 1024 * 1024}, headers=FRONT)

    assert envio(40).status_code == 200
    assert envio(51).json["erro"] == "O arquivo passa de 50 MB."
    assert envio(1, "text/csv").status_code == 415


def test_operador_nao_troca(app, client, origem, bucket):  # noqa: F811
    _com_dados(app, "operador")
    _situacao(app, com_escrita.LIGADO)
    assert _por(client, _subir(client)).status_code == 403
    assert client.post(f"{API}/arte/envio", json={}, headers=FRONT).status_code == 403

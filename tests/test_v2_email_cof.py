"""Envio do e-mail da COF pelo Microsoft Graph: desligado até ter as chaves, passar no teste e o master ligar."""

import io
import json
import urllib.error

import pytest

from app.models import User, db
from app.v2 import cof_publico, email_envio
from app.v2.cof_models import V2CofEnvio, V2CofEvento

from .conftest import login
from .test_v2 import make_master
from .test_v2_cof_contratos import ENVIO_ID, _seed

ROTA = f"/v2/cof/envios/{ENVIO_ID}/email"
QUADRO = "/v2/configuracoes/dados/cof/email"


@pytest.fixture
def microsoft(monkeypatch):
    """Microsoft de mentira: guarda o que foi enviado; "erro" faz o envio falhar."""
    for nome in email_envio.ENV:
        monkeypatch.setenv(nome, f"valor-{nome.lower()}")
    monkeypatch.delenv("MAIL_SENDER", raising=False)
    email_envio._token.update(valor=None, ate=0, de=None)
    caixa = {"enviados": [], "tokens": 0, "erro": None, "erro_token": None}

    def abrir(url, corpo, cabecalhos):
        if "login.microsoftonline.com" in url:
            if caixa["erro_token"]:
                raise caixa["erro_token"]
            caixa["tokens"] += 1
            return b'{"access_token": "tok", "expires_in": 3600}'
        assert url == "https://graph.microsoft.com/v1.0/users/cof@bestfranquias.com.br/sendMail"
        assert cabecalhos["Authorization"] == "Bearer tok"
        if caixa["erro"]:
            raise caixa["erro"]
        caixa["enviados"].append(json.loads(corpo)["message"])
        return b""

    monkeypatch.setattr(email_envio, "_abrir", abrir)
    yield caixa
    email_envio._token.update(valor=None, ate=0, de=None)


def _http(codigo, corpo):
    return urllib.error.HTTPError("https://x", codigo, "", {}, io.BytesIO(json.dumps(corpo).encode()))


def _preparar(app, respostas=False):
    _seed(app, respostas)
    make_master(app)
    with app.app_context():
        cof_publico.ligar(True)
        db.session.commit()


def _com_email(app):
    with app.app_context():
        User.query.filter_by(username="admin").one().email = "master@exemplo.com.br"
        db.session.commit()


def _eventos(app):
    with app.app_context():
        return [(e.tipo, e.detalhe) for e in V2CofEvento.query.filter_by(envio_id=ENVIO_ID).order_by(V2CofEvento.criado_em)]


def test_sem_chaves_fica_desligado(app, monkeypatch):
    for nome in email_envio.ENV:
        monkeypatch.delenv(nome, raising=False)
    _preparar(app)
    admin = login(app, "admin")
    tela = admin.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert "Falta AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET" in tela
    admin.post(QUADRO, data={"acao": "ligar"})
    assert "Enviar por e-mail" not in admin.get(f"/v2/cof/envios/{ENVIO_ID}/gerada").get_data(as_text=True)
    assert admin.post(ROTA).status_code == 404


def test_testar_ligar_e_enviar(app, microsoft):
    _preparar(app)
    closer, admin = login(app, "closer"), login(app, "admin")
    _com_email(app)
    assert closer.post(QUADRO, data={"acao": "testar"}).status_code in (302, 403, 404) and not microsoft["enviados"]
    assert "antes de ligar" in admin.post(QUADRO, data={"acao": "ligar"}, follow_redirects=True).get_data(as_text=True)
    assert closer.post(ROTA).status_code == 404

    admin.post(QUADRO, data={"acao": "testar"})
    teste = microsoft["enviados"].pop()
    assert teste["toRecipients"][0]["emailAddress"]["address"] == "master@exemplo.com.br"
    assert teste["subject"].startswith("[Teste] ")
    assert closer.post(ROTA).status_code == 404  # testado, mas ainda não ligado
    admin.post(QUADRO, data={"acao": "ligar"})

    assert "Enviar por e-mail" in closer.get(f"/v2/cof/envios/{ENVIO_ID}/gerada").get_data(as_text=True)
    window = closer.get(f"/v2/cof/envios/{ENVIO_ID}/gerada").get_data(as_text=True).split("data-modal-body")[1]
    assert "Enviar por e-mail" in window
    # 2.0.0-alfa.182: sem os endereços na tela nem a escolha do WhatsApp; Ver a COF abre em outra guia
    assert "<input readonly" not in window and "data-wa-where" not in window and "Agora mande o link" not in window
    assert "Copiar link da COF" in window and "Link do formulário" not in window and "data-wa-app" in window
    assert f'href="/v2/cof/envios/{ENVIO_ID}/pdf" target="_blank"' in window and "Ver a COF" in window
    assert "E-mail enviado para paula@exemplo.com.br" in closer.post(ROTA, follow_redirects=True).get_data(as_text=True)
    (msg,) = microsoft["enviados"]
    assert msg["toRecipients"] == [{"emailAddress": {"address": "paula@exemplo.com.br", "name": "Paula Lima Souza"}}]
    assert msg["body"]["contentType"] == "HTML" and ">Acessar a minha COF</a>" in msg["body"]["content"]
    assert "Closer" in msg["body"]["content"] and microsoft["tokens"] == 1  # assina quem enviou; o token é reaproveitado
    # clicar de novo logo em seguida não manda outro
    assert "acabou de ser enviado" in closer.post(ROTA, follow_redirects=True).get_data(as_text=True)
    assert len(microsoft["enviados"]) == 1
    assert _eventos(app) == [("email_enviado", "Para paula@exemplo.com.br, por cof@bestfranquias.com.br.")]
    with app.app_context():
        from datetime import timedelta
        V2CofEvento.query.one().criado_em -= timedelta(minutes=5)
        db.session.commit()
    assert "Reenviar por e-mail" in closer.get(f"/v2/cof/envios/{ENVIO_ID}/gerada").get_data(as_text=True)
    closer.post(ROTA)
    assert [t for t, _ in _eventos(app)] == ["email_enviado", "reenviado"]

    admin.post(QUADRO, data={"acao": "desligar"})
    assert closer.post(ROTA).status_code == 404


def test_falhas(app, microsoft, monkeypatch):
    _preparar(app)
    with app.app_context():
        email_envio.marcar_testado()
        email_envio.ligar(True)
        db.session.commit()
    closer = login(app, "closer")
    casos = [(_http(403, {"error": {"code": "ErrorAccessDenied", "message": "segredo interno"}}), "não tem permissão"),
             (_http(404, {"error": {"code": "ErrorInvalidUser"}}), "não achou a caixa"),
             (TimeoutError(), "pode ter saído"), (_http(503, {}), "Itens enviados")]
    for erro, aviso in casos:
        microsoft["erro"] = erro
        tela = closer.post(ROTA, follow_redirects=True).get_data(as_text=True)
        assert aviso in tela and "segredo interno" not in tela
    microsoft["erro"] = None
    email_envio._token["valor"] = None
    microsoft["erro_token"] = _http(401, {"error": "invalid_client", "error_description": "AADSTS7000222: expirou"})
    assert "errado ou vencido" in closer.post(ROTA, follow_redirects=True).get_data(as_text=True)
    assert [t for t, _ in _eventos(app)] == ["falha"] * 5 and not microsoft["enviados"]
    with app.app_context():
        assert db.session.get(V2CofEnvio, ENVIO_ID).status == "enviado"
        monkeypatch.setenv("MAIL_SENDER", "outra@bestfranquias.com.br")
        assert not email_envio.ativo()  # trocou a caixa: precisa testar de novo

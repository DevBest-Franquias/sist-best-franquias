"""Envio de e-mail pela caixa da COF (cof@bestfranquias.com.br), pelo Microsoft Graph. Sem SMTP.

Mesmo caminho previsto no envio-cof (src/lib/mail.ts): o aplicativo registrado no Microsoft Entra pega um token com o
próprio segredo e manda por /users/{caixa}/sendMail; a mensagem fica em Itens enviados da caixa.

Três passos para funcionar (Configurações → Dados e integrações → E-mail da COF):
1. as variáveis na Vercel (ENV abaixo; passo a passo no README);
2. o e-mail de teste, que vai só para o próprio admin master;
3. ligar (AppSetting v2.email_cof), que mostra o botão Enviar por e-mail para o time. Desligar é na hora, sem deploy.

Os erros mostrados na tela são os daqui, nunca a resposta da Microsoft; o código dela vai para o log.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

from ..models import AppSetting

log = logging.getLogger(__name__)

ENV = ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET")
CAIXA_PADRAO = "cof@bestfranquias.com.br"
CHAVE = "v2.email_cof"
TESTADO = "v2.email_cof_teste"  # impressão da configuração que passou no teste
TIMEOUT = 15
_token = {"valor": None, "ate": 0.0, "de": None}


class ErroEmail(Exception):
    """Mensagem pronta para a tela. incerto: a Microsoft pode ter enviado mesmo assim."""

    def __init__(self, mensagem: str, incerto: bool = False):
        super().__init__(mensagem)
        self.incerto = incerto


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def caixa() -> str:
    return _env("MAIL_SENDER") or CAIXA_PADRAO


def faltando() -> list[str]:
    return [nome for nome in ENV if not _env(nome)]


def _configuracao() -> str:
    """Muda quando troca o aplicativo ou a caixa: o teste antigo deixa de valer. Não leva o segredo."""
    return "|".join((_env("AZURE_TENANT_ID"), _env("AZURE_CLIENT_ID"), caixa()))


def testado() -> bool:
    return not faltando() and AppSetting.get(TESTADO) == _configuracao()


def ativo() -> bool:
    return testado() and AppSetting.get(CHAVE) == "ligado"


def ligar(sim: bool) -> None:
    AppSetting.put(CHAVE, "ligado" if sim else None)


def marcar_testado() -> None:
    AppSetting.put(TESTADO, _configuracao())


def _abrir(url: str, corpo: bytes, cabecalhos: dict) -> bytes:
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    with urllib.request.urlopen(pedido, timeout=TIMEOUT) as resposta:
        return resposta.read()


def _codigo(exc: urllib.error.HTTPError) -> str:
    """Só o código do erro da Microsoft (ex.: ErrorAccessDenied, AADSTS7000215), sem o texto."""
    try:
        dados = json.loads(exc.read() or b"{}")
    except (ValueError, OSError):
        return ""
    erro = dados.get("error")
    if isinstance(erro, dict):
        return str(erro.get("code") or "")[:80]
    achado = re.search(r"AADSTS\d+", str(dados.get("error_description") or ""))
    return achado[0] if achado else str(erro or "")[:80]


def _pegar_token() -> str:
    if _token["valor"] and _token["de"] == (_configuracao(), _env("AZURE_CLIENT_SECRET")) and _token["ate"] > time.time() + 60:
        return _token["valor"]
    url = f"https://login.microsoftonline.com/{quote(_env('AZURE_TENANT_ID'), safe='')}/oauth2/v2.0/token"
    corpo = urlencode({"client_id": _env("AZURE_CLIENT_ID"), "client_secret": _env("AZURE_CLIENT_SECRET"),
                       "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"}).encode()
    try:
        dados = json.loads(_abrir(url, corpo, {"Content-Type": "application/x-www-form-urlencoded"}))
        valor = dados["access_token"]
    except urllib.error.HTTPError as exc:
        codigo = _codigo(exc)
        log.warning("E-mail da COF: token recusado (%s %s)", exc.code, codigo)
        if codigo in ("AADSTS7000215", "AADSTS7000222"):
            raise ErroEmail("A Microsoft recusou o segredo do aplicativo (errado ou vencido). Confira "
                            "AZURE_CLIENT_SECRET: vale o Valor do segredo, não o ID.") from exc
        raise ErroEmail("A Microsoft não reconheceu o aplicativo. Confira AZURE_TENANT_ID e AZURE_CLIENT_ID"
                        f"{f' (código {codigo})' if codigo else ''}.") from exc
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("E-mail da COF: sem token (%s)", type(exc).__name__)
        raise ErroEmail("Não foi possível falar com a Microsoft agora. Nada foi enviado; tente de novo.") from exc
    _token.update(valor=valor, ate=time.time() + int(dados.get("expires_in") or 0),
                  de=(_configuracao(), _env("AZURE_CLIENT_SECRET")))
    return valor


def enviar(para: str, nome: str, assunto: str, html: str) -> None:
    """Manda um e-mail HTML pela caixa da COF. Volta sem erro quando a Microsoft aceita a mensagem para envio (a entrega
    ao destinatário não é confirmada). Não tenta de novo sozinho, para nunca mandar duas vezes."""
    if faltando():
        raise ErroEmail("O e-mail da COF ainda não está configurado.")
    token = _pegar_token()
    corpo = json.dumps({"message": {
        "subject": assunto, "body": {"contentType": "HTML", "content": html},
        "toRecipients": [{"emailAddress": {"address": para, "name": nome}}]}, "saveToSentItems": True}).encode()
    try:
        _abrir(f"https://graph.microsoft.com/v1.0/users/{quote(caixa(), safe='@')}/sendMail", corpo,
               {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    except urllib.error.HTTPError as exc:
        codigo = _codigo(exc)
        log.warning("E-mail da COF: envio recusado (%s %s)", exc.code, codigo)
        if exc.code in (401, 403):
            _token["valor"] = None  # a permissão pode ter acabado de mudar: o próximo pede um token novo
            raise ErroEmail(f"O aplicativo não tem permissão para enviar por {caixa()}. Permissão nova pode levar até 2 "
                            "horas para valer.") from exc
        if exc.code == 404:
            raise ErroEmail(f"A Microsoft não achou a caixa {caixa()}. Confira se ela existe no Microsoft 365.") from exc
        if exc.code == 429:
            raise ErroEmail("A Microsoft pediu para esperar (muitos envios seguidos). Tente em alguns minutos.") from exc
        if exc.code >= 500:
            raise ErroEmail("A Microsoft falhou no meio do envio. Antes de reenviar, veja os Itens enviados de "
                            f"{caixa()}.", incerto=True) from exc
        raise ErroEmail(f"A Microsoft recusou o e-mail{f' (código {codigo})' if codigo else ''}.") from exc
    except OSError as exc:
        log.warning("E-mail da COF: sem resposta no envio (%s)", type(exc).__name__)
        raise ErroEmail("A Microsoft não respondeu a tempo e o e-mail pode ter saído. Antes de reenviar, veja os Itens "
                        f"enviados de {caixa()}.", incerto=True) from exc

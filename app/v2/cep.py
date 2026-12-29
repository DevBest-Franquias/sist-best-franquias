"""Endereço pelo CEP (2.0.0-alfa.213), para o formulário de qualificação. Quem pergunta é o servidor, e só o CEP sai daqui:
o serviço não vê quem está preenchendo. ViaCEP primeiro; fora do ar, BrasilAPI."""

import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger(__name__)
TIMEOUT = 4
SERVICOS = [
    ("https://viacep.com.br/ws/{}/json/", {"logradouro": "logradouro", "bairro": "bairro", "cidade": "localidade", "uf": "uf"}),
    ("https://brasilapi.com.br/api/cep/v1/{}", {"logradouro": "street", "bairro": "neighborhood", "cidade": "city", "uf": "state"}),
]
_guardados: dict[str, dict] = {}


class Indisponivel(Exception):
    """Nenhum serviço respondeu: a pessoa preenche à mão."""


def _ler(url: str) -> dict | None:
    """A resposta do serviço, ou None quando ele diz que o CEP não existe."""
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = json.loads(response.read(20000))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return None if not isinstance(data, dict) or data.get("erro") else data


def buscar(cep: str) -> dict | None:
    """{"logradouro", "bairro", "cidade", "uf"} do CEP (8 números), ou None se ele não existe. CEP geral de cidade pequena vem
    sem logradouro e sem bairro."""
    if cep in _guardados:
        return _guardados[cep]
    for url, nomes in SERVICOS:
        try:
            data = _ler(url.format(cep))
        except (OSError, ValueError) as exc:
            log.warning("CEP: serviço sem resposta (%s)", type(exc).__name__)
            continue
        if data is None:
            return None
        found = {parte: str(data.get(nome) or "").strip()[:200] for parte, nome in nomes.items()}
        if len(_guardados) > 2000:
            _guardados.clear()
        _guardados[cep] = found
        return found
    raise Indisponivel

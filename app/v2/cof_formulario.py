"""Formulário de qualificação da COF: leitura das respostas enviadas pelo candidato, limpeza e validação.

Mesmas regras do envio-cof (src/lib/qualificacao-core.ts), para as respostas gravadas aqui terem o mesmo formato das
que vieram de lá: texto, lista (caixas de seleção) ou endereço em partes; CPF, telefone e CEP só com os números.
"""

from __future__ import annotations

import re
from datetime import date

from .cof_telas import _visivel, digits

LIMITE_CURTO = 500
LIMITE_LONGO = 5000

# o CEP vem primeiro: ele preenche o resto (2.0.0-alfa.213)
PARTES_ENDERECO = [
    {"chave": "cep", "rotulo": "CEP", "dica": "00000-000", "obrigatoria": True, "auto": "postal-code"},
    {"chave": "logradouro", "rotulo": "Logradouro", "dica": "Rua, avenida...", "obrigatoria": True,
     "auto": "address-line1"},
    {"chave": "numero", "rotulo": "Número", "dica": "", "obrigatoria": True, "auto": "off"},
    {"chave": "complemento", "rotulo": "Complemento", "dica": "Apto, bloco, sala...", "obrigatoria": False,
     "auto": "address-line2"},
    {"chave": "bairro", "rotulo": "Bairro", "dica": "", "obrigatoria": True, "auto": "off"},
    {"chave": "cidade", "rotulo": "Cidade", "dica": "", "obrigatoria": True, "auto": "address-level2"},
    {"chave": "uf", "rotulo": "UF", "dica": "", "obrigatoria": True, "auto": "address-level1"},
]
UFS = ["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
       "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]
COM_OPCOES = {"escolha_unica", "caixas_selecao", "lista_suspensa"}


def perguntas(estrutura: dict) -> list[dict]:
    return [p for s in estrutura.get("secoes") or [] for p in s.get("perguntas") or []]


def mapa(estrutura: dict) -> dict:
    return {p["id"]: p for p in perguntas(estrutura)}


def visivel(pergunta: dict, respostas: dict, por_id: dict) -> bool:
    return _visivel(pergunta, respostas, por_id)


def respondida(value) -> bool:
    if isinstance(value, dict):
        return any(isinstance(v, str) and v.strip() for v in value.values())
    if isinstance(value, list):
        return bool(value)
    return isinstance(value, str) and value.strip() != ""


def campo(pergunta_id: str, parte: str | None = None) -> str:
    """Nome do campo no formulário HTML."""
    return f"q-{pergunta_id}" + (f"-{parte}" if parte else "")


def do_formulario(estrutura: dict, form) -> dict:
    """Respostas brutas a partir do formulário enviado (request.form)."""
    bruto = {}
    for p in perguntas(estrutura):
        if p.get("tipo") == "endereco":
            bruto[p["id"]] = {x["chave"]: form.get(campo(p["id"], x["chave"]), "") for x in PARTES_ENDERECO}
        elif p.get("tipo") == "caixas_selecao":
            bruto[p["id"]] = form.getlist(campo(p["id"]))
        elif campo(p["id"]) in form:
            bruto[p["id"]] = form.get(campo(p["id"]))
    return bruto


def _normalizar(p: dict, bruto):
    tipo = p.get("tipo")
    if tipo == "endereco":
        if not isinstance(bruto, dict):
            return None
        e = {}
        for x in PARTES_ENDERECO:
            v = bruto.get(x["chave"])
            if not isinstance(v, str):
                continue
            t = re.sub(r"\s+", " ", v).strip()
            if x["chave"] == "cep":
                t = digits(t)
            if x["chave"] == "uf":
                t = t.upper()
            if t:
                e[x["chave"]] = t
        return e
    if tipo == "caixas_selecao":
        if not isinstance(bruto, list):
            return None
        marcadas = {x for x in bruto if isinstance(x, str)}
        opcoes = p.get("opcoes") or []
        return [o for o in opcoes if o in marcadas] + [o for o in marcadas if o not in opcoes]
    if not isinstance(bruto, str):
        return None
    t = bruto.replace("\r\n", "\n").strip() if tipo == "texto_longo" else re.sub(r"\s+", " ", bruto).strip()
    if tipo in ("cpf", "telefone"):
        return digits(t)
    if tipo == "email":
        return t.lower()
    return t


def limpar(estrutura: dict, bruto: dict) -> dict:
    """Só as perguntas conhecidas e visíveis, sem valores vazios."""
    respostas = {}
    for p in perguntas(estrutura):
        if p["id"] not in bruto:
            continue
        v = _normalizar(p, bruto[p["id"]])
        if v is not None and respondida(v):
            respostas[p["id"]] = v
    por_id = mapa(estrutura)
    for p in perguntas(estrutura):  # na ordem do formulário, para cadeias de condições
        if p["id"] in respostas and not visivel(p, respostas, por_id):
            del respostas[p["id"]]
    return respostas


def cpf_valido(value: str) -> bool:
    d = digits(value)
    if len(d) != 11 or d == d[0] * 11:
        return False

    def dv(n: int) -> int:
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11
        return 0 if r == 10 else r

    return dv(9) == int(d[9]) and dv(10) == int(d[10])


def _data_valida(value: str) -> bool:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value)
    if not m:
        return False
    try:
        d = date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return False
    return 1900 <= d.year <= 2100


def _juntar(itens: list[str]) -> str:
    return f"{', '.join(itens[:-1])} e {itens[-1]}" if len(itens) > 1 else (itens[0] if itens else "")


def _erro(p: dict, v) -> str | None:
    tipo, opcoes = p.get("tipo"), p.get("opcoes") or []
    if tipo == "texto_curto":
        return None if isinstance(v, str) and len(v) <= LIMITE_CURTO else f"Use no máximo {LIMITE_CURTO} caracteres."
    if tipo == "texto_longo":
        return None if isinstance(v, str) and len(v) <= LIMITE_LONGO else f"Use no máximo {LIMITE_LONGO} caracteres."
    if tipo in ("escolha_unica", "lista_suspensa"):
        return None if v in opcoes else "Escolha uma das opções."
    if tipo == "caixas_selecao":
        return None if isinstance(v, list) and all(o in opcoes for o in v) else "Escolha entre as opções da lista."
    if tipo == "data":
        return None if isinstance(v, str) and _data_valida(v) else "Data inválida."
    if tipo == "numero":
        return None if re.match(r"^-?\d{1,15}([.,]\d{1,4})?$", v or "") else "Informe apenas números."
    if tipo == "cpf":
        return None if cpf_valido(v) else "CPF inválido."
    if tipo == "email":
        return None if len(v) <= 200 and re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v) else "E-mail inválido."
    if tipo == "telefone":
        return None if len(digits(v)) in (10, 11) else "Telefone inválido. Use DDD + número."
    if tipo == "endereco":
        if not isinstance(v, dict):
            return "Preencha o endereço."
        faltando = [x["rotulo"].lower() if len(x["rotulo"]) > 3 else x["rotulo"] for x in PARTES_ENDERECO
                    if x["obrigatoria"] and not v.get(x["chave"])]
        if faltando:
            return f"Preencha {'o campo' if len(faltando) == 1 else 'os campos'} {_juntar(faltando)}."
        if any(len(v.get(x["chave"], "")) > 200 for x in PARTES_ENDERECO):
            return "Use no máximo 200 caracteres em cada campo."
        if v.get("uf") and v["uf"] not in UFS:
            return "Escolha a UF da lista."
        if v.get("cep") and len(v["cep"]) != 8:
            return "CEP inválido. Use os 8 números."
    return None


def erros(estrutura: dict, respostas: dict) -> dict:
    """Erros por pergunta (id → mensagem), só das perguntas visíveis."""
    por_id = mapa(estrutura)
    found = {}
    for p in perguntas(estrutura):
        if not visivel(p, respostas, por_id):
            continue
        v = respostas.get(p["id"])
        if not respondida(v):
            if p.get("obrigatoria"):
                found[p["id"]] = "Resposta obrigatória."
            continue
        e = _erro(p, v)
        if e:
            found[p["id"]] = e
    return found


def validar(estrutura: dict, bruto: dict) -> tuple[dict, dict]:
    """(respostas limpas, erros)."""
    respostas = limpar(estrutura, bruto)
    return respostas, erros(estrutura, respostas)


def negrito(texto: str) -> list[tuple[str, bool]]:
    """Trechos com **negrito** (sem HTML): [(texto, é negrito)]."""
    out = []
    for t in re.split(r"(\*\*[^*]+\*\*)", texto or ""):
        if not t:
            continue
        if t.startswith("**") and t.endswith("**") and len(t) > 4:
            out.append((t[2:-2], True))
        else:
            out.append((t, False))
    return out


def titulo_curto(titulo: str) -> str:
    """Tira o sufixo " - Best Franquias" do título (o logo já aparece no topo)."""
    curto = re.sub(r"\s*[-–|]\s*Best Franquias\s*$", "", titulo or "", flags=re.I).strip()
    return curto or titulo

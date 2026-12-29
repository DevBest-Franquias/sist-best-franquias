"""Variáveis do contrato e do aditivo: catálogo, rótulos, valor inicial a partir da COF e do formulário de
qualificação, e o parágrafo de qualificação do franqueado em texto corrido.

Porte fiel de src/lib/contratos-core.ts do envio-cof (sem banco nem Flask: testável sozinho).
"""

from __future__ import annotations

import re
import unicodedata

VARIAVEIS_CONTRATO = [
    ("nome_contrato", "Nome completo"),
    ("nacionalidade_contrato", "Nacionalidade"),
    ("estado_civil_contrato", "Estado civil"),
    ("profissao_contrato", "Profissão"),
    ("data_nascimento_contrato", "Data de nascimento"),
    ("rg_contrato", "RG"),
    ("cpf_contrato", "CPF"),
    ("email_contrato", "E-mail"),
    ("telefone_contrato", "Telefone"),
    ("endereco_contrato", "Endereço completo"),
    ("logradouro_contrato", "Logradouro (ex.: Rua Dom Henrique)"),
    ("numero_contrato", "Número"),
    ("complemento_contrato", "Complemento"),
    ("bairro_contrato", "Bairro"),
    ("cidade_contrato", "Cidade"),
    ("uf_contrato", "UF"),
    ("cep_contrato", "CEP"),
    ("modelo_contrato", "Modelo de franquia"),
    ("data_contrato", "Data do contrato"),
]
ROTULOS = dict(VARIAVEIS_CONTRATO)

# Outros nomes aceitos: os da COF e os curtos, sem o final "_contrato" (como no contrato CFE).
APELIDOS = {
    "candidato_cof": "nome_contrato", "nome_completo": "nome_contrato", "nome": "nome_contrato",
    "cpf_cof": "cpf_contrato", "email_cof": "email_contrato", "data_cof": "data_contrato",
    "nacionalidade": "nacionalidade_contrato", "estado_civil": "estado_civil_contrato",
    "profissao": "profissao_contrato", "data_nascimento": "data_nascimento_contrato", "rg": "rg_contrato",
    "identidade": "rg_contrato", "cpf": "cpf_contrato", "email": "email_contrato", "telefone": "telefone_contrato",
    "endereco": "endereco_contrato", "logradouro": "logradouro_contrato", "numero": "numero_contrato",
    "complemento": "complemento_contrato", "bairro": "bairro_contrato", "cidade": "cidade_contrato",
    "uf": "uf_contrato", "cep": "cep_contrato",
}

CAMPO_QUALIFICACAO = "qualificacao_franqueado"
ROTULO_QUALIFICACAO_PADRAO = "FRANQUEADO (A)"
OPCOES_NACIONALIDADE = ["brasileiro", "brasileira"]
OPCOES_ESTADO_CIVIL = ["solteiro", "solteira", "casado", "casada", "separado judicialmente",
                       "separada judicialmente", "divorciado", "divorciada", "viúvo", "viúva", "em união estável"]
TAMANHO_MAXIMO_VALOR = 1000

ORIGEM = {"cof": "Do envio da COF", "formulario": "Do formulário de qualificação",
          "anterior": "De documento anterior", "automatico": "Automático"}


def variavel_conhecida(chave: str) -> str | None:
    if chave in ROTULOS:
        return chave
    return APELIDOS.get(chave)


def rotulo_do_campo(campo: dict) -> str:
    if campo["chave"] == CAMPO_QUALIFICACAO:
        return "Parágrafo de qualificação do franqueado"
    conhecida = variavel_conhecida(campo["chave"])
    if conhecida:
        return ROTULOS[conhecida]
    t = re.sub(r"\s+", " ", re.sub(r"[_-]+", " ", campo.get("nome") or "")).strip()
    return t[0].upper() + t[1:] if t else campo["chave"]


# --- valores iniciais ------------------------------------------------------------------------------------------

def _resposta(r: dict | None, id_: str) -> str:
    v = (r or {}).get(id_)
    if isinstance(v, dict):
        return ""
    return (", ".join(v) if isinstance(v, list) else (v or "")).strip()


def _endereco(r: dict | None) -> dict | None:
    if not r:
        return None
    if isinstance(r.get("endereco"), dict):
        return r["endereco"]
    return next((v for v in r.values() if isinstance(v, dict)), None)


def _parte(r, parte: str) -> str:
    return ((_endereco(r) or {}).get(parte) or "").strip()


def _endereco_completo(r) -> str:
    e = _endereco(r)
    if e is None:
        return _resposta(r, "endereco")
    p = lambda k: (e.get(k) or "").strip()  # noqa: E731
    numero = p("numero")
    cep = re.sub(r"\D", "", p("cep"))
    partes = [p("logradouro"), numero and (f"nº {numero}" if re.match(r"^\d", numero) else numero),
              p("complemento"), p("bairro"), "/".join(x for x in (p("cidade"), p("uf")) if x),
              cep and f"CEP {cep[:5] + '-' + cep[5:] if len(cep) == 8 else p('cep')}"]
    return ", ".join(x for x in partes if x)


def _data_br(v: str) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", v)
    return f"{m[3]}/{m[2]}/{m[1]}" if m else v


def _primeiro(*opcoes) -> tuple[str, str | None]:
    for valor, origem in opcoes:
        v = (valor or "").strip()
        if v:
            return v, origem
    return "", None


def valor_inicial(chave: str, d: dict) -> tuple[str, str | None]:
    """(valor, origem) de cada variável conhecida; as outras começam vazias. `d`: nome, cpf, email, telefone (já
    formatados), respostas (do formulário), modelo (rótulo) e data_extenso."""
    r = d.get("respostas")
    f = lambda v: (v, "formulario")  # noqa: E731
    match variavel_conhecida(chave):
        case "nome_contrato":
            return _primeiro((d.get("nome"), "cof"), f(_resposta(r, "nome_completo")))
        case "cpf_contrato":
            return _primeiro((d.get("cpf"), "cof"), f(_resposta(r, "cpf")))
        case "email_contrato":
            return _primeiro((d.get("email"), "cof"), f(_resposta(r, "email")))
        case "telefone_contrato":
            return _primeiro((d.get("telefone"), "cof"))
        case "rg_contrato":
            return _primeiro(f(_resposta(r, "rg")))
        case "nacionalidade_contrato":
            # 2.0.0-alfa.213: em Outros, vale a que a pessoa escreveu
            return _primeiro(f(_resposta(r, "nacionalidade_outra")),
                             f("" if (v := _resposta(r, "nacionalidade")) == "Outros" else v))
        case "estado_civil_contrato":
            return _primeiro(f(_resposta(r, "estado_civil")))
        case "profissao_contrato":  # sem a pergunta Profissão (respostas antigas), o cargo atual é o mais próximo
            return _primeiro(f(_resposta(r, "profissao")), f(_resposta(r, "empresa_cargo")))
        case "data_nascimento_contrato":
            return _primeiro(f(_data_br(_resposta(r, "data_nascimento"))))
        case "endereco_contrato":
            return _primeiro(f(_endereco_completo(r)))
        case "logradouro_contrato" | "numero_contrato" | "complemento_contrato" | "bairro_contrato" \
                | "cidade_contrato" | "uf_contrato":
            return _primeiro(f(_parte(r, variavel_conhecida(chave).removesuffix("_contrato"))))
        case "cep_contrato":
            return _primeiro(f(formatar_valor("cep_contrato", _parte(r, "cep"))))
        case "modelo_contrato":
            return _primeiro((d.get("modelo"), "automatico"))
        case "data_contrato":
            return _primeiro((d.get("data_extenso"), "automatico"))
    return "", None


def valor_de_documento_anterior(chave: str, anteriores: list[dict]) -> str:
    """Valor num contrato ou aditivo gerado antes para o mesmo candidato (mesmo campo ou mesma variável com outro
    nome). Modelo e data do contrato não são reaproveitados."""
    conhecida = variavel_conhecida(chave)
    if chave == CAMPO_QUALIFICACAO or conhecida in ("modelo_contrato", "data_contrato"):
        return ""
    for valores in anteriores:
        direto = str(valores.get(chave) or "").strip()
        if direto:
            return direto
        if not conhecida:
            continue
        for outra, v in valores.items():
            if variavel_conhecida(outra) == conhecida and str(v or "").strip():
                return str(v).strip()
    return ""


def normalizar(v: str) -> str:
    sem = "".join(c for c in unicodedata.normalize("NFD", v or "") if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem.lower()).strip()


def valor_nas_opcoes(valor: str, campo: dict, feminino: bool | None = None) -> str:
    """Ajusta o valor às opções da lista suspensa ("Brasileira" vira "brasileira"; "Casado(a)" escolhe a forma pela
    dica de gênero). Sem opção equivalente: fica nas listas editáveis e some nas demais."""
    opcoes = campo.get("opcoes")
    if not opcoes or not valor.strip():
        return valor
    alvo = normalizar(valor)
    igual = next((o for o in opcoes if normalizar(o) == alvo), None)
    if igual:
        return igual
    generos = re.match(r"^(.*?)o?\s*\((a|o)\)(.*)$", alvo)
    if generos and feminino is not None:
        forma = f"{generos[1]}{'a' if feminino else 'o'}{generos[3]}".strip()
        achada = next((o for o in opcoes if normalizar(o) == forma), None)
        if achada:
            return achada
    return valor if campo.get("livre") and not generos else ""


def feminino_pela_nacionalidade(nacionalidade: str | None) -> bool | None:
    n = normalizar(nacionalidade or "")
    if n.endswith("a"):
        return True
    if n.endswith("o"):
        return False
    return None


def formatar_valor(chave: str, valor: str) -> str:
    """CPF com 11 dígitos e CEP com 8 ganham pontos e traço."""
    d = re.sub(r"\D", "", valor)
    so_digitos = bool(re.fullmatch(r"[\d.\-\s]+", valor))
    match variavel_conhecida(chave):
        case "cpf_contrato" if so_digitos and len(d) == 11:
            return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
        case "cep_contrato" if so_digitos and len(d) == 8:
            return f"{d[:5]}-{d[5:]}"
    return valor


def limpar_valores(campos: list[dict], valores: dict) -> dict[str, str]:
    """Só as variáveis do modelo, texto de até 1.000 caracteres e, nas listas fechadas, uma das opções. ValueError
    com a explicação."""
    limpos = {}
    for c in campos:
        v = valores.get(c["chave"])
        if v is not None and not isinstance(v, str):
            raise ValueError("Valor inválido.")
        t = (v or "").strip()
        if len(t) > TAMANHO_MAXIMO_VALOR:
            raise ValueError(f'O campo "{c["chave"]}" passa de {TAMANHO_MAXIMO_VALOR} caracteres.')
        if t and c.get("opcoes") and not c.get("livre") and t not in c["opcoes"]:
            raise ValueError(f'Escolha uma das opções da lista "{rotulo_do_campo(c)}".')
        limpos[c["chave"]] = formatar_valor(c["chave"], t)
    return limpos


# --- parágrafo de qualificação do franqueado -------------------------------------------------------------------

VARIAVEIS_QUALIFICACAO = [
    ("nome_contrato", "nome_completo", None, None),
    ("nacionalidade_contrato", "nacionalidade", OPCOES_NACIONALIDADE, True),
    ("profissao_contrato", "profissao", None, None),
    ("estado_civil_contrato", "estado_civil", OPCOES_ESTADO_CIVIL, False),
    ("rg_contrato", "rg", None, None),
    ("cpf_contrato", "cpf", None, None),
    ("logradouro_contrato", "logradouro", None, None),
    ("numero_contrato", "numero", None, None),
    ("complemento_contrato", "complemento", None, None),
    ("bairro_contrato", "bairro", None, None),
    ("cep_contrato", "cep", None, None),
    ("email_contrato", "email", None, None),
]


def variaveis_do_modelo(campos: list[dict]) -> list[dict]:
    """Perguntas da tela: o campo do parágrafo dá lugar às variáveis que ele usa (sem repetir as que o PDF já tem em
    outros campos); os demais ficam como estão."""
    i = next((k for k, c in enumerate(campos) if c["chave"] == CAMPO_QUALIFICACAO), None)
    if i is None:
        return campos
    outros = [c for c in campos if c["chave"] != CAMPO_QUALIFICACAO]
    usados, do_paragrafo = set(), []
    for variavel, chave, opcoes, livre in VARIAVEIS_QUALIFICACAO:
        existente = next((c for c in outros if variavel_conhecida(c["chave"]) == variavel), None)
        if existente:
            usados.add(existente["chave"])
            do_paragrafo.append(existente)
        else:
            do_paragrafo.append({"chave": chave, "nome": chave, **({"opcoes": opcoes, "livre": livre} if opcoes else {})})
    antes = [c for c in campos[:i] if c["chave"] not in usados]
    depois = [c for c in campos[i + 1:] if c["chave"] not in usados]
    return antes + do_paragrafo + depois


def por_variavel(valores: dict):
    def valor(v: str) -> str:
        for chave, x in valores.items():
            if variavel_conhecida(chave) == v and (x or "").strip():
                return x.strip()
        return ""
    return valor


def feminino_do_franqueado(estado_civil: str, nacionalidade: str) -> bool | None:
    e = normalizar(estado_civil).split(" ")[0]
    if e.endswith("a"):
        return True
    if e.endswith("o"):
        return False
    return feminino_pela_nacionalidade(nacionalidade)


def montar_qualificacao(valor, rotulo: str | None = None) -> list[dict]:
    """"1.2 FRANQUEADO (A): NOME, brasileiro, vendedor, casado, portador da cédula de identidade nº ... e inscrito no
    CPF sob o nº ..., residente e domiciliado à Rua ..., nº ..., bairro, CEP ..., com endereço eletrônico: ...."
    Só os trechos preenchidos, com o gênero certo ("(a)" quando não dá para saber)."""
    rotulo = rotulo or ROTULO_QUALIFICACAO_PADRAO
    v = lambda k: re.sub(r"\s+", " ", formatar_valor(k, valor(k))).strip()  # noqa: E731
    fem = feminino_do_franqueado(v("estado_civil_contrato"), v("nacionalidade_contrato"))
    g = lambda m, f: f if fem is True else (m if fem is False else f"{m}(a)")  # noqa: E731

    partes = [x for x in (v("nacionalidade_contrato"), v("profissao_contrato"), v("estado_civil_contrato")) if x]
    rg, cpf = v("rg_contrato"), v("cpf_contrato")
    if rg and cpf:
        partes.append(f"{g('portador', 'portadora')} da cédula de identidade nº {rg} e {g('inscrito', 'inscrita')} "
                      f"no CPF sob o nº {cpf}")
    elif rg:
        partes.append(f"{g('portador', 'portadora')} da cédula de identidade nº {rg}")
    elif cpf:
        partes.append(f"{g('inscrito', 'inscrita')} no CPF sob o nº {cpf}")
    logradouro, numero, cep = v("logradouro_contrato"), v("numero_contrato"), v("cep_contrato")
    endereco = [x for x in (logradouro, numero and (f"nº {numero}" if re.match(r"^\d", numero) else numero),
                            v("complemento_contrato"), v("bairro_contrato"), cep and f"CEP {cep}") if x]
    if endereco:
        partes.append(f"residente e {g('domiciliado', 'domiciliada')} {'à' if logradouro else 'em'} "
                      f"{', '.join(endereco)}")
    email = v("email_contrato")
    if email:
        partes.append(f"com endereço eletrônico: {email}")
    nome = v("nome_contrato").upper()
    resto = re.sub(r"\.+$", "", ", ".join(partes))
    seg = [{"texto": re.sub(r":$", "", rotulo.strip()), "negrito": True}, {"texto": ": "}]
    if nome:
        seg.append({"texto": nome, "negrito": True})
    seg.append({"texto": f"{', ' if nome and resto else ''}{resto}."})
    return seg

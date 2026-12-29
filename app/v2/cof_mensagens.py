"""Mensagens padrão do envio de COF (WhatsApp e e-mail da COF, WhatsApp do formulário de qualificação).

Mesmos textos e mesmas regras do envio-cof (src/lib/mensagens-core.ts): vale a mensagem gravada mais recente de cada
chave (V2CofMensagem; sem nenhuma, o texto original abaixo) e as variáveis personalizadas do master
(V2CofVariavel). No WhatsApp a variável com link entra como o próprio link; no e-mail, como [texto](link).
No e-mail nenhum endereço aparece escrito (2.0.0-alfa.109): todo link fica atrás de um texto. {link} e {link_formulario}
usam TEXTO_LINK; quem quiser outro texto escreve [texto]({link}) na mensagem.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from .cof_models import V2CofMensagem, V2CofVariavel

CHAVES = ("whatsapp_cof", "email_cof", "whatsapp_qualificacao")
APRESENTACAO_BEST = "https://canva.link/69m9h5pkqk5bttv"
TEXTO_LINK = {"link": "Acessar a minha COF", "link_formulario": "Formulário de Qualificação do Franqueado"}
TEXTO_ENDERECO = {APRESENTACAO_BEST: "Apresentação da Best Franquias"}

# Variáveis personalizadas que vinham criadas no envio-cof (valem enquanto a tabela estiver vazia).
VARIAVEIS_INICIAIS = [
    {"nome": "instagram_be_smart", "texto": "@be.smart.is", "url": "https://www.instagram.com/be.smart.is/"},
    {"nome": "instagram_investsmart", "texto": "@investsmart.xp", "url": "https://www.instagram.com/investsmart.xp/"},
    {"nome": "instagram_ceo", "texto": "@samyr_castro", "url": "https://www.instagram.com/samyr_castro/"},
]

ORIGINAIS = {
    "whatsapp_cof": {"texto": "\n".join([
        "Olá, {primeiro_nome}! Tudo bem?",
        "",
        "Aqui é da Best Franquias. Conforme conversamos, segue a sua Circular de Oferta de Franquia (COF), documento "
        "que apresenta todas as informações sobre a nossa franquia.",
        "",
        "Acesse pelo link: {link}",
        "",
        "Leia com calma e fique à vontade para tirar "
        "dúvidas com a gente.",
        "",
        "Para seguirmos com o seu processo, pedimos também que você preencha o nosso Formulário de Qualificação do "
        "Franqueado. Ele nos ajuda a conhecer melhor o seu perfil. As informações são confidenciais e o preenchimento "
        "não gera nenhum compromisso.",
        "Preencha pelo link: {link_formulario}",
        "",
        "Esta mensagem é pessoal, por favor não encaminhe.",
    ])},
    "email_cof": {"assunto": "Sua Circular de Oferta de Franquia (COF) | {nome_completo} | Best Franquias", "texto": "\n".join([
        "Olá, {primeiro_nome}! Tudo bem?",
        "",
        "Conforme conversamos, segue a sua Circular de Oferta de Franquia (COF) da Best Franquias, modelo {modelo}. "
        "Ela reúne todas as informações sobre a nossa franquia, conforme a Lei 13.966/2019.",
        "",
        "Para acessar, clique no link abaixo:",
        "",
        "{link}",
        "",
        "Leia com calma e conte com a gente para tirar "
        "qualquer dúvida.",
        "",
        "Para seguirmos com o seu processo, pedimos também que você preencha o nosso Formulário de Qualificação do "
        "Franqueado. Ele nos ajuda a conhecer melhor o seu perfil. As informações são confidenciais e o preenchimento "
        "não gera nenhum compromisso.",
        "Preencha pelo link: {link_formulario}",
        "",
        "Para conhecer melhor a Best Franquias, veja também a nossa apresentação:",
        "",
        APRESENTACAO_BEST,
        "",
        "Importante: os links são pessoais. Por favor, não encaminhe este e-mail.",
        "",
        "Acompanhe a Best Franquias:",
        "🌐 Site: [www.bestfranquias.com.br](https://www.bestfranquias.com.br)",
        "📸 Instagram: [@franquiasbest](https://www.instagram.com/franquiasbest)",
        "📸 Instagram: {instagram_be_smart}",
        "📸 Instagram: {instagram_investsmart}",
        "📸 Instagram CEO: {instagram_ceo}",
        "",
        "Atenciosamente,",
    ])},
    "whatsapp_qualificacao": {"texto": "\n".join([
        "Olá, {primeiro_nome}! Tudo bem?",
        "",
        "Aqui é da Best Franquias. Para seguirmos com o seu processo, pedimos que você preencha o nosso Formulário de "
        "Qualificação do Franqueado. Ele nos ajuda a conhecer melhor o seu perfil.",
        "",
        "Acesse pelo link: {link}",
        "",
        "As informações são confidenciais e o preenchimento não gera nenhum compromisso. O link é pessoal, por favor "
        "não encaminhe.",
    ])},
}

_PROTEGE_INI, _PROTEGE_FIM = "\u0002", "\u0003"


def atual(chave: str) -> dict:
    """{"texto", "assunto"} da mensagem em uso (a gravada mais recente, ou a original)."""
    linha = (V2CofMensagem.query.filter_by(chave=chave)
             .order_by(V2CofMensagem.criado_em.desc()).first())
    if linha is None:
        return dict(ORIGINAIS[chave])
    return {"texto": linha.texto, "assunto": linha.assunto}


def variaveis() -> list[dict]:
    """Variáveis personalizadas. Enquanto ninguém mexeu nelas (tabela vazia e nunca editada), valem as iniciais."""
    linhas = V2CofVariavel.query.order_by(V2CofVariavel.criado_em, V2CofVariavel.nome).all()
    if not linhas and not _semeadas():
        return [dict(v) for v in VARIAVEIS_INICIAIS]
    return [{"nome": v.nome, "texto": v.texto, "url": v.url} for v in linhas]


def _personalizada(v: dict, canal: str) -> str:
    texto, url = (v.get("texto") or "").strip(), (v.get("url") or "").strip()
    if not url:
        return texto
    return f"[{texto or url}]({url})" if canal == "email" else url


def aplicar(modelo: str, nome_completo: str, link: str, modelo_cof: str | None = None,
            link_formulario: str | None = None, personalizadas: list[dict] | None = None,
            canal: str = "whatsapp") -> str:
    """Troca as variáveis pelos valores (aplicarVariaveis do envio-cof). Sem modelo, some o trecho
    ", modelo {modelo}"; sem link do formulário, some o parágrafo que o tem. Variável desconhecida fica como está."""
    nome = re.sub(r"\s+", " ", (nome_completo or "").strip())

    def do_candidato(s: str) -> str:
        if canal == "email" and s:
            return _PROTEGE_INI + re.sub("[\u0002\u0003]", "", s) + _PROTEGE_FIM
        return s

    valores = {p["nome"]: _personalizada(p, canal) for p in (personalizadas if personalizadas is not None
                                                             else VARIAVEIS_INICIAIS)}
    valores.update({
        "primeiro_nome": do_candidato(nome.split(" ")[0] if nome else ""),
        "nome_completo": do_candidato(nome),
        "link": link,
        "modelo": do_candidato((modelo_cof or "").strip()),
        "link_formulario": (link_formulario or "").strip(),
    })
    texto = modelo
    if not (modelo_cof or "").strip():
        texto = re.sub(r",?[ \t]*(?:do[ \t]+)?modelo[ \t]*\{modelo\}", "", texto, flags=re.I)
    if not valores["link_formulario"] and "{link_formulario}" in texto:
        texto = "\n\n".join(p for p in re.split(r"\n[ \t]*\n+", texto) if "{link_formulario}" not in p)
    if canal == "email":
        # [texto]({link}): o endereço entra no link que já existe; {link} sozinho ganha o texto padrão
        enderecos = {k: valores[k] for k in TEXTO_LINK}
        enderecos.update({p["nome"]: (p.get("url") or "").strip() for p in personalizadas or [] if p.get("url")})
        texto = re.sub(r"\]\(\{([a-z0-9_]+)\}\)",
                       lambda m: f"]({enderecos[m[1]]})" if enderecos.get(m[1]) else m[0], texto)
        for nome_var, rotulo in TEXTO_LINK.items():
            if valores[nome_var]:
                valores[nome_var] = f"[{rotulo}]({valores[nome_var]})"
    return re.sub(r"\{([a-z0-9_]+)\}", lambda m: valores.get(m[1], m[0]), texto)


PEDIDO_FORMULARIO = ("Para seguirmos com o seu processo, pedimos também que você preencha o nosso Formulário de Qualificação do "
                     "Franqueado. As informações são confidenciais e o preenchimento não gera nenhum compromisso.\n"
                     "Preencha pelo link: {link_formulario}")


def com_formulario(texto: str) -> str:
    """A mensagem da COF sempre leva o link do formulário (2.0.0-alfa.221): se o texto salvo não o tem, o pedido entra logo
    depois do parágrafo com o link da COF."""
    if "{link_formulario}" in texto or "{link}" not in texto:
        return texto
    partes = re.split(r"(\n[ \t]*\n+)", texto.replace("\r\n", "\n"))
    onde = next(i for i, p in enumerate(partes) if "{link}" in p)
    return "".join([*partes[:onde + 1], "\n\n", PEDIDO_FORMULARIO, *partes[onde + 1:]])


def link_whatsapp(telefone: str, texto: str) -> str:
    digitos = re.sub(r"\D", "", telefone or "")
    q = quote(texto, safe="")
    if not digitos:
        return f"https://wa.me/?text={q}"
    numero = f"55{digitos}" if len(digitos) <= 11 else digitos
    return f"https://wa.me/{numero}?text={q}"


# --- edição pelo admin master (tela Mensagens) -----------------------------------------------------------------

VARIAVEIS_MENSAGEM = [
    ("primeiro_nome", "Primeiro nome do candidato"),
    ("nome_completo", "Nome completo do candidato"),
    ("link", "Link individual do candidato (obrigatório)"),
    ("modelo", "Modelo da COF (Home Office ou Sala comercial/Loja física)"),
    ("link_formulario", "Link do formulário de qualificação do candidato"),
]
VARIAVEIS_POR_CHAVE = {
    "whatsapp_cof": ["primeiro_nome", "nome_completo", "link", "modelo", "link_formulario"],
    "email_cof": ["primeiro_nome", "nome_completo", "link", "modelo", "link_formulario"],
    "whatsapp_qualificacao": ["primeiro_nome", "nome_completo", "link"],
}
TITULOS = {
    "whatsapp_cof": ("WhatsApp da COF", 'Mensagem do botão "Enviar pelo WhatsApp" depois de gerar a COF.'),
    "email_cof": ("E-mail da COF", 'Texto do botão "Copiar e-mail", para colar no Outlook ou no Gmail. A assinatura '
                  "de quem envia entra depois."),
    "whatsapp_qualificacao": ("WhatsApp do formulário de qualificação",
                              "Mensagem do botão do WhatsApp para mandar o link do formulário de qualificação."),
}
ASSUNTO_EMAIL = ORIGINAIS["email_cof"]["assunto"]
VARIAVEIS_ASSUNTO = ("primeiro_nome", "nome_completo")  # 2.0.0-alfa.222
LIMITE_TEXTO, LIMITE_ASSUNTO = 4000, 200
LIMITE_NOME_VARIAVEL, LIMITE_TEXTO_VARIAVEL, LIMITE_URL_VARIAVEL = 40, 200, 500
EXEMPLO = {"nome": "Maria da Silva", "link": "https://sist-bestpipe.vercel.app/cof/exemplo",
           "modelo": "Home Office", "link_formulario": "https://sist-bestpipe.vercel.app/qualificacao/exemplo"}
_CHAVE_SEMEADAS = "cof.variaveis_editadas"


def _semeadas() -> bool:
    from ..models import AppSetting

    return AppSetting.get(_CHAVE_SEMEADAS) == "sim"


def _semear(pessoa_id: str | None) -> None:
    """Antes da primeira edição, as variáveis iniciais viram linhas (para poderem ser editadas e excluídas)."""
    from ..models import AppSetting, db

    if _semeadas():
        return
    if V2CofVariavel.query.count() == 0:
        for v in VARIAVEIS_INICIAIS:
            db.session.add(V2CofVariavel(nome=v["nome"], texto=v["texto"], url=v["url"], criado_por=pessoa_id))
    AppSetting.put(_CHAVE_SEMEADAS, "sim")
    db.session.flush()


def info() -> dict:
    """Mensagem em uso de cada chave, com quando e por quem foi alterada (None: texto original)."""
    out = {}
    for chave in CHAVES:
        linha = V2CofMensagem.query.filter_by(chave=chave).order_by(V2CofMensagem.criado_em.desc()).first()
        if linha is None:
            out[chave] = dict(ORIGINAIS[chave], alterado_em=None, alterado_por=None)
        else:
            out[chave] = {"texto": linha.texto, "assunto": linha.assunto, "alterado_em": linha.criado_em,
                          "alterado_por": linha.criado_por}
    return out


def normalizar_nome_variavel(s: str) -> str:
    import unicodedata

    t = "".join(c for c in unicodedata.normalize("NFD", s or "") if not unicodedata.combining(c)).lower()
    t = re.sub(r"[{}]", "", t).strip()
    t = re.sub(r"[\s-]+", "_", t)
    return re.sub(r"[^a-z0-9_]", "", t)[:LIMITE_NOME_VARIAVEL]


def problemas_na_variavel(v: dict, outros: list[str] = ()) -> list[str]:
    erros = []
    nome = v.get("nome") or ""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", nome) or not 2 <= len(nome) <= LIMITE_NOME_VARIAVEL:
        erros.append("O nome da variável precisa começar com letra e ter só letras minúsculas, números e _ (de 2 a 40 "
                     "caracteres).")
    if nome in dict(VARIAVEIS_MENSAGEM):
        erros.append(f"{{{nome}}} já é uma variável do sistema. Escolha outro nome.")
    elif nome in outros:
        erros.append(f"Já existe a variável {{{nome}}}.")
    texto = (v.get("texto") or "").strip()
    if not texto:
        erros.append("Preencha o texto que aparece na mensagem.")
    if len(texto) > LIMITE_TEXTO_VARIAVEL:
        erros.append(f"O texto passou de {LIMITE_TEXTO_VARIAVEL} caracteres.")
    if re.search(r"[\[\]{}\n\r]", texto):
        erros.append("O texto não pode ter colchetes, chaves nem quebra de linha.")
    url = (v.get("url") or "").strip()
    if url and (not re.fullmatch(r'https?://[^\s()<>"]+', url) or len(url) > LIMITE_URL_VARIAVEL):
        erros.append("O link precisa começar com https:// e não pode ter espaços.")
    return erros


def variaveis_desconhecidas(chave: str, texto: str, personalizadas: list[str]) -> list[str]:
    aceitas = set(VARIAVEIS_POR_CHAVE[chave]) | set(personalizadas)
    vistas = []
    for nome in re.findall(r"\{([^{}\s]+)\}", texto):
        if nome not in aceitas and nome not in vistas:
            vistas.append(nome)
    return vistas


def problemas_na_mensagem(chave: str, texto: str, assunto: str | None, personalizadas: list[str]) -> list[str]:
    erros = []
    t = texto.strip()
    if not t:
        erros.append("A mensagem não pode ficar vazia.")
    if len(t) > LIMITE_TEXTO:
        erros.append(f"A mensagem passou de {LIMITE_TEXTO} caracteres.")
    if t and "{link}" not in t:
        erros.append("A mensagem precisa ter a variável {link}. Sem ela o candidato não consegue abrir a página.")
    desconhecidas = variaveis_desconhecidas(chave, texto, personalizadas)
    if desconhecidas:
        erros.append("Variável não reconhecida: " + ", ".join(f"{{{n}}}" for n in desconhecidas) + ".")
    if chave == "email_cof":
        a = (assunto or "").strip()
        if not a:
            erros.append("O assunto do e-mail não pode ficar vazio.")
        if len(a) > LIMITE_ASSUNTO:
            erros.append(f"O assunto passou de {LIMITE_ASSUNTO} caracteres.")
        if re.search(r"[{}]", re.sub("|".join(r"\{%s\}" % n for n in VARIAVEIS_ASSUNTO), "", a)):
            erros.append("O assunto só aceita as variáveis {primeiro_nome} e {nome_completo}.")
    return erros


def salvar(chave: str, texto: str, assunto: str | None, pessoa) -> list[str]:
    """Grava uma versão nova (as anteriores ficam no histórico). Devolve os problemas (lista vazia = salvou)."""
    from ..models import db

    texto = (texto or "").replace("\r\n", "\n").strip()
    assunto = (assunto or "").strip() if chave == "email_cof" else None
    problemas = problemas_na_mensagem(chave, texto, assunto, [v["nome"] for v in variaveis()])
    if problemas:
        return problemas
    db.session.add(V2CofMensagem(chave=chave, texto=texto, assunto=assunto, criado_por=pessoa.id))
    db.session.commit()
    return []


def criar_variavel(nome: str, texto: str, url: str, pessoa) -> list[str]:
    from ..models import db

    _semear(pessoa.id)
    v = {"nome": normalizar_nome_variavel(nome), "texto": (texto or "").strip(), "url": (url or "").strip() or None}
    problemas = problemas_na_variavel(v, [x.nome for x in V2CofVariavel.query.all()])
    if problemas:
        db.session.rollback()
        return problemas
    db.session.add(V2CofVariavel(nome=v["nome"], texto=v["texto"], url=v["url"], criado_por=pessoa.id))
    db.session.commit()
    return []


def atualizar_variavel(nome: str, texto: str, url: str, pessoa) -> list[str]:
    """Muda o texto e o link (o nome fica, porque as mensagens usam ele)."""
    from ..models import db, utcnow

    _semear(pessoa.id)
    linha = V2CofVariavel.query.filter_by(nome=nome).first()
    if linha is None:
        db.session.rollback()
        return ["Variável não encontrada. Atualize a página."]
    v = {"nome": linha.nome, "texto": (texto or "").strip(), "url": (url or "").strip() or None}
    problemas = problemas_na_variavel(v)
    if problemas:
        db.session.rollback()
        return problemas
    linha.texto, linha.url, linha.atualizado_por, linha.atualizado_em = v["texto"], v["url"], pessoa.id, utcnow()
    db.session.commit()
    return []


def excluir_variavel(nome: str, pessoa) -> list[str]:
    """Só se nenhuma mensagem em uso tiver a variável (senão o candidato veria {nome} no texto)."""
    from ..models import db

    _semear(pessoa.id)
    linha = V2CofVariavel.query.filter_by(nome=nome).first()
    if linha is None:
        db.session.commit()
        return []
    atuais = info()
    usam = [f'"{TITULOS[c][0]}"' for c in CHAVES if f"{{{nome}}}" in atuais[c]["texto"]]
    if usam:
        db.session.rollback()
        return [f"A variável {{{nome}}} está em uso em {' e '.join(usam)}. Tire ela da mensagem e salve antes de "
                "excluir."]
    db.session.delete(linha)
    db.session.commit()
    return []


# --- e-mail pronto para colar (texto simples e HTML com links clicáveis) ----------------------------------------

def _escapar(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _texto_do_endereco(url: str) -> str:
    """O que aparece no lugar de um endereço solto: o nome conhecido ou só o site (exemplo.com.br)."""
    return TEXTO_ENDERECO.get(url.rstrip("/")) or re.sub(r"^www\.", "", re.split(r"[/?#]", url.split("://", 1)[1])[0])


def _links(linha: str) -> list[tuple[str, str | None]]:
    trechos, fim = [], 0
    for m in re.finditer(r'\[([^\]\n]+)\]\((https?://[^\s)]+)\)|((?:https?://|(?<![\w.@/-])www\.)[^\s<>"]+)', linha):
        solto, sobra = m[3], ""
        if solto:
            p = re.search(r"[.,;:!?)]+$", solto)
            if p:
                sobra, solto = p[0], solto[:-len(p[0])]
        if m.start() > fim:
            trechos.append((linha[fim:m.start()], None))
        if solto and solto.startswith("www."):
            trechos.append((solto, f"https://{solto}"))
        else:
            trechos.append((_texto_do_endereco(solto), solto) if solto else (m[1], m[2]))
        if sobra:
            trechos.append((sobra, None))
        fim = m.end()
    if fim < len(linha):
        trechos.append((linha[fim:], None))
    return trechos


def _trechos(linha: str) -> list[tuple[str, str | None]]:
    partes = re.split("\u0002([^\u0003]*)\u0003", linha)
    out = []
    for i, parte in enumerate(partes):
        out += [(parte, None)] if i % 2 else _links(re.sub("[\u0002\u0003]", "", parte))
    return out


# O visual vai dentro de cada linha: Outlook e Gmail jogam fora folhas de estilo e, sem isto, colam com a fonte e o
# espaço deles. Linha em branco é uma linha de verdade, porque o Outlook zera a margem dos parágrafos colados.
_FONTE = "font-family:Arial,Helvetica,sans-serif;font-size:11pt;line-height:1.5;color:#34303D"
_LINHA = f"margin:0;{_FONTE}"
_LINK = "color:#4E008E;text-decoration:underline"


def montar_email(texto_final: str) -> tuple[str, str]:
    """(texto simples, HTML) do e-mail; parágrafos separados por linha em branco. No texto simples, o link que está
    atrás de um nome vai ao lado dele, para não se perder."""
    paragrafos = [[_trechos(l) for l in p.split("\n")]
                  for p in re.split(r"\n[ \t]*\n+", texto_final.replace("\r\n", "\n").strip())]
    texto = "\n\n".join("\n".join("".join(f"{t} ({u})" if u and u != t else t for t, u in l) for l in linhas)
                        for linhas in paragrafos)

    def linha(trechos) -> str:
        return f'<div style="{_LINHA}">' + "".join(
            f'<a href="{_escapar(u)}" style="{_LINK}">{_escapar(t)}</a>' if u else _escapar(t) for t, u in trechos) + "</div>"

    html = f'<div style="{_LINHA}"><br></div>'.join("".join(linha(l) for l in linhas) for linhas in paragrafos)
    return texto, f'<div style="{_FONTE}">{html}</div>'


def assunto_email(assunto: str | None, nome: str) -> str:
    """O assunto com o nome do candidato no lugar de {nome_completo} ou {primeiro_nome}."""
    return aplicar((assunto or "").strip() or ASSUNTO_EMAIL, nome, "", personalizadas=[]).strip()


def email_cof(nome: str, link: str, modelo: str | None, link_formulario: str | None,
              mensagem: dict | None = None, personalizadas: list[dict] | None = None,
              assinatura: str | None = None) -> dict:
    """Assunto, texto e HTML do e-mail da COF de um candidato. assinatura: no envio pelo sistema, o nome de quem envia
    entra depois da despedida ("Atenciosamente,"); no Copiar e-mail quem assina é o Outlook ou o Gmail da pessoa."""
    m = mensagem or atual("email_cof")
    final = aplicar(com_formulario(m["texto"]) if link_formulario else m["texto"], nome, link, modelo, link_formulario,
                    personalizadas if personalizadas is not None else variaveis(), canal="email")
    if assinatura and final.rstrip().endswith(","):
        nome_assina = re.sub("[\u0002\u0003\\s]+", " ", assinatura).strip()
        final = f"{final.rstrip()}\n{_PROTEGE_INI}{nome_assina}{_PROTEGE_FIM}\nBest Franquias"
    texto, html = montar_email(final)
    return {"assunto": assunto_email(m.get("assunto"), nome), "texto": texto, "html": html}


def previa(chave: str, texto: str, assunto: str | None, personalizadas: list[dict]) -> dict:
    """Como a mensagem fica para a candidata de exemplo, e os problemas que impedem salvar."""
    link = EXEMPLO["link"].replace("/cof/", "/qualificacao/") if chave == "whatsapp_qualificacao" else EXEMPLO["link"]
    out = {"problemas": problemas_na_mensagem(chave, texto, assunto, [v["nome"] for v in personalizadas])}
    if chave == "email_cof":
        e = email_cof(EXEMPLO["nome"], link, EXEMPLO["modelo"], EXEMPLO["link_formulario"],
                      {"texto": texto, "assunto": assunto}, personalizadas)
        out.update(assunto=e["assunto"] if (assunto or "").strip() else "", html=e["html"])
    else:
        out["texto"] = aplicar(com_formulario(texto) if chave == "whatsapp_cof" else texto, EXEMPLO["nome"], link, EXEMPLO["modelo"], EXEMPLO["link_formulario"],
                               personalizadas)
    return out

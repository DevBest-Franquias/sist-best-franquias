"""Mensagens padrão do envio de COF (WhatsApp e e-mail da COF, WhatsApp do formulário de qualificação).

Mesmos textos e mesmas regras do envio-cof (src/lib/mensagens-core.ts): vale a mensagem gravada mais recente de cada
chave (V2CofMensagem; sem nenhuma, o texto original abaixo) e as variáveis personalizadas do master
(V2CofVariavel). No WhatsApp a variável com link entra como o próprio link; no e-mail, como [texto](link).
"""

from __future__ import annotations

import re
from urllib.parse import quote

from .cof_models import V2CofMensagem, V2CofVariavel

CHAVES = ("whatsapp_cof", "email_cof", "whatsapp_qualificacao")
APRESENTACAO_BEST = "https://canva.link/69m9h5pkqk5bttv"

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
        "Ao abrir, confirme o recebimento para visualizar o documento. Leia com calma e fique à vontade para tirar "
        "dúvidas com a gente.",
        "",
        "Para seguirmos com o seu processo, pedimos também que você preencha o nosso Formulário de Qualificação do "
        "Franqueado. Ele nos ajuda a conhecer melhor o seu perfil. As informações são confidenciais e o preenchimento "
        "não gera nenhum compromisso.",
        "Preencha pelo link: {link_formulario}",
        "",
        "Esta mensagem é pessoal, por favor não encaminhe.",
    ])},
    "email_cof": {"assunto": "Sua Circular de Oferta de Franquia (COF) | Best Franquias", "texto": "\n".join([
        "Olá, {primeiro_nome}! Tudo bem?",
        "",
        "Conforme conversamos, segue a sua Circular de Oferta de Franquia (COF) da Best Franquias, modelo {modelo}. "
        "Ela reúne todas as informações sobre a nossa franquia, conforme a Lei 13.966/2019.",
        "",
        "Para acessar, clique no link abaixo:",
        "",
        "{link}",
        "",
        "Ao abrir, confirme o recebimento para liberar o documento. Leia com calma e conte com a gente para tirar "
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
    linhas = V2CofVariavel.query.order_by(V2CofVariavel.nome).all()
    if not linhas:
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
    return re.sub(r"\{([a-z0-9_]+)\}", lambda m: valores.get(m[1], m[0]), texto)


def link_whatsapp(telefone: str, texto: str) -> str:
    digitos = re.sub(r"\D", "", telefone or "")
    q = quote(texto, safe="")
    if not digitos:
        return f"https://wa.me/?text={q}"
    numero = f"55{digitos}" if len(digitos) <= 11 else digitos
    return f"https://wa.me/{numero}?text={q}"

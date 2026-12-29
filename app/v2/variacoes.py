"""Variações das mensagens de WhatsApp (2.0.0-alfa.164): cada mensagem cadastrada ganha 50 textos diferentes com o mesmo
sentido, e cada envio usa um deles, sorteado.

É por regras, sem IA: troca expressões equivalentes, muda a saudação, a pontuação e a quebra de linha e, em algumas,
acrescenta um fecho curto. Nunca mexe em {{variável}} nem em endereço. As alternativas que a pessoa escreve no texto,
{opção 1|opção 2}, também entram no sorteio. Grupo de expressões só entra aqui se uma puder ficar no lugar da outra em
qualquer frase, sem mudar a concordância."""

from __future__ import annotations

import random
import re

TOTAL = 50


class Same:
    """Expressões equivalentes. `only`: só saem como troca, nunca são trocadas (no lugar delas a frase poderia quebrar).
    `start`: só no começo de um trecho (texto, frase ou depois de vírgula). `then`: o que precisa vir depois (regex);
    `never`: o que não pode vir antes."""

    def __init__(self, *phrases, only=(), start=False, then="", never=()):
        self.options = [*phrases, *only]
        self.rules = [re.compile(("(?:^|(?<=[.!?,:\\n] )|(?<=\\n))" if start else r"(?<!\w)")
                                 + "".join(f"(?<!{re.escape(n)})" for n in never) + re.escape(p)
                                 + ("" if p.endswith("?") else r"(?!\w)") + then, re.I)
                      for p in sorted(phrases, key=len, reverse=True)]


VAR = "[\ue000-\ue0ff]"  # variável ou endereço, guardado enquanto o texto varia
END_OF = r"(?=\s*(?:[.!?]|$))"
ASKING = r"(?=[^.!?,\n]*\?)"
SAME = [
    Same("tudo bem?", "tudo certo?", "como vai?", "como você está?", start=True),
    Same("rapidinho", "rapidamente", only=("em poucos minutos", "bem rápido"), never=("é ", "ser ", "bem ", "será ")),
    Same("Posso te ligar", "Consigo te ligar", "Posso te fazer uma ligação", "Podemos falar por telefone", start=True),
    Same("para explicar", "para te explicar", only=("para te mostrar", "para te contar")),
    Same("para conversarmos", "para falarmos", "para a gente conversar", "para nos falarmos"),
    Same("Passando para saber se", "Passando aqui para saber se", "Queria saber se", "Gostaria de saber se", start=True),
    Same("conseguiu ver", "chegou a ver", only=("já viu",), never=("não ",)),
    Same("minha mensagem", "minha última mensagem", only=("a mensagem que te enviei", "a mensagem que mandei"),
         never=("a ", "à ", "nenhuma ")),
    Same("Quando for um bom momento", "Qual seria um bom momento", only=("Qual é o melhor horário",
         "Que horário fica bom"), then=ASKING),
    Same("Qual é o melhor dia para você", "Qual dia fica melhor para você", "Que dia fica bom para você", start=True),
    Same("Vamos marcar um novo horário?", "Podemos marcar um novo horário?", "Vamos combinar outro horário?",
         "Podemos remarcar?", start=True),
    Same("é só responder", "basta responder", only=("pode responder",)),
    Same("Confirmando", "Passando para confirmar", "Quero confirmar", "Escrevo para confirmar", start=True),
    Same("Posso contar com você?", "Posso confirmar sua presença?", only=("Você confirma sua presença?",
         "Tudo certo para você?"), start=True),
    Same("Vi que você", "Percebi que você", "Notei que você", never=("não ",)),
    Same("demonstrou interesse em", "mostrou interesse em", only=("tem interesse em",)),
    Same("demonstrou interesse", "mostrou interesse"),
    Same("ter seu próprio negócio", "ter o seu próprio negócio", "abrir seu próprio negócio", "ter um negócio próprio"),
    Same("como funciona", "como tudo funciona", only=("como é o modelo",), then=END_OF),
    Same("vou encerrar", "vou finalizar", only=("estou encerrando", "estou finalizando")),
    Same("não consegui falar com você", "não consegui contato com você", "não conseguimos nos falar"),
    Same("Não conseguimos fazer nossa reunião no horário combinado", "Nossa reunião não aconteceu no horário combinado",
         "Não deu para fazermos nossa reunião no horário combinado"),
    Same("Se quiser", "Caso queira", only=("Quando quiser",)),
    Same("retomar a conversa", "voltar a conversar", "continuar a conversa"),
    Same("Ainda faz sentido para você?", "Isso ainda faz sentido para você?", "Você ainda tem interesse?",
         "Continua fazendo sentido para você?", start=True),
    Same("Há um tempo", "Algum tempo atrás", "Há algum tempo", "Um tempo atrás",
         then=r"(?= (?:você|conversamos|falamos|nos falamos|a gente)\b)"),
    Same("conversou com a gente", "falou com a gente", "conversou conosco"),
    Same("ficou alguma dúvida", "surgiu alguma dúvida", "ficou com alguma dúvida"),
    Same("Qualquer dúvida", "Se tiver alguma dúvida", "Em caso de dúvida", "Se surgir alguma dúvida", start=True,
         then="(?=,)"),
    Same("é só me chamar", "pode me chamar", "me chame", "é só chamar", start=True),
    Same("Hoje é o dia da nossa reunião", "É hoje a nossa reunião", "Nossa reunião é hoje", "Hoje temos a nossa reunião",
         start=True),
    Same("Ela será por videoconferência", "Vai ser por videoconferência", "Ela será online",
         only=("A reunião será online",), start=True),
    Same("segue abaixo", "está logo abaixo", "vai aqui embaixo", "está aqui embaixo"),
    Same("Clique no link ao lado", "Toque no link ao lado", "Acesse o link ao lado", "É só clicar no link ao lado"),
    Same("Clique no link abaixo", "Toque no link abaixo", "Acesse o link abaixo", "É só clicar no link abaixo"),
    Same("para confirmar e manter a agenda", "para confirmar e garantir o horário", "para confirmar e manter o horário"),
    Same("Fico à disposição", "Estou à disposição", only=("Conte comigo", "Pode contar comigo"), start=True),
    Same("Fico no aguardo", "Fico aguardando", only=("Aguardo seu retorno", "Espero seu retorno"), start=True,
         then=END_OF),
    Same("Segue o link", "Aqui está o link", "Aqui vai o link", start=True),
    Same("Segue a COF", "Aqui está a COF", "Aqui vai a COF", start=True),
    Same("Segue o contrato", "Aqui está o contrato", "Aqui vai o contrato", start=True),
    Same("Conforme combinado", "Como combinado", "Conforme combinamos", start=True),
    Same("Conforme conversamos", "Como conversamos", start=True),
    Same("Lembrando que", "Só lembrando que", "Vale lembrar que", start=True),
    Same("me avise", "me avisa"),
    Same("Aqui é", "Quem fala é", "Aqui quem fala é", start=True, then=f"(?= {VAR})"),
    Same("atendimento por aqui", "atendimento por este WhatsApp"),
    Same("Seja bem-vindo(a)", "Boas-vindas", start=True, then=r"(?= à )"),
    Same("começarmos?", "darmos o primeiro passo?", "iniciarmos?"),
    Same("Precisa de ajuda com alguma etapa?", "Quer ajuda com alguma etapa?", "Alguma etapa em que eu possa ajudar?",
         "Posso ajudar em alguma etapa?", start=True),
]
GREET = ("Oi", "Olá", "Bom dia", "Boa tarde", "Boa noite")
ASK = ("Fico no aguardo.", "Aguardo seu retorno.", "Me avisa por aqui.", "Fico aguardando sua resposta.",
       "Pode me responder por aqui.", "Quando puder, me responde por aqui.")
END = ("Qualquer dúvida, é só me chamar.", "Se precisar, estou por aqui.", "Fico à disposição.",
       "Estou à disposição por aqui.", "Conte comigo.", "Se precisar de algo, pode me chamar.")
NAME = r"\{\{\s*(?:primeiro_nome|nome_completo)\s*\}\}"
HELLO = re.compile(rf"^(\{{\{{\s*saudacao\s*\}}\}}|{'|'.join(GREET)})(?:,?\s+({NAME}))?\s*[!.,]\s+", re.I)
GREETED = re.compile(rf"^(?:\{{\{{\s*saudacao\s*\}}\}}|(?:{'|'.join(GREET)})\b)", re.I)
CALL = re.compile(rf"^({NAME}),\s+")
FIXED = re.compile(r"\{\{\s*\w+\s*\}\}|https?://\S+")
CHOICE = re.compile(r"\{([^{}]*\|[^{}]*)\}")


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _swap(text: str, rng: random.Random, chance: float) -> str:
    """Troca cada expressão conhecida por uma equivalente. O que já foi trocado não entra de novo em outra regra."""
    done: list[str] = []
    for same in SAME:
        found = next((m for m in (regex.search(text) for regex in same.rules) if m), None)
        if found is None:
            continue
        old = new = found.group(0)
        if rng.random() < chance:
            new = rng.choice([o for o in same.options if o.lower() != old.lower()])
            # "COF" e nomes no meio da expressão ficam como estão; só a primeira letra acompanha a do texto
            new = (new[:1].upper() if old[:1].isupper() else new[:1].lower()) + new[1:]
        done.append(new)
        text = f"{text[:found.start()]}\ue100{len(done) - 1}\ue101{text[found.end():]}"
    return re.sub("\ue100(\\d+)\ue101", lambda m: done[int(m.group(1))], text)


def _hello(text: str, rng: random.Random, rich: bool) -> str:
    """Abertura: saudação com ou sem vírgula, ponto ou exclamação, e a saudação do horário depois do nome."""
    found = HELLO.match(text)
    if found:
        greet, name = found.groups()
        by_hour, plain = "saudacao" in greet, greet.lower() in ("oi", "olá")
        if name is None:
            heads = ["Oi! ", "Olá! ", "Oi. ", "Olá. "] if plain else [f"{greet}! ", f"{greet}. "]
            if by_hour:
                heads += [f"Oi! {greet}! ", f"Olá! {greet}! "]
        elif plain:
            heads = [f"{g}{sep}{name}{end} " for g in ("Oi", "Olá") for sep in (", ", " ") for end in "!."]
        else:
            heads = [f"{greet}, {name}! ", f"{greet}, {name}. ", f"{greet} {name}! "]
            if by_hour:
                heads += [f"{g}, {name}{end} {greet}! " for g in ("Oi", "Olá") for end in "!."]
        return rng.choice(heads) + _upper(text[found.end():])
    found = CALL.match(text)
    if found:
        name, rest = found.group(1), text[found.end():]
        return rng.choice([f"{name}, {rest}"] + [f"{g}, {name}{end} {_upper(rest)}" for g in ("Oi", "Olá") for end in "!."])
    if GREETED.match(text):
        return re.sub(r"^(?:oi|olá)\b", lambda m: rng.choice(("Oi", "Olá")), text, flags=re.I)
    if not rich:
        return rng.choice(("", "", "Oi! ", "Olá! ")) + _upper(text)
    if re.search(NAME, text):
        return rng.choice(("", "Oi! ", "Olá! ", "{{saudacao}}! ", "Oi! {{saudacao}}! ", "Olá! {{saudacao}}! ")) + _upper(text)
    who = "{{primeiro_nome}}"
    return rng.choice([f"{g}{sep}{who}{end} " for g in ("Oi", "Olá", "{{saudacao}}") for sep in (", ", " ") for end in "!."]
                      ) + _upper(text)


def _breaks(text: str, rng: random.Random) -> str:
    """Quebra de linha entre duas frases (uma só, e só no texto que veio corrido)."""
    # nunca entre o nome e a saudação do horário ("Oi, Ana! Boa tarde!")
    spots = [m.end(1) for m in re.finditer(rf"([.!?]) (?=[A-ZÀ-Ý]|{VAR}(?!!))", text)]
    if not spots or rng.random() < .35:
        return text
    at = rng.choice(spots)
    return text[:at] + rng.choice(["\n", "\n\n"]) + text[at + 1:]


def _ending(text: str, rng: random.Random, chance: float, rich: bool) -> str:
    last = text.rstrip()
    if rich and re.search(r"\w$", last):
        last += "."
    if not last or last[-1] not in ".!?":
        return text  # termina em link ou variável: nada depois
    tail = last[-90:].lower()
    if rng.random() < chance:
        if last[-1] == "?":
            return last + " " + rng.choice(ASK)
        if not re.search(r"cham|dúvida|disposição|aguard|respond|precisar|conte comigo", tail):
            return last + " " + rng.choice(END)
    if last[-1] == "." and rng.random() < .3:
        return last[:-1]
    return last


def one(text: str, rng: random.Random, chance: float = .6, rich: bool = False) -> str:
    """Uma variação do texto, com as {{variáveis}} no lugar. `rich`: texto curto demais para dar 50; ganha saudação com o
    nome e fecho."""
    text = CHOICE.sub(lambda m: rng.choice(m.group(1).split("|")).strip(), text.strip())
    text = _hello(text, rng, rich)
    kept: list[str] = []

    def keep(match):
        kept.append(match.group(0))
        return chr(0xE000 + len(kept) - 1)

    text = FIXED.sub(keep, text)
    text = _swap(text, rng, chance)
    text = _ending(_breaks(text, rng), rng, .8 if rich else chance / 2, rich)
    return re.sub("[\ue000-\ue0ff]", lambda m: kept[ord(m.group(0)) - 0xE000], text)


def _words(text: str) -> set[str]:
    parts = re.findall(r"\w+|[!?.,\n]", text.lower())
    return set(zip(parts, parts[1:])) | set(parts)


def generate(text: str, total: int = TOTAL, seed: int | None = None) -> list[str]:
    """Até `total` variações diferentes entre si, das mais distantes para as mais parecidas. Texto muito curto, sem o que
    trocar, pode dar menos."""
    text = (text or "").strip()
    if not text:
        return []
    rng = random.Random(seed)
    found: dict[str, None] = {}
    for turn in range(total * 12):
        found.setdefault(one(text, rng, .5 + .2 * (turn % 3)))
        if len(found) >= total * 3:
            break
    if len(found) < total:
        for _turn in range(total * 12):
            found.setdefault(one(text, rng, .8, rich=True))
            if len(found) >= total * 2:
                break
    pool = list(found)
    words = [_words(p) for p in pool]
    chosen, near = [0], [0.0] * len(pool)
    while len(chosen) < min(total, len(pool)):
        last = words[chosen[-1]]
        near = [max(n, len(last & w) / len(last | w)) for n, w in zip(near, words)]
        chosen.append(min((i for i in range(len(pool)) if i not in chosen), key=near.__getitem__))
    return [pool[i] for i in chosen]

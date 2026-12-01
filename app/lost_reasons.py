"""Motivos de perda agrupados na exibição (o Pipedrive não é alterado).

O mesmo motivo chega escrito de vários jeitos ("Sem interesse", "SEM INTERESSE", "Não tem interesse",
"Já estiveram em contato com Thiago" com e sem acento). Aqui cada texto vira um grupo: primeiro pela tabela de
sinônimos abaixo, depois pelo texto normalizado (sem acento, sem caixa e sem pontuação)."""

import re
import unicodedata
from collections import Counter

NO_REASON = "Sem motivo"

# (trecho do texto normalizado, grupo). A ordem importa: o primeiro que bater vale.
SYNONYMS = [
    ("thiago", "Já em contato com Thiago"),
    ("duplicad", "Duplicidade: lead duplicado"),
    ("sem retorno", "Engajamento: sem retorno"),
    ("falta de interacao", "Engajamento: sem retorno"),
    ("numero de contato invalido", "Contato: número de contato inválido/errado"),
    ("contato nao valido", "Contato: número de contato inválido/errado"),
    ("momento inadequado", "Timing: momento inadequado"),
    ("contato futuramente", "Timing: momento inadequado"),
    ("perfil inadequado", "Fit: perfil inadequado"),
    ("perfil incompativel", "Fit: perfil inadequado"),
    ("sem perfil", "Fit: perfil inadequado"),
    ("fechou com outra", "Concorrência: fechou com outra franquia"),
    ("disponibilidade financeira", "Financeiro: sem disponibilidade financeira ou não conseguiu crédito"),
    ("condicoes comerciais", "Negociação: condições comerciais"),
    ("interesse", "Sem interesse"),
]


def normalize(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def group_of(text: str | None) -> str:
    """Grupo de exibição de um motivo."""
    key = normalize(text)
    if len(key) < 2:  # vazio, "." e afins
        return NO_REASON
    for needle, group in SYNONYMS:
        if needle in key:
            return group
    raw = " ".join((text or "").split()).rstrip(".")
    return raw[:1].upper() + raw[1:].lower() if raw.isupper() else raw[:1].upper() + raw[1:]


def grouped(reasons) -> Counter:
    """Conta os motivos já agrupados."""
    counts: Counter = Counter()
    for reason in reasons:
        counts[group_of(reason)] += 1
    return counts


def out_of_standard(reasons) -> list[tuple[str, int, str]]:
    """Textos fora do padrão (para limpar no Pipedrive): diferentes do nome do grupo, sem motivo de verdade, ou
    sem o formato "Categoria: detalhe". Devolve (texto como está, quantidade, grupo), os mais comuns primeiro."""
    counts = Counter(" ".join((r or "").split()) for r in reasons)
    result = []
    for raw, count in counts.most_common():
        group = group_of(raw)
        canonical = group in {g for _n, g in SYNONYMS}
        if raw != group or (not canonical and ":" not in raw):
            result.append((raw or "(vazio)", count, group))
    return result

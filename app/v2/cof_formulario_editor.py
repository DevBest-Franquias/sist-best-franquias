"""Editor do formulário de qualificação (tela Formulário da COF): conferência da estrutura e publicação de versão nova.

Mesmas regras do envio-cof (validarEstrutura em src/lib/qualificacao-core.ts e publicarFormulario em
src/lib/qualificacao.ts). Publicar cria uma versão nova e nunca apaga as anteriores: quem já respondeu continua ligado
à versão que preencheu, e os links ainda não preenchidos passam a mostrar a nova.
"""

from __future__ import annotations

import json
import re

from sqlalchemy import func

from ..models import db
from .cof_formulario import COM_OPCOES
from .cof_models import V2CofFormulario, V2CofResposta

TIPOS_PERGUNTA = ["texto_curto", "texto_longo", "escolha_unica", "caixas_selecao", "lista_suspensa", "data", "numero",
                  "cpf", "email", "telefone", "endereco"]
ROTULO_TIPO = {
    "texto_curto": "Texto curto",
    "texto_longo": "Texto longo (parágrafo)",
    "escolha_unica": "Múltipla escolha (uma resposta)",
    "caixas_selecao": "Caixas de seleção (várias respostas)",
    "lista_suspensa": "Lista suspensa",
    "data": "Data",
    "numero": "Número",
    "cpf": "CPF",
    "email": "E-mail",
    "telefone": "Telefone",
    "endereco": "Endereço (dividido em campos)",
}
LIMITES = {"titulo": 300, "descricao": 2000, "opcao": 200, "opcoes": 100, "perguntas": 300, "secoes": 50}
_ID = re.compile(r"[A-Za-z0-9_-]{1,60}")


class EstruturaInvalida(ValueError):
    pass


def _onde(secoes: list, si: int, pi: int | None = None) -> str:
    s = secoes[si] if si < len(secoes) and isinstance(secoes[si], dict) else {}
    t = s.get("titulo")
    nome = f'"{t.strip()}"' if isinstance(t, str) and t.strip() else str(si + 1)
    return f"Seção {nome}" if pi is None else f"Seção {nome}, pergunta {pi + 1}"


def _texto(valor, maximo: int, erro_longo: str, prefixo: str = "", obrigatorio: str | None = None,
           opcional: bool = False) -> str | None:
    if valor is None and opcional:
        return None
    if not isinstance(valor, str):
        raise EstruturaInvalida(f"{prefixo}Estrutura inválida.")
    t = valor.strip()
    if obrigatorio and not t:
        raise EstruturaInvalida(prefixo + obrigatorio)
    if len(t) > maximo:
        raise EstruturaInvalida(prefixo + erro_longo)
    return t


def _id(valor, prefixo: str) -> str:
    if not isinstance(valor, str) or not _ID.fullmatch(valor):
        raise EstruturaInvalida(prefixo + "Identificador inválido.")
    return valor


def validar_estrutura(entrada) -> dict:
    """Confere e normaliza a estrutura enviada pelo editor. Levanta EstruturaInvalida com a primeira inconsistência."""
    if not isinstance(entrada, dict):
        raise EstruturaInvalida("Estrutura inválida.")
    titulo = _texto(entrada.get("titulo"), LIMITES["titulo"], "Título muito longo.",
                    obrigatorio="Informe o título do formulário.")
    descricao = _texto(entrada.get("descricao"), LIMITES["descricao"] * 2, "Descrição muito longa.")
    final = _texto(entrada.get("mensagemFinal"), LIMITES["descricao"], "Mensagem final muito longa.")
    brutas = entrada.get("secoes")
    if not isinstance(brutas, list):
        raise EstruturaInvalida("Estrutura inválida.")
    if not brutas:
        raise EstruturaInvalida("O formulário precisa de pelo menos uma seção.")
    if len(brutas) > LIMITES["secoes"]:
        raise EstruturaInvalida("Seções demais.")

    ids, anteriores, total, secoes = set(), {}, 0, []
    for si, s in enumerate(brutas):
        local_s = f"{_onde(brutas, si)}: "
        if not isinstance(s, dict):
            raise EstruturaInvalida(local_s + "Estrutura inválida.")
        sid = _id(s.get("id"), local_s)
        s_titulo = _texto(s.get("titulo"), LIMITES["titulo"], "Título da seção muito longo.", local_s)
        s_desc = _texto(s.get("descricao"), LIMITES["descricao"], "Texto muito longo (máx. 2000 caracteres).", local_s,
                        opcional=True)
        lista = s.get("perguntas")
        if not isinstance(lista, list) or len(lista) > LIMITES["perguntas"]:
            raise EstruturaInvalida(local_s + "Estrutura inválida.")
        if sid in ids:
            raise EstruturaInvalida(f"{_onde(brutas, si)}: identificador repetido.")
        ids.add(sid)
        perguntas = []
        for pi, p in enumerate(lista):
            total += 1
            local = f"{_onde(brutas, si, pi)}: "
            if not isinstance(p, dict):
                raise EstruturaInvalida(local + "Estrutura inválida.")
            pid = _id(p.get("id"), local)
            p_titulo = _texto(p.get("titulo"), LIMITES["titulo"], "Pergunta muito longa.", local,
                              obrigatorio="A pergunta está sem texto.")
            p_desc = _texto(p.get("descricao"), LIMITES["descricao"], "Texto muito longo (máx. 2000 caracteres).",
                            local, opcional=True)
            tipo = p.get("tipo")
            if tipo not in TIPOS_PERGUNTA:
                raise EstruturaInvalida(local + "Tipo de pergunta inválido.")
            if not isinstance(p.get("obrigatoria"), bool):
                raise EstruturaInvalida(local + "Estrutura inválida.")
            if pid in ids:
                raise EstruturaInvalida(local + "identificador repetido.")
            ids.add(pid)

            opcoes = None
            if tipo in COM_OPCOES:
                brutas_op = p.get("opcoes") or []
                if not isinstance(brutas_op, list) or any(not isinstance(o, str) for o in brutas_op):
                    raise EstruturaInvalida(local + "Estrutura inválida.")
                if len(brutas_op) > LIMITES["opcoes"]:
                    raise EstruturaInvalida(local + "Opções demais.")
                opcoes = [o.strip() for o in brutas_op]
                if any(len(o) > LIMITES["opcao"] for o in opcoes):
                    raise EstruturaInvalida(local + "Opção muito longa.")
                if not opcoes:
                    raise EstruturaInvalida(local + "inclua pelo menos uma opção.")
                if any(not o for o in opcoes):
                    raise EstruturaInvalida(local + "há uma opção sem texto.")
                if len({o.lower() for o in opcoes}) != len(opcoes):
                    raise EstruturaInvalida(local + "há opções repetidas.")

            condicao = None
            c = p.get("condicao")
            if c:
                if not isinstance(c, dict) or not isinstance(c.get("opcao"), str):
                    raise EstruturaInvalida(local + "Estrutura inválida.")
                origem = anteriores.get(c.get("perguntaId"))
                if origem is None:
                    raise EstruturaInvalida(local + "a condição precisa apontar para uma pergunta de escolha que "
                                                    "venha antes dela.")
                if c["opcao"] not in origem["opcoes"]:
                    raise EstruturaInvalida(local + "a opção escolhida na condição não existe mais na pergunta "
                                                    f"\"{origem['titulo']}\".")
                condicao = {"perguntaId": origem["id"], "opcao": c["opcao"]}

            pergunta = {"id": pid, "titulo": p_titulo}
            if p_desc:
                pergunta["descricao"] = p_desc
            pergunta.update(tipo=tipo, obrigatoria=p["obrigatoria"])
            if opcoes is not None:
                pergunta["opcoes"] = opcoes
            if condicao:
                pergunta["condicao"] = condicao
            perguntas.append(pergunta)
            if opcoes is not None:
                anteriores[pid] = pergunta
        secao = {"id": sid, "titulo": s_titulo}
        if s_desc:
            secao["descricao"] = s_desc
        secao["perguntas"] = perguntas
        secoes.append(secao)

    if total == 0:
        raise EstruturaInvalida("O formulário precisa de pelo menos uma pergunta.")
    if total > LIMITES["perguntas"]:
        raise EstruturaInvalida(f"O formulário pode ter no máximo {LIMITES['perguntas']} perguntas.")
    return {"titulo": titulo, "descricao": descricao, "mensagemFinal": final, "secoes": secoes}


def atual() -> V2CofFormulario | None:
    return V2CofFormulario.query.filter_by(atual=True).order_by(V2CofFormulario.versao.desc()).first()


def versoes() -> list[dict]:
    """Versões publicadas, da mais nova para a mais antiga, com o número de respostas de cada uma."""
    contagem = dict(db.session.query(V2CofResposta.formulario_id, func.count(V2CofResposta.envio_id))
                    .group_by(V2CofResposta.formulario_id).all())
    return [{"f": f, "respostas": contagem.get(f.id, 0)}
            for f in V2CofFormulario.query.order_by(V2CofFormulario.versao.desc()).all()]


def publicar(entrada, pessoa, versao_base: int) -> int:
    """Grava a versão nova e devolve o número dela. Levanta EstruturaInvalida com o motivo quando não dá."""
    estrutura = validar_estrutura(entrada)
    em_uso = atual()
    numero_atual = em_uso.versao if em_uso else 0
    if numero_atual != versao_base:
        raise EstruturaInvalida(f"Outra pessoa publicou a versão {numero_atual} enquanto você editava. Recarregue a "
                                "página para editar a versão mais nova.")
    if em_uso is not None and em_uso.estrutura_dict == estrutura:
        raise EstruturaInvalida("Nenhuma alteração para publicar.")
    proxima = (db.session.query(func.max(V2CofFormulario.versao)).scalar() or 0) + 1
    V2CofFormulario.query.filter_by(atual=True).update({"atual": False})
    db.session.add(V2CofFormulario(versao=proxima, estrutura=json.dumps(estrutura, ensure_ascii=False), atual=True,
                                   criado_por=pessoa.id if pessoa else None))
    db.session.commit()
    return proxima

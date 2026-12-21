"""Contratos de franquia no BestPipe (fase 4b do envio de COF, 2.0.0-alfa.27).

Mesmas regras do envio-cof (src/lib/contratos.ts; as variáveis e o parágrafo de qualificação estão em
cof_contratos_core.py):
- um modelo de contrato (PDF com campos) por tipo; versão nova vira a atual e as antigas ficam guardadas;
- as variáveis vêm preenchidas com o envio da COF, o formulário de qualificação e, para o que faltar, os contratos e
  aditivos gerados antes para o mesmo candidato; o time confere, completa e gera o PDF;
- o PDF vai para o R2 em contratos/{id}.pdf; excluir é só do admin master e é lógico.

Até a virada (chave das páginas do candidato desligada) nada aqui grava: "Gerar contrato" só devolve a prévia do PDF.
"""

from __future__ import annotations

import json
import re

from ..models import db, utcnow
from . import cof_arquivos, cof_pdf
from . import cof_contratos_core as core
from .cof_envio import ErroEnvio, data_extenso
from .cof_models import (V2CofAditivoGerado, V2CofContrato, V2CofEnvio, V2CofModelo, V2CofModeloContrato,
                         V2CofPessoa, V2CofResposta, new_id)
from .cof_telas import MODELO, UUID, arquivo, cpf as mascara_cpf, digits, telefone as mascara_telefone

TIPOS = tuple(MODELO)


# --- modelos ---------------------------------------------------------------------------------------------------

def modelo_atual(tipo: str) -> V2CofModeloContrato | None:
    return (V2CofModeloContrato.query.filter_by(tipo=tipo, atual=True)
            .order_by(V2CofModeloContrato.versao.desc()).first())


def campos(modelo: V2CofModeloContrato) -> list[dict]:
    try:
        lista = json.loads(modelo.campos or "[]")
    except ValueError:
        return []
    return [c for c in lista if isinstance(c, dict) and c.get("chave")]


def versoes() -> dict[str, list[V2CofModeloContrato]]:
    out = {tipo: [] for tipo in TIPOS}
    for m in V2CofModeloContrato.query.order_by(V2CofModeloContrato.tipo, V2CofModeloContrato.versao.desc()).all():
        out.setdefault(m.tipo, []).append(m)
    return out


def iniciar_upload(tipo: str, tamanho: int) -> tuple[str, str]:
    from .cof_envio import iniciar_upload as iniciar

    return iniciar(tipo, tamanho, pasta="modelos-contrato")


def concluir_upload(tipo: str, chave: str, nome_arquivo: str, pessoa: V2CofPessoa) -> tuple[V2CofModeloContrato, int,
                                                                                            list]:
    """Confere o PDF que chegou ao R2 e grava a versão nova, com as variáveis do modelo."""
    if tipo not in MODELO or not re.fullmatch(rf"modelos-contrato/{tipo}/[0-9a-f-]{{36}}\.pdf", chave or ""):
        raise ErroEnvio("Upload inválido.")
    try:
        data = cof_arquivos.read(chave)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("O arquivo não chegou ao armazenamento. Tente de novo.") from exc
    try:
        paginas, lista = cof_pdf.validar_modelo_contrato(data)
    except cof_pdf.ModeloInvalido as exc:
        try:
            cof_arquivos.delete(chave)
        except cof_arquivos.R2Error:
            pass
        raise ErroEnvio(str(exc)) from exc
    ultima = (db.session.query(db.func.max(V2CofModeloContrato.versao))
              .filter(V2CofModeloContrato.tipo == tipo).scalar() or 0)
    V2CofModeloContrato.query.filter_by(tipo=tipo, atual=True).update({"atual": False})
    modelo = V2CofModeloContrato(id=new_id(), tipo=tipo, versao=ultima + 1, r2_key=chave,
                                 nome_arquivo=(nome_arquivo or "")[:200] or None, tamanho_bytes=len(data),
                                 sha256=cof_pdf.sha256(data), campos=json.dumps(lista, ensure_ascii=False),
                                 atual=True, enviado_por=pessoa.id)
    db.session.add(modelo)
    db.session.commit()
    return modelo, paginas, [c["nome"] for c in lista]


def variaveis_do_modelo(modelo: V2CofModeloContrato) -> list[dict]:
    """Variáveis do modelo para a tela: em `conhecida` as que vêm preenchidas sozinhas."""
    return [{"rotulo": core.rotulo_do_campo(c), "nome": c.get("nome") or c["chave"],
             "conhecida": bool(core.variavel_conhecida(c["chave"]) or c["chave"] == core.CAMPO_QUALIFICACAO)}
            for c in campos(modelo)]


def paragrafo_do_modelo(lista: list[dict]) -> str | None:
    """Rótulo do parágrafo de qualificação, se o modelo tiver o campo dele."""
    campo = next((c for c in lista if c["chave"] == core.CAMPO_QUALIFICACAO), None)
    return (campo.get("texto") or core.ROTULO_QUALIFICACAO_PADRAO) if campo else None


# --- candidato e valores iniciais ------------------------------------------------------------------------------

def envio_para_contrato(envio_id: str | None) -> V2CofEnvio | None:
    if not UUID.match(envio_id or ""):
        return None
    envio = db.session.get(V2CofEnvio, envio_id)
    return envio if envio is not None and envio.excluido_em is None else None


def tipo_da_cof(envio: V2CofEnvio) -> str | None:
    modelo = db.session.get(V2CofModelo, envio.modelo_cof_id)
    return modelo.tipo if modelo else None


def _respostas(envio: V2CofEnvio) -> dict | None:
    linha = V2CofResposta.query.filter_by(envio_id=envio.id).first()
    try:
        dados = json.loads(linha.respostas) if linha else None
    except ValueError:
        return None
    return dados if isinstance(dados, dict) else None


def _anteriores(envio: V2CofEnvio) -> list[dict]:
    """Valores dos contratos e aditivos gerados para o candidato (não excluídos), do mais recente ao mais antigo."""
    docs = []
    for model in (V2CofContrato, V2CofAditivoGerado):
        docs += (model.query.filter_by(envio_id=envio.id, excluido_em=None)
                 .order_by(model.gerado_em.desc()).limit(5).all())
    docs.sort(key=lambda d: d.gerado_em, reverse=True)
    out = []
    for d in docs:
        try:
            valores = json.loads(d.valores or "{}")
        except ValueError:
            continue
        if isinstance(valores, dict):
            out.append(valores)
    return out


def valores_iniciais(lista: list[dict], tipo: str | None, envio: V2CofEnvio | None) -> dict[str, tuple[str, str | None]]:
    """(valor, origem) de cada pergunta: o envio da COF, o formulário de qualificação e, para o que ainda faltar,
    os documentos gerados antes para o mesmo candidato."""
    dados = {
        "nome": envio.nome_completo if envio else None,
        "cpf": mascara_cpf(envio.cpf) if envio and envio.cpf else None,
        "email": envio.email if envio else None,
        "telefone": mascara_telefone(envio.telefone) if envio else None,
        "respostas": _respostas(envio) if envio else None,
        "modelo": MODELO.get(tipo) if tipo else None,
        "data_extenso": data_extenso(utcnow()),
    }
    anteriores = _anteriores(envio) if envio else []
    feminino = core.feminino_pela_nacionalidade(core.valor_inicial("nacionalidade_contrato", dados)[0])
    out = {}
    for campo in lista:
        valor, origem = core.valor_inicial(campo["chave"], dados)
        # O CPF do formulário vem só com números; nas listas, a resposta vira a opção equivalente do PDF.
        valor = core.valor_nas_opcoes(mascara_cpf(valor) if re.fullmatch(r"\d{11}", valor) else valor, campo, feminino)
        origem = origem if valor else None
        if not valor:
            valor = core.valor_nas_opcoes(core.valor_de_documento_anterior(campo["chave"], anteriores), campo, feminino)
            origem = "anterior" if valor else None
        out[campo["chave"]] = (valor, origem)
    return out


def campos_com_valores(modelo: V2CofModeloContrato, tipo: str, envio: V2CofEnvio | None,
                       base: dict | None = None) -> list[dict]:
    """Perguntas da tela com o valor inicial e a origem. `base`: valores de um contrato gerado antes, para editar e
    gerar de novo (mantêm a origem quando são os mesmos que a plataforma traria)."""
    lista = core.variaveis_do_modelo(campos(modelo))
    iniciais = valores_iniciais(lista, tipo, envio)
    out = []
    for c in lista:
        inicial, origem = iniciais.get(c["chave"], ("", None))
        valor = inicial
        if base is not None and c["chave"] in base:
            valor = str(base[c["chave"]] or "")
        out.append({"chave": c["chave"], "nome": c.get("nome") or c["chave"], "rotulo": core.rotulo_do_campo(c),
                    "inicial": inicial, "valor": valor, "origem": origem, "origem_rotulo": core.ORIGEM.get(origem),
                    "opcoes": c.get("opcoes"), "livre": bool(c.get("livre")),
                    "variavel": core.variavel_conhecida(c["chave"]) or "",
                    "longo": not c.get("opcoes") and (len(valor) > 60 or bool(
                        re.search(r"endereco|clausula|observa|descri", c["chave"], re.I)))})
    return out


def buscar_candidatos(q: str, limite: int = 20) -> list[tuple[V2CofEnvio, str | None]]:
    """Candidatos por nome, e-mail ou CPF (sem busca, os mais recentes). Envios excluídos ficam de fora."""
    query = (V2CofEnvio.query.filter(V2CofEnvio.excluido_em.is_(None))
             .outerjoin(V2CofModelo, V2CofModelo.id == V2CofEnvio.modelo_cof_id).add_columns(V2CofModelo.tipo))
    t = (q or "").strip()[:100]
    if t:
        termo = "%" + re.sub(r"([\\%_])", r"\\\1", t.lower()) + "%"
        cond = [db.func.lower(V2CofEnvio.nome_completo).like(termo, escape="\\"),
                db.func.lower(V2CofEnvio.email).like(termo, escape="\\")]
        d = digits(t)
        if len(d) >= 3:
            cond.append(V2CofEnvio.cpf.like(f"%{d}%"))
        query = query.filter(db.or_(*cond))
    return query.order_by(V2CofEnvio.enviado_em.desc()).limit(limite).all()


# --- gerar -----------------------------------------------------------------------------------------------------

def nome_do_franqueado(valores: dict) -> str:
    chave = next((k for k, v in valores.items() if core.variavel_conhecida(k) == "nome_contrato" and v), None)
    return valores[chave] if chave else "Sem nome"


def nome_arquivo(nome_franqueado: str, tipo: str) -> str:
    """"contrato-maria-da-silva-home-office.pdf"."""
    trecho = arquivo(nome_franqueado).lower()
    trecho = re.sub(r"[^a-z0-9]+", "-", trecho).strip("-")[:60].rstrip("-")
    return f"contrato-{trecho or 'franqueado'}-{tipo.replace('_', '-')}.pdf"


def pdf_do_modelo(r2_key: str, valores: dict) -> bytes:
    """Preenche o PDF do modelo (contrato ou aditivo), com o parágrafo de qualificação em texto corrido."""
    try:
        original = cof_arquivos.read(r2_key)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("Não foi possível ler o modelo no armazenamento. Tente de novo.") from exc
    try:
        return cof_pdf.gerar_contrato_pdf(original, valores, {
            core.CAMPO_QUALIFICACAO: lambda rotulo: core.montar_qualificacao(core.por_variavel(valores),
                                                                              rotulo or None)})
    except Exception as exc:
        raise ErroEnvio("Não foi possível gerar o PDF a partir do modelo atual.") from exc


def preparar(tipo: str, modelo_id: str, envio_id: str | None, valores: dict) -> tuple[V2CofModeloContrato,
                                                                                        V2CofEnvio | None, dict]:
    """Confere o pedido de geração: modelo atual do tipo (o mesmo da tela), candidato e valores."""
    if tipo not in MODELO:
        raise ErroEnvio("Tipo de modelo inválido.")
    modelo = modelo_atual(tipo)
    if modelo is None:
        raise ErroEnvio("Não há modelo de contrato para esse tipo. Peça ao admin master para subir o PDF.")
    if modelo.id != modelo_id:
        raise ErroEnvio("O modelo de contrato foi atualizado enquanto você preenchia. Recarregue a página e confira "
                        "os campos.")
    envio = None
    if envio_id:
        envio = envio_para_contrato(envio_id)
        if envio is None:
            raise ErroEnvio("Candidato não encontrado.")
    if not cof_arquivos.configured():
        raise ErroEnvio("O acesso aos arquivos da COF (R2) não está configurado.")
    try:
        limpos = core.limpar_valores(core.variaveis_do_modelo(campos(modelo)), valores)
    except ValueError as exc:
        raise ErroEnvio(str(exc)) from exc
    return modelo, envio, limpos


def previa(modelo: V2CofModeloContrato, valores: dict) -> bytes:
    """O PDF do contrato sem gravar nada (antes da virada)."""
    return pdf_do_modelo(modelo.r2_key, valores)


def gerar(modelo: V2CofModeloContrato, envio: V2CofEnvio | None, valores: dict, pessoa: V2CofPessoa) -> V2CofContrato:
    pdf = pdf_do_modelo(modelo.r2_key, valores)
    contrato_id = new_id()
    chave = f"contratos/{contrato_id}.pdf"
    try:
        cof_arquivos.save(chave, pdf)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("Não foi possível salvar o PDF no armazenamento. Tente de novo.") from exc
    contrato = V2CofContrato(id=contrato_id, envio_id=envio.id if envio else None, modelo_contrato_id=modelo.id,
                             nome_franqueado=nome_do_franqueado(valores)[:200],
                             valores=json.dumps(valores, ensure_ascii=False), pdf_r2_key=chave,
                             pdf_sha256=cof_pdf.sha256(pdf), gerado_por=pessoa.id, gerado_em=utcnow())
    db.session.add(contrato)
    db.session.commit()
    return contrato


# --- lista e exclusão ------------------------------------------------------------------------------------------

def contrato(contrato_id: str) -> V2CofContrato | None:
    if not UUID.match(contrato_id or ""):
        return None
    item = db.session.get(V2CofContrato, contrato_id)
    return item if item is not None and item.excluido_em is None else None


def valores(item: V2CofContrato) -> dict:
    try:
        dados = json.loads(item.valores or "{}")
    except ValueError:
        return {}
    return dados if isinstance(dados, dict) else {}


def listar(q: str = "", limite: int = 200) -> list[dict]:
    """Contratos gerados (não excluídos), do mais recente ao mais antigo, com busca pelo nome do franqueado."""
    query = (db.session.query(V2CofContrato, V2CofModeloContrato, V2CofEnvio)
             .join(V2CofModeloContrato, V2CofModeloContrato.id == V2CofContrato.modelo_contrato_id)
             .outerjoin(V2CofEnvio, V2CofEnvio.id == V2CofContrato.envio_id)
             .filter(V2CofContrato.excluido_em.is_(None)))
    t = (q or "").strip()[:100]
    if t:
        termo = "%" + re.sub(r"([\\%_])", r"\\\1", t.lower()) + "%"
        query = query.filter(db.func.lower(V2CofContrato.nome_franqueado).like(termo, escape="\\"))
    out = []
    for c, m, e in query.order_by(V2CofContrato.gerado_em.desc()).limit(limite).all():
        out.append({"c": c, "tipo": m.tipo, "versao": m.versao,
                    "envio_id": e.id if e is not None and e.excluido_em is None else None})
    return out


def excluir(item: V2CofContrato, pessoa: V2CofPessoa) -> bool:
    """Exclusão lógica: some das listas e o PDF deixa de ser servido; a linha e o arquivo ficam guardados."""
    if item.excluido_em is not None:
        return False
    item.excluido_em = utcnow()
    item.excluido_por = pessoa.id
    db.session.commit()
    return True

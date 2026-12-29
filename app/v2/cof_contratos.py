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
from .cof_models import (V2CofAditivo, V2CofAditivoGerado, V2CofContrato, V2CofEnvio, V2CofModelo,
                         V2CofModeloAditivo, V2CofModeloContrato, V2CofPessoa, V2CofResposta, new_id)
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
    # COF cancelada: o formulário passou para a nova, então o contrato sai com os dados dela (2.0.0-alfa.183)
    while envio is not None and envio.substituida_por and not envio.qualificacao_preenchida_em:
        envio = db.session.get(V2CofEnvio, envio.substituida_por)
    return envio if envio is not None and envio.excluido_em is None else None


def tipo_da_cof(envio: V2CofEnvio) -> str | None:
    modelo = db.session.get(V2CofModelo, envio.modelo_cof_id)
    return modelo.tipo if modelo else None


def tipo_sem_pdf(envio: V2CofEnvio | None) -> str | None:
    """Tipo da COF do candidato, quando ainda não há contrato em PDF dele (2.0.0-alfa.219). Nesse caso não se gera nenhum
    contrato: sair o do outro tipo seria o contrato errado."""
    tipo = tipo_da_cof(envio) if envio is not None else None
    return tipo if tipo and modelo_atual(tipo) is None else None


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


def buscar_candidatos(q: str, limite: int = 20, so_com_formulario: bool = False) -> list[tuple[V2CofEnvio, str | None]]:
    """Candidatos por nome, e-mail ou CPF (sem busca, os mais recentes). Envios excluídos ficam de fora; com
    so_com_formulario, só quem já preencheu o formulário de qualificação (contrato, desde a 2.0.0-alfa.53)."""
    query = V2CofEnvio.query.filter(V2CofEnvio.excluido_em.is_(None), db.or_(
        V2CofEnvio.cancelada_em.is_(None), V2CofEnvio.qualificacao_preenchida_em.isnot(None)))
    if so_com_formulario:
        query = query.filter(V2CofEnvio.qualificacao_preenchida_em.isnot(None))
    query = (query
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
        if (da_cof := tipo_sem_pdf(envio)) is not None:
            raise ErroEnvio(f"A COF deste cliente é de {MODELO[da_cof]}, e ainda não há contrato em PDF desse tipo.")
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


# --- aditivos --------------------------------------------------------------------------------------------------
# O admin master cria cada aditivo com um nome e o PDF (as mesmas regras do modelo de contrato: os campos viram
# variáveis e as versões nunca são apagadas). Qualquer pessoa do time gera o aditivo de um candidato.

TAMANHO_NOME_ADITIVO = 120


def listar_aditivos() -> list[dict]:
    """Aditivos ativos, em ordem alfabética, com as versões (da mais nova para a mais antiga)."""
    lista = (V2CofAditivo.query.filter(V2CofAditivo.excluido_em.is_(None))
             .order_by(db.func.lower(V2CofAditivo.nome)).all())
    versoes = {}
    if lista:
        for m in (V2CofModeloAditivo.query.filter(V2CofModeloAditivo.aditivo_id.in_([a.id for a in lista]))
                  .order_by(V2CofModeloAditivo.versao.desc()).all()):
            versoes.setdefault(m.aditivo_id, []).append(m)
    out = []
    for a in lista:
        vs = versoes.get(a.id, [])
        out.append({"a": a, "versoes": vs, "atual": next((m for m in vs if m.atual), None)})
    return out


def aditivo_com_modelo_atual(aditivo_id: str) -> tuple[V2CofAditivo, V2CofModeloAditivo] | None:
    if not UUID.match(aditivo_id or ""):
        return None
    aditivo = db.session.get(V2CofAditivo, aditivo_id)
    if aditivo is None or aditivo.excluido_em is not None:
        return None
    modelo = V2CofModeloAditivo.query.filter_by(aditivo_id=aditivo.id, atual=True).first()
    return (aditivo, modelo) if modelo else None


def iniciar_upload_aditivo(tamanho: int) -> tuple[str, str]:
    if tamanho <= 0:
        raise ErroEnvio("Arquivo vazio.")
    if tamanho > cof_pdf.TAMANHO_MAXIMO:
        raise ErroEnvio("O arquivo passa de 25 MB.")
    if not cof_arquivos.configured():
        raise ErroEnvio("O acesso aos arquivos da COF (R2) não está configurado.")
    chave = f"modelos-aditivo/{new_id()}.pdf"
    return chave, cof_arquivos.url(chave, seconds=600, method="PUT")


def _apagar(chave: str) -> None:
    try:
        cof_arquivos.delete(chave)
    except cof_arquivos.R2Error:
        pass


def concluir_upload_aditivo(nome: str | None, aditivo_id: str | None, chave: str, nome_arquivo: str,
                            pessoa: V2CofPessoa) -> tuple[V2CofModeloAditivo, V2CofAditivo, list]:
    """Confere o PDF e grava a versão nova. Com `nome`, cria o aditivo junto (versão 1); com `aditivo_id`, vira a
    versão atual desse aditivo."""
    if not re.fullmatch(r"modelos-aditivo/[0-9a-f-]{36}\.pdf", chave or ""):
        raise ErroEnvio("Upload inválido.")
    nome = re.sub(r"\s+", " ", nome or "").strip()
    if not aditivo_id:
        if not nome:
            raise ErroEnvio("Dê um nome para o aditivo.")
        if len(nome) > TAMANHO_NOME_ADITIVO:
            raise ErroEnvio(f"Nome muito longo (máx. {TAMANHO_NOME_ADITIVO} caracteres).")
    try:
        data = cof_arquivos.read(chave)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("O arquivo não chegou ao armazenamento. Tente de novo.") from exc
    try:
        _, lista = cof_pdf.validar_modelo_contrato(data)
    except cof_pdf.ModeloInvalido as exc:
        _apagar(chave)
        raise ErroEnvio(str(exc)) from exc
    if aditivo_id:
        aditivo = db.session.get(V2CofAditivo, aditivo_id) if UUID.match(aditivo_id) else None
        if aditivo is None or aditivo.excluido_em is not None:
            _apagar(chave)
            raise ErroEnvio("Aditivo não encontrado.")
    else:
        repetido = V2CofAditivo.query.filter(V2CofAditivo.excluido_em.is_(None),
                                             db.func.lower(V2CofAditivo.nome) == nome.lower()).first()
        if repetido is not None:
            _apagar(chave)
            raise ErroEnvio("Já existe um aditivo com esse nome.")
        aditivo = V2CofAditivo(id=new_id(), nome=nome, criado_por=pessoa.id)
        db.session.add(aditivo)
        db.session.flush()
    ultima = (db.session.query(db.func.max(V2CofModeloAditivo.versao))
              .filter(V2CofModeloAditivo.aditivo_id == aditivo.id).scalar() or 0)
    V2CofModeloAditivo.query.filter_by(aditivo_id=aditivo.id, atual=True).update({"atual": False})
    modelo = V2CofModeloAditivo(id=new_id(), aditivo_id=aditivo.id, versao=ultima + 1, r2_key=chave,
                                nome_arquivo=(nome_arquivo or "")[:200] or None, tamanho_bytes=len(data),
                                sha256=cof_pdf.sha256(data), campos=json.dumps(lista, ensure_ascii=False),
                                atual=True, enviado_por=pessoa.id)
    db.session.add(modelo)
    db.session.commit()
    return modelo, aditivo, [c["nome"] for c in lista]


def excluir_aditivo(aditivo: V2CofAditivo, pessoa: V2CofPessoa) -> bool:
    """Some da tela e da geração; as versões e os aditivos já gerados ficam guardados."""
    if aditivo.excluido_em is not None:
        return False
    aditivo.excluido_em = utcnow()
    aditivo.excluido_por = pessoa.id
    db.session.commit()
    return True


def preparar_aditivo(aditivo_id: str, modelo_id: str, envio_id: str | None,
                     valores: dict) -> tuple[V2CofAditivo, V2CofModeloAditivo, V2CofEnvio | None, dict]:
    atual = aditivo_com_modelo_atual(aditivo_id)
    if atual is None:
        raise ErroEnvio("Aditivo não encontrado ou sem PDF.")
    aditivo, modelo = atual
    if modelo.id != modelo_id:
        raise ErroEnvio("O PDF do aditivo foi atualizado enquanto você preenchia. Recarregue a página e confira os "
                        "campos.")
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
    return aditivo, modelo, envio, limpos


def gerar_aditivo(modelo: V2CofModeloAditivo, envio: V2CofEnvio | None, valores: dict,
                  pessoa: V2CofPessoa) -> V2CofAditivoGerado:
    pdf = pdf_do_modelo(modelo.r2_key, valores)
    doc_id = new_id()
    chave = f"aditivos/{doc_id}.pdf"
    try:
        cof_arquivos.save(chave, pdf)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("Não foi possível salvar o PDF no armazenamento. Tente de novo.") from exc
    doc = V2CofAditivoGerado(id=doc_id, envio_id=envio.id if envio else None, modelo_aditivo_id=modelo.id,
                             nome_franqueado=nome_do_franqueado(valores)[:200],
                             valores=json.dumps(valores, ensure_ascii=False), pdf_r2_key=chave,
                             pdf_sha256=cof_pdf.sha256(pdf), gerado_por=pessoa.id, gerado_em=utcnow())
    db.session.add(doc)
    db.session.commit()
    return doc


def nome_arquivo_aditivo(nome_aditivo: str, nome_franqueado: str) -> str:
    """"aditivo-prorrogacao-de-prazo-maria-da-silva.pdf"."""
    def trecho(t, n):
        return re.sub(r"[^a-z0-9]+", "-", arquivo(t).lower()).strip("-")[:n].rstrip("-")
    meio = re.sub(r"^aditivo(-|$)", "", trecho(nome_aditivo, 40))
    return f"aditivo-{meio + '-' if meio else ''}{trecho(nome_franqueado, 60) or 'franqueado'}.pdf"


def aditivo_gerado(doc_id: str) -> V2CofAditivoGerado | None:
    if not UUID.match(doc_id or ""):
        return None
    item = db.session.get(V2CofAditivoGerado, doc_id)
    return item if item is not None and item.excluido_em is None else None


def listar_aditivos_gerados(q: str = "", limite: int = 200) -> list[dict]:
    query = (db.session.query(V2CofAditivoGerado, V2CofModeloAditivo, V2CofAditivo, V2CofEnvio)
             .join(V2CofModeloAditivo, V2CofModeloAditivo.id == V2CofAditivoGerado.modelo_aditivo_id)
             .join(V2CofAditivo, V2CofAditivo.id == V2CofModeloAditivo.aditivo_id)
             .outerjoin(V2CofEnvio, V2CofEnvio.id == V2CofAditivoGerado.envio_id)
             .filter(V2CofAditivoGerado.excluido_em.is_(None)))
    t = (q or "").strip()[:100]
    if t:
        termo = "%" + re.sub(r"([\\%_])", r"\\\1", t.lower()) + "%"
        query = query.filter(db.func.lower(V2CofAditivoGerado.nome_franqueado).like(termo, escape="\\"))
    return [{"c": g, "aditivo": a.nome, "versao": m.versao,
             "envio_id": e.id if e is not None and e.excluido_em is None else None}
            for g, m, a, e in query.order_by(V2CofAditivoGerado.gerado_em.desc()).limit(limite).all()]


def excluir_aditivo_gerado(item: V2CofAditivoGerado, pessoa: V2CofPessoa) -> bool:
    if item.excluido_em is not None:
        return False
    item.excluido_em = utcnow()
    item.excluido_por = pessoa.id
    db.session.commit()
    return True

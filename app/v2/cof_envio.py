"""Criar e acompanhar a COF no BestPipe (fase 4 do envio de COF, 2.0.0-alfa.26).

Mesmas regras do envio-cof (src/lib/envios.ts, situacao.ts e validacao.ts):
- dados do candidato: nome e sobrenome só com letras (5 a 120 caracteres), CPF válido (guardado só com números),
  e-mail em minúsculas, telefone com DDD válido (celular com 9 na frente), modelo home_office ou sala_comercial;
- a COF sai do modelo atual do tipo escolhido, com nome, CPF, e-mail, data por extenso e o ID da COF; o PDF vai para
  o R2 em envios/{id}.pdf e o link do candidato é um token aleatório de 43 caracteres;
- o time manda o link pelo WhatsApp, copia, ou envia por e-mail (email_envio.py; desligado até o master ligar);
- negociação e status da qualificação mudam com registro no histórico (de/para e quem mudou);
- excluir é só do admin master e é lógico: o registro, o PDF e o histórico ficam como prova de entrega.

Até a virada (chave das páginas do candidato desligada) nada aqui grava: "Nova COF" só gera a prévia do PDF, para o
time conferir o gerador com os modelos reais.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime

from flask import current_app, url_for

from ..models import db, utcnow
from ..pipedrive import to_brasilia
from . import cof_arquivos, cof_mensagens, cof_pdf
from .cof_formulario import cpf_valido
from .cof_models import V2CofEnvio, V2CofEvento, V2CofModelo, V2CofPessoa, V2CofResposta, new_id
from .cof_telas import MODELO, NEGOCIACAO, STATUS_QUALIFICACAO, cpf as mascara_cpf, digits, do_lead

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
DDDS = {11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46,
        47, 48, 49, 51, 53, 54, 55, 61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85,
        86, 87, 88, 89, 91, 92, 93, 94, 95, 96, 97, 98, 99}
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
CAMPOS = ("nome_completo", "cpf", "email", "telefone", "modelo")


class ErroEnvio(Exception):
    pass


# --- validação -------------------------------------------------------------------------------------------------

def telefone_valido(valor: str) -> bool:
    d = digits(valor)
    if len(d) not in (10, 11) or int(d[:2]) not in DDDS:
        return False
    if len(d) == 11 and d[2] != "9":
        return False
    return not re.fullmatch(r"(\d)\1+", d[2:])


def _so_letras(nome: str) -> bool:
    return all(ch.isalpha() or unicodedata.category(ch).startswith("M") or ch in "' .-" for ch in nome)


def validar(form) -> tuple[dict, dict]:
    """(dados limpos, erros por campo), como o envioSchema do envio-cof."""
    get = lambda k: str(form.get(k) or "").strip()  # noqa: E731
    dados, erros = {}, {}
    nome = re.sub(r"\s+", " ", get("nome_completo"))
    if len(nome) < 5:
        erros["nome_completo"] = "Informe o nome completo."
    elif len(nome) > 120:
        erros["nome_completo"] = "Nome muito longo (máx. 120 caracteres)."
    elif len(nome.split(" ")) < 2:
        erros["nome_completo"] = "Informe nome e sobrenome."
    elif not _so_letras(nome):
        erros["nome_completo"] = "Use apenas letras no nome."
    dados["nome_completo"] = nome

    cpf = get("cpf")
    if not cpf:
        erros["cpf"] = "Informe o CPF."
    elif not cpf_valido(cpf):
        erros["cpf"] = "CPF inválido. Confira os números."
    dados["cpf"] = digits(cpf)

    email = get("email").lower()
    if not EMAIL.match(email) or len(email) > 200:
        erros["email"] = "E-mail inválido."
    dados["email"] = email

    telefone = get("telefone")
    if not telefone_valido(telefone):
        erros["telefone"] = "Telefone inválido. Use DDD + número."
    dados["telefone"] = digits(telefone)

    modelo = get("modelo")
    if modelo not in MODELO:
        erros["modelo"] = "Escolha o modelo."
    dados["modelo"] = modelo
    return dados, erros


# --- quem envia ------------------------------------------------------------------------------------------------

def pessoa_de(user, criar: bool = True) -> V2CofPessoa | None:
    """A pessoa do envio de COF ligada ao login do BestPipe (pelo id ou pelo e-mail); cria se não houver."""
    pessoa = V2CofPessoa.query.filter_by(user_id=user.id).first()
    email = (user.email or user.username or "").strip().lower()
    if pessoa is None and email:
        pessoa = V2CofPessoa.query.filter(db.func.lower(V2CofPessoa.email) == email).first()
        if pessoa is not None and pessoa.user_id is None:
            pessoa.user_id = user.id
    if pessoa is None and criar:
        pessoa = V2CofPessoa(id=new_id(), user_id=user.id, email=email or f"usuario-{user.id}",
                             nome=user.name or user.username, papel="master" if user.is_master else "admin")
        db.session.add(pessoa)
        db.session.flush()
    return pessoa


# --- modelos ---------------------------------------------------------------------------------------------------

def modelo_atual(tipo: str) -> V2CofModelo | None:
    return V2CofModelo.query.filter_by(tipo=tipo, atual=True).order_by(V2CofModelo.versao.desc()).first()


def disponiveis() -> dict[str, bool]:
    return {tipo: modelo_atual(tipo) is not None for tipo in MODELO}


def data_extenso(dt: datetime) -> str:
    """"21 de dezembro de 2026", no horário de Brasília (a data_cof do PDF)."""
    d = to_brasilia(dt)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _gerar(dados: dict, agora: datetime, id_cof: str) -> tuple[V2CofModelo, bytes]:
    modelo = modelo_atual(dados["modelo"])
    if modelo is None:
        raise ErroEnvio("Não há modelo de COF cadastrado para esse tipo. Peça ao admin master para subir o PDF.")
    if not cof_arquivos.configured():
        raise ErroEnvio("O acesso aos arquivos da COF (R2) não está configurado.")
    try:
        original = cof_arquivos.read(modelo.r2_key)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("Não foi possível ler o modelo de COF no armazenamento. Tente de novo.") from exc
    try:
        pdf = cof_pdf.gerar_cof(original, cof_pdf.DadosCof(
            nome_completo=dados["nome_completo"], cpf=mascara_cpf(dados["cpf"]), email=dados["email"],
            data=data_extenso(agora), id_cof=id_cof))
    except Exception as exc:  # modelo com problema: a mesma mensagem do envio-cof
        raise ErroEnvio("Não foi possível gerar o PDF a partir do modelo atual.") from exc
    return modelo, pdf


def previa(dados: dict) -> bytes:
    """O PDF que o candidato receberia (com um ID de exemplo). Não grava nada."""
    return _gerar(dados, utcnow(), cof_pdf.gerar_id_cof())[1]


# --- nova versão do modelo (só o master, depois da virada) -----------------------------------------------------

def iniciar_upload(tipo: str, tamanho: int, pasta: str = "modelos") -> tuple[str, str]:
    """Caminho no R2 e o link assinado para o navegador subir o PDF direto (o arquivo pode ter até 25 MB, mais do
    que uma requisição ao BestPipe aceita). O R2 precisa liberar (CORS) o PUT vindo do endereço do BestPipe."""
    if tipo not in MODELO:
        raise ErroEnvio("Tipo de modelo inválido.")
    if tamanho <= 0:
        raise ErroEnvio("Arquivo vazio.")
    if tamanho > cof_pdf.TAMANHO_MAXIMO:
        raise ErroEnvio("O arquivo passa de 25 MB.")
    if not cof_arquivos.configured():
        raise ErroEnvio("O acesso aos arquivos da COF (R2) não está configurado.")
    chave = f"{pasta}/{tipo}/{new_id()}.pdf"
    return chave, cof_arquivos.url(chave, seconds=600, method="PUT")


def concluir_upload(tipo: str, chave: str, nome_arquivo: str, pessoa: V2CofPessoa) -> tuple[V2CofModelo, int, list]:
    """Confere o PDF que chegou ao R2 e grava a versão nova (vira a atual; as antigas ficam guardadas)."""
    if tipo not in MODELO or not re.fullmatch(rf"modelos/{tipo}/[0-9a-f-]{{36}}\.pdf", chave or ""):
        raise ErroEnvio("Upload inválido.")
    try:
        data = cof_arquivos.read(chave)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("O arquivo não chegou ao armazenamento. Tente de novo.") from exc
    try:
        paginas, campos = cof_pdf.validar_modelo(data)
    except cof_pdf.ModeloInvalido as exc:
        try:
            cof_arquivos.delete(chave)
        except cof_arquivos.R2Error:
            pass
        raise ErroEnvio(str(exc)) from exc
    ultima = db.session.query(db.func.max(V2CofModelo.versao)).filter(V2CofModelo.tipo == tipo).scalar() or 0
    V2CofModelo.query.filter_by(tipo=tipo, atual=True).update({"atual": False})
    modelo = V2CofModelo(id=new_id(), tipo=tipo, versao=ultima + 1, r2_key=chave,
                         nome_arquivo=(nome_arquivo or "")[:200] or None, tamanho_bytes=len(data),
                         sha256=cof_pdf.sha256(data), atual=True, enviado_por=pessoa.id)
    db.session.add(modelo)
    db.session.commit()  # versão repetida (dois uploads ao mesmo tempo) cai na restrição única
    return modelo, paginas, campos


def versoes() -> dict[str, list[V2CofModelo]]:
    out = {tipo: [] for tipo in MODELO}
    for m in V2CofModelo.query.order_by(V2CofModelo.tipo, V2CofModelo.versao.desc()).all():
        out.setdefault(m.tipo, []).append(m)
    return out


# --- criar -----------------------------------------------------------------------------------------------------

def gerar_token() -> str:
    return secrets.token_urlsafe(32)  # 32 bytes em base64url: 43 caracteres


def criar(dados: dict, pessoa: V2CofPessoa, origem: str = "painel", quem: tuple = (None, None),
          lead=None) -> V2CofEnvio:
    """Gera a COF, guarda o PDF no R2 e registra o envio (o link é mandado pelo time). A COF anterior do lead é cancelada."""
    agora = utcnow()
    id_cof = cof_pdf.gerar_id_cof()
    while V2CofEnvio.query.filter_by(id_cof=id_cof).first() is not None:
        id_cof = cof_pdf.gerar_id_cof()
    modelo, pdf = _gerar(dados, agora, id_cof)
    envio_id = new_id()
    chave = f"envios/{envio_id}.pdf"
    try:
        cof_arquivos.save(chave, pdf)
    except cof_arquivos.R2Error as exc:
        raise ErroEnvio("Não foi possível salvar o PDF no armazenamento. Tente de novo.") from exc
    envio = V2CofEnvio(id=envio_id, token=gerar_token(), nome_completo=dados["nome_completo"], cpf=dados["cpf"],
                       id_cof=id_cof, email=dados["email"], telefone=dados["telefone"], modelo_cof_id=modelo.id,
                       pdf_r2_key=chave, pdf_sha256=cof_pdf.sha256(pdf), enviado_por=pessoa.id, enviado_em=agora,
                       status="enviado", origem=origem, lead_id=lead.id if lead is not None else None,
                       # pelo link de cadastro, o candidato recebe a COF na hora
                       mandado_em=agora if origem == "link_cadastro" else None)
    db.session.add(envio)
    db.session.flush()
    cadastro = origem == "link_cadastro"
    db.session.add(V2CofEvento(
        envio_id=envio.id, tipo="enviado", admin_id=None if cadastro else pessoa.id, ip=quem[0], user_agent=quem[1],
        detalhe=(f"Dados preenchidos pelo próprio candidato no link de cadastro de {pessoa.nome or pessoa.email}."
                 if cadastro else "Link gerado para envio manual."), criado_em=agora))
    if lead is not None:
        cancelar_anteriores(lead, envio, pessoa)
    db.session.commit()
    return envio


def cancelar_anteriores(lead, nova: V2CofEnvio, pessoa: V2CofPessoa) -> int:
    """2.0.0-alfa.183: só a última COF do lead vale. As anteriores são canceladas (o link para; o registro, o PDF e a
    confirmação ficam) e o formulário de qualificação passa para a nova, com o mesmo link e as respostas, porque ele não
    depende da COF. Quem chama faz o commit. Devolve quantas foram canceladas."""
    ids = [c.id for c in do_lead(lead) if c.id != nova.id and c.lead_id in (None, lead.id)]
    antigas = (V2CofEnvio.query.filter(V2CofEnvio.id.in_(ids)).order_by(V2CofEnvio.enviado_em.desc())
               .with_for_update().populate_existing().all()) if ids else []
    if not antigas:
        return 0
    _passar_formulario(max(antigas, key=lambda c: (bool(c.qualificacao_preenchida_em), bool(c.qualificacao_aberta_em),
                                                   bool(c.qualificacao_enviada_em), c.enviado_em)), nova)
    agora, total = utcnow(), 0
    for antiga in antigas:
        if antiga.cancelada_em is not None:
            continue
        antiga.cancelada_em, antiga.substituida_por, total = agora, nova.id, total + 1
        db.session.add(V2CofEvento(envio_id=antiga.id, tipo="cancelada", admin_id=pessoa.id, criado_em=agora,
                                   detalhe=f"Nova COF gerada: {nova.id_cof}. O link desta parou de funcionar."))
    return total


FORMULARIO = ("qualificacao_enviada_em", "qualificacao_aberta_em", "qualificacao_preenchida_em", "status_qualificacao")


def _passar_formulario(antiga: V2CofEnvio, nova: V2CofEnvio) -> None:
    # os tokens são únicos: a antiga fica com um novo, que ninguém recebeu, antes de a nova ficar com o dela
    token, antiga.token_qualificacao = antiga.token_qualificacao, secrets.token_hex(32)
    db.session.flush()
    nova.token_qualificacao = token
    for campo in FORMULARIO:
        setattr(nova, campo, getattr(antiga, campo))
        setattr(antiga, campo, "nao_enviada" if campo == "status_qualificacao" else None)
    V2CofResposta.query.filter_by(envio_id=antiga.id).update({"envio_id": nova.id})


def registrar_whatsapp(envio: V2CofEnvio, pessoa: V2CofPessoa) -> None:
    """Clique em Enviar: o primeiro vale como data de envio (2.0.0-alfa.201); enviar de novo não muda o prazo."""
    agora = utcnow()
    envio.mandado_em = envio.mandado_em or agora
    db.session.add(V2CofEvento(envio_id=envio.id, tipo="whatsapp", admin_id=pessoa.id, criado_em=agora))
    db.session.commit()


CARIMBADA = "-enviada.pdf"


def documento(envio: V2CofEnvio) -> str:
    """Caminho do PDF que se abre: depois do envio, com a data e a hora dele no topo da primeira página (2.0.0-alfa.201).
    A cópia é feita na primeira abertura, para o clique em Enviar não esperar; o original continua guardado. Se não der para
    carimbar, abre o original. Só para envio registrado pelo sistema: nas COFs antigas a data é aproximada."""
    def falta(e):
        return (e.mandado_em is not None and not e.pdf_r2_key.endswith(CARIMBADA) and V2CofEvento.query.filter_by(
            envio_id=e.id, tipo="whatsapp", criado_em=e.mandado_em).first() is not None)

    if not falta(envio):
        return envio.pdf_r2_key
    original = envio.pdf_r2_key
    try:
        # prende a linha: duas aberturas ao mesmo tempo fazem uma cópia só
        V2CofEnvio.query.filter_by(id=envio.id).with_for_update().populate_existing().one()
        if falta(envio):
            pdf = cof_pdf.carimbar_envio(cof_arquivos.read(original), "Enviada em "
                                         f"{to_brasilia(envio.mandado_em):%d/%m/%Y, às %H:%M} (horário de Brasília)")
            chave = f"envios/{envio.id}{CARIMBADA}"
            cof_arquivos.save(chave, pdf)
            db.session.add(V2CofEvento(envio_id=envio.id, tipo="carimbada", criado_em=utcnow(),
                                       detalhe=f"Data de envio no topo do PDF. Original: {original}, sha256 {envio.pdf_sha256}."))
            envio.pdf_r2_key, envio.pdf_sha256 = chave, cof_pdf.sha256(pdf)
        db.session.commit()
        return envio.pdf_r2_key
    except Exception:  # noqa: BLE001 - o documento abre mesmo sem o carimbo
        db.session.rollback()
        current_app.logger.exception("COF sem a data de envio no PDF")
        return original


# --- links e mensagem ------------------------------------------------------------------------------------------

def _externo(endpoint: str, **valores) -> str:
    """Link para o candidato: no domínio da COF, se configurado na virada; senão, no endereço aberto."""
    from .cof_publico import endereco_links

    base = endereco_links()
    return base + url_for(endpoint, **valores) if base else url_for(endpoint, _external=True, **valores)


def link(envio: V2CofEnvio) -> str:
    return _externo("cof_publico.cof", token=envio.token)


def link_formulario(envio: V2CofEnvio) -> str:
    return _externo("cof_publico.qualificacao", token=envio.token_qualificacao)


def no_pipeline(lead) -> bool:
    """Lead no pipeline (2.0.0-alfa.53): no funil de vendas do closer, sem perda. Só ele recebe COF e formulário."""
    return lead is not None and bool(lead.sales_stage) and lead.sales_stage != "perda"


def leads_no_pipeline(q: str = "", limite: int = 30) -> list:
    """Leads que a pessoa vê e estão no pipeline, por nome, e-mail ou telefone (sem busca, os movidos por último)."""
    import re as _re

    from . import crm
    from .models import V2Lead

    query = crm.visible(V2Lead.query).filter(V2Lead.sales_stage.isnot(None), V2Lead.sales_stage != "perda")
    t = (q or "").strip()[:100]
    if t:
        termo = "%" + _re.sub(r"([\\%_])", r"\\\1", t.lower()) + "%"
        cond = [db.func.lower(V2Lead.name).like(termo, escape="\\"),
                db.func.lower(V2Lead.email).like(termo, escape="\\")]
        d = _re.sub(r"\D", "", t)
        if len(d) >= 3:
            cond.append(V2Lead.phone.like(f"%{d}%"))
        query = query.filter(db.or_(*cond))
    return query.order_by(V2Lead.sales_stage_at.desc(), V2Lead.id.desc()).limit(limite).all()


def formulario_liberado(envio: V2CofEnvio, lead=None) -> bool:
    """O formulário de qualificação só vai para lead que está no pipeline (2.0.0-alfa.53): a COF ligada a um lead do
    CRM que está no funil de vendas do closer, sem perda. Fora disso, o link não sai nas mensagens nem na tela (quem
    já recebeu o link continua conseguindo abrir). lead: o da ficha aberta, para a COF que aparece nela só pelo mesmo
    e-mail ou telefone (veio do envio-cof sem ligação com o lead; 2.0.0-alfa.221)."""
    if lead is not None:
        return no_pipeline(lead)
    if not envio.lead_id:
        return False
    from .models import V2Lead

    return no_pipeline(db.session.get(V2Lead, envio.lead_id))


def mensagem_whatsapp(envio: V2CofEnvio, tipo: str | None, lead=None) -> str:
    # sem o link do formulário (o parágrafo dele sai) quando o lead não está no pipeline ou já respondeu
    formulario = link_formulario(envio) if formulario_liberado(envio, lead) and not envio.qualificacao_preenchida_em else None
    texto = cof_mensagens.atual("whatsapp_cof")["texto"]
    return cof_mensagens.aplicar(cof_mensagens.com_formulario(texto) if formulario else texto, envio.nome_completo, link(envio),
                                 MODELO.get(tipo) if tipo else None, formulario, cof_mensagens.variaveis())


def mensagem_formulario(envio: V2CofEnvio) -> str:
    return cof_mensagens.aplicar(cof_mensagens.atual("whatsapp_qualificacao")["texto"], envio.nome_completo,
                                 link_formulario(envio), personalizadas=cof_mensagens.variaveis())


# --- e-mail ----------------------------------------------------------------------------------------------------

EMAIL_SAIU = ("email_enviado", "reenviado")


def email_enviado_em(envio: V2CofEnvio) -> datetime | None:
    return (db.session.query(db.func.max(V2CofEvento.criado_em))
            .filter(V2CofEvento.envio_id == envio.id, V2CofEvento.tipo.in_(EMAIL_SAIU)).scalar())


def enviar_email(envio: V2CofEnvio, mensagem: dict, pessoa: V2CofPessoa) -> None:
    """Manda o e-mail e registra no histórico, dando certo ou não. O status da COF não muda: ele acompanha o candidato
    (aberto, confirmado), e o link pode já ter ido pelo WhatsApp."""
    from . import email_envio

    # prende a linha: dois cliques ao mesmo tempo não mandam dois e-mails
    V2CofEnvio.query.filter_by(id=envio.id).with_for_update().populate_existing().one()
    ultimo = email_enviado_em(envio)
    if ultimo and (utcnow() - ultimo).total_seconds() < 60:
        db.session.rollback()
        raise ErroEnvio("Este e-mail acabou de ser enviado. Espere um minuto para reenviar.")
    tipo, detalhe, erro = "reenviado" if ultimo else "email_enviado", f"Para {envio.email}, por {email_envio.caixa()}.", None
    try:
        email_envio.enviar(envio.email, envio.nome_completo, mensagem["assunto"], mensagem["html"])
    except email_envio.ErroEmail as exc:
        tipo, detalhe, erro = "falha", f"E-mail para {envio.email}: {exc}", exc
    else:
        envio.mandado_em = envio.mandado_em or utcnow()
    db.session.add(V2CofEvento(envio_id=envio.id, tipo=tipo, admin_id=pessoa.id, detalhe=detalhe, criado_em=utcnow()))
    db.session.commit()
    if erro:
        raise ErroEnvio(str(erro)) from erro


# --- situação e exclusão ---------------------------------------------------------------------------------------

SITUACAO = {
    "negociacao": (NEGOCIACAO, "negociacao_alterada"),
    "status_qualificacao": (STATUS_QUALIFICACAO, "status_qualificacao_alterado"),
}


def alterar_situacao(envio: V2CofEnvio, campo: str, valor: str, pessoa: V2CofPessoa) -> bool:
    """Muda a negociação ou o status da qualificação e registra quem mudou. False = opção inválida."""
    if campo not in SITUACAO or valor not in SITUACAO[campo][0]:
        return False
    rotulos, evento = SITUACAO[campo]
    antes = getattr(envio, campo)
    if antes == valor:
        return True
    setattr(envio, campo, valor)
    if campo == "status_qualificacao":
        # data de envio do formulário: a primeira vez que deixou de ser "Não enviada" (some se voltar)
        envio.qualificacao_enviada_em = None if valor == "nao_enviada" else (envio.qualificacao_enviada_em or utcnow())
    db.session.add(V2CofEvento(envio_id=envio.id, tipo=evento, admin_id=pessoa.id,
                               detalhe=f'De "{rotulos.get(antes, antes)}" para "{rotulos[valor]}".'))
    db.session.commit()
    return True


def excluir(envio: V2CofEnvio, pessoa: V2CofPessoa) -> bool:
    """Exclusão lógica: some das listas e os links param; registro, PDF e histórico ficam."""
    if envio.excluido_em is not None:
        return False
    envio.excluido_em = utcnow()
    envio.excluido_por = pessoa.id
    db.session.add(V2CofEvento(envio_id=envio.id, tipo="excluido", admin_id=pessoa.id))
    db.session.commit()
    return True

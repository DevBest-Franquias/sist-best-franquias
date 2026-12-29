"""Envio de COF dentro do BestPipe (2.0.0-alfa.19, fase 1 da vinda do sistema envio-cof).

As 14 tabelas do envio-cof viram tabelas "v2_cof_" no banco do BestPipe, com os mesmos nomes de coluna e os mesmos
ids (uuid em texto), para a cópia ser fiel e a prova de entrega não mudar: tokens dos links, ID da COF impresso no
PDF, datas, IP e navegador de cada abertura e confirmação. Datas em UTC, sem fuso (o envio-cof guarda com fuso; a
cópia converte para UTC). Os PDFs continuam no bucket do R2 (cof_arquivos.py): aqui fica só o caminho e o sha256.

Quem fez cada coisa: o envio-cof tinha login próprio (tabela admins). Cada pessoa de lá vira uma linha de
v2_cof_pessoa, ligada ao login do BestPipe pelo e-mail; as outras tabelas continuam apontando para o id da pessoa
(o mesmo uuid de lá), como no original. Senhas não vêm: no BestPipe vale o login do BestPipe.

Listas fixas (texto):
- tipo de modelo: home_office, sala_comercial
- status do envio: enviado, aberto, confirmado, falha_envio
- evento: enviado, aberto, confirmado, email_enviado, reenviado, falha, visualizado, qualificacao_aberta, qualificacao_preenchida,
  negociacao_alterada, status_qualificacao_alterado, excluido
- origem: painel, rapido, link_cadastro
- negociação: em_andamento, cancelada, convertida
- qualificação: nao_enviada, enviada, aprovado, reprovado
"""

import json
import uuid

from ..models import db, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


def _json(value, default):
    try:
        data = json.loads(value) if value else default
    except ValueError:
        return default
    return data if isinstance(data, type(default)) else default


class V2CofPessoa(db.Model):
    """Pessoa que usava o envio-cof (tabela admins de lá), ligada ao login do BestPipe pelo e-mail."""

    __tablename__ = "v2_cof_pessoa"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    user_id = db.Column(db.Integer, index=True)  # User.id no BestPipe (vazio: ninguém com esse e-mail)
    email = db.Column(db.String(255), nullable=False, unique=True)
    nome = db.Column(db.String(255))
    papel = db.Column(db.String(10), nullable=False, default="admin")  # papel no envio-cof: master ou admin
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    ultimo_acesso_em = db.Column(db.DateTime)
    codigo_link = db.Column(db.String(40), unique=True)  # link de cadastro pessoal (/c/{codigo}); vazio = desligado
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofModelo(db.Model):
    """Modelo de COF (PDF), com versões que nunca são apagadas; um atual por tipo."""

    __tablename__ = "v2_cof_modelo"
    __table_args__ = (db.UniqueConstraint("tipo", "versao", name="uq_v2_cof_modelo_versao"),)

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    tipo = db.Column(db.String(20), nullable=False)
    versao = db.Column(db.Integer, nullable=False)
    r2_key = db.Column(db.Text, nullable=False)
    nome_arquivo = db.Column(db.Text)
    tamanho_bytes = db.Column(db.Integer)
    sha256 = db.Column(db.String(64))
    atual = db.Column(db.Boolean, nullable=False, default=False)
    enviado_por = db.Column(db.String(36))  # V2CofPessoa.id
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofEnvio(db.Model):
    """COF enviada a um candidato: o link (token), o PDF gerado, quando foi enviada e quando foi aberta.
    Nunca é apagada: excluir só preenche excluido_em."""

    __tablename__ = "v2_cof_envio"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    token = db.Column(db.String(128), nullable=False, unique=True)
    nome_completo = db.Column(db.Text, nullable=False)
    cpf = db.Column(db.String(14))
    id_cof = db.Column(db.String(20), unique=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    telefone = db.Column(db.String(40), nullable=False)
    modelo_cof_id = db.Column(db.String(36), db.ForeignKey("v2_cof_modelo.id"), nullable=False)
    pdf_r2_key = db.Column(db.Text, nullable=False)
    pdf_sha256 = db.Column(db.String(64), nullable=False)
    enviado_por = db.Column(db.String(36), nullable=False)
    enviado_em = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    status = db.Column(db.String(20), nullable=False, default="enviado", index=True)
    aberto_em = db.Column(db.DateTime)
    aberto_ip = db.Column(db.String(64))
    aberto_user_agent = db.Column(db.Text)
    confirmado_em = db.Column(db.DateTime)
    confirmado_ip = db.Column(db.String(64))
    confirmado_user_agent = db.Column(db.Text)
    erro_envio = db.Column(db.Text)
    origem = db.Column(db.String(20), nullable=False, default="painel")
    visualizado_em = db.Column(db.DateTime)
    token_qualificacao = db.Column(db.String(128), nullable=False, unique=True,
                                   default=lambda: uuid.uuid4().hex + uuid.uuid4().hex)
    qualificacao_enviada_em = db.Column(db.DateTime)
    qualificacao_aberta_em = db.Column(db.DateTime)
    qualificacao_preenchida_em = db.Column(db.DateTime)
    negociacao = db.Column(db.String(20), nullable=False, default="em_andamento")
    status_qualificacao = db.Column(db.String(20), nullable=False, default="nao_enviada")
    excluido_em = db.Column(db.DateTime)
    excluido_por = db.Column(db.String(36))
    lead_id = db.Column(db.Integer, index=True)  # V2Lead.id: novo no BestPipe (a COF enviada pela ficha do lead)
    # confirmado_*: até a 2.0.0-alfa.200 o candidato clicava em Confirmo que recebi. Fica como prova das COFs daquela época
    # 2.0.0-alfa.183: mandado_em é a data de envio (o clique em Enviar, por WhatsApp; enviado_em é quando a COF foi gerada).
    # Desde a 2.0.0-alfa.201 os 10 dias para assinar contam dela. Se uma
    # nova COF foi gerada para o lead, quando esta foi cancelada e por qual
    mandado_em = db.Column(db.DateTime)
    cancelada_em = db.Column(db.DateTime)
    substituida_por = db.Column(db.String(36))

    @property
    def foi_mandada(self) -> bool:
        """O time clicou em Enviar."""
        return self.mandado_em is not None


class V2CofEvento(db.Model):
    """Histórico de cada envio (prova de entrega): abertura, confirmação, reenvio, mudanças de situação."""

    __tablename__ = "v2_cof_evento"
    __table_args__ = (db.Index("ix_v2_cof_evento_envio", "envio_id", "criado_em"),)

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    envio_id = db.Column(db.String(36), db.ForeignKey("v2_cof_envio.id"), nullable=False)
    tipo = db.Column(db.String(40), nullable=False)
    ip = db.Column(db.String(64))
    user_agent = db.Column(db.Text)
    admin_id = db.Column(db.String(36))  # V2CofPessoa.id
    detalhe = db.Column(db.Text)
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofFormulario(db.Model):
    """Versão do formulário de qualificação (estrutura em JSON). Publicar cria versão nova."""

    __tablename__ = "v2_cof_formulario"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    versao = db.Column(db.Integer, nullable=False, unique=True)
    estrutura = db.Column(db.Text, nullable=False)  # JSON
    atual = db.Column(db.Boolean, nullable=False, default=False)
    criado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)

    @property
    def estrutura_dict(self) -> dict:
        return _json(self.estrutura, {})


class V2CofResposta(db.Model):
    """Respostas do candidato ao formulário de qualificação (uma por envio)."""

    __tablename__ = "v2_cof_resposta"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    envio_id = db.Column(db.String(36), db.ForeignKey("v2_cof_envio.id"), nullable=False, unique=True)
    formulario_id = db.Column(db.String(36), db.ForeignKey("v2_cof_formulario.id"), nullable=False)
    respostas = db.Column(db.Text, nullable=False)  # JSON
    preenchido_em = db.Column(db.DateTime, nullable=False, default=utcnow)
    ip = db.Column(db.String(64))
    user_agent = db.Column(db.Text)
    # 2.0.0-alfa.206: segundos com cada etapa aberta na tela, em JSON (a primeira é a apresentação). Vazio: anterior à medição
    tempos = db.Column(db.Text)

    @property
    def respostas_dict(self) -> dict:
        return _json(self.respostas, {})


class V2CofModeloContrato(db.Model):
    """Modelo de contrato (PDF com campos); versões nunca apagadas, um atual por tipo."""

    __tablename__ = "v2_cof_modelo_contrato"
    __table_args__ = (db.UniqueConstraint("tipo", "versao", name="uq_v2_cof_modelo_contrato_versao"),)

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    tipo = db.Column(db.String(20), nullable=False)
    versao = db.Column(db.Integer, nullable=False)
    r2_key = db.Column(db.Text, nullable=False)
    nome_arquivo = db.Column(db.Text)
    tamanho_bytes = db.Column(db.Integer)
    sha256 = db.Column(db.String(64))
    campos = db.Column(db.Text, nullable=False, default="[]")  # JSON: variáveis do modelo, na ordem do documento
    atual = db.Column(db.Boolean, nullable=False, default=False)
    enviado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofContrato(db.Model):
    """Contrato gerado: valores usados, versão do modelo e o PDF final no R2. Exclusão lógica."""

    __tablename__ = "v2_cof_contrato"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    envio_id = db.Column(db.String(36), db.ForeignKey("v2_cof_envio.id"), index=True)
    modelo_contrato_id = db.Column(db.String(36), db.ForeignKey("v2_cof_modelo_contrato.id"), nullable=False)
    nome_franqueado = db.Column(db.Text, nullable=False)
    valores = db.Column(db.Text, nullable=False, default="{}")  # JSON
    pdf_r2_key = db.Column(db.Text, nullable=False)
    pdf_sha256 = db.Column(db.String(64), nullable=False)
    gerado_por = db.Column(db.String(36), nullable=False)
    gerado_em = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    excluido_em = db.Column(db.DateTime)
    excluido_por = db.Column(db.String(36))


class V2CofAditivo(db.Model):
    """Aditivo (com nome dado pelo master). Exclusão lógica; as versões ficam."""

    __tablename__ = "v2_cof_aditivo"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    nome = db.Column(db.Text, nullable=False)
    criado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)
    excluido_em = db.Column(db.DateTime)
    excluido_por = db.Column(db.String(36))


class V2CofModeloAditivo(db.Model):
    """Versão do PDF de um aditivo; nunca apagada, uma atual por aditivo."""

    __tablename__ = "v2_cof_modelo_aditivo"
    __table_args__ = (db.UniqueConstraint("aditivo_id", "versao", name="uq_v2_cof_modelo_aditivo_versao"),)

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    aditivo_id = db.Column(db.String(36), db.ForeignKey("v2_cof_aditivo.id"), nullable=False)
    versao = db.Column(db.Integer, nullable=False)
    r2_key = db.Column(db.Text, nullable=False)
    nome_arquivo = db.Column(db.Text)
    tamanho_bytes = db.Column(db.Integer)
    sha256 = db.Column(db.String(64))
    campos = db.Column(db.Text, nullable=False, default="[]")  # JSON
    atual = db.Column(db.Boolean, nullable=False, default=False)
    enviado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofAditivoGerado(db.Model):
    """Aditivo gerado: valores, versão do modelo e PDF final no R2. Exclusão lógica."""

    __tablename__ = "v2_cof_aditivo_gerado"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    envio_id = db.Column(db.String(36), db.ForeignKey("v2_cof_envio.id"), index=True)
    modelo_aditivo_id = db.Column(db.String(36), db.ForeignKey("v2_cof_modelo_aditivo.id"), nullable=False)
    nome_franqueado = db.Column(db.Text, nullable=False)
    valores = db.Column(db.Text, nullable=False, default="{}")  # JSON
    pdf_r2_key = db.Column(db.Text, nullable=False)
    pdf_sha256 = db.Column(db.String(64), nullable=False)
    gerado_por = db.Column(db.String(36), nullable=False)
    gerado_em = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    excluido_em = db.Column(db.DateTime)
    excluido_por = db.Column(db.String(36))


class V2CofMensagem(db.Model):
    """Mensagem padrão (WhatsApp e e-mail da COF, WhatsApp do formulário). Cada gravação é uma linha nova; vale a
    mais recente de cada chave."""

    __tablename__ = "v2_cof_mensagem"
    __table_args__ = (db.Index("ix_v2_cof_mensagem_chave", "chave", "criado_em"),)

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    chave = db.Column(db.String(60), nullable=False)
    assunto = db.Column(db.Text)
    texto = db.Column(db.Text, nullable=False)
    criado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)


class V2CofVariavel(db.Model):
    """Variável personalizada das mensagens ({nome} vira o texto; no e-mail, link para a url)."""

    __tablename__ = "v2_cof_variavel"

    id = db.Column(db.String(36), primary_key=True, default=new_id)
    nome = db.Column(db.String(60), nullable=False, unique=True)
    texto = db.Column(db.Text, nullable=False)
    url = db.Column(db.Text)
    criado_por = db.Column(db.String(36))
    criado_em = db.Column(db.DateTime, nullable=False, default=utcnow)
    atualizado_por = db.Column(db.String(36))
    atualizado_em = db.Column(db.DateTime)

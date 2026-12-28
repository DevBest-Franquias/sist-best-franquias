"""Comissões dentro do BestPipe, fase 1: tabelas "v2_com_", vindas do sistema comissoes-best-franquias.

Mesmos nomes de tabela e de coluna de lá (Cloudflare D1, um SQLite) e os mesmos ids, para a cópia ser fiel e as
consultas da API poderem ser portadas sem tradução. Por isso também ficam como lá:
- dinheiro em centavos (inteiro) e percentuais em número (65 = 65%);
- datas em texto (AAAA-MM-DD, AAAA-MM ou ISO) e sim/não em 0 e 1;
- listas em JSON, dentro de texto (linhas das planilhas do SplitC, itens das análises).

O que não vem: sessões, senhas e tentativas de login (usuarios só traz o cadastro). O franqueado tem conta própria, fora
dos usuários do BestPipe: a senha e a sessão dele ficam em duas tabelas que só existem aqui (SENHAS e SESSOES), e a cópia
não mexe nelas.
"""

from ..models import db

PREFIXO = "v2_com_"
_TIPOS = {"t": db.Text, "i": db.BigInteger, "r": db.Float}

# tabela -> (rótulo, chave, colunas "nome:tipo"; "!" = obrigatória), na ordem em que a cópia roda
ESQUEMA = {
    "config": ("Configurações", ["chave"], "chave:t! valor:t!"),
    "cnpjs": ("CNPJs da Be.Smart", ["id"], "id:t! nome:t! cnpj:t! fantasia:t! empresa:t!"),
    "produtos": ("Categorias", ["id"], "id:t! nome:t! cor:t! ordem:i! pct:r! cnpj_id:t imposto:r! sem_nota:i!"),
    "fornecedores": ("Fornecedores", ["id"], "id:t! nome:t! ativo:i! criado_em:t! logo_id:t logo_padrao:t!"),
    "produto_fornecedor": ("Fornecedores por categoria", ["produto_id", "fornecedor_id"],
                           "produto_id:t! fornecedor_id:t! habilitado:i!"),
    "masters": ("Master franqueados", ["id"], "id:t! nome:t! cnpj:t! email:t! royalties:r! ativo:i! criado_em:t!"),
    "franquias": ("Unidades franqueadas", ["id"],
                  "id:t! codigo:t! nome:t! responsavel:t! cnpj:t! email:t! telefone:t! ativa:i! tem_master:i! "
                  "master_nome:t! master_cnpj:t! pct_json:t! comissao:r! master_pct:r! master_id:t foto_id:t "
                  "link_token:t sigla:t! data_contrato:t taxa_franquia:i investimento_inicial:i"),
    "usuarios": ("Acessos (sem senha)", ["id"],
                 "id:t! nome:t! email:t! perfil:t! ativo:i! criado_em:t! cnpj:t! franquia_id:t foto_id:t"),
    "arquivos": ("Arquivos", ["id"], "id:t! chave:t! nome:t! tamanho:i! tipo:t! criado_em:t! criado_por:t"),
    "vendas": ("Vendas", ["id"],
               "id:t! franquia_id:t! produto_id:t! fornecedor:t! valor:i! data:t! cliente:t! bitrix:t! apolice_id:t "
               "pct:r! criado_em:t! criado_por:t! observacoes:t! nova:i! origem:t! regra_ia:t! regra_id:t id_venda:t! "
               "numero_apolice:t! rec_pct:r rec_base:i produto_parceiro:t! cnpj_id:t"),
    "parcelas": ("Parcelas", ["venda_id", "ordem"],
                 "venda_id:t! ordem:i! mes:t! bruto:i! liquido:i! cnpj_id:t pago:i! pago_em:t na_nota:i! tipo:t! "
                 "status:t! motivo:t! comentario:t! recebida:i"),
    "notas": ("Notas fiscais", ["id"],
              "id:t! franquia_id:t! mes:t! tipo:t! valor:i! cnpj_emit:t! cnpj_tom:t! anexo_id:t criado_em:t! "
              "link_token:t solicitacao:t! comissao:i etapa:t!"),
    "analises": ("Análises de vendas", ["id"],
                 "id:t! franquia_id:t! mes:t! itens:t! criado_em:t! criado_por:t! atualizado_em:t! atualizado_por:t!"),
    "comparativos": ("Comparativos antigos", ["id"],
                     "id:t! franquia_id:t! mes:t! arquivo_nome:t! linhas_planilha:i! ignoradas:i! linhas:t! "
                     "criado_em:t! criado_por:t arquivo_id:t"),
    "splitc_meses": ("SplitC: meses", ["id"],
                     "id:t! mes:t! arquivo_id:t arquivo_nome:t! linhas:t! criado_em:t! criado_por:t"),
    "splitc_planilhas": ("SplitC: planilhas", ["id"],
                         "id:t! mes_id:t! arquivo_id:t arquivo_nome:t! n:i! novas:i! saiu:i! criado_em:t! "
                         "criado_por:t"),
    "splitc_marcas": ("SplitC: classificações", ["mes_id", "chave"],
                      "mes_id:t! chave:t! situacao:t! motivo:t! atualizado_em:t! atualizado_por:t"),
    "splitc_analises": ("SplitC: análises solicitadas", ["id"],
                        "id:t! mes:t! franquia_id:t! itens:t! criado_em:t! criado_por:t"),
}
ROTULOS = {nome: rotulo for nome, (rotulo, _c, _cols) in ESQUEMA.items()}
CHAVES = {nome: chave for nome, (_r, chave, _cols) in ESQUEMA.items()}
_INDICES = {"vendas": "franquia_id", "parcelas": "mes", "notas": "mes", "splitc_planilhas": "mes_id"}
# colunas que só existem aqui: a cópia não mexe nelas
LOCAIS = {"usuarios": ["user_id"],  # User.id do BestPipe (só administrador e operador; nunca franqueado)
          "splitc_planilhas": ["janela"]}  # janela de pagamento, 1 a 4 (2.0.0-alfa.113); vazio = enviada antes das janelas


def _tabela(nome: str) -> db.Table:
    _rotulo, chave, colunas = ESQUEMA[nome]
    cols = []
    for item in colunas.split():
        coluna, tipo = item.split(":")
        cols.append(db.Column(coluna, _TIPOS[tipo[0]], primary_key=coluna in chave, autoincrement=False,
                              nullable=not tipo.endswith("!"), index=_INDICES.get(nome) == coluna))
    cols += [db.Column(c, db.Integer) for c in LOCAIS.get(nome, [])]
    return db.Table(PREFIXO + nome, db.metadata, *cols)


TABELAS = {nome: _tabela(nome) for nome in ESQUEMA}

SENHAS = db.Table(PREFIXO + "senhas", db.metadata,
                  db.Column("usuario_id", db.Text, primary_key=True),
                  db.Column("senha_hash", db.Text, nullable=False),
                  db.Column("falhas", db.Integer, nullable=False, default=0),
                  db.Column("bloqueado_ate", db.BigInteger, nullable=False, default=0))  # segundos
SESSOES = db.Table(PREFIXO + "sessoes", db.metadata,
                   db.Column("id", db.Text, primary_key=True),  # sha256 do que está no cookie
                   db.Column("usuario_id", db.Text, nullable=False, index=True),
                   db.Column("expira_em", db.BigInteger, nullable=False))  # segundos


def colunas(nome: str) -> list[str]:
    """Colunas que vêm do sistema de origem."""
    return [c.name for c in TABELAS[nome].columns if c.name not in LOCAIS.get(nome, [])]

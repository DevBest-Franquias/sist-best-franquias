# Gestão de Prospecção Ativa

Sistema web com login para acompanhar bases de contatos e o percentual trabalhado por canal: **ligação**, **WhatsApp** e **e-mail**.

Stack: Python 3.11+, Flask, SQLAlchemy (SQLite por padrão) e openpyxl. As páginas são renderizadas no servidor, sem build de front-end.

## Visual

A interface segue o **design system da Best Franquias**: fonte Zalando Sans, roxo escuro `#4E008E` e roxo claro `#9966FF`, gradiente da marca, painéis de vidro e ícones Lucide.

- `app/static/brand/`: tokens do DS (`tokens.css`), fonte e logos. Para atualizar, copie de novo os tokens do design system em vez de editar aqui.
- `app/static/style.css`: componentes da aplicação, usando só os tokens.
- **Modo diurno e noturno**: o botão de sol/lua no topo (e na tela de login) alterna o tema. A escolha fica salva no navegador; sem escolha, o sistema segue o modo do sistema operacional.

## Funcionalidades

- **Login e senha** em todas as páginas (nada fica público). Os usuários são criados pela linha de comando.
- **Bases importadas por planilha** (.xlsx ou .csv), com nome definido no cadastro. Também dá para adicionar contatos a uma base existente, renomear ou excluir.
- **Tratamento de dados**, aplicado tanto às bases quanto às planilhas de atividade (`app/normalize.py`):
  - telefone só com dígitos, no formato DDD + número (11 dígitos), sem `+55` e sem zeros à esquerda;
  - números com 8 dígitos recebem o **9** logo após o DDD;
  - primeiro nome extraído do nome completo quando a coluna não existe;
  - nomes TODO EM MAIÚSCULAS são padronizados ("MARIA DA SILVA" → "Maria da Silva");
  - e-mail opcional, em minúsculas.
- **Deduplicação por telefone dentro da mesma base.** O mesmo número pode estar em bases diferentes.
- **Subir Atividade**: escolhe o canal e envia a planilha (telefone + data). Cada linha é um contato realizado, salvo com a data.
  - O cruzamento usa o telefone já tratado. Se o telefone está em várias bases, a atividade conta para **todas**.
  - Linhas sem telefone válido são cruzadas pelo e-mail (útil para relatórios de e-mail marketing).
  - Se a planilha não tiver coluna de data, vale a data informada no formulário.
  - O mesmo arquivo não pode ser enviado duas vezes para o mesmo canal. Envios podem ser excluídos em *Envios de atividade*.
- **Dashboard**: cada base com a quantidade de contatos, o % trabalhado por canal e em qualquer canal, e o tempo para abordar a base inteira.
- **Tela da base**: tabela com nome completo, telefone, e-mail, contagem por canal e **último contato**. Tem busca, filtros ("nunca contatados", "sem WhatsApp"…), ordenação, paginação e exportação para Excel.
- **Histórico do contato**: ao clicar no telefone, abre uma janela com as datas de contato separadas por canal.

### Métrica "tempo para abordar a base"

A contagem começa no primeiro contato registrado na base:

- **Concluída**: todos os contatos foram abordados pelo menos uma vez. O tempo vai do primeiro contato até o dia em que o último contato da base foi abordado pela primeira vez.
- **Em andamento**: mostra os dias corridos até hoje, o ritmo médio (contatos novos por dia) e a previsão de dias restantes nesse ritmo.

A métrica é calculada para "qualquer canal" e para cada canal separadamente.

## Como rodar

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

export SECRET_KEY="troque-por-um-valor-aleatorio"   # obrigatório em produção
flask --app wsgi create-user admin                    # pede a senha
flask --app wsgi run                                  # http://localhost:5000
```

O banco SQLite é criado em `instance/prospeccao.db`.

Outros comandos:

```bash
flask --app wsgi set-password admin    # trocar a senha
pytest                                 # testes
```

### Produção

```bash
gunicorn -w 2 -b 0.0.0.0:8000 wsgi:app
```

| Variável | Padrão | Uso |
|---|---|---|
| `SECRET_KEY` | aleatória por processo | Assina a sessão de login. **Defina em produção.** |
| `DATABASE_URL` | `sqlite:///instance/prospeccao.db` | Ex.: `postgresql://...` (instale o driver `psycopg`). |
| `SESSION_COOKIE_SECURE` | `0` | Use `1` quando estiver atrás de HTTPS. |
| `MAX_UPLOAD_MB` | `30` | Tamanho máximo da planilha. |

## Formato das planilhas

A primeira linha preenchida é o cabeçalho. Acentos, maiúsculas e espaços são ignorados ao reconhecer as colunas.

| Planilha | Colunas | Obrigatórias |
|---|---|---|
| Base | Nome completo (ou Nome), Primeiro nome, Telefone (ou Celular/WhatsApp), E-mail | Nome e Telefone |
| Atividade | Telefone, E-mail, Data | Telefone ou E-mail; Data (ou a data do formulário) |

As planilhas modelo podem ser baixadas nas próprias telas de importação. Arquivos `.xls` antigos precisam ser salvos como `.xlsx`.

## Estrutura

```
app/
  normalize.py     regras de tratamento (telefone, e-mail, nome, data)
  spreadsheet.py   leitura de .xlsx/.csv e detecção de colunas
  importers.py     importação de bases e de atividades (deduplicação, relatório)
  metrics.py       % trabalhado, histórico, tempo de abordagem
  models.py        tabelas: User, Base, Contact, ActivityUpload, Activity
  views.py         rotas das telas
  auth.py          login/logout
  templates/       HTML (Jinja)
  icons.py         ícones Lucide embutidos (SVG)
  static/          CSS, JS (histórico e tema) e brand/ (tokens, fonte, logos)
tests/             pytest
```

## Decisões e pontos em aberto

- **As atividades são guardadas pelo telefone/e-mail**, não ligadas a um contato. Por isso, uma atividade enviada antes de uma base existir passa a contar quando a base é importada, e excluir uma base não apaga as atividades.
- **Inserção do 9**: segue a regra combinada (todo número de 8 dígitos recebe o 9). Se as bases tiverem telefones fixos, eles viram um "celular" que não existe. Nesse caso, dá para inserir o 9 só quando o número começa com 6–9.
- **Contagem**: cada linha da planilha de atividade conta como um contato. Duas ligações no mesmo dia contam 2.
- **Próximos passos sugeridos**: API (JSON com token) para BI, tela de gestão de usuários, limite de tentativas de login e migrações de banco (Alembic) ao trocar para PostgreSQL.

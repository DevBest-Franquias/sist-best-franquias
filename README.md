# Gestão de Prospecção Ativa

Sistema web com login para acompanhar bases de contatos e o percentual trabalhado por canal: **ligação**, **WhatsApp** e **e-mail**.

Stack: Python 3.11+, Flask, SQLAlchemy (SQLite por padrão) e openpyxl. As páginas são renderizadas no servidor, sem build de front-end.

## Visual

A interface segue o **design system da Best Franquias**: fonte Zalando Sans, roxo escuro `#4E008E` e roxo claro `#9966FF`, gradiente da marca, painéis de vidro e ícones Lucide.

- `public/static/brand/`: tokens do DS (`tokens.css`), fonte e logos. Para atualizar, copie de novo os tokens do design system em vez de editar aqui.
- `public/static/style.css`: componentes da aplicação, usando só os tokens.
- **Modo diurno e noturno**: o botão de sol/lua no topo (e na tela de login) alterna o tema. A escolha fica salva no navegador; sem escolha, o sistema segue o modo do sistema operacional.

## Funcionalidades

- **Login e senha** em todas as páginas (nada fica público).
- **Usuários e perfis** (menu *Usuários*, só para administradores): criar usuário, tornar ou tirar admin, alterar login, redefinir senha e desativar/reativar — inclusive o login e a senha do próprio admin. Cada pessoa também troca a própria senha em *Minha conta*.
  - **Login por e-mail e nome de exibição.** O login é só pelo e-mail. No primeiro acesso a pessoa cria a senha e diz como quer ser chamada; esse nome aparece no sistema e pode ser trocado em *Minha conta*. Usuários antigos mantêm o nome que tinham como nome de exibição. Quem ainda não tem e-mail cadastrado continua entrando pelo nome antigo até o admin cadastrar o e-mail (botão *E-mail* na tela de usuários) — depois disso, só pelo e-mail.
  - Senhas que o admin define para outra pessoa (no cadastro ou ao redefinir) são **temporárias**: no acesso seguinte ela é levada para "Crie sua senha" e só usa o sistema depois disso. Senhas exigem confirmação e pelo menos 8 caracteres.

  | Ação | Administrador | Usuário |
  |---|---|---|
  | Ver dashboard, bases e histórico; criar base; adicionar contatos; subir atividade; exportar; renomear base | ✅ | ✅ |
  | Desfazer envio de atividade | qualquer envio | só os próprios, até 24h depois |
  | Excluir base | ✅ | ❌ |
  | Excluir contato individual (lixeira na tabela da base) | ✅ | ❌ |
  | Gerenciar usuários | ✅ | ❌ |

  Usuários são desativados, não apagados, para manter o histórico de quem enviou cada planilha. O sistema não deixa o último administrador ativo ser rebaixado ou desativado, nem um admin mexer no próprio perfil. Trocar ou redefinir a senha encerra as sessões abertas com a senha antiga.
- **Bases importadas por planilha** (.xlsx ou .csv), com nome definido no cadastro. Também dá para adicionar contatos a uma base existente, renomear ou excluir.
- **Tratamento de dados**, aplicado tanto às bases quanto às planilhas de atividade (`app/normalize.py`):
  - telefone só com dígitos, no formato DDD + número (11 dígitos), sem `+55` e sem zeros à esquerda;
  - números com 8 dígitos recebem o **9** logo após o DDD;
  - primeiro nome criado a partir do nome completo (não precisa vir na planilha);
  - nomes TODO EM MAIÚSCULAS são padronizados ("MARIA DA SILVA" → "Maria da Silva");
  - e-mail opcional, em minúsculas.
- **Descrição da base** (opcional): texto livre informado ao criar a base e editável em *Gerenciar base → Nome e descrição*. Aparece no topo da tela da base e, resumida, no card do dashboard.
- **Pirâmide de prospecção (prioridade dos contatos):** cada contato recebe A, B, C ou Convertido, calculado sem dados de perfil, nesta ordem: já chegou na reunião (ou foi passado aos closers) → Convertido; negócio perdido no Pipedrive → C; mostrou interesse (atendeu ligação, está em etapa como "Respondido"/"Reagendar", falou com o decisor) → A; 6 ou mais tentativas sem resposta → C; base em foco ou de prioridade A → A; base de prioridade C → C; o resto → B. O administrador define a prioridade da base (A, B ou C) em *Gerenciar base*. A tela da base mostra a pirâmide (contatos e % trabalhado por nível), a coluna Prioridade com o motivo e o filtro por prioridade; a exportação leva a prioridade e o motivo. O cruzamento com o Pipedrive é pelo telefone (ou e-mail) da pessoa.
- **Fila do dia (tela inicial do SDR):** uma lista só, com os contatos de todas as bases sem repetir telefone, na ordem: retornos agendados para hoje, bases em foco, prioridade A, B e C; dentro de cada nível, nunca trabalhados e com menos tentativas primeiro. Sai da fila quem já foi tocado hoje, quem está esperando o intervalo da cadência ou um retorno futuro, e quem foi convertido ou descartado. Cada contato mostra o motivo da prioridade, as bases, o próximo toque da cadência e links para ligar, WhatsApp e e-mail. Em 1 clique, o SDR registra o resultado padronizado (não atendeu, caixa postal, gatekeeper, decisor, reunião, objeção com motivo, retornar em [data], sem perfil, número inválido) — vale para o telefone em todas as bases — ou um toque feito fora do Pipedrive (WhatsApp, e-mail), que conta nas bases como atividade (fica em *Envios* como "Registro manual na fila"). No topo: meta de ligações do dia (da conta reversa da tela Metas) com as ligações de hoje, o **Power Hour** (cronômetro de 60 minutos que conta as ligações feitas no bloco, atualizado a cada minuto) e as golden hours do SDR (faixas com mais atendimento em 30 dias). O usuário do sistema é ligado ao usuário do Pipedrive pelo mesmo e-mail ou pela escolha do admin em *Usuários*; quem está ligado cai na fila ao entrar.
- **Cadência:** sequência de toques (canal + dias de espera depois do anterior), editável pelo admin no fim da tela Fila; padrão: ligação, WhatsApp, ligação (+2 dias), e-mail (+1), ligação (+3), WhatsApp (+3). Passou do último toque sem sinal de interesse, o contato vai para nutrição (prioridade C).
- **Mix de canais e combustível (tela Metas):** toques por canal nos últimos 30 dias e o canal do último toque antes de cada reunião, com aviso quando um canal passa de 60% dos toques; "combustível" = telefones das bases nunca trabalhados ÷ leads novos abordados por dia útil (média de 30 dias).
- **Alertas:** o sino do menu abre um dropdown com os alertas novos; depois de vistos, somem para aquele usuário (só voltam se mudarem: novo dia, novo número…). Os alertas são calculados fora da renderização das páginas — no máximo a cada 15 minutos, quando alguém abre o sino, e na conferência diária — e guardados (`stored_alert`, `alert_seen`); as páginas só contam os não vistos. A tela *Alertas* mostra todos e os limites: SDR abaixo de X% das ligações esperadas depois de certa hora, saldo de reposição negativo 2 semanas seguidas, cobertura abaixo do mínimo, negócios parados, leads A sem toque há N dias, descartados como sem perfil com menos de N tentativas, canal com mais de X% dos toques e menos de N dias de leads novos. Limites editáveis pelo admin.
- **Enviar leads para o Pipedrive (backlog, desligado na tela — `PUSH_TO_PIPEDRIVE` em `views.py`):** na tela da base (admin), *Enviar leads para o Pipedrive* cria pessoa (nome, telefone +55, e-mail) e negócio na etapa e com o SDR escolhidos, na ordem da pirâmide, até 100 por vez, com confirmação "ENVIAR". Quem já existe no Pipedrive (mesmo telefone ou e-mail) ou já foi enviado fica de fora (`pipedrive_push`).
- **Pessoas do Pipedrive (tela Usuários, admin):** cada usuário do Pipedrive recebe um papel — SDR, Closer, Não prospecta ou Desligado (vazio conta como SDR). Só SDRs aparecem nas metas, em Hoje por SDR, nos filtros de SDR e no envio de leads; desligado com meta ou reunião no mês ainda aparece naquele mês. Os números antigos continuam no histórico. Acesso ao sistema é separado: "Desativar" na tabela de usuários.
- **Abordagens da base:** ao cadastrar (e em *Gerenciar base*), escolha os canais da base — Ligação, WhatsApp e E-mail marcados por padrão, LinkedIn opcional. O card, a tela da base, os filtros, a exportação e os botões da fila mostram só esses canais. LinkedIn é um canal como os outros (subir atividade, toque manual na fila, cadência, mix).
- **Dias úteis e feriados (tela Metas):** card com os feriados do mês e, para o admin, a lista editável e o botão *Adicionar feriados nacionais* do ano (inclui Carnaval, Sexta-feira Santa e Corpus Christi, calculados pela Páscoa). Metas, ritmo do dia, alertas e combustível contam só dias úteis (segunda a sexta, menos os feriados).
- **Foco do gestor:** o administrador marca uma base como foco (botão *Marcar como foco* na tela da base), com um recado opcional de até 200 caracteres. A base ganha moldura em gradiente roxo e o selo "Foco do gestor", vai para o topo do dashboard, e uma faixa "Foco do momento" indica por onde começar. Na tela da base, uma faixa explica o foco, com o recado, quem marcou e quando. Pode haver mais de uma base em foco; o administrador edita o recado ou tira do foco.
- **Planilhas originais guardadas**: cada importação (base nova ou contatos adicionados a uma base) guarda o arquivo enviado no banco. No card da base e na tela da base, o botão *Arquivos* lista as planilhas (nome, data, quem enviou, contatos novos) com botão de baixar. Bases importadas antes dessa função não têm o arquivo.
- **Deduplicação por telefone dentro da mesma base.** O mesmo número pode estar em bases diferentes.
- **Subir Atividade**: escolhe o canal e envia a planilha (telefone + data). Cada linha é um contato realizado, salvo com a data.
  - O cruzamento usa o telefone já tratado. Se o telefone está em várias bases, a atividade conta para **todas**.
  - Linhas sem telefone válido são cruzadas pelo e-mail (útil para relatórios de e-mail marketing).
  - Se a planilha não tiver coluna de data, vale a data informada no formulário.
  - O mesmo arquivo não pode ser enviado duas vezes para o mesmo canal. Envios podem ser excluídos em *Envios de atividade*.
- **Dashboard**: cada base com a quantidade de contatos, o % trabalhado por canal e em qualquer canal, e o tempo para abordar a base inteira.
- **Tela da base**: tabela com nome completo, telefone, e-mail, contagem por canal e **último contato**, sempre em ordem alfabética. A busca e o filtro (múltipla escolha: nunca contatados, já contatados, sem ligação/WhatsApp/e-mail — combinados, o contato precisa atender a todos) aplicam sozinhos. Coluna e filtro de **DDD** (múltipla escolha; vale qualquer um dos marcados). O botão **Exportar** baixa em Excel exatamente o que está filtrado, ou a base inteira sem filtro. O lápis de cada linha edita nome, telefone e e-mail do contato (qualquer usuário; o telefone passa pelo tratamento da importação e não pode repetir na base). Filtrar, paginar, editar ou excluir mantém a posição da página.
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
flask --app wsgi run                                  # http://localhost:5000 (sem usuários: configuração inicial)
```

O banco SQLite é criado em `instance/prospeccao.db`.

Outros comandos:

```bash
flask --app wsgi set-password admin    # trocar a senha
pytest -n auto                         # testes (em paralelo)
```

## Deploy (Vercel + Neon)

O sistema roda na Vercel (app) com o banco Postgres no Neon, os dois em São Paulo (`vercel.json` fixa a região `gru1`).

**Onde está hoje (desde 30/11/2026):** tudo nas contas da empresa.

- Repositório: `DevBest-Franquias/sist-best-franquias` (antes `base-prospect-management`; o endereço antigo só redireciona).
- Vercel: time **Best Franquias** (`best-franquias`, plano Hobby), projeto `sist-best-franquias`, endereço https://sist-bestpipe.vercel.app/ (até 18/12/2026, prospeccaobestfranquias.vercel.app, que saiu do ar). Desde 18/12/2026 quem publica é o **GitHub Actions** (a cada push na `main`, depois dos testes); a integração Git da Vercel fica desligada. Ver *Deploy pelo GitHub Actions* abaixo.
- Neon: projeto **Prospect DB** (São Paulo, Postgres 18). A branch padrão é a que recebeu a importação (`import-2026-11-30T16:58:14.438Z`); a `DATABASE_URL` aponta para ela.
- O projeto antigo no Neon (conta pessoal) ficou parado como reserva; pode ser apagado depois de alguns dias de uso normal.

1. **Neon**: crie o projeto na região São Paulo e copie a connection string **com pooling** (endereço com `-pooler`).
2. **Vercel**: crie o projeto (*Add New → Project*; se importar o repositório, desligue depois em *Settings → Git → Disconnect*). Ela detecta o Flask sozinha (`index.py`); não mexa em build nem output.
3. Em *Environment Variables*, antes do primeiro deploy:

| Variável | Valor |
|---|---|
| `DATABASE_URL` | connection string do Neon com pooling |
| `SECRET_KEY` | texto aleatório longo (ex.: `python -c "import secrets; print(secrets.token_hex(32))"`) |
| `CRON_SECRET` | texto aleatório longo; a Vercel usa sozinha para chamar a conferência diária |
| `PIPEDRIVE_WEBHOOK_SECRET` | texto aleatório longo; vai no campo *Senha autent. HTTP* do webhook no Pipedrive |
| `PIPEDRIVE_API_TOKEN` | chave da API de um usuário admin do Pipedrive (Preferências pessoais → API) |

Nenhum desses valores precisa ser igual ao de um projeto anterior: trocar a `SECRET_KEY` só faz todo mundo entrar de novo, e o segredo do webhook novo é digitado de novo no Pipedrive.

4. Deploy. No primeiro acesso as tabelas são criadas e, como ainda não há usuários, a tela de entrada vira a **configuração inicial**: a primeira pessoa informa nome, e-mail e senha e entra como administradora. Daí em diante, cada push na `main` publica pelo GitHub Actions.

**Administrador é um cargo, não uma conta.** Não existe usuário "admin" próprio: o cargo é dado a pessoas na tela *Usuários*. A configuração inicial só aparece com o banco vazio. Ao atualizar de uma versão sem perfis, as colunas novas são criadas sozinhas e, se não houver nenhum administrador ativo, o usuário mais antigo recebe o cargo. As variáveis `ADMIN_USER`/`ADMIN_PASSWORD` de versões anteriores não têm mais efeito e podem ser apagadas da Vercel.

Também dá para gerenciar pelo terminal, apontando para o Neon:

```bash
export DATABASE_URL="postgresql://...-pooler...neon.tech/neondb?sslmode=require"
flask --app wsgi create-user fulano@empresa.com   # --admin para criar como administrador
flask --app wsgi set-password matheus
```

**Limite de upload.** A Vercel aceita no máximo 4,5 MB por requisição; o sistema avisa antes de enviar planilhas acima de 4 MB. Um .xlsx desse tamanho tem dezenas de milhares de linhas; acima disso, divida o arquivo.

### Deploy pelo GitHub Actions (desde 18/12/2026)

O workflow `.github/workflows/deploy-vercel.yml` roda os testes (Postgres 18, como a produção) em todo push e pull
request e, num push na `main`, publica na Vercel com a CLI. O repositório **não** fica ligado ao Git da Vercel:
no plano Hobby ela barra o deploy de commits de quem não é dono da conta, e assim cada pessoa commita no
próprio nome. A publicação sai de uma cópia fora do repositório, sem a pasta `.git`, para a Vercel não receber
o autor do commit.

**Ativar (uma vez):**

1. **Vercel** (conta da empresa): *Account Settings → Tokens → Create*, nome `github-actions`, escopo no time
   **Best Franquias**. Copie o token (ele só aparece uma vez).
2. **GitHub** (`DevBest-Franquias/sist-best-franquias` → *Settings → Secrets and variables → Actions*):
   - aba *Secrets* → *New repository secret* (não "Environment secret"): `VERCEL_TOKEN` = o token;
   - aba *Variables* → *New repository variable*: `VERCEL_PROJECT` = `sist-best-franquias` (nome do projeto,
     em *Project → Settings → General → Project Name*) e `VERCEL_SCOPE` = `best-franquias` (o trecho depois de
     `vercel.com/` no endereço do painel).
3. **Vercel**: *Project → Settings → Git → Disconnect* (já feito em 18/12/2026).
4. **GitHub → Actions → Testes e deploy na Vercel → Run workflow** (branch `main`). Confira os dois jobs verdes
   e o rodapé do sistema no ar mostrando o commit publicado (ex.: "Versão 1.0.1 · 1a2b3c4").

As variáveis do app (`DATABASE_URL`, `SECRET_KEY`, `CRON_SECRET`, Pipedrive…) continuam só na Vercel: o
workflow baixa a configuração de produção com `vercel pull`. As tabelas são criadas e atualizadas quando o app
sobe, então não há passo de migração no workflow.

**Custo:** o repositório é privado, e o plano grátis do GitHub dá uns 2.000 minutos de Actions por mês (cada job conta pelo
menos 1 minuto). Uma entrega gasta uns 4; com dois pushes seguidos, os testes do mais
antigo são cancelados e ele vai ao ar junto com o seguinte. Em dezembro de 2026 a cota acabou (testes nos dois bancos e entregas publicadas
duas vezes) e os deploys pararam até renovar. Para economizar, junte mudanças pequenas no mesmo push.

**Pegadinhas:**

- "The job was not started because recent account payments have failed or your spending limit needs to be increased" =
  cota do mês esgotada ou pagamento recusado: veja *Settings → Billing & plans* da conta dona do repositório.
- Se um push não disparar o workflow em 1 minuto, rode à mão (*Run workflow*).
- Depois de mudar uma variável na Vercel, rode o workflow (o "Redeploy" do painel não serve sem o Git ligado).
- "Falta configurar…" no primeiro passo = segredo ou variável do item 2 ausente (ou criado como Environment secret).
- "Projeto não encontrado ou token sem acesso" = nome em `VERCEL_PROJECT` errado, `VERCEL_SCOPE` faltando ou
  token de outro time. O workflow nunca cria projeto novo.
- Token com validade: quando vencer, o deploy falha no passo *Ligar a pasta…*; gere outro e troque o segredo.
- Com o deploy fora do Git, a Vercel não mostra status no commit: confira pelo Actions e abrindo o sistema.
- Depois de publicar, o último passo do job *deploy* cria as marcas de versão (tags) que faltam. Se ele falhar, o deploy
  já valeu e a execução continua verde: o erro fica no log. Com 403, confira em *Settings → Actions → General → Workflow permissions*
  e nas regras de tags do repositório se o GitHub Actions pode criar tags.

### Migrar para outra conta (como foi feito em 30/11/2026)

1. **Vercel nova**: crie o projeto, cadastre as variáveis e aponte `VERCEL_PROJECT`/`VERCEL_SCOPE` (e um `VERCEL_TOKEN` da conta nova) no GitHub, com a `DATABASE_URL` ainda do banco **antigo**. Confira no endereço provisório.
2. **Domínio**: remova o `*.vercel.app` do projeto antigo e adicione no novo, em seguida (ele só fica em um projeto por vez).
3. **Pipedrive**: crie um webhook novo (ou edite o antigo) com a URL `/webhooks/pipedrive` e a senha HTTP = `PIPEDRIVE_WEBHOOK_SECRET` novo; apague o que der 401.
4. **Banco**, num horário sem uso: no Neon novo, *Import data* com a string **direta** (sem `-pooler`) do antigo. A importação cria uma **branch nova** com os dados: marque-a como padrão e use a string dela.
5. Confira as contagens nos dois bancos (`user`, `base`, `contact`, `activity`, `base_file`); só então troque a `DATABASE_URL` e rode o workflow de deploy de novo.
6. Rode a conferência na tela de integração do Pipedrive para trazer o que chegou durante a troca.

Cuidado: a `DATABASE_URL` nunca deve apontar para um banco novo vazio antes da importação. O app cria as tabelas e abre a configuração inicial, e a importação depois dá conflito (foi preciso limpar com `DROP SCHEMA public CASCADE` e importar de novo).

### Outros servidores

```bash
gunicorn -w 2 -b 0.0.0.0:8000 wsgi:app
```

| Variável | Padrão | Uso |
|---|---|---|
| `SECRET_KEY` | aleatória por processo (obrigatória na Vercel) | Assina a sessão de login. |
| `DATABASE_URL` | `sqlite:///instance/prospeccao.db` (obrigatória na Vercel) | `postgresql://...` usa o driver psycopg. |
| `SESSION_COOKIE_SECURE` | `0` (`1` na Vercel) | Use `1` atrás de HTTPS. |
| `MAX_UPLOAD_MB` | `30` (`4` na Vercel) | Tamanho máximo da planilha. |
| `PIPEDRIVE_WEBHOOK_SECRET` | — | Senha HTTP do webhook do Pipedrive. |
| `PIPEDRIVE_API_TOKEN` | — | Chave da API do Pipedrive (histórico, telefones, conferência diária). |
| `CRON_SECRET` | — | Autoriza a conferência diária agendada da Vercel. |
| `COF_DATABASE_URL` | — | Banco do sistema envio-cof, só lido, para trazer os dados do envio de COF (Configurações → Dados e integrações). Some depois da virada. |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | — | Acesso ao bucket privado do R2 com os PDFs da COF, contratos e aditivos (as mesmas do envio-cof). |
| `R2_BUCKET` | `sist-envio-cof` | Bucket dos PDFs. |
| `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` | — | Aplicativo da Microsoft que envia o e-mail da COF ([passo a passo](#e-mail-da-cof)). |
| `MAIL_SENDER` | `cof@bestfranquias.com.br` | Caixa que envia o e-mail da COF. |
| `COM_D1_TOKEN` | — | Token do Cloudflare só de leitura (D1 Read), para trazer os dados do sistema de comissões. Some depois da virada. |
| `COM_CF_ACCOUNT_ID` | o mesmo de `R2_ACCOUNT_ID` | Conta do Cloudflare onde está o banco de comissões. |
| `COM_D1_DATABASE_ID` | banco `comissoes-best` | Id do banco de comissões, se um dia mudar. |
| `COM_R2_ACCOUNT_ID`, `COM_R2_ACCESS_KEY_ID`, `COM_R2_SECRET_ACCESS_KEY`, `COM_R2_BUCKET` | as da COF; bucket `comissoes-best-arquivos` | Só se o bucket de comissões precisar de outra conta ou chave. Para gravar arquivos, a chave precisa de *Object Read & Write*. |

Para rodar os testes contra um Postgres: `TEST_DATABASE_URL=postgresql://... pytest -n auto` (cada processo cria as tabelas uma vez, num banco modelo, `<nome>_gw0_modelo`, e cada teste usa uma cópia nova dele; o usuário precisa poder criar bancos).

### E-mail da COF

O BestPipe envia pela caixa `cof@bestfranquias.com.br` usando o Microsoft Graph (`app/v2/email_envio.py`), sem SMTP. Quem
faz os passos 1 a 3 é um administrador do Microsoft 365.

1. **Caixa:** `cof@bestfranquias.com.br` precisa existir no Microsoft 365 (pode ser caixa compartilhada).
2. **Aplicativo:** em entra.microsoft.com → *Registros de aplicativo* → *Novo registro*, crie `BestPipe COF` (só contas deste
   diretório). Anote o *ID do diretório (locatário)* e o *ID do aplicativo (cliente)*. Em *Certificados e segredos*, crie um
   segredo do cliente e copie o **Valor** (só aparece uma vez). Anote a validade: vencido, o envio para.
3. **Permissão só para essa caixa:** no PowerShell do Exchange Online. O *ID do objeto* é o de *Aplicativos empresariais* →
   `BestPipe COF`, não o do registro.

   ```powershell
   Connect-ExchangeOnline
   New-ServicePrincipal -AppId <ID do aplicativo> -ObjectId <ID do objeto> -DisplayName "BestPipe COF"
   New-ManagementScope -Name "Caixa da COF" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'cof@bestfranquias.com.br'"
   New-ManagementRoleAssignment -App <ID do objeto> -Role "Application Mail.Send" -CustomResourceScope "Caixa da COF"
   Test-ServicePrincipalAuthorization -Identity <ID do objeto> -Resource cof@bestfranquias.com.br
   ```

   **Não** adicione `Mail.Send` em *Permissões de API* no Entra: as duas permissões se somam, e a do Entra deixaria o
   aplicativo enviar por qualquer caixa da empresa. A permissão pode levar até 2 horas para valer. Referência:
   [RBAC para aplicativos no Exchange Online](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac).
4. **Vercel:** cadastre `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` e `AZURE_CLIENT_SECRET` e rode o workflow de deploy de novo.
5. **BestPipe:** Configurações → Dados e integrações → *E-mail da COF* → *Mandar teste para mim*. Chegou certo, *Ligar para o
   time*. Trocar o aplicativo ou a caixa pede um teste novo.

## Nova versão (2.x, em construção)

O sistema está ganhando uma nova versão que junta os outros sistemas da Best (BestPipe, comissões, guia de
copy e contratos) com a prospecção ativa. Ela fica em **/v2**, convive com o sistema atual e **não mexe nos
dados atuais nem nos que chegam do Pipedrive**. Plano completo: [`docs/revamp-v2.md`](docs/revamp-v2.md).

- **Quem entra (V0):** todos; o login já cai na nova versão e, desde a 2.0.0-alfa.4, os endereços antigos (/metas,
  /fila…) abrem a mesma tela nela. A chave *Sistema atual* em *Configurações → Versões* religa a 1.x sem deploy. O **perfil de acesso** de cada pessoa decide as seções (*Configurações → Perfis de
  acesso*): Administrador, Gestor (sub-admin, sem configurações), SDR e Closer (só as próprias metas e ligações),
  Usuário (telas de trabalho do comercial) ou Personalizado. Sem perfil salvo, vale o acesso que a pessoa já tinha.
- **CRM próprio (desde a 2.0.0-alfa.6):** leads (desde a 2.0.0-alfa.14, das Bases de leads da própria 2.0,
  `app/v2/lead_bases.py`, ou cadastrados à mão; as bases do sistema atual e o Pipedrive não alimentam mais o CRM), funil de prospecção
  (o ganho do SDR é a reunião agendada), funil de vendas do closer e reuniões com comparecimento e no-show, com o
  registro de cada movimento do lead (`app/v2/crm.py`). Desde a 2.0.0-alfa.15, atividades (T1, T2, WhatsApp com
  intensidade de mensagens, reuniões), cadências, mensagens de WhatsApp, metas e resultados e a ficha do lead no
  desenho do protótipo (`app/v2/atividades.py`, `atividades_views.py`, `resultados.py`).
- **Telas do sistema atual na 2.x:** *Dados do Pipedrive* tem Bases (com Envios), Fila, Ligações, Metas, o funil e
  o resumo do mês (desde a 2.0.0-alfa.14; o *CRM* tem Leads e as Bases de leads da própria 2.0, e só cai no funil
  de prospecção o lead direcionado para um SDR); *Configurações* tem Usuários, Integração e Alertas. É o mesmo código, registrado de novo em `/v2/...` (`app/v2/shell.py`), com
  a moldura nova (menu lateral recolhível, seções na horizontal no topo, largura toda da tela).
- **Admin master:** o nível mais alto. O primeiro se ativa em *Usuários → Admin master · nova versão →
  Tornar-me o primeiro admin master*; depois, só um master promove outro administrador. Opcional: a
  variável `SUPERADMIN_EMAILS` (e-mails separados por vírgula) na Vercel. Pelo terminal:
  `flask --app wsgi set-master EMAIL_OU_USUARIO` (`--remove` tira).
- **Espelho do sistema atual:** as telas da 2.x leem os dados deste sistema no mesmo banco, ao vivo e só para
  leitura (`app/v2/espelho.py`). *Comercial* mostra metas, conformidade, funil e ligações do mês, as bases e um
  quadro com os negócios abertos de cada funil do Pipedrive; *Onboarding* e *Ongoing* mostram o funil do
  Pipedrive com esse nome, quando existir. Nada é copiado nem alterado.
- **Gestão de rendimento:** *Gestão à Vista → Simulador de funil* (abre com as taxas reais do time e guarda o
  cenário de cada pessoa) e *Metas e KPI’s* (metas mensais de cada área e de cada colaborador, com o resultado do mês).
- **Versões:** 1.x = sistema atual, 2.x = nova versão. Histórico em [`CHANGELOG.md`](CHANGELOG.md) e em
  */v2/versoes*; cada versão ganha uma marca no repositório (`v1.0.0`, `v2.0.0-alfa.1`…), criada sozinha pelo
  workflow de deploy no primeiro deploy que traz o número novo.

## Novidades (novembro de 2026)

- **Ligações só com os SDRs:** Ligações, Histórico, WhatsApp, Por dia e as exportações mostram por padrão só os SDRs, como em Metas (ficam de fora quem está marcado como closer, não prospecta ou desligado em Usuários). "Incluir closers e outros" no painel de filtros mostra todo mundo.
- **Switch SDRs | Closers (Metas e Pipeline):** fora do painel de filtros. Em Metas, o lado Closers mostra a meta de **vendas** (negócios ganhos no funil dos closers, pelo closer dono no momento do ganho): meta, vendas, valor vendido, conformidade, reuniões realizadas recebidas, conversão (vendas ÷ realizadas em 90 dias, misturada com o time) e quantas realizadas por dia a meta pede; as metas dos closers ficam no mesmo "Editar metas". No Pipeline, o switch alterna entre o funil de pré-vendas e o dos closers; outros funis ficam no painel de filtros. Closers = papel "Closer" em Usuários.
- **Perdidos depois de agendar:** negócio com reunião agendada que é marcado como perdido no pré-vendas conta como perdido para o SDR que agendou e entra no comparecimento (realizadas ÷ realizadas + no-shows + perdidos) e no relatório de presença, com o motivo da perda.
- **Motivos sem prefixo:** "Pelo seguinte motivo: Cancelada" vira "Cancelada"; "Atendida por menos de 1 min" é um motivo só.
- **No-show (desde 23/11/2026):** negócio que cai na etapa "Reagendar" do pré-vendas (reconhecida pelo nome; escolha em *Integração → Funil*) conta como no-show para o SDR que agendou. O comparecimento passa a ser realizadas ÷ (realizadas + no-shows). Relatório em *Metas → Comparecimento e no-show* (período do filtro, com a lista dos negócios), no-show na lista de negócios do dia e na aba *Ligações → Por dia*.
- **Atendida pela duração nos dois sentidos:** com a duração conhecida (da nota da telefonia ou maior que zero), ligação com pelo menos N segundos (padrão 60) conta como atendida, e "atendida" com menos que isso conta como não atendida, com o motivo "Atendida por menos de…". Sem duração, vale o título.
- **Meta = reuniões realizadas (desde 16/11/2026):** a meta mensal dos SDRs é a reunião que o closer realizou, creditada ao SDR que agendou com a pessoa (sem agendamento registrado, ao SDR da última ligação). Fonte: a etapa "Reunião realizada" escolhida em *Integração → Funil* (reconhecida pelo nome; chegar depois dela ou ganhar o negócio conta); sem ela, as atividades do tipo Reunião concluídas. A **meta do dia é de reuniões agendadas** = realizadas que faltam ÷ dias úteis ÷ comparecimento (realizadas ÷ agendadas em 90 dias, misturado com o time, peso de 20 agendadas). Ligações, atendidas e "conversou com o cliente" são só etapas de conversão. Funil: ligações → atendidas → conversaram → agendadas → realizadas.
- **Metas em três blocos:** *Meta do mês* (reuniões agendadas × meta), **Conformidade** em destaque (reuniões feitas ÷ reuniões que já deveriam estar feitas pelos dias úteis passados; 100%+ no ritmo, 80–99% atenção, abaixo de 80% fora do ritmo; do time e de cada SDR), *Meta reversa por SDR* (quanto falta, reuniões/dia, ligações por reunião, ligações/dia) e *Indicadores do dia a dia* (KPIs: ligações hoje e no mês, WhatsApp, reuniões realizadas, ritmo de cada SDR).
- **Funil com período:** o funil por SDR das Metas aceita o mês da meta (padrão: os números batem com os da meta) ou 7, 30, 90, 180 e 365 dias (janelas móveis até ontem, com aviso de que não precisam bater com a meta; a meta de ligações continua usando 90). No Pipeline, conversão do funil, taxa de ganho, motivos de perda e passagem SDR → closer aceitam 30 a 365 dias (padrão 30). Funil visual (ligações → atendidas → reuniões agendadas → realizadas) com a conversão entre as etapas, em Metas e no Pipeline.
- **Ligações → Por dia:** atividade de cada SDR em cada dia do período do filtro (ligações, atendidas, tempo falado, WhatsApp, reuniões agendadas), com CSV.
- **Atendida pela duração:** ligação com pelo menos N segundos falados (padrão 60; *Integração → Ligações e títulos → Duração*) conta como atendida, diga o título o que disser — a telefonia só escreve "atendida" a partir de 2 min. 0 desliga.
- **Regras pelo modelo do título:** os títulos são agrupados por modelo (o nome da pessoa vira `[pessoa]` e números viram `#`), e a correção de um modelo vale para todas as variações ("Ligar para Ana", "Ligar para João").
- **Acesso do SDR:** usuário que não é admin e está ligado a um usuário do Pipedrive vê só *Minhas metas* e *Minhas ligações*, com os próprios números. Os demais usuários continuam vendo tudo.
- **Distribuição para o Pipedrive (via API):** na base, *Enviar leads para o Pipedrive* reparte os contatos entre os SDRs (quantos para cada; um para cada por vez, na ordem da pirâmide) e cria pessoa + negócio no nome de cada SDR, com a **etiqueta do negócio = nome da base** (criada no Pipedrive se não existir). Sem chave da API, dá para baixar a planilha de importação com a etiqueta preenchida. A Fila fica congelada (lógica mantida, sem uso no dia a dia).
- **Filtros flutuantes** em Ligações, Metas e Pipeline: painel por cima do conteúdo (que fica centralizado), recolhível (lembrado no navegador); a página volta para o mesmo ponto da rolagem ao refiltrar.

## Ligações pela API4COM (2.0)

Tela **Comercial → Ligações** (`app/v2/telefonia.py`). Cada pessoa cola o próprio token, criado no portal da API4COM em
*Tokens de acesso → Novo Token de Acesso → Nunca expira*. O sistema busca o ramal e cadastra o aviso das ligações sozinho.

- **Botão Ligar** (atividades e ficha do lead): a API4COM chama o Webphone, que precisa estar aberto e online em um só
  navegador, e depois o lead. O aviso de fim (`/webhooks/api4com/<chave da pessoa>`) registra duração, resultado e gravação.
- **Discadas direto no Webphone e recebidas** não geram aviso: entram pela lista de chamadas, buscada enquanto a pessoa usa
  o sistema (no máximo a cada 5 minutos) e uma vez por dia por `/tarefas/ligacoes` (usa `CRON_SECRET`). O lead é achado
  pelo telefone; sem card, o número é procurado nas bases e no
  Pipedrive (mostra o nome e permite criar o card); fora de tudo, fica em *Números sem cadastro*.
- **Golden hour e Power Hour** (`app/v2/power_hour.py`): últimos 30 dias, com as ligações da API4COM; antes da primeira ligação da
  pessoa por ela, valem as do Pipedrive.
- O token fica criptografado com uma chave derivada da `SECRET_KEY`: se ela mudar, cada pessoa conecta de novo.
- Trocar a senha na API4COM invalida o token; a tela pede um novo.

## Integração com o Pipedrive (espelho de atividades)

O sistema espelha as atividades do Pipedrive, onde a extensão da API4COM registra cada ligação, e calcula as métricas na tela **Ligações**.

- **Como chega:** webhook do Pipedrive (`/webhooks/pipedrive`), formatos v1 e v2, autenticado por usuário/senha HTTP (senha = `PIPEDRIVE_WEBHOOK_SECRET`; o segredo não é aceito no endereço, para não ficar em logs). Cada mensagem é guardada crua (`pipedrive_event`) e aplicada no espelho (`pipedrive_activity`, `pipedrive_person`, `pipedrive_user`). Mensagem repetida não duplica; mensagem com erro fica registrada e pode ser reprocessada na tela **Integração**. O webhook sempre responde 200 (o Pipedrive desliga webhooks que falham muito).
- **Resultado da ligação:** sai do **título** que a API4COM escreve ("… não atendida - Ocupado"). Regras editáveis em *Integração → Como os títulos viram resultado*: a primeira regra que aparecer no título decide e o texto depois dela vira o motivo. Em *Integração → Ligações e títulos → Ligações sem classificação*, o sistema mostra de onde vêm as ligações sem resultado: por título, tipo, SDR e causa provável — **sem duração** = tarefa do tipo Ligação criada/concluída à mão pelo SDR ("Ligar", "Retornar"; marque como *Não é ligação*), **com duração** = texto novo da telefonia (diga o resultado). Dá para corrigir vários títulos ali mesmo. Uma regra também pode dizer "Não é ligação" ("Enviar mensagem", "follow"…): a atividade sai das métricas de ligação (WhatsApp/e-mail seguem no seu canal). Em *Como os títulos mais comuns estão sendo lidos*, dá para mudar a leitura de vários títulos e salvar de uma vez: cada troca vira uma correção do título exato (vale antes das regras) e só as atividades desses títulos são recalculadas. O recálculo geral (tipos, regras) só refaz a contagem nas bases das atividades que mudaram de canal. Negação antes de "atendida" ("não foi atendida", "não-atendida") conta como não atendida.
- **Tipo de atividade → canal:** configurável (ligação, WhatsApp, e-mail ou ignorar). Só atividades **concluídas** contam.
- **Bases:** com o telefone da pessoa (webhook de pessoa ou busca pela API), a ligação entra na base e conta no "% da base trabalhada". Depois de ligar o webhook, não suba mais planilhas de ligação, para não contar duas vezes.
- **Histórico e conferência:** *Integração → Importar histórico* puxa pela API os últimos N dias, um período (de/até) ou todo o histórico (o webhook só recebe o que acontece daqui para frente); uma tarefa diária da Vercel (`vercel.json` → `/tarefas/pipedrive`) reconcilia atividades e negócios dos últimos 3 dias e busca telefones que faltam.
- **Negócios e funil:** o webhook de **Negócio** atualiza `pipedrive_deal` e grava cada mudança de etapa em `deal_stage_change` (com data e dono do negócio). *Integração → Funil de pré-vendas* importa funis, etapas e negócios pela API e define qual etapa conta como **conversou com o cliente** e qual como **reunião** (sem escolha, o sistema reconhece "Conectado" e "Reunião agendada" pelo nome). Ganhos, perdas e reaberturas ficam em `deal_status_change`, com o funil e a etapa daquele momento (mudança de funil é uma mudança de etapa para uma etapa de outro funil). A importação só traz a última mudança de etapa de cada negócio; *Buscar histórico dos negócios* lê o histórico do Pipedrive (`/deals/{id}/flow`) e refaz, com data exata, todas as mudanças de etapa, funil, dono e status (a conferência diária busca um pouco por dia). Negócio criado com o webhook ligado já chega completo.
- **Tela organizada em abas:** Visão geral (hoje por SDR, erros), Conexão (webhook e histórico), Ligações e títulos (sem classificação, regras, tipos, toques, duração), Funil e Manutenção (limpeza do log, desfazer). Links antigos com âncora (`#titulos`, `#funil`…) abrem a aba certa.
- **Limpeza automática do log:** a conferência diária apaga as mensagens do webhook já processadas com mais de N dias (padrão 60; 0 = nunca; *Integração → Manutenção*). As com erro ficam até serem resolvidas; o espelho não é afetado.
- **Desfazer:** *Integração → Desfazer sincronização* apaga do sistema as atividades de um período (ex.: uma importação de histórico) ou todo o espelho (atividades, pessoas, negócios e, opcionalmente, o log), junto com a contagem nas bases. O Pipedrive não é alterado; regras de título, tipos, SDRs, etapas do funil e metas ficam; reimportar traz tudo de volta sem duplicar. A tela mostra o período espelhado.
- **Atualização:** Bases, Ligações, Metas, Pipeline e Integração mostram quando chegou a última mensagem do Pipedrive (selo amarelo quando passa de 4 horas sem mensagens; ao passar o mouse, aparece também a última conferência diária).
- **Toques da cadência pelo título (T1, T2…):** atividades com título começando pelo prefixo configurado (padrão "T") e um número são marcadores de toque: não contam como ligação (toques de WhatsApp/e-mail contam no seu canal). O resultado de cada toque é a ligação da API4COM feita para a mesma pessoa depois do toque e antes do próximo (até 7 dias). A tela Ligações mostra, por toque, quantos tiveram ligação, foram atendidos, avançaram para o próximo toque e chegaram à reunião.
- **Tipo "Reunião":** em *Tipos de atividade*, um tipo pode ser marcado como Reunião (ex.: reunião presencial/online): não vira ligação, leva o contato para Convertido e as concluídas aparecem como reuniões realizadas na tela Metas.
- **Histórico de ligações:** clicar no nome do SDR (tela Ligações ou *Hoje por SDR*) abre as ligações dele no período, da mais recente para a mais antiga: data e hora, pessoa, telefone, resultado, motivo, duração, SDR e título, com filtro de resultado, busca por nome/telefone/título e exportação. As telas de ligação também têm a opção "Um dia", e *Hoje por SDR* deixa escolher o dia.
- **Duração (tempo falado):** o campo duração do Pipedrive só tem horas e minutos; os segundos vêm da nota escrita pela telefonia ("Duração: 00:02:35", "2m 35s", "155 segundos"), que vale primeiro. O valor original fica guardado; *Integração → Duração das ligações* mostra como as durações mais comuns são lidas (HH:MM, padrão do Pipedrive, ou MM:SS) e recalcula ao trocar. "Duração: 00:01:23" na nota da atividade vale primeiro.
- **Hoje por SDR (Integração):** atividades de hoje de cada SDR como chegaram (ligações, em aberto, tipo ignorado, sem classificação) e o botão *Conferir*, que busca no Pipedrive as atividades de hoje do SDR e traz o que faltou — se o webhook não enxerga um SDR, aparece aqui.
- **WhatsApp (aba na tela Ligações):** mensagens = atividades concluídas do Pipedrive cujo tipo está marcado como WhatsApp + os "WhatsApp feito" da Fila (creditados ao usuário do Pipedrive de quem registrou). Mesmos filtros das ligações: mensagens, pessoas alcançadas, por dia, por horário e por SDR (com média geral por dia), e exportação CSV. Na tela Metas: mensagens do mês (total e por SDR) e, na visão do dia, mensagens por SDR.
- **Tela Ligações:** ligações, atendidas, taxa, tempo falado, pessoas; por dia; por faixa horária (golden hours); motivos de não atendimento; por SDR (dono da atividade no Pipedrive); filtros de período e SDR; exportação CSV. A coluna "Média por dia (geral)" é a média de cada SDR em todo o histórico (ligações ÷ dias em que ligou), sem depender do filtro. Horários em Brasília (o Pipedrive manda em UTC).
- **Tela Metas (painel do gestor):** todos veem; só administradores editam a meta mensal de reuniões de cada SDR e os feriados. Conta reversa: reuniões que faltam ÷ dias úteis restantes (seg–sex, sem feriados, contando hoje) = reuniões por dia; × ligações por reunião do SDR nos últimos 90 dias (com menos de 100 ligações ou 3 reuniões, usa a taxa do time) = **ligações por dia**. Mostra o ritmo de hoje (ligações feitas × esperado pela hora, expediente 9h–18h), o andamento do time, o funil de 90 dias e o *Dia a dia* (uma coluna por dia útil com o time, a meta do dia como limiar e dourado acima dela). O filtro *Mês | Dia* no topo troca para a visão de um dia inteiro: por SDR, a meta de ligações daquele dia (a conta reversa como estava no começo do dia), feitas, atendidas, reuniões e o resultado; trocar o dia atualiza só o conteúdo, sem recarregar (ligações → atendidas → decisor → reuniões). Reunião conta quando o negócio chega na etapa de reunião, numa etapa depois dela no mesmo funil ou é ganho.
- **Valor padrão por negócio:** negócio sem valor no Pipedrive (vazio ou zero) conta com R$ 19.000 nas contas do sistema (valor do funil, por etapa, cobertura, ticket, valor ganho, parados, exportação — que traz "Valor no Pipedrive" e "Valor considerado"). O Pipedrive não é alterado; o valor muda em *Pipeline → Meta e limites*, e a tela indica quantos negócios estão com valor estimado.
- **Tela Pipeline (Lei da Substituição):** por funil do Pipedrive (abre o que tem mais negócios abertos, ou o padrão escolhido): negócios abertos e valor; **saldo de reposição** semanal (entradas − ganhos − perdidos, 12 semanas; entrada é o negócio que chegou no funil, criado nele ou vindo de outro funil, e ganho/perda conta no funil em que o negócio estava, segunda a domingo; a semana atual não entra no saldo); **cobertura** = aberto ÷ meta do mês, por volume (negócios, padrão do funil de pré-vendas) ou por valor (R$, padrão dos outros funis), escolhido em *Meta e limites* (mínimo configurável, padrão 3x); taxa de ganho, ticket médio e motivos de perda dos últimos 90 dias; negócios por etapa com média de dias na etapa; **negócios parados** há mais de N dias (padrão 14) na mesma etapa; exportação CSV dos abertos. Alertas na tela: saldo negativo 2 semanas seguidas, cobertura abaixo do mínimo e negócios parados. Todos veem; só administradores mudam meta de receita, cobertura mínima, dias de parado e o funil padrão.
- **Recalcular (Metas, admin):** as metas são calculadas na hora; o botão relê as atividades com as regras e tipos atuais, conserta históricos achatados, apaga mudanças de etapa de negócios que sumiram do espelho e busca os históricos pendentes no Pipedrive. Negócio excluído no Pipedrive não conta como reunião.
- **Passagem SDR → closer:** no funil dos closers (escolhido na Integração; sem escolha, o que tem "franquia" ou "vend" no nome), por SDR de origem nos últimos 90 dias: reuniões marcadas, quantas chegaram aos closers (negócio movido pela automação ou criado para a mesma pessoa), em andamento, ganhas, perdidas, taxa de ganho e valor ganho. O SDR de origem é o dono do negócio no pré-vendas. Ganho no pré-vendas conta como reunião nas metas mesmo depois de o negócio ir para outro funil.

**Configurar (uma vez):**
1. Vercel → Environment Variables: `PIPEDRIVE_WEBHOOK_SECRET` (senha inventada), `PIPEDRIVE_API_TOKEN` (Pipedrive → Configurações pessoais → API) e, opcional, `CRON_SECRET` (habilita a conferência diária). Rode o workflow de deploy de novo.
2. No sistema, *Integração*: copie o endereço do webhook.
3. No Pipedrive, *Configurações → Ferramentas e aplicativos → Webhooks*: ação *Tudo*, objetos **Atividade**, **Pessoa**, **Negócio** e **Usuário** (um webhook por objeto), esse endereço, usuário HTTP qualquer e **senha HTTP = `PIPEDRIVE_WEBHOOK_SECRET`**.
4. *Integração → Importar histórico* e depois *Buscar telefones*.
5. *Integração → Funil de pré-vendas → Importar funis e negócios*; confira as etapas de decisor e reunião e o funil dos closers. Depois, *Buscar histórico dos negócios* até zerar os pendentes.
6. *Metas → Editar metas*: meta de reuniões do mês por SDR e feriados.
7. *Pipeline → Meta e limites*: meta de receita do mês do funil de vendas.

## Desempenho e movimento

- Tabelas cabem na largura da tela, sem rolagem lateral: no computador, textos longos quebram ou encurtam (e-mail com reticências) e, em telas médias, o DDD sai (já está no telefone) e os canais ficam só com o ícone; no celular, cada linha vira um cartão "rótulo: valor" (`public/static/table.js`).
- Cada página entra com animação: cards em sequência, números contando até o valor, barras crescendo (desligada para quem pede menos movimento no sistema operacional). Uma barra fina no topo mostra que a próxima página está carregando, e os envios que fazem o sistema trabalhar (importações, recálculos, planilhas) mostram um "aguarde" com barra e travam o botão para não enviar duas vezes (`data-wait` no formulário; `public/static/motion.js`).

- Cada consulta ao banco na Vercel atravessa a rede até o Neon, então o que pesa é o número de consultas por tela. Configurações e marcos do funil são lidos uma vez por requisição (`request_cache`, limpo a cada commit); a fila calcula os sinais de todas as bases numa consulta só; o mix de canais e o combustível são consultas agregadas.
- A inicialização guarda a versão do esquema (`schema.versao` em `app_setting`): enquanto ela não muda, o app não refaz `create_all`, colunas e índices a cada instância nova.

## Formato das planilhas

A primeira linha preenchida é o cabeçalho. Acentos, maiúsculas e espaços são ignorados ao reconhecer as colunas.

| Planilha | Colunas | Obrigatórias |
|---|---|---|
| Base | Nome completo (ou Nome), Telefone (ou Celular/WhatsApp), E-mail | Nome e Telefone |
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
  auth.py          login/logout e Minha conta
  users.py         tela de usuários (admin)
  pipedrive.py     espelho do Pipedrive (webhook, títulos, API)
  integrations.py  webhook, tarefa diária e tela Integração
  calls.py         tela Ligações (+ call_metrics.py)
  goals.py         conta reversa das metas (+ goals_views.py: tela Metas)
  pipeline.py      saldo de reposição, cobertura e parados (+ pipeline_views.py: tela Pipeline)
  priority.py      prioridade (pirâmide) dos contatos
  fila.py          fila do dia (+ fila_views.py) e cadence.py (cadência de toques)
  mix.py           mix de canais e combustível das bases
  alerts.py        alertas (+ alerts_views.py)
  push.py          envio de leads das bases para o Pipedrive
  permissions.py   regras de permissão
  version.py       versões (1.x atual, 2.x nova) e leitura do CHANGELOG
  v2/              nova versão (/v2): telas, espelho do sistema atual (espelho.py), metas e cenários
                   (metas.py), migrações e prototipos/bestpipe (referência)
  templates/       HTML (Jinja)
  icons.py         ícones Lucide embutidos (SVG)
public/static/      CSS, JS (histórico, tema, limite de upload) e brand/ (tokens, fonte, logos)
index.py, wsgi.py   pontos de entrada (Vercel e gunicorn)
tests/              pytest
docs/               plano da nova versão (revamp-v2.md) e documentos do BestPipe
```

## Decisões e pontos em aberto

- **As atividades são guardadas pelo telefone/e-mail**, não ligadas a um contato. Por isso, uma atividade enviada antes de uma base existir passa a contar quando a base é importada, e excluir uma base não apaga as atividades.
- **Inserção do 9**: segue a regra combinada (todo número de 8 dígitos recebe o 9). Se as bases tiverem telefones fixos, eles viram um "celular" que não existe. Nesse caso, dá para inserir o 9 só quando o número começa com 6–9.
- **Contagem**: cada linha da planilha de atividade conta como um contato. Duas ligações no mesmo dia contam 2.
- **Próximos passos sugeridos**: API (JSON com token) para BI, tela de gestão de usuários, limite de tentativas de login e migrações de banco (Alembic) ao trocar para PostgreSQL.

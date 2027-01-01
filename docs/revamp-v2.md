# Nova versão (2.x): plano do revamp

Base: reunião "Unificação de sistemas CRM e pipeline com arquitetura integrada" (18/12/2026) e os arquivos
do BestPipe (`docs/bestpipe/`). Este documento diz **onde cada coisa mora**, **o que não pode quebrar** e
**o que falta decidir**. Atualize-o a cada versão.

## 1. A ideia em uma frase

O Base Prospect vira o sistema central da Best Franquias. Os outros sistemas entram nele aos poucos,
**em paralelo** ao sistema atual, numa nova versão (2.x). Desde a V0 (2.0.0-alfa.3) o login cai nela e cada pessoa vê o que o perfil
de acesso libera. Nada do
que existe hoje é desligado ou apagado durante a construção.

## 2. Regras de convivência (o que não pode quebrar)

1. **O código e os dados do sistema atual (1.x) continuam iguais.** Desde a 2.0.0-alfa.4 os endereços dele abrem a
   mesma tela dentro da 2.x; a chave "Sistema atual" (*Configurações → Versões*) religa o 1.x na hora, sem deploy.
2. **Os dados que chegam do Pipedrive não mudam de lugar.** Webhook, tarefa diária e API continuam
   gravando nas mesmas tabelas. A nova versão só **lê** essas tabelas (há teste garantindo isso).
3. **O que é da nova versão fica em tabelas `v2_`**, criadas por migrações numeradas
   (`app/v2/migrations.py`). Nunca se altera ou apaga coluna de tabela do sistema atual por causa da 2.x.
4. **Acesso (V0):** todo usuário ativo entra em `/v2` e o **perfil de acesso** (`app/v2/secoes.py`, tabela
   `v2_user_access`) decide as seções. Seção fora do perfil leva à primeira que a pessoa pode abrir. As telas do
   sistema atual dentro da 2.x são o mesmo código registrado de novo em `/v2/...` (`app/v2/shell.py`): os
   links e redirecionamentos delas ficam em `/v2`.
5. **Mesmo banco (Neon), mesmo deploy (Vercel), mesmo login.** Nada de projeto novo para configurar.
6. **Cada entrega vira uma versão** (ver §7), com marca no repositório para dar para voltar a ela.

## 3. Quem acessa

| Perfil (V0) | Sistema atual (1.x) | Nova versão (2.x) hoje | Depois |
|---|---|---|---|
| Admin master | Tudo | Tudo; decide quem mais é master | Libera perfis e acessos temporários |
| Administrador ("admin normal") | Tudo | Tudo, inclusive Configurações | Tudo, menos o que for só do master |
| Gestor (sub-admin) | Como hoje | Todas as áreas e seções, sem Configurações (só Alertas) | Painéis e funis do time |
| SDR | Só Metas e Ligações | Só as próprias Metas e Ligações | Funil de prospecção, atividades, metas |
| Closer | Só Metas e Ligações | Só as próprias Metas e Ligações | Funil closer, atividades, metas, COF |
| Usuário | Tudo menos Usuários e Integração | Fila, Bases, Ligações, Metas, Pipeline, Envios e Alertas | — |
| Personalizado | — | Seção por seção, marcadas em Configurações → Perfis de acesso | — |
| Implantador / Consultor | — | Ainda não (Personalizado com Onboarding ou Ongoing) | Onboarding / Ongoing |

- **Time (2.0.0-alfa.4, migração 3):** Mikael Fernandes e Paulo Victor, SDR; Thiago Pereira e Ramon Capone, closer;
  Leina e Filipe Figueiredo, gestor (vê os números do time inteiro); André Perdomo e Ramon Sereno, usuário.
- **Perfil padrão**, sem nada salvo: ligado a um usuário do Pipedrive → SDR ou Closer (pelo papel dele); os outros
  → Usuário. Administradores mudam o perfil em *Configurações → Perfis de acesso*; "Voltar ao padrão" apaga o salvo.

- **Admin master** é marcado em *Usuários → Admin master · nova versão* (o primeiro se ativa sozinho:
  "Tornar-me o primeiro admin master") ou pela variável opcional `SUPERADMIN_EMAILS` na Vercel.
- Os níveis Lead, Implantador e Consultor ainda não existem no sistema; entram quando a 2.x abrir. O
  quadro de perfis do BestPipe (`docs/bestpipe/prompt-de-construcao.md`, §3) é a referência.

## 4. Os 4 sistemas e onde cada um mora

| Sistema | Situação | Onde está na nova versão |
|---|---|---|
| **Prospecção ativa** (Base Prospect atual) | No ar, dados reais | *Comercial → Prospecção ativa* (tela nativa: metas e conformidade por SDR, funil do mês e ligações, com navegação por mês), *Comercial → Gestão de base* (bases, contatos trabalhados e canais) e *Comercial → Painel* (resumo do mês) |
| **BestPipe** (CRM próprio) | Espelho do Pipedrive + protótipo de referência | *Comercial → BestPipe*: quadro nativo com os negócios abertos de cada funil do Pipedrive (lidos do espelho do sistema atual); o protótipo clicável fica como referência do que vem |
| **Gestão de comissões** (provisionamento) | Virada feita em 22/12/2026 (2.0.0-alfa.73): dados, telas do time, gravação, acesso do franqueado e o botão que liga tudo | *Ongoing → Comissões* (tela reservada). Plano e decisões: `docs/comissoes-integracao.md` |
| **Guia de copy e contratos** | Aguardando os arquivos | *Marketing → Guia de copy e contratos* (tela reservada) |
| **Envio de COF** (sistema envio-cof, Next.js) | Vindo para dentro do BestPipe; o sistema separado vai ser desligado | *Time comercial → COF*. Decisão de 21/12/2026: um banco só (tabelas `v2_cof_` no banco do BestPipe, com os ids de lá), PDFs no mesmo bucket do R2, login do BestPipe. Fases: 1 dados e arquivos (2.0.0-alfa.19); 2 telas do time só para consulta (2.0.0-alfa.24), e o envio pela ficha do lead liga na virada; 3 páginas do candidato, a COF com a confirmação de recebimento e o formulário de qualificação (2.0.0-alfa.25, desligadas até a virada, com prévia para o time; o link de cadastro foi para a fase 4, porque gera a COF); 4 criar e mandar a COF, link de cadastro e modelos (2.0.0-alfa.26, gravam só depois da virada; antes, Prévia de COF gera o PDF sem gravar), contratos (2.0.0-alfa.27) e aditivos (2.0.0-alfa.29), com a mesma regra (antes da virada, só a prévia do PDF), mensagens padrão (2.0.0-alfa.30, editar só depois da virada) e editor do formulário de qualificação (2.0.0-alfa.31, publicar só depois da virada); 5 virada (2.0.0-alfa.32: botão em Configurações → Dados e integrações, que faz a cópia final e só liga se ela conferir; feita em 21/12/2026. Depois, o envio-cof (só `envio-cof-bestfranquias.vercel.app`, sem domínio próprio para passar) fica de pé só redirecionando tudo para o BestPipe: os links já mandados abrem aqui com o mesmo token e os endereços do painel antigo levam à tela equivalente (2.0.0-alfa.34). Os links novos saem no endereço do BestPipe (2.0.0-alfa.39). O banco antigo é guardado como arquivo e apagado; o projeto antigo (o redirecionamento) e o bucket do R2 ficam) |

Também em destaque: **Gestão de rendimento**, com o *Simulador de funil comercial* e as *Metas do time*,
em *Gestão à Vista*, ambos telas nativas desde a 2.0.0-alfa.2 (V0). O simulador já abre com as taxas reais do
time (últimos 90 dias) ao lado de cada campo e guarda o cenário de cada pessoa no banco. As metas do time ficam
na tabela `v2_document` (espaço `simulador`, coleções `metas` e `equipes`), então todos os administradores veem
os mesmos números; o cenário de cada um fica na coleção `cenarios`.

**Espelho do sistema atual:** a 2.x lê os dados do sistema atual no mesmo banco, ao vivo e só para leitura
(`app/v2/espelho.py`). O que entra no sistema atual (ligações, metas, bases, negócios do Pipedrive) aparece na
2.x na hora, sem cópia nem sincronização. Se uma leitura falhar, a tela da 2.x mostra o que conseguiu e não
cai.

## 5. Navegação (decidida na reunião)

Menu vertical à esquerda dividido em seções; o nome da seção é o divisor e os botões das telas ficam embaixo
dela (desde a 2.0.0-alfa.5); cada seção recolhe e abre. O admin master muda seções, ordem e telas em
*Configurações → Menu* (`app/v2/menu.py`, guardado em `v2_document`); Configurações fica sempre no rodapé do menu.

| Seção (padrão, desde a 2.0.0-alfa.8) | Telas |
|---|---|
| CRM | Painel do CRM · Leads (por base ou em tabela; Bases e Envios moram aqui) · Funil de prospecção · Funil de vendas · Reuniões · Fila · Ligações |
| Dados do Pipedrive | Painel do mês · Quadro de negócios · Funil do Pipedrive · Metas de reuniões · Resumo do mês |
| COF (em andamento) | COFs enviadas (lista, detalhe, respostas do formulário, contratos, aditivos, mensagens padrão e editor do formulário; só consulta até a virada) |
| Comissões (em andamento) | Painel de comissões |
| Gestão à Vista | Painel · Simulador de funil · Metas do time |
| Marketing | Painel · Guia de copy e contratos |
| Onboarding | Painel de implantação, Atividades (desde a 2.0.0-alfa.192 o cronograma padrão abre pelo Ajustar do cronograma e os concluídos e perdidos, pelo painel) |
| Ongoing | Painel |

- **CRM** (o nome do sistema é BestPipe): o CRM próprio, onde o time atua (`app/v2/crm.py`, tabelas `v2_lead`,
  `v2_lead_event` e `v2_meeting`). Leads vêm das bases do sistema ou são cadastrados à mão; funil de prospecção
  (o ganho do SDR é a reunião agendada) e funil de vendas (closer); cada agendamento é uma linha e o resultado
  (compareceu, no-show do lead ou do closer) sai dali; toda mudança vira um registro do lead.
  Desde a 2.0.0-alfa.7 as bases da prospecção ativa estão dentro do CRM (`app/v2/crm_sync.py`): todo contato das
  bases e toda pessoa com negócio no Pipedrive é lead, com os contatos já feitos e a situação no Pipedrive; quem já
  foi trabalhado sai de Lead novo sozinho (Tentativa, Reunião agendada ou Perdido, conforme o Pipedrive), uma vez
  por negócio e sem desfazer o que o time mexer. Roda ao abrir o CRM (a cada 10 min), na conferência diária e no
  botão "Atualizar com o Pipedrive".
  Desde a 2.0.0-alfa.8 Leads e Bases são uma área só (as bases são os leads agrupados: *Por base* e *Tabela*) e o
  funil de prospecção só mostra o lead direcionado para um SDR (na base, em quantidade, pela pirâmide; ou na tabela).
  Na 2.0.0-alfa.9 as etapas dos funis do Pipedrive (pré-vendas, menos a entrada, e novas franquias) foram trazidas
  uma vez só, como carga inicial (marca `crm/sync/carga_funis` em `v2_document`); depois disso a etapa é do CRM e a
  atualização só traz informação (contatos, situação, etapa no Pipedrive). A equivalência de etapas é pelo nome
  (`crm_sync.sdr_stage_for` e `sales_stage_for`). E-mail é canal opcional e não conta como contato no CRM.
  Na 2.0.0-alfa.10: indicador de sincronia no topo (`crm_sync.status`) e *Sincronizar agora* na ficha do lead
  (`crm_sync.sync_lead`: pessoa, negócios e atividades pela API, gravados no espelho como o webhook faz).
  Na 2.0.0-alfa.11 a carga conta o funil de pré-vendas de cada SDR (`crm_sync.presales_pipelines`), liga o dono
  no Pipedrive ao login também por e-mail ou nome (`owner_logins`) e roda de novo (migração 7). Conferência no
  Painel do CRM (`load_report`).
  Na 2.0.0-alfa.12 admin e admin master viraram crachás: o acesso continua total (`secoes.profile_of`), mas a função
  no time (`secoes.function_of`, salva em `v2_user_access`) e o cargo escrito (`secoes.cargo_of`, em `v2_document`)
  ficam com a pessoa. O admin master muda a data dos registros do lead (`crm.change_event_date`).
  **Na 2.0.0-alfa.14 a ligação com as bases do sistema atual e com o Pipedrive foi desfeita**: o `crm_sync.py` saiu
  (nada mais cria lead a partir de contato ou pessoa do Pipedrive, nem mexe em etapa), e as colunas que ele
  preenchia (`touch_count`, `pd_*`) ficam só para consulta nos leads antigos. A 2.0 tem as próprias **Bases de
  leads** (`app/v2/lead_bases.py` e `lead_bases_views.py`, tabelas `v2_lead_base` e `v2_lead_base_file`, coluna
  `v2_lead.lead_base_id`; seção de acesso `crm_bases`), com as funções das bases do sistema atual, e cada linha da
  planilha vira lead. Leads é uma tabela só (`crm.leads_page`, `next_step`, `time_in_stage`); o próximo passo é a
  reunião agendada até o CRM ter tarefas. Bases, Fila e Ligações do sistema atual voltaram para Dados do Pipedrive
  (migração 8).
  **Na 2.0.0-alfa.15 o CRM ganhou atividades** (`app/v2/atividades.py` com as regras e `atividades_views.py` com as
  telas; tabelas `v2_activity`, `v2_cadence`, `v2_template` e `v2_lead_file`, coluna `v2_lead.data` para os campos
  do lead e a qualificação; migração 9 com as cadências e mensagens prontas), como no protótipo do BestPipe: T1 →
  T2 → intensidade de mensagens → WhatsApp → 2 dias úteis → perdido, atividades da reunião para o closer e o SDR,
  próximo passo obrigatório e horário de operação por pessoa (documento `crm/config/atividades`). A ficha do lead
  segue a imagem combinada, com os registros ainda divididos pela jornada. Metas e resultados do CRM em
  `app/v2/resultados.py` (documento `crm/metas/principal`). Configurações → Dados e integrações
  (`data_integrations`); a integração do Pipedrive fica no menu de Dados do Pipedrive. Nada do Pipedrive aparece
  mais nas telas do CRM.
  Na 2.0.0-alfa.16 a migração 10 apagou do CRM os leads da carga antiga (os que têm alguma marca dela: `contact_id`,
  `base_id`, `pd_*`, `touch_count`, `last_contact_on`), com o que é deles nas tabelas v2_.
- Cadência por atividade (2.0.0-alfa.268): `app/v2/cadencia.py`, tabela `v2_cadence_task`. Cada atividade cadastrada tem pipeline,
  gatilho (entrar na etapa ou encerrar outra da cadência), responsável, D+N (úteis ou corridos), horário e situação (teste, ativa, pausada). As automações
  antigas (T1, T2, confirmação, COF) seguem em `atividades.py` até a equipe decidir trocar.
- **Dados do Pipedrive**: o que ainda chega do Pipedrive, para conferência enquanto ele estiver ativo, e a
  prospecção ativa com as bases do sistema atual (Bases, Fila e Ligações). O funil (antes "Pipeline") é a Lei da
  Substituição com esses dados.
- **Backlog** (Configurações; até a alfa.137, Andamento da 2.0): porcentagem pronta (também na lista de Configurações), backlog e log de versões.

Onde a tela ainda não existe, ela mostra o que vai entrar e o que falta (template `v2/placeholder.html`).

## 6. Fases (proposta até o fim de janeiro de 2027)

| Fase | Até | Versão | Entrega |
|---|---|---|---|
| 0 · Fundação | 18/12/2026 | 2.0.0-alfa.1 | Área nova com os 5 blocos, BestPipe e simulador hospedados, admin master, versionamento ✅ |
| V0 · Telas nativas | 18/12/2026 | 2.0.0-alfa.2 | Comercial espelhando o sistema atual (painel, prospecção, base, quadro do Pipedrive), Onboarding/Ongoing com o funil do Pipedrive quando existir, simulador e metas nativos ✅ |
| V0 · No ar para o time | 18/12/2026 | 2.0.0-alfa.3 | Login cai na 2.x; telas do sistema atual no Comercial e em Configurações; perfis de acesso por seção ✅ |
| V0 · Tudo na 2.x | 18/12/2026 | 2.0.0-alfa.4 | Endereços do 1.x abrem a 2.x (com chave para religar), perfil de cada pessoa do time ✅ |
| V0 · CRM próprio | 18/12/2026 | 2.0.0-alfa.5 / .6 | Menu em seções, andamento da 2.0; leads, funil de prospecção, funil de vendas, reuniões com no-show e registro de cada movimento; seção Dados do Pipedrive ✅ |
| V0 · Bases no CRM | 18/12/2026 | 2.0.0-alfa.7 | Contatos das bases e pessoas do Pipedrive como leads, com contatos feitos, situação no Pipedrive e etapa automática; Bases, Fila e Ligações na seção CRM ✅ |
| V0 · Leads = bases | 19/12/2026 | 2.0.0-alfa.8 | Leads por base ou em tabela numa tela só; Lead novo só para o SDR direcionado; menu com largura ajustável arrastando ✅ |
| V0 · Funis do Pipedrive | 19/12/2026 | 2.0.0-alfa.9 | Etapas de pré-vendas e de novas franquias trazidas uma vez; barra de direcionados nas bases; tabela por base; filtros automáticos ✅ |
| V0 · Sincronia por lead | 19/12/2026 | 2.0.0-alfa.10 | Indicador "sincronizado com o Pipedrive" no topo; Sincronizar agora na ficha do lead ✅ |
| V0 · Funil de cada SDR | 19/12/2026 | 2.0.0-alfa.11 | Carga com o funil de pré-vendas de cada SDR; conferência da carga; sem barras de rolagem ✅ |
| V0 · Crachás e datas | 19/12/2026 | 2.0.0-alfa.12 | Admin master muda datas dos registros; seta de voltar; fim da jornada ganho/perdido; admin como crachá, com função e cargo ✅ |
| 1 · Sistemas acoplados | ~08/01 | 2.0.0-alfa.3 / .4 | Comissões e Guia de copy dentro da 2.x (assim que chegarem os arquivos); COF e Gestão de base com as primeiras telas |
| 2 · BestPipe de verdade | ~15/01 | 2.0.0-beta.1 | Leads, eventos e atividades no banco (tabelas `v2_`), permissões no servidor, fluxo T1 → T2 → WhatsApp → 2 dias → perdido, contador de capacidade diária (500 leads/SDR/semana, ~200 ligações/dia) |
| 3 · Abrir para o time | 31/01 | 2.0.0 | Perfis novos (Lead, SDR, Closer, Implantador, Consultor), acesso temporário dado pelo master, teste com o time; sistema atual continua acessível em paralelo |

O Pipedrive só deixa de ser a fonte quando o BestPipe estiver validado com o time. Até lá, o espelho do
Pipedrive segue intacto.

## 7. Versionamento

- **1.x = sistema atual**, **2.x = nova versão**. Versões em `app/version.py`; histórico em `CHANGELOG.md`
  (aparece em */v2/versoes*); rodapé das telas mostra a versão e o build (commit).
- **Marcas no repositório (tags):** `v1.0.0` (o sistema antes do revamp), `v2.0.0-alfa.1` (a fundação) e
  `v1.0.1` (deploy pelo GitHub Actions). Para ver ou voltar a uma versão: `git checkout v1.0.0`.
- **Sufixos:** `-alfa.N` em construção, `-beta.N` em teste com o time, sem sufixo = liberada.
- **A cada entrega:** subir o número em `app/version.py`, escrever a entrada no topo do `CHANGELOG.md` e
  commitar. A marca é criada sozinha no fim do job `deploy` do workflow, no primeiro deploy que traz o
  número novo (`.github/scripts/marcar_versoes.py`); ninguém precisa rodar `git tag`.
- **Banco da 2.x:** migrações numeradas em `app/v2/migrations.py`, aplicadas uma vez no `init_db` e
  registradas em `v2_schema_migration` (lista em */v2/versoes*). Só se acrescenta; nunca se edita uma
  migração já publicada.

## 8. Decisões em aberto

Da reunião:
- Arquivos do **Guia de copy e contratos** (para acoplar). Comissões: ver `docs/comissoes-integracao.md`.
- Prompt original do **simulador de funil comercial** (para manter as regras alinhadas).
- Acesso à **API do Meta Business** (WhatsApp oficial) — responsável: Matheus.
- Quando o Pipedrive deixa de ser a fonte dos dados.

Do BestPipe (`docs/bestpipe/prompt-de-construcao.md`, §10 e §11):
- Etapas e campos do **Onboarding** e do **Ongoing** (provisórios); Ongoing sem "Ganho"?
- **Feriados** contam como dia não útil para os prazos (2 dias úteis, D-1)?
- Metas do implantador e do consultor; SLA de lead parado (hoje 7 dias); reativação de leads antigos.
- Para produção: tarefas agendadas no servidor (prazo do WhatsApp, avisos), fuso America/Sao_Paulo,
  LGPD (CPF/RG: base legal, log de acesso, retenção), validações no servidor, controle de versão no card
  espelhado, ícones empacotados localmente (hoje vêm do unpkg).

## 9. Para quem for programar a 2.x

- Código novo em `app/v2/` (blueprint `/v2`), telas em `app/templates/v2/`, estilo em `public/static/v2.css`
  (tokens do design system, modo diurno e noturno).
- Aba nova: acrescente em `BLOCKS` (`app/v2/__init__.py`), crie `templates/v2/<bloco>_<aba>.html` e registre a
  tela em `menu.PAGES` (com a seção padrão); ela aparece sozinha no menu, mesmo com o menu já configurado.
- Tabela nova: modelo com prefixo `v2_` em `app/v2/models.py` + migração numerada nova em `migrations.py`.
- Dados da aba: escreva uma função em `VIEWS` (`app/v2/__init__.py`) que devolve o contexto da tela.
- Ler o sistema atual: só por `app/v2/espelho.py`, sempre dentro de `safe()` (se falhar, desfaz a sessão e
  devolve um valor vazio, para a tela não cair). Nada de gravar nas tabelas do sistema atual.
- Dados próprios pequenos (metas, cenários): `v2_document` por `app/v2/metas.py`; dados com estrutura
  própria pedem tabela `v2_`.
- Telas são nativas (Jinja + `public/static/v2-*.js`); não hospede páginas prontas. O protótipo do BestPipe
  (`app/v2/prototipos/bestpipe/`) fica só como referência visual.
- CRM próprio: regras em `app/v2/crm.py` (o que pode mover para onde, agendamento, resultado da reunião,
  métricas), telas em `app/v2/crm_views.py` e `templates/v2/crm_*.html`; tudo o que muda num lead passa por
  `_log` (registro). Testes em `tests/test_v2_crm.py`.
- Tela do sistema atual nova na 2.x: blueprint em `shell.register` (`app/__init__.py`) com o endereço em
  `shell.PREFIXES`, e a seção em `secoes.SECTIONS`/`BLUEPRINT_SECTION`.
- Testes em `tests/test_v2.py`: perfis de acesso, telas do sistema atual na moldura nova, páginas com dados do sistema
  atual, tela que não cai quando a leitura falha e "a 2.x não grava nas tabelas do sistema atual".

## Implantação do franqueado (onboarding)

Código em `app/v2/onboarding.py` (regras) e `app/v2/onboarding_views.py` (telas).

- **Jornada**: o closer marca Ganho e escolhe o implantador; o lead entra no funil de onboarding e recebe uma cópia do
  modelo de cronograma padrão, com início no dia do ganho, na Semana 1 do painel. Concluir uma etapa ou passar da
  semana 1 leva o funil de Início do onboarding para Em implantação. O Ganho do onboarding segue como era.
- **Um registro só**: os dados da unidade ficam no lead (`v2_lead.data`, chaves `onb_*`) e as anotações das etapas no
  registro dele (`v2_lead_event.onb_step_id`). O closer vê tudo, sem mexer no cronograma.
- **Cronograma**: `v2_onb_plan` (com lead é o do franqueado, sem lead é um modelo) e `v2_onb_step`. A etapa guarda o
  dia (1 = início), não a data: mudar o início anda tudo. Mudar um modelo só vale para os próximos franqueados.
- **Dependências** avisam (cadeado e aviso na etapa), mas não impedem de concluir, como no Pipedrive. Ao mudar um
  prazo, as etapas em aberto que dependem dela podem andar junto.
- **Semana do painel** é de quem arrasta: não muda sozinha com a data.
- **Modelo da Best Franquias** (2.0.0-alfa.63): copiado do Pipedrive em `app/v2/onb_modelo.py`, carregado pela migração
  19. Depois dela, a edição é só pela tela Modelos.
- **Feriados e barras** (2.0.0-alfa.66): `DaysOff` junta fins de semana, feriados nacionais e a lista das Metas
  (`metas.feriados`, só leitura aqui). `onboarding.feriados` guarda a lista com que os cronogramas foram calculados;
  quando muda, `days_off()` recalcula. O prazo total (`days`) é em dias corridos (2.0.0-alfa.69); só as etapas
  pulam fins de semana e feriados.
- **Dias úteis** (`v2_onb_plan.workdays`): no modelo os dias das etapas são úteis; na cópia do franqueado viram dias
  corridos a partir do início dele. **Subtarefas** ficam em `v2_onb_step.checklist` (JSON).

## Ligações pela API4COM (2.0.0-alfa.82)

Código em `app/v2/telefonia.py` (regras) e `app/v2/telefonia_views.py` (telas). Como usar: README.

- **Um token por pessoa**: a API4COM não tem token de empresa. `v2_call_user` guarda o token criptografado, o ramal e o
  hash da chave do endereço do aviso, trocada a cada conexão (o aviso da API4COM não é assinado).
- **`v2_call`** é uma linha por ligação. `ref` (callRef) vai na chamada e volta no aviso; `api_id` evita repetir na busca
  da lista. Só `callRef` sai daqui nos metadados, nunca dados do lead.
- **Horários**: a ligação do botão usa o nosso relógio, porque o aviso não diz o fuso. A lista vem em UTC (Z).
- **O resultado da conversa é do SDR**: a ligação não conclui a atividade; no fim, a tela abre o registro.
- **A conferir com a primeira conta real**: gravação abrindo no navegador, horários da lista e ligações diretas chegando.

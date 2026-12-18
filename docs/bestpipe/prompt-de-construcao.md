# BestPipe: prompt de construção para produção

Documento de passagem do protótipo para o sistema real. Reúne o que foi pedido, como cada pedido virou regra e lógica, o que mudou no caminho e o que falta para ir ao ar.

Versão de 18/12/2026, gerada a partir do protótipo clicável (BestPipe, versão de 18/12/2026) e de todos os feedbacks dados durante os testes.

---

## 0. Como usar este documento

Este arquivo foi escrito para ser entregue a um time de desenvolvimento ou a uma IA de código (por exemplo, o Claude Code) como **prompt de construção**. Use junto com dois anexos:

| Arquivo | Papel |
|---|---|
| `regras.md` | **Fonte da verdade das regras de negócio.** Cada regra tem a data em que foi definida. Em caso de dúvida entre este prompt e o `regras.md`, vale o `regras.md`. |
| `prototipo/index.html` (com `assets/`, `fonts/`, `intro/`) | **Referência visual e de comportamento.** Abra no navegador, troque de perfil e teste os fluxos. Não é código de produção (ver seção 10). |

Sugestão de prompt de abertura para quem for construir:

> Você vai construir o BestPipe, um CRM interno da Best Franquias, para produção. Leia por completo `BestPipe-prompt-de-construcao.md` (visão, arquitetura, modelo de dados, automações, pendências) e `regras.md` (regras de negócio detalhadas, que são a fonte da verdade). Use `prototipo/index.html` como referência de interface e de comportamento: reproduza as telas e os fluxos, mas não reaproveite a arquitetura do protótipo (tudo no navegador, localStorage, troca de perfil sem login). Antes de codar, proponha a stack e o plano por etapas, liste as dúvidas que este material não responde e confirme comigo.

---

## 1. Contexto e objetivo

- **O que é:** CRM próprio para gestão de leads e negociações de franquias, inspirado no Pipedrive. O incômodo com o Pipedrive é usar cerca de 10% dos recursos dele e conviver com uma interface poluída.
- **Princípio central** (do estudo que originou o escopo): o CRM gira em torno de **um registro único por oportunidade** e de **um histórico de eventos**. Etapa, automação e indicador são consequências desse histórico. O CRM responde a quatro perguntas: **quem é a pessoa, o que está em jogo, o que fazer agora e o que já aconteceu.**
- **Regra de ouro de uso:** o usuário só faz uma coisa, que é **concluir a atividade e informar o resultado**. O sistema registra o evento, move a etapa, cria o próximo passo e atualiza os números.
- **Identidade visual:** design system Best Franquias. Roxo da marca `#4E008E`, fonte Zalando Sans, tema claro e escuro, logos em `assets/`.

---

## 2. O que aprendemos com os testes (princípios de produto)

Estes princípios vieram dos feedbacks e devem guiar qualquer tela nova:

1. **Menos é mais.** Cada informação que não ajuda a decidir o próximo passo sai da tela ou vai para um modal (ex.: histórico e "Tempo em cada etapa" abrem em modal; o relógio de tempo na etapa saiu do card; o telefone não aparece no card).
2. **Não poluir o Kanban.** Quando surgiram as etapas T1, T2 e Envio de WhatsApp, ficou claro que três colunas novas poluíam o Kanban. Viraram **uma etapa só ("Tentativa de contato")** com atividades dentro e um selo T1/T2/W no card. Prefira atividades e selos a novas colunas.
3. **Tudo é atividade.** Ligar e mandar mensagem só pelos botões da atividade ("Ligar", "Enviar mensagem"). Não existem botões avulsos no lead, para que todo contato fique registrado.
4. **O "Foco" mostra só o que fazer agora:** atrasadas e próximas. As concluídas vão para "Registros". "Leads sem próximo passo" fica sempre no topo das Atividades.
5. **Toda etapa aberta precisa de um próximo passo.** O sistema pede para agendar quando o lead fica sem atividade.
6. **Automação com regra clara e visível.** Quando o sistema cria algo sozinho, mostra "Criada automaticamente" e o motivo, e não deixa editar aquele próximo passo.
7. **Nunca agendar fora do horário de operação do colaborador.** Nenhuma atividade criada ou sugerida pelo sistema cai fora dos dias e horários configurados para o responsável.
8. **Linguagem do negócio.** É "potencial franqueado", nunca "cliente". "Registros" (não "Histórico") e "Movimentações no card" (não "Alterações").
9. **Sinais visuais discretos e consistentes:**
   - campo obrigatório só com asterisco vermelho, sem a palavra "Obrigatório";
   - campo automático com fundo apagado, borda tracejada e uma dica ao passar o mouse;
   - resultado negativo (não conectada, no-show) em vermelho discreto;
   - na barra de etapas, só a etapa atual em destaque;
   - ícone do tipo de atividade dentro de um quadrado, para não parecer botão.
10. **Cada perfil começa no próprio funil.** O funil é o primeiro item do menu e a tela inicial (o Líder e o Administrador começam no Painel).
11. **Gente visível.** A foto e o nome do responsável aparecem nas atividades, nos cards de reunião e nos comentários do closer.

---

## 3. Perfis de acesso

| Perfil | Menu (nesta ordem) | Vê | Age em |
|---|---|---|---|
| SDR | Funil de prospecção, Atividades, Metas e resultados | Só os leads dele | Leads dele no Funil de prospecção |
| Closer | Funil Closer, Atividades, Metas e resultados, COF | Só os leads em que é o closer | Leads dele no Funil Closer (e reuniões espelhadas) |
| Implantador | Onboarding, Atividades | Só os franqueados dele | Leads dele no Onboarding |
| Consultor estratégico | Ongoing, Atividades | Só os franqueados dele | Leads dele no Ongoing |
| Líder | Painel, Atividades, os 4 funis, Metas, Leads, Base de leads, COF, Cadências, Mensagens | Tudo | Tudo |
| Administrador | Tudo do Líder + Configurações | Tudo | Tudo |

- "Novo lead" e importação: só SDR (criar), Líder e Administrador (criar e importar).
- "Mensagens" (modelos de WhatsApp) e "Cadências": só Líder e Administrador.
- **Base de leads** e **COF** são telas reservadas para sistemas próprios que já existem e serão acoplados (hoje são só um espaço vazio).
- O Administrador cadastra usuários com **foto obrigatória**, nível de acesso e **horário de operação** (dias da semana e início/fim do expediente) para SDR, Closer, Implantador e Consultor.

> **Em produção, as permissões precisam ser aplicadas no servidor.** No protótipo elas existem só na interface.

---

## 4. Funis e passagens

```
Funil de prospecção (SDR) ──Compareceu──▶ Funil Closer ──Contrato assinado──▶ Onboarding ──Concluído──▶ Ongoing
```

| Funil | Responsável | Etapas |
|---|---|---|
| Funil de prospecção | SDR | Lead novo › Tentativa de contato › Retorno de contato › Reunião agendada › Reagendar › Ganho \| Perdido |
| Funil Closer | Closer | Reunião agendada › COF enviada (aguardando 10 dias) › Apto para CFE › Alinhamentos finais › Assinatura › Ganho \| Perda |
| Onboarding *(provisório)* | Implantador | Início do onboarding › Em implantação › Ganho \| Perda |
| Ongoing *(provisório)* | Consultor estratégico | Início do Ongoing › Em acompanhamento \| Perda (sem Ganho, é acompanhamento contínuo) |

**Passagens entre funis** (todas levam os dados, as anotações e o histórico completo):

- **SDR → Closer:**
  - Quando o SDR agenda a reunião, escolhe o closer. Um **card espelho** aparece em "Reunião agendada" no Funil Closer.
  - Depois do horário de início, **só o closer** registra o que aconteceu: Compareceu, No-show potencial franqueado ou No-show closer.
  - **Compareceu:** Ganho automático no funil do SDR. O lead segue com o closer.
  - **No-show (qualquer um):** o lead volta para "Reagendar" no funil do SDR e sai do Funil Closer. A observação do closer vira **anotação com a foto e o nome dele** e a reunião fica vermelha no histórico.
- **Closer → Onboarding:** no Ganho (exige nome completo, RG e CPF válido), o closer escolhe o **implantador**. O sistema cria "Boas-vindas ao franqueado: iniciar o onboarding" e avisa o implantador.
- **Onboarding → Ongoing:** no Ganho do Onboarding, o implantador escolhe o **consultor estratégico**. O sistema cria "Boas-vindas ao Ongoing: primeira conversa com o franqueado".
- Quem passou o lead adiante continua vendo-o na coluna Ganho do próprio funil, só para leitura.
- O Ganho do SDR é sempre automático (vem do "Compareceu"). Perdido nunca aparece em Lead novo.

---

## 5. Motor de regras (o coração do sistema)

As regras completas, com exemplos e casos de borda, estão no `regras.md`. Aqui está o resumo do que a lógica precisa fazer.

### 5.1 Horário de operação e datas
- Cada colaborador tem dias de operação e início e fim do expediente. O padrão é de segunda a sexta, das 09:00 às 18:00.
- **`fitOp(data, colaborador)`:** se a data cair fora do horário, move para o próximo início de expediente.
- **Regra manhã/tarde (`slotNext`):** tentativa feita de manhã (antes das 12h) gera a próxima para as 14h do mesmo dia, se o expediente for até depois das 14h. Tentativa feita à tarde gera a próxima para o início do próximo dia de operação.
- **Dias úteis** são os dias de operação **daquele colaborador**. Feriados ainda não estão tratados (ver seção 11).
- O agendamento manual fora do horário é bloqueado com a mensagem "Fora do horário de operação de X (…)". Vale para atividades, retornos e reuniões (no horário do closer).

### 5.2 Prospecção: Tentativa de contato
1. **Lead novo** não tem atividade. Só pode ir para **Tentativa de contato**, pelo botão "Iniciar contato" ou arrastando.
2. Ao entrar em Tentativa de contato, o sistema cria **"T1 - Primeira tentativa de ligação"** para 15 minutos depois, dentro do horário.
3. **T1 não conectada:** a T1 fecha como "Não conectada" e o sistema cria **"T2 - Segunda tentativa de ligação"** pela regra manhã/tarde, na mesma etapa.
4. **T2 não conectada:** a T2 fecha como "Não conectada" e o sistema consulta a **intensidade de WhatsApp**:
   - **Liberado** (esta T2 completa N tentativas de T2 do SDR): cria **"Enviar WhatsApp"** na mesma etapa, pela regra manhã/tarde, e zera o contador.
   - **Não liberado:** o lead vai **automaticamente para Perdido**, com o motivo "Não atende / sem retorno" e uma descrição automática.
5. **WhatsApp enviado:** começa o prazo de **2 dias úteis do SDR**, até o fim do expediente do 2º dia de operação após o envio, e o sistema cria "Aguardando resposta do WhatsApp". Sem resposta registrada até o prazo, o lead vai **sozinho para Perdido**: a movimentação aparece como feita por "BestPipe (automático)" e o SDR recebe um aviso.
6. **Ligação conectada** (em qualquer tentativa) segue os resultados: reunião agendada, pediu para ligar depois (Retorno de contato, com data e hora obrigatórias), sem interesse ou número errado.
7. O card mostra um selo da fase atual: **T1**, **T2** ou **W**.

### 5.3 Intensidade de WhatsApp
- Serve para proteger os números dos SDRs contra bloqueio por excesso de mensagens.
- Líder e Administrador configuram: liberar 1 envio a cada **5, 6 ou 7** tentativas de ligação **da T2**. O padrão é 5.
- O contador é **por SDR**, porque cada um tem o próprio número, e soma as T2 de todos os leads dele. Toda T2 concluída conta, com qualquer resultado.
- Nas etapas Lead novo e Tentativa de contato o WhatsApp fica bloqueado, exceto pela atividade "Enviar WhatsApp" liberada.
- O texto de cada mensagem enviada varia um pouco em relação ao modelo, também para evitar bloqueio.

### 5.4 Reuniões
- **Agendar exige:**
  - formulário de qualificação completo (o bloqueio é o formulário inteiro, não campo a campo);
  - e-mail do potencial franqueado;
  - data e hora futuras, no horário do closer, com o campo vazio por padrão;
  - closer;
  - **Tipo de reunião** (Online ou Presencial). Se for online, também o **link da sala** (https).
- **Atividades automáticas do SDR** a cada agendamento:
  - **Confirmação de reunião (dia anterior):** D-1 útil, com o status Aguardando confirmação ou Confirmada. O SDR precisa marcar "Confirmada".
  - **Envio de informações da reunião:** no dia da reunião, às 10h.
- A atividade da reunião mostra **"Ver qualificação"** (relatório com Editar e PDF) e **"Link da sala"** (abre em nova aba), à direita.
- Depois do início da reunião, o SDR não altera mais data e hora. Só o closer registra o resultado.

### 5.5 Funil Closer
- A COF tem prazo de **10 dias**. Antes disso o sistema avisa e pede confirmação para avançar.
- Campos obrigatórios por etapa (configuráveis pelo Administrador): ver a tabela no `regras.md`.

### 5.6 Campos obrigatórios por etapa
- São configuráveis em Configurações, por funil e etapa. Ao mover o lead, o sistema abre um modal só com o que falta.
- Padrões atuais:
  - **SDR:**
    - Reunião agendada: e-mail e data da reunião, além da qualificação completa.
    - Perdido: motivo da perda.
  - **Closer:**
    - COF enviada: valores, fit e payback.
    - Apto para CFE: data da COF e formulário de qualificação.
    - Assinatura: dúvidas que o potencial franqueado trouxe.
    - Ganho: nome completo, RG e CPF.
    - Perda: motivo e descrição.

### 5.7 Campos automáticos
- **Duração** da ligação ou da reunião: preenchida a partir do link da gravação e **ninguém pode editar**. No protótipo a duração é simulada (ver seção 9).
- **Relatório automático da ligação:** virá da API4COM.

---

## 6. Modelo de dados (referência do protótipo)

O protótipo guarda tudo em um único objeto. Em produção, vire tabelas. Os nomes abaixo são os do protótipo.

**Usuário** `{id, name, role: sdr|closer|implantador|consultor|lider|admin, active, photo, op:{days:[1..5], start:'09:00', end:'18:00'}}`

**Lead (oportunidade única)**
- `f`: os campos do formulário (ver seção 7).
- `pipe`: o funil ativo, `sdr|closer|onb|ong`.
- Etapa por funil: `sdrStage`, `closerStage`, `onbStage`, `ongStage`. Um lead pode ter etapa em vários funis, como no espelho de reunião e nos ganhos anteriores.
- Responsável por funil: `sdrId`, `closerId`, `implId`, `consId`.
- `hist[]`: `{p, s, at, by}`, o histórico de etapas. Dele saem o "Tempo em cada etapa" e os indicadores.
- `ev[]`: `{at, by, t, x}`, os eventos ("Movimentações no card"). Tipos: new, stage, act, handoff, note, wa, call, field, sched, lost, won, meet, noshow.
- `notes[]`: `{id, text, files[], by, at, meetId?}`, as anotações e comentários.
- `meets[]`: `{id, at, closerId, kind: online|presencial, link, status: pending|show|ns_cli|ns_closer|cancelled, confirmed, note, resolvedAt, resolvedBy}`.
- Cadência: `cad:{id, step}`.
- Prospecção:
  - `tPhase`: `t1|t2|wa`.
  - `waSentAt` e `waDue`: envio do WhatsApp e prazo de resposta.
- `createdAt`.

**Atividade**
- Campos principais: `{id, leadId, type: Ligação|WhatsApp|Ligação + WhatsApp|Videoconferência, title, due, ownerId}`.
- Situação: `done`, `doneAt`, `cancelled`, `cancelWhy`.
- Resultado: `result`, `resL` (rótulo do resultado no contexto, por exemplo "Conectada · pediu para ligar depois") e `note`.
- Marcadores:
  - `tAtt`: 1 para T1, 2 para T2;
  - `waSend` e `waWait`;
  - `meetId` e `meetRole` (`confirm|info`);
  - `conf`: aguardando ou confirmada;
  - `cadStep`;
  - `tpl`: modelo de mensagem;
  - `conn`: ligação conectada;
  - `noFit`: não ajustar ao horário.

**Outras estruturas**
- **Aviso:** `{id, to, kind: ok|warn, leadId, text, at, read}`.
- **Log de métricas (`mlog`):** eventos datados que alimentam Metas e resultados.
  - Tipos: `call` (ligação), `conv` (ligação conectada), `wa` (WhatsApp enviado), `meet` (reunião agendada ou reagendada), `out` (resultado da reunião), `cof` (COF enviada), `won` (contrato).
  - **Em produção, derive os indicadores de uma tabela de eventos imutável como esta.**
- **Modelo de mensagem** `{id, title, text}`, com as variáveis `{{primeiro_nome}}` e outras.
- **Cadência** `{id, name, pipe, def, steps:[{day, type, title, tpl}]}`.
- **Configuração:**
  - `origins` (canais de origem) e `lossReasons` (motivos de perda);
  - `req`: campos obrigatórios por `funil:etapa`;
  - `sla`: dias por funil para o alerta de lead parado;
  - `waEvery`: intensidade de 5, 6 ou 7;
  - metas e o que cada perfil vê.
- **Contador de intensidade:** `waCnt[sdrId]`.

---

## 7. Catálogo de campos do lead

Os tipos de campo são: texto, telefone (só dígitos, máscara na exibição), e-mail (validado), lista suspensa, sim/não, nota de 1 a 5, valor em R$, data, link, CPF (validado) e automático (somente leitura).

**Dados do potencial franqueado:**
- Responsáveis por onde o lead passou (SDR, Closer, Implantador, Consultor estratégico). O Líder e o Administrador podem trocar qualquer um, e as atividades pendentes vão junto.
- Nome, Telefone/WhatsApp, E-mail.
- Categoria do lead (Inbound/Outbound), obrigatória ao criar.
- Canal de origem: Indicação, Instagram, Facebook Ads, Google Ads, Site, Evento, Lista fria, Outro.
- Se a origem for **Indicação**:
  - quem indicou: nome, e-mail e WhatsApp;
  - pessoa indicada: nome, telefone, relação, contexto, por que tem perfil e se já comentou com ela.

**Qualificação SDR (sessão 1):**
- Já trabalhou com vendas?
- Trabalha com o que atualmente?
- Tem experiência com produtos financeiros?
- Já pensou em empreender?
- Principal desafio ou necessidade.
- Informações relevantes do SDR.
- Campos da ligação: relatório automático, link da gravação e tempo total (automático).

O preenchimento acontece num **modal**. Depois de preenchida, a qualificação vira **"Ver qualificação"**: um relatório de leitura com Editar e PDF, que o closer também vê.

**Agendamento (sessão 2):** reuniões (data e hora, closer, tipo, link, situação).

**Entrevista (sessão 3):**
- Valor negociado, condição de pagamento e valor de entrada (espelhados na sessão 5).
- Fit de 1 a 5: ambição, perfil comercial, nível de consciência e boa comunicação.
- Alinhamento de expectativa.
- Payback: até 12, 12 a 18, 18 a 24 ou acima de 24 meses.
- Link da reunião gravada e duração (automática).
- Observações.

**COF + Formulário (sessão 4):** data de envio da COF, fim do prazo de 10 dias (calculado), situação do formulário (não enviado, enviado ou respondido) e link.

**Alinhamentos finais (sessão 5):** dúvidas trazidas, link da gravação e duração (automática).

**Dados do contrato (sessão 6):** nome completo, RG e CPF.

**Dados da perda (sessão 7):** motivo e descrição. Motivos: Sem interesse no momento, Sem capital, Contato inválido, Não atende / sem retorno, Optou por outra franquia, Sem perfil, Momento pessoal, Outro.

> O SDR vê só os Dados do potencial franqueado, a sessão 1 e a sessão 2. O closer vê tudo. A lista completa, com as chaves, está no anexo A.

---

## 8. Resultados de atividade (o que move o lead)

| Funil | Resultado | Efeito |
|---|---|---|
| Prospecção | Não conectada | T1 → cria T2 · T2 → cria "Enviar WhatsApp" se liberado, senão Perdido · Retorno/Reagendar → nova tentativa (regra manhã/tarde) |
| Prospecção | Conectada · reunião agendada | Reunião agendada (com todas as exigências da seção 5.4) |
| Prospecção | Conectada · pediu para ligar depois | Retorno de contato, com data e hora obrigatórias |
| Prospecção | Conectada · sem interesse / número errado | Perdido (motivo automático) |
| Prospecção | Respondeu · … (na espera do WhatsApp) | Os mesmos efeitos dos "Conectada · …" |
| Prospecção | Não respondeu ao WhatsApp | Perdido na hora |
| Prospecção | Reagendar (antes da reunião) | Reagendar |
| Closer | Reunião realizada · COF enviada | COF enviada, com acompanhamento em 10 dias |
| Closer | Prazo da COF cumprido | Apto para CFE |
| Closer | Alinhamentos feitos / Contrato enviado / Contrato assinado | Alinhamentos / Assinatura / Ganho → Onboarding |
| Closer | Desistiu / sem fit | Perda |
| Onboarding | Implantação iniciada / Onboarding concluído / Desistiu | Em implantação / Ganho → Ongoing / Perda |
| Ongoing | Primeira conversa feita / Conversa feita / Encerrou a operação | Em acompanhamento (a cada 7 dias) / segue / Perda |

Toda ligação "Conectada" conta como **ligação conectada** em Metas. No histórico, os resultados negativos aparecem em vermelho.

---

## 9. Integrações pendentes

| Integração | Situação no protótipo | O que fazer |
|---|---|---|
| **API4COM** (ligação) | O botão "Ligar" simula a chamada e abre a conclusão da atividade | Discar pela API e gravar. Trazer a duração, a gravação e o relatório automático para os campos da sessão 1. Registrar a atividade e o `mlog` `call`. |
| **Duração de gravações** (ligação e reuniões do closer) | Simulada a partir do link | Ler a duração real da gravação (API4COM, Google Meet/Drive ou o provedor usado) e gravar em campo somente leitura |
| **WhatsApp** | Abre o WhatsApp Web **na mesma aba nomeada** com a mensagem já escrita (no celular, abre o app). O texto varia a cada envio. | Definir entre manter o WhatsApp Web e usar uma API oficial. Manter a intensidade por SDR e o registro do envio. |
| **Base de leads** | Tela vazia | Acoplar o sistema existente |
| **COF** | Tela vazia (Admin, Líder e Closer) | Acoplar o sistema existente |
| **Convite e link da reunião** | O SDR cola o link do convite que ele mesmo criou | Avaliar integração com a agenda (Google Calendar/Meet) |
| **PDF da qualificação** | Gerado pelo navegador | Gerar no servidor ou manter no cliente |
| **E-mail e avisos** | Sino dentro do sistema | Avaliar push e e-mail para atrasadas e retornos do closer |

---

## 10. Protótipo × produção: o que NÃO pode ir para o ar como está

1. **Dados no navegador:** o protótipo grava tudo em `localStorage` (`bestpipe:v1`). É preciso ter banco de dados no servidor, com backup.
2. **Sem login:** a troca de perfil é livre ("Entrar como"). É preciso ter autenticação (SSO ou e-mail e senha), sessão e **permissões aplicadas no servidor** em cada leitura e escrita.
3. **Automações dependentes de alguém com a tela aberta:** a perda automática do WhatsApp em 2 dias úteis e os avisos de atividade atrasada rodam num "tick" do navegador. Em produção precisam ser **tarefas agendadas no servidor**: prazo do WhatsApp, avisos de atrasadas, D-1 da confirmação e consolidação de métricas.
4. **Fuso horário:** o protótipo usa o relógio do navegador. Em produção, use **America/Sao_Paulo** como referência e grave as datas em UTC.
5. **Dados de exemplo e migrações:** as funções `seed()` e `conv19…conv29` existem para converter os dados de teste a cada mudança de regra. Não leve isso para produção, mas use a mesma ideia de migração versionada.
6. **Fotos geradas:** as fotos dos usuários de exemplo são desenhos gerados. Em produção, use upload real e obrigatório.
7. **Bibliotecas externas:** os ícones Lucide vêm de um CDN (unpkg). Empacote localmente.
8. **LGPD:** o sistema guarda CPF, RG, telefone e e-mail. É preciso ter base legal, controle de acesso, log de quem viu ou alterou, mascaramento onde couber, política de retenção e criptografia em repouso.
9. **Validações:** CPF, e-mail, telefone (só dígitos), datas futuras e horário de operação precisam ser validados **também no servidor**.
10. **Concorrência:** o card espelhado (SDR e closer editando o mesmo lead) exige controle de versão para não sobrescrever alterações.

---

## 11. Pendências e decisões em aberto (a definir pelo negócio)

- **Onboarding e Ongoing:** as etapas, os resultados e as atividades são **provisórios**. O detalhamento ainda vai ser enviado.
- **Ongoing sem Ganho:** entendemos que é acompanhamento contínuo. Confirmar.
- **Alertas de campos pendentes no Foco:** ficou prometido que as regras seriam enviadas.
- **Feriados:** devem contar como dia não útil para os prazos (2 dias úteis, D-1)? Precisa de um cadastro de feriados?
- **Campos obrigatórios do Onboarding e do Ongoing:** ainda não configurados.
- **Metas do implantador e do consultor:** ainda não existem.
- **SLA de lead parado no Onboarding e no Ongoing:** hoje é 7 dias.
- **Reativação de leads antigos:** a cadência está cadastrada como modelo, mas não roda automaticamente.

---

## 12. Linha do tempo: o que foi pedido e como foi ajustado

Lista em ordem para quem precisa entender **por que** cada regra é como é. Itens marcados com ⚠️ substituíram uma decisão anterior: **não implemente a versão antiga**.

**16/12: escopo e primeira versão**
1. O projeto BestPipe nasce como um CRM enxuto, com Pipedrive de referência, e usa o design Best Franquias.
2. A partir do escopo em PDF, o sistema inteiro foi montado em HTML para testes como usuário.
3. **Gravação da ligação:**
   - o link da gravação preenche o "Tempo total da ligação", que não é editável;
   - "Histórico" e "Tempo em cada etapa" passam a abrir em modal;
   - Anotações e Atividades ganham mais destaque;
   - o SDR responsável aparece nos dados;
   - "Hoje" vira "Atividades";
   - Mensagens fica só para Líder e Administrador.
4. Toda atividade tem um tipo: WhatsApp, Ligação, Ligação + WhatsApp ou Videoconferência. Os ícones seguem o tipo, e o telefone sai do card.
5. "Base de leads" (Líder e Administrador) e "COF" (Administrador, Líder e Closer) entram no menu como telas reservadas.
6. **Visibilidade e filtros:**
   - o SDR vê só os próprios leads e não tem a página Leads;
   - os filtros passam a se chamar "Atrasadas" e "Hoje";
   - sai o texto explicativo do Kanban.
7. O closer também tem a duração automática nas gravações das reuniões.

**17/12: tela do lead, atividades, reuniões, metas, WhatsApp**

8. A tela do lead fica no estilo do Pipedrive: coluna de dados à esquerda, mais fina, e atividades e registros centralizados e maiores.
9. O calendário vai para dentro de Atividades, com alternância entre Lista e Calendário.
10. Entra a vinheta de abertura, que toca só na primeira entrada.
11. O ícone do tipo de atividade fica dentro de um quadrado.
12. ⚠️ Os ícones de ação viram os botões **"Enviar mensagem"** e **"Ligar"**. O "Abrir no WhatsApp" vira **"Enviar"**, aproveitando a aba do WhatsApp Web que já está aberta, sem abrir novas abas.
13. ⚠️ Ganho só aparece a partir de Reunião agendada, e Perdido nunca aparece em Lead novo. Depois disso, o Ganho do SDR passou a ser só automático.
14. Correção: fechar o modal sem salvar não marca a atividade como concluída.
15. ⚠️ **Fluxo de reunião redesenhado:**
    - o SDR escolhe o closer e a reunião ganha um card espelho no Funil Closer;
    - depois do início, só o closer registra Compareceu, No-show potencial franqueado ou No-show closer;
    - Compareceu dá Ganho para o SDR;
    - qualquer no-show leva o lead para Reagendar.

    Isso substituiu botões de resultado da reunião definidos antes. Vale também para reagendamentos.
16. Agendar uma reunião cria para o SDR a **Confirmação (D-1 útil, com o status Confirmada)** e o **Envio de informações (no dia, às 10h)**.
17. **Ajustes da tela do lead:**
    - o histórico fica recolhido;
    - o SDR aparece com foto grande, sem moldura;
    - "Cliente" vira "Potencial franqueado" em todo o sistema;
    - ⚠️ saem os botões avulsos de ligar e mandar mensagem, porque tudo passa a ser atividade;
    - "Tempo em cada etapa" aparece só para Líder e Administrador;
    - o título do funil passa a ser "Funil de prospecção – Nome do SDR", e as lideranças têm filtro por SDR.
18. **Avisos (sino) e qualificação:**
    - os avisos cobrem atividades atrasadas e todo retorno do closer sobre a reunião (check verde para positivo, alerta para negativo);
    - ⚠️ a Qualificação SDR passa a ser preenchida num modal e vira o relatório "Ver qualificação", com Editar e PDF;
    - "Ver qualificação" aparece também na atividade de reunião;
    - o campo automático ganha cor diferente e uma dica ao passar o mouse;
    - o e-mail passa a ser obrigatório para agendar;
    - os campos de agendamento são todos obrigatórios e a data começa vazia;
    - campo obrigatório é marcado só com asterisco vermelho.
19. **Metas e resultados:**
    - tabela diária de KPIs do SDR;
    - meta principal: reuniões realizadas no mês;
    - configuração separada de metas do SDR e do closer;
    - o SDR e o closer só visualizam os próprios números.
20. ⚠️ **Intensidade de WhatsApp:** 1 envio a cada 5, 6 ou 7 tentativas, contado **por SDR**. Na primeira versão, valia para toda ligação não atendida e criava a etapa "Aguardando resposta de WhatsApp". **Depois passou a valer só na T2** (item 26).
21. ⚠️ "Ver qualificação" abre um **relatório**, não o formulário. Para alterar, usa-se o botão Editar.
22. As atividades mostram a foto e o nome do responsável. A bolinha de concluir continua visível, verde com check quando a atividade está concluída. O filtro mostra todas as concluídas.
23. **Registros e Foco:**
    - "Histórico" vira "Registros", sempre visível e aberto em "Tudo";
    - "Alterações" vira "Movimentações no card";
    - o Foco mostra só o que está pendente;
    - sai "Próximos 7 dias";
    - "Leads sem próximo passo" fica no topo das Atividades.
24. ⚠️ Lead novo deixa de ter atividade, e foi criada a etapa "Início do contato" (substituída no item 25). A coluna Lead novo é ordenada do mais antigo para o mais novo.
25. ⚠️ A qualificação deixa de bloquear campo a campo. O bloqueio passa a ser o formulário completo para ir a Reunião agendada.

**18/12: reestruturação do funil, Onboarding e Ongoing**

26. ⚠️ **Funil reestruturado:**
    - ligação **conectada × não conectada**;
    - cadência T1 → T2 pela regra manhã/tarde;
    - **horário de operação por colaborador**, sem nenhuma atividade fora dele;
    - intensidade de WhatsApp **só na T2**;
    - envio de WhatsApp com prazo de 2 dias úteis e perda automática;
    - saem "Sem resposta", "Respondido" e "Conectado";
    - entra "Retorno de contato".
27. Ajustes em várias telas:
    - botões com texto também em Atividades;
    - Tipo de reunião (Online ou Presencial) e Link da sala;
    - os campos da ligação passam para a Qualificação SDR;
    - resultados negativos em vermelho;
    - busca por telefone no filtro do funil;
    - sai o relógio do card;
    - entra o campo **Categoria do lead** (Inbound ou Outbound).
28. ⚠️ **T2 não conectada não gera mais "nova tentativa de T2":** abre o WhatsApp se a intensidade liberar e, se não liberar, o lead vai para **Perdido**.
29. ⚠️ **T1, T2 e Envio de WhatsApp deixam de ser etapas** e viram atividades dentro da etapa única **"Tentativa de contato"**, com o selo T1/T2/W no card.
30. Barra de etapas: só a etapa atual em destaque. O card de reunião mostra a foto e o nome do closer (ou do SDR, no Funil Closer).
31. "Link da sala" na atividade de reunião online. Os botões ficam à direita, centralizados. Em Atividades, data e hora ficam em uma coluna fixa e os botões ficam alinhados.
32. O closer não tem mais a página Leads.
33. **No-show:** fica em vermelho e a observação do closer vira **anotação com a foto e o nome dele**.
34. O funil é a **tela inicial e o primeiro item do menu** para SDR e closer.
35. Criados o funil **Onboarding** (perfil **Implantador**) depois do Ganho do closer, e o funil **Ongoing** (perfil **Consultor estratégico**) depois do Ganho do Onboarding. Os dois têm etapas provisórias.
36. Correção geral: nenhuma sugestão de próximo passo cai fora do horário de operação. Antes, um acompanhamento "em 2 dias" podia cair num domingo.

---

## 13. Critérios de aceite (cenários que precisam passar)

Estes cenários foram usados para testar o protótipo e servem de base para os testes do sistema real.

1. **Lead novo:**
   - não tem atividade;
   - "Iniciar contato" leva para Tentativa de contato e cria a T1 em 15 minutos;
   - Lead novo não vai para nenhuma outra etapa;
   - nenhum lead volta para Lead novo.
2. **T1 e T2:**
   - T1 "Não conectada" às 10:30 de uma sexta cria a T2 às 14:00 do mesmo dia;
   - T2 não conectada às 15:10 da sexta, com a intensidade completa, cria "Enviar WhatsApp" na segunda às 09:00 e zera o contador.
3. **Prazo do WhatsApp:**
   - envio na segunda às 09:20 tem prazo de resposta até quarta às 18:00;
   - às 18:01 o lead vai para Perdido sozinho, com o motivo "Não atende / sem retorno" e um aviso ao SDR.
4. **T2 não liberada:**
   - T2 não conectada com a intensidade incompleta vai para Perdido, com o motivo e a descrição automáticos;
   - a T2 fica registrada como "Não conectada" e não como cancelada;
   - o contador soma 1.
5. **Retorno de contato:**
   - "Conectada · pediu para ligar depois" exige data e hora;
   - sábado é recusado, com a mensagem de fora do horário;
   - segunda às 10:00 é aceito.
6. **Horário de operação:**
   - o Administrador muda o horário do SDR para seg a qui, das 10:00 às 16:00;
   - as sugestões passam a pular a sexta e respeitar o novo horário;
   - o agendamento manual às 20:00 é bloqueado.
7. **Reunião:**
   - sem qualificação completa, sem e-mail ou sem tipo de reunião, o agendamento é bloqueado;
   - online sem link https é bloqueado;
   - um agendamento válido cria o espelho no closer, a Confirmação D-1 e o Envio de informações às 10h.
8. **No-show:**
   - o closer registra o no-show com uma observação;
   - o lead volta para Reagendar;
   - a reunião aparece em vermelho no histórico;
   - a anotação fica no nome do closer;
   - o SDR recebe o aviso.
9. **Passagens:**
   - Ganho do closer exige nome completo, RG e CPF válido e a escolha do implantador; o lead vai para o Onboarding com a atividade de boas-vindas;
   - Ganho do Onboarding exige o consultor e leva o lead para o Ongoing;
   - cada perfil vê só os próprios leads.
10. **Permissões:**
    - o SDR não vê Leads, Mensagens nem Tempo em cada etapa;
    - o closer não vê Leads;
    - implantador e consultor não criam leads;
    - só o Administrador configura horários e usuários.

---

## Anexo A: chaves dos campos (protótipo)

`cliente`: own_sdr, own_closer, own_impl, own_cons, nome, telefone, email, categoria, origem, ind_nome, ind_email, ind_whats, indc_nome, indc_tel, indc_rel, indc_ctx, indc_perfil, indc_comentou
`qualificacao`: q_vendas, q_atual, q_fin, q_empreender, q_desafio, s2_info, s2_rel (auto), s2_grav (link), s2_dur (auto)
`agendamento`: s2_meets (reuniões), s2_data
`entrevista`: v_neg, v_cond, v_ent (espelhados), fit_amb, fit_perfil, fit_consc, fit_com (1–5), s3_expect, s3_payback, s3_link, s3_dur (auto), s3_obs
`cof`: cof_data, cof_fim (calculado), form_status, form_link
`alinhamentos`: v_neg, v_cond, v_ent (espelhados), s5_duvidas, s5_link, s5_dur (auto)
`contrato`: ct_nome, ct_rg, ct_cpf
`perda`: perda_motivo, perda_desc

## Anexo B: arquivos entregues

- `BestPipe-prompt-de-construcao.md`: este documento.
- `regras.md`: as regras completas, fonte da verdade.
- `BestPipe-prototipo.zip`: protótipo funcional (index.html, regras.md, assets, fonts, intro). Para abrir, descompacte e sirva a pasta num servidor local (por exemplo, `npx serve` ou `python3 -m http.server`) e abra no navegador. Abrir o arquivo com duplo clique também funciona, mas a vinheta e as fontes podem não carregar.

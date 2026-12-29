# BestPipe: regras do sistema

Documento vivo. Registra as regras, obrigações, cadências e condições definidas para o BestPipe.
Atualizado a cada ajuste. Última atualização: 18/12/2026.

---

## 1. Perfis de acesso

| Perfil | O que vê no menu |
|---|---|
| **SDR** | Funil de prospecção, Atividades, Metas e resultados |
| **Closer** | Funil Closer, Atividades, Metas e resultados, COF |
| **Implantador** | Onboarding, Atividades |
| **Consultor estratégico** | Ongoing, Atividades |
| **Líder** | Painel, Atividades, Funil de prospecção, Funil Closer, Onboarding, Ongoing, Leads, Base de leads, COF, Cadências, Mensagens |
| **Administrador** | Tudo do Líder + Configurações |

- **Tela inicial** (definido em 18/12/2026): o **SDR** entra direto no **Funil de prospecção** e o **closer** no **Funil Closer**, o **implantador** no **Onboarding** e o **consultor estratégico** no **Ongoing**; o funil é o primeiro item do menu lateral. Líder e Administrador continuam entrando no Painel.
- **SDR** vê somente os leads vinculados a ele. A página "Leads" não aparece para o SDR.
- **Closer** vê somente os leads em que ele é o closer responsável. A página "Leads" também não aparece para o closer (definido em 18/12/2026): ele acompanha os leads pelo Funil Closer, onde as colunas Ganho e Perda mostram todos os seus leads.
- **Implantador** vê somente os franqueados em que ele é o implantador responsável; **consultor estratégico**, somente os dele no Ongoing (perfis criados em 18/12/2026).
- **Líder e Administrador** veem todos os leads e podem agir em qualquer um.
- "Mensagens" (modelos de WhatsApp) aparece só para Líder e Administrador.
- "Base de leads" (Líder e Admin) e "COF" (Admin, Líder e Closer) são telas reservadas para sistemas próprios que serão integrados depois.
- Importação de leads em massa: só Líder e Administrador.

## 2. Usuários

- Ao cadastrar um usuário, a **foto é obrigatória**, junto com nome e nível de acesso.
- A foto aparece no lugar das iniciais em todo o sistema: SDR responsável, closer, troca de perfil, menu lateral, cards e lista de usuários.
- O Administrador pode trocar a foto de qualquer usuário em Configurações › Usuários (clicando na foto).

## 2.1 Horário de operação de cada colaborador (definido em 18/12/2026)

- **Regra muito importante:** nenhuma atividade é agendada fora do dia e do horário de operação do colaborador responsável por ela.
- **Onde configurar:** Configurações › Usuários, coluna **Horário de operação** (só o Administrador). Vale para **SDRs e closers**. Ao clicar, o admin escolhe os **dias ativos** (domingo a sábado) e o **início e o fim do expediente**.
- **Padrão** para quem ainda não foi configurado: segunda a sexta, 09:00–18:00.
- **Atividades criadas pelo sistema** (T1, T2, Enviar WhatsApp, próximas tentativas, atividade do closer ao receber o lead etc.) sempre caem dentro do horário: se o horário calculado ficar fora, a atividade vai para o próximo momento de operação (o início do expediente do próximo dia ativo).
- **Agendamentos manuais** (aba Atividade do lead, "Agendar atividade", editar atividade, próximo passo ao concluir uma atividade, Retorno de contato) fora do horário são **bloqueados** com o aviso "Fora do horário de operação de [nome] ([dias · horário]). Escolha um dia e horário dentro desse período."
- **Reuniões:** a data e a hora da reunião precisam estar dentro do horário de operação do **closer** escolhido.

## 3. Funil de prospecção

Etapas (redefinidas em 18/12/2026): **Lead novo › Tentativa de contato › Retorno de contato › Reunião agendada › Reagendar › Ganho | Perdido**

Para não poluir o Kanban, a T1, a T2 e o WhatsApp **não são etapas**: são **atividades criadas dentro da etapa "Tentativa de contato"**. As etapas que existiram por um tempo (**T1 - Primeira tentativa de ligação**, **T2 - Segunda tentativa de ligação** e **Envio de WhatsApp**) foram unidas em **Tentativa de contato**; os leads que estavam nelas foram movidos para ela, mantendo a atividade em que estavam. Antes disso, **Início do contato** e **Sem resposta** viraram tentativas, **Aguardando resposta de WhatsApp** virou o envio de WhatsApp e **Respondido** e **Conectado** viraram Retorno de contato.

### Ligação conectada × não conectada
- Toda tentativa de ligação é classificada como **Conectada** (conseguimos falar com a pessoa) ou **Não conectada** (não conseguimos falar com ninguém).
- **Regra manhã/tarde** (vale para criar a T2 e o "Enviar WhatsApp"): tentativa feita **de manhã** (antes das 12h) → a próxima atividade fica para **a tarde do mesmo dia (14h)**; tentativa feita **à tarde** → a próxima fica para **a manhã do próximo dia de operação** do SDR (no início do expediente). Sempre dentro do horário de operação (seção 2.1).

### Tentativa de contato (T1 → T2 → WhatsApp)
- Ao mover de Lead novo para **Tentativa de contato**, o sistema cria a atividade **"T1 - Primeira tentativa de ligação"** (para dali a 15 minutos, ajustada ao horário de operação).
- **T1 Não conectada** → a T1 é encerrada como "Não conectada" e o sistema cria a **"T2 - Segunda tentativa de ligação"** na mesma etapa, pela regra manhã/tarde. Esse próximo passo aparece como "Criada automaticamente" e não pode ser alterado na hora de concluir.
- **T2 Não conectada** → a T2 é encerrada como "Não conectada" e vale a **intensidade de mensagens** (seção 8.1):
  - **WhatsApp liberado** (essa T2 completa as tentativas configuradas do SDR: 5, 6 ou 7) → o sistema cria a atividade **"Enviar WhatsApp"** na mesma etapa, pela regra manhã/tarde.
  - **WhatsApp não liberado** → o lead vai **automaticamente para Perdido**, com o motivo "Não atende / sem retorno" e a descrição "T2 - Segunda tentativa de ligação não conectada e WhatsApp não liberado pela intensidade de mensagens". Não existe mais "T2 - Nova tentativa de ligação".
  - Na hora de concluir, o resultado "Não conectada" já mostra o que vai acontecer (quantas tentativas da T2 faltam e "Move para Perdido", ou "WhatsApp liberado").
- **Ligação conectada** em T1 ou T2 segue os resultados normais (reunião agendada, retorno de contato, sem interesse, número errado).
- O card do Kanban mostra em que ponto o lead está com um selo: **T1**, **T2** ou **W** (WhatsApp, em verde). Na cadência (Foco) aparece "Cadência 1/2" ou "2/2" enquanto o lead está na T1 ou na T2.
- Só entram em Tentativa de contato leads que saem de Lead novo; nenhum lead volta para ela.
- Se o SDR tirar o lead de Tentativa de contato (por exemplo, para Retorno de contato ou Reunião agendada), a atividade em que ele está continua aberta, com o botão Ligar, até ele marcar o check (2.0.0-alfa.135; antes era encerrada sozinha). Só o envio de WhatsApp que não saiu e os próximos passos da cadência são encerrados. Em Perdido, todas são encerradas.

### WhatsApp dentro da Tentativa de contato
- A atividade **"Enviar WhatsApp"** só existe quando uma T2 não conectada libera o envio pela intensidade de mensagens. O lead mostra o aviso "A T2 não conectou: envie o WhatsApp".
- O botão **Enviar WhatsApp** (no aviso do lead, na atividade ou no círculo da atividade) abre a mensagem padrão. Ao enviar, o envio é registrado e começam a contar **2 dias úteis de trabalho do SDR** daquele lead: o prazo vai até o **fim do expediente do 2º dia de operação depois do envio** (exemplo: enviado na sexta, com operação de segunda a sexta, o prazo é terça no fim do expediente).
- Depois do envio, o lead mostra o prazo ("Prazo de resposta: data e hora") e o card do Kanban mostra "Resposta até …". O WhatsApp fica bloqueado para novo envio.
- O SDR registra a resposta pela atividade **"Aguardando resposta do WhatsApp"**: Respondeu · reunião agendada; Respondeu · pediu para conversar depois (vai para Retorno de contato, com data e hora obrigatórias); Respondeu · sem interesse; Respondeu · número errado / não é a pessoa; ou Não respondeu (encerra agora, Perdido).
- **Se o SDR não registrar resposta nem tirar o lead da etapa até o fim do prazo, o lead vai automaticamente para Perdido**, com o motivo "Não atende / sem retorno" e a descrição "Sem resposta ao WhatsApp em 2 dias úteis". A movimentação aparece como feita por "BestPipe (automático)" e o SDR recebe um aviso no sino.

### Retorno de contato
- Para as pessoas que atendem (ou respondem) e **pedem para ligar de novo depois**.
- O resultado "Conectada · pediu para ligar depois" leva o lead para Retorno de contato e cria a ligação **"Retorno de contato"**, com **data e hora obrigatórias** (futuras e dentro do horário de operação).
- Uma ligação de retorno Não conectada mantém o lead em Retorno de contato e cria "Nova tentativa de retorno de contato" pela regra manhã/tarde.

### Demais regras do funil
- **Ganho** no Funil de prospecção é **automático**: só acontece quando o closer marca que o potencial franqueado **compareceu** à reunião. O SDR não move o card para Ganho manualmente.
- **Lead novo** é a primeira etapa de todo novo contato e **não tem atividades**: ao criar ou importar um lead, nenhuma atividade é criada. O card mostra "Aguardando iniciar o contato" e o lead **não** entra em "Leads sem próximo passo". Em Lead novo não existe a aba "Atividade" no lead; o Foco mostra o aviso "Lead novo" com o botão **"Iniciar contato"**.
- Na coluna **Lead novo** do Kanban, os leads ficam sempre em **ordem de entrada: o inserido há mais tempo em cima**, o mais recente embaixo.
- De **Lead novo** o lead **só pode ir para "Tentativa de contato"** (botão "Iniciar contato", etapas no topo do lead ou arrastando no Kanban). Qualquer outro destino é bloqueado. Nenhum lead volta para Lead novo.
- **Perdido nunca aparece para leads em "Lead novo".** Primeiro é preciso fazer o contato. Isso vale para o botão, para arrastar o card e para os resultados de atividade ("Sem interesse" e "Número inválido" não aparecem em Lead novo).
- **Categoria do lead** (definido em 18/12/2026): campo **Inbound** ou **Outbound** (lista suspensa) em Dados do potencial franqueado, logo depois do e-mail. É obrigatório ao criar um lead manualmente. Nos leads que já existiam, foi preenchido automaticamente: Outbound para origem "Lista fria" e Inbound para as demais (pode ser corrigido no card).
- Ao marcar Perdido é obrigatório informar o **motivo da perda** (lista suspensa).
- No card do Funil de prospecção, quando o lead já está com o closer, aparecem somente **Dados do potencial franqueado**, **1. Qualificação SDR** e **2. Agendamento de reunião**.

### Campos obrigatórios por etapa (SDR)

| Para entrar em | Campos obrigatórios |
|---|---|
| Reunião agendada | **Formulário de qualificação completo** (as 5 perguntas obrigatórias) + **e-mail do potencial franqueado (válido)** + **data e hora da reunião** e closer |
| Perdido | Motivo da perda |

- **Sem bloqueio campo a campo da qualificação** (definido em 17/12/2026): as perguntas da Qualificação SDR não são exigidas uma a uma ao passar pelas etapas (nenhuma etapa antes de Reunião agendada pede respostas). A única trava é: **o SDR não pode mandar para Reunião agendada sem ter preenchido o formulário de qualificação inteiro**.
- Ao tentar mover para Reunião agendada (pelas etapas, arrastando, pelo botão Agendar reunião ou ao concluir uma atividade com "Reunião agendada com o closer") com o formulário incompleto, o sistema abre o formulário com o aviso "Para mover para Reunião agendada, o formulário de qualificação precisa estar completo. Faltam X de 5 respostas." Ao salvar completo, segue para o agendamento; se cancelar ou deixar respostas em branco, o lead não muda de etapa.
- Em Configurações › Campos obrigatórios, as perguntas da qualificação não aparecem mais para as etapas do Funil de prospecção.

### Qualificação SDR (sessão 1)
- A sessão não mostra mais os campos abertos no card. Ela tem o botão **"Preencher qualificação"**, que abre um modal com as perguntas: já trabalhou com vendas, trabalha com o quê, experiência no mercado financeiro, já pensou em empreender, principal desafio e **Informações relevantes do SDR** (campo livre, opcional).
- Depois de salvar, o botão vira **"Ver qualificação"**, que abre um **relatório de leitura** (não o formulário): dados do potencial franqueado, quantas perguntas foram respondidas, SDR, closer, data da reunião, última atualização e cada pergunta numerada com a resposta (Sim/Não em destaque; "Não respondido" quando vazia).
- **PDF da qualificação:** cabeçalho com o degradê roxo da marca e o logo Best Franquias branco; cartão do potencial franqueado (nome, telefone, e-mail, origem, reunião e closer) com o selo "X de 5 respostas"; bloco **Preenchido por** com a **foto, o nome e o perfil de quem preencheu** e a **data e hora do preenchimento**; data e hora em que o PDF foi gerado; as perguntas numeradas com as respostas (Sim/Não em selo); e no rodapé de cada página o **logo Best Franquias**, "Documento interno · gerado pelo BestPipe" e o número da página.
- No relatório ficam os botões **Baixar PDF**, **Fechar** e **Editar**. **Editar** aparece só para quem pode editar (SDR do lead, Líder e Admin) e abre o formulário de edição; ao salvar, o sistema volta para o relatório já atualizado.
- Toda atividade de reunião (Videoconferência) mostra ao lado do título o botão **"Ver qualificação"**, para o closer ler o que o SDR registrou. Para o closer abre o mesmo relatório, **sem o botão Editar**, com o botão de baixar PDF.
- O campo "Informações relevantes do SDR" saiu da sessão 2 e passou a fazer parte da qualificação.
- Os campos da ligação, **Relatório automático da ligação**, **Gravação da ligação** e **Tempo total da ligação**, ficam na sessão **1. Qualificação SDR**, abaixo do botão de qualificação (definido em 18/12/2026). Eles não contam como perguntas do formulário e não entram no relatório nem no PDF da qualificação. A sessão 2 (Agendamento de reunião) ficou só com as reuniões.
- Cada preenchimento ou alteração fica no histórico do lead (quem e quando).

## 3.1 Nomes e tela do lead
- No sistema, quem é prospectado é sempre chamado de **potencial franqueado** (nunca "cliente"), nos dois funis.
- O funil do SDR se chama **Funil de prospecção**. O SDR vê **"Funil de prospecção – (nome dele)"**, para saber que é o funil dele. Líder e Admin veem só **"Funil de prospecção"** e podem filtrar por SDR.
- Em **Dados do potencial franqueado**, o SDR responsável aparece com **foto grande e nome**, sem caixa em volta. O campo de nome se chama **"Nome do potencial franqueado"**.
- A antiga área "Histórico" do lead agora se chama **Registros** e fica **sempre aberta** (não recolhe). Ela sempre abre no filtro **Tudo** e tem os filtros **Tudo**, **Atividades**, **Anotações** e **Movimentações no card** (antes "Alterações": mudanças de etapa, campos preenchidos, envio ao closer etc.). Atividades concluídas ficam registradas aqui.
- **Tempo em cada etapa** é informação estratégica: aparece só para **Líder e Admin**.
- Não há botões soltos de "Enviar mensagem" ou "Ligar" no topo do lead: **toda ligação e toda mensagem é feita a partir de uma atividade**, para ficar registrada.

## 4. Reuniões e No-show (regra principal)

O No-show é a maior dor da operação. Por isso **cada agendamento fica registrado separadamente** e nenhuma data é sobrescrita.

### 4.1 Agendamento
1. Quando o SDR agenda uma reunião, ele informa a **data e hora**, escolhe **para qual closer** está agendando (lista suspensa) e o **Tipo de reunião**: **Online** ou **Presencial** (lista suspensa). Tudo é obrigatório; a data precisa ser futura e dentro do horário de operação do closer.
   - Se for **Online**, aparece o campo obrigatório **"Link da sala de reunião"**, onde o SDR cola o link que ele criou no convite (começando com https://).
   - Na sessão 2 do card, cada reunião mostra o tipo (Online com o link clicável, ou Presencial). A atividade do closer de reunião presencial se chama "Reunião presencial com …".
2. No mesmo momento, o card passa a existir **espelhado** em dois lugares:
   - Funil de prospecção › **Reunião agendada**
   - Funil Closer (do closer escolhido) › **Reunião agendada**
3. É o mesmo card: o que um altera, o outro vê. A reunião entra na agenda do closer como uma atividade de Videoconferência.

### 4.1.1 Atividades automáticas do SDR (a cada agendamento e reagendamento)
Assim que a reunião é agendada, o sistema cria **duas atividades de WhatsApp para o SDR responsável pelo lead**:

| Atividade | Quando vence | Como é concluída |
|---|---|---|
| **Confirmação de reunião (dia anterior)** | **D-1 da reunião, sempre em dia útil**, às 10h. Reunião na segunda, sábado ou domingo → a confirmação fica na sexta anterior. | Enviar a mensagem não basta: o SDR precisa **classificar** a confirmação. **Aguardando confirmação** → a atividade continua aberta (e fica atrasada se o potencial franqueado não responder). **Confirmada** → a atividade é concluída e a reunião passa a mostrar "Presença confirmada". |
| **Envio de informações da reunião (dia da reunião)** | **Às 10h do dia da reunião.** | Normal, pelo círculo, com o resultado "Informações da reunião enviadas". |

- Mensagens sugeridas: a confirmação usa **"Confirmação de reunião"**; o envio de informações usa **"Informações da reunião"** (data, hora, closer e espaço para o link de acesso).
- Até ser classificada como Confirmada, a reunião e a atividade mostram o selo **"Aguardando confirmação"**. Depois, a reunião mostra **"Presença confirmada"** e o card do kanban mostra "Confirmada".
- **Se a data mudar** antes da reunião: as duas atividades acompanham a nova data. Se o potencial franqueado já tinha confirmado, a confirmação volta para **Aguardando confirmação** e uma nova atividade de confirmação é criada (a confirmação anterior era para outro horário).
- **Se a reunião for cancelada, reagendada ou registrada pelo closer** (Compareceu ou No-show), as atividades pendentes de confirmação e de informações daquela reunião são encerradas. O reagendamento cria um par novo.
- Casos de borda: se o agendamento for feito depois do horário da confirmação (ex.: reunião para amanhã agendada às 15h de hoje), a atividade vence em 15 minutos. Se a reunião for às 10h ou antes, o envio de informações vence 1 hora antes da reunião.
- Se o potencial franqueado pedir outra data durante a confirmação, o SDR usa **Reagendar reunião** no card; se desistir, move para Perdido.

### 4.2 Antes da reunião começar
- **SDR e closer** podem alterar a data, a hora e o closer da reunião. Cada alteração fica registrada no histórico (de → para).
- Se o potencial franqueado pedir para remarcar antes do horário, o SDR pode mover o card para **Reagendar**. A reunião pendente é cancelada e o card sai do Funil Closer.

### 4.3 Depois do horário de início
- **Ninguém altera mais a data e a hora** daquela reunião.
- O SDR não consegue mais mover o card a partir de Reunião agendada.
- **Só o closer da reunião** registra o que aconteceu. O sistema mostra um aviso em destaque no card do closer ("Registrar"). Concluir a atividade da reunião também abre o mesmo registro.
- O closer não consegue avançar o card no Funil Closer antes de registrar o resultado da reunião.

### 4.4 As 3 opções do closer
| Opção | O que acontece |
|---|---|
| **Compareceu** (Show) | O lead vai para **Ganho no Funil de prospecção** e **segue no Funil Closer** (Reunião agendada), onde o closer continua o trabalho. As atividades pendentes do SDR são encerradas. |
| **Não compareceu** (No-show potencial franqueado) | Abre um campo de texto para o closer escrever o que precisar. Ao salvar, o card vai para **Reagendar** no Funil de prospecção e **sai do Funil Closer**. O SDR recebe a atividade "Reagendar reunião". |
| **Não compareci** (No-show closer) | Igual ao No-show potencial franqueado, mas registrado como falta do closer. |

### 4.5 Reagendamento
- No card em Reagendar, o SDR usa **"Reagendar reunião"**: escolhe nova data, hora e closer.
- Surge um novo campo **"Data e hora da reunião reagendada"**. As reuniões anteriores continuam visíveis, com o resultado de cada uma (No-show potencial franqueado, No-show closer, Compareceu ou Cancelada) e a observação do closer.
- O card volta automaticamente para **Reunião agendada** (espelhado de novo no Funil Closer) e segue exatamente a mesma lógica: alterável até o início e, depois, só o closer registra o resultado.

## 5. Funil Closer

Etapas: **Reunião agendada › COF enviada › Apto para CFE › Alinhamentos finais › Assinatura › Ganho | Perda**

- A COF tem prazo de **10 dias**. Antes disso o sistema avisa e pede confirmação para avançar.

### Campos obrigatórios por etapa (Closer)

| Para entrar em | Campos obrigatórios |
|---|---|
| COF enviada | Valor negociado · Condição de pagamento · Valor de entrada · Notas de fit (Ambição, Perfil comercial, Nível de consciência, Boa comunicação) · Expectativa de retorno (payback) |
| Apto para CFE | Data de envio da COF · Formulário de qualificação |
| Assinatura | Dúvidas que o potencial franqueado trouxe |
| Ganho | Nome completo · RG · CPF válido |
| Perda | Motivo da perda · Descrição da perda |

- **Ganho no Funil Closer** (contrato assinado): além dos campos obrigatórios, o closer escolhe o **implantador** que vai receber o franqueado. O lead vai para o **Onboarding** com todos os dados, anotações e histórico. O closer continua vendo o lead na coluna Ganho do seu funil (somente leitura).

## 5.1 Onboarding (criado em 18/12/2026, detalhes a definir)

Responsável: **Implantador** (novo perfil de acesso).

Etapas provisórias: **Início do onboarding › Em implantação › Ganho | Perda**

- O lead entra em **Início do onboarding** quando o closer marca Ganho. O sistema cria para o implantador a atividade **"Boas-vindas ao franqueado: iniciar o onboarding"** e manda um aviso no sino.
- Resultados das atividades: Atividade feita (segue na etapa, com novo acompanhamento em 2 dias) · Implantação iniciada (vai para Em implantação) · Onboarding concluído (Ganho) · Franqueado desistiu (Perda).
- **Ganho no Onboarding**: o implantador escolhe o **consultor estratégico** que vai receber o franqueado, e o lead vai para o **Ongoing**.
- As atividades seguem o horário de operação do implantador (seção 2.1).

## 5.2 Ongoing (criado em 18/12/2026, detalhes a definir)

Responsável: **Consultor estratégico** (novo perfil de acesso).

Etapas provisórias: **Início do Ongoing › Em acompanhamento | Perda**. O Ongoing não tem Ganho: é o acompanhamento contínuo do franqueado.

- O lead entra em **Início do Ongoing** quando o implantador marca Ganho no Onboarding. O sistema cria para o consultor a atividade **"Boas-vindas ao Ongoing: primeira conversa com o franqueado"**.
- Resultados das atividades: Primeira conversa feita (vai para Em acompanhamento, com acompanhamento a cada 7 dias) · Conversa feita (segue no acompanhamento) · Franqueado encerrou a operação (Perda).

### Regras comuns aos funis
- Os dados do lead mostram todos os responsáveis por onde ele passou: SDR, Closer, Implantador e Consultor estratégico. Líder e Administrador podem trocar qualquer um deles, e as atividades pendentes vão junto.
- Líder e Administrador alternam, no topo do lead, entre os funis por onde o lead passou.
- Sugestões de próximo passo (em qualquer funil) sempre caem dentro do horário de operação do responsável.

## 6. Atividades

- Toda atividade tem um tipo **obrigatório**: **WhatsApp**, **Ligação**, **Ligação + WhatsApp** ou **Videoconferência**.
- Os botões seguem o tipo: WhatsApp mostra só "Enviar mensagem"; Ligação mostra só "Ligar"; Ligação + WhatsApp mostra os dois; Videoconferência não mostra nenhum. Na tela **Atividades** os botões aparecem com texto ("Ligar" e "Enviar mensagem"), iguais aos do Foco, e não só com ícones.
- Em **Registros**, uma tentativa sem sucesso (Não conectada, Sem resposta / não atendeu ou sem resposta ao WhatsApp) aparece com o ícone e a classificação em **vermelho discreto**, para mostrar que não foi bem-sucedida. As demais ficam em verde.
- Nos cards do kanban aparecem os ícones do tipo (não o texto) e não aparece o telefone. O card **não mostra mais o relógio de tempo na etapa** (definido em 18/12/2026); esse tempo fica em "Tempo em cada etapa" para Líder e Admin.
- Na tela **Atividades** (lista), a **data e hora** de cada atividade ficam numa **coluna fixa**, alinhadas uma embaixo da outra, e os botões (Ligar, Enviar mensagem) também começam todos no mesmo ponto (definido em 18/12/2026).
- Na atividade da **reunião** (Foco e Atividades), os botões **Ver qualificação** e **Link da sala** ficam à direita, centralizados na altura da atividade. **Link da sala** só aparece em reunião **online** e abre em nova aba o link registrado no agendamento (definido em 18/12/2026).
- Quando o closer registra **No-show** (potencial franqueado não compareceu, ou No-show closer), a atividade da reunião fica **vermelha** no histórico, com o resultado escrito. A **observação** que o closer escreve é salva como **anotação (comentário) do closer**, com a foto e o nome dele, e aparece no filtro "Anotações" do lead. O SDR também recebe a observação no aviso do sino (definido em 18/12/2026).
- Nos cards de **Reunião agendada**, além da foto aparece o **nome** de quem participa: no Funil de prospecção, "Closer: nome do closer"; no Funil Closer, "SDR: nome do SDR" (definido em 18/12/2026).
- Na barra de etapas no topo do lead, **só a etapa atual tem destaque** (roxo). Todas as outras, anteriores ou seguintes, ficam com a mesma cor neutra (definido em 18/12/2026).
- No **Foco** do lead, cada atividade mostra abaixo da data a **foto e o nome do responsável** por ela (com "(você)" quando é o próprio usuário). Assim o SDR e o closer sabem de quem é cada atividade do card espelhado.
- A atividade **Confirmação de reunião (dia anterior)** não tem lista de resultados: o círculo abre a classificação **Aguardando confirmação / Confirmada** (ver 4.1.1).
- Para concluir uma atividade, clica-se no **círculo à esquerda** dela (não há botão "Concluir" separado). O círculo abre o registro do resultado; fechar sem salvar não conclui nada.
- O círculo aparece em **todas** as atividades do Foco. Quem não é o responsável vê o círculo **tracejado**, sem poder clicar (ao passar o mouse: "Só [nome] pode concluir esta atividade").
- O **Foco** mostra só o que falta fazer: atividades **atrasadas** e as **próximas** a fazer (em breve, também alertas de campos pendentes no card). Atividades **concluídas não aparecem no Foco**: ficam apenas em **Registros** (definido em 17/12/2026, substituindo a regra anterior de manter as concluídas no Foco).
- Ao agendar uma atividade, **tipo, "O que fazer" e "Quando" são obrigatórios**. O campo "Quando" vem **vazio**: o usuário sempre escolhe a data e a hora (exceto ao editar uma atividade que já existe).
- Os botões de uma atividade (concluir, enviar mensagem, ligar, editar) aparecem só para **o dono da atividade** e para Líder e Admin. O closer vê as atividades do SDR no card espelhado, mas não as executa.
- Um lead não pode ficar sem próximo passo: ao concluir uma atividade ou mudar de etapa sem atividade pendente, o sistema pede para agendar a próxima.
- **Tela Atividades (lista)**, nesta ordem: **Leads sem próximo passo** (sempre no topo, quando houver), **Reuniões de hoje**, **Atrasadas** e **Hoje**. Não existe a seção "Próximos 7 dias" (as atividades futuras ficam na visão de calendário e no Foco de cada lead).
- A tela "Atividades" tem visão em **Lista** ou **Calendário**.
- Filtros do funil: **Todos**, **Atrasadas** e **Hoje**, e a busca **"Filtrar por nome ou telefone"**, que aceita parte do nome ou do número, com ou sem DDD, parênteses, espaço ou traço.

### Resultados de atividade (SDR)
| Resultado | Onde aparece | Efeito |
|---|---|---|
| Não conectada (não conseguimos falar com ninguém) | Ligações da T1, da T2, de Retorno de contato e de Reagendar | T1 → cria a T2 (mesma etapa) · T2 → cria "Enviar WhatsApp" (mesma etapa) se a intensidade liberar; se não liberar, **Perdido** (motivo Não atende / sem retorno) · Retorno/Reagendar → continua e cria nova tentativa. Sempre pela regra manhã/tarde, como "Criada automaticamente" |
| Conectada · reunião agendada com o closer | Ligações (e resposta do WhatsApp: "Respondeu · …") | Exige qualificação completa, data, hora, closer, tipo de reunião (e link, se online) e e-mail · Reunião agendada · cria Confirmação (D-1 útil) e Envio de informações (dia, 10h) |
| Conectada · pediu para ligar depois | Ligações (e "Respondeu · pediu para conversar depois") | Retorno de contato · ligação "Retorno de contato" com data e hora obrigatórias |
| Conectada · sem interesse | Ligações (e "Respondeu · sem interesse") | Perdido (motivo Sem interesse no momento) |
| Conectada · número errado / não é a pessoa | Ligações (e "Respondeu · …") | Perdido (motivo Contato inválido) |
| Não respondeu ao WhatsApp | Só "Aguardando resposta do WhatsApp" | Perdido na hora (motivo Não atende / sem retorno) |
| Informações da reunião enviadas | Só na atividade "Envio de informações da reunião" | Continua em Reunião agendada |
| Potencial franqueado pediu para reagendar (antes da reunião) | Reunião agendada | Reagendar · ligação em 1 h |

- Toda ligação classificada como **Conectada** conta no indicador **"Ligações conectadas"** em Metas e resultados.

## 7. Cadências

**Cadência de tentativas de ligação** (padrão do Funil de prospecção, automática, definida em 18/12/2026):
| Passo | Tipo | Atividade | Quando |
|---|---|---|---|
| 1 | Ligação | T1 - Primeira tentativa de ligação | Ao mover de Lead novo para Tentativa de contato (15 minutos depois, no horário de operação) |
| 2 | Ligação | T2 - Segunda tentativa de ligação | Quando a T1 não conecta: T1 de manhã → tarde do mesmo dia; T1 à tarde → manhã do próximo dia de operação |
| – | WhatsApp | Enviar WhatsApp | Quando a T2 não conectada completa as tentativas da intensidade (5, 6 ou 7), pela regra manhã/tarde |
| – | – | Perdido automático | Quando a T2 não conectada não libera o WhatsApp |
| – | – | Perdido automático | 2 dias úteis do SDR após o envio, sem resposta |

- Todas as atividades da cadência ficam dentro da etapa **Tentativa de contato**.
- A cadência começa sempre na T1; o lead não escolhe mais cadência ao ser criado.
- **Reativação de leads antigos** continua cadastrada como modelo (dia 0, 2 e 5, ligações), mas não é aplicada automaticamente.

## 8. WhatsApp e ligações

- Ligar e enviar mensagem só pelos botões da **atividade** (Foco ou Atividades). Não existem botões avulsos no lead.
- "Enviar mensagem" abre a escolha do modelo de mensagem (com variação automática do texto) e o botão **"Enviar"**.
- No computador, "Enviar" abre a conversa direto no WhatsApp Web, já com a mensagem escrita, **sempre na mesma aba**. No celular, abre o app.
- Mensagens padrão: Apresentação (primeiro contato), Follow-up sem resposta, Confirmação de reunião, Informações da reunião, Encerramento da cadência, Reativação de lead antigo.
- Ligações: integração prevista com a **API4COM** (ligar, gravar e gerar relatório automático).
- **Tempo total da ligação / da reunião**: ao colar o link da gravação (ligação do SDR, reunião de apresentação e reunião de alinhamentos finais do closer), o sistema lê a duração e preenche um campo **que ninguém pode editar**. O campo tem cor diferente (fundo apagado, borda tracejada) e, ao passar o mouse, mostra: "Campo de preenchimento automático com base na ligação gravada" (ou "reunião gravada", no closer).

## 8.1 WhatsApp na prospecção e intensidade de mensagens (alterado em 18/12/2026)

Objetivo: proteger os números de WhatsApp dos SDRs contra bloqueio por excesso de mensagens.

- Nas etapas **Lead novo** e **Tentativa de contato** o contato é **só por ligação**: o WhatsApp fica bloqueado ("WhatsApp bloqueado nesta etapa").
- **A intensidade de mensagens vale só na T2** (confirmado em 18/12/2026): a T1 não conta e não libera WhatsApp.
- **Onde configurar:** menu **Mensagens** (Líder e Admin): "Liberar 1 envio de WhatsApp a cada **5, 6 ou 7** tentativas de ligação da **T2** do SDR". Padrão: 5.
- **O que conta:** cada ligação concluída em uma atividade da T2, com qualquer resultado. A contagem é **por SDR** (cada SDR tem o próprio número), somando as T2 de todos os seus leads.
- **Quando libera:** quando a ligação da T2 que completa as N tentativas é **Não conectada**, o sistema libera 1 envio: cria a atividade "Enviar WhatsApp" dentro de Tentativa de contato (regra manhã/tarde) e a contagem volta a zero. Se essa ligação for conectada, a liberação fica para a próxima T2 não conectada.
- **Se não liberar:** a T2 não conectada leva o lead **para Perdido** (motivo "Não atende / sem retorno"). A ligação conta para a intensidade do SDR do mesmo jeito. (Definido em 18/12/2026.)
- **Acompanhamento:** na tela **Atividades**, o SDR vê "Intensidade do WhatsApp (T2): X de N tentativas de ligação da T2" e os leads com WhatsApp liberado para enviar. Em Mensagens, Líder e Admin veem a contagem de cada SDR.
- Depois do envio, vale o prazo de 2 dias úteis da seção 3 (WhatsApp dentro da Tentativa de contato). É 1 envio por liberação; o WhatsApp fica bloqueado até a resposta ou até o lead sair de Tentativa de contato.
- Em Retorno de contato, Reunião agendada, Reagendar e no Funil Closer, o WhatsApp é livre (confirmação e informações da reunião, por exemplo).

## 9. Campos e preenchimento

- Telefone: **só números**, no máximo **11 dígitos** (DDD + número), com máscara automática. Ao colar um número com +55, o código do país é removido.
- Dados do potencial franqueado mostram o **SDR responsável** (e o closer, quando houver). Líder e Admin podem trocar o responsável.
- **Campos obrigatórios** são marcados só com um **asterisco vermelho (*)**, sem a palavra "obrigatório".
- E-mail do potencial franqueado: obrigatório (e precisa ser um e-mail válido) para ir para **Reunião agendada**. Se estiver vazio, o próprio modal de agendamento pede o e-mail.
- Origem "Indicação" abre os campos de quem indicou e da pessoa indicada.

## 9.1 Avisos (sino)
O sino no topo avisa o usuário de tudo o que precisa de atenção. O número no sino soma atrasadas, reuniões de hoje e retornos do closer não lidos.
- **Atividade atrasada**: assim que uma atividade passa do horário, aparece um aviso na tela ("Atividade atrasada: …") e ela entra na lista **Atrasadas** do sino.
- **Retorno do closer sobre a reunião** (sempre, para o SDR do lead):
  - Reunião realizada (Compareceu) → aviso com **ícone de check verde**.
  - Reunião não realizada (No-show potencial franqueado ou No-show closer) → aviso com **ícone de atenção**, com a observação do closer.
- Retornos ainda não lidos ficam destacados; ao abrir o sino eles são marcados como lidos.
- Ao entrar no sistema, o resumo de boas-vindas também conta os retornos do closer não lidos.
- **Reuniões de hoje** e atividades **Ainda hoje** também aparecem no sino.

## 9.2 Metas e resultados
Menu **Metas e resultados**: SDR, Closer, Líder e Admin.
- **Líder e Admin** veem os números da equipe e de cada pessoa (SDRs ou closers), escolhem o mês e **configuram as metas**.
- **Closer**: igual ao SDR, só **visualização** dos **próprios** números (metas e indicadores do closer), apenas dos indicadores liberados em "O que o closer vê".
- **SDR**: só **visualização**, só dos **próprios** números, e só dos indicadores que o Líder/Admin liberou em "O que o SDR vê". A meta principal sempre aparece. O SDR não configura nada.

**Meta principal do SDR:** quantidade de **reuniões realizadas no mês**. Os demais números são os KPIs que levam até ela.

**Tabela de indicadores por dia (SDR)** — cada linha é um dia, cada coluna um indicador:
| Indicador | Como é contado |
|---|---|
| Ligações realizadas | Cada clique em **Ligar** no dia, mesmo que seja o mesmo contato (desde a 2.0.0-alfa.225, igual ao Painel) |
| Ligações conectadas | Ligações classificadas como **Conectada** (conseguimos falar com a pessoa) |
| Contatos únicos com tentativa de ligação | Potenciais franqueados diferentes que receberam ligação no dia |
| Contatos únicos com conversa | Potenciais franqueados diferentes com conversa no dia |
| Reuniões agendadas | Reuniões criadas no dia para algum closer, somando as reagendadas (desde a 2.0.0-alfa.224) |
| Reuniões reagendadas | Novas reuniões criadas no dia para quem já tinha tido reunião (depois de no-show ou cancelamento) |
| Reuniões realizadas | Reuniões **marcadas para aquele dia** que o closer registrou como **Compareceu** |
| Comparecimento (Show) | Realizadas ÷ reuniões que estavam marcadas para aquele dia (canceladas não contam) |

- A linha **Total do mês** soma os dias; o comparecimento do mês é o total de realizadas ÷ total de reuniões do mês.
- Quando há meta **por dia** para o indicador, o número fica **verde** quando bate a meta e **vermelho** quando ficou abaixo (o dia de hoje só fica verde ao bater).
- Cartões de meta: **mensal** mostra realizado / meta, o **esperado até hoje** (proporcional aos dias úteis) e a **projeção do mês**; **diária** mostra o número de hoje / meta e em quantos dias úteis a meta foi batida.
- Na visão da equipe, as metas de quantidade são **somadas** (meta por pessoa × número de pessoas). Percentuais não somam.

**Indicadores do closer:** reuniões marcadas para o dia, reuniões realizadas, comparecimento (Show), COFs enviadas e contratos assinados.

**Configurar metas (Líder e Admin):** duas listas separadas, **Metas do SDR** e **Metas do closer**. Cada meta tem **indicador**, **período** (por dia ou por mês) e **quantidade** (em % para comparecimento). Uma delas é marcada como **meta principal**. Pode adicionar e remover metas. As metas valem para cada pessoa da função.

Metas padrão (ajustáveis): SDR — reuniões realizadas 20/mês (principal), ligações 60/dia, ligações com conversa 12/dia, reuniões agendadas 2/dia, comparecimento 70% no mês. Closer — contratos assinados 4/mês (principal), reuniões realizadas 20/mês, COFs enviadas 10/mês.

## 10. Entrada no sistema

- A vinheta de abertura toca **só na primeira entrada** de cada sessão do navegador. Trocar de perfil ou recarregar a página não repete.

---

## 11. Regras complementares de reuniões (confirmadas em 17/12/2026)

1. **Líder e Administrador** também podem registrar o resultado da reunião, além do closer da reunião.
2. A observação do closer no No-show é **opcional**.
3. Se o SDR mover o card de Reunião agendada para Reagendar ou Perdido **antes** do horário, a reunião é cancelada e o card sai do Funil Closer.
4. Depois do **Compareceu**, o card no Funil de prospecção fica em Ganho mesmo que o closer depois perca a negociação.
5. Não existe a opção "A reunião não foi agendada": todo card em Reunião agendada tem uma reunião com data e closer.

# Versões

Histórico do que muda em cada versão. A tela **Nova versão → Versões** lê este arquivo.

- **1.x** é o sistema atual (Prospecção ativa), usado por todos. A 1.0.0 é a foto dele antes do revamp.
- **2.x** é a nova versão (revamp). Desde a 2.0.0-alfa.3 todos entram, e o perfil de acesso de cada pessoa decide o que ela vê. "alfa" = em construção.

Cada versão ganha uma marca no Git (tag `v1.0.0`, `v2.0.0-alfa.1`…), para dar para voltar exatamente a ela. Quem cria é o
workflow de deploy, no primeiro deploy que traz o número novo (suba o número em `app/version.py` e escreva a entrada aqui).
A linha `Commit:` só existe nas versões de antes dessa automação, para a marca ir no commit certo.

## [2.0.0-alfa.273] — 01/01/2027 · Sem a tela Alertas

- A tela **Alertas** saiu de Configurações e das sessões liberadas em Usuários. O endereço antigo leva à tela inicial.
- Quem tinha só essa tela (por exemplo, um Acelerador sem outras telas marcadas) vê o aviso de que ainda não tem nenhuma tela liberada.

## [2.0.0-alfa.272] — 01/01/2027 · Editar direto na cadência

- Em **Cadências**, o lápis ao lado da mensagem abre o texto dela para editar ali mesmo, com o aviso de quais atividades a usam.
- **T1** e **T2** também têm lápis: dá para mudar o tipo, o nome e a mensagem. Prazo e responsável das atividades do sistema continuam fixos.
- Clicar no nome de uma atividade cadastrada abre a edição.

## [2.0.0-alfa.271] — 01/01/2027 · Notificações

- O sino abre na hora: a lista já vem com a tela. Antes, abrir o sino recalculava os alertas da prospecção.
- **Configurações → Notificações** (antes, Avisos do sino) mostra as notificações que existem e a explicação de cada uma, só para consulta. As novas são criadas no código.
- Saíram do sino todas as que existiam: reunião confirmada, apto para CFE e os alertas da prospecção. A confirmação pelo link e a passagem automática para Apto para CFE continuam funcionando, e os alertas continuam na tela Alertas.

## [2.0.0-alfa.270] — 01/01/2027 · Dias úteis ou corridos na cadência

- Em cada atividade da cadência, ao lado do **D +**, escolha se o prazo conta **dias úteis** ou **dias corridos**. A lista mostra a escolha.
- Dia útil é o dia de operação do responsável que não é feriado (lista "Dias úteis e feriados" das Metas). O que cair em feriado vai para o próximo dia útil.
- As atividades já cadastradas continuam em dias corridos.

## [2.0.0-alfa.269] — 01/01/2027 · Tipo e mensagem na lista da cadência

- Cada atividade da lista de **Cadências** mostra o tipo (Ligação, WhatsApp…), também as que o sistema já cria, que viraram itens da lista.
- As de WhatsApp mostram a mensagem vinculada, das cadastradas em **Mensagens**, e dá para trocar ali mesmo.
- Mensagem vinculada a uma atividade da cadência não pode ser excluída antes de a atividade receber outra.

## [2.0.0-alfa.268] — 31/12/2026 · Cadência por atividade

- **Cadências** passa a ser o cadastro das atividades que o sistema cria sozinho, por pipeline (SDR, Closer e Onboarding) e por etapa do Kanban.
- Cada atividade tem tipo, mensagem, responsável (quem fez a ação, SDR, closer, implantador ou um usuário), prazo **D + número** e horário (certo, o mesmo da criação, minutos depois, início do expediente ou turno contrário).
- É criada quando o lead entra em uma etapa ou quando outra atividade da cadência é encerrada. Se o lead sai da etapa, a sequência para.
- Situação **Em teste** (só quando um administrador ou líder age), **Ativa** ou **Pausada**.
- Mensagem da cadência sem resposta em 2 dias úteis: a atividade é encerrada e a próxima é criada, sem levar o lead para Perdido.
- As automações e cadências que já existiam continuam iguais.

## [2.0.0-alfa.267] — 30/12/2026 · Indicador obrigatório no KPI

- **Novo KPI** só é salvo com o indicador do time ou de pelo menos um colaborador, como na Nova meta. Os KPIs já criados sem número continuam como estão.

## [2.0.0-alfa.266] — 30/12/2026 · Novo KPI com indicador

- **Novo KPI** igual à Nova meta: período, indicador do time e indicador de cada colaborador, com **Dividir igualmente** ou **Repetir para todos**.
- O indicador segue opcional no KPI: sem ele, o número é só acompanhado todo mês.

## [2.0.0-alfa.265] — 30/12/2026 · Período da nova meta

- **Nova meta**: a lista **Até** só mostra do mês escolhido em **De** em diante. Se De passar do mês que estava em Até, Até vai junto.

## [2.0.0-alfa.264] — 30/12/2026 · Reunião antecipada

- Reunião remarcada para uma data e hora **anterior** à que estava marcada fica como **Reunião antecipada**, e não como no-show.
- Ela sai do no-show, do comparecimento e das reuniões do dia no Painel e em Metas e KPI's: só a nova data conta.
- As que já tinham sido remarcadas para antes foram corrigidas (migração 39).

## [2.0.0-alfa.263] — 30/12/2026 · Quem pediu para remarcar em lista suspensa

- Em **Remarcar reunião** e **Cancelar reunião**, quem pediu vira uma lista suspensa, que começa em **Selecione**.

## [2.0.0-alfa.262] — 30/12/2026 · Atendida é só a ligação classificada como Conectada

- **Painel** e **Metas e KPI's**: Atendidas conta só as ligações que o SDR classificou como **Conectada**. Antes, contava qualquer
  resultado diferente de Não conectada, como **Atividade feita** e a atividade encerrada sozinha por falta de resposta no WhatsApp.
- O status da API4COM continua fora dessa conta.

## [2.0.0-alfa.261] — 30/12/2026 · As mesmas classificações em toda ligação da prospecção

- Toda ligação até a reunião acontecer tem as classificações da primeira tentativa, com os mesmos nomes e na mesma ordem, também na
  atividade criada à mão e com a reunião já marcada. Saíram **Reunião mantida** e **Pediu para reagendar** das ligações. As ligações
  do closer depois da reunião e as do onboarding continuam com as opções das etapas delas.
- Com reunião marcada, a classificação só registra a ligação e a reunião continua; **não desejou seguir** leva para Reagendar, como antes.
- Ligação criada à mão não mostra a **Qualificação SDR** nem o **Agendamento da reunião**. A data e o closer só são pedidos ao escolher
  **Reunião agendada com o closer**, quando ainda não há reunião.
- Nas demais, a qualificação some quando já está preenchida, e o agendamento, quando há uma videoconferência em aberto.
- Nova atividade: **Quando** e **O que fazer** ficam lado a lado.

## [2.0.0-alfa.260] — 30/12/2026 · Resultado da ligação só depois que ela termina; detalhes da atividade concluída

- **Salvar resultado** só libera quando a ligação termina e fica registrada, com a duração e se foi atendida. Durante a chamada dá para
  preencher tudo, e o botão avisa que está esperando. A gravação entra sozinha alguns minutos depois, como antes.
- Se o aviso de fim da API4COM não chega, o sistema confere na lista de chamadas dela, uma vez por minuto.
- Ordem da janela: chamada, **Qualificação SDR**, **Agendamento da reunião** e, por último, a **Classificação da ligação**.
- Ao recarregar a página no meio da ligação, a chamada volta a aparecer na janela.
- **Atividade concluída abre**: um clique no quadro, em Atividades concluídas ou nos Registros, mostra o resultado, quem fez e quando,
  a ligação com a gravação, a mensagem, a reunião agendada, a observação, o próximo passo e as respostas da Qualificação SDR.
- As respostas, a etapa e o próximo passo passam a ficar copiados na atividade (coluna nova `saved_json`). Nas atividades de antes,
  a qualificação mostrada é a atual do lead, com esse aviso.

## [2.0.0-alfa.259] — 30/12/2026 · WhatsApp liberado nas atividades agendadas à mão

- Em **Tentativa de contato**, a atividade de WhatsApp ou Ligação + WhatsApp agendada à mão tem o **Enviar mensagem liberado**, sem
  esperar a T2. Nas atividades criadas pelo sistema e no ícone ao lado do telefone, a regra continua a mesma.

## [2.0.0-alfa.258] — 30/12/2026 · Atividade agendada à mão: Texto livre no WhatsApp e ligação sem botões a mais

- Ao agendar à mão uma atividade de WhatsApp ou Ligação + WhatsApp, o campo agora se chama **Template da mensagem**, e a primeira opção é
  **Texto livre**: o botão Enviar mensagem só abre a conversa, sem nada escrito. Os templates seguem na mesma lista.
- Na ficha, o campo vinha com "Padrão da atividade", que o sistema recusava ao salvar. Essa opção saiu.
- A atividade de **Ligação** ou **Ligação + WhatsApp** agendada à mão não mostra mais Iniciar qualificação nem Agendar reunião. Os dois
  continuam nas seções da esquerda da ficha.

## [2.0.0-alfa.257] — 30/12/2026 · Ligação sem classificação: a janela reabre ao recarregar

- Quem recarrega a página sem classificar a ligação volta para a **mesma janela**, que reabre sozinha com o que já estava preenchido na
  classificação, na qualificação e no agendamento.
- Se a ligação já foi classificada em outra aba, ou não saiu, a janela não reabre.

## [2.0.0-alfa.256] — 30/12/2026 · Ligação: classificação, qualificação e agendamento numa janela só

- A janela da ligação traz, abaixo da classificação, a **Qualificação SDR** já aberta e, em seguida, o **Agendamento da reunião**. Saiu
  o botão que levava para outra janela, e **Salvar resultado** grava tudo junto.
- A qualificação é **obrigatória** em "Reunião agendada com o closer" e em "Atendeu, ouviu a proposta e não desejou seguir". O
  agendamento, só em "Reunião agendada com o closer".
- "Atendeu, ouviu a proposta e não desejou seguir" passou a ser a **segunda opção** de Conectada.
- Ligação feita pela **API4COM** precisa ser classificada: a janela não fecha antes de salvar o resultado. Se a ligação não sai, ela
  fecha sozinha.
- É **uma ligação por atividade**: depois de ligar, o botão Ligar sai e fica só Registrar resultado. Para ligar de novo, é preciso uma
  atividade nova.

## [2.0.0-alfa.255] — 30/12/2026 · Líder e admin abrem o card em Lead novo

- **Líder e admin** abrem o card em Lead novo. No topo da ficha ficam o **SDR responsável**, com **Trocar SDR**, e o **Iniciar contato**,
  que faz o mesmo que o play. Também dá para corrigir os dados, anotar e, sendo admin, excluir.
- Ligar, criar atividade e qualificar seguem só depois de iniciar o contato. Para o **SDR**, o card continua abrindo só depois do play.

## [2.0.0-alfa.254] — 30/12/2026 · Painel: Hora a hora com uma barra por SDR; filtros lado a lado

- Em cada hora aparece uma barra para **cada SDR**, com a cor dele e a quantidade de tentativas em cima. Ao passar o mouse, também as
  atendidas de cada um e o total do time. Os gráficos pequenos de baixo saíram.
- Com um SDR só (escolhido no filtro), o gráfico continua com tentativas e atendidas.
- Os filtros de **período** e de **SDR** ficam lado a lado, à esquerda, no mesmo visual, e a lista dos dois abre para baixo.

## [2.0.0-alfa.253] — 30/12/2026 · Painel: a tabela Por SDR com todos os números

- **Por SDR** mostra tudo de uma vez, nesta ordem: tentativas, contatos únicos, contatos novos e atendidas (com o % das tentativas),
  mensagens enviadas, novas agendadas, reagendadas, total agendadas, reuniões para o dia, realizadas e % de no show. As colunas da
  análise aberta em cima ficam destacadas.
- **Novas agendadas** é o novo nome de "Agendadas" (a primeira reunião do lead) e **Contatos únicos**, o de "Contatos diferentes".
- O % de **contatos novos** nas ligações passa a ser das tentativas, como o de atendidas. Antes, era dos contatos.

## [2.0.0-alfa.252] — 30/12/2026 · Card sem a bolinha de atrasada

- Sai a bolinha vermelha dos cards dos pipelines. A atividade atrasada continua em vermelho, com a palavra **Atrasada**.

## [2.0.0-alfa.251] — 30/12/2026 · Cards dos pipelines com mais espaço

- Mais espaço entre o nome, o SDR, o closer, as etiquetas e a data nos cards dos pipelines SDR, Closer e Onboarding.
- A bolinha de atividade **atrasada** volta para o canto do ícone; ela aparecia em cima da linha que separa a data.

## [2.0.0-alfa.250] — 30/12/2026 · Excluir o lead volta para o pipeline em que você estava; presença sempre visível

- **Excluir** pela ficha volta para o pipeline em que ela estava aberta (SDR, Closer ou Onboarding). Antes, ia para o da etapa do lead: com
  reunião agendada, sempre o do Closer.
- Com fichas abertas em **várias abas** do navegador, cada uma continua no pipeline dela depois de uma ação.
- **Presença na reunião:** chegou o horário sem confirmação, a ficha do lead e Atividades mostram **Não confirmada**, como o card do pipeline.
  Antes, o selo sumia e não dava para saber.

## [2.0.0-alfa.249] — 30/12/2026 · Registrar a reunião também pelo Pipeline SDR

- Passou o horário da reunião sem resultado: o closer dela, os líderes e os admins veem a **bolinha** na atividade, o aviso com **Registrar** e
  o botão **Status da reunião** também na ficha aberta pelo **Pipeline SDR** e em Atividades do SDR. Antes, só pelo Pipeline Closer. O SDR
  que não é o closer da reunião continua sem registrar.

## [2.0.0-alfa.248] — 30/12/2026 · Foco: responsável embaixo da data

- Na ficha do lead, em **Foco**, o responsável pela atividade fica embaixo da data em todas as atividades, como já era na reunião.

## [2.0.0-alfa.247] — 30/12/2026 · WhatsApp respondido: a bolinha encerra direto

- Na atividade de **WhatsApp** em **Respondido**, clicar na bolinha encerra a atividade na hora, sem a janela do resultado, na ficha do lead e
  em Atividades. Se o lead ficar sem próximo passo, o sistema avisa. Ligação + WhatsApp e Enviar COF continuam pedindo o resultado.

## [2.0.0-alfa.246] — 30/12/2026 · Cancelar reunião: quem pediu; Respondido sem Enviar mensagem

- A janela **Cancelar reunião** também pergunta quem pediu: o **potencial franqueado** ou o **closer** (obrigatório). O no-show fica dessa
  pessoa na ficha do lead, nos registros, na atividade de reagendar do SDR e no Painel.
- Atividade com a mensagem em **Respondido** não mostra mais o botão Enviar mensagem. Voltando para Aguardando resposta, aparece o Reenviar.

## [2.0.0-alfa.245] — 30/12/2026 · Remarcar reunião: quem pediu; copiar o link de confirmação

- A janela **Remarcar reunião** pergunta quem pediu para remarcar: o **potencial franqueado** ou o **closer** (obrigatório). A reunião que
  estava marcada fica como no-show de quem pediu, na ficha do lead, nos registros e no Painel. Antes, era sempre do potencial franqueado.
- **Copiar link de confirmação** na seção Reunião da ficha do lead, embaixo de Aguardando confirmação. Some quando a presença é confirmada
  ou o horário passa.

## [2.0.0-alfa.244] — 30/12/2026 · Calendário: horários passados bloqueados desde a abertura

- O calendário de data e hora abre com **hoje** já marcado. Os horários que passaram ficam bloqueados desde a primeira abertura, e a lista
  já mostra o próximo horário livre. Antes, isso só acontecia depois de clicar num dia. Vale para atividades e reuniões.

## [2.0.0-alfa.243] — 30/12/2026 · Reunião com o botão da sala ou o local; mensagens só dos SDRs

- Ficha do lead, seção **Reunião**, entre a data e o closer: na online, o botão **Abrir link da sala**; na presencial, o **local** cadastrado
  (andar e sala, ou nome e endereço).
- **Mensagens enviadas** volta a contar só as de quem tem a função SDR, como as ligações. Desfaz essa parte da 2.0.0-alfa.242; o bloqueio de
  atividade em data passada continua.

## [2.0.0-alfa.242] — 30/12/2026 · Mensagens de quem não é SDR contam no Painel; atividade só para a frente

- **Mensagens enviadas** contava só os cliques de quem tem a função SDR. Agora entram também as de líder e admin, no nome de quem enviou,
  inclusive as que já tinham sido registradas. As mensagens do closer para os leads dele continuam fora.
- **Atividade não se agenda para trás:** o calendário bloqueia os dias e horários que já passaram, e o sistema recusa se a data ficar para trás.
  Vale ao criar, ao reagendar e no próximo passo. A atrasada pode ter o texto ou o responsável corrigido sem trocar a data.

## [2.0.0-alfa.241] — 30/12/2026 · Anotações com a foto de quem anotou

- Na ficha do lead, cada anotação mostra a foto da pessoa antes do nome, em **Anotações** e nos **Registros**.

## [2.0.0-alfa.240] — 30/12/2026 · Ficha do lead: ações nas seções da esquerda e regra do Reagendar

- Em **Qualificação SDR** e **Reunião**, no lugar de "Aguardando", aparecem os botões **Iniciar qualificação** e **Agendar reunião**. Eles
  continuam no Foco.
- **Iniciar qualificação** passa a ter o fundo transparente, igual aos outros botões.
- **Reagendar** só recebe lead que já teve reunião agendada. De Tentativa de contato, Retorno de contato ou Perdido, sem reunião nenhuma, a
  etapa fica bloqueada na ficha e no quadro, com o motivo.

## [2.0.0-alfa.239] — 30/12/2026 · Painel: períodos recolhidos

- No Painel do Comercial, aparece só o período em uso. A **setinha** ao lado abre os outros para o lado, na mesma linha, e recolhe de novo.

## [2.0.0-alfa.238] — 30/12/2026 · Metas e KPI's: aba Metas diárias

- As metas do dia da Dashboard TV (ligações e reuniões agendadas) saíram da tela da TV e foram para a nova aba **Metas diárias**, em
  Metas e KPI's. Os valores salvos continuam.

## [2.0.0-alfa.237] — 30/12/2026 · Dashboard TV: página Reuniões agendadas

- Página 2 da TV, **Reuniões agendadas hoje**: o velocímetro do time no mesmo ritmo das 9h às 18h, e quantas cada SDR agendou. Conta as
  agendadas e as reagendadas, como no Painel do Comercial.
- Com duas páginas, a TV passa a trocar sozinha a cada 20 segundos.
- As metas do dia das duas páginas ficam juntas, embaixo do quadro.

## [2.0.0-alfa.236] — 30/12/2026 · Dashboard TV: páginas em carrossel, começando por Ligações

- A **Dashboard TV** passa a ter páginas que trocam sozinhas a cada 20 segundos, com **Tela cheia** e números novos a cada minuto. Com uma
  página só, ela fica fixa.
- Página 1, **Ligações**: velocímetro com as ligações do time hoje, a marca de onde deveriam estar a esta hora e a meta do dia.
  - O ritmo divide a meta por igual pelas 8 horas de trabalho (9h às 18h, sem contar das 12h às 13h).
  - A meta do dia se muda na própria tela, embaixo do quadro. Ligação é contada como no Painel do Comercial.

## [2.0.0-alfa.235] — 29/12/2026 · Lead: atividade em Foco mais compacta e responsável obrigatório

- Os botões da atividade ficam embaixo do texto, à esquerda, sem o vazio que sobrava no cartão; com espaço, seguem ao lado do texto.
- A data e o responsável passam para a mesma linha.
- **Responsável** é obrigatório ao criar uma atividade. Já vem preenchido com quem cuida do lead; sem ninguém, é preciso escolher (antes,
  o sistema marcava a primeira pessoa da lista).

## [2.0.0-alfa.234] — 29/12/2026 · Metas e KPI's: Acompanhar sem Criar meta

- Saiu o link **Criar meta** da aba Acompanhar (das áreas sem meta no mês). Metas se criam em Definir metas.

## [2.0.0-alfa.233] — 29/12/2026 · Metas e KPI's: abas embaixo do título

- As abas Acompanhar, Definir metas e Simulador de produtividade ficam embaixo do título, à esquerda.
- **Novo KPI** e **Nova meta** aparecem só em Definir metas. Em Acompanhar, saiu também o link Definir metas de cada área.

## [2.0.0-alfa.232] — 29/12/2026 · Painel: No show só por reunião

- O **No show** passa a ser só por reunião; a conta por lead saiu do cartão, das tabelas e do gráfico.
- O cartão mostra **Reuniões pendentes** (as de hoje cujo horário ainda não chegou), **realizadas** e **não realizadas**.
- A **Dashboard TV** volta a ficar vazia, até o conteúdo dela ser decidido.

## [2.0.0-alfa.231] — 29/12/2026 · Painel: Reuniões para hoje

- No cartão **Reuniões realizadas**, entra **Reuniões para hoje** (as marcadas para o dia, sem as canceladas) no lugar de Reuniões que
  passaram e Comparecimento, que continuam nas tabelas dessa análise.

## [2.0.0-alfa.230] — 29/12/2026 · Liderança: Dashboard TV

- Nova tela **Dashboard TV** no menu da Liderança, embaixo de Metas e KPI's: a produção do Comercial hoje, para deixar na TV do escritório.
  - Ligações, mensagens enviadas, reuniões agendadas e realizadas de hoje, com o total do mês; a tabela por SDR e as ligações hora a hora.
  - **Tela cheia** com um clique. Os números se atualizam sozinhos a cada minuto, e a tela avisa se ficar sem conexão.
- Os números são os mesmos do Painel do Comercial. Quem tem as sessões marcadas uma a uma precisa ganhar a nova em Usuários.

## [2.0.0-alfa.229] — 29/12/2026 · Painel: período Personalizado

- No **Painel**, as duas datas saem do lado do filtro de SDR e viram a opção **Personalizado**, junto dos outros períodos. Ao clicar,
  escolha De e Até e aplique; o período escolhido fica escrito no botão.

## [2.0.0-alfa.228] — 29/12/2026 · Painel: Contatos novos em Mensagens enviadas

- **Mensagens enviadas** também mostra os **Contatos novos**: os leads que receberam a primeira mensagem de WhatsApp, com o % sobre os
  contatos diferentes. No total, por SDR, dia a dia e por dia de cada SDR, com um gráfico só dos contatos.

## [2.0.0-alfa.227] — 29/12/2026 · Painel: Contatos novos e % de atendidas

- **Contatos novos** em Ligações: os leads que receberam a primeira tentativa de ligação, com o % sobre os contatos diferentes. Se outra
  pessoa já tinha ligado para o lead, ele não é novo.
- **Atendidas** mostra sempre o % sobre as tentativas.
- Os dois aparecem no total, por SDR, por hora (atendidas), dia a dia e por dia de cada SDR, com um gráfico só dos contatos.

## [2.0.0-alfa.226] — 29/12/2026 · Painel: Mensagens enviadas

- O **Painel** do Comercial ganha **Mensagens enviadas**, ao lado de Ligações: conta cada clique nos botões que abrem o WhatsApp (Enviar,
  Enviar mensagem e Reenviar mensagem), na cadência ou fora dela. Por SDR e dia a dia, com contatos diferentes e reenviadas.
- As mensagens enviadas antes desta versão entram na conta, pelos registros dos leads (tabela `v2_message`).

## [2.0.0-alfa.225] — 29/12/2026 · Metas de ligações com a mesma conta do Painel

- Em **Metas e KPI's**, **Ligações realizadas** passa a contar cada clique em Ligar (antes, uma vez por atividade), e **Ligações
  conectadas** passa a contar todos os resultados de Conectada, inclusive "reunião mantida". Os contatos únicos seguem a mesma conta.
- Vale também para os meses anteriores. Ligação concluída sem clique em Ligar deixa de contar como realizada.

## [2.0.0-alfa.224] — 29/12/2026 · Meta de Reuniões agendadas soma as reagendadas

- Em **Metas e KPI's**, o indicador **Reuniões agendadas** passa a somar as reagendadas, igual ao total do Painel. Vale também para os
  meses anteriores. **Reuniões reagendadas** continua como indicador à parte.

## [2.0.0-alfa.223] — 29/12/2026 · Painel do Comercial refeito do zero: a produção do SDR

- O **Painel** antigo saiu. O novo mostra a produção do time de SDR (sem metas) em quatro análises, cada uma aberta pelo seu número:
  - **Ligações**: tentativas, contatos diferentes, atendidas e taxa de atendimento; por SDR, hora a hora (o time e cada SDR) e dia a dia.
  - **Reuniões agendadas**: agendadas e reagendadas, separadas e somadas, no dia em que foram criadas.
  - **Reuniões realizadas**: as que o closer marcou como Compareceu, com o comparecimento.
  - **No show**: por reunião (das que já passaram da data, as que não aconteceram) e por lead (quem nunca compareceu e foi para Perdido).
- Filtros de período (hoje, ontem, semana, mês, mês passado, ano ou datas) e de SDR. A evolução tem gráfico, tabela e tabela por SDR; em
  períodos longos, é mês a mês. O SDR vê só os próprios números.
- **Ligar** de quem não usa a API4COM passa a ficar registrado como tentativa a cada clique (tabela `v2_dial`).
- Reuniões que já passaram da data sem resultado aparecem num aviso, com o link de cada lead, e ficam fora do no show.

## [2.0.0-alfa.222] — 29/12/2026 · Nome do franqueado no assunto do e-mail da COF

- O assunto do e-mail da COF leva o nome do potencial franqueado: "Sua Circular de Oferta de Franquia (COF) | Nome | Best Franquias".
- Em **Mensagens**, o assunto passa a aceitar as variáveis {nome_completo} e {primeiro_nome}.

## [2.0.0-alfa.221] — 29/12/2026 · COF: Enviar por e-mail e link do formulário em toda mensagem

- **COF, na ficha do lead**: botão **Enviar por e-mail**. Abre uma janela com o assunto e o corpo do e-mail, cada um com o seu botão Copiar. O
  corpo leva o link da COF e o do formulário de qualificação, e cola no Outlook e no Gmail com a formatação.
- **Enviar pelo WhatsApp**: a mensagem da COF sempre leva o link do formulário de qualificação, mesmo que o texto salvo em Mensagens não o
  tenha. Ele só não vai para quem já preencheu. As COFs
  que vieram do envio-cof, sem ligação com o lead, também passam a levar o link.
- **Copiar texto**, no lugar de Copiar link: depois do envio, copia a mensagem do WhatsApp inteira, com os dois links.
- O e-mail não marca a data de envio da COF: os 10 dias seguem contando do envio pelo WhatsApp.

## [2.0.0-alfa.220] — 29/12/2026 · Atividades do SDR sem a faixa de intensidade do WhatsApp

- **Atividades**: saiu a faixa Intensidade do WhatsApp (T2). A regra continua valendo, e o andamento de cada SDR segue em Mensagens, para
  líderes e admins.

## [2.0.0-alfa.219] — 29/12/2026 · Metas e KPI’s no Onboarding; contrato só do mesmo tipo da COF, quando falta o PDF

- **Onboarding → Metas e KPI’s**: tela nova no menu, com as metas do mês que a Liderança define para o Onboarding. Líderes e admins veem
  a área e cada implantador; o implantador vê só os próprios números. Franqueados implantados aparece mesmo sem meta.
- **Gerar contrato**: se a COF do cliente é de um tipo que ainda não tem contrato em PDF (hoje, Sala comercial/Loja física), a tela avisa e não
  gera. Antes ela abria em Home Office, e podia sair o contrato errado. Volta ao normal sozinho quando o PDF for enviado em Modelos.

## [2.0.0-alfa.218] — 29/12/2026 · Enviar mensagem com o texto ao lado, para editar; contrato sem PDF não é escolhido

- **Enviar mensagem** (ícone do WhatsApp ao lado do telefone): a lista de mensagens fica de um lado e, do outro, a escolhida aparece
  inteira, já com os dados do lead, para editar antes de enviar. Também dá para escrever do zero.
- **Outra variação** troca o texto por outro com o mesmo sentido.
- **Variáveis**: aparecem embaixo do texto, com destaque nas que a mensagem usa. Clicar insere o dado do lead onde está o cursor; as que o
  lead ainda não tem ficam apagadas.
- Se algo impede o envio, a janela continua aberta com o texto.
- **Ícone de ligar**: com o mouse em cima, fica roxo cheio, com a mesma força do verde da mensagem.
- **Gerar contrato**: o tipo que ainda não tem contrato em PDF fica apagado, não dá para clicar e o motivo aparece com o mouse em cima.
  Ele é liberado sozinho quando o PDF for enviado em Modelos.
- **Gerar contrato** e **Gerar aditivo**: saiu o "Envio de COF" de cima do título.
- **Confira as variáveis**: saíram os textos verdes de onde veio cada dado e o "Nada pendente.". Embaixo do campo só aparece Falta preencher, e
  no rodapé, quantos campos ficarão vazios.

## [2.0.0-alfa.217] — 29/12/2026 · Pagamento: quantidade de parcelas

- Quando a forma de pagamento é parcelada, na entrada ou no restante, abre a **Quantidade de parcelas** (de 2 a 24), com o valor de cada
  parcela logo abaixo. Se a conta não fecha, os centavos que sobram vão na última; no boleto gradativo aparece o valor médio.
- A quantidade conta para a seção ficar como Preenchido.

## [2.0.0-alfa.216] — 29/12/2026 · Pagamento: valor restante calculado; foto obrigatória no primeiro acesso

- O **Valor restante** passa a ser calculado: valor negociado menos a entrada (sem entrada, é o valor negociado inteiro). Sem o valor
  negociado, continua digitado à mão.
- A **foto** passa a ser obrigatória no primeiro acesso: a pessoa escolhe e ajusta a imagem junto com o nome e a senha. Quem já usa o
  sistema não é afetado.
- Em Novo usuário, a lista de **Função** segue o visual do sistema e fica em ordem alfabética.
- Na seção COF do lead, **Número** passa a se chamar **ID**.
- Entrada maior que o valor negociado não é aceita. Se a entrada pagar tudo, a forma de pagamento do restante deixa de ser pedida.

## [2.0.0-alfa.215] — 29/12/2026 · Pagamento: valor negociado e entrada separada do restante

- Na seção Pagamento do lead, **Entrada** e **Restante da taxa de franquia** ficam em quadros separados, cada um com o seu título, ao
  preencher e depois de salvo.
- Campo novo no topo: **Valor negociado na taxa de franquia**. Ele conta para a seção ficar como Preenchido.

## [2.0.0-alfa.214] — 29/12/2026 · Formulário de qualificação: agradecimento com o nome

- Depois do envio, o quadro mostra **Obrigado, (nome). Formulário enviado!**, e o agradecimento deixa de se repetir no topo e na mensagem.
- No lead, os botões **Ver respostas** e **Baixar PDF** (e os de Gerar contrato e Gerar aditivo) dividem a largura do quadro por igual, como os da COF.

## [2.0.0-alfa.213] — 29/12/2026 · Formulário de qualificação: estado civil, listas e endereço pelo CEP

- **Estado civil** vira lista suspensa e ganha Em união estável e Separado(a) judicialmente, as mesmas opções do contrato.
- **Nacionalidade** vira lista com Brasileiro, Brasileira e Outros. Em Outros, abre um campo para escrever, e é esse texto que vai para o
  contrato.
- **Número de dependentes** passa a se chamar Número de dependentes/filhos e também vira lista, com as mesmas opções.
- **Tempo que reside na cidade** também vira lista, com as mesmas opções.
- **Curso de graduação**: aparece só para quem responde Sim em Tem formação superior?, passa a ser obrigatório e não pede mais o ano.
- **Endereço completo**: o CEP vem primeiro e preenche rua, bairro, cidade e UF, que continuam editáveis. CEP não encontrado ou serviço fora
  do ar: a pessoa preenche à mão.
- As mudanças nas perguntas saem como uma versão nova do formulário: as respostas já enviadas continuam como estavam.

## [2.0.0-alfa.212] — 29/12/2026 · Formulário de qualificação: destaque para o nome do franqueado

- No topo do formulário, o cumprimento com o nome (Olá, Paula!) passa a ser o destaque, e o título do formulário vem menor, embaixo. Sai a
  frase Processo de franquia.

## [2.0.0-alfa.211] — 29/12/2026 · Ficha do lead: Qualificação realizada e seção Reunião

- **Qualificação SDR**: o status Feita passa a ser Realizada.
- A seção 2, Agendamento de reunião, passa a se chamar **Reunião**.

## [2.0.0-alfa.210] — 29/12/2026 · Ligação escrita no próprio toque (T1, T2…) conta na base

- **Correção**: quando a API4COM escreve a ligação dentro do toque da cadência ("T1 - Ligação 1_Ligação para…"), o contato da base aparecia
  sem ligação. Agora conta. O que já estava copiado é corrigido na conferência diária ou em Conferência com o Pipedrive → Conferir agora.

## [2.0.0-alfa.209] — 29/12/2026 · Ficha do lead: seções fechadas e com o status no título

- As seções numeradas (1 a 6) vêm fechadas ao abrir o lead. Quem chega por um link para uma delas a encontra aberta, e as que você abrir
  continuam abertas ao salvar algo na ficha.
- **Qualificação SDR**: Pendente, Não realizada ou Feita.
- **Agendamento de reunião**: Não agendada, Agendada, Não realizada ou Realizada.
- **Contrato e aditivos**: Pendente, Em andamento (contrato gerado ou lead em Assinatura e pagamento), Assinado (lead Ganho) ou Recusado
  (lead Perdido depois do contrato). Muda sozinho, conforme a etapa do lead.
- Pendente também passa a ser vermelho no Formulário de qualificação e no Pagamento.
- **Formulário de qualificação**: a primeira linha fica só Aberto, sem quebrar.

## [2.0.0-alfa.208] — 29/12/2026 · Prazo da COF: contato só depois dos 10 dias; ligar e mandar mensagem ao lado do telefone

- **Atividade Prazo da COF**: Enviar mensagem e Ligar só aparecem quando termina o prazo de 10 dias. Antes disso, o card mostra a data e a
  hora em que serão liberadas.
- A atividade não vence mais antes do fim do prazo. As que já tinham mensagem enviada antes da hora voltam para a data certa.
- **Dados do potencial franqueado**: ao lado do telefone, um ícone para ligar e outro para mandar mensagem pelo WhatsApp, com a lista das
  mensagens cadastradas já preenchidas. Cada contato feito por ali fica registrado em Atividades concluídas, sem mudar a etapa do lead.

## [2.0.0-alfa.207] — 29/12/2026 · Formulário de qualificação: tempo de preenchimento

- **Ficha do lead, seção 4**: ficam só os botões Enviar (WhatsApp) e Copiar, sem o texto do link, e sai a linha Enviado.
- **Tempo de preenchimento**: conta de quando o potencial franqueado abre o link até enviar as respostas. O ícone ao lado mostra o tempo em
  cada etapa e quanto ficou fora do formulário. O tempo por etapa vale para os formulários enviados a partir desta versão.
- **Seção 3, COF**: depois do primeiro envio por WhatsApp, o botão Enviar vira Copiar link. O status passa a ser Envio pendente,
  Aguardando 10 dias ou Prazo vencido, e a data de abertura não fica mais em verde.
- O link aberto por alguém do time, com a sessão iniciada no sistema, não conta mais como aberto pelo potencial franqueado.

## [2.0.0-alfa.206] — 29/12/2026 · Contato já abordado no Pipedrive não aparece mais zerado na base

- **Correção**: quem tem mais de um telefone no Pipedrive só contava no primeiro, e o contato da base com o outro número aparecia sem
  atividade nem ligação. Agora conta no telefone que está na base. O que já estava copiado é corrigido na conferência diária ou em
  Conferência com o Pipedrive → Conferir agora.
- **Bases de leads**: clicar no telefone abre Contatos feitos, com Atualizar do Pipedrive (procura aquele número lá e traz o que falta,
  inclusive o antigo) e Registrar à mão (canal, data e quantas vezes). O registro à mão guarda quem fez e pode ser apagado.

## [2.0.0-alfa.205] — 29/12/2026 · Seção Pagamento na ficha do lead

- **Pipeline Closer**: a ficha tem a seção 6, Pagamento: se terá entrada (com o valor e a forma de pagamento), o valor restante da taxa
  de franquia, a forma de pagamento e observações extras. Dá para salvar aos poucos e editar depois pelo lápis. Aparece para o closer do
  lead, líderes e administradores.
- Os campos de valor aceitam só números e já escrevem o ponto dos milhares e a vírgula dos centavos.

## [2.0.0-alfa.204] — 29/12/2026 · Buscar uma pessoa no Pipedrive e levar direto ao onboarding

- **Bases de leads**: Importar contatos → Buscar no Pipedrive acha uma pessoa de lá por nome, telefone, e-mail ou título do negócio, mesmo
  que ela não esteja em nenhuma base, e traz para o pipeline com o histórico. Quem ainda não foi copiado aparece em Procurar direto no
  Pipedrive.
- **Direto ao onboarding**: líderes e administradores levam quem já tem contrato ganho para Início do onboarding, com implantador, closer,
  data do ganho (a que conta nas metas do closer) e início do cronograma. Vale também para quem já tem card em outro pipeline.
- **Histórico do Pipedrive**: traz também as atividades antigas, de antes da cópia que o sistema guarda.

## [2.0.0-alfa.203] — 29/12/2026 · Sai o envio de leads para o Pipedrive

- **Bases de leads**: o BestPipe não envia mais leads para o Pipedrive, nem gera a planilha de importação de lá. Os contatos vão direto
  para o pipeline daqui. A leitura do Pipedrive continua, para trazer o histórico e não abordar a mesma pessoa duas vezes.

## [2.0.0-alfa.202] — 29/12/2026 · Levar um contato da base para o pipeline, com o histórico do Pipedrive

- **Bases de leads**: cada contato sem card tem o botão Levar para o pipeline. A pessoa escolhe a etapa em que a negociação está (Lead
  novo, Tentativa de contato, Retorno de contato, Reagendar ou, com a reunião já realizada, Aguardando COF) e quem cuida. SDR e closer
  levam para si; líderes e administradores escolhem.
- **Histórico do Pipedrive**: atividades concluídas, mudanças de etapa, ganho ou perda e anotações entram nos Registros do card com a
  data original. Não contam nas metas nem como trabalho feito no BestPipe.
- **Ficha do lead**: quem já tem card e está no Pipedrive ganhou o botão Trazer histórico. Clicar de novo traz só o que falta.

## [2.0.0-alfa.201] — 29/12/2026 · COF: prazo contado do envio e etapas travadas até ele terminar

- **Página da COF**: o candidato abre o link e vê o documento direto, sem o botão de confirmar o recebimento. A data e a hora do envio
  aparecem no topo da página e na primeira folha do PDF.
- **Data de envio**: é o primeiro clique em Enviar, por WhatsApp. Enviar de novo não muda a data; uma COF nova começa outro prazo.
- **Seção COF da ficha**: Enviada em, Abertura da COF (Pendente ou Sim, com data e hora) e Pode assinar em (10 dias depois do envio, na
  mesma hora). A abertura feita por alguém do time logado não conta.
- **Enviar** abre direto o WhatsApp. Saíram copiar link, copiar mensagem e enviar por e-mail, na ficha e na janela COF gerada.
- **Lista de COFs**: a coluna, o filtro e o card de Recebimento viraram Abertura, e Enviada mostra a data do envio.
- O card vai para Apto para CFE 10 dias depois do envio. As confirmações antigas continuam guardadas.
- **Pipeline Closer**: enquanto a COF não for enviada e os 10 dias não passarem, o lead não avança para as etapas seguintes, só para
  Perdido. Da etapa COF em diante, também não volta para ela nem para as anteriores. Vale na ficha, no quadro e ao concluir atividade.

## [2.0.0-alfa.200] — 29/12/2026 · Apto para CFE automático e tela dos avisos do sino

- **Prazo da COF**: 10 dias depois de o potencial franqueado confirmar o recebimento, o card vai sozinho de COF para Apto para CFE, e o
  closer recebe o aviso no sino. Sem a confirmação, o prazo não conta, e a ficha mostra isso em Pode assinar.
- Na atividade Prazo da COF, com o card já em Apto para CFE, dá para concluir marcando a reunião de alinhamentos finais.
- **Configurações → Avisos do sino**: só para administradores, a lista de tudo o que avisa no sino, quando avisa e quem recebe.

## [2.0.0-alfa.199] — 29/12/2026 · Mensagens de automação e manuais, e lista de status do sistema

- **Mensagens**: Mensagem de cada atividade agora é uma lista com todas as atividades de WhatsApp que o sistema cria, quando cada uma é
  criada, o título e o texto da mensagem. Trocar a mensagem ali já salva. Entram também Enviar COF e os passos de WhatsApp das cadências.
- As mensagens ficam em dois grupos: Usadas em automação, com as atividades em que saem, e Usadas manualmente.
- **Agendar atividade**: em atividade com WhatsApp, a pessoa escolhe a mensagem, entre as usadas manualmente.
- **Status da mensagem** (Aguardando resposta, Respondido, Não existe): abre a lista do sistema, e o botão fica na linha do Ligar.
- **COFs enviadas**: o admin master volta a ter Excluir solicitação, no fim de cada linha.

## [2.0.0-alfa.198] — 29/12/2026 · COF enviada e vista na própria ficha

- **COF na ficha do lead**: no lugar de Abrir COF, os botões Enviar e Ver. Enviar abre as opções Copiar link da COF, Copiar mensagem e
  Enviar por WhatsApp. Ver abre a COF em outra guia, sem contar como abertura do potencial franqueado.
- **COF gerada**: a janela tem só os botões Enviar pelo WhatsApp, Copiar mensagem, Copiar link da COF e Ver a COF.
- A tela separada da COF saiu. Os endereços antigos dela levam para a seção COF da ficha do lead. Na lista COFs enviadas, o nome abre a
  ficha; sem lead vinculado, abre a COF.

## [2.0.0-alfa.197] — 29/12/2026 · Prazo da COF criado sozinho

- **COF enviada**: escolher essa opção não abre mais os campos de uma nova atividade. O sistema cria sozinho, para 10 dias depois, a
  atividade "Prazo da COF: falar sobre o vencimento dos 10 dias", com o closer.
- Se o décimo dia cair em fim de semana ou feriado, a atividade vai para o próximo dia útil. Valem os feriados nacionais e a lista
  Dias úteis e feriados, em Metas. O mesmo prazo vale para o card criado direto pela COF.

## [2.0.0-alfa.196] — 29/12/2026 · Atividades sem piscar ao trocar o dia do calendário

- **Atividades**: trocar o dia no calendário anima só a lista daquele dia. Atrasadas, Hoje e Próximos 7 dias ficam paradas.

## [2.0.0-alfa.195] — 29/12/2026 · Enviar COF pelo WhatsApp conclui a atividade

- **Atividade Enviar COF**: o clique em **Enviar pelo WhatsApp** conclui a atividade como COF enviada, leva o card de Aguardando COF para
  COF (prazo 10 dias) + Qualificação e cria a atividade do prazo da COF.
- Na janela de concluir, ficam só duas opções: **COF enviada** e **Envio não necessário: cliente não seguiu** (leva o lead para Perda). O
  quadro da atividade e o título Resultado saíram.

## [2.0.0-alfa.194] — 29/12/2026 · Trocar o link da gravação pelo lápis

- **Ficha do lead → Agendamento de reunião**: com a gravação salva, o campo do link sai da tela. O lápis ao lado de **Ver gravação da
  reunião** abre a janela para trocar o link; a duração continua à vista. Sem gravação ainda, o campo segue ali para informar.

## [2.0.0-alfa.193] — 29/12/2026 · Formato antes da confirmação em Foco

- **Ficha do lead → Foco**: na atividade da reunião, Online/Presencial fica logo antes da confirmação, os dois na linha de baixo da data.

## [2.0.0-alfa.192] — 29/12/2026 · Onboarding mais enxuto, com as etapas por semana

- **Menu do Onboarding**: ficam só Painel de implantação e Atividades. Saíram Funil de onboarding, Modelos de cronograma e Painel do Pipedrive.
  Os onboardings concluídos e perdidos abrem por um botão no painel.
- **Ficha do franqueado em implantação**: as etapas do alto são as do painel (Semana 1, 2, 3 e 4); clicar em uma move o card no painel.
- **Cronograma padrão**: agora é um só, editado em Ajustar, dentro do cronograma. De lá também dá para refazer o cronograma pelo padrão.

## [2.0.0-alfa.191] — 29/12/2026 · Confirmação ao lado do formato da reunião

- **Ficha do lead → Agendamento de reunião**: a confirmação da presença fica ao lado de Online/Presencial, e a data desce um pouco.

## [2.0.0-alfa.190] — 29/12/2026 · Formato e local na atividade da reunião

- **Ficha do lead → Foco**: a atividade da reunião mostra **Online** ou **Presencial** ao lado da data. Na presencial, o local completo
  aparece embaixo: Escritório Best com andar e sala, ou o nome e o endereço do outro local.

## [2.0.0-alfa.189] — 29/12/2026 · Closer só com agenda livre

- **Agendar, reagendar e remarcar reunião**: o closer só pode ser escolhido depois da data e da hora, e a lista mostra só quem está livre.
  Ocupam a agenda as reuniões marcadas e as videoconferências em aberto (1 hora cada), e só vale o horário de operação de cada closer.
- Sem ninguém livre, o campo avisa que não há closer disponível nesse horário e o botão **Ver agenda dos closers** abre a semana em
  calendário. Clicar em um horário livre preenche a data, a hora e, quando só um closer pode, também o closer.
- Dois agendamentos no mesmo horário com o mesmo closer são recusados também ao salvar.
- **Mensagens**: variável nova `dia_semana` (dia da semana da reunião, como "quarta-feira"). Usada junto com `data_reuniao`, a data sai só
  como "30/12", sem repetir o dia. Os botões Cancelar e Salvar mensagem ficaram mais longe das variáveis.
- O **e-mail do potencial franqueado** aparece sempre nessas janelas, já preenchido. Mudar ali atualiza a ficha e Bases de leads, com aviso.

## [2.0.0-alfa.188] — 29/12/2026 · Data de entrada no card de Lead novo

- **Pipeline SDR → Lead novo**: o card mostra a data em que o lead entrou na etapa; com o mouse em cima, também o dia da semana e a hora.

## [2.0.0-alfa.187] — 29/12/2026 · Novo lead sem SDR

- **Novo lead**: o SDR responsável deixou de ser obrigatório. Sem ninguém escolhido, o lead cai na fila de Lead novo do Pipeline SDR, e o
  primeiro SDR que der o play fica com ele.

## [2.0.0-alfa.186] — 29/12/2026 · Excluir lead em qualquer etapa

- **Ficha do lead**: administradores ganham a lixeira ao lado do nome, que exclui o lead em qualquer etapa dos pipelines (testes e cadastros
  errados), com os registros, atividades, reuniões, arquivos e cronograma. Pede confirmação e não dá para desfazer.
- COF e contrato não são apagados (continuam na tela COF), o contato fica na base de origem e as ligações continuam contando.

## [2.0.0-alfa.185] — 29/12/2026 · Etapa "Aguardando COF" no Pipeline Closer

- **Pipeline Closer**: nova etapa "Aguardando COF", entre Reunião agendada e COF. Ao registrar que o lead compareceu à reunião, o card vai
  para ela e a atividade "Enviar COF" é criada, também quando a COF já foi gerada e ainda não foi enviada.
- Ao concluir a atividade com "COF enviada", o card segue para COF (prazo 10 dias) + Qualificação, como antes.
- Os leads que estavam em Reunião agendada com a reunião já realizada foram para a nova etapa.

## [2.0.0-alfa.184] — 29/12/2026 · Foco sem a etiqueta "Próximo passo"

- **Ficha do lead → Foco**: saiu a etiqueta "Próximo passo" de cima da primeira atividade.
- **Ficha do lead → Agendamento de reunião**: Online ou Presencial aparece antes do resultado (ex.: Compareceu).

## [2.0.0-alfa.183] — 29/12/2026 · Enviar COF até o envio, e nova COF cancela a anterior

- **Ficha do closer → COF**: a COF gerada mostra "Enviar COF" (a janela com o WhatsApp) até o clique em Enviar pelo WhatsApp ou o envio por
  e-mail; depois, "Abrir COF - número". As COFs que já existiam contam como enviadas.
- **Gerar nova COF**: para quem já tem COF, o botão vira um texto discreto e a janela avisa que a atual será cancelada. O link da anterior
  para de funcionar e avisa o candidato para usar o mais recente; o registro e o PDF ficam guardados.
- O formulário de qualificação continua o mesmo na nova COF: mesmo link e mesmas respostas.
- **Janela COF gerada**: botões "Copiar" menores, alinhados à direita de cada link, e os de baixo ocupam a largura toda.
  O nome do cliente fica no título, com o código da COF embaixo.
- **Correção**: com a tela aberta durante a entrada de uma versão nova, as janelas apareciam sem formatação até atualizar a página. Agora o
  visual é atualizado junto.
- **Atividades concluídas**: o dia da semana aparece entre parênteses, depois da data.

## [2.0.0-alfa.182] — 29/12/2026 · Janela "COF gerada" mais direta

- **COF gerada**: saíram a mensagem de cima, os endereços dos links (ficam os botões Copiar) e a escolha de onde abrir o WhatsApp, que ali
  abre sempre no app do computador. "Ver o PDF" virou "Ver a COF", em uma nova guia.

## [2.0.0-alfa.181] — 29/12/2026 · Comentários da reunião numa janela

- **Ficha do lead → Agendamento de reunião**: o botão "Comentários do Closer" abre o texto numa janela, com quem escreveu e quando. Antes o
  texto inteiro ficava no quadro da reunião.
- **Reunião não gravada**: ao clicar no lápis para informar o link, agora há o botão Cancelar para desistir.

## [2.0.0-alfa.180] — 29/12/2026 · Confirmação no Agendamento de reunião e responsável com foto

- **Ficha do lead → Agendamento de reunião**: embaixo da data aparece se a presença está aguardando confirmação, confirmada ou não confirmada,
  igual à atividade no Foco.
- **Ficha do lead → Atividades concluídas**: o nome de quem fez a atividade fica na linha de baixo, com a foto. Vale também nos Registros.

## [2.0.0-alfa.179] — 29/12/2026 · COF mais clara na ficha e na tela dela

- **Ficha do closer → COF**: cada COF num quadro, com o botão "Abrir COF - número" e as datas de envio, recebimento e assinatura.
- **Tela da COF**: fica só o que é dela (recebimento, data para assinar, envio ao candidato e PDF). Saíram Formulário de qualificação,
  Situação, Contratos e aditivos, Dados do envio e Histórico; os registros continuam guardados.
- **Ficha do lead → Dados**: o aviso de que o nome, o telefone ou o e-mail também muda em Bases de leads aparece para todo lead. Antes não
  aparecia para os inseridos individualmente.

## [2.0.0-alfa.178] — 29/12/2026 · Bolinhas do resultado da ligação em vermelho e verde

- **Concluir atividade**: a bolinha de cada resultado segue a cor do grupo, vermelha em Não conectada e verde em Conectada.

## [2.0.0-alfa.177] — 29/12/2026 · Busca nas bases, criação de KPI e objetivo nas metas

- **Bases de leads**: busca de um lead por nome, e-mail ou telefone em todas as bases de uma vez. A lista mostra esses três dados e a base
  em que ele está; também acha os leads inseridos individualmente. A busca por nome não depende de acento.
- **Pipelines SDR e Closer**, Onboarding e as listas de leads: o filtro também busca por e-mail, e o nome não depende de acento.
- **Nova meta**: o campo Indicador passou a se chamar Objetivo (lista), com a **Descrição da meta** logo abaixo, que aparece no cartão e
  em Definir metas. Meta da área por mês virou **Indicador**, com o número e a unidade ao lado: número, % ou R$.
- Em porcentagem, Dividir igualmente vira Repetir para todos: 100% da área é 100% de cada colaborador.
- **Novo KPI**: cria um número da área para acompanhar todo mês, com ou sem meta. O resultado é lançado à mão e, se quiser, ele também pode
  ser o objetivo de uma meta.
- **Ficha do lead**: ao salvar os dados, o erro de um campo aparece embaixo dele, em vermelho, com a borda do campo também em vermelho.

## [2.0.0-alfa.176] — 29/12/2026 · Dados do lead ligados à base de leads

- **Ficha do lead → Dados do potencial franqueado**: mostra a base de leads, logo abaixo do canal de origem, e deixa trocar.
- **Telefone**: se o número novo já está em outro lead ou em uma base de leads, a troca é barrada e a mensagem diz de quem é
  e onde está. O que foi digitado continua no formulário, para corrigir ou cancelar.
- **Nome, telefone e e-mail** de quem está em uma base: antes de salvar, avisa que o cadastro em Bases de leads também muda.
- **Trocar a base**: avisa que o lead será migrado também em Bases de leads. O contato sai da base antiga e entra na nova.

## [2.0.0-alfa.175] — 29/12/2026 · O trabalho feito no Pipedrive protege o BestPipe de abordar de novo

- **Criar cards no Pipeline** passa a olhar tudo o que o time faz no Pipedrive: qualquer telefone ou e-mail da pessoa, atividade concluída, negócio
  ganho ou perdido e quem só tem **negócio aberto** lá. Todos ficam de fora, a não ser que o time marque para incluir.
- **Conferência com o Pipedrive** (Bases de leads): se as mensagens estão chegando, quantas pessoas são trabalhadas lá e quem está com card aberto
  aqui e negócio aberto lá. O admin pode conferir na hora.
- **Novo lead e ficha**: aviso quando a pessoa também está no Pipedrive, com a etapa, o responsável e o último contato.
- **Sincronização**: negócio cuja pessoa ainda não tinha sido copiada agora traz o cadastro. Excluir a pessoa no Pipedrive não apaga mais o
  registro de que ela foi abordada.
- **Golden hour e Power Hour**: a partir de 01/01/2027 contam só o que for feito no BestPipe daquela data em diante.

## [2.0.0-alfa.174] — 29/12/2026 · Mais espaço nas atividades do Foco

- **Foco da ficha do lead**: mais espaço entre Próximo passo, título, data, status da confirmação e responsável.
- **COF na ficha do closer**: mostra Pendente enquanto não foi gerada, Enviada enquanto espera a confirmação e Confirmada depois.
  Os status das seções 3, 4 e 5 ficam alinhados à direita.
- **Janelas**: no modo noturno, ficam mais claras que o fundo e com contorno, para não se confundir com a tela atrás.

## [2.0.0-alfa.173] — 29/12/2026 · Gerar contrato mais enxuto

- **Gerar contrato e aditivo**: saíram os quadros de onde vêm os dados e o resumo dos campos que faltam. Os passos agora são
  1 (tipo de contrato ou aditivo) e 2 (variáveis), e a explicação das variáveis virou uma dica no ícone ao lado do título.
- Contrato de quem ainda não preencheu o formulário de qualificação: a tela só avisa que o preenchimento está pendente.

## [2.0.0-alfa.172] — 29/12/2026 · Complemento opcional no contrato

- **Gerar contrato e aditivo**: o complemento do endereço é opcional. Vazio, não aparece mais como pendência nem entra na
  conta dos campos que faltam.
- Mais espaço entre a prévia do parágrafo e o botão Gerar PDF.

## [2.0.0-alfa.171] — 29/12/2026 · Quem já foi abordado não vira card de novo

- **Criar cards no Pipeline**: contato que já recebeu ligação ou WhatsApp (na época do Pipedrive, por planilha ou pela Fila) fica de fora. Para
  abordar de novo, é preciso marcar **Incluir quem já foi abordado**. E-mail não conta como abordagem.
- **Tela da base**: quadro **Já abordados**, com quantos contatos já foram abordados e quantos nunca foram e ainda não têm card.

## [2.0.0-alfa.170] — 29/12/2026 · Formulário de qualificação e contrato na ficha do closer

- Ficha do lead no Pipeline do Closer: a COF virou a seção 3, e entraram mais duas.
- **4. Formulário de qualificação**: link para copiar, botão para enviar por WhatsApp e o status do preenchimento
  (enviado, aberto e preenchido, com data e hora). Depois de preenchido, abre as respostas e o PDF.
- **5. Contrato e aditivos**: gera o contrato e os aditivos com os dados do formulário e lista os PDFs já gerados. Só libera
  depois que o formulário for preenchido. Ao gerar, volta para a ficha do lead.

## [2.0.0-alfa.169] — 29/12/2026 · Metas e KPI’s numa tela só, por área e por colaborador

- **Liderança → Metas e KPI’s** junta Metas do time e Metas e KPI’s da operação, com três abas: Acompanhar, Definir metas e Simulador de
  produtividade.
- **Acompanhar**: o mês de cada área (Marketing, SDR, Closer, Onboarding e Ongoing), com a meta, o resultado e a situação de cada indicador, e a
  tabela dos colaboradores. A visão Por colaborador mostra as metas de cada pessoa; clicar no nome abre só as dela.
- **Definir metas**: cada área tem quantos indicadores quiser. Nova meta escolhe a área, o indicador, o período, o valor da área e o de cada
  colaborador (com divisão automática). A grade do ano continua para ajustar mês a mês.
- Indicadores do SDR e do closer e os franqueados implantados são medidos pelo sistema; os outros têm nome livre, unidade (quantidade, % ou R$) e
  o resultado lançado à mão no mês.
- As metas já cadastradas foram trazidas, agora ligadas ao usuário e não mais ao nome digitado. SDR e closer veem as metas novas na própria tela.
- Ficha do lead: na atividade da reunião, o status da confirmação fica ao lado da data.

## [2.0.0-alfa.168] — 29/12/2026 · Dois telefones no mesmo campo do Pipedrive

- **Telefones do Pipedrive**: quando o campo tem dois números juntos ("11 9... / 21 9..."), os dois passam a valer. Antes, nenhum entrava, e a
  ligação aparecia em Números sem cadastro. O segundo número sem DDD usa o do primeiro.
- As pessoas já copiadas têm o telefone conferido de novo, uma vez: na conferência diária ou na hora, no botão **Conferir telefones** da
  Integração com o Pipedrive.

## [2.0.0-alfa.167] — 29/12/2026 · Confirmar presença só pelo link, com notificação

- **Confirmar presença na reunião**: depois do primeiro envio, fica com o status Aguardando confirmação, sem a lista Aguardando resposta,
  Respondido e Não existe. Reenviar mensagem e editar continuam ali.
- Quando o potencial franqueado abre o link, a reunião é confirmada, a atividade é concluída e o **SDR e o closer recebem uma notificação**:
  Reunião confirmada com (nome) - data, dia da semana e hora.
- **Sino**: agora é de todos, com as notificações de cada pessoa. As novas aparecem também num aviso na tela. Os alertas da prospecção seguem no
  sino só para quem tem a seção Alertas.

## [2.0.0-alfa.166] — 29/12/2026 · Reenviar mensagem e telefone sem WhatsApp

- **Reenviar mensagem**: opção discreta embaixo de Aguardando resposta. Sorteia outra variação, abre o WhatsApp e registra o reenvio; o prazo de
  resposta continua o mesmo.
- **Status Não existe**: para quando o telefone não tem WhatsApp. O prazo de resposta para (o lead não vai para Perdido como sem resposta) e o
  registro fica na ficha. Com o telefone corrigido, Reenviar mensagem começa um prazo novo.

## [2.0.0-alfa.165] — 29/12/2026 · Ligações reconhecem as bases, atividades com calendário e Power Hour de volta

- **Ligações**: o telefone passa a ser procurado também nas bases de leads e no Pipedrive, não só nos cards do CRM. A ligação mostra o nome
  e a base do contato, sem pedir para vincular. **Criar card** leva o contato para Lead novo, com o SDR que ligou, já com as ligações feitas.
- Só fica em **Números sem cadastro** (recolhido, no fim da tela) o telefone que não está em lugar nenhum.
- **Golden hour**: o atendimento por hora dos últimos 30 dias volta para a tela Ligações, com as ligações da API4COM e, antes dela, as do
  Pipedrive. Cada SDR vê a própria; o time vê a de todos ou a de uma pessoa.
- **Power Hour**: o bloco de 60 minutos volta em Ligações e nas Atividades do SDR, com relógio, ligações e conversas do bloco e a hora em que
  os blocos rendem mais.
- **Atividades**: uma tela só, em duas colunas: números, atrasadas, hoje e próximos 7 dias de um lado; o calendário e o dia escolhido do outro.
  Trocar de mês ou de dia não recarrega a página.

## [2.0.0-alfa.164] — 29/12/2026 · WhatsApp direto, com 50 variações por mensagem

- **Enviar mensagem**: vai direto para o WhatsApp, sem janela, com a mensagem da atividade já escrita e as variáveis preenchidas. O envio fica
  registrado na hora.
- **50 variações**: ao salvar uma mensagem, o sistema cria 50 textos com o mesmo sentido (expressões, saudação, pontuação, quebra de linha e
  fecho). Cada envio sorteia um. Em Mensagens dá para ver as variações e gerar outras.
- **Mensagem de cada atividade** (Mensagens): escolhe a mensagem padrão de cada tipo de atividade. A escolhida na própria atividade ou na
  cadência vale mais. Chegaram seis mensagens prontas: Reagendar reunião, Acompanhamento da COF, Envio do contrato, Acompanhamento da
  assinatura, Boas-vindas ao franqueado e Acompanhamento da implantação.
- Variáveis novas: link da reunião online e nome de quem envia. Mensagem que usa um dado que o lead não tem não é enviada, e o sistema avisa.
- **Atividades concluídas**: o ícone e o resultado ficam no meio da altura do quadro.
- **Agendamento de reunião**: o dia da semana entre parênteses depois da data.
- **Foco**: "Próximo passo" fica acima do nome da atividade.

## [2.0.0-alfa.163] — 29/12/2026 · Admin master age no Vendo como, no próprio nome

- **Vendo como**: o admin master pode fazer tudo na visão de outra pessoa, e cada ação fica registrada no nome dele. As telas continuam as da
  pessoa. Lead novo, atividade nova e play feitos ali ficam com a pessoa vista como responsável. O admin comum segue só visualizando.
- O que é da conta da pessoa (nome, senha, foto, conexão da API4COM, cenário do simulador) não muda por ali.
- **Editar atividade** sem escolher o responsável mantém o responsável que ela já tinha.
- **Card de Reunião agendada**: a data da reunião vem com o dia da semana (Quinta, 31/12 08:30).
- **Ficha do lead**: menos espaço em volta de Anexar arquivo e Salvar anotação.

## [2.0.0-alfa.162] — 29/12/2026 · Confirmar presença: só o link confirma

- **Concluir Confirmar presença na reunião**: sem o quadro da atividade, com três opções: Confirmada via link (só o sistema marca, quando o
  potencial franqueado abre o link, e não muda mais), Potencial franqueado pediu para reagendar (como já era) e Não confirmada (a reunião
  continua marcada e o status aparece na ficha e no card dos funis).
- Se a pessoa abrir o link depois de Não confirmada e antes da reunião, o status passa a Confirmada via link.
- **Outras atividades com a reunião marcada**: "Presença confirmada" dá lugar a "reunião mantida", que não mexe no status da confirmação.

## [2.0.0-alfa.161] — 29/12/2026 · Confirmação da reunião no card do funil

- **Pipeline SDR e Pipeline Closer**: em Reunião agendada, o card mostra Aguardando confirmação ou Confirmada, abaixo de Online/Presencial.
  Reunião que passou do horário sem confirmação aparece como Não confirmada.
- Leva junto as versões alfa.159 e alfa.160, que não chegaram a ser publicadas (um teste procurava a classe antiga da opção).

## [2.0.0-alfa.160] — 29/12/2026 · Card de confirmar presença mais compacto

- **Confirmar presença na reunião**: no Foco, o status Aguardando confirmação fica pequeno, ao lado da data, e os botões voltam para a
  mesma linha do título.

## [2.0.0-alfa.159] — 29/12/2026 · Resultado da ligação em verde e vermelho

- **Concluir ligação**: Não conectada em vermelho, com um x, e Conectada em verde, com um check. A linha em volta de cada opção segue a cor
  do grupo, e a opção marcada fica com o fundo da mesma cor, em tom suave. O texto passa a ser "Não conseguimos falar com a pessoa".

## [2.0.0-alfa.158] — 28/12/2026 · Atividades concluídas e anotações em destaque na ficha

- **Ficha do lead**: abaixo do Foco entram Atividades concluídas (todas as finalizadas no card, de qualquer responsável) e Anotações.
- **Registros**: fica recolhido e abre na setinha, com o histórico completo e os mesmos filtros.

## [2.0.0-alfa.157] — 28/12/2026 · Presença na atividade de confirmar

- **Confirmar presença na reunião**: a atividade do SDR mostra o status Aguardando confirmação, como a reunião do closer, no Foco da ficha e
  na tela Atividades.

## [2.0.0-alfa.156] — 28/12/2026 · Resultado da ligação mais direto

- **Concluir ligação**: saem o quadro com atividade, lead, data e responsável, o título Resultado e o aviso de reunião já marcada.
  "Ocupado ou recusou" vira "Ocupado".
- **Conectada**: duas opções novas na prospecção. "Atendeu e desligou logo no início" mantém o lead na etapa e cria a próxima tentativa.
  "Atendeu, ouviu a proposta e não desejou seguir" entra no lugar de "Sem interesse" e segue a mesma regra. Com a reunião já marcada, as
  duas só registram a ligação.

## [2.0.0-alfa.155] — 28/12/2026 · Cursor de setinha em tudo

- **Cursor do mouse**: passa a ser sempre a setinha, nos cards (também ao arrastar), botões, links e listas. Só os campos de digitar e a
  borda que ajusta a largura do menu mantêm o cursor próprio.

## [2.0.0-alfa.154] — 28/12/2026 · Lista aberta em destaque no menu

- **Menu lateral**: ao abrir a conta (foto ou nome), as notificações, a área ou as configurações, o resto do menu fica embaçado e a lista
  aberta ganha destaque. Clicar fora ou apertar Esc fecha a lista e volta ao normal.

## [2.0.0-alfa.153] — 28/12/2026 · Movimento igual no sistema inteiro e funis de arrastar

- **Pipeline SDR, Pipeline Closer e Funil de onboarding**: dá para arrastar o card de uma etapa para outra, com o mesmo movimento do
  painel de implantação. As regras são as da ficha: as etapas que não valem ficam apagadas e, se soltar nelas, o card volta e o
  aviso diz por quê.
- **Etapa que pede dados** (motivo da perda, agendamento da reunião e ganho): ao soltar o card, a ficha abre já na janela certa.
- **Todas as telas**: ao filtrar, salvar ou mover, os cards e as linhas deslizam até o lugar novo, e barras e círculos vão do valor
  antigo para o novo.
- **Seletores e abas**: a marca da opção escolhida desliza de uma para a outra, também quando a opção abre outra página e nas
  comissões.
- **Quadros**: ao arrastar perto da borda, o quadro rola sozinho até as últimas etapas.

## [2.0.0-alfa.152] — 28/12/2026 · Agendar reunião sem a qualificação

- **Agendar reunião**: não exige mais as respostas da qualificação do SDR.
- **Qualificação SDR**: com a reunião já agendada e a qualificação em branco, a ficha mostra Preencher qualificação para o SDR.

## [2.0.0-alfa.151] — 28/12/2026 · Etapas do lead numa cor só

- **Ficha do lead**: na barra de etapas, só a atual fica em roxo forte; todas as outras têm a mesma cor, as que já passaram e as que
  ainda vêm. Vale para a prospecção, as vendas e o onboarding.

## [2.0.0-alfa.150] — 28/12/2026 · Contorno vermelho no Cancelar

- **Ficha do lead**: o botão Cancelar da reunião e o Perdido, no alto, têm a linha em volta vermelha, como o texto.

## [2.0.0-alfa.149] — 28/12/2026 · Menu sem os Dados do Pipedrive

- **Menu lateral**: Dados do Pipedrive saiu do rodapé do menu do SDR, do closer e dos outros. Para o administrador, continua em
  Configurações → Backlog. Só aparece no menu de quem não tem nenhuma outra tela liberada.

## [2.0.0-alfa.148] — 28/12/2026 · Metas e bases sem recarregar e movimento novo no onboarding

- **Metas do time**: salvar, adicionar ou remover colaborador e escolher o que cada um vê não recarrega mais a página. O que ainda
  não foi salvo no outro time continua na tela.
- **Bases de leads**: prioridade, foco, edição, importação e direcionamento atualizam no lugar, com a rolagem e as seções abertas
  mantidas. As telas de bases e de metas do sistema legado também deixaram de recarregar.
- **Painel de implantação**: ao arrastar, o card acompanha o mouse, os outros deslizam para abrir espaço e ele pousa na semana
  escolhida, na mesma ordem de sempre. Esc cancela.
- **Cronograma**: trocar entre prazo todo, 14 e 7 dias desliza e estica as barras, com as setas junto. A marca do seletor também desliza.
- **Base de leads**: os botões Arquivos e Editar não ficam mais encostados.
- **Atividades no celular**: os botões de mensagem e de ligar não passam mais da borda da tela.

## [2.0.0-alfa.147] — 28/12/2026 · Cada um vê as próprias atividades

- **Ficha do lead → Foco e cards dos pipelines**: a pessoa vê só as atividades em que ela é a responsável. Antes via também as dos outros
  no lead dela, sem poder concluir. Administrador e líder (gestor) seguem vendo as de todos. O histórico, em Registros, não muda.
- **Toda atividade tem responsável**: se o SDR ou o closer sai do lead sem ninguém no lugar, as atividades em aberto ficam com quem fez a
  troca até alguém assumir. As que estavam sem responsável passaram para quem cuida do lead.
- **Atividade agendada pelo SDR ou closer**: fica sempre com quem agendou. Antes, com a reunião marcada, a do SDR ia para o closer.
- **Ver como**: o aviso "Vendo como" saiu de cima da tela e fica reduzido no rodapé do menu, com o botão Voltar. No celular, fica na faixa
  do botão do menu.

## [2.0.0-alfa.146] — 28/12/2026 · Funis, painel de implantação e integrações com visual novo

- **Todos os funis**: cada etapa tem a sua cor, no ponto e no topo da coluna, e o próximo passo fica separado no pé do card.
- **Painel de implantação**: resumo no alto, com quantos franqueados estão em dia e com atraso, etapas concluídas, etapas atrasadas e
  quem termina o prazo em 7 dias. O resumo acompanha o filtro. O implantador aparece pela foto, no pé do card.
- **Dados e integrações**: as integrações vêm primeiro, um card para cada, com a situação no canto. No celular a tela não passa mais da borda.

## [2.0.0-alfa.145] — 28/12/2026 · Onboarding redesenhado e telas que não recarregam

- **Todas as telas**: salvar, concluir, mover ou anotar não recarrega mais a página. Só o miolo da tela é atualizado: a rolagem, as
  seções abertas e o que estava sendo digitado ficam no lugar, e o aviso aparece no canto. A animação de entrada roda só ao abrir a
  tela. As telas com funcionamento próprio (metas, simulador, bases, comissões, formulário da COF) seguem recarregando.
- **Título do projeto**: com o número da unidade preenchido, o franqueado aparece como "Nome • Unidade 0000" no painel, no funil, na
  ficha e no cronograma.
- **Painel de implantação**: o card mostra a etapa atual e o andamento em círculo. Saíram a lista de semanas (é só arrastar; ela continua
  no celular, onde não dá para arrastar) e o closer.
- **Funil de onboarding**: cada card mostra em que semana e etapa o projeto está. Saiu o closer.
- **Cronograma**: a linha de agora acompanha a hora de Brasília (antes ficava parada no meio do dia). Dia da semana ao lado das datas,
  coluna das etapas mais larga, dias mais estreitos, prazo e etapas em círculo no alto e etapas com anotação em roxo.
- **Janela da etapa**: situação, prazo e implantador em destaque no alto, o que fazer e as anotações separados. A mensagem de boas-vindas
  sai com o nome do implantador e do franqueado (antes trazia sempre o mesmo nome escrito no modelo).
- **Janelas de atividade**: atividade, pessoa, data e responsável cada um no seu lugar. Em Responsável aparece o nome de quem vai fazer.
- **Ficha no onboarding**: coluna de dados mais larga e só com o que interessa; os dados da unidade abrem para leitura, com o lápis para editar.
- **Celular**: o funil não empurra mais a página para o lado e o botão Salvar anotação não sai mais cortado.

## [2.0.0-alfa.144] — 28/12/2026 · Ordem dos botões da reunião

- **Ficha do lead → Foco → reunião**: a ordem passa a ser Qualificação SDR, Link da reunião (antes "Abrir link da reunião") e Aguardando
  confirmação. Na presencial, o local fica no lugar do link.

## [2.0.0-alfa.143] — 28/12/2026 · Qualificação sem o aviso da gravação

- **Ficha do lead → Qualificação SDR**: com a qualificação feita e sem gravação, o aviso "Aguardando a gravação da ligação" e o lápis
  dele não aparecem mais. Quando a gravação existe, continuam o link, a duração e o lápis para trocar.

## [2.0.0-alfa.142] — 28/12/2026 · Ícone no canal de origem

- **Ficha do lead → Canal de origem (administrador)**: o texto fica igual aos outros dados, sem o sublinhado roxo, com o ícone de abrir
  link ao lado. O clique continua levando ao contato.

## [2.0.0-alfa.141] — 28/12/2026 · Foto alinhada na ficha do lead

- **Ficha do lead → Dados do potencial franqueado**: a foto do SDR, do closer e dos outros responsáveis começa na mesma linha dos
  demais dados, com o nome ao lado.

## [2.0.0-alfa.140] — 28/12/2026 · Lead já cadastrado

- **Novo lead → Lead já cadastrado**: "Abrir lead" (ou "Ver no pipeline" e "Abrir base") fica no centro, embaixo dos dados, e o botão
  "Entendi" saiu. A janela fecha no X.

## [2.0.0-alfa.139] — 28/12/2026 · Configurações no rodapé do menu

- **Menu lateral**: o botão de Configurações desceu para o rodapé, entre o logo e o botão de recolher. A lista abre para cima. Em cima
  ficam a foto com "Olá, nome!" e o sino.

## [2.0.0-alfa.138] — 28/12/2026 · Sem a barra do topo

- **Todas as telas**: a barra do topo saiu e o conteúdo começa no alto da tela. No celular fica só o botão que abre o menu.
- **Menu lateral**: em cima, a foto da pessoa com "Olá, nome!" (abre perfil, tema e sair), Configurações e o sino; embaixo, o logo da
  Best Franquias e o botão de recolher.
- **Configurações → Backlog**: a barra "Versão 2.0" virou o item Backlog, com a porcentagem e o progresso. É a antiga tela Andamento
  da 2.0.
- **Ficha do lead → Canal de origem (administrador)**: agora é clicável em todos os leads. Se o telefone foi corrigido na ficha, o contato
  é achado pelo e-mail ou pelo nome; se saiu da base, abre a base; se não veio de base, abre em Inseridos individualmente no sistema.
- **Menu lateral → Área**: quem tem uma área só não vê mais a lista de áreas.
- **Pipelines**: as colunas descem até perto do fim da tela.

## [2.0.0-alfa.137] — 28/12/2026 · Reagendar em Agendamento de reunião

- **Ficha do lead → Agendamento de reunião**: quando a última reunião foi cancelada ou não aconteceu e não há outra marcada, aparece o
  botão Reagendar reunião. Ele não depende de haver atividade no Foco.

## [2.0.0-alfa.136] — 28/12/2026 · Do lead para a base de origem

- **Ficha do lead → Canal de origem**: para administradores, abre o contato dentro da base dele, em Bases de leads. Lead que não veio
  de uma base continua só com o texto.

## [2.0.0-alfa.135] — 28/12/2026 · A atividade só é encerrada pelo check

- **Agendar reunião** (ou mover para Retorno de contato) não encerra mais a atividade em que a pessoa está: ela continua no Foco, com
  o botão Ligar e o check, até alguém marcar. Só são encerrados os próximos passos da cadência e o envio de WhatsApp da prospecção
  que ainda não saiu. Em Perdido, todas continuam sendo encerradas.
- Ao marcar o check com a reunião já agendada, a janela oferece "Reunião agendada com o closer" e "Não conectada", sem pedir o
  agendamento de novo.
- **Reunião agendada**: o lead não muda mais de etapa pela barra de cima nem por Perdido. Só sai pelo resultado da reunião, por
  Remarcar ou Cancelar em Agendamento de reunião ou pela resposta da confirmação de presença.
- **Foco → reunião**: primeiro Qualificação SDR, depois a confirmação de presença e, por último, o local ou o link da reunião.
- **Foco → editar**: o lápis fica ao lado dos botões da atividade, alinhado com eles.

## [2.0.0-alfa.134] — 28/12/2026 · Agendar reunião sem exigir a gravação

- **Agendar reunião**: a ligação pelo botão Ligar e o link da gravação deixaram de ser obrigatórios. As respostas da qualificação
  continuam obrigatórias.

## [2.0.0-alfa.133] — 28/12/2026 · Deploy com menos minutos do Actions

- Com dois envios seguidos, os testes do mais antigo são cancelados e ele vai ao ar junto com o mais novo.
- O banco dos testes, que é descartável, roda sem gravação segura em disco. Nada muda nas telas.

## [2.0.0-alfa.132] — 28/12/2026 · Ajustes na ficha do lead e publicação mais rápida

- **Ficha do lead → Foco**: saiu o selo "Cadência 1/2" ao lado do título.
- **Agendar atividade** (na ficha e na janela): primeiro Responsável e Quando, lado a lado; embaixo, em toda a largura, O que fazer.
- **Publicação**: os testes reaproveitam o banco e as telas já preparados, e cada entrega entra no ar mais rápido.

## [2.0.0-alfa.131] — 28/12/2026 · Janelas da ficha do lead mais simples

- **Ficha do lead → Qualificação SDR**: abaixo do título da janela fica só o nome do cliente, e saiu o campo "Gravação da
  ligação". A gravação da ligação pelo botão Ligar entra sozinha.
- **Agendar reunião**: saíram o aviso do que falta e o "ganho do SDR". A regra continua: sem a qualificação e a ligação, a reunião
  não é agendada e a mensagem diz o que falta. No Escritório Best, o aviso da sala de reunião abre o Smart Room em uma nova aba.
- **Ficha do lead**: com a qualificação feita e sem gravação, o lápis em Qualificação SDR cola o link de uma ligação feita por fora.
- **Janelas**: a barra de rolagem aparece ao lado quando o conteúdo não cabe na tela, em todas as janelas do sistema.
- **Formulários**: o título fica perto do campo, em todas as telas e janelas.

## [2.0.0-alfa.130] — 28/12/2026 · Ajustes na ficha do lead

- **Ficha do lead → Registros**: "Tempo em cada etapa" fica ao lado de "Movimentações no card", no mesmo formato. Continua só para
  administradores.
- **Dados do potencial franqueado**: o SDR vem por último, depois do canal de origem (com os outros responsáveis logo abaixo, quando
  o lead já tem).

## [2.0.0-alfa.129] — 28/12/2026 · Cadência escolhida na base de leads

- **Bases de leads → Criar cards no Pipeline**: a cadência dos leads se escolhe aqui, com a padrão já marcada. Ela começa quando o
  SDR dá o play no card.
- Com uma cadência diferente da padrão, os passos dela são agendados no play, no lugar da T1. Ligação não conectada segue para o
  próximo passo, e os que sobram são encerrados quando o lead sai de Tentativa de contato.
- **Ficha do lead**: saiu "Aplicar outra cadência". Qualificação SDR e Agendamento de reunião mostram só "Aguardando", com o
  relógio, enquanto não há nada; o link de uma ligação feita por fora se cola no formulário da qualificação.

## [2.0.0-alfa.128] — 28/12/2026 · Card do pipeline alinhado

- **Pipelines**: nos cards, a foto e os ícones têm o mesmo tamanho e os textos começam na mesma coluna.

## [2.0.0-alfa.127] — 28/12/2026 · Card de Lead novo mais enxuto

- **Pipeline SDR**: o card de Lead novo mostra o nome do contato, o SDR e, por último, a base. O botão de play ficou menor.

## [2.0.0-alfa.126] — 28/12/2026 · Ver o sistema como outra pessoa

- **Usuários**: o ícone de olho abre o sistema como aquela pessoa vê, com o menu, as telas e os leads dela. Uma faixa fixa mostra
  quem está sendo visto e traz o botão para voltar à própria conta.
- É só visualização: nada é gravado e nenhuma ação sai no nome da pessoa.
- Só administradores usam. O admin master só pode ser visto por outro admin master.

## [2.0.0-alfa.125] — 28/12/2026 · Play no card de Lead novo

- **Pipeline SDR**: em Lead novo o card não abre mais. Ele mostra a base do lead e um botão de play, que leva para Tentativa de
  contato, cria a primeira atividade e vincula o lead ao SDR que clicou. A ficha abre a partir daí.
- O SDR passa a ver em Lead novo também os cards sem SDR, para dar o play. Os que já são de outro SDR continuam só com ele.
- Devolver cards para a base: o botão continua só para administradores e líderes, agora com teste que garante isso.

## [2.0.0-alfa.124] — 28/12/2026 · Novo lead sem telefone repetido

- **Novo lead** não aceita telefone que já está em uma base ou no pipeline: uma janela mostra o cadastro que existe, a base e a
  etapa dele. O formulário continua preenchido por baixo.
- **Origem** é obrigatória, em ordem alfabética, e já vem em Inseridos individualmente no sistema.
- **SDR responsável** lista só quem tem a função SDR em Usuários.
- **Pipeline SDR**: o card mostra a foto do SDR e a do closer, quando o lead já tem um. Saiu "Aguardando iniciar o contato" dos
  cards de Lead novo.
- Saiu a categoria (inbound ou outbound) do Novo lead e da ficha do lead: ela é da base, não do lead.

## [2.0.0-alfa.123] — 28/12/2026 · Ligar abre o resultado da ligação e já conta na meta

- Clicar em **Ligar** pelo Webphone abre junto a janela **Resultado da ligação**, com o andamento da chamada e o Desligar
  dentro dela. Não conectada pede o motivo: não atendeu, caixa postal, ocupado ou recusou, desligado ou fora de área.
  Quando a API4COM diz que ninguém atendeu, o motivo já vem marcado para conferir.
- O clique já vale como **ligação realizada** nas Metas e KPI's do SDR, no dia da chamada, uma vez por atividade. Sem o
  resultado, a atividade mostra **Ligação feita** e o botão **Registrar resultado**.
- Quem ligou registra o resultado mesmo quando a atividade é de outra pessoa.
- Closer e implantação ganharam o resultado **Não conectada**, com nova tentativa para o dia seguinte.

## [2.0.0-alfa.122] — 28/12/2026 · Comissão recebida preenchida no pagamento da nota

- Ao confirmar o **Pagamento realizado** da nota de faturamento, a **comissão recebida** das parcelas dela é preenchida com o
  valor provisionado. A que já foi digitada não muda.

## [2.0.0-alfa.121] — 28/12/2026 · Gravação exigida só sem ligação pela API4COM

- Para **agendar a reunião**, o link da gravação volta a ser exigido só quando o lead não tem ligação pela API4COM. A
  ligação atendida já vale, mesmo ainda em andamento (a gravação só chega depois de desligar).
- Gravação que ainda não chegou mostra **Gravação carregando**, e o link aparece sozinho, sem recarregar a página. Se a
  API4COM não mandar em 4 horas, a ficha avisa.

## [2.0.0-alfa.120] — 28/12/2026 · Pagamento realizado marca as parcelas como Pago

- Notas fiscais: ao pôr a nota de **faturamento do franqueado** em **Pagamento realizado**, um aviso mostra as parcelas da
  nota (as linhas **Confere** do Comparativo SplitC, do CNPJ dela). Ao confirmar, elas passam para **Pago** em Vendas.
- Cancelar não muda nada. Voltar a etapa da nota depois não desfaz o status das parcelas.

## [2.0.0-alfa.119] — 28/12/2026 · Franqueados nas janelas de pagamento

- Comparativo SplitC → **Janelas de pagamento mensal**: embaixo dos arquivos de cada mês, a lista dos franqueados que vieram
  nas planilhas, com a comissão de cada um em cada janela e o total no mês. Linha repetida em mais de um arquivo conta uma vez
  só, na janela do primeiro; linha sem unidade no sistema aparece à parte, para o total bater com os arquivos.

## [2.0.0-alfa.118] — 28/12/2026 · Ligação da API4COM dentro da atividade concluída

- **Atividade concluída** mostra a ligação feita nela: resultado, duração e **Ouvir gravação**. Vale também para a discada
  direto no Webphone: ela entra na atividade de ligação que a mesma pessoa concluiu em seguida, no mesmo dia.
- As linhas de ligação dos registros também ganharam o link da gravação.
- Saiu o botão obrigatório **Informar a gravação da ligação**. A gravação não é mais exigida para agendar a reunião (as
  respostas da qualificação continuam). O campo do link fica na qualificação, opcional, para ligação feita por fora.
- Gravação que fica pronta depois do fim da ligação entra na busca seguinte.

## [2.0.0-alfa.117] — 28/12/2026 · Arte de produtos e fornecedores

- Comissões → **Regra de comissões**: botão **Arte de produtos e fornecedores**, que baixa o arquivo.
- Comissões → **Configurações → Arte**: o administrador envia, troca ou exclui esse arquivo (PDF ou imagem, até 50 MB).

## [2.0.0-alfa.116] — 28/12/2026 · Valores para conferir na nota de royalties

- Ao registrar a **nota de royalties**, embaixo do valor aparecem a comissão total recebida, a comissão total líquida, a
  comissão do franqueado e os royalties.

## [2.0.0-alfa.115] — 28/12/2026 · Função Acelerador e espaço nas janelas

- Nova função **Acelerador** em Usuários, ao criar e ao editar uma pessoa. Começa só com os alertas; as outras telas se
  marcam em cada pessoa, em **Sessões liberadas**.
- Os botões das janelas ganham espaço do último campo. Em **Novo usuário**, o crachá de administrador fica alinhado à função.

## [2.0.0-alfa.114] — 28/12/2026 · Arquivos da janela se completam

- No Comparativo SplitC, os arquivos de uma janela somam: saiu o aviso "não veio em" das linhas que não estão no arquivo
  novo, ao adicionar e na análise do mês.

## [2.0.0-alfa.113] — 28/12/2026 · Janelas de pagamento no Comparativo SplitC

- "Registro mensal" virou **Janelas de pagamento mensal**: uma sanfona por mês, cada uma com 4 janelas (dias 15, 20, 25 e
  29, a excepcional) de até 4 arquivos.
- As planilhas de todas as janelas somam na mesma análise do mês. Uma linha só fica como "não veio" quando falta numa
  planilha nova da **mesma janela**.
- O administrador exclui **um arquivo só**: saem as linhas que só ele trouxe. "Substituir" troca só a janela.
- Planilha enviada antes das janelas aparece como **Sem janela definida**, para escolher a janela dela.

## [2.0.0-alfa.112] — 28/12/2026 · Botão Ligar para o SDR em todos os leads dele

- Na ficha do lead, o SDR vê **Ligar** em toda atividade de ligação dos leads dele, mesmo quando o responsável pela
  atividade é outra pessoa (antes só o responsável e o time de gestão viam). Concluir e editar seguem só com o responsável.
- Deploy mais leve no GitHub: os testes rodam uma vez, no Postgres, e a marca de versão sai no mesmo job da publicação.

## [2.0.0-alfa.111] — 23/12/2026 · COF maior na página do candidato

- **Computador**: depois de confirmar, a COF ocupa quase a tela toda (até 1560 px de largura; eram 960), com as miniaturas
  fechadas e a página na largura do visualizador.
- **Celular e iPad**: a tela mostra **Ler a COF** e **Baixar PDF** em botões grandes, e o documento abre em tela cheia no
  leitor do aparelho.
- Corrigido: em celular e iPad, abrir a página já contava como "COF visualizada". Agora só conta quando a pessoa toca em
  Ler ou Baixar.

## [2.0.0-alfa.110] — 23/12/2026 · Candidato volta a conseguir confirmar a COF

- Corrigido: ao clicar em confirmar o recebimento da COF, o candidato via "Bad Request: The referrer header is missing".
  O mesmo erro barrava o envio do **formulário de qualificação** e do **link de cadastro**, e impedia o registro de
  **link aberto** e de formulário aberto. Os links já mandados voltam a funcionar, sem precisar gerar de novo.
- Quem demora mais de 1 hora para preencher o formulário também não perde mais o envio.

## [2.0.0-alfa.109] — 23/12/2026 · Links do e-mail da COF atrás de texto e envio por e-mail preparado

- **E-mail da COF**: nenhum endereço aparece mais escrito. O link da COF sai como **Acessar a minha COF**, o do formulário
  como **Formulário de Qualificação do Franqueado** e a apresentação como **Apresentação da Best Franquias**, todos
  clicáveis. Vale para o Copiar e-mail, a prévia de Mensagens e o texto que já estava editado. Outro endereço solto no
  texto mostra só o site; para escolher o texto, escreva `[texto]({link})` na mensagem. O WhatsApp não muda.
- **Envio por e-mail pela caixa cof@bestfranquias.com.br** (Microsoft 365), pronto e **desligado**. Em Configurações → Dados
  e integrações → E-mail da COF, o admin master manda um teste para si e liga. Ligado, a COF do candidato e a janela COF
  gerada ganham o botão **Enviar por e-mail**, com o nome de quem enviou no fim; o histórico registra envio, reenvio e falha.

## [2.0.0-alfa.108] — 23/12/2026 · Duração das gravações do Teams

- O link da reunião gravada no **Teams** (SharePoint) também tem a duração lida ao colar: pelo servidor, se o link for
  aberto, ou pelo navegador de quem colou, se a pessoa estiver com a conta Microsoft aberta nele. Se nenhum dos dois
  conseguir, os minutos continuam obrigatórios.
- O link do SharePoint é guardado sem os trechos que não mudam o vídeo, e um link muito longo não é mais cortado ao colar.

## [2.0.0-alfa.107] — 23/12/2026 · Mensagens que somem e bolinha das opções

- As mensagens de erro e de aviso também somem sozinhas, depois de 8 segundos (mais, se o texto for longo). Com o mouse
  em cima, elas esperam.
- Corrigido: ao escolher uma opção de bolinha (como o Modelo, em Gerar COF), aparecia um contorno oval em volta dela.

## [2.0.0-alfa.106] — 23/12/2026 · Concluir atividade do SDR depois da reunião

- Corrigido: a atividade do SDR que continuava aberta depois da reunião realizada abria **Concluir atividade** sem nenhuma
  opção de resultado e não dava para concluir. Agora aparece **Atividade feita**, já marcada, e a etapa do lead não muda.

## [2.0.0-alfa.105] — 23/12/2026 · Duração da reunião obrigatória

- Na reunião online, se o sistema não ler a duração pelo link, informar os minutos passa a ser **obrigatório**.
- **Dei mole, não gravei** aparece também no campo do link da ficha, na reunião online e na presencial, e dispensa o link
  e a duração.

## [2.0.0-alfa.104] — 23/12/2026 · Reunião não gravada

- Em Status da reunião, a caixa **Dei mole, não gravei** dispensa o link, na reunião online e na presencial.
- O histórico do lead registra que a reunião não foi gravada, e a ficha mostra **Reunião não gravada**. O lápis ao lado
  abre o campo, se o link aparecer depois.

## [2.0.0-alfa.103] — 23/12/2026 · Janela Status da reunião e títulos da ficha

- **Registrar** fica embaixo, no centro da janela, e a observação ocupa a mesma largura do campo do link.
- Na ficha do lead, os títulos das seções ficaram sem os contadores ao lado (5/5, 1).
- Na reunião presencial, o **link do granola é obrigatório** para registrar Compareceu.
- Na reunião online, a duração e o campo de minutos só aparecem depois de informar o link.

## [2.0.0-alfa.102] — 23/12/2026 · Formato da reunião no card

- No card de Reunião agendada, o formato aparece só como **Online** ou **Presencial**, sem a palavra "Reunião".

## [2.0.0-alfa.101] — 23/12/2026 · Duração da reunião gravada

- Ao colar o **Link da reunião gravada**, o sistema descobre **quantos minutos a reunião durou**, mostra embaixo do campo e
  registra na reunião e no histórico do lead. Vale na ficha e em Status da reunião.
- Lê gravações do **Google Drive** (onde o Google Meet guarda; precisa estar compartilhada com qualquer pessoa que tenha o
  link), Loom, Vimeo, YouTube e links diretos do vídeo. Quando não dá para ler, aparece um campo para informar os minutos.
- Em Qualificação SDR, no lugar do link na caixa editável, **Gravação da ligação do SDR**: clicar abre em outra aba, e o
  lápis ao lado abre a janela para trocar o link. A duração muda junto com o link.
- Em Agendamento de reunião, o campo do link (gravação ou Granola) aparece direto, sem precisar abrir, e
  o formato fica pequeno em cima, ao lado do status: **Online** (na reunião agendada, clicar abre a sala) ou **Presencial**.

## [2.0.0-alfa.100] — 23/12/2026 · Nomes novos de etapas do Pipeline do Closer

- **COF enviada** passa a se chamar **COF (prazo 10 dias) + Qualificação**, e **Alinhamentos finais**, **Alinhamentos
  finais + Background check**: na coluna, na barra de etapas da ficha, nos registros e nos filtros. As etapas são as
  mesmas: os leads, o histórico e os números não mudam.
- Nome de etapa longo aparece inteiro, em duas linhas, na coluna e na barra de etapas.

## [2.0.0-alfa.99] — 23/12/2026 · COF enviada só com a COF gerada e atividade Enviar COF

- No Pipeline do Closer, o lead só passa para **COF enviada** depois de a **COF dele ser gerada**. Vale na barra de etapas
  da ficha e ao concluir uma atividade, e também não dá para pular direto para uma etapa seguinte. O sistema avisa e a
  seção COF da ficha já vem aberta com o botão **Gerar COF**.
- Ao registrar **Compareceu** para um lead sem COF gerada, o closer recebe na hora a atividade **Enviar COF**, com prazo de
  10 minutos. O botão dela abre o **Gerar COF** e, com a COF pronta, os links para enviar.
- Depois da data e hora da reunião, **Remarcar** e **Cancelar** somem da ficha: fica só **Status da reunião**.
- Em **Dados do potencial franqueado**, a foto do **SDR** e do **closer** aparece ao lado do nome.
- Quem já estava depois de COF enviada sem COF no sistema continua andando normalmente.

## [2.0.0-alfa.98] — 23/12/2026 · Link da reunião gravada na ficha e card sem o texto repetido

- Nos pipelines, sai o texto "Sem próximo passo" do card: o ícone de alerta no canto já mostra que falta atividade.
- Em **Agendamento de reunião**, a reunião online com Compareceu tem sempre o campo **Link da reunião gravada**, para
  informar ou trocar, também nas registradas antes sem o link. Na presencial continua o **Link do granola**, que cria o
  resumo em PDF.

## [2.0.0-alfa.97] — 22/12/2026 · Alerta no card e dados do lead só para leitura

- Nos pipelines, o card sem atividade agendada mostra um **ícone de alerta** no canto superior direito.
- Na ficha do lead, **Dados do potencial franqueado** fica só para leitura. O lápis no canto da seção abre os campos para
  editar, com Salvar dados e Cancelar.

## [2.0.0-alfa.96] — 22/12/2026 · Duração da gravação e seções que continuam abertas

- Ao colar o link em **Gravação da ligação**, o sistema lê o áudio e mostra a **duração da ligação** embaixo do campo e no
  resumo da qualificação. Links já salvos também mostram.
- Salvar algo na ficha do lead não fecha mais as seções: elas e a posição da tela continuam como estavam.

## [2.0.0-alfa.95] — 22/12/2026 · Gravação e resumo da reunião, COF em janela

- Em **Status da reunião**, ao marcar Compareceu na reunião online aparece o campo **Link da reunião gravada**, obrigatório.
- Na presencial aparece o campo **Link do granola**: o sistema lê as anotações da nota compartilhada e cria o **resumo da
  reunião** em PDF, no visual da Best.
- A gravação e o resumo ficam em Agendamento de reunião, na ficha. Se o Granola não abrir, o resultado é registrado do
  mesmo jeito e dá para informar o link de novo ali.
- Na ficha, "Nova COF" virou **Gerar COF** e abre numa janela. Depois de gerar, a mesma janela mostra os links e o botão do
  WhatsApp.
- A seção **Ligações** saiu da ficha do lead. As ligações continuam nos registros e na tela Ligações.

## [2.0.0-alfa.94] — 22/12/2026 · Gravação obrigatória, caixa da reunião e menu recolhido

- Para agendar a reunião e levar o card para **Reunião agendada**, é preciso ter a qualificação completa **e a gravação da
  ligação**. O campo também fica na janela da qualificação. Ligação feita pelo BestPipe com gravação já vale.
- Agendamento de reunião, na ficha: data, closer e formato em linhas iguais e botões na mesma medida. "Registrar o que
  aconteceu" virou **Status da reunião**, sem fundo; no lugar de "Entrar na sala", um ícone ao lado de Reunião online abre a
  sala em nova aba.
- Botão ao lado do logo para **recolher o menu**: ficam só os ícones, e o mesmo botão abre de novo.
- O resumo da qualificação não mostra mais "5 de 5 respostas".

## [2.0.0-alfa.93] — 22/12/2026 · Confirmação da reunião por link

- A mensagem da atividade **Confirmar presença na reunião** leva um link só daquela reunião: "Clique no link ao lado para
  confirmar e manter a agenda com (nome do closer)". O texto se edita em Mensagens, com a variável `link_confirmacao`.
- Ao abrir, o potencial franqueado vê **Reunião confirmada!**, com a foto e o nome do closer, data, horário, formato, local
  e, na online, o botão para entrar na sala.
- A atividade da reunião mostra **Aguardando confirmação** ou **Confirmada**, na ficha e em Atividades. Remarcada, a nova
  reunião tem outro link e volta a aguardar.
- Com a confirmação, a atividade Confirmar presença é concluída sozinha e o registro fica no histórico. Concluir essa
  atividade à mão como presença confirmada também muda o status.
- A prévia automática do WhatsApp e a página aberta por alguém logado no BestPipe não confirmam a reunião.

## [2.0.0-alfa.92] — 22/12/2026 · Cancelar reunião e Pipeline Closer só com reunião de verdade

- Ficha → Agendamento de reunião: ao lado de **Remarcar** (antes Remarcar reunião), o botão **Cancelar**. Ele registra o
  **no-show do potencial franqueado** sem marcar outra reunião, cancela a atividade da reunião e a confirmação de presença,
  tira o lead do Pipeline Closer e devolve para o SDR, em Reagendar. O motivo é opcional e fica nos registros.
- **Pipeline Closer**: em Reunião agendada só aparece o lead com a atividade da reunião em aberto (ou com a reunião já
  realizada, até o closer mover o card).
- Marcar **Perdido** em Reunião agendada já cancelava a reunião e a atividade dela; agora a janela avisa.
- A atividade da reunião não pode mais ser excluída nem reagendada sozinha, sem a reunião.

## [2.0.0-alfa.91] — 22/12/2026 · Remarcar reunião

- Ficha → Agendamento de reunião: botão **Remarcar reunião**, ao lado de Entrar na sala, para o SDR do lead, o closer da
  reunião e a liderança. Ele abre a janela com os dados da nova reunião.
- Ao confirmar, a reunião antiga fica marcada como **No-show do potencial franqueado**, a atividade dela é cancelada com
  essa classificação e nasce a atividade **Remarcação de reunião (1)** (2, 3… nas seguintes), com a confirmação de
  presença do SDR. O lead continua em Reunião agendada.
- Atividade da reunião: **Qualificação SDR** e **Abrir link da reunião** com fundo preenchido, porque já estão prontos (o mesmo
  em Entrar na sala).
- Reuniões encerradas não mostram mais o botão Entrar na sala.

## [2.0.0-alfa.90] — 22/12/2026 · Resumo da qualificação e lista de pessoas com foto

- **Resumo da qualificação** com a identidade da Best: foto e nome de quem fez a ligação, data, duração da ligação e o
  botão **Ouvir gravação**; as respostas de sim ou não em destaque e as demais em blocos de leitura. A duração vem da
  ligação registrada no BestPipe; a gravação, do link preenchido na ficha ou, sem ele, da própria ligação.
- **Agendar reunião**: a lista de closers mostra **só quem tem a função Closer** em Usuários. Antes, sem nenhum closer
  cadastrado, apareciam todos os usuários. Se não houver nenhum, a janela explica o que fazer.
- As **listas de pessoas** (closer, SDR, responsável, implantador, consultor e os filtros por pessoa) seguem o visual do
  sistema, com a foto redonda ao lado do nome.
- Ficha → Agendamento de reunião: o tipo (**Reunião online** ou **presencial**, com o local) ganhou destaque; saíram a
  etiqueta Agendada e a frase sobre quem registra o resultado. Depois da reunião, a etiqueta mostra o que aconteceu.

## [2.0.0-alfa.89] — 22/12/2026 · Janelas não fecham sozinhas e mostram o erro dentro delas

- Em todas as janelas do sistema, quando algo é recusado (telefone inválido, horário fora da operação, planilha errada…),
  o **aviso aparece dentro da própria janela**, acima dos botões, e tudo o que foi preenchido continua lá. Antes a janela
  fechava, o aviso saía na tela de trás e os dados se perdiam.
- **Clicar fora não fecha mais** a janela: ela só sai pelo X, pelo Cancelar, pela tecla Esc ou ao concluir.
- Sem internet, a janela também continua aberta e avisa.
- Comissões: a janela já não fechava ao clicar fora; agora o erro ao salvar também aparece dentro dela.

## [2.0.0-alfa.88] — 22/12/2026 · Card do Pipeline Closer com fotos e o tipo da reunião

- Cards do Pipeline Closer: a **foto do SDR e a do closer** no lugar dos ícones, com o papel escrito antes do nome.
- Na etapa Reunião agendada, o card diz se a reunião é **online ou presencial** (no Pipeline Closer e no Pipeline SDR).

## [2.0.0-alfa.87] — 22/12/2026 · Mensagem aguardando resposta e Ganho só na Assinatura e pagamento

- O botão WhatsApp das atividades se chama **Enviar mensagem** (mesmo ícone).
- Ao enviar (ou copiar) a mensagem, a atividade ganha o status **Aguardando resposta**, com o prazo de 2 dias úteis e a
  explicação ao lado. Se o cliente responder, a pessoa muda para **Respondido**: o prazo deixa de valer e a atividade
  segue aberta para receber o resultado. O histórico guarda o envio, o prazo e a resposta.
- Sem resposta no prazo, o lead que está na **prospecção do SDR** vai sozinho para **Perdido**, com o motivo "Não atende
  / sem retorno" (até aqui isso só valia para a mensagem liberada depois da T2). Com reunião marcada, com o closer ou no
  onboarding, o status e o prazo aparecem, mas o lead não é perdido sozinho.
- Enquanto aguarda, a atividade não pode ser reagendada nem reenviada. Mensagens enviadas antes desta versão não mudam.
- Pipeline Closer: a etapa Assinatura se chama **Assinatura e pagamento**, e o botão **Ganho** só aparece nela. O lead
  também não vai para Ganho a partir de outra etapa.

## [2.0.0-alfa.86] — 22/12/2026 · Trocar o SDR ou o closer leva as atividades junto

- Ao trocar o **SDR** ou o **closer** de um lead (na ficha ou direcionando vários de uma vez), as atividades em aberto do
  responsável antigo passam para o novo, que já consegue concluí-las. Antes só a reunião agendada acompanhava o closer, e
  isso só valia por inteiro no onboarding. O registro da troca diz quantas passaram.
- As atividades que estão com outra pessoa do lead não mudam, nem as já concluídas. Quem é SDR e closer do mesmo lead só
  entrega as do papel trocado.
- Sem ninguém no lugar ("Ninguém"), as atividades ficam sem responsável e passam para quem assumir o papel depois.

## [2.0.0-alfa.85] — 22/12/2026 · Calendário próprio com Confirmar e o que o SDR vê na ficha

- **Data e hora** (agendar reunião, atividades, próximo passo e alterar data): calendário do sistema no lugar do seletor
  do navegador, nos modos diurno e noturno. Tem o mês, os horários de 30 em 30 minutos, um campo para digitar qualquer
  horário, os atalhos Hoje e Amanhã, a data escolhida por extenso e o botão **Confirmar**, que grava e fecha. Cancelar,
  Esc ou clicar fora fecham sem mudar. No celular continua o seletor do aparelho.
- **Pipeline SDR**: na ficha e em Atividades, a atividade da reunião não tem mais a bolinha de concluir, e o registro do
  resultado (caixa da reunião e aviso "já começou") sai de lá, também para líder e admin. O resultado é registrado pelo
  Pipeline Closer.
- Atividade de **outro responsável** aparece sem a bolinha para quem não pode concluir. A regra não mudou: conclui o
  responsável por ela, um líder ou um admin (o servidor já recusava os demais).
- **Tempo em cada etapa** saiu do Foco, foi para o topo dos Registros e só aparece para administradores (antes, líderes
  também viam).

## [2.0.0-alfa.84] — 22/12/2026 · Atividade do Foco: editar no canto e botões à direita

- Na ficha do lead, o lápis de **editar** a atividade fica no canto superior direito do card, e os botões de ação
  (qualificação, agendar, WhatsApp, Ligar…) ficam sempre alinhados à direita, também quando descem para a linha de baixo.
- **Agendar reunião** presencial no Escritório Best mostra o aviso "Atenção: Você precisa agendar a sala de reuniões no
  sistema corporativo".

## [2.0.0-alfa.83] — 22/12/2026 · Importar contatos também dentro de cada base

- Em **Bases de leads**, o botão "+ Cadastrar" passou a se chamar **Importar contatos**. As opções são as mesmas (Lead
  individualmente e Importar base).
- O botão também aparece **dentro de cada base**, com Lead individualmente e Importar planilha. Aberto de lá, a base já
  vem escolhida e não muda: o lead ou os contatos da planilha entram direto nela. Quem só visualiza não vê o botão.

## [2.0.0-alfa.82] - 22/12/2026 · Ligações pela API4COM

- **Tela Ligações** (menu Comercial): cada pessoa conecta a própria API4COM com um token criado no portal dela. O ramal é
  encontrado sozinho, e o token fica criptografado e não volta para a tela.
- **Botão Ligar** (atividades e ficha do lead): liga pelo Webphone, mostra a chamada em andamento (chamando, em ligação,
  encerrada), deixa desligar e, no fim, abre o registro do resultado da atividade. Quem não conectou continua com o
  discador do aparelho.
- **Registro automático no lead**: cada ligação entra na ficha com data, resultado, duração e gravação, e nos registros.
  As discadas direto no Webphone e as recebidas também entram, pelo telefone do lead, alguns minutos depois.
- **Ligações sem lead**: telefone que não é de nenhum lead fica numa lista, para vincular ou marcar "Não é lead". Ao
  cadastrar o lead, a ligação entra nele sozinha.
- **Números por pessoa** (hoje, 7 dias, mês, 30 dias): feitas, atendidas, taxa, tempo falado, média, leads e recebidas. O
  SDR vê os próprios; líder e administrador veem os do time.
- Nada mudou no que vem do Pipedrive.

## [2.0.0-alfa.81] — 22/12/2026 · Closer registra a reunião antes do horário

- O **closer** já pode registrar o resultado da reunião (Compareceu, Não compareceu, No-show do closer) **antes do
  horário** marcado, pelo check da atividade da reunião no Foco, pela caixa da reunião na ficha ou em Concluir
  atividade: o potencial franqueado pode remarcar direto com ele. Antes, só depois do horário de início.
- Continua igual: só o closer da reunião (ou líder e admin) registra; "Não compareceu" devolve o lead ao SDR em
  Reagendar e encerra a confirmação de presença. O aviso "A reunião já começou. Registre o que aconteceu" segue
  aparecendo só depois do horário.

## [2.0.0-alfa.80] — 22/12/2026 · Reunião de apresentação com a qualificação do SDR e o local

- Na ficha do lead, a atividade da **reunião de apresentação** (no Foco) traz sempre, para quem abrir a ficha:
  - o botão **Qualificação SDR**, que abre as respostas da qualificação feita pelo SDR;
  - reunião online: o botão com a câmera **Abrir link da reunião**, que abre a sala numa aba nova;
  - reunião em outro local: só o nome do local (sem link);
  - reunião no escritório: "Escritório da Best", com o andar e a sala.

## [2.0.0-alfa.79] — 22/12/2026 · WhatsApp abre no app do computador

- **Enviar pelo WhatsApp** (atividades, ficha do lead e COF): no computador, o botão abre o app do WhatsApp instalado,
  já na conversa do contato e com a mensagem escrita, em vez de abrir uma aba nova pedindo para conectar o WhatsApp
  Web. O envio continua registrado no lead logo em seguida.
- Quem não tem o app escolhe **Abrir no → WhatsApp Web** na janela do envio (fica salvo no navegador). No WhatsApp Web,
  a conversa abre direto, sempre na mesma aba. No celular nada muda: o link já abre o app.

## [2.0.0-alfa.78] — 22/12/2026 · Data antes do título nas atividades e confirmação de presença mais simples

- **Atividades** (lista): a data e o horário vêm antes do título, num selo com relógio (vermelho quando atrasada,
  amarelo quando é hoje), em vez de ficar escondidos no canto direito.
- **Botão WhatsApp**: ao passar o mouse, fica verde cheio com o texto e o ícone brancos (antes o texto ficava roxo
  sobre o verde).
- **Confirmar presença na reunião**: saiu o resultado "Número inválido / não é a pessoa". "Pediu para reagendar" e
  "Sem interesse" agora dizem "Move automaticamente para "Reagendar" e volta para o SDR": os dois cancelam a reunião e
  devolvem o lead ao SDR em Reagendar (sem interesse deixou de ir para Perdido), com a próxima ligação para o SDR.
- **Concluir atividade**: saiu o aviso "Sem próximo passo: a reunião cria as atividades do closer e a confirmação de
  presença". Ficam só os avisos de quando o lead sai do funil ou passa para o onboarding/Ongoing.

## [2.0.0-alfa.77] — 22/12/2026 · COF sem lead vira card direto em COF enviada

- **Gerar COF → Sem vincular a um lead** agora cria o card do candidato direto em **COF enviada** no Pipeline do
  Closer, para quem o time já qualificou e apresentou o projeto ao vivo (sem SDR, qualificação nem agendamento). O
  card nasce com o nome, telefone e e-mail da COF, quem gerou a COF como closer, sem SDR, origem "Contato direto
  (COF)", na base **Inseridos individualmente no sistema**, com a COF vinculada e a atividade do closer "Prazo da COF:
  verificar liberação para CFE" (10 dias, como depois de uma reunião realizada). A tela da COF avisa isso antes de
  gerar, e a opção do menu diz "o card nasce direto em COF enviada".
- O closer já move esse card no funil de vendas (Apto para CFE, Ganho, Perda…) sem registrar reunião: a coluna nova
  `v2_lead.entrada` = "cof" marca o card que entrou assim. Ele não aparece no Pipeline SDR e não conta como ganho de
  SDR.
- Se o telefone já é de um lead, nenhum card novo é criado: a COF fica vinculada a esse lead e o aviso diz qual.
- Só vale daqui para a frente (as COFs sem lead já geradas não mudam) e só para COF gerada de verdade: a prévia de
  antes da virada não cria nada.

## [2.0.0-alfa.76] — 22/12/2026 · Comissões no visual do BestPipe e e-mail da COF copiado com o visual

- **Comissões** (Ongoing → Comissões) redesenhada no visual do BestPipe. As regras, as contas e os dados não mudam:
  - as telas (Visão geral, Vendas, Regra de comissões, Simulador, Comparativo SplitC, Notas fiscais, Franquias, Ranking e
    Configurações) ficam no menu lateral, embaixo de Comissões. No celular, também numa faixa no topo;
  - sem o quadro com borda em volta: a tela ocupa a página toda, com os títulos, cartões, números, abas, botões e tabelas
    do BestPipe. Uma janela aberta escurece também o menu e o topo;
  - modo noturno em todas as telas e janelas. PDFs e impressão saem sempre em papel claro;
  - **Vendas**: em telas de notebook, cada venda ocupa duas linhas em vez de a tabela rolar para o lado.
- **E-mail da COF** (botão Copiar e-mail): a mensagem chega ao Outlook e ao Gmail com fonte, espaço entre os parágrafos e
  links como na prévia de Mensagens. Antes ia sem visual e cada programa aplicava o dele. Se o navegador recusar a cópia
  com visual, o sistema tenta de outro jeito e, em último caso, avisa "Copiado sem formatação", com os endereços dos links.
- **Página da COF**: "Ver o e-mail" mostra o texto pronto do candidato e tem o botão Copiar assunto.

## [2.0.0-alfa.75] — 22/12/2026 · Das Bases de leads para o Pipeline SDR

- **Contato já trabalhado = já tem card no Pipeline**, pelo telefone (ou pelo próprio contato). Na tela da base, o
  quadro **Trabalhado** passa a contar isso ("N de T contatos já têm card no Pipeline · X sem card"); na tabela, o
  contato com card ganha a etiqueta **No Pipeline**, que abre o card; na lista de bases, cada base mostra a barra **No
  Pipeline**. O sistema atual (1.x) continua com a contagem de antes.
- **Criar cards no Pipeline** (no lugar de Subir atividade, na tela da base; só líder e admin) abre uma janela com:
  - **DDD**: os DDDs dos contatos sem card, com quantos tem em cada; nenhum marcado = todos;
  - **quantos leads** viram card, até o total disponível (botão Todos);
  - **já distribuir para os SDRs?** Não: os cards ficam em Lead novo sem SDR. Sim: cada SDR com o campo de quantos
    recebe (Dividir igualmente); a soma tem de ser igual ao total, senão o botão não libera (e o servidor recusa).
  - **Transferir para o Pipeline** cria os cards em Lead novo com nome, telefone e e-mail do contato. Vão primeiro os
    contatos A da pirâmide da base, depois B e C; repartidos, os SDRs recebem um de cada vez, para todos ficarem com
    leads do topo. Contato que já tem card nunca vira um segundo card.
- **Pipeline SDR**: os cards sem SDR aparecem em Lead novo (o filtro de SDR ganha a opção **Sem SDR**). No título de
  Lead novo, o líder ou admin liga a seleção, marca os cards (ou Marcar todos) e usa **Devolver para a base**: o card
  é desfeito e o contato volta a ficar só na base, disponível de novo. Só volta o card que veio de uma base e ainda não
  teve nada feito (atividade, anotação, reunião, arquivo, COF ou mudança de etapa); os outros ficam e o aviso diz
  quantos.
- Os dados das bases (tabelas do sistema atual) só são lidos: os cards são leads novos do CRM da 2.0.

## [2.0.0-alfa.74] — 22/12/2026 · Reunião realizada é o ganho do SDR, ficha do lead mais limpa e Liderança

- **Pipeline SDR**: nova coluna **Reunião realizada**, entre Reunião agendada e Perdido. Ela é o ganho do SDR (antes o
  ganho era a reunião agendada). O lead só vai para lá quando o closer registra que o potencial franqueado compareceu;
  nem o SDR nem ninguém leva o card para lá à mão, e de lá ele não sai pelo funil de prospecção. A marca "Ganho do SDR"
  no registro passa para esse momento. Os leads que já tinham reunião com comparecimento vão para a coluna nova
  (migração 23). Na barra de etapas da ficha, a ordem segue a do quadro (Reagendar antes de Reunião agendada).
- **Ficha do lead**:
  - sem a troca de funil no topo (Prospecção · … / Vendas · …): o funil é o do menu lateral;
  - sem a linha "Lead # · categoria · origem · desde" embaixo do nome; o # do lead fica no registro "Lead criado";
  - na coluna da esquerda, o título de cada campo fica colado no próprio campo, com o espaço maior entre um campo e
    outro;
  - **Ver qualificação** abre as respostas só para leitura; o formulário aparece ao clicar em **Editar**. "Qualificação
    feita", na atividade, abre do mesmo jeito; Iniciar e Continuar qualificação abrem direto o formulário;
  - **Agendamento de reunião**: sem o texto sobre Reagendar/Perdido, com a foto e o nome do closer e o botão **Entrar
    na sala** (ícone de câmera), que abre o link da reunião em outra aba;
  - a seção **COF** não aparece no funil do SDR;
  - o botão **WhatsApp** das atividades tem a borda no mesmo verde do texto.
- **Gestão à Vista** passa a se chamar **Liderança** (área do menu, telas e avisos de metas).
## [2.0.0-alfa.73] — 22/12/2026 · Comissões, fase 5: a virada pronta para ligar

- **Virada** em Configurações → Dados e integrações → Comissões (só o admin master): lista do que falta, cópia final e
  liga só se tudo bater. Dá para desligar no mesmo lugar.
- **Franqueados mantêm a senha**: ela vem na cópia final, ainda codificada, e ninguém precisa trocar nada.
- **Nenhuma venda se perde no meio**: o BestPipe só liga depois que o endereço antigo parou de gravar no sistema antigo.
  Nesses minutos ele mostra "em atualização".
- **Conferir arquivos no R2** também testa se a chave grava e se arquivos acima de 4 MB podem subir.

## [2.0.0-alfa.72] — 22/12/2026 · Closer com foto, COF sem lead, dados da pessoa e sessões por área

- **Pipeline SDR**: o card em Reunião agendada mostra a foto do closer ao lado do nome (também no funil de
  onboarding).
- **Confirmar presença na reunião** é só por WhatsApp: a atividade nasce como WhatsApp e não tem mais o botão Ligar
  (nem nas confirmações que já existiam como Ligação + WhatsApp).
- **+ Gerar COF** abre duas opções: Vincular a um lead (um lead do pipeline do closer, como antes) ou Sem vincular a um
  lead (dados do candidato preenchidos à mão, sem precisar de card nas esteiras).
- **Usuários**: nos três pontinhos, o admin edita a foto (com o recorte redondo), o nome, o e-mail de login e o
  telefone da pessoa. O telefone fica na tabela nova `v2_user_profile` (migração 22); a tabela de usuários do sistema
  atual não muda.
- **Sessões liberadas** em faixas por área, com as sessões em duas colunas (sem o espaço vazio ao lado das áreas
  curtas); SDR e Closer ganham título na linha inteira e as telas de dentro dizem onde ficam (Envios · em Bases de
  leads).
- **Gerar contrato e aditivo**: a lista de candidatos fica em colunas alinhadas (nome, modelo, closer com foto e nome,
  formulário), sem o e-mail e a data da COF. O closer é o do lead da COF; sem lead, quem enviou a COF.

## [2.0.0-alfa.71] — 22/12/2026 · Comissões, fase 4: franqueado e link de venda, fechados até a virada

- **Franqueado com conta própria, fora do BestPipe**: vai continuar no endereço de sempre, que na virada passa a ler os
  dados daqui. Só alcança a própria unidade, e nada do BestPipe abre para ele.
- **Link de venda** e **anexo da nota** com as mesmas regras do sistema atual.
- **Acessos**: o cadastro de franqueado em Comissões → Configurações volta a funcionar, com senha definida pelo
  administrador. Administrador e operador seguem com o login do BestPipe.
- Nada muda por enquanto: até a virada, o franqueado usa o sistema atual e este caminho fica fechado.

## [2.0.0-alfa.70] — 22/12/2026 · Agendar reunião sem o aviso do card

- A janela **Agendar reunião** da ficha do lead não mostra mais o aviso "O card aparece também em Reunião agendada no
  funil de vendas do closer…".

## [2.0.0-alfa.69] - 22/12/2026 · Onboarding: prazo total de 30 dias corridos

- O prazo total volta a ser de **30 dias corridos** a partir do início do onboarding, em 4 semanas. As etapas continuam
  pulando fins de semana e feriados.

## [2.0.0-alfa.68] — 22/12/2026 · Ficha do lead: qualificação feita, local da reunião e pipeline mantido

- **Qualificação feita** na atividade em que a qualificação foi preenchida (com check; abre a qualificação). Em outra
  atividade, Continuar qualificação enquanto faltar resposta. Na barra lateral, só o botão Ver qualificação (sem o
  texto de quantas respostas, quem e quando).
- **Janela da qualificação**: os botões ganharam espaço e o "(opcional)" fica ao lado do título do campo.
- **Reunião presencial com o local** (coluna nova `v2_meeting.place`): Escritório Best (andar 29 ou 30 e o número da
  sala) ou Outro (nome e endereço do local). Vale para Agendar reunião e para Concluir atividade → reunião agendada; o
  local aparece na reunião da ficha, nas reuniões do dia em Atividades e no registro. Na ficha, o link da sala também
  passou a sumir na reunião presencial.
- **Concluir atividade**: sem a mensagem "A reunião cria a videoconferência…".
- **Janela aberta**: a tela de trás não rola mais; a rolagem é sempre da janela, mesmo com o cursor fora dela.
- **Pipeline mantido**: a ficha do lead fica no pipeline em que foi aberta. Ao agendar a reunião pelo Pipeline SDR,
  continua no Pipeline SDR, com o lead em Reunião agendada (antes ia para o funil de vendas). O menu e o botão de
  fechar seguem o pipeline mostrado; a ficha aberta pelas Atividades do SDR ou do Closer abre no pipeline dele.

## [2.0.0-alfa.67] — 22/12/2026 · Comissões, fase 3: gravação travada até a virada, e ícone novo da aba

- **Comissões já sabe gravar**: vendas, parcelas, notas, SplitC, análises, unidades, fornecedores, acessos e
  configurações, com as mesmas regras do sistema atual. Fica travado até a virada: o sistema atual continua valendo.
- **Testar gravação** (Configurações → Dados e integrações, só o admin master): grava de verdade nas telas de comissões e,
  ao encerrar, tudo volta a ser igual ao sistema atual.
- O PDF de solicitação de pagamento funciona no teste, com o link da nota abrindo sem login.
- **Ícone da aba do navegador**: "b" branco sobre o roxo da marca, nítido também no modo escuro.

## [2.0.0-alfa.66] - 22/12/2026 · Onboarding: 30 dias úteis sem feriados e etapas em barra

- **Prazo de 30 dias úteis**, contados do início do onboarding: pula fins de semana e feriados. Os feriados nacionais
  já contam; feriado da cidade, emenda e recesso saem da lista Dias úteis e feriados, em Metas. Mudou a lista, os
  cronogramas se recalculam. A contagem (dias úteis ou corridos) se escolhe no modelo e em cada cronograma.
- **Etapas em barra** no Gantt, do começo ao prazo: cor forte no que já passou, clara no que falta e tracejado vermelho
  do prazo até hoje no que atrasou. O começo é o dia seguinte ao da etapa de que ela depende ou o início da semana, e
  pode ser mudado em cada etapa.
- **Cadastro do e-mail, filial e sigla única do DP** foi para a semana 1, em até 3 dias úteis depois do formulário
  inicial, e não espera mais a abertura do CNPJ. Vale para o modelo e para os cronogramas em que ninguém mudou a etapa.

## [2.0.0-alfa.65] — 22/12/2026 · Ações do SDR dentro da atividade e retorno numerado

- **Iniciar qualificação** e **Agendar reunião** saíram da barra lateral da ficha do lead e ficam nos botões da
  atividade do SDR (em Foco). O registro guarda em qual atividade a qualificação foi salva ou a reunião foi agendada
  (coluna nova `v2_lead_event.activity_id`), para a métrica de em qual atividade essas ações mais acontecem. O
  agendamento feito ao concluir a atividade (Conectada · reunião agendada) também guarda a atividade.
- Na barra lateral, a Qualificação SDR mostra só o resumo (e Ver qualificação) depois de preenchida, e o Agendamento
  de reunião abre só quando já há reunião.
- **Retorno de contato numerado**: cada retorno agendado ganha o número dele — Retorno de contato (1), (2)…

## [2.0.0-alfa.64] — 22/12/2026 · Ficha do lead: ajustes do SDR

- **Barra de etapas** sem o tempo em cada etapa. O tempo continua registrado e aparece em Tempo em cada etapa.
- **Qualificação SDR** sem o texto de explicação; fica só o botão Preencher qualificação.
- As **seções da esquerda** (Dados, Qualificação, Agendamento…) podem ficar abertas juntas: abrir uma não fecha as
  outras.
- **Agendamento de reunião** sem o texto "Nenhuma reunião agendada ainda".
- **COF** não aparece no funil do SDR (é do closer); só aparece quando o lead já tem COF ou está no pipeline do
  closer.
- **Foco**: a atividade em destaque ganha o botão **Iniciar qualificação** enquanto a qualificação não foi
  preenchida, e o responsável aparece com a foto redondinha no lugar do bonequinho.
- **Tipo de atividade**: Ligação + WhatsApp não quebra mais a linha e ganhou um ícone próprio (balão de conversa
  com o telefone dentro).
- **Editar ou reagendar atividade**: o aviso de horário de operação e os botões ganharam espaço.
- **Concluir atividade**: "pediu para ligar depois" virou "pediu para retornar contato" e o campo Observação saiu.

## [2.0.0-alfa.63] - 22/12/2026 · Onboarding: o modelo da Best Franquias, dias úteis e subtarefas

- **Modelo de onboarding para franqueados**, copiado do Pipedrive: 29 etapas em 4 semanas, com prazos, dependências,
  descrições e as 11 subtarefas do evento inaugural. Vira o padrão no lugar do modelo sugerido na alfa.61. Os
  cronogramas em que ninguém mexeu passam para ele; os já trabalhados ficam como estão.
- **Dias úteis**: o modelo pode pular fins de semana. As datas do franqueado saem do início dele, e mudar o início ou
  empurrar um prazo continua pulando sábado e domingo. No modelo, os prazos são "+N dias", como no Pipedrive.
- **Subtarefas** em qualquer etapa, com a contagem no cronograma. **Início** da etapa virou opcional.
- **Janela da etapa**: a descrição aparece inteira, com os links clicáveis; os campos ficam em Editar etapa.
- No Gantt, as setas das dependências ficam discretas e as da etapa apontada ganham destaque.

## [2.0.0-alfa.62] — 22/12/2026 · Anotação sem campo de data

- Na ficha do lead, **Salvar anotação** não tem mais o campo de data e hora (aparecia para o admin master): a
  anotação leva a data e a hora em que foi registrada. Se precisar, o master ainda corrige a data depois, em
  Alterar data no próprio registro.
## [2.0.0-alfa.61] - 22/12/2026 · Onboarding: painel de implantação, cronograma e modelos

- **Painel de implantação**, primeira página do Onboarding: Kanban de Semana 1 a 4, um card por franqueado, com
  unidade, closer, implantador, datas, % concluído e atraso. Dá para arrastar ou escolher a semana no card. O Funil de
  onboarding continua.
- **Cronograma de implantação** no perfil do franqueado: Gantt com os 30 dias na tela, a linha de hoje e as visões de
  14 e 7 dias. O Ganho do closer cria o cronograma pelo modelo padrão; quem já estava em onboarding também recebe um.
- **Etapa** abre numa janela com descrição, semana, prazo, responsável, dependências e anotações. Ao mudar o prazo, as
  etapas que dependem dela podem andar junto.
- **Unidade do franqueado** no perfil (unidade, CNPJ, cidade, custos). Closer e onboarding veem o mesmo registro,
  inclusive as anotações das etapas; o closer não mexe no cronograma.
- **Modelos de cronograma**: criar, copiar, editar e escolher o padrão. Mudar um modelo vale para os próximos.

## [2.0.0-alfa.60] — 22/12/2026 · Bases de leads: + Cadastrar (lead individualmente ou importar base)

- O botão **Nova base ou importar** virou **+ Cadastrar**, com duas opções, cada uma numa janela:
  - **Lead individualmente**: o mesmo formulário do Novo lead; ao salvar, volta para Bases de leads.
  - **Importar base**: botão para baixar a planilha base padrão (Nome completo, Telefone e E-mail), o campo para
    anexar a planilha e a base que recebe os contatos, em ordem alfabética, ou "+ Criar nova base" com o nome. A
    importação é a mesma de antes (tratamento dos dados, telefones repetidos ignorados e o resumo no fim).
- O menu do botão fecha ao escolher uma opção, ao clicar fora ou com Esc. Quem só visualiza Bases de leads não vê o
  botão.

## [2.0.0-alfa.59] — 22/12/2026 · Excluir lead inserido individualmente

- Em **Bases de leads → Inseridos individualmente no sistema**, cada lead tem o botão de excluir (com confirmação).
  Só sai o lead que ainda não andou: parado em Lead novo, sem atividade, reunião, registro de contato, arquivo nem
  COF. Os outros mostram um cadeado com o motivo, e o servidor recusa. Quem só visualiza Bases de leads não vê o botão.
- **Telefone digitado** (Novo lead e edição do lead): depois do DDD não pode vir 0 nem 1, e com 11 dígitos o número
  começa com 9. Antes passava, por exemplo, (21) 09790-7097.
## [2.0.0-alfa.58] — 22/12/2026 · Comissões, fase 2: as telas dentro do BestPipe, só consulta

- **Ongoing → Comissões** abre as telas do sistema de comissões: painel, vendas, regras, simulador, comparativo SplitC,
  notas, franquias, ranking e configurações, com os dados da última cópia. Para alterar, continua valendo o sistema atual.
- Entra quem já é administrador ou operador lá, com o mesmo e-mail, e o admin master. A função Gestor sozinha não abre.
  Nenhum franqueado tem acesso.
- As leituras foram comparadas com as do sistema atual, com os mesmos dados de teste, e deram iguais.

## [2.0.0-alfa.57] — 22/12/2026 · Sai a tela Leads

- A tela **Leads** deixou de existir. O endereço antigo leva ao lugar certo: ao pipeline do funil (com a etapa pedida
  aberta inteira) ou à tela dos inseridos individualmente.
- **Inseridos individualmente no sistema** ganhou tela própria, aberta pelo quadro deles em Bases de leads: busca por
  nome ou telefone, a mesma tabela (etapa, responsável, tempo na etapa e próximo passo) e o botão Novo lead. No menu,
  acende Bases de leads.
- **Ver todos**, na coluna cheia de um pipeline (SDR, closer ou onboarding), abre a etapa inteira no próprio pipeline,
  mantendo a busca e o responsável escolhidos.
## [2.0.0-alfa.56] — 22/12/2026 · Comissões, fase 1: trazer os dados do sistema de comissões

Começo da vinda do sistema de comissões para dentro do BestPipe (plano em `docs/comissoes-integracao.md`). O sistema
atual continua valendo e não muda. Nenhum franqueado tem acesso pelo BestPipe.

- **Configurações → Dados e integrações → Comissões** (só o admin master): **Trazer os dados** copia unidades, vendas,
  parcelas, notas, SplitC, fornecedores e o resto do cadastro. Pode repetir: a cópia fica igual ao sistema de lá,
  inclusive no que foi excluído. Senhas não vêm.
- **Conferência ao centavo**: vendas, parcelas e notas são somadas nos dois bancos, por unidade e mês, e o quadro lista
  o que não bater. Também avisa quando o sistema de lá ganha um dado novo que a cópia ainda não traz.
- **Conferir arquivos no R2**: apólices, notas e planilhas existem no bucket e têm o tamanho certo.

## [2.0.0-alfa.55] — 22/12/2026 · Novo lead: máscara de telefone, nome do SDR e origem pelas bases

- **Telefone** do Novo lead (e da edição do lead) aceita só números, até 11 dígitos, com máscara: os 2 primeiros são o
  DDD; com 11 fica (dd) nnnnn-nnnn e com 10, (dd) nnnn-nnnn. O número de 10 dígitos é guardado como foi digitado
  (fixo), sem o 9 que a importação de planilha acrescenta.
- **SDR responsável** mostra o nome de quem está cadastrando no lugar de "Eu".
- **Origem** virou lista com as bases da tela Bases de leads, em ordem alfabética, mais "+ Adicionar nova base". Com
  uma base escolhida, o lead entra nela como contato (sem repetir telefone) e a origem do lead é o nome da base; uma
  nova base é criada com o nome digitado e já recebe o lead. Sem base, o lead fica em Inseridos individualmente no
  sistema.

## [2.0.0-alfa.54] — 22/12/2026 · Novo lead direto no Pipeline SDR

- **Novo lead** no Pipeline SDR abre o cadastro ali mesmo, sem passar pela lista de leads. Ao salvar, volta para o
  pipeline e o lead entra em Lead novo e na base **Inseridos individualmente no sistema**.
- Fechar a ficha do lead volta para o pipeline (SDR ou closer), não mais para a lista de leads.

## [2.0.0-alfa.53] — 22/12/2026 · Gerar COF e Gerar contrato com regras: lead no pipeline e formulário preenchido

- **COF**: Modelos virou botão e ganhou **Gerar COF** ao lado. A COF só é gerada para leads que estão no pipeline
  do closer (no funil de vendas, sem perda): o botão começa escolhendo o lead numa lista só com eles. A ficha do
  lead fora do pipeline não mostra mais o botão de COF.
- **Contratos**: Modelos virou botão e ganhou **Gerar contrato** ao lado. O contrato só é gerado para quem já
  preencheu o formulário de qualificação: a lista de candidatos mostra só esses e "Gerar sem candidato" saiu.
- **Formulário de qualificação**: só é enviado para leads no pipeline. Fora dele, a página da COF não mostra o link
  do formulário nem "Reenviar só o formulário", e o parágrafo do formulário sai da mensagem e do e-mail da COF.
  Quem já recebeu o link continua conseguindo abrir.

## [2.0.0-alfa.52] — 22/12/2026 · Sessões liberadas sempre à mostra, por pessoa

- Sai a legenda "O que cada função vê" da tela de Usuários: o que cada pessoa vê se marca nela.
- Na janela de cada pessoa, a lista **Sessões liberadas** fica sempre aberta, com todas as sessões e subsessões em
  caixinhas: as sanfonas do menu (SDR, Closer) viram subtítulos, Envios fica dentro de Bases de leads e cada área
  tem um quadradinho para marcar ou desmarcar todas. Editor ou visualizador continua em cada uma.
- A coluna Sessões liberadas da lista abre direto essa parte da janela.
- Botão **Voltar às sessões padrão das funções** para quem teve as sessões marcadas uma a uma.

## [2.0.0-alfa.51] — 22/12/2026 · Usuários: várias funções e sessões liberadas (editor ou visualizador)

- **Várias funções por pessoa**: em Usuários → três pontinhos, a função virou uma lista para marcar. Quem é SDR e
  closer entra nos dois pipelines, nas duas listas de responsáveis, nas atividades e nas metas de cada função.
- **Sessões liberadas**: no mesmo lugar, dá para escolher sessão por sessão o que a pessoa vê, cada uma como
  **editor** (mexe na tela) ou **visualizador** (só vê; nada que grava passa, e a tela mostra o aviso "Só
  visualização"). A lista traz tudo o que o sistema mostra: as telas de cada área, as de dentro das sanfonas (SDR e
  Closer), Envios dentro de Bases de leads, os dados do Pipedrive, o topo (Versão 2.0 e o sino de alertas) e as
  configurações. Sem escolher uma a uma, valem as sessões padrão das funções, como editor.
- Usuários, dados e integrações e a integração com o Pipedrive seguem só para quem tem o crachá de administrador.
- A lista de Usuários ganhou a coluna **Sessões liberadas** (todas, padrão da função ou quantas, e quantas só
  visualizam), e mostra todas as funções de cada pessoa.

## [2.0.0-alfa.50] — 22/12/2026 · Contratos: arquivos base em Modelos, como no COF

- Os arquivos base do contrato (**Home Office** e **Sala comercial/Loja física**) ganharam a página **Modelos de
  contrato**, aberta pelo botão **Modelos** ao lado da busca, como no COF. Lá o admin master sobe uma versão nova
  sempre que o contrato mudar; as anteriores ficam guardadas. Antes ficavam escondidos no fim da lista de contratos.
- Na lista de contratos saem o texto de explicação, o botão Gerar contrato (o contrato sai da página da COF) e o
  cabeçalho "Contratos gerados"; a busca virou uma barra larga em cima da lista.
- Corrigido: as buscas de Aditivos e de Gerar contrato tinham ganhado um espaço vazio à esquerda na alfa.46.

## [2.0.0-alfa.49] — 22/12/2026 · Bases de leads: números separados das bases

- Entre os cards de números (bases, contatos, já trabalhados) e as bases agora há mais espaço, uma linha e o título
  **Bases**, para separar as duas partes.

## [2.0.0-alfa.48] — 22/12/2026 · Bases de leads no padrão das outras telas

- Sai o bloco roxo do topo de **Bases de leads**: a tela ganhou o título **Bases de leads** (igual ao menu), com os
  botões Envios, Subir atividade e Nova base ou importar ao lado, como nas outras telas.
- Bases, contatos e contatos já trabalhados viraram cards, como os do Painel e do COF.
- Saem os textos "Quanto de cada base já foi trabalhado, por canal" e o aviso da última mensagem do Pipedrive.
- No sistema atual (1.x), a tela continua como era.

## [2.0.0-alfa.47] — 22/12/2026 · Sem o nome da tela no topo; título na tela do COF

- O topo deixa de repetir o nome da tela e da área (ex.: "COF · Comercial"), em todas as telas: isso já aparece no
  menu lateral e no título da própria tela. Ficam só a versão 2.0, configurações, alertas e a conta.
- A tela do COF ganhou o título **COF (Circular de Oferta de Franquia)**.

## [2.0.0-alfa.46] — 22/12/2026 · Tela do COF mais limpa: filtros em grade e resumo em cards

- Saem o título, a explicação e o botão **Nova COF** da tela do COF (a COF sai da ficha do lead).
- A busca fica na linha de cima, ao lado de Modelos.
- O resumo (COFs enviadas, recebimento confirmado, prazo cumprido, convertidas e canceladas) virou **cards separados**.
- **Filtros em grade**, cada um com o nome em cima (Recebimento, Modelo, Formulário, Qualificação, Negociação, Enviada
  por e o período Enviada entre). Mudar um filtro já filtra; embaixo, quantas COFs e Limpar filtros.

## [2.0.0-alfa.45] — 22/12/2026 · Bases de leads é a tela das bases, com os inseridos individualmente

- **Bases de leads** (menu do Comercial) abre direto a tela das bases do sistema atual, sem abas: as bases, Envios,
  Subir atividade e Nova base ou importar. As bases do CRM saíram do menu.
- Novo quadro **Inseridos individualmente no sistema** junto das bases: quantos leads foram cadastrados um a um no CRM
  (Novo lead), fora das planilhas, e quantos já foram trabalhados. Ver leads abre a lista só com eles (filtro de
  base em Leads).
- Sai o **Trazer do sistema atual** da alfa.44: as bases ficam onde estão.

## [2.0.0-alfa.44] — 22/12/2026 · Trazer as bases do sistema atual para as Bases de leads

- **Trazer do sistema atual**, embaixo de Bases de leads (só para o time): cada base do sistema atual vira uma base de
  leads com o mesmo nome, prioridade, canais e foco, e cada contato vira um lead em **Lead novo, sem SDR**, como numa
  planilha importada. Depois é só direcionar para os SDRs.
- **Trazer todas** ou uma por vez. Base grande vem aos pedaços: o que faltar aparece na tabela e entra no clique
  seguinte (Continuar).
- Telefone que já é de um lead do CRM não entra de novo. Se já existe uma base de leads com o mesmo nome, a trazida
  ganha "(sistema atual)" no nome.
- As bases do sistema atual não mudam: continuam na aba Bases do sistema atual, com o histórico delas.

## [2.0.0-alfa.43] — 22/12/2026 · Bases do sistema atual dentro de Bases de leads

- **Bases de leads** ganhou duas abas: **Bases do CRM** (as de antes) e **Bases do sistema atual**, a tela de Bases
  que ficava em Dados do Pipedrive (com Envios, Subir atividade e Nova base ou importar). Ela saiu de Dados do
  Pipedrive.
- Quem não abre as bases do CRM e tem as do sistema atual no perfil vê o item Bases de leads levando direto a elas.

## [2.0.0-alfa.42] — 22/12/2026 · Formulários alinhados e modelo da planilha de leads

- **Campo obrigatório**: o asterisco volta para o lado do nome do campo, em todos os formulários da 2.0. Ele caía numa
  linha própria e desalinhava os campos.
- **Nova base de leads**: Origem e Planilha ocupam a linha inteira, para o nome do arquivo aparecer sem cortar.
- **Modelo da planilha**: Nova base e Importar planilha mostram as colunas que o sistema lê, com exemplo e regras, e
  têm o botão Baixar modelo (a primeira aba vem só com o cabeçalho; o exemplo fica na segunda, que não é importada).
- **Botões dos formulários**: ganharam espaço dos campos (no Novo lead eles ficavam colados).

## [2.0.0-alfa.41] — 22/12/2026 · Contratos e aditivos, formulário e mensagens da COF no menu do Comercial

- **Contratos e aditivos** viraram uma tela só, com uma aba para cada, direto no menu do Comercial (antes dois botões
  dentro da tela do COF).
- **Formulário de qualificação** também foi para o menu do Comercial.
- **Mensagens padrão da COF** viraram a aba **COF** da tela **Mensagens**, ao lado dos modelos de WhatsApp.
- A tela do COF fica só com as COFs enviadas, Modelos e Nova COF.

## [2.0.0-alfa.40] — 21/12/2026 · Quem do envio de COF ficou sem login no BestPipe

- **No quadro da virada, depois de ligar**: a lista de quem do envio-cof ainda não tem login no BestPipe (ativo lá,
  sem login ligado e sem usuário com o mesmo e-mail), com quem era master lá. É calculada na hora: criado o login
  com o mesmo e-mail, a pessoa sai da lista. Antes ela só aparecia no relatório da cópia, que para depois da virada.

## [2.0.0-alfa.39] — 21/12/2026 · Virada da COF: endereço do BestPipe e envio-cof só redirecionando

O envio-cof não tem domínio próprio (só `envio-cof-bestfranquias.vercel.app`, que não muda de projeto). Por isso ele
fica de pé na Vercel só redirecionando para o BestPipe, e os links novos saem no endereço do BestPipe.

- **Endereço dos links do candidato**: o exemplo cinza no campo (`cof.bestfranquias.com.br`) parecia valor preenchido.
  Agora diz que vazio é o endereço do BestPipe, e o campo é só para um domínio próprio, se um dia houver.
- **Próximos passos da virada**: publicar o redirecionamento no envio-cof, avisar o time, guardar e apagar o banco
  antigo. O projeto e o bucket do R2 ficam.

## [2.0.0-alfa.38] — 21/12/2026 · Aviso da virada da COF com o próximo passo certo

- Depois de ligar, o aviso pede para passar o domínio do envio-cof para o projeto do BestPipe na Vercel (antes falava
  em ligar um redirecionamento no sistema antigo, que não é mais o caminho).

## [2.0.0-alfa.37] — 21/12/2026 · Virada da COF: correções na lista do que conferir

A primeira tentativa de virada parou depois da cópia final, sem ligar nada. Duas regras estavam erradas:

- **Arquivos conferidos no R2**: a cópia final apagava a conferência dos arquivos feita antes dela. Agora a
  conferência continua valendo depois de cada cópia.
- **Modelo de COF**: basta um tipo com modelo, como no envio-cof (a Nova COF mostra só os tipos com modelo). Ter
  modelo para os dois tipos (Home Office e Sala comercial/Loja física) virou recomendação.

## [2.0.0-alfa.36] — 21/12/2026 · Configuração das metas só na Gestão à Vista e uma sanfona aberta por vez

- **Metas e KPI’s não configura mais nada**: sai a aba **O que cada um vê** (antes Configurar metas). A escolha dos
  indicadores que o SDR e o closer veem foi para **Gestão à Vista → Metas do time**, embaixo das metas de cada time.
- **Uma sanfona aberta por vez, no sistema todo**: abrir uma fecha a que estava aberta (no menu lateral, os grupos SDR
  e Closer; nas telas, as seções irmãs, como as da ficha do lead). No menu, ao trocar de tela, fica aberto só o grupo
  da tela aberta.

## [2.0.0-alfa.35] — 21/12/2026 · Metas e KPI’s espelham a Gestão à Vista, menu do Comercial mais enxuto

- **Metas e KPI’s (SDR, closer e operação) espelham Gestão à Vista → Metas do time**: saem as metas fixas que
  apareciam quando ninguém tinha configurado nada (ligações por dia, reuniões no mês…). Cada função mostra a meta do
  mês configurada lá: a do time, ou a da pessoa quando ela é escolhida (o colaborador é ligado ao usuário pelo nome).
  Sem meta configurada, a tela avisa e leva até lá. Metas por dia e as cores dos dias saíram junto.
- **Indicador da meta numa lista** em Gestão à Vista → Metas do time, com os indicadores que o BestPipe mede, para o
  realizado ser calculado; o nome do colaborador sugere as pessoas do time. Indicador antigo escrito à mão continua,
  marcado como sem medição.
- A aba **Configurar metas** virou **O que cada um vê**: só a escolha dos indicadores que cada função vê.
- **Metas e KPI’s de toda a operação** (com o simulador de produtividade) saiu do Comercial e foi para a **Gestão à
  Vista**.
- **Leads** saiu do menu do Comercial: os leads se veem nos pipelines e em Bases de leads (a lista continua abrindo
  pelo Novo lead e pelo "ver todos" do Pipeline SDR).
- Sem a **seta de voltar** no topo: o menu lateral leva direto a cada tela.

## [2.0.0-alfa.34] — 21/12/2026 · Envio de COF nativo no BestPipe, sem o sistema antigo

O envio-cof deixa de ser necessário depois da virada: o domínio dele passa para o projeto do BestPipe na Vercel e
tudo abre aqui, sem redirecionamento pelo sistema antigo.

- **Links já mandados continuam valendo**: `/cof/{token}`, `/qualificacao/{token}` e `/c/{codigo}` já eram os mesmos
  endereços do envio-cof, com o mesmo token.
- **Endereços do painel antigo** (favoritos e atalhos na tela inicial do celular) levam à tela equivalente: `/mobile`
  e `/rapido` na Nova COF (com os dados do endereço), `/envios`, `/envios/{id}`, as respostas, contratos, aditivos,
  modelos, mensagens, formulário, minha conta e os PDFs de `/api/...`.
- **Endereço dos links do candidato** (quadro da virada, só o admin master): com o domínio da COF preenchido (ex.:
  `https://cof.bestfranquias.com.br`), os links novos de COF e de formulário saem nele, mesmo quando o time usa o
  BestPipe pelo endereço da Vercel. Vazio, saem no endereço aberto.
- Próximos passos da virada atualizados: passar o domínio, avisar o time, guardar a cópia do banco antigo e apagar o
  banco e o projeto do envio-cof (o bucket do R2 fica: os PDFs estão nele).

## [2.0.0-alfa.33] — 21/12/2026 · Menu do Comercial, Metas e KPI’s, configurações no topo e fotos

- **Atividades dentro de SDR e de Closer**: sai do menu solto do Comercial; cada uma mostra as atividades que a pessoa
  faz naquele papel no lead (as reuniões de hoje e os leads sem próximo passo seguem o mesmo papel). O implantador
  passa a achar as dele no Onboarding.
- **Metas e KPI’s** (antes Metas e resultados), dentro de SDR e de Closer e, para quem vê o time, também um item da
  operação inteira no Comercial: as metas do mês de SDRs e de closers somadas e o resumo por pessoa.
- **Simulador de produtividade** (antes simulador de funil) sai do menu e vira a segunda aba de Metas e KPI’s da
  operação.
- **Funis sem textos de explicação**: Pipeline SDR, Pipeline Closer e o funil de onboarding ficam só com o título, os
  filtros e as colunas.
- **Usuários**: colunas com título (Pessoa, Função, Permissão); o que se chamava cargo agora é função.
- **Área no topo do menu lateral**, no lugar do nome dela (o Comercial não aparece mais duas vezes); a lista abre
  dentro do menu.
- **Configurações no canto superior direito**: só o ícone de engrenagem, com as telas numa lista.
- **Foto da pessoa** em toda bolinha com inicial (listas de Usuários da nova versão e do sistema atual); sem foto,
  continua a inicial.
## [2.0.0-alfa.32] — 21/12/2026 · Virada do envio de COF pronta para ligar

Fase 5 do envio de COF: tudo o que o envio-cof fazia já está no BestPipe, e a virada passa a ser um botão.

- **Virada** (Configurações → Dados e integrações → Envio de COF, só o admin master): a lista do que conferir antes
  (banco do envio-cof, R2, arquivos conferidos no bucket, modelo de COF para os dois tipos, formulário de qualificação
  publicado e, recomendado, todo mundo de lá com login aqui) e o botão **Fazer a cópia final e ligar**. Na hora, o
  BestPipe traz o que entrou no envio-cof até ali e só liga se a conferência bater. Depois de ligada, a tela mostra
  quando e quem ligou, os próximos passos (redirecionar o endereço antigo, avisar o time, guardar o banco antigo) e o
  botão para desligar e voltar ao envio-cof.
- **PDF das respostas** do formulário de qualificação (na tela da COF do candidato e nas respostas), igual ao do
  envio-cof.
- **Nova COF com os dados no endereço**, como a tela de celular do envio-cof:
  `/v2/cof/nova?nome=...&cpf=...&email=...&telefone=...&modelo=home_office` já abre preenchida.
- Em Dados e integrações, os botões do envio de COF quebram linha no celular (a tela rolava para o lado).

## [2.0.0-alfa.31] — 21/12/2026 · Editor do formulário de qualificação pelo BestPipe

Fase 4 do envio de COF, última parte. Como no resto da COF, publicar fica **desligado até a virada**.

- **Formulário** (botão na tela COF): o editor das perguntas que o candidato responde no link do formulário. Título,
  texto de apresentação e mensagem depois do envio; seções e perguntas que sobem, descem, duplicam e saem; tipo de
  resposta (texto, escolha, caixas, lista, data, número, CPF, e-mail, telefone, endereço), opções e resposta
  obrigatória; e perguntas que só aparecem conforme a resposta de outra.
- **Pré-visualizar** mostra a página do candidato com as alterações ainda não publicadas, sem gravar nada.
- **Publicar versão** (só o admin master, depois da virada) cria uma versão nova; as anteriores ficam guardadas, quem
  já respondeu continua ligado à versão que preencheu e os links ainda não preenchidos passam a mostrar a nova. A
  tabela Versões publicadas mostra quem publicou e quantas respostas cada versão tem.

## [2.0.0-alfa.30] — 21/12/2026 · Mensagens padrão da COF pelo BestPipe

Fase 4 do envio de COF, quarta parte. Como no resto da COF, editar fica **desligado até a virada**.

- **Mensagens** (botão na tela COF): as três mensagens prontas (WhatsApp da COF, e-mail da COF e WhatsApp do formulário
  de qualificação), cada uma com a prévia ao lado para uma candidata de exemplo, enquanto se digita. As variáveis entram
  com um clique onde está o cursor; a tela avisa o que impede salvar (sem `{link}`, variável que não existe, assunto
  vazio) e há "Restaurar texto original". Cada mensagem mostra quando e quem mudou por último.
- **Variáveis personalizadas** (como `{instagram_ceo}`): texto fixo com link opcional; no e-mail o texto vira link
  clicável. O admin master cria, muda e exclui; uma variável em uso numa mensagem não pode ser excluída.
- **Copiar e-mail** (na tela da COF do candidato, em Mandar ao candidato): copia o e-mail pronto com os links clicáveis
  para colar no Outlook ou no Gmail. Se o formulário de qualificação já foi preenchido, o e-mail não pede de novo.
- Todos do time veem a tela; só o admin master edita, e só depois da virada (até lá os textos vêm do envio-cof com
  Trazer os dados).

## [2.0.0-alfa.29] — 21/12/2026 · Aditivos pelo BestPipe

Fase 4 do envio de COF, terceira parte. Como na COF e nos contratos, o que grava fica **desligado até a virada**.

- **Aditivos** (botão Aditivos na tela COF): os aditivos gerados, com busca pelo franqueado e o PDF, e os modelos de
  aditivo, cada um com o nome, as variáveis e as versões.
- **Gerar aditivo** (na tela Aditivos e na tela da COF do candidato): o mesmo preenchimento do contrato, com as
  variáveis já vindas da plataforma e a prévia do parágrafo de qualificação; o passo 2 é escolher qual aditivo.
- Antes da virada o botão se chama **Prévia de aditivo** e só abre o PDF. Depois dela, o aditivo é guardado, e o admin
  master cria aditivos novos (nome e PDF), sobe versões, exclui um aditivo (as versões e os já gerados ficam guardados)
  e exclui um aditivo gerado (exclusão lógica).
## [2.0.0-alfa.28] — 21/12/2026 · Conta no topo, foto de perfil e Painel do Comercial com as reuniões

- **Conta no canto do topo**: o nome e a bolinha saem do rodapé do menu lateral. No topo, à direita, fica só a bolinha
  com a foto da pessoa, que abre **Editar perfil**, **Tema** (claro ou escuro; sai o botão solto do topo) e **Sair**
  (sai o botão solto do topo).
- **Foto de perfil**: cada pessoa sobe a própria foto em Editar perfil, com recorte redondo (arrastar e zoom) antes de
  salvar; dá para trocar ou remover. A foto aparece no topo e no perfil.
- **Dados do Pipedrive** passam para a tela de Andamento da 2.0 (botão Versão 2.0 do topo). Quem não abre o Andamento
  continua com o bloco no rodapé do menu.
- **Menu definido no código**: sai a tela Configurações → Menu. O que tinha sido salvo por ela deixa de valer.
- **Comercial** na ordem **Painel** (antes Painel do CRM), **SDR**, **Closer** e as outras telas embaixo.
- **Reuniões dentro do Painel**: para registrar o resultado, próximas, com resultado e o no-show por SDR e por closer
  ficam no fim do Painel; o item Reuniões sai do menu e o endereço antigo leva para lá. Quem tinha só Reuniões no
  perfil (SDR e closer) abre o Painel, com os próprios números.

## [2.0.0-alfa.27] — 21/12/2026 · Contratos pelo BestPipe

Fase 4 do envio de COF, segunda parte. Como na COF, o que grava fica **desligado até a virada**: até lá o contrato
continua sendo gerado no envio-cof.

- **Contratos** (botão Contratos na tela COF): os contratos gerados, com busca pelo franqueado e o PDF, e os modelos
  de contrato de cada tipo, com as variáveis de cada um.
- **Gerar contrato** (na tela Contratos e na tela da COF do candidato): escolha o candidato (ou siga sem candidato), o
  tipo e confira as variáveis. Elas já vêm com o envio da COF, o formulário de qualificação e o que foi usado em
  contratos e aditivos anteriores, cada uma dizendo de onde veio; o que falta fica destacado, com a opção de mostrar só
  os campos que faltam, e a prévia do parágrafo de qualificação acompanha o que você digita.
- **PDF do contrato** em Python: campos de texto, listas suspensas e o parágrafo de qualificação do franqueado em texto
  corrido, justificado e em Zalando Sans, no mesmo lugar e tamanho que o envio-cof (conferido lado a lado).
- Antes da virada o botão se chama **Prévia de contrato** e só abre o PDF. Depois dela, o contrato é guardado, dá para
  editar e gerar de novo, o admin master exclui (o registro e o PDF ficam guardados) e sobe versões novas do modelo.

## [2.0.0-alfa.26] — 21/12/2026 · Criar e mandar a COF pelo BestPipe

Fase 4 do envio de COF, primeira parte. Tudo o que grava fica **desligado até a virada**, junto com as páginas do
candidato: até lá a COF continua sendo enviada no envio-cof.

- **Gerador do PDF da COF** em Python: preenche nome, CPF, e-mail, data e ID da COF no modelo, achata o formulário e
  carimba o ID em todas as páginas, na mesma posição e no mesmo tamanho que o envio-cof (conferido lado a lado).
- **Nova COF** (tela COF e ficha do lead, que já vem com nome, e-mail e telefone do lead): as mesmas regras do
  envio-cof para nome, CPF, e-mail, telefone e modelo. Antes da virada o botão se chama **Prévia de COF** e só abre o
  PDF como o candidato receberia, para conferir os modelos; nada é gravado.
- Depois da virada, na tela da COF: **Mandar ao candidato** (link da COF e do formulário para copiar, Enviar pelo
  WhatsApp com a mensagem padrão, reenviar só o formulário), **negociação** e **status da qualificação** com registro
  no histórico, e **Excluir solicitação** para o admin master (o registro, o PDF e o histórico ficam guardados).
- **Link de cadastro** (`/c/{codigo}`, o mesmo endereço do envio-cof): o candidato preenche os próprios dados, aceita
  o aviso da LGPD e recebe a COF na hora, em nome do dono do link. Os links que já existem continuam valendo; como no
  envio-cof, eles não aparecem em nenhuma tela.
- **Modelos de COF** (botão Modelos na tela COF): as versões de cada modelo, com o PDF. Depois da virada, o admin
  master sobe uma versão nova, que é conferida (campos obrigatórios) e passa a valer para as próximas COFs.

## [2.0.0-alfa.25] — 21/12/2026 · Páginas do candidato da COF

Fase 3 do envio de COF. As páginas ficam **desligadas** até a virada: o envio-cof continua no ar e é ele que grava
as confirmações e as respostas. Enquanto isso, quem tem a seção COF vê uma prévia, que não grava nada; para os outros
o link não existe.

- **COF do candidato** (`/cof/{token}`, o mesmo endereço do envio-cof): o candidato confirma que recebeu a COF e só
  então o PDF abre (na página ou para baixar). Ficam registrados a data, a hora, o IP e o navegador da abertura, da
  confirmação e de cada vez que o PDF é aberto.
- **Formulário de qualificação** (`/qualificacao/{token}`): uma etapa por vez, perguntas que dependem de outra
  resposta, máscaras de CPF, telefone e CEP, e as respostas guardadas no aparelho até o envio. Cada link aceita um
  envio só, e as respostas ficam no mesmo formato das que vieram do envio-cof.
- Na tela da COF, os botões **Página do candidato** e **Formulário do candidato** abrem a prévia.
- Depois da virada, Trazer os dados deixa de rodar, para a cópia não sobrescrever o que foi gravado aqui.
- O link de cadastro (o candidato preenche os próprios dados e recebe a COF) entra na fase 4, junto com a criação da
  COF.

## [2.0.0-alfa.24] — 21/12/2026 · COF no BestPipe (consulta)

Fase 2 do envio de COF. A COF continua sendo criada e enviada no envio-cof até a virada; aqui o time consulta os
dados trazidos de lá.

- **COFs enviadas** (Comercial → COF): cards com enviadas, recebimento confirmado, prazo de 10 dias cumprido,
  convertidas e canceladas; busca por nome, e-mail, telefone, CPF ou ID da COF; filtros de recebimento, modelo,
  formulário, status da qualificação, negociação, quem enviou e período. O admin master traz os dados de novo pelo
  botão da própria tela.
- **Detalhe da COF**: data em que o candidato fica liberado para assinar (10 dias depois da confirmação), PDF da
  COF enviada, formulário de qualificação, contratos e aditivos com os PDFs, dados do envio e histórico.
- **Respostas do formulário** de qualificação, só com as perguntas que o candidato viu.
- Os PDFs abrem por um link assinado do R2 que vale 2 minutos; COF, contrato ou aditivo excluído não aparece.
- **Ficha do lead**: seção COF com as COFs do mesmo lead, e-mail ou telefone.
- O closer passa a ver a COF no perfil padrão.

## [2.0.0-alfa.23] — 21/12/2026 · SDR e Closer no menu do Comercial

- **Sanfonas SDR e Closer** no menu lateral do Comercial, uma para cada operação:
  - **SDR**: Pipeline SDR (o antigo Funil de prospecção) e Metas e resultados, só com as metas do SDR;
  - **Closer**: Pipeline Closer (o antigo Funil de vendas) e Metas e resultados, só com as metas do closer.
  A sanfona da tela aberta vem aberta, e as que a pessoa abre ficam abertas nas próximas telas. Quem não tem o
  funil de um grupo no perfil não vê o grupo. As outras telas do Comercial continuam fora das sanfonas.
- **Metas e resultados** separada por função: sai a troca SDRs/Closers da tela, e Configurar metas mostra e salva
  só as metas da função aberta (as da outra continuam como estavam).
- O topo da tela mostra o grupo junto da área (ex.: Comercial · Closer).

## [2.0.0-alfa.22] — 21/12/2026 · Onboarding no CRM

Regras do protótipo do BestPipe (5.1). Feito na branch `onboarding`.

- **Ganho com o implantador**: ao marcar Ganho no funil de vendas (botão Ganho da ficha ou o resultado "Contrato
  assinado" da atividade), o closer escolhe o implantador. O lead vai para **Início do onboarding** com todos os
  dados, anotações e registros, e o implantador recebe a atividade "Boas-vindas ao franqueado: iniciar o
  onboarding", no horário de operação dele. O closer continua vendo o lead, só para leitura, na coluna Ganho; o
  funil de vendas não muda mais depois disso.
- **Funil de onboarding** (Onboarding → Funil de onboarding): Início do onboarding › Em implantação › Ganho | Perda,
  com filtro por implantador para o líder e o admin. O painel antigo, espelho do Pipedrive, segue ao lado.
- **Resultados das atividades do implantador**: Atividade feita (fica na etapa, follow-up em 2 dias), Implantação
  iniciada (vai para Em implantação), Onboarding concluído (Ganho: escolhe o consultor estratégico, que segue com o
  franqueado no Ongoing) e Franqueado desistiu (Perda). Perda pede o motivo.
- **Ficha do lead**: mostra todos os responsáveis (SDR, closer, implantador, consultor). Líder e admin trocam
  qualquer um deles, e as atividades em aberto passam para o novo; também alternam entre os funis por onde o lead
  passou (prospecção, vendas, onboarding). O registro ganha as fases "Cliente · onboarding" e "Cliente · ongoing".
- **Cargo Implantador**: vê o funil de onboarding, as próprias atividades e só os leads dele.
- Leads: filtro pelo onboarding (funil inteiro ou etapa); o responsável de quem está no onboarding é o implantador.
- Colunas novas em `v2_lead`: `impl_id`, `onb_stage`, `onb_stage_at`, `onb_lost_reason` e `consultor_id`.

## [2.0.0-alfa.21] — 21/12/2026 · Áreas numa lista no topo

- **Lista de áreas no topo**, à direita: Marketing, Comercial, Onboarding, Ongoing e Gestão à Vista, uma por vez.
  Escolher uma área abre a primeira tela dela.
- **Menu lateral só com a área escolhida**: mostra as telas da área aberta, sem as outras e sem sanfona. Nas telas
  que não são de área nenhuma (Dados do Pipedrive, Configurações, Minha conta), continua na última área aberta.
  Dados do Pipedrive e Configurações seguem no rodapé do menu.
- O menu salvo em Configurações → Menu passa para essa ordem, e "Time comercial" vira "Comercial" (migração 14).
  A ordem das áreas continua mudando por lá.

## [2.0.0-alfa.20] — 21/12/2026 · Usuários sem o último acesso

- **Usuários**: a lista não mostra mais a data e a hora do último acesso de cada pessoa, nem na tela da 2.0 nem na
  do sistema atual. O sistema continua registrando o acesso; só deixou de aparecer na lista.

## [2.0.0-alfa.19] — 21/12/2026 · Envio de COF, fase 1: dados e arquivos

Começa a vinda do sistema envio-cof para dentro do BestPipe (ele vai ser desligado; o acesso separado acaba).

- **Tabelas do envio de COF** no banco do BestPipe, com prefixo `v2_cof_` e os mesmos nomes de coluna e ids do
  envio-cof: pessoas, modelos de COF, envios, registros dos envios, formulário de qualificação (versões e respostas),
  modelos de contrato, contratos, aditivos, modelos de aditivo, aditivos gerados, mensagens padrão e variáveis
  (migração 13). Cada envio ganha a ligação com o lead do BestPipe, para a próxima fase.
- **Cópia dos dados** em Configurações → Dados e integrações (só o admin master): lê o banco do envio-cof (só
  leitura, variável `COF_DATABASE_URL`) e mantém ids, tokens dos links, ID da COF, PDFs (sha256), datas, IP e
  navegador. Pode rodar quantas vezes precisar: traz o novo, atualiza o que mudou e não apaga nada. No fim confere a
  quantidade de cada tabela e, envio por envio, token, ID da COF, PDF e datas.
- **Pessoas** do envio-cof ficam ligadas ao login do BestPipe de mesmo e-mail, sem a senha. Ninguém ganha cargo nem
  crachá sozinho: o relatório mostra quem não tem login e quem era master lá.
- **Arquivos no R2**: os PDFs continuam no mesmo bucket. O BestPipe lê, grava e gera links que vencem, com as
  variáveis `R2_*` do envio-cof; o botão *Conferir arquivos no R2* testa o acesso e vê se cada PDF está lá.

## [2.0.0-alfa.18] — 21/12/2026 · Usuários com cargo e crachás

- **Perfis de acesso entraram em Usuários.** A lista mostra cada pessoa com o **cargo** (SDR, Closer, Implantador,
  Consultor estratégico, Gestor comercial, Usuário), que decide as telas dela, e os **crachás de permissão**.
- **Administrador e admin master são só crachás**: veem tudo e não trocam o cargo. Qualquer administrador dá ou tira o
  de administrador; só quem é admin master promove outra pessoa a admin master (que também é administrador). Saiu a
  parte separada de admin master.
- **Tudo o que muda numa pessoa fica nos três pontinhos** da linha, num modal: cargo, crachás, telas marcadas uma a
  uma (opcional), e-mail de login, senha, desativar e excluir. *Novo usuário* abre um modal com o cargo.
- **O cargo não vem mais do vínculo com o Pipedrive**: quem não tem cargo salvo é usuário. Quem era SDR ou closer só
  pelo vínculo ganhou o mesmo cargo salvo (migração 12), então nada muda para ninguém hoje. A tela de Usuários da 2.0
  não mostra mais o vínculo nem os papéis do Pipedrive (continuam no sistema atual).
- O endereço antigo de Perfis de acesso leva para Usuários.

## [2.0.0-alfa.17] — 21/12/2026 · Menu por área

- **Uma seção por área**, na ordem da jornada: Time comercial (o antigo CRM), Onboarding, Ongoing, Marketing e
  Gestão à Vista. O **COF** entrou no Time comercial e as **Comissões** no Ongoing; as seções COF e Comissões saíram.
- **Dados do Pipedrive** (legado) saiu do meio do menu: fica compacto no rodapé, com borda tracejada, longe das
  áreas da 2.0, e só abre sozinho quando a tela aberta é dele.
- No menu salvo pelo admin master, só essas mudanças entram (migração 11); o resto fica como ele deixou.

## [2.0.0-alfa.16] — 21/12/2026 · A 2.0 começa do zero

- **Saem do CRM da 2.0 os leads da carga antiga** (contatos das bases do sistema atual e pessoas do Pipedrive,
  trazidos de 2.0.0-alfa.7 a alfa.13), com o registro, as reuniões, as atividades e os arquivos deles (migração 10).
  Ficam os leads cadastrados à mão e os das Bases de leads da 2.0. As bases do sistema atual e os dados do Pipedrive
  não mudam: continuam em *Dados do Pipedrive*.

## [2.0.0-alfa.15] — 21/12/2026 · Atividades, ficha do lead, cadências, mensagens e metas

A 2.0 começa do zero, como no protótipo do BestPipe. O que é do Pipedrive fica só em *Dados do Pipedrive*.

- **Atividades** (primeira tela do CRM e entrada de quem é SDR ou closer): saudação, quadros de atrasadas, para
  hoje, reuniões de hoje e leads sem próximo passo, e as listas de atrasadas, hoje e próximos 7 dias, com concluir,
  WhatsApp e ligar em cada linha. O time escolhe de quem é a agenda. Ao lado, o **calendário do mês**, com o dia
  escolhido embaixo e *Agendar atividade*.
- **Regras do protótipo**: mover de Lead novo para Tentativa de contato cria a **T1**; a T1 que não conecta cria a
  **T2** (manhã → tarde do mesmo dia, tarde → manhã do próximo dia de operação); na T2 vale a **intensidade de
  mensagens** (1 envio de WhatsApp a cada 5, 6 ou 7 tentativas da T2): sem completar, o lead vai para Perdido;
  completando, nasce a atividade *Enviar WhatsApp*. Depois do envio, contam 2 dias úteis do SDR: sem resposta, o
  lead vai sozinho para Perdido. Reunião agendada cria a videoconferência na agenda do closer e a confirmação de
  presença na do SDR; o resultado da reunião fecha as duas e o no-show pede o reagendamento. Concluir uma
  atividade pede o resultado, que move a etapa e sugere o próximo passo (o lead não fica sem atividade). Tudo
  respeita o **horário de operação** de cada pessoa (seg a sex, 9h às 18h, mudável em Cadências).
- **Ficha do lead como na imagem**: nome e etapas em setas no topo (com o tempo em cada uma), Ganho e Perdido; à
  esquerda, *Dados do potencial franqueado*, *1 Qualificação SDR* (formulário, relatório automático da ligação para
  a API4COM, gravação e tempo da ligação) e *2 Agendamento de reunião*; no centro, anotação (com até 5 arquivos)
  ou atividade, *Foco* com o próximo passo e *Registros* com os filtros Tudo, Atividades, Anotações e Movimentações
  no card, mantendo a divisão por fase da jornada (prospecção, closers, onboarding) com as cores. Para agendar a
  reunião, a qualificação do SDR precisa estar completa.
- **Cadências**: a de tentativas de ligação (padrão) e outras que o SDR aplica pela ficha; o time cria e edita.
- **Mensagens de WhatsApp**: modelos com variáveis ({{primeiro_nome}}…) e alternativas sorteadas; cada envio sai
  com pequenas variações. O time ajusta a intensidade de mensagens e vê o andamento de cada SDR.
- **Metas e resultados** do CRM: indicadores do SDR (ligações, conectadas, contatos únicos, reuniões agendadas,
  reagendadas, realizadas e comparecimento) e do closer (reuniões, comparecimento, COFs e contratos), por dia e no
  mês, com metas por dia ou por mês e uma principal. O time configura as metas e o que cada função vê.
- **Configurações → Dados e integrações**: números do CRM e os dados em JSON; API4COM (em breve), WhatsApp (ativo)
  e a integração legado do Pipedrive, que voltou para *Dados do Pipedrive* no menu.
- Os cartões dos funis e a tabela de Leads mostram a próxima atividade, "Aguardando iniciar o contato" ou "Sem
  próximo passo". Tabelas novas: `v2_activity`, `v2_cadence`, `v2_template`, `v2_lead_file`; coluna `v2_lead.data`;
  migração 9 (cadências e mensagens prontas).

## [2.0.0-alfa.14] — 21/12/2026 · Bases de leads da 2.0 e Leads numa tabela só

- **O CRM parou de puxar as bases do sistema atual e o Pipedrive**: contatos das bases e pessoas do Pipedrive não
  viram mais leads, as etapas não avançam sozinhas e a carga dos funis não roda mais. Saíram o indicador
  "Pipedrive · sincronizado" do topo, o botão *Atualizar com o Pipedrive* e o *Sincronizar agora* da ficha do lead.
  Os leads que já estão no CRM ficam como estão (com o que a carga antiga trouxe, só para consulta).
- **Bases, Fila e Ligações do sistema atual voltam para Dados do Pipedrive**, e a tela de Bases abre de novo (não
  leva mais para Leads). No menu salvo pelo admin master, só essas três telas mudam de lugar (migração 8).
- **Bases de leads** (CRM → Bases de leads), da própria 2.0 e começando vazia, com as funções das bases do sistema
  atual: criar a base com uma planilha (.xlsx ou .csv), importar mais planilhas, nome, descrição, origem, categoria
  e abordagens, prioridade A/B/C, foco do gestor com recado, planilhas originais para baixar, exportar e excluir
  (confirmando o nome). Cada linha vira um lead em Lead novo, sem SDR; telefone que já é de um lead do CRM não
  entra de novo. Direcionar para os SDRs fica aqui (por quantidade ou marcando na tabela da base).
- **Leads numa tabela só**, como no desenho: busca no topo, *Importar leads* e *Novo lead*; filtros de funil (ou
  etapa), origem e responsável com a contagem ao lado; colunas Nome, Telefone, Origem, Funil · etapa,
  Responsável, Na etapa há e Próximo passo (a reunião agendada, com "Atrasada" em vermelho quando já passou; sem
  reunião, "Sem próximo passo").

## [2.0.0-alfa.13] — 19/12/2026 · Funções de implantador e consultor estratégico

- Perfis de acesso: as funções **Implantador** (vê o Onboarding) e **Consultor estratégico** (vê o Ongoing),
  como no protótipo do BestPipe. Valem como perfil de quem não é admin e como função de quem tem o crachá.

## [2.0.0-alfa.12] — 19/12/2026 · Datas pelo admin master, voltar, fim da jornada e crachás
- **Admin master muda datas**: na ficha do lead, cada registro tem *Alterar data* (também para trás), e a anotação
  pode ser lançada com data passada, para atualizar o sistema com dados antigos. As datas que dependem do registro
  acompanham (entrada na etapa atual, criação do lead) e cada mudança fica no registro. Data no futuro é recusada.
- **Seta de voltar** no topo de todas as telas: volta para a tela anterior do sistema; aberta direto, sobe um nível.
- **Fim da jornada na ficha**: Perdido e Perda saíram como etapas à parte. As etapas têm o mesmo tamanho e a última
  é o fim: Reunião agendada (ganho do SDR) ou Ganho (contrato) em verde; se o lead foi perdido, a mesma casa vira
  Perdido ou Perda, em vermelho, com o motivo.
- **Registro**: ganho e perda ganham destaque próprio (selo e borda verde ou vermelha). A fase de onboarding não usa
  mais fundo verde (fica neutra), para não confundir com ganho.
- **Admin e admin master são crachás**: dão acesso a tudo, mas a pessoa continua com a função dela no time (SDR,
  closer, gestor, usuário) e um cargo escrito (ex.: Implantador, Gestor comercial), definidos em Perfis de acesso.
  O menu mostra o cargo ou a função com o crachá ao lado, e a lista de SDRs para direcionar leads segue a função.

## [2.0.0-alfa.11] — 19/12/2026 · Funil de cada SDR na carga do Pipedrive; jornada do lead; sem barras de rolagem
- **Correção do Mikael**: a carga dos funis só contava um funil de pré-vendas (o da etapa de reunião). Agora conta
  o funil de pré-vendas de cada SDR: o da etapa de reunião, os que têm pré-venda, SDR ou prospecção no nome e os em
  que a maioria dos negócios é de SDRs do Pipedrive (o dos closers nunca). E o dono do negócio no Pipedrive é ligado
  ao login também pelo e-mail ou pelo nome, quando o vínculo não foi salvo em Usuários.
- A carga única roda de novo na próxima atualização (migração 7), já com isso. Lead em que o time mexeu só é movido
  se tiver negócio que conte no Pipedrive, como antes.
- **Painel do CRM → Conferência da carga do Pipedrive** (time): quais funis contam e, por dono no Pipedrive, os
  negócios abertos, quantos estão na entrada e o login ligado; quem aparece "Sem login ligado" fica sem SDR.
- **Jornada no registro do lead**: o histórico vem separado por fase, cada uma com o seu fundo: *Prospecção*
  (enquanto era lead, com o SDR), *Com os closers* (do funil de vendas) e *Cliente · onboarding* (depois do
  contrato ganho). No-show que volta para a prospecção abre um trecho novo de prospecção, na ordem em que aconteceu.
- **Sem barra de rolagem aparente** nos funis, kanbans, tabelas, listas e janelas, como no menu lateral (a rolagem
  continua com mouse, toque, trackpad e teclado). A barra da própria página fica.

## [2.0.0-alfa.10] — 19/12/2026 · Sincronizar com o Pipedrive em cada lead
- **Indicador no topo de todas as telas** (para quem usa o CRM): "Pipedrive · sincronizado há X", com bolinha verde
  (até 30 min), amarela (mais que isso) ou cinza (nunca). Passando o mouse, mostra também quando chegou o último dado
  do Pipedrive; clicando, sincroniza na hora. O botão "Atualizar com o Pipedrive" da tela de leads vale para quem
  tem o CRM.
- **Ficha do lead**: mostra quando aquele lead foi sincronizado com o Pipedrive e tem o botão *Sincronizar agora*,
  que busca direto na API do Pipedrive a pessoa (só a que tem o mesmo telefone ou e-mail), os negócios e as
  atividades dela, grava no espelho como o webhook faria e atualiza contatos, último contato, situação e etapa no
  Pipedrive. A etapa do lead no CRM não muda (é do CRM desde a carga única). Fica no registro do lead.

## [2.0.0-alfa.9] — 19/12/2026 · Funis do Pipedrive trazidos uma vez; filtros automáticos
- **Etapas do Pipedrive trazidas uma vez só**: na primeira atualização depois desta versão, cada lead vai para a etapa
  equivalente à do negócio dele no Pipedrive: funil de pré-vendas de cada SDR (menos a etapa de entrada, que está
  cheia de lixo) e funil de novas franquias dos closers (COF, alinhamentos, assinatura, ganho e perda). O SDR e o
  closer vêm do dono do negócio. É uma carga inicial: daí para frente a etapa é controlada no CRM, e a atualização
  automática só traz o que é informação (contatos, último contato, situação e etapa no Pipedrive) e coloca lead novo
  que ainda não estava no CRM. A seção Dados do Pipedrive continua igual, separada.
- **E-mail virou opcional**, como o LinkedIn: base nova começa com ligação e WhatsApp, e o e-mail não conta como
  contato no CRM nem aparece nos cards das bases.
- **Cards das bases**: a barra "Base trabalhada" ganhou uma parte fantasma à frente, que mostra quanto da base já
  está direcionado para algum SDR (com a legenda dos dois números). Os botões ficam sempre no pé do card, na mesma
  altura em todos; *Direcionar* abre uma janela com as quantidades por SDR e aparece como "Tudo direcionado" quando
  não sobra lead sem SDR.
- **Tabela por base**: sem filtro, a tabela de leads vem em seções, uma por base, que carregam os leads ao abrir
  (com páginas dentro). Com filtro, vira a lista única de todas as bases.
- **Filtros automáticos**: na tabela de leads e nos funis de prospecção e de vendas, digitar já filtra (depois de uma
  pausa curta) e trocar uma lista filtra na hora, com um "carregando" ao lado; só os resultados são trocados.
- **Animação de entrada só na primeira visita** de cada tela na sessão: filtrar, voltar ou recarregar não repete.

## [2.0.0-alfa.8] — 19/12/2026 · Leads e bases numa área só; Lead novo só para quem foi direcionado
- **Leads e Bases são a mesma coisa**: as bases são os leads, agrupados. Em CRM → Leads, *Por base* (o padrão) mostra
  cada base com os leads dela (sem SDR, novos com SDR, em contato, reunião, perdidos e de quem são), o quanto foi
  trabalhada e os botões da base; *Tabela* mostra os mesmos leads em lista, com os filtros. Nova base, importar,
  Subir atividade e Envios ficam ali; o botão Bases saiu do menu e o endereço antigo leva para Leads.
- **Lead novo só cai para o SDR direcionado**: o funil de prospecção mostra só os leads que o time direcionou.
  Direcionar: na base, quantos leads cada SDR recebe (um para cada por vez, na ordem da pirâmide da base, como era
  no sistema atual), ou marcando os leads na tabela e escolhendo o SDR (também dá para tirar o SDR de quem ainda
  está em Lead novo). Fica no registro de cada lead. Lead sem SDR aparece como "Sem SDR" e tem filtro próprio.
- Menu lateral: sem barra de rolagem aparente (continua rolando) e sem o botão de recolher. A largura se ajusta
  arrastando a borda (de 208 px até 22% da tela, no máximo 360 px); arrastado bem estreito, fica só com os ícones, e
  arrastar de volta abre. Duplo clique na borda volta ao tamanho padrão; pelo teclado, setas na borda.

## [2.0.0-alfa.7] — 18/12/2026 · Bases da prospecção ativa dentro do CRM
- As bases da prospecção ativa entraram no CRM: todo contato das bases é um lead (um por telefone; o mesmo número
  em duas bases é um lead só), e quem tem negócio no Pipedrive e não está em base nenhuma também entra (origem
  "Pipedrive"). Nada muda nas bases nem no Pipedrive: o CRM só lê.
- O Pipedrive continua alimentando: cada lead mostra quantos contatos já recebeu (atividades das planilhas e do
  Pipedrive, pela mesma regra das bases), o último contato e a situação do negócio (aberto, reunião, ganho, perdido).
- A etapa anda sozinha para ninguém abordar de novo quem já foi trabalhado: já contatado sai de Lead novo para
  Tentativa de contato; negócio que chegou à reunião no Pipedrive vai para Reunião agendada; negócio perdido vai
  para Perdido, com o motivo de lá. Só para frente, uma vez por negócio e marcado no registro do lead como
  automático: se o time mexer depois, o sistema não desfaz. Lead sem SDR recebe o dono do negócio no Pipedrive.
- Atualiza sozinho ao abrir as telas do CRM (no máximo a cada 10 minutos), na conferência diária do Pipedrive e no
  botão "Atualizar com o Pipedrive" (líder e admin) em Leads. Leads ganhou filtros por base e pela situação no
  Pipedrive (incluindo "Nunca contatado"); os cartões do funil mostram os contatos de cada lead.
- Menu: Bases, Fila e Ligações passaram para a seção CRM (a seção Prospecção ativa saiu). O formulário "Trazer de
  uma base" saiu: as bases entram sozinhas.

## [2.0.0-alfa.6] — 18/12/2026 · CRM próprio: leads, funis e reuniões
- CRM próprio, onde o time passa a atuar, em seção própria no menu:
  - **Leads**: a base de leads do CRM. Os contatos das bases do sistema entram em Lead novo (uma vez só, sem mudar
    a base) e também dá para cadastrar à mão (nome, telefone, e-mail, inbound ou outbound, origem, SDR).
  - **Funil de prospecção** (SDR): Lead novo › Tentativa de contato › Retorno de contato › Reagendar › Reunião
    agendada | Perdido. O ganho do SDR é a reunião agendada (data, hora, closer, online com link ou presencial).
  - **Funil de vendas** (closer): Reunião agendada › COF enviada › Apto para CFE › Alinhamentos finais ›
    Assinatura › Ganho | Perda. O lead entra quando a reunião é agendada e o closer só avança depois de registrar
    que o potencial franqueado compareceu.
  - **Reuniões**: cada agendamento fica registrado separado. Depois do horário, o closer registra Compareceu,
    No-show do potencial franqueado ou No-show do closer (no-show volta o lead para Reagendar). Agendadas,
    reagendadas, realizadas, no-show e comparecimento por mês, por SDR e por closer.
  - **Painel do CRM** com os dois funis e os números do mês; na ficha do lead, os registros de tudo (mudança de
    etapa nos dois funis, reuniões, resultados, dados, responsáveis e anotações, com quem fez e quando) e o tempo
    em cada etapa (líder e admin).
  - SDR e closer veem só os próprios leads; líder e admin veem todos e trocam os responsáveis. Primeiro desenho
    dos funis: o desenho final vem com o time.
- Seção **Dados do Pipedrive** com tudo o que vem dele, para conferência: painel do mês, quadro de negócios, funil
  do Pipedrive, metas de reuniões e resumo do mês. Fila, Bases e Ligações ficam em *Prospecção ativa*.
- Envios saiu do menu e mora dentro de Bases, junto com *Nova base ou importar* e *Subir atividade*.
- Topo: sai o botão *Subir atividade* e a barra do andamento da 2.0 ficou maior.
- Menu: as seções recolhem e abrem (a escolha fica salva no navegador) e o botão de recolher o menu virou uma alça
  na borda, sem ocupar espaço. O menu volta ao padrão novo nesta versão (migração 4).

## [2.0.0-alfa.5] — 18/12/2026 · Menu em seções, CRM e andamento da 2.0
- Menu lateral em seções: o nome de cada seção (Comercial, COF, Comissões, Gestão à Vista, Marketing, Onboarding,
  Ongoing) divide o menu, e os botões das telas ficam embaixo dela. COF e Comissões ganharam seção própria, com o
  selo "Em andamento" (sistemas próprios que vão ser integrados). No celular, o menu abre numa gaveta.
- Configurações → Menu: o admin master escolhe as seções (nome, ícone, ordem, situação), cria e apaga seções e
  decide em qual seção fica cada tela, ou se ela sai do menu. Cada pessoa continua vendo só as telas do perfil dela.
- CRM (antes BestPipe) em duas partes: o CRM próprio, onde o time vai atuar, alimentado pelas bases do sistema (lead
  novo e tentativa de contato já vêm das bases), e a conferência com os dados que ainda chegam do Pipedrive.
- Pipeline passa a se chamar Funil na nova versão (dados do Pipedrive).
- Andamento da 2.0: porcentagem pronta em destaque no topo de todas as telas (para administradores), backlog por
  fase que o administrador atualiza, sistemas em integração e o log das versões da 2.0.
- Login com o nome BestPipe, botão de olho para conferir a senha (em todos os campos de senha) e a vinheta do
  BestPipe logo depois de entrar, uma vez por sessão (com "Pular").

## [2.0.0-alfa.4] — 18/12/2026 · O sistema atual mora na nova versão
- Os endereços do sistema atual (/metas, /fila, /ligacoes, /usuarios…) abrem a mesma tela na nova versão, com os
  mesmos filtros; links antigos, favoritos e notificações continuam funcionando. Webhook e tarefa diária do
  Pipedrive não mudam.
- Chave "Sistema atual" em Configurações → Versões: religa o 1.x nos endereços de sempre, na hora e sem deploy, se
  for preciso voltar.
- Perfil de cada pessoa do time: Mikael Fernandes e Paulo Victor como SDR; Thiago Pereira e Ramon Capone como
  closer; Leina e Filipe Figueiredo como gestor; André Perdomo e Ramon Sereno como usuário. O login de cada um é
  achado pelo vínculo com o Pipedrive, pelo e-mail ou pelo nome; administradores e quem já tinha perfil salvo não
  mudam.
- Gestor vê os números do time inteiro em Metas, Ligações e Fila, mesmo ligado a um usuário do Pipedrive.

## [2.0.0-alfa.3] — 18/12/2026 · V0 no ar para o time
- O login agora cai na nova versão. O sistema atual continua no ar, igual, no endereço de sempre (link "Sistema
  atual" no menu).
- Comercial traz todas as telas do sistema atual: Fila, Bases, Ligações, Metas, Pipeline e Envios, ao lado do
  Painel, BestPipe, Resumo do mês, COF e Comissões. É o mesmo código e os mesmos dados, só dentro da moldura nova;
  nada muda no que chega do Pipedrive.
- Configurações reúne Usuários, Perfis de acesso, Integração, Alertas, Versões e o andamento da 2.0.
- Perfis de acesso: Administrador (tudo), Gestor (sub-admin: tudo menos configurações), SDR e Closer (só as
  próprias metas e ligações, como hoje), Usuário (telas de trabalho do comercial) e Personalizado (seção por
  seção). Sem perfil salvo, cada pessoa recebe o mesmo acesso que já tinha no sistema atual.
- Moldura no estilo do BestPipe: menu lateral claro com o Comercial em destaque e as seções na horizontal no topo,
  conteúdo na largura toda da tela, menu recolhível (só ícones) e animações leves na troca de aba e na entrada da
  página (desligadas para quem pede menos movimento).

## [2.0.0-alfa.2] — 18/12/2026 · V0 nativa da nova versão
- As áreas da nova versão viraram telas do próprio sistema (nada mais hospedado), lendo os dados do sistema atual
  ao vivo, no mesmo banco e só para leitura: o que entra na prospecção ativa aparece na 2.x na hora.
- Comercial → Painel: reuniões realizadas × meta, conformidade, ligações do mês, bases e funis do Pipedrive.
- Comercial → Prospecção ativa: meta e conformidade por SDR, funil do mês e dos últimos 90 dias, ligações do mês,
  com navegação entre meses e atalhos para as telas do sistema atual.
- Comercial → Gestão de base: bases com contatos, trabalhados e prioridade, por canal.
- Comercial → BestPipe: quadro com os negócios abertos de cada funil do Pipedrive (parados destacados, ganhos e
  perdidos dos últimos 30 dias); o protótipo clicável fica como referência.
- Onboarding e Ongoing: mostram sozinhos o funil do Pipedrive com esse nome, quando existir.
- Simulador de funil nativo: mesmas contas do original, taxas reais do time ao lado de cada campo, botão "Usar os
  números reais" e cenário de cada pessoa salvo no banco.
- Metas do time nativas: meta mensal do time e de cada colaborador, totais e diferenças na hora, realizado do
  sistema atual ao lado; metas salvas na versão anterior continuam lá.
- Se uma leitura do sistema atual falhar, a tela da 2.x mostra o resto e não cai. O sistema atual e os dados do
  Pipedrive seguem intocados.

## [2.0.0-alfa.1] — 18/12/2026 · Começo da nova versão
Commit: `9f9aab805827de809ac0b4e13d742d5a1e97b577`
- Nova versão em /v2, só para administradores e admin master (SDR, closer e os outros perfis ainda não), convivendo com o sistema atual sem mexer nele nem nos dados que chegam do Pipedrive.
- Menu vertical com os 5 blocos da reunião de 18/12: Marketing, Comercial, Onboarding, Ongoing e Gestão à Vista; cada bloco abre num painel e tem abas no topo.
- Comercial: painel com os números reais do mês (lidos do sistema atual, sem alterar nada), BestPipe, prospecção ativa, COF e gestão de base.
- BestPipe (protótipo clicável do CRM) hospedado dentro do sistema, atrás do login de administrador.
- Gestão de rendimento: Simulador de funil comercial e metas do time, com as metas salvas no banco do sistema (todos os administradores veem os mesmos números).
- Nível admin master, o mais alto (marcado em Usuários ou pela variável SUPERADMIN_EMAILS): decide quem mais é master
  e, quando a nova versão abrir para o time, libera os outros perfis.
- Versionamento: número da versão na tela, este histórico e migrações de banco numeradas para as tabelas da nova versão.
- Plano do revamp (sistemas, blocos, perfis, fases até o fim de janeiro e decisões em aberto) em docs/revamp-v2.md; documentos do BestPipe em docs/bestpipe/.

## [1.0.3] — 18/12/2026 · Testes mais rápidos no deploy
- A suíte de testes ficou cerca de 5 vezes mais rápida: os testes rodam em paralelo (um processo por núcleo; no
  Postgres, cada processo com um banco próprio) e a senha dos usuários de teste usa um hash rápido (o lento de
  verdade, scrypt, tomava metade do tempo). O sistema no ar continua com o scrypt.
- Repositório renomeado para `DevBest-Franquias/sist-best-franquias`.
- O job das marcas de versão não falha mais quando o GitHub recusa uma marca por causa do arquivo de workflow.
- Deploy disparado pela própria sessão do Claude depois de cada push (sinal `repository_dispatch` "deploy") e conferido
  em `/versao.json`, que mostra, sem login, só a versão e o commit no ar.

## [1.0.2] — 18/12/2026 · Marcas de versão automáticas
- Depois de cada deploy, o workflow cria no Git a marca (tag) de cada versão nova do CHANGELOG, sem passo manual.
- Tela de versões mostra o commit das versões marcadas antes dessa automação.
- Deploy: o build já deixa de fora as pastas listadas no `.vercelignore` (antes elas entravam na função e o envio,
  que aplica o `.vercelignore`, não as mandava, e a Vercel parava com ENOENT).

## [1.0.1] — 18/12/2026 · Deploy pelo GitHub Actions
Commit: `3d37f6fa82ab6c7d037e00682c26127b5e42bfee`
- Publicação na Vercel pelo GitHub Actions, só depois dos testes passarem (SQLite e Postgres); pull request roda os testes.
- Cada pessoa commita no próprio nome: a integração Git da Vercel foi desligada e o deploy não envia o autor do commit.
- Rodapé mostra o commit publicado também no deploy pelo Actions.

## [1.0.0] — 18/12/2026 · Sistema atual (Prospecção ativa)
Commit: `ef7b8b77b9f2ebe22c734025eac7ac60d1c2de51`
- Foto do sistema antes do revamp: bases, ligações, WhatsApp, metas de reuniões realizadas com conformidade e meta reversa, pipeline, integração com o Pipedrive (webhook e conferência diária), fila e alertas.
- Daqui para frente, correções no sistema atual sobem para 1.0.1, 1.0.2…

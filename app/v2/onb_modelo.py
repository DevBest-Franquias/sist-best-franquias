"""O modelo de onboarding da Best Franquias, copiado do Pipedrive em 22/12/2026 ("Modelo de onboarding para
franqueados", 29 tarefas). Só a migração 19 lê este arquivo: depois dela o modelo é editado na tela Modelos.

Cada etapa: chave, semana, título, prazo em dias úteis depois do início (0 = no dia), chaves das etapas que vêm antes e
descrição. As datas e dependências são as do Pipedrive, inclusive onde o prazo é anterior ao da etapa que ela espera.
"""

NAME = "Modelo de onboarding para franqueados"

EVENT = ["Reunião de alinhamento realizada", "Franqueado ciente do passo a passo e prazos",
         "Envio dos exemplos/guia do evento inaugural", "Formato do evento definido (online / presencial)",
         "Local reservado", "Data e hora confirmados", "Envio dos materiais personalizados ao franqueado",
         "Franqueado providencia impressão/produção dos materiais", "Recebimento e aprovação dos materiais produzidos",
         "Evento realizado", "Registro dos resultados"]

STEPS = [
    ("boas_vindas", 1, "Enviar mensagem de boas vindas", 0, (), """Olá, [Nome]! Tudo bem?
Meu nome é Matheus Sant'Ana e estou passando para te desejar boas vindas à família Best Franquias! Estamos muito felizes com a sua chegada e com a sua decisão de investir conosco! 🎉
Você teria uns minutinhos pra gente conversar sobre o início da sua implantação?"""),
    ("reuniao", 1, "Reunião online para alinhamento de implementação", 2, (), """Uma conversa conduzida, com um único material visual leve de apoio — não um PPT com várias telas, mas uma espécie de "mapa do caminho": uma linha do tempo simples (pode ser 1 slide ou uma imagem no Canva) mostrando as próximas 4 semanas e os grandes marcos (CNPJ, treinamento presencial, kit de marca, lançamento). Você compartilha a tela só nesse momento da reunião, o resto é conversa natural.

Estrutura sugerida da reunião (~45-60 min)

1. Abertura (5 min)
Boas-vindas pessoais, parabenizar pela decisão, quebrar o gelo. Tom caloroso, não protocolar.

2. Confirmação do que já foi decidido (5-10 min)
Reconfirmar modelo escolhido (Home Office ou Escritório), unidade/território, dados cadastrais básicos — evita retrabalho e mostra que vocês estão alinhados desde o início.

3. Visão geral do caminho à frente (10 min)
Aqui entra o apoio visual. Mostrar as 4 semanas do cronograma de implantação em blocos macro (fundamentos legais → infraestrutura → treinamento na sede → lançamento), sem entrar em detalhe operacional — o detalhe vem no cronograma que será enviado logo depois.

4. Papéis e responsabilidades (10 min)
O que é responsabilidade do franqueado (contador, CNPJ, equipamentos, seguro) vs. o que a Best Franquias conduz (acessos, treinamento, materiais, suporte). Esse ponto costuma gerar dúvida e vale reforçar com clareza.

5. Prazos críticos e não-negociáveis (5 min)
Ex.: aprovação obrigatória no treinamento presencial para liberar a inauguração, prazo do seguro (30 dias), internet mínima exigida no home office. São pontos que geram problema depois se não forem ditos cedo.

6. Espaço para dúvidas e ansiedades (10 min)
Perguntar abertamente: "o que está passando pela sua cabeça agora?", "tem algo que te deixa inseguro nesse processo?" — normalmente aqui saem as dúvidas reais.

7. Próximos passos imediatos (5 min)
O que ele precisa fazer nos próximos 2-3 dias (ex.: procurar contador, começar CNPJ) e confirmar quando o cronograma formal e a data do treinamento presencial serão enviados.

-----------------------------------
Enviar esse documento ao cliente
https://drive.google.com/drive/folders/1TCfmonRVh9_YX3U7krs14izYmDql_lgt?hl=pt-br
- Alinhar na reunião a visita presencial para treinamento
- Lembrar de criar outro encontro online para alinhar o evento inaugural e seu planejamento"""),
    ("formulario", 1, "Preenchimento do formulário inicial", 1, ("boas_vindas",),
     "Cadastrar o novo franqueado no sistema da Best Franquias e encaminhar o link do formulário para o cliente"),
    ("contabilidade", 1, "Contratar escritório de contabilidade", 4, (), """Precisa ser feito antes da abertura do CNPJ caso precise de orientação, ou após caso não precise ou já tenha um CNPJ.
Apenas recomendamos e pedimos que faça como achar melhor."""),
    ("outlook", 1, "Solicitar ao TI a criação do e-mail Outlook", 2, ("formulario",), """Solicitar via e-mail para: ti.infra@investsmart.com.br | cc para angelo.neves@investsmart.com.br
Mensagem:

Olá pessoal. Por favor criar o e-mail abaixo dando apenas a liberação ao outlook.

Nome da unidade: Unidade (número da unidade) - (Nome do franqueado responsável)
E-mail: (email best franquias)

Este e-mail terá as mesmas liberações e recursos dos outros e-mails da Best Franquias
Por favor, encaminhe temporariamente todos os e-mails recebidos por este email criado para: onboarding@bestfranquias.com.br

Por favor me responda a esse e-mail confirmando o cadastro após ser cadastrado.

Um abraço."""),
    ("academy", 1, "Acesso ao SmartAcademy", 3, ("outlook",), """Logo após a criação do e-mail do franqueado. Enviar um email para o treinamento.comercial@investsmart.com.br com as informações:
- Nome completo
- Email
- Informar que é para cair nos treinamentos da Franquia. Pode ser também solicitado via Iris selecionando "Treinamento comercial" que é mais rápido"""),
    ("instagram", 1, "Criação e configuração do Instagram", 9, ("outlook",), ""),
    ("nf", 1, "Solicitar NF do franqueado", 19, (), """Processo que será pensado em automatizar

Enviar email para edivania.rafael@investsmart.com.br e colocar em cc email do financeiro@investsmart.com.br

Assunto: Solicitação de NF do franqueado(a) - (Nome do franqueado)

Bom dia! Boa tarde!

Segue a solicitação de NF do franqueado abaixo:

- Nome completo
- CPF / CNPJ (um ou outro)
- Endereço Completo
- Valor da nota
- Forma de pagamento [ex: Crédito recorrente - 12 parcelas]

[ANEXAR CONTRATO CFE DO DOCUSIGN]

(se ela reclamar):
/// o primeiro recebimento foi no dia [ data do 1 pag ] no valor de [ Valor do pagamento ] ANEXAR PRINT ///

Enviar NF para o franqueado após receber"""),
    ("cnpj", 2, "Abertura de CNPJ / Acréscimo de CNAE", 14, ("contabilidade",), """- Após assinatura do contrato e aditivos, e pagamento. CNAE necessário: 74.90-1-04 - Atividades de intermediação e agenciamento de serviços e negócios em geral, exceto imobiliários.
- Sugerir que busque um contador para auxiliar
- Ver se no CNPJ do franqueado tem o CNAE necessário, que é o 74.90-1-04. Importante ressaltar que a decisão de se poderá ser usado o mesmo CNPJ é da Franqueadora, identificando se o negócio atual da empresa do Franqueado tem alguma relação com a da Franquia"""),
    ("cadastro_dp", 2, "Cadastro do e-mail, filial e sigla única do DP", 14, ("formulario", "outlook", "cnpj"), """Enviar uma solicitação por ticket como "Alteração cadastral" no link: https://crm.hub-bnk.com/marketplace/app/683/

Texto pro card:
Atenção: Coloquei o tipo de colaborador Backoffice pois não tinha a opção desejada. Nesse caso será a criação de um novo franqueado, conforme conversamos. Se quiserem colocar essa opção pode ser uma boa. Em anexo está as informações que a Julia disse que precisava para realizar o cadastro, assim como os documentos necessários em anexo.

As informações são geradas via planilha de franqueados ativos

Futuramente automatizaremos"""),
    ("comissao", 2, "Cadastrar comissão dos franqueados", 14, ("cadastro_dp", "outlook"), """Logo após a criação do e-mail. Enviar a solicitação para o e-mail: pedro.dantas@investsmart.com.br

Enviar:
Email do franqueado
Sigla única
% (sempre 65%)"""),
    ("bittrix", 2, "Acesso ao Bittrix", 6, ("outlook", "cadastro_dp"), """Solicitar ao time de processos via Bitrix após a criação do email pelo DP. Solicitar pelo link https://ti.investsmart.com.br/

Solicitar mudança do acesso do Bitrix para o de gestão de leads do franqueado e cadastrar filial para ser randômico na distribuição de leads para Be Smart (caso de fato não esteja acontecendo assim)

Enviar logo após a criação do e-mail do franqueado. Enviar solicitação pelo link https://crm.hub-bnk.com/marketplace/app/619/

ENVIAR
TELEFONE
NOME COMPLETO
EMAIL
SIGLA"""),
    ("hubsmart", 2, "Acesso ao HubSmart", 6, ("outlook", "cadastro_dp"),
     "Solicitar a criação ao time de tecnologia após ser criado o e-mail pelo DP - "
     "https://crm.hub-bnk.com/marketplace/app/733/"),
    ("splitc", 2, "Acesso ao Split C e Smart C", 6, ("cadastro_dp",), """Fluxo Split C e Smart C:
Enviar um ticket para https://crm.hub-bnk.com/marketplace/app/579/ solicitando o cadastro e enviando as informações:
- Nome completo do franqueado:
- E-mail do Franqueado:
- Líder responsável: Ramon Sereno
- E-mail do líder responsável: ramon.sereno@bestfranquias.com.br"""),
    ("treino_academy", 2, "Treinamentos da SmartAcademy", 19, ("academy",),
     "O franqueado precisa completar todos os treinamentos até o fim da implantação"),
    ("presencial", 2, "Treinamento presencial", 19, ("reuniao",), """📋 Antes da visita
2. Preparar materiais visuais para a TV
- Criar imagem de boas-vindas → Canva
- Montar PPT com a foto do franqueado → Google Slides

3. Carta de boas-vindas
Criar e imprimir usando o modelo → Word

4. Brindes
- Fazer caneca personalizada
- Fazer Azulejo
- MousePad
- Caderno de anotações
- Caneta
- Fundo de tela pra computador
- Porta caneta Roxo (Pensar)

5. Café da manhã
Comprar bolo e alguns quitutes
Solicitar balas e chocolates na copa (29 andar ou 30)

6. Reservar a sala
- Reservar no Deskbee com antecedência
- Confirmar check-in em no máx. 10 min

7. Acesso na portaria
- Enviar mensagem para a recepção da InvestSmart solicitando o link de convidado
- Enviar esse link ao franqueado no dia da visita

8. Cronograma
Organizar e enviar o cronograma de implantação → Canva

-----------------------------------
✅ No dia — Sala reservada com:
- Música ambiente
- Imagem de boas-vindas na TV
- Lanches prontos
- Presentes separados"""),
    ("numero", 3, "Definir número profissional", 12, (), "Obrigatoriamente uma conta business"),
    ("whatsapp", 3, "Auxiliar na configuração do perfil business do WhatsApp", 14, ("numero",), """- Analisar o manual de boas práticas do perfil do WhatsApp (encontra-se no drive liberado para franqueados)
- Não esquecer de validar o manual junto ao que o franqueado configurou

Validação final (obrigatória)
11. Comparar com o Manual de Boas Práticas do Perfil
Depois que o franqueado finalizar a configuração, você (Best Franquias) deve validar item a item:
[ ] Nome da empresa está no padrão exigido?
[ ] Foto de perfil é a foto comercial oficial, sem alterações?
[ ] Categoria do negócio está correta?
[ ] Descrição segue o texto/tom aprovado?
[ ] Dados de contato (e-mail, site, endereço) estão corretos e atualizados?
[ ] Nenhum uso indevido da marca (cores, proporção do logo, textos não autorizados)?

12. Registrar a validação
- Marcar a etapa como concluída no cronograma de implantação apenas após essa checagem
- Se houver ajustes necessários, orientar o franqueado a corrigir antes de liberar o número para uso com clientes"""),
    ("sistema_best", 3, "Enviar ao franqueado acesso ao Sistema Best", 14,
     ("splitc", "bittrix", "academy", "hubsmart"), """Após a criação de todos os acessos. Editar no link e enviar o PDF ao cliente https://bankrio-my.sharepoint.com/personal/ramon_sereno_bestfranquias_com_br/_layouts/15/doc.aspx?sourcedoc={aebee94a-a8ee-4110-8014-e77e2205d960}&action=edit

--------------
ACESSO:
Sistema Best"""),
    ("briefing", 3, "Briefing e reunião sobre o evento inaugural", 14, (),
     "Reunião voltada para explicar a importância do evento inaugural da franquia, esclarecer dúvidas e dar início ao "
     "planejamento e estruturação do evento"),
    # sem prazo no Pipedrive: fica do briefing até o fim da implantação
    ("evento", 3, "Planejamento e execução do evento inaugural", (14, 19), (), ""),
    ("conta_pj", 4, "Abertura de conta bancária PJ e solicitação de dados", 16, ("cnpj",),
     "Após abertura do CNPJ. Recomendar que abra no banco de preferência dele"),
    ("dp_cnpj", 4, "Informar o DP o CNPJ e dados bancários do CNPJ", 18, ("conta_pj",), """Enviar uma solicitação por ticket como "Alteração cadastral" no link: https://crm.hub-bnk.com/marketplace/app/683/

Informações:
- E-mail do usuário
- CNPJ da filial
- Conta bancária (Agência, conta e código pix)"""),
    ("sap", 4, "Cadastrar franqueado no SAP", 19, ("conta_pj",), """Enviar email pra contasapagar@investsmart.com.br com:
- Nome completo do cliente
- Email
- CNPJ
- Dados bancários (PJ)
- Endereço completo ( IGUAL CNPJ )"""),
    ("aditivo", 4, "Aditivo PF > PJ", 19, ("cnpj",), ""),
    ("cof", 4, "Atualizar COF", 19, (), """Acrescentar o novo franqueado na COF | Atualizar a COF no docusign

- Entrar no link do OneDrive da COF - https://bankrio-my.sharepoint.com/my?id=%2Fpersonal%2Framon%5Fsereno%5Fbestfranquias%5Fcom%5Fbr%2FDocuments%2FBest%20Franquias%20%28Ramon%29%2FCOF%20e%20Contratos%2FCOF&viewid=ac60716f%2D24de%2D4a0d%2D9900%2D2515bdebff20
- Acessar a pasta referente ao modelo
- Acessar a COF mais recente
- Buscar tabela franqueados ativos
- Adicionar linhas com infos dos franqueados"""),
    ("contrato_social", 4, "Solicitar contrato social ao franqueado", 19, (), ""),
    ("seguro", 4, "Contratar o seguro de responsabilidade civil", 19, ("cnpj",), """Seguro de responsabilidade civil (seguro RC) é uma proteção financeira que reembolsa o segurado caso ele seja responsabilizado por causar danos involuntários — materiais, corporais ou morais — a outras pessoas

De acordo com a Superintendência de Seguros Privados (SUSEP), esse tipo de apólice serve para salvaguardar o patrimônio pessoal ou da empresa contra despesas inesperadas com indenizações e custos de defesa jurídica"""),
    ("termo", 4, "Assinar termo de viabilidade de equipamentos", 19, ("seguro",), ""),
]
CHECKLISTS = {"evento": EVENT}

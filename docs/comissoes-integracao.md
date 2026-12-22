# Comissões dentro do BestPipe

Plano para o sistema de comissões (`DevBest-Franquias/comissoes-best-franquias`) rodar nativo no BestPipe, com o mesmo
caminho usado na COF. Levantado em 22/12/2026, a partir do código (último commit lido: `a18163e`).

**Situação (22/12/2026):** fases 1 e 2 prontas, com os dados reais conferidos ao centavo e os 82 arquivos no bucket.
Fases 3 (gravação) e 4 (franqueado e links) prontas e travadas: o sistema atual continua valendo, e só o admin master
grava, num teste que se desfaz. Falta a virada (fase 5).

## O que existe hoje

| Peça | Hoje | No BestPipe |
|---|---|---|
| Telas | Uma página em JS puro (`frontend/app.js`, 4 mil linhas), na Vercel | A mesma página, dentro da moldura do BestPipe |
| API | Hono no Cloudflare Workers (`api/src/index.ts`, 1,2 mil linhas) | Reescrita em Python (Flask), com os mesmos endereços e respostas |
| Banco | Cloudflare D1 (SQLite), 38 migrações | Postgres do BestPipe, tabelas `v2_com_` com os ids de lá |
| Arquivos | R2 `comissoes-best-arquivos` | O mesmo bucket |
| Login | Próprio: administrador, operador e franqueado | Time: login do BestPipe. Franqueado: ver decisão 1 |

Áreas: painel, vendas e parcelas, análises, regra de comissões, simulador, comparativo SplitC, notas fiscais, franquias,
ranking, configurações e o link público em que o franqueado registra a venda.

## O que muda em relação à COF

1. **As regras de tela e os PDFs já estão no navegador.** Na COF foi preciso refazer telas e PDFs. Aqui a página pede os
   dados à API e faz contas e PDFs sozinha; portar a API com as mesmas respostas mantém tudo igual.
2. **O franqueado faz login.** Na COF, quem é de fora só abre links com token. No BestPipe de hoje, um login sem função
   definida cai no perfil "Usuário", que vê fila, bases e ligações do comercial.
3. **O banco não aceita conexão direta.** O D1 é lido pela API do Cloudflare, com um token só de leitura.
4. **Limite de 4,5 MB por requisição na Vercel**, e os anexos vão até 10 MB. O navegador envia e baixa direto do R2 por
   link assinado, como nos modelos de COF.
5. **É dinheiro.** Repasse, royalties e notas precisam bater ao centavo antes de ligar.

## Decisões

1. **Entrada do franqueado: alternativa A** (22/12/2026). O endereço atual fica só para ele, separado do BestPipe e lendo
   os dados daqui. Um domínio próprio (C) pode ser somado depois.
2. **Telas.** Recomendado: levar as telas atuais primeiro e passar cada uma para o visual do BestPipe depois da virada.
3. **Quem do time entra.** Proposta: na virada, só quem já tem login de administrador ou operador no comissões, ligado pelo
   e-mail. Hoje a função Gestor já inclui a seção Comissões; ela não deve abrir sozinha com dados financeiros.
4. **Alterações no sistema atual.** Correção continua; função nova só no BestPipe a partir da fase 2, senão cada mudança é
   feita duas vezes.

## Franqueado: alternativas

| | Como fica | A favor | Contra |
|---|---|---|---|
| A. Endereço atual só para franqueados (recomendada) | `comissoes-best-franquias.vercel.app` continua no ar, só com as telas do franqueado, e passa a buscar os dados na API do BestPipe | Nada muda para ele; nenhum link quebra; não vê nome nem tela do BestPipe; um banco só | Mais um projeto na Vercel para manter |
| B. Mesmo endereço do BestPipe | `sist-bestpipe.vercel.app/comissoes` | Um projeto só | Mostra ao franqueado o endereço do sistema interno; links antigos dependem de redirecionamento |
| C. Domínio próprio da Best | Igual à A, com um endereço como `franqueado.bestfranquias.com.br` | Melhor para a marca | Depende de configurar o domínio; pode ser somado à A depois |
| D. Sistema antigo inteiro só para franqueados | Dois sistemas e dois bancos | Nenhuma obra agora | Venda, parcela e nota precisariam ser sincronizadas nos dois sentidos; risco de valor divergente |

Em qualquer uma, o franqueado tem conta própria, fora dos usuários do BestPipe.

A decisão não trava as fases 1 a 3, mas trava a virada: o franqueado registra venda pelo link e envia apólice e análise.
Se o time passar para o BestPipe e ele continuar no banco antigo, esses registros não chegam ao time.

## Fases

| Fase | Entrega | Pronta quando |
|---|---|---|
| 1. Dados e arquivos | Tabelas `v2_com_`, botão que espelha o D1 (pode repetir; o que foi excluído lá sai daqui) e conferência dos arquivos no R2 | Quantidades e somas em centavos iguais por tabela, mês e unidade |
| 2. Time, só consulta | Leituras da API em Python e as telas em *Ongoing → Comissões* | Mesmas respostas da API atual para os mesmos dados |
| 3. Gravação | Vendas, parcelas, notas, SplitC, franquias e configurações, travadas até a virada | Cada rota de escrita com teste e com resultado igual ao da API atual |
| 4. Franqueado e público | Entrada do franqueado, link de venda e link do anexo da nota, travados até a virada | Franqueado não alcança outra unidade nem o resto do BestPipe (teste por rota) |
| 5. Virada | Chave em Dados e integrações: cópia final e só liga se conferir; dá para desfazer | Links antigos abrindo no BestPipe |

Conferência das fases 2 e 3: rodar a API atual localmente com os mesmos dados fictícios e comparar as respostas, rota por
rota, com a versão em Python.

## Links que não podem quebrar

Na alternativa A eles continuam no mesmo endereço. Na B, o sistema antigo redireciona `/:path*` para `/comissoes/:path*`.

- link de venda do franqueado, `/#/registrar/<token>` (o navegador mantém o trecho depois do `#` no redirecionamento);
- `/api/publico/anexo/<token>`, que está nos PDFs já enviados ao financeiro;
- `/api/arquivos/<id>`, que está nos PDFs de análise e pede login.

## Falta confirmar

- Tamanho da resposta de `/api/dados` com os dados reais: ela traz tudo de uma vez e precisa caber nos 4,5 MB.

## Fase 1: como usar

Na Vercel, no projeto do BestPipe (Environment Variables), e depois rodar o deploy de novo:

| Variável | O que é |
|---|---|
| `COM_D1_TOKEN` | Token do Cloudflare com a permissão **D1 Read**, só na conta do sistema de comissões |
| `COM_CF_ACCOUNT_ID` | Id da conta do Cloudflare. Só se não for a mesma do R2 da COF (`R2_ACCOUNT_ID`) |
| `COM_R2_ACCESS_KEY_ID` e `COM_R2_SECRET_ACCESS_KEY` | Chave do R2 com leitura do bucket `comissoes-best-arquivos`. Só se a chave da COF não alcançar esse bucket |

Em Configurações → Dados e integrações → Comissões (só o admin master): **Trazer os dados** e **Conferir arquivos no R2**.

- As tabelas `v2_com_` têm os nomes e colunas de lá (`app/v2/com_tabelas.py`); a cópia está em `app/v2/com_copia.py`.
- Senhas, sessões e tentativas de login não são lidas.
- A conferência compara contas feitas nos dois bancos: linhas por tabela e soma em centavos de vendas, parcelas e notas.
- Se o sistema de lá ganhar tabela ou coluna nova, o quadro avisa que ela não está vindo.

## Fase 2: como funciona

- Ongoing → Comissões abre as telas do sistema atual num quadro dentro do BestPipe, para os estilos não se misturarem.
- **Quem entra:** quem é administrador ou operador ativo no sistema de comissões, com o mesmo e-mail do BestPipe, e o admin
  master. Ter a função Gestor não basta. Operador não vê regras, configurações nem links, como lá.
- **Só consulta:** não existe rota que grave. Os botões de criar e editar aparecem, mas ao salvar a tela avisa para usar o
  sistema atual. O PDF da solicitação de pagamento também depende de gravação e fica para a fase 3.
- **Quando as telas mudarem lá:** `python scripts/comissoes_telas.py ../comissoes-best-franquias`. Ele recria
  `public/static/comissoes/` e `app/v2/com_regras.json` (não edite à mão). Ajustes do BestPipe: `public/static/comissoes.css`.
- A tabela de regras fica em `app/`, fora dos arquivos públicos, e só sai pela rota de administrador.
- Conferência feita com a API original rodando localmente e os mesmos dados fictícios: 171 leituras, como administrador e
  como operador, em SQLite e Postgres, com respostas iguais. A única diferença é a ordem das categorias dentro de cada
  fornecedor, que aqui segue a ordem do cadastro de categorias.

## Fase 3: como funciona

- As regras de gravação estão em `app/v2/com_escrita.py`, com a mesma validação e as mesmas mensagens da API de lá.
- **Três situações** (AppSetting `v2.comissoes`): consulta (padrão), teste e ligado. A trava é do servidor e vale para
  toda rota que grava.
- **Teste:** Configurações → Dados e integrações → Comissões → Testar gravação. Só o admin master grava. Encerrar teste
  traz os dados do sistema atual de novo e apaga o que foi gravado. Arquivo enviado no teste vai para a pasta `teste/` do
  bucket e pode ficar lá; os arquivos do sistema atual nunca são apagados.
- **Ligado:** quem liga é a virada (fase 5). A partir daí a cópia é recusada, porque apagaria o que foi criado aqui.
- **Arquivos:** a chave do R2 precisa de *Object Read & Write*. Acima de 4 MB (limite da Vercel) o navegador envia direto
  ao bucket, que precisa liberar no CORS o `PUT` vindo do endereço do BestPipe.
- **Anexo da nota sem login:** `/comissoes/anexo/<token>`, o link que vai no PDF de solicitação de pagamento.
- **Diferenças de propósito:** não há senha (administrador e operador entram com o login do BestPipe de mesmo e-mail);
  acesso novo de franqueado é recusado até a decisão; "hoje" é a data de Brasília (lá é a de Londres, que vira às 21h).
- Não vieram, porque nenhuma tela usa: comparativos antigos, % por produto da unidade e pagar o mês inteiro.
- Conferência: 173 gravações iguais na API original e aqui, válidas e inválidas, comparando as respostas e depois todas
  as tabelas linha a linha, em SQLite e Postgres. Só uma resposta mudou: excluir uma planilha que também é apólice de uma
  venda dá erro lá; aqui a planilha sai do mês e o arquivo continua na venda.

## Fase 4: como funciona

- `app/v2/com_publico.py` responde em `/comissoes/api/...` com os mesmos caminhos da API de lá. Antes da virada, tudo ali
  dá 404 (menos o anexo da nota, que abre também no teste de gravação).
- **Conta própria:** e-mail e senha do franqueado ficam em `v2_com_usuarios` e `v2_com_senhas`; a sessão, em
  `v2_com_sessoes`, com cookie próprio (`com_sid`, 7 dias). Entrar ali não abre nada do BestPipe, e o login do BestPipe
  não vale ali. Cinco senhas erradas bloqueiam o acesso por 15 minutos.
- **O que ele alcança:** só a própria unidade, sempre a da sessão. Lê os dados, os arquivos e a regra das vendas dela;
  insere apólice em venda sem apólice; cria, edita e exclui análises; troca a própria senha e a foto. Todo o resto é
  recusado, e há teste para cada rota de gravação do time.
- **Link de venda** (`/#/registrar/<token>`): entra como venda nova, sem parcelas, até 50 por dia e por unidade.
- **Senha:** o administrador define em *Comissões → Configurações → Acessos*.
- **Diferenças de propósito:** arquivo vazio é recusado, e a foto precisa ser um arquivo enviado por ele (lá aceitava
  qualquer arquivo de imagem cujo id fosse conhecido).
- Conferência: 92 ações do franqueado e do link na API original e aqui, em SQLite e Postgres, com o mesmo resultado nas
  tabelas; fora as diferenças acima, só mudam textos de recusa. A tela atual dele também foi aberta no navegador lendo a
  API daqui.

## Fase 5: o que a virada precisa fazer

1. Cópia final conferida e `v2.comissoes` em "ligado".
2. **Senhas dos franqueados:** a cópia não lê senhas. Ou a virada traz os códigos (PBKDF2-SHA256, 100 mil iterações, a
   conferência precisa aceitar esse formato) e ninguém troca nada, ou o administrador define uma senha nova para cada um.
3. No projeto antigo da Vercel (`frontend/vercel.json`), `/api/:path*` passa a apontar para
   `https://sist-bestpipe.vercel.app/comissoes/api/:path*`. A tela dele precisa do envio direto para arquivos acima de
   4 MB (`/arquivos/envio` e `/publico/<token>/envio`) e de avisar o time para usar o BestPipe.
4. CORS do bucket com `PUT` dos dois endereços: o do BestPipe e o do franqueado.
5. `/api/arquivos/<id>` dos PDFs antigos só abre para o franqueado; o time abre pelo BestPipe.

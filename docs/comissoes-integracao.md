# Comissões dentro do BestPipe

Plano para o sistema de comissões (`DevBest-Franquias/comissoes-best-franquias`) rodar nativo no BestPipe, com o mesmo
caminho usado na COF. Levantado em 22/12/2026, a partir do código (último commit lido: `a18163e`).

**Situação (22/12/2026):** fases 1 e 2 no BestPipe (2.0.0-alfa.56 e alfa.58), esperando as variáveis na Vercel para
trazer os dados. Tudo só consulta: o sistema atual continua valendo. Franqueado sem acesso: a forma de entrada ainda está
em decisão.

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

1. **Entrada do franqueado: em aberto** (22/12/2026). Até decidir, nenhum franqueado entra no BestPipe. Ver abaixo.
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
| 4. Franqueado e público (depois da decisão) | Entrada do franqueado, link de venda e link do anexo da nota, travados até a virada | Franqueado não alcança outra unidade nem o resto do BestPipe (teste por rota) |
| 5. Virada | Chave em Dados e integrações: cópia final e só liga se conferir; dá para desfazer | Links antigos abrindo no BestPipe |

Conferência das fases 2 e 3: rodar a API atual localmente com os mesmos dados fictícios e comparar as respostas, rota por
rota, com a versão em Python.

## Links que não podem quebrar

Na alternativa A eles continuam no mesmo endereço. Na B, o sistema antigo redireciona `/:path*` para `/comissoes/:path*`.

- link de venda do franqueado, `/#/registrar/<token>` (o navegador mantém o trecho depois do `#` no redirecionamento);
- `/api/publico/anexo/<token>`, que está nos PDFs já enviados ao financeiro;
- `/api/arquivos/<id>`, que está nos PDFs de análise e pede login.

## Falta confirmar

- Se o R2 do comissões está na mesma conta do Cloudflare da COF, e se a chave que o BestPipe usa alcança esse bucket.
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

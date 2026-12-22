# Comissões dentro do BestPipe

Plano para o sistema de comissões (`DevBest-Franquias/comissoes-best-franquias`) rodar nativo no BestPipe, com o mesmo
caminho usado na COF. Levantado em 22/12/2026, a partir do código (último commit lido: `a18163e`). Nada foi feito ainda.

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

1. **Entrada do franqueado.** Recomendado: portal separado (`/comissoes`), com contas próprias (`v2_com_acesso`), fora dos
   usuários do BestPipe. Um erro de permissão no CRM não alcança o franqueado. As senhas atuais (PBKDF2-SHA256)
   continuam valendo.
2. **Telas.** Recomendado: levar as telas atuais primeiro e passar cada uma para o visual do BestPipe depois da virada.
3. **Quem do time entra.** Proposta: na virada, só quem já tem login de administrador ou operador no comissões, ligado pelo
   e-mail. Hoje a função Gestor já inclui a seção Comissões; ela não deve abrir sozinha com dados financeiros.
4. **Alterações no sistema atual.** Correção continua; função nova só no BestPipe a partir da fase 2, senão cada mudança é
   feita duas vezes.

## Fases

| Fase | Entrega | Pronta quando |
|---|---|---|
| 1. Dados e arquivos | Tabelas `v2_com_`, botão que copia do D1 (pode repetir, não apaga nada) e conferência dos arquivos no R2 | Quantidades e somas em centavos iguais por tabela, mês e unidade |
| 2. Time, só consulta | Leituras da API em Python e as telas em *Ongoing → Comissões* | Mesmas respostas da API atual para os mesmos dados |
| 3. Gravação | Vendas, parcelas, notas, SplitC, franquias e configurações, travadas até a virada | Cada rota de escrita com teste e com resultado igual ao da API atual |
| 4. Franqueado e público | Portal, link de venda e link do anexo da nota, travados até a virada | Franqueado não alcança outra unidade nem o resto do BestPipe (teste por rota) |
| 5. Virada | Chave em Dados e integrações: cópia final e só liga se conferir; dá para desfazer | Links antigos abrindo no BestPipe |

Conferência das fases 2 e 3: rodar a API atual localmente com os mesmos dados fictícios e comparar as respostas, rota por
rota, com a versão em Python.

## Links que não podem quebrar

O sistema antigo passa a só redirecionar `/:path*` para `/comissoes/:path*`:

- link de venda do franqueado, `/#/registrar/<token>` (o navegador mantém o trecho depois do `#` no redirecionamento);
- `/api/publico/anexo/<token>`, que está nos PDFs já enviados ao financeiro;
- `/api/arquivos/<id>`, que está nos PDFs de análise e pede login.

## Falta confirmar

- Se o R2 do comissões está na mesma conta do Cloudflare da COF, e se a chave que o BestPipe usa alcança esse bucket.
- Tamanho da resposta de `/api/dados` com os dados reais: ela traz tudo de uma vez e precisa caber nos 4,5 MB.

## Para começar a fase 1

Na Vercel, no projeto do BestPipe: um token do Cloudflare só com leitura do D1 e o acesso ao bucket. Os nomes das variáveis
entram no README junto com a fase 1. Segredo não vai para o código nem para o chat.

# Instruções para o Claude

## Git

- **Cada commit sai no nome de quem pediu o trabalho**: o nome e o e-mail da conta da pessoa no GitHub.
  Configure antes do primeiro commit em cada ambiente novo (a configuração não vai junto com o código):
  `git config user.name "..." && git config user.email "..."`.
  - Trabalhando com o Matheus: `Matheus Sant` / `matheus_santana@id.uff.br`.
  - Trabalhando com outra pessoa: os dados dela. Os do Matheus valem só para o trabalho dele.
  - Se não souber com quem está trabalhando, pergunte antes de commitar (não deduza pelo histórico do git).
  - Nunca use o e-mail padrão do ambiente. Claude entra só como coautor (`Co-Authored-By`).
  - A conta da empresa (devBestFranquias) deixou de ser obrigatória em 18/12/2026, quando o deploy passou
    para o GitHub Actions: a Vercel não vê mais o autor do commit.
- Trabalhe direto na `main`, sem pull request, salvo pedido em contrário. Nunca reescreva o histórico.
- Repositório: `DevBest-Franquias/sist-best-franquias` (antes `base-prospect-management`; o endereço antigo só redireciona).

## Deploy

- `.github/workflows/deploy-vercel.yml`: a cada push na `main`, roda os testes (uma vez, no Postgres) e publica
  na Vercel com a CLI e o segredo `VERCEL_TOKEN`. Pull request roda só os testes.
- O Actions tem cota grátis de uns 2.000 minutos por mês (uns 4 por entrega); em 12/2026 ela acabou e os deploys pararam.
  Com dois pushes seguidos, os testes do mais antigo são cancelados e ele vai ao ar junto com o seguinte (não é falha).
  Junte mudanças pequenas no mesmo push e não volte a dividir os testes ou as marcas em mais jobs.
- A integração Git da Vercel fica **desligada**; não religue (no plano Hobby ela barra commits de quem não é
  dono da conta). Configuração e problemas comuns: README → *Deploy pelo GitHub Actions*.
- Push feito por sessão do Claude na nuvem dispara o workflow (visto em 22/12/2026; antes não disparava). Depois do push:
  1. confira se apareceu a execução do commit: `gh api 'repos/DevBest-Franquias/sist-best-franquias/actions/runs?per_page=5'`.
     Só se ela não aparecer em 1 minuto, mande o sinal
     `gh api -X POST repos/DevBest-Franquias/sist-best-franquias/dispatches -f event_type=deploy` (responde 204): com as
     duas coisas, o mesmo commit é testado e publicado duas vezes e atrasa a fila;
  2. espere o `commit` de https://sist-bestpipe.vercel.app/versao.json ficar igual ao `git rev-parse HEAD`
     (testes + deploy levam alguns minutos);
  3. se não publicar em uns 15 minutos, peça para a pessoa olhar o Actions (o deploy falhou ou nem começou).
- Depois de mudar variável de ambiente na Vercel, rode o workflow de novo (não há "Redeploy" útil no painel).
- Actions de terceiros fixadas pelo hash do commit; ao atualizar, troque o hash e o comentário da versão.

## Projeto

- Flask + SQLAlchemy; produção na Vercel (time `best-franquias`, projeto `sist-best-franquias`, região `gru1`,
  https://sist-bestpipe.vercel.app/, antes prospeccaobestfranquias.vercel.app)
  com Postgres no Neon (projeto Prospect DB, conta da empresa). Detalhes e variáveis no README.
- Segredos nunca vão para o código nem para o chat.
- Testes:
  - Rode só os testes das funções mexidas, durante o trabalho e antes de enviar (ex.: mudança nas ligações não roda os
    da COF): `pytest tests/test_v2_ligacoes.py`. A suíte inteira fica com o Actions, a cada deploy.
  - Postgres só quando a mudança mexe em consultas ou modelos: `TEST_DATABASE_URL=postgresql://... pytest -n auto`
    (cada
    teste usa uma cópia do banco modelo do processo, `<nome>_gw0_modelo`). Mudança só de tela ou texto fica no SQLite;
    o Actions roda a suíte no Postgres antes de cada deploy (o SQLite só é testado aqui).
  - Não apague nem desligue testes para ganhar tempo.
  - O Postgres do Actions ordena texto com locale en_US (símbolos em ordem diferente do Python e do locale C): nos
    testes de ordenação, use nomes só com letras.
- Coluna nova em modelo existente: adicione em `NEW_COLUMNS` (`app/__init__.py`); o `create_all` não altera tabelas que já existem.
- Visual: design system Best Franquias (tokens em `public/static/brand/`), modos diurno e noturno.
- Textos da interface em português, com só a primeira letra maiúscula.

## Nova versão (2.x, em /v2)

- Plano e decisões: `docs/revamp-v2.md`. Os dados do Pipedrive e as tabelas do sistema atual (1.x) não podem ser
  afetados.
- Desde a V0 (2.0.0-alfa.3) todos entram e o login cai em `/v2`; o perfil de acesso (`app/v2/secoes.py`, tabela
  `v2_user_access`) decide as seções. As telas do sistema atual aparecem lá pelo mesmo código, registrado de novo
  em `/v2/...` (`app/v2/shell.py`). Desde a 2.0.0-alfa.4 os endereços antigos abrem a tela em `/v2`; a chave em
  Configurações → Versões (`app_setting` `v2.sistema_atual`) religa o 1.x sem deploy. Nos testes ele fica religado
  (conftest), para as rotas antigas seguirem testadas.
- Código novo em `app/v2/`, telas em `app/templates/v2/`, estilo em `public/static/v2.css`.
- Tabelas novas com prefixo `v2_` e migração numerada em `app/v2/migrations.py` (só acrescentar). Nunca alterar
  nem apagar tabela ou coluna do sistema atual por causa da 2.x; ela só lê esses dados.
- Comissões (`docs/comissoes-integracao.md`): desde a virada (22/12/2026) as telas do time são daqui e se editam direto em
  `public/static/comissoes/` (componentes e cores) e `public/static/comissoes.css` (visual do BestPipe). Cor nova entra
  como variável nos dois temas; os PDFs usam sempre o claro (`.pdf-rel`). As telas do franqueado ficam no repositório
  `comissoes-best-franquias`. A tabela de regras (`app/v2/com_regras.json`) é confidencial: nunca em `public/`.
- Versionamento: a cada entrega, suba o número em `app/version.py`, escreva a entrada no topo do `CHANGELOG.md` e
  commite. A marca no Git (tag `vX.Y.Z`) é criada no fim do job `deploy` do workflow, no primeiro deploy que traz
  o número novo; não crie marca à mão (sessão do Claude na nuvem não consegue enviar marcas). A linha `Commit:` do
  CHANGELOG é só das versões de antes dessa automação. 1.x = sistema atual, 2.x = nova versão.

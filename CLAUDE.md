# Instruções para o Claude

## Git

- Autor de todos os commits: **devBestFranquias <contato@bestfranquias.com.br>** (e-mail da conta da empresa).
  Antes de commitar, rode
  `git config user.name "devBestFranquias" && git config user.email "contato@bestfranquias.com.br"`.
  Nunca use outro e-mail (nem os pessoais antigos, nem o padrão do ambiente): a Vercel (plano Hobby)
  bloqueia o deploy quando o autor não é o dono da conta. Claude entra só como coautor (`Co-Authored-By`).
- Trabalhe direto na `main`, sem pull request, salvo pedido em contrário. Nunca reescreva o histórico.
- Repositório: `DevBest-Franquias/base-prospect-management`.

## Projeto

- Flask + SQLAlchemy; produção na Vercel (time Best Franquias, região `gru1`, https://prospeccaobestfranquias.vercel.app/)
  com Postgres no Neon (projeto Prospect DB, conta da empresa). Detalhes e variáveis no README.
- Segredos nunca vão para o código nem para o chat.
- Rode os testes antes de enviar: `pytest`. Mudanças em consultas ou modelos também contra Postgres:
  `TEST_DATABASE_URL=postgresql://... pytest`.
- Coluna nova em modelo existente: adicione em `NEW_COLUMNS` (`app/__init__.py`); o `create_all` não altera tabelas que já existem.
- Visual: design system Best Franquias (tokens em `public/static/brand/`), modos diurno e noturno.
- Textos da interface em português, com só a primeira letra maiúscula.

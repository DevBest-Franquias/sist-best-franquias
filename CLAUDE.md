# Instruções para o Claude

## Git

- Autor de todos os commits: **Matheus Sant <matheus_santana@id.uff.br>**. Antes de commitar, rode
  `git config user.name "Matheus Sant" && git config user.email "matheus_santana@id.uff.br"`.
  Nunca use outro e-mail (nem `saant6@gmail.com`, nem o padrão do ambiente): a Vercel (plano Hobby)
  bloqueia o deploy quando o e-mail do autor não está ligado à conta do GitHub.
- Trabalhe direto na `main`, sem pull request, salvo pedido em contrário.

## Projeto

- Flask + SQLAlchemy; produção na Vercel (região `gru1`) com Postgres no Neon. Detalhes no README.
- Rode os testes antes de enviar: `pytest`. Mudanças em consultas ou modelos também contra Postgres:
  `TEST_DATABASE_URL=postgresql://... pytest`.
- Coluna nova em modelo existente: adicione em `NEW_COLUMNS` (`app/__init__.py`); o `create_all` não altera tabelas que já existem.
- Visual: design system Best Franquias (tokens em `public/static/brand/`), modos diurno e noturno.
- Textos da interface em português, com só a primeira letra maiúscula.

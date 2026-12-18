# Versões

Histórico do que muda em cada versão. A tela **Nova versão → Versões** lê este arquivo.

- **1.x** é o sistema atual (Prospecção ativa), usado por todos. A 1.0.0 é a foto dele antes do revamp.
- **2.x** é a nova versão (revamp), só para administradores e admin master até ser liberada para o time. "alfa" = em construção.

Cada versão ganha uma marca no Git (tag `v1.0.0`, `v2.0.0-alfa.1`…), para dar para voltar exatamente a ela. Quem cria é o
workflow de deploy, no primeiro deploy que traz o número novo (suba o número em `app/version.py` e escreva a entrada aqui).
A linha `Commit:` só existe nas versões de antes dessa automação, para a marca ir no commit certo.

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

## [1.0.2] — 18/12/2026 · Marcas de versão automáticas
- Depois de cada deploy, o workflow cria no Git a marca (tag) de cada versão nova do CHANGELOG, sem passo manual.
- Tela de versões mostra o commit das versões marcadas antes dessa automação.

## [1.0.1] — 18/12/2026 · Deploy pelo GitHub Actions
Commit: `3d37f6fa82ab6c7d037e00682c26127b5e42bfee`
- Publicação na Vercel pelo GitHub Actions, só depois dos testes passarem (SQLite e Postgres); pull request roda os testes.
- Cada pessoa commita no próprio nome: a integração Git da Vercel foi desligada e o deploy não envia o autor do commit.
- Rodapé mostra o commit publicado também no deploy pelo Actions.

## [1.0.0] — 18/12/2026 · Sistema atual (Prospecção ativa)
Commit: `ef7b8b77b9f2ebe22c734025eac7ac60d1c2de51`
- Foto do sistema antes do revamp: bases, ligações, WhatsApp, metas de reuniões realizadas com conformidade e meta reversa, pipeline, integração com o Pipedrive (webhook e conferência diária), fila e alertas.
- Daqui para frente, correções no sistema atual sobem para 1.0.1, 1.0.2…

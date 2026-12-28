"""Nova versão (v2): perfis de acesso por seção (V0), telas do sistema atual dentro da moldura nova, convive com
o sistema atual, telas nativas que espelham
os dados dele, metas do time, simulador e versionamento."""

import json
import pathlib
from datetime import datetime, timedelta

from app import version
from app.models import (
    Activity,
    ActivityUpload,
    Base,
    Contact,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    SalesGoal,
    User,
    db,
    utcnow,
)
from app.v2 import migrations, secoes
from app.v2.migrations import MIGRATIONS, run_migrations
from app.v2.models import V2Document, V2SchemaMigration

from .conftest import login


def make_master(app, username="admin"):
    with app.app_context():
        user = User.query.filter_by(username=username).one()
        user.is_superadmin = True
        db.session.commit()


def add_user(app, username, admin=False, pd_role=None):
    """Usuário do sistema; com pd_role vira o login de um SDR/closer ligado ao Pipedrive, com o cargo salvo em
    Usuários (desde a 2.0.0-alfa.18 o cargo não vem mais do vínculo)."""
    with app.app_context():
        pd_id = None
        if pd_role is not None:
            pd_id = 900 + User.query.count()
            db.session.add(PipedriveUser(id=pd_id, name=username.title(), role=pd_role))
        user = User(username=username, name=username.title(), is_admin=admin, pd_user_id=pd_id)
        user.set_password("senha123")
        db.session.add(user)
        db.session.commit()
        if pd_role in ("sdr", "closer"):
            from app.v2 import secoes as _secoes

            _secoes.save_access(user, pd_role, [], None)
        return user.id


def test_v0_profiles_limit_sections(app, client, user_client):
    """V0: todo usuário entra na nova versão e o perfil de acesso decide as seções. SDR e closer, como no sistema
    atual, só as próprias metas e ligações; o usuário comum, as telas de trabalho; o administrador, tudo."""
    add_user(app, "sdr", pd_role="sdr")
    add_user(app, "closer", pd_role="closer")
    anonymous = app.test_client().get("/v2/")
    assert anonymous.status_code == 302 and "/login" in anonymous.headers["Location"]
    # administrador: entra pelo painel do CRM e vê as configurações
    assert client.get("/v2/").headers["Location"].endswith("/v2/crm/atividades")
    page = client.get("/v2/comercial/painel").get_data(as_text=True)
    assert "Administrador" in page and "Configurações" in page
    assert "/v2/comercial/fila" in client.get("/v2/andamento").get_data(as_text=True)  # Dados do Pipedrive
    # usuário comum: fila, bases, ligações, metas, pipeline, envios e alertas; nada de painel, gestão ou usuários
    assert user_client.get("/v2/").headers["Location"].endswith("/v2/comercial/fila")
    for path in ["/v2/comercial/fila", "/v2/comercial/bases/", "/v2/comercial/ligacoes", "/v2/comercial/metas",
                 "/v2/comercial/pipeline", "/v2/comercial/bases/atividades", "/v2/configuracoes/alertas"]:
        assert user_client.get(path).status_code == 200, path
    for path in ["/v2/comercial/painel", "/v2/comercial/bestpipe", "/v2/gestao/simulador", "/v2/gestao/metas",
                 "/v2/configuracoes/usuarios", "/v2/configuracoes/integracao", "/v2/configuracoes/acessos",
                 "/v2/versoes", "/v2/prototipos/bestpipe/"]:
        response = user_client.get(path)
        assert response.status_code == 302 and response.headers["Location"].endswith("/v2/comercial/fila"), path
    assert user_client.post("/v2/gestao/simulador/cenario", json={"sdr": 4}).status_code == 404
    comum = user_client.get("/v2/comercial/fila").get_data(as_text=True)
    assert "Usuário" in comum and "/v2/comercial/painel" not in comum and "/v2/configuracoes/usuarios" not in comum
    # SDR e closer: só metas e ligações (com os próprios números, pelo mesmo código do sistema atual)
    sdr, closer = login(app, "sdr"), login(app, "closer")
    for restricted in [sdr, closer]:
        assert restricted.get("/v2/").headers["Location"].endswith("/v2/crm/atividades")
        assert restricted.get("/v2/comercial/metas").status_code == 200
        assert restricted.get("/v2/comercial/ligacoes").status_code == 200
        for path in ["/v2/comercial/fila", "/v2/comercial/bases/", "/v2/comercial/painel", "/v2/gestao/",
                     "/v2/configuracoes/alertas"]:
            response = restricted.get(path)
            assert response.headers["Location"].endswith("/v2/crm/atividades"), path
        # no sistema atual continua igual
        assert restricted.get("/fila").headers["Location"].endswith("/metas")
    assert "SDR" in sdr.get("/v2/comercial/metas").get_data(as_text=True)
    # o link para a nova versão aparece para todos no sistema atual
    for other in [user_client, sdr, closer, client]:
        assert "Nova versão" in other.get("/metas", follow_redirects=True).get_data(as_text=True)
    make_master(app)
    assert "Admin master" in login(app, "admin").get("/v2/comercial/painel").get_data(as_text=True)


def test_legacy_screens_inside_new_version(app, client):
    """As telas do sistema atual abertas em /v2 usam a moldura nova, e links e redirecionamentos ficam em /v2."""
    seed_mirror(app)
    for path, text in [("/v2/comercial/fila", "Fila"), ("/v2/comercial/bases/", "Base Varejo"), ("/v2/crm/bases/inseridos", "Inseridos individualmente"),
                       ("/v2/comercial/bases/bases/nova", "base"), ("/v2/comercial/ligacoes", "Ligações"), ("/v2/comercial/ligacoes/whatsapp", "WhatsApp"),
                       ("/v2/comercial/metas", "Metas"), ("/v2/comercial/pipeline", "Funil"),
                       ("/v2/comercial/bases/atividades", "Envios"), ("/v2/configuracoes/usuarios", "Usuários"),
                       ("/v2/configuracoes/integracao", "Pipedrive"), ("/v2/configuracoes/alertas", "Alertas"),
                       ("/v2/conta", "Minha conta")]:
        response = client.get(path)
        assert response.status_code == 200, path
        page = response.get_data(as_text=True)
        assert 'class="v2-shell"' in page and 'class="topbar"' not in page, path
        assert text in page, path
        # os links internos das telas do sistema atual apontam para a nova versão
        assert 'href="/metas' not in page and 'href="/fila' not in page and 'href="/usuarios' not in page, path
    # aba ativa e área destacada
    metas = client.get("/v2/comercial/metas").get_data(as_text=True)
    assert 'class="v2-where"' not in metas and '<header class="v2-top">' in metas  # sem a barra do topo (alfa.138)
    # redirecionamento de uma tela do sistema atual continua na nova versão
    saved = client.post("/v2/comercial/fila/cadencia", data={"canal": [""], "espera": ["0"]})
    assert saved.status_code == 302 and saved.headers["Location"].startswith("/v2/comercial/fila")
    # o sistema atual segue no endereço e na moldura de sempre
    legacy = client.get("/metas").get_data(as_text=True)
    assert 'class="topbar"' in legacy and 'class="v2-shell"' not in legacy
    # "Sistema atual" sai da moldura
    assert client.get("/v2/sair").headers["Location"] == "/"
    assert client.get("/v2/configuracoes/").headers["Location"].endswith("/v2/configuracoes/usuarios")


def test_access_profiles_saved_per_person(app, client, user_client):
    """Em Usuários, o administrador escolhe o cargo de cada pessoa (as telas vêm dele) ou marca tela por tela; só a
    tabela v2_user_access muda. Perfis de acesso moram em Usuários desde a 2.0.0-alfa.18."""
    from app.v2.models import V2UserAccess

    with app.app_context():
        comum_id = User.query.filter_by(username="comum").one().id
        admin_id = User.query.filter_by(username="admin").one().id
    assert client.get("/v2/configuracoes/acessos").headers["Location"].endswith("/v2/configuracoes/usuarios")
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    assert "Gestor comercial" in page and f'/v2/configuracoes/usuarios/{comum_id}/editar' in page
    modal = client.get(f"/v2/configuracoes/usuarios/{comum_id}/editar").get_data(as_text=True)
    assert "data-modal-body" in modal and 'id="sessoes"' in modal and "Admin master" in modal
    # gestor: todos os painéis, sem configurações
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "gestor"})
    assert user_client.get("/v2/").headers["Location"].endswith("/v2/crm/atividades")
    assert user_client.get("/v2/gestao/simulador").status_code == 200
    assert user_client.get("/v2/configuracoes/usuarios").status_code == 302
    assert user_client.get(f"/v2/configuracoes/usuarios/{comum_id}/editar").status_code == 302
    # o próprio gestor não muda acessos
    assert user_client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "sdr"}).status_code \
        in (302, 403, 404)
    with app.app_context():
        assert db.session.get(V2UserAccess, comum_id).profile == "gestor"
    # sessões marcadas uma a uma (2.0.0-alfa.51): só o que foi marcado (usuários só com crachá, mesmo se vier no
    # formulário); a função fica
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso",
                data={"cargo": "closer", "personalizar": "1", "pagina": ["pipeline", "bestpipe", "usuarios", "xyz"]})
    with app.app_context():
        row = db.session.get(V2UserAccess, comum_id)
        assert row.profile == "closer" and row.page_levels == {"pipeline": "editar", "bestpipe": "editar"}
        assert secoes.function_of(db.session.get(User, comum_id)) == "closer"
    assert user_client.get("/v2/").headers["Location"].endswith("/v2/comercial/bestpipe")
    assert user_client.get("/v2/comercial/pipeline").status_code == 200
    assert user_client.get("/v2/comercial/bestpipe").status_code == 200
    assert user_client.get("/v2/comercial/fila").status_code == 302
    # cargo inválido é recusado; o admin não mexe nos próprios crachás
    assert client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "admin"}).status_code == 400
    client.post(f"/v2/configuracoes/usuarios/{admin_id}/acesso", data={"cargo": "sdr"})
    with app.app_context():
        admin = db.session.get(User, admin_id)
        assert admin.is_admin and secoes.profile_of(admin)[0] == "admin" and secoes.function_of(admin) == "sdr"
    # sem telas marcadas, volta às telas do cargo
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "usuario"})
    assert user_client.get("/v2/").headers["Location"].endswith("/v2/comercial/fila")


def test_badges_given_in_users(app, client):
    """Administrador e admin master são crachás dados em Usuários: qualquer admin dá o de administrador; só admin
    master promove a admin master (e quem é master também é administrador). O cargo não muda."""
    with app.app_context():
        comum_id = User.query.filter_by(username="comum").one().id
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "sdr", "master": "1"})
    with app.app_context():
        comum = db.session.get(User, comum_id)
        assert not comum.is_master and not comum.is_admin  # administrador comum não promove a master
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "sdr", "admin": "1"})
    with app.app_context():
        comum = db.session.get(User, comum_id)
        assert comum.is_admin and comum.v2_level == "SDR" and comum.v2_badges == ["Administrador"]
    make_master(app)
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "sdr", "master": "1"})
    with app.app_context():
        comum = db.session.get(User, comum_id)
        assert comum.is_master and comum.is_admin and comum.v2_badges == ["Admin master"]
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    assert page.count("Admin master</span>") >= 2
    # 2.0.0-alfa.33: colunas com título; o que era cargo se chama função
    head = page.split('class="v2-users-row v2-users-head"')[1].split("</div>")[0]
    assert head.index(">Pessoa<") < head.index(">Função<") < head.index(">Permissão<")
    assert "cargo" not in page.split('<div class="page-head">')[1].split("</dialog>")[0].replace('name="cargo"', "")
    assert "As funções decidem as sessões padrão" in page and "O que cada função vê" not in page  # alfa.52
    assert '<legend>Funções' in client.get(f"/v2/configuracoes/usuarios/{comum_id}/editar").get_data(as_text=True)
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "sdr"})
    with app.app_context():
        comum = db.session.get(User, comum_id)
        assert not comum.is_master and not comum.is_admin and secoes.function_of(comum) == "sdr"


def test_legacy_addresses_open_new_version(app, client, user_client):
    """Com o sistema atual desligado (padrão em produção), os endereços de sempre abrem a mesma tela na nova versão,
    com os mesmos filtros; webhook, login e versao.json não mudam. A chave em Versões religa o 1.x sem deploy."""
    from app.v2 import shell

    client.post("/v2/configuracoes/sistema-atual", data={"ligado": "0"})
    with app.app_context():
        assert not shell.legacy_on()
    for old, new in [("/metas?mes=2026-11", "/v2/comercial/metas?mes=2026-11"), ("/", "/v2/"),
                     ("/fila", "/v2/comercial/fila"), ("/ligacoes/whatsapp", "/v2/comercial/ligacoes/whatsapp"),
                     ("/bases/3", "/v2/comercial/bases/bases/3"), ("/atividades", "/v2/comercial/bases/atividades"),
                     ("/usuarios", "/v2/configuracoes/usuarios"), ("/conta", "/v2/conta"),
                     ("/alertas", "/v2/configuracoes/alertas")]:
        response = client.get(old)
        assert response.status_code == 302 and response.headers["Location"] == new, old
    anonymous = app.test_client().get("/metas")
    assert anonymous.headers["Location"] == "/v2/comercial/metas"  # e de lá para o login
    # formulário de uma página antiga ainda aberta: 307 mantém o método
    posted = client.post("/fila/cadencia", data={"canal": ["ligacao"], "espera": ["0"]})
    assert posted.status_code == 307 and posted.headers["Location"] == "/v2/comercial/fila/cadencia"
    # o que vem de fora continua igual
    assert client.get("/versao.json").status_code == 200
    assert app.test_client().get("/login").status_code == 200
    assert not client.post("/webhooks/pipedrive", json={}).headers.get("Location", "").startswith("/v2/")
    # sem o 1.x, o menu não mostra o link "Sistema atual" e /v2/sair fica na nova versão
    page = client.get("/v2/comercial/metas").get_data(as_text=True)
    assert "/v2/sair" not in page and "Religar o sistema atual" in client.get("/v2/versoes").get_data(as_text=True)
    assert client.get("/v2/sair").headers["Location"] == "/v2/"
    # só administrador liga e desliga
    assert user_client.post("/v2/configuracoes/sistema-atual", data={"ligado": "1"}).status_code in (403, 404)
    with app.app_context():
        assert not shell.legacy_on()
    client.post("/v2/configuracoes/sistema-atual", data={"ligado": "1"})
    assert client.get("/metas").status_code == 200 and "/v2/sair" in client.get("/v2/comercial/metas").get_data(
        as_text=True)


def test_team_profiles_migration(app):
    """Migração 3: perfil inicial do time, achando o login pelo vínculo com o Pipedrive, pelo e-mail ou pelo nome.
    Não mexe em administrador, em quem já tem perfil nem em nome ambíguo; o gestor passa a ver o time."""
    from flask import g
    from flask_login import login_user

    from app.permissions import sdr_owner_id
    from app.v2.migrations import _team_profiles
    from app.v2.models import V2UserAccess

    with app.app_context():
        db.session.add_all([
            PipedriveUser(id=11, name="Mikael Fernandes", role="sdr"),
            PipedriveUser(id=12, name="Paulo Victor dos Santos Brazilino", role="sdr"),
            PipedriveUser(id=13, name="Leina Figueiredo", email="leina@best.com"),
            PipedriveUser(id=14, name="Filipe Figueiredo"),
            PipedriveUser(id=15, name="Ramon Capone", role="closer"),
        ])
        logins = {}
        for username, name, extra in [("mikael", "Mika", {"pd_user_id": 11}), ("paulo", "Paulo Victor", {}),
                                      ("leina", "Leina", {"email": "Leina@best.com"}), ("thiago", "Thiago Pereira", {}),
                                      ("ramon", "Ramon", {}), ("filipe", "Filipe", {"pd_user_id": 14, "is_admin": True}),
                                      ("capone", "Ramon Capone", {"pd_user_id": 15})]:
            user = User(username=username, name=name, **extra)
            user.set_password("senha123")
            db.session.add(user)
            db.session.flush()
            logins[username] = user.id
        db.session.add(V2UserAccess(user_id=logins["capone"], profile="usuario", sections="[]"))
        db.session.commit()
        with db.engine.begin() as conn:
            _team_profiles(conn)
        saved = {row.user_id: row.profile for row in V2UserAccess.query}
        assert saved[logins["mikael"]] == "sdr"  # vínculo com o Pipedrive
        assert saved[logins["paulo"]] == "sdr"  # nome (cabe no nome completo do Pipedrive)
        assert saved[logins["leina"]] == "gestor"  # e-mail do usuário do Pipedrive
        assert saved[logins["thiago"]] == "closer"  # nome
        assert logins["ramon"] not in saved  # "Ramon" sozinho: ambíguo
        assert logins["filipe"] not in saved  # administrador vê tudo pelo cadastro
        assert saved[logins["capone"]] == "usuario"  # já tinha perfil salvo: não muda
        with app.test_request_context():
            login_user(db.session.get(User, logins["leina"]))
            assert sdr_owner_id() is None  # gestor: números do time
        with app.test_request_context():
            g.pop("_sdr_owner", None)  # g é do contexto da aplicação, que continua o mesmo aqui
            login_user(db.session.get(User, logins["mikael"]))
            assert sdr_owner_id() == 11  # SDR: só os próprios
    leina = login(app, "leina@best.com")
    assert leina.get("/v2/").headers["Location"].endswith("/v2/crm/atividades")
    assert leina.get("/v2/gestao/simulador").status_code == 200
    assert leina.get("/v2/configuracoes/usuarios").status_code == 302


def test_admin_loses_access_when_demoted(app):
    other_id = add_user(app, "outro", admin=True)
    outro = login(app, "outro")
    assert outro.get("/v2/configuracoes/usuarios").status_code == 200
    with app.app_context():
        db.session.get(User, other_id).is_admin = False
        db.session.commit()
    assert outro.get("/v2/configuracoes/usuarios").status_code == 302
    assert outro.get("/v2/comercial/painel").status_code == 302


def test_first_master_and_granting(app, client, user_client):
    client.post("/usuarios/master/ativar")
    with app.app_context():
        assert User.query.filter_by(username="admin").one().is_master
    other_id = add_user(app, "outro", admin=True)
    # com um master já existente, ninguém mais se autopromove
    outro = login(app, "outro")
    outro.post("/usuarios/master/ativar")
    outro.post(f"/usuarios/{other_id}/master", data={"master": "1"})
    with app.app_context():
        assert not db.session.get(User, other_id).is_master
    # o master promove outro administrador; usuário comum não pode virar master
    client.post(f"/usuarios/{other_id}/master", data={"master": "1"})
    with app.app_context():
        assert db.session.get(User, other_id).is_master
        comum_id = User.query.filter_by(username="comum").one().id
    client.post(f"/usuarios/{comum_id}/master", data={"master": "1"})
    with app.app_context():
        assert not db.session.get(User, comum_id).is_master
    assert user_client.get("/v2/configuracoes/usuarios").status_code == 302
    assert "Admin master" in client.get("/usuarios").get_data(as_text=True)


def test_master_by_environment(app, monkeypatch):
    with app.app_context():
        user = User.query.filter_by(username="admin").one()
        user.email = "dono@best.com"
        db.session.commit()
    monkeypatch.setenv("SUPERADMIN_EMAILS", "Dono@Best.com, outra@best.com")
    with app.app_context():
        assert User.query.filter_by(username="admin").one().is_master
    # quem tem e-mail entra pelo e-mail
    assert "Admin master" in login(app, "dono@best.com").get("/v2/comercial/painel").get_data(as_text=True)


def test_set_master_command(app):
    runner = app.test_cli_runner()
    assert "agora é admin master" in runner.invoke(args=["set-master", "comum"]).output
    with app.app_context():
        comum = User.query.filter_by(username="comum").one()
        assert comum.is_master and comum.is_admin  # master também é administrador
    assert "não é mais" in runner.invoke(args=["set-master", "comum", "--remove"]).output
    assert runner.invoke(args=["set-master", "ninguem"]).exit_code != 0


def test_pages(app, client):
    make_master(app)
    master = login(app, "admin")
    for path in ["/v2/andamento", "/v2/comercial/", "/v2/comercial/bestpipe", "/v2/comercial/prospeccao", "/v2/cof/",
                 "/v2/comercial/base", "/v2/comissoes/", "/v2/gestao/", "/v2/gestao/simulador",
                 "/v2/gestao/metas", "/v2/marketing/", "/v2/marketing/copy", "/v2/onboarding/", "/v2/ongoing/",
                 "/v2/versoes"]:
        assert master.get(path).status_code == 200, path
    assert master.get("/v2/comercial/cof").headers["Location"].endswith("/v2/cof/")  # telas próprias (alfa.24)
    home = master.get("/v2/andamento").get_data(as_text=True)
    for block in ["Marketing", "Comercial", "Onboarding", "Ongoing", "Liderança"]:
        assert block in home
    assert "Simulador de funil comercial" in home and "Gestão de comissões" in home  # log das versões antigas
    assert master.get("/v2/comercial/inexistente").status_code == 404
    assert master.get("/v2/blocoerrado/").status_code == 404


def test_bestpipe_prototype_reference(app):
    """O protótipo do BestPipe continua como referência de design, atrás do login de administrador."""
    make_master(app)
    master = login(app, "admin")
    bestpipe = master.get("/v2/prototipos/bestpipe/")
    assert bestpipe.status_code == 200 and b"BestPipe" in bestpipe.data
    assert "private" in bestpipe.headers["Cache-Control"]
    assert master.get("/v2/prototipos/bestpipe/assets/logo-best-branco.png").status_code == 200
    assert master.get("/v2/prototipos/bestpipe/../../__init__.py").status_code == 404
    assert login(app, "comum").get("/v2/prototipos/bestpipe/").status_code == 302  # fora do perfil
    # o simulador deixou de ser hospedado: virou tela nativa
    assert master.get("/v2/prototipos/simulador/").status_code == 404
    assert master.get("/v2/api/docs/simulador/metas").status_code == 404
    page = master.get("/v2/gestao/simulador").get_data(as_text=True)
    assert "<iframe" not in page and 'id="sim-data"' in page and "v2-simulador.js" in page


def seed_mirror(app):
    """Um pouco de tudo do sistema atual: funis e negócios do Pipedrive, ligações, meta do mês e uma base."""
    from app.goals import today_br

    with app.app_context():
        today = today_br()
        now = utcnow()
        db.session.add_all([PipedrivePipeline(id=1, name="Pré-vendas"), PipedrivePipeline(id=2, name="Vendas franquia"),
                            PipedrivePipeline(id=3, name="Onboarding")])
        for stage_id, pipeline_id, name, order in [(1, 1, "Lead novo", 1), (2, 1, "Conectado", 2),
                                                   (3, 1, "Reunião agendada", 3), (20, 2, "Proposta enviada", 1),
                                                   (30, 3, "Início do onboarding", 1)]:
            db.session.add(PipedriveStage(id=stage_id, pipeline_id=pipeline_id, name=name, order_nr=order))
        db.session.add_all([PipedriveUser(id=7, name="Ana SDR"), PipedriveUser(id=9, name="Carla Closer", role="closer")])
        db.session.add(SalesGoal(owner_id=7, month=today.replace(day=1), meetings=10))
        db.session.add_all([
            PipedriveDeal(id=101, title="Padaria Parada", pipeline_id=1, stage_id=1, owner_id=7, status="open",
                          add_time=now - timedelta(days=40), stage_change_time=now - timedelta(days=30)),
            PipedriveDeal(id=102, title="Mercado Novo", pipeline_id=1, stage_id=3, owner_id=7, status="open",
                          add_time=now - timedelta(days=1), stage_change_time=now - timedelta(hours=2), value=1500),
            PipedriveDeal(id=201, title="Franquia Proposta", pipeline_id=2, stage_id=20, owner_id=9, status="open",
                          add_time=now - timedelta(days=3)),
            PipedriveDeal(id=202, title="Ganho", pipeline_id=2, stage_id=20, owner_id=9, status="won",
                          won_time=now - timedelta(days=5)),
            PipedriveDeal(id=203, title="Perdido", pipeline_id=2, stage_id=20, owner_id=9, status="lost",
                          lost_time=now - timedelta(days=3)),
            PipedriveDeal(id=301, title="Cliente Implantando", pipeline_id=3, stage_id=30, owner_id=9, status="open",
                          add_time=now - timedelta(days=2)),
        ])
        # 4 ligações hoje (mês) e 4 anteontem (taxa dos 90 dias até ontem), 1 atendida em cada dia
        for index, day in enumerate([today, today - timedelta(days=2)]):
            for i in range(4):
                db.session.add(PipedriveActivity(
                    id=5000 + index * 10 + i, subject="Ligação", type="call", owner_id=7, done=True, channel="ligacao",
                    result="atendida" if i == 0 else "nao_atendida", duration_seconds=120 if i == 0 else None,
                    occurred_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=13, minutes=i)))
        base = Base(name="Base Varejo", priority="A", is_focus=True)
        db.session.add(base)
        db.session.flush()
        db.session.add_all([Contact(base_id=base.id, full_name=f"Pessoa {i}", first_name="Pessoa",
                                    phone=f"2199999000{i}") for i in range(4)])
        upload = ActivityUpload(channel="ligacao", filename="a.xlsx", file_hash="x" * 64)
        db.session.add(upload)
        db.session.flush()
        db.session.add(Activity(upload_id=upload.id, channel="ligacao", phone="21999990000", contact_date=today))
        db.session.commit()


def test_native_screens_mirror_legacy_data(app):
    """As telas da 2.0 são nativas e mostram, ao vivo, o que está no sistema atual."""
    seed_mirror(app)
    make_master(app)
    master = login(app, "admin")
    painel = master.get("/v2/comercial/").get_data(as_text=True)
    assert "Ana SDR" in painel and "Pré-vendas" in painel and "Vendas franquia" in painel and "Espelho do sistema atual" in painel
    prospect = master.get("/v2/comercial/prospeccao").get_data(as_text=True)
    assert "Ana SDR" in prospect and "Ligações do mês" in prospect and "Por SDR" in prospect
    month = master.get("/v2/comercial/prospeccao?mes=2020-01")
    assert month.status_code == 200 and "Janeiro de 2020" in month.get_data(as_text=True)

    # quadro de negócios do Pipedrive, na seção Dados do Pipedrive (sem escolha: o funil de pré-vendas)
    board = master.get("/v2/comercial/bestpipe").get_data(as_text=True)
    assert "Quadro de negócios" in board and "Dados do Pipedrive" in board
    assert "Lead novo" in board and "Reunião agendada" in board and "Padaria Parada" in board
    assert "https://app.pipedrive.com/deal/101" in board and "v2-deal is-stale" in board
    assert "Franquia Proposta" not in board
    assert "funil=2" in board
    closer = master.get("/v2/comercial/bestpipe?funil=2").get_data(as_text=True)
    assert "Franquia Proposta" in closer and "Ganho" not in closer.split('class="v2-board"')[1]
    assert master.get("/v2/comercial/bestpipe?funil=999").status_code == 200  # funil que não existe

    onboarding = master.get("/v2/onboarding/").get_data(as_text=True)  # funil com "onboarding" no nome
    assert "Cliente Implantando" in onboarding and "Início do onboarding" in onboarding
    assert "Em construção" in master.get("/v2/ongoing/").get_data(as_text=True)  # sem funil de ongoing ainda

    bases = master.get("/v2/comercial/base").get_data(as_text=True)
    assert "Base Varejo" in bases and "25%" in bases  # 1 de 4 contatos trabalhado

    with app.test_request_context():
        from app.v2 import espelho

        real = espelho.real_rates()["values"]
        assert real["p-atd"] == 25.0 and real["sdr"] == 1 and real["cpd"] == 4
        assert real["p-ctr"] == 50.0 and real["clo"] == 1  # 1 ganho e 1 perdido no funil do closer
    simulator = master.get("/v2/gestao/simulador").get_data(as_text=True)
    assert "real do time: 25%" in simulator and "Usar os números reais do time" in simulator


def test_native_screens_survive_legacy_errors(app, monkeypatch):
    """Se uma conta do sistema atual falhar, a tela da 2.0 mostra um aviso em vez de cair."""
    import app.goals as goals

    def broken(*_args, **_kwargs):
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(goals, "build_panel", broken)
    make_master(app)
    master = login(app, "admin")
    for path in ["/v2/comercial/", "/v2/comercial/prospeccao", "/v2/gestao/", "/v2/gestao/simulador",
                 "/v2/gestao/metas", "/v2/comercial/base", "/v2/comercial/bestpipe"]:
        assert master.get(path).status_code == 200, path


def test_team_goals(app):
    """Metas do time: meta mensal do time e de cada colaborador, no formato que o simulador hospedado já usava."""
    make_master(app)
    master = login(app, "admin")
    with app.app_context():  # dado salvo pela versão hospedada (2.0.0-alfa.1) continua aparecendo
        db.session.add(V2Document(space="simulador", collection="metas", doc_id="antigo",
                                  data=json.dumps({"ano": 2027, "equipe": "closer", "tipo": "colab", "nome": "Bruno",
                                                   "ordem": 1, "m": [3] * 12})))
        db.session.commit()
    page = master.get("/v2/gestao/metas?ano=2027").get_data(as_text=True)
    assert "Time SDR" in page and "Time closer" in page and "Bruno" in page and 'value="3"' in page

    assert master.post("/v2/gestao/metas/colaborador", data={"ano": 2027, "equipe": "sdr", "nome": "  Ana   Souza "}).status_code == 302
    assert master.post("/v2/gestao/metas/colaborador", data={"ano": 2027, "equipe": "sdr", "nome": " "}).status_code == 302
    with app.app_context():
        people = [d for d in V2Document.query.filter_by(collection="metas") if d.as_dict().get("nome") == "Ana Souza"]
        assert len(people) == 1
        ana = people[0].doc_id
    form = {"ano": 2027, "equipe": "sdr", "indicador": "reuniões agendadas", "m:2027-sdr-time:0": "20",
            f"m:{ana}:0": "12,5", f"m:{ana}:1": "1.000", "m:antigo:0": "99"}  # linha de outro time: ignorada
    response = master.post("/v2/gestao/metas/salvar", data=form, follow_redirects=True)
    page = response.get_data(as_text=True)
    assert "salvas" in page and 'value="12,5"' in page and 'value="1.000"' in page and "-7,5" in page
    assert '<option value="Reuniões agendadas" selected>' in page  # 2.0.0-alfa.35: indicador numa lista (o que o BestPipe mede)
    with app.app_context():
        team = V2Document.query.filter_by(doc_id="2027-sdr-time").one().as_dict()
        assert team["m"][0] == 20 and team["tipo"] == "time" and team["equipe"] == "sdr"
        assert V2Document.query.filter_by(doc_id="antigo").one().as_dict()["m"][0] == 3
        assert V2Document.query.filter_by(collection="equipes", doc_id="sdr").one().as_dict() == {"indicador": "reuniões agendadas"}
        assert V2Document.query.filter_by(doc_id="2027-sdr-time").one().updated_by == User.query.filter_by(username="admin").one().id

    wrong = master.post("/v2/gestao/metas/salvar", data={**form, f"m:{ana}:0": "abc", "m:2027-sdr-time:0": "30"},
                        follow_redirects=True)
    assert "não são números" in wrong.get_data(as_text=True)
    with app.app_context():  # nada salvo quando algum valor é inválido
        assert V2Document.query.filter_by(doc_id="2027-sdr-time").one().as_dict()["m"][0] == 20
    assert master.post("/v2/gestao/metas/salvar", data={"ano": 2027, "equipe": "sdr", "m:x:12": "1"}).status_code == 400
    assert master.post("/v2/gestao/metas/salvar", data={"ano": 2027, "equipe": "outro"}).status_code == 400
    assert master.post("/v2/gestao/metas/salvar", data={"ano": 1, "equipe": "sdr"}).status_code == 400

    assert master.post("/v2/gestao/metas/remover", data={"ano": 2027, "id": "2027-sdr-time"}).status_code == 404
    assert master.post("/v2/gestao/metas/remover", data={"ano": 2027, "id": ana, "equipe": "sdr"}).status_code == 302
    page = master.get("/v2/gestao/metas?ano=2027").get_data(as_text=True)
    assert "Ana Souza removido" in page and 'aria-label="Ana Souza, Jan"' not in page
    assert "Nenhum colaborador em 2026" in master.get("/v2/gestao/metas?ano=2026").get_data(as_text=True)
    assert master.get("/v2/gestao/metas?ano=99999").status_code == 404


def test_simulator_scenario_saved_per_person(app):
    make_master(app)
    master = login(app, "admin")
    other_id = add_user(app, "outro", admin=True)
    body = {"sdr": 5, "p-atd": 33.5, "cpd": "50", "meta": -1, "jor": True, "x": 1, "dias": 22}
    saved = master.post("/v2/gestao/simulador/cenario", json=body).get_json()
    assert saved["scenario"] == {"sdr": 5.0, "p-atd": 33.5, "dias": 22.0}  # só números conhecidos e válidos
    page = master.get("/v2/gestao/simulador").get_data(as_text=True)
    data = json.loads(page.split('id="sim-data">')[1].split("</script>")[0])
    assert data["scenario"] == {"sdr": 5.0, "p-atd": 33.5, "dias": 22.0} and data["defaults"]["sdr"] == 3
    other = login(app, "outro").get("/v2/gestao/simulador").get_data(as_text=True)
    assert json.loads(other.split('id="sim-data">')[1].split("</script>")[0])["scenario"] == {}
    painel = master.get("/v2/gestao/").get_data(as_text=True)
    assert "Planejado × real" in painel and "33,5%" in painel
    assert master.post("/v2/gestao/simulador/cenario", data="x", content_type="text/plain").status_code == 400
    assert master.post("/v2/gestao/simulador/cenario", json={"a": "b" * 5000}).status_code == 413
    with app.app_context():
        assert V2Document.query.filter_by(collection="cenarios").count() == 1
        assert other_id


def test_versioning(app):
    entries = version.changelog()
    assert entries[0]["version"] == version.NEXT and entries[0]["line"] == "v2"
    # versões de antes da marcação automática trazem o commit da marca
    assert all(e["commit"] and len(e["commit"]) == 40 for e in entries if e["version"] in ("1.0.0", "2.0.0-alfa.1"))
    assert any(e["version"] == version.LEGACY and e["line"] == "v1" for e in entries)
    assert all(e["items"] for e in entries)
    with app.app_context():
        applied = [m.version for m in V2SchemaMigration.query.order_by(V2SchemaMigration.version)]
        assert applied == [number for number, _name, _fn in MIGRATIONS]
        with db.engine.begin() as conn:
            assert run_migrations(conn) == []  # já aplicadas: nada roda de novo
    make_master(app)
    page = login(app, "admin").get("/v2/versoes").get_data(as_text=True)
    assert version.NEXT in page and version.LEGACY in page and "Migrações do banco" in page
    assert f"Versão {version.LEGACY}" in login(app, "comum").get("/ligacoes").get_data(as_text=True)


def test_tagging_script_creates_missing_version_tags(tmp_path):
    """O último passo do deploy: marca cada versão do CHANGELOG no commit da linha "Commit:" ou, se for a versão
    atual, no commit publicado; não mexe em marca que já existe e não refaz nada na segunda vez."""
    import os
    import re
    import shutil
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[1]
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    env = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="teste@exemplo.com",
               GIT_COMMITTER_NAME="Teste", GIT_COMMITTER_EMAIL="teste@exemplo.com")

    def git(*args, cwd=work):
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q", "--bare", str(origin), cwd=tmp_path)
    git("init", "-q", "-b", "main", str(work), cwd=tmp_path)
    git("remote", "add", "origin", str(origin))
    (work / "app").mkdir()
    (work / ".github" / "scripts").mkdir(parents=True)
    shutil.copy(root / ".github" / "scripts" / "marcar_versoes.py", work / ".github" / "scripts")
    source = (root / "app" / "version.py").read_text()
    source = re.sub(r'^LEGACY = ".*"$', 'LEGACY = "1.0.1"', source, flags=re.M)
    (work / "app" / "version.py").write_text(re.sub(r'^NEXT = ".*"$', 'NEXT = "2.0.0-alfa.2"', source, flags=re.M))
    (work / "CHANGELOG.md").write_text("# Versões\n")
    git("add", "-A")
    git("commit", "-q", "-m", "antigo")
    old = git("rev-parse", "HEAD")
    git("tag", "-a", "v1.0.1", "-m", "já existia")  # marca que já existe: não pode mudar de lugar
    (work / "CHANGELOG.md").write_text(
        "# Versões\n\n## [2.0.0-alfa.2] — 19/12/2026 · Segunda alfa\n- item\n\n"
        f"## [2.0.0-alfa.1] — 18/12/2026 · Primeira alfa\nCommit: `{old}`\n- item\n\n"
        "## [1.0.1] — 18/12/2026 · Correção\n- item\n\n## [1.0.0] — 01/12/2026 · Sem commit\n- item\n")
    git("commit", "-q", "-am", "atual")
    current = git("rev-parse", "HEAD")
    git("push", "-q", "origin", "main", "refs/tags/v1.0.1")

    def run():
        result = subprocess.run([sys.executable, ".github/scripts/marcar_versoes.py"], cwd=work, capture_output=True,
                                text=True, env=dict(env, GITHUB_SHA=current))
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    out = run()
    tags = {line.split("refs/tags/")[1]: line.split()[0]
            for line in git("ls-remote", "--tags", str(origin)).splitlines() if line.endswith("^{}")}
    assert tags == {"v2.0.0-alfa.2^{}": current, "v2.0.0-alfa.1^{}": old, "v1.0.1^{}": old}
    assert "v1.0.0 fica sem marca" in out
    assert "Nenhuma marca nova" in run()


def test_build_number_from_deploy_file(tmp_path, monkeypatch):
    """O deploy pelo GitHub Actions grava o commit em app/build.txt (fora do repositório não há .git)."""
    build_file = tmp_path / "build.txt"
    build_file.write_text("9f9aab805827de809ac0b4e13d742d5a1e97b577\n")
    monkeypatch.setattr(version, "BUILD_FILE", str(build_file))
    version.build.cache_clear()
    try:
        assert version.build() == "9f9aab8"
    finally:
        version.build.cache_clear()


def test_legacy_untouched_by_v2(app, client):
    """A nova versão só lê: abrir as telas dela e salvar metas e cenários não grava nada nas tabelas do sistema
    atual (o que é dela vai para as tabelas v2_)."""
    make_master(app)
    master = login(app, "admin")
    seed_mirror(app)
    with app.app_context():
        before = {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                  for t in db.metadata.sorted_tables if not t.name.startswith("v2_")}
    for path in ["/v2/andamento", "/v2/comercial/", "/v2/comercial/prospeccao", "/v2/comercial/base",
                 "/v2/comercial/bestpipe", "/v2/comercial/bestpipe?funil=2", "/v2/onboarding/", "/v2/gestao/",
                 "/v2/gestao/simulador", "/v2/gestao/metas", "/v2/versoes", "/v2/configuracoes/usuarios"]:
        assert master.get(path).status_code == 200, path
    master.post("/v2/gestao/simulador/cenario", json={"sdr": 4})
    with app.app_context():
        comum_id = User.query.filter_by(username="comum").one().id
    master.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"cargo": "gestor"})
    master.post("/v2/gestao/metas/colaborador", data={"ano": 2027, "equipe": "sdr", "nome": "Ana"})
    with app.app_context():
        after = {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                 for t in db.metadata.sorted_tables if not t.name.startswith("v2_")}
    assert before == after
    # As telas do sistema atual dentro da nova versão são o mesmo código: fazem o que já faziam (as de alertas e
    # ligações, por exemplo, guardam o que a pessoa já viu), mas nada nos dados que vêm do Pipedrive.
    with app.app_context():
        mirrored = {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                    for t in db.metadata.sorted_tables if t.name.startswith(("pipedrive_", "deal_"))}
    for path in ["/v2/comercial/fila", "/v2/crm/bases/inseridos", "/v2/comercial/ligacoes",
                 "/v2/comercial/ligacoes/whatsapp", "/v2/comercial/ligacoes/por-dia", "/v2/comercial/metas",
                 "/v2/comercial/pipeline", "/v2/comercial/bases/atividades", "/v2/configuracoes/usuarios",
                 "/v2/configuracoes/integracao", "/v2/configuracoes/alertas"]:
        assert master.get(path).status_code == 200, path
    with app.app_context():
        assert mirrored == {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                            for t in db.metadata.sorted_tables if t.name.startswith(("pipedrive_", "deal_"))}


def test_version_tags_skip_workflow_refusal(tmp_path):
    """O GitHub recusa ao token do Actions uma marca num commit com outra versão do workflow: essa fica para criar à
    mão (o log mostra o comando), as outras são enviadas e o job não falha."""
    import os
    import pathlib
    import re
    import shutil
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[1]
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    env = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="teste@exemplo.com",
               GIT_COMMITTER_NAME="Teste", GIT_COMMITTER_EMAIL="teste@exemplo.com")

    def git(*args, cwd=work):
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q", "--bare", str(origin), cwd=tmp_path)
    hook = origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nwhile read old new ref; do\n  if [ \"$ref\" = refs/tags/v1.0.1 ]; then\n"
                    "    echo 'refusing to allow a GitHub App to create or update workflow "
                    "`.github/workflows/deploy-vercel.yml` without `workflows` permission' >&2; exit 1\n"
                    "  fi\ndone\n")
    hook.chmod(0o755)
    git("init", "-q", "-b", "main", str(work), cwd=tmp_path)
    git("remote", "add", "origin", str(origin))
    (work / "app").mkdir()
    (work / ".github" / "scripts").mkdir(parents=True)
    shutil.copy(root / ".github" / "scripts" / "marcar_versoes.py", work / ".github" / "scripts")
    source = (root / "app" / "version.py").read_text()
    source = re.sub(r'^LEGACY = ".*"$', 'LEGACY = "1.0.2"', source, flags=re.M)
    (work / "app" / "version.py").write_text(re.sub(r'^NEXT = ".*"$', 'NEXT = "2.0.0-alfa.2"', source, flags=re.M))
    (work / "CHANGELOG.md").write_text("# Versões\n")
    git("add", "-A")
    git("commit", "-q", "-m", "antigo")
    old = git("rev-parse", "HEAD")
    (work / "CHANGELOG.md").write_text(
        "# Versões\n\n## [2.0.0-alfa.2] — 19/12/2026 · Segunda alfa\n- item\n\n"
        "## [1.0.2] — 19/12/2026 · Marcas automáticas\n- item\n\n"
        f"## [1.0.1] — 18/12/2026 · Deploy pelo GitHub Actions\nCommit: `{old}`\n- item\n")
    git("commit", "-q", "-am", "atual")
    current = git("rev-parse", "HEAD")
    git("push", "-q", "origin", "main")
    result = subprocess.run([sys.executable, ".github/scripts/marcar_versoes.py"], cwd=work, capture_output=True,
                            text=True, env=dict(env, GITHUB_SHA=current))
    assert result.returncode == 0, result.stdout + result.stderr
    tags = {line.split("refs/tags/")[1] for line in git("ls-remote", "--tags", str(origin)).splitlines()
            if line.endswith("^{}")}
    assert tags == {"v2.0.0-alfa.2^{}", "v1.0.2^{}"}
    assert "::warning::v1.0.1 não foi criada" in result.stdout and f"git tag -a v1.0.1 {old}" in result.stdout
    assert "Ficaram para criar à mão: v1.0.1" in result.stdout
    assert "v1.0.1" not in git("tag", "-l")  # a marca local recusada sai, para a próxima execução tentar de novo


def _area_list(page):
    """Lista de áreas do topo e o menu lateral (só as telas da área escolhida)."""
    return (page.split('class="v2-area-menu"')[1].split("</ul>")[0],
            page.split('class="v2-nav"')[1].split("</nav>")[0])


def test_sidebar_sections_configured_by_master(app, client, user_client):
    """2.0.0-alfa.21: as áreas (Marketing, Comercial, Onboarding, Ongoing, Gestão à Vista) ficam numa lista no topo,
    uma por vez, e o menu lateral mostra só as telas da área escolhida; Dados do Pipedrive e Configurações continuam
    no rodapé. Áreas e telas ficam definidas no código (a tela Configurações → Menu saiu na 2.0.0-alfa.28), e cada
    pessoa continua vendo só as telas do perfil dela. Envios sai do menu (mora dentro de Bases) e o botão Subir atividade sai do topo."""
    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    top, nav = _area_list(page)
    names = [">Marketing<", ">Comercial<", ">Onboarding<", ">Ongoing<", ">Liderança<"]
    assert all(n in top for n in names) and [top.index(n) for n in names] == sorted(top.index(n) for n in names)
    assert "Dados do Pipedrive" not in top and top.count("aria-current=true") == 1
    assert 'is-current" href="/v2/crm/"' in top  # a área da tela aberta; cada opção abre a 1ª tela dela
    assert 'href="/v2/marketing/painel"' in top
    # menu lateral: só o Comercial (com o COF); nada das outras áreas, e sem seções que recolhem
    assert 'data-area="crm"' in nav and nav.count("data-area=") == 1 and "data-sec=" not in nav
    assert ">Bases de leads<" in nav and ">COF<" in nav
    assert ">Fila<" not in nav
    # 2.0.0-alfa.35: Leads sai do menu (os leads se veem nos pipelines e em Bases de leads) e Metas e KPI’s da operação
    # vai para a Gestão à Vista
    assert ">Leads<" not in nav and "funcao=operacao" not in nav
    assert "funcao=operacao" in _area_list(client.get("/v2/gestao/metas").get_data(as_text=True))[1]
    # 2.0.0-alfa.28: Comercial na ordem Painel, SDR, Closer e o resto embaixo; Reuniões entrou no Painel
    assert ">Reuniões<" not in nav and ">Painel do CRM<" not in nav and ">Painel<" in nav
    assert nav.index(">Painel<") < nav.index('data-group="sdr"') < nav.index('data-group="closer"') < nav.index(">Bases de leads<")
    # 2.0.0-alfa.22: no Comercial, as duas operações em sanfonas: SDR (Pipeline SDR e as metas do SDR) e Closer
    # (Pipeline Closer e as metas do closer); as outras telas ficam fora dos grupos
    sdr = nav.split('data-group="sdr"')[1].split("</details>")[0]
    closer = nav.split('data-group="closer"')[1].split("</details>")[0]
    assert ">SDR<" in sdr and ">Pipeline SDR<" in sdr and 'href="/v2/crm/metas?funcao=sdr"' in sdr
    assert ">Closer<" in closer and ">Pipeline Closer<" in closer and 'href="/v2/crm/metas?funcao=closer"' in closer
    assert sdr.count('class="v2-item') == 3 and closer.count('class="v2-item') == 3
    # 2.0.0-alfa.33: Atividades dentro de cada grupo (as do SDR e as do closer), e não mais solta no menu
    assert 'href="/v2/crm/atividades?funcao=sdr"' in sdr and 'href="/v2/crm/atividades?funcao=closer"' in closer
    outside = nav.split('data-group="closer"')[1].split("</details>", 1)[1]
    assert ">Atividades<" not in outside and nav.count(">Atividades<") == 2
    assert ">Leads<" not in sdr + closer and ">Reuniões<" not in sdr + closer
    # Atividades sem função no endereço (entrada do sistema) abre como a do SDR: a sanfona SDR aberta, Closer fechada
    assert ' open>' in nav.split('data-group="sdr"')[1].split(">")[0] + ">"
    assert ' open>' not in nav.split('data-group="closer"')[1].split(">")[0] + ">"
    assert 'is-active" href="/v2/crm/atividades?funcao=sdr"' in sdr
    metas = client.get("/v2/crm/metas?funcao=closer").get_data(as_text=True)
    side = metas.split('class="v2-nav"')[1].split("</nav>")[0]
    opened = side.split('data-group="closer"')[1].split(">")[0]
    assert "open" in opened and 'is-active" href="/v2/crm/metas?funcao=closer"' in side
    top = metas.split('<header class="v2-top">')[1].split("</header>")[0]  # só o botão do menu, no celular (alfa.138)
    assert top.count("<button") == 1 and "data-menu-open" in top and "Closer" not in top and "Metas e KPI" not in top  # 2.0.0-alfa.47: o topo não repete o menu
    assert ">Comissões<" not in nav and ">Guia de copy e contratos<" not in nav
    # escolher outra área: abre a primeira tela dela e o menu lateral troca
    ongoing = client.get("/v2/ongoing/painel").get_data(as_text=True)
    top, nav = _area_list(ongoing)
    assert 'data-area="ongoing"' in nav and ">Comissões<" in nav and ">Leads<" not in nav
    assert ">Ongoing</span>" in top.split('is-current"')[1].split("</a>")[0]
    # tela fora das áreas (Dados do Pipedrive): o menu lateral continua na última área aberta
    page = client.get("/v2/comercial/metas").get_data(as_text=True)
    assert 'data-area="ongoing"' in _area_list(page)[1]
    # 2.0.0-alfa.28: Dados do Pipedrive saem do menu e ficam na tela de Andamento da 2.0 (botão Versão 2.0 do topo)
    assert "data-legacy" not in page
    overview = client.get("/v2/andamento").get_data(as_text=True)
    pipedrive = overview.split('id="pipedrive"')[1].split("</section>")[0]
    assert ">Dados do Pipedrive<" in pipedrive.replace("</svg> ", ">") and "Legado" in pipedrive
    assert ">Funil do Pipedrive<" in pipedrive
    menu_html = page.split('class="v2-nav"')[1].split("</aside>")[0]  # telas da área e o rodapé
    assert ">Envios<" not in page and ">Pipeline<" not in menu_html and ">BestPipe<" not in menu_html
    # 2.0.0-alfa.14: as bases do sistema atual (com Fila e Ligações) voltam para Dados do Pipedrive
    assert ">Metas de reuniões<" in pipedrive and ">Quadro de negócios<" in pipedrive
    assert ">Fila<" in pipedrive and ">Ligações<" in pipedrive
    # 2.0.0-alfa.43: as bases do sistema atual saem de Dados do Pipedrive; desde a alfa.45 são Bases de leads
    assert ">Bases<" not in pipedrive and 'href="/v2/comercial/bases/"' not in pipedrive
    assert "Subir atividade" not in page.split('class="v2-top"')[1].split("</header>")[0]
    assert 'data-side-resize' in page and 'data-side-toggle' in page and "v2-brand" in page
    # as bases do sistema atual abrem a tela delas de novo (não levam mais para Leads); Envios fica em Bases
    # o usuário comum também abre Bases de leads (as bases do sistema atual), no menu do Comercial
    bases = user_client.get("/v2/comercial/bases/").get_data(as_text=True)
    side = bases.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'is-active" href="/v2/comercial/bases/"' in side and ">Bases de leads<" in side
    envios = user_client.get("/v2/comercial/bases/atividades").get_data(as_text=True)
    assert 'is-active" href="/v2/comercial/bases/"' in envios.split('class="v2-nav"')[1].split("</nav>")[0]
    # 2.0.0-alfa.28: a ordem do menu fica no código; a tela Configurações → Menu saiu
    for _ in range(2):  # administrador comum e master: o endereço antigo cai na primeira aba de configurações
        old = client.get("/v2/configuracoes/menu")
        assert old.status_code == 302 and "/menu" not in old.headers["Location"]
        make_master(app)
    assert ">Menu<" not in client.get("/v2/configuracoes/usuarios").get_data(as_text=True)

def test_progress_backlog_and_log(app, client, user_client):
    """Backlog: porcentagem na lista de Configurações (2.0.0-alfa.138; antes no topo), backlog que o administrador edita e o log das versões da 2.x."""
    page = client.get("/v2/andamento").get_data(as_text=True)
    assert "Backlog" in page and "Log de versões da 2.0" in page and version.NEXT in page
    cfg = client.get("/v2/comercial/painel").get_data(as_text=True).split("data-top-menu")[1].split("</details>")[0]
    option = cfg.split('href="/v2/andamento"')[1].split("</a>")[0]
    assert "<span>Backlog</span>" in option and "%</b>" in option and "v2-backlog-bar" in option
    assert "v2-backlog-bar" not in user_client.get("/v2/comercial/fila").get_data(as_text=True)
    from app.v2 import andamento

    with app.app_context():
        before = andamento.progress()
        doing = next(i for i in andamento.load() if i["status"] == "andamento")
    client.post("/v2/andamento/backlog", data={f"situacao:{doing['id']}": "feito"})
    with app.app_context():
        after = andamento.progress()
        assert after.done == before.done + 1 and after.percent > before.percent
    client.post("/v2/andamento/backlog/novo", data={"titulo": "Contratos pelo sistema", "fase": andamento.PHASES[1]})
    with app.app_context():
        new = next(i for i in andamento.load() if i["title"] == "Contratos pelo sistema")
        assert new["status"] == "fazer" and andamento.progress().total == after.total + 1
    assert client.post("/v2/andamento/backlog/remover", data={"id": new["id"]}).status_code == 302
    assert client.post("/v2/andamento/backlog/remover", data={"id": "nao-existe"}).status_code == 404
    assert user_client.post("/v2/andamento/backlog", data={}).status_code in (302, 403, 404)


def test_login_bestpipe_password_eye_and_intro(app):
    """Tela de login com o nome BestPipe, olho para mostrar a senha e a vinheta depois de entrar."""
    anonymous = app.test_client()
    page = anonymous.get("/login").get_data(as_text=True)
    assert "BestPipe" in page and "Prospecção ativa" not in page
    assert "senha.js" in page and "data-intro-login" in page and "vinheta-bestpipe-desktop.mp4" in page
    assert anonymous.get("/static/intro/vinheta-bestpipe-desktop.mp4").status_code == 200
    master = login(app, "admin")
    assert "vinheta.js" in master.get("/v2/comercial/painel").get_data(as_text=True)
    old = master.get("/v2/prototipos/bestpipe/intro/vinheta-bestpipe-desktop.mp4")
    assert old.status_code == 302 and old.headers["Location"].endswith("/static/intro/vinheta-bestpipe-desktop.mp4")


def test_cargo_frozen_from_pipedrive_link(app):
    """Migração 12: quem era SDR ou closer só pelo vínculo com o Pipedrive ganha o mesmo cargo salvo; quem já tinha
    cargo não muda; sem vínculo, segue usuário (o padrão agora)."""
    from app.v2.models import V2UserAccess

    sdr_id = add_user(app, "ligado")
    with app.app_context():
        db.session.add(PipedriveUser(id=950, name="Ligado", role="closer"))
        db.session.get(User, sdr_id).pd_user_id = 950
        V2UserAccess.query.filter_by(user_id=sdr_id).delete()
        db.session.commit()
        comum = User.query.filter_by(username="comum").one()
        assert secoes.function_of(db.session.get(User, sdr_id)) == "usuario"  # sem cargo salvo: usuário
        with db.engine.begin() as conn:
            migrations._cargo_sem_pipedrive(conn)
        assert db.session.get(V2UserAccess, sdr_id).profile == "closer"
        assert db.session.get(V2UserAccess, comum.id) is None


def test_account_menu_and_profile_photo(app, client, user_client):
    """2.0.0-alfa.28: a conta sai do rodapé do menu e vira a foto no canto do topo, que abre Editar perfil, Tema e
    Sair. Cada pessoa sobe a própria foto em Minha conta (recorte redondo no navegador); a foto fica em
    v2_user_photo, e o endereço dela muda a cada troca."""
    import base64

    from app.v2.models import V2UserPhoto

    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    side = page.split('class="v2-side"')[1].split("</aside>")[0]
    top = side.split('class="v2-side-scroll"')[0]  # 2.0.0-alfa.138: a pessoa em cima do menu e o logo embaixo
    assert "Olá, Admin!" in top and "v2-brand" not in top and side.index("v2-side-scroll") < side.index("v2-brand")
    me = top.split("data-me-menu")[1].split("</details>")[0]
    assert 'href="/v2/conta"' in me and ">Editar perfil<" in me and 'data-theme-set="light"' in me
    assert 'data-theme-set="dark"' in me and ">Sair<" in me and "data-logout" in me
    assert "data-theme-toggle" not in top and top.count("data-logout") == 1  # tema e sair só dentro da conta
    assert 'class="v2-user' not in page  # o nome e a bolinha saíram do rodapé do menu
    assert ">A<" in me.split("</summary>")[0]  # sem foto: a inicial
    account = client.get("/v2/conta").get_data(as_text=True)
    assert "data-photo-editor" in account and "foto.js" in account and "Escolher foto" in account

    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 200
    data_url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    answer = client.post("/v2/conta/foto", data={"foto": data_url})
    assert answer.status_code == 302 and answer.headers["Location"].endswith("/v2/conta")
    with app.app_context():
        admin = User.query.filter_by(username="admin").one()
        photo = db.session.get(V2UserPhoto, admin.id)
        assert photo.mime == "image/jpeg" and photo.size == len(jpeg)
        admin_id = admin.id
    # 2.0.0-alfa.33: a foto também aparece nas listas de pessoas (Usuários da 2.0 e do sistema atual); sem foto, a inicial
    users = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    mine = users.split(f'id="u{admin_id}"')[1].split("</li>")[0]
    assert f'v2-avatar has-photo" aria-hidden="true"><img src="/v2/fotos/{admin_id}?v=' in mine
    assert '<span class="v2-avatar" aria-hidden="true">C</span>' in users  # o comum, sem foto
    old = client.get("/usuarios").get_data(as_text=True)
    assert f'avatar has-photo" aria-hidden="true"><img src="/v2/fotos/{admin_id}?v=' in old
    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    me = page.split("data-me-menu")[1].split("</details>")[0]
    src = me.split('<img src="')[1].split('"')[0]
    assert src.startswith(f"/v2/fotos/{admin_id}?v=")
    image = user_client.get(src)  # qualquer pessoa logada vê a foto dos outros
    assert image.status_code == 200 and image.data == jpeg and image.mimetype == "image/jpeg"
    assert "immutable" in image.headers["Cache-Control"]
    assert app.test_client().get(src).status_code == 302  # sem login, não
    assert "Trocar foto" in client.get("/v2/conta").get_data(as_text=True)
    # recusa o que não é imagem (pelo conteúdo, não pelo nome)
    fake = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
    client.post("/v2/conta/foto", data={"foto": fake})
    assert "O arquivo não é uma imagem válida" in client.get("/v2/conta").get_data(as_text=True)
    huge = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"\x00" * 500_000).decode()
    client.post("/v2/conta/foto", data={"foto": huge})
    with app.app_context():
        assert db.session.get(V2UserPhoto, admin_id).size == len(jpeg)  # a foto anterior continua
    # remover volta para a inicial
    client.post("/v2/conta/foto", data={"action": "remover"})
    with app.app_context():
        assert db.session.get(V2UserPhoto, admin_id) is None
    assert client.get(src).status_code == 404
    assert 15 in migrations.migration_ids()


def test_area_in_side_menu_and_settings_icon_on_top(app, client, user_client):
    """2.0.0-alfa.33: a lista de áreas vira o cabeçalho do menu lateral (o nome da área não se repete no topo) e
    Configurações sai do rodapé do menu: fica só o ícone no topo, com as telas numa lista."""
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    side = page.split('class="v2-side"')[1].split("</aside>")[0]
    top, side = side.split('class="v2-side-scroll"')
    side, foot = side.split('class="v2-brand"')  # 2.0.0-alfa.139: Configurações no rodapé, ao lado do logo
    assert "data-area-menu" in side and "data-area-menu" not in top
    assert side.count(">Comercial<") == 1  # só na lista de áreas; a área não tem mais título próprio no menu
    assert "Configurações" not in side and "v2-sec-config" not in side
    assert "data-top-menu" not in top
    cfg = foot.split("data-top-menu")[1].split("</details>")[0]
    assert 'aria-label="Configurações"' in cfg and "is-active" in cfg.split("</summary>")[0]  # tela de config aberta
    assert 'is-active" href="/v2/configuracoes/usuarios"' in cfg and ">Dados e integrações<" in cfg
    # o usuário comum só tem Alertas nas configurações (o sino leva para lá): o ícone traz só ela
    mine = user_client.get("/v2/comercial/fila").get_data(as_text=True).split("data-top-menu")[1].split("</details>")[0]
    assert ">Alertas<" in mine and ">Usuários<" not in mine


def test_varias_funcoes_e_sessoes_liberadas(app, client, user_client):
    """2.0.0-alfa.51: a pessoa pode ter várias funções (entra nos pipelines de cada uma) e as sessões liberadas uma a
    uma, cada uma como editor ou visualizador; o visualizador abre a tela, mas nada que grava passa."""
    from app.v2 import acessos, crm

    with app.app_context():
        comum_id = User.query.filter_by(username="comum").one().id
    modal = client.get(f"/v2/configuracoes/usuarios/{comum_id}/editar").get_data(as_text=True)
    # todas as sessões do sistema: áreas, as de dentro das sanfonas, dados do Pipedrive, topo e configurações
    # 2.0.0-alfa.52: sempre aberta, com as sanfonas (SDR, Closer) como subtítulos e um "marcar todas" por área
    for text in ("> Comercial</label></h4>", '<p class="v2-session-sub">SDR</p>', '<p class="v2-session-sub">Closer</p>',
                 "> Dados do Pipedrive</label></h4>", "Backlog", "Alertas (sino)",
                 "> Configurações</label></h4>", 'value="envios"', 'name="nivel_cof.contratos"', "só com crachá",
                 "data-check-all", 'type="hidden" name="personalizar" value="1"'):
        assert text in modal, text
    # SDR e closer ao mesmo tempo: nas duas listas de responsáveis
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"funcao": ["sdr", "closer"]})
    with app.app_context():
        comum = db.session.get(User, comum_id)
        assert secoes.functions_of(comum) == ["sdr", "closer"] and comum.v2_level == "SDR · Closer"
        assert comum_id in {u.id for u in crm.sdr_choices()} and comum_id in {u.id for u in crm.closer_choices()}
    page = client.get("/v2/configuracoes/usuarios").get_data(as_text=True)
    head = page.split('class="v2-users-row v2-users-head"')[1].split("</div>")[0]
    assert head.index(">Função<") < head.index(">Sessões liberadas<") < head.index(">Permissão<")
    row = page.split(f'id="u{comum_id}"')[1].split("</li>")[0]
    assert row.count('class="v2-chip"') == 2 and "Padrão da função" in row
    assert f'/v2/configuracoes/usuarios/{comum_id}/editar#sessoes' in row  # a coluna abre a edição das sessões
    # as duas funções abrem as telas das duas, pelo menu
    side = user_client.get("/v2/crm/funil-prospeccao").get_data(as_text=True).split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'data-group="sdr"' in side and 'data-group="closer"' in side
    # sessões uma a uma: Pipeline SDR como editor, Cadências como visualizador, e o topo (Versão 2.0)
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso",
                data={"funcao": ["sdr", "closer"], "personalizar": "1",
                      "pagina": ["crm.sdr", "crm.cadencias", "andamento"],
                      "nivel_crm.sdr": "editar", "nivel_crm.cadencias": "ver", "nivel_andamento": "ver"})
    with app.app_context():
        assert acessos.summary(db.session.get(User, comum_id)) == {"label": "3 sessões", "detail": "2 só visualizam",
                                                                   "custom": True}
    page = user_client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    side = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert 'href="/v2/crm/funil-prospeccao"' in side and 'href="/v2/crm/cadencias"' in side
    assert 'href="/v2/crm/funil-vendas"' not in side and "Só visualização" not in page
    assert "v2-backlog-bar" in page  # Backlog em Configurações
    assert "data-area-menu" not in page  # uma área só (Comercial): sem a lista de áreas (2.0.0-alfa.138)
    assert "data-area-menu" in client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    # tela não marcada: volta para a primeira liberada
    resp = user_client.get("/v2/crm/funil-vendas")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/v2/crm/funil-prospeccao")
    # visualizador: abre com o aviso, e o que grava é recusado
    cad = user_client.get("/v2/crm/cadencias").get_data(as_text=True)
    assert "Só visualização" in cad
    resp = user_client.post(f"/v2/crm/cadencias/horario/{comum_id}", data={"inicio": "06:00", "fim": "07:00"},
                            headers={"Referer": "http://localhost/v2/crm/cadencias"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/v2/crm/cadencias")
    assert "só de visualização" in user_client.get("/v2/crm/cadencias").get_data(as_text=True)
    resp = user_client.post("/v2/andamento/backlog/novo", json={"x": 1})
    assert resp.status_code == 403 and "visualização" in resp.get_json()["erro"]
    # como editor, a mesma ação passa pelo controle de sessões (a tela decide o resto)
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso",
                data={"funcao": ["sdr", "closer"], "personalizar": "1", "pagina": ["crm.sdr", "crm.cadencias"]})
    resp = user_client.post(f"/v2/crm/cadencias/horario/{comum_id}", data={"inicio": "06:00", "fim": "07:00"})
    assert "só de visualização" not in user_client.get("/v2/crm/cadencias").get_data(as_text=True)
    # botão Voltar às sessões padrão das funções
    assert "Voltar às sessões padrão" in client.get(f"/v2/configuracoes/usuarios/{comum_id}/editar").get_data(as_text=True)
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso",
                data={"funcao": ["sdr"], "personalizar": "1", "pagina": ["crm.sdr"], "padrao": "1"})
    with app.app_context():
        assert secoes.page_levels(db.session.get(User, comum_id)) is None
    # sem nenhuma marcada: volta ao padrão das funções
    client.post(f"/v2/configuracoes/usuarios/{comum_id}/acesso", data={"funcao": ["sdr"], "personalizar": "1"})
    with app.app_context():
        assert secoes.page_levels(db.session.get(User, comum_id)) is None


def test_menu_sem_dados_do_pipedrive(app, client):
    """2.0.0-alfa.149: Dados do Pipedrive sai do rodapé do menu; só fica para quem não tem nenhuma outra tela."""
    sdr_id = add_user(app, "sergio", pd_role="sdr")
    sdr = login(app, "sergio")
    page = sdr.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert 'data-group="sdr"' in page and "data-legacy" not in page and "Dados do Pipedrive" not in page
    client.post(f"/v2/configuracoes/usuarios/{sdr_id}/acesso", data={"funcao": "sdr", "personalizar": "1",
                                                                     "pagina": ["ligacoes"], "nivel_ligacoes": "ver"})
    page = sdr.get("/v2/", follow_redirects=True).get_data(as_text=True)
    assert "data-legacy" in page and "data-area-menu" not in page

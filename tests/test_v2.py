"""Nova versão (v2): só administradores e admin master, convive com o sistema atual, páginas hospedadas
e versionamento."""

import json
import pathlib

from app import version
from app.models import PipedriveUser, User, db
from app.v2.migrations import MIGRATIONS, run_migrations
from app.v2.models import V2Document, V2SchemaMigration

from .conftest import login


def make_master(app, username="admin"):
    with app.app_context():
        user = User.query.filter_by(username=username).one()
        user.is_superadmin = True
        db.session.commit()


def add_user(app, username, admin=False, pd_role=None):
    """Usuário do sistema; com pd_role vira o login de um SDR/closer ligado ao Pipedrive."""
    with app.app_context():
        pd_id = None
        if pd_role is not None:
            pd_id = 900 + User.query.count()
            db.session.add(PipedriveUser(id=pd_id, name=username.title(), role=pd_role))
        user = User(username=username, name=username.title(), is_admin=admin, pd_user_id=pd_id)
        user.set_password("senha123")
        db.session.add(user)
        db.session.commit()
        return user.id


def test_only_admins_see_new_version(app, client, user_client):
    """Por enquanto a nova versão é só de administradores e admin master; SDR, closer e os outros não."""
    add_user(app, "sdr", pd_role="sdr")
    add_user(app, "closer", pd_role="closer")
    assert app.test_client().get("/v2/").status_code == 302  # sem login: vai para a entrada
    paths = ["/v2/", "/v2/comercial/", "/v2/prototipos/bestpipe/", "/v2/api/docs/simulador/metas"]
    for path in paths:
        assert user_client.get(path).status_code == 404, path  # para o usuário comum a nova versão nem existe
    sdr, closer = login(app, "sdr"), login(app, "closer")
    for restricted in [sdr, closer]:  # como em qualquer tela fora de Metas e Ligações, voltam para as próprias metas
        for path in paths:
            response = restricted.get(path)
            assert response.status_code == 302 and response.headers["Location"].endswith("/metas"), path
    for other in [user_client, sdr, closer]:
        assert "Nova versão" not in other.get("/metas", follow_redirects=True).get_data(as_text=True)
    assert client.get("/v2/").status_code == 200  # administrador já entra
    page = client.get("/").get_data(as_text=True)
    assert "Nova versão" in page and "/v2/" in page
    assert "Administrador" in client.get("/v2/").get_data(as_text=True)
    make_master(app)
    assert "Admin master" in login(app, "admin").get("/v2/").get_data(as_text=True)


def test_admin_loses_access_when_demoted(app):
    other_id = add_user(app, "outro", admin=True)
    outro = login(app, "outro")
    assert outro.get("/v2/").status_code == 200
    with app.app_context():
        db.session.get(User, other_id).is_admin = False
        db.session.commit()
    assert outro.get("/v2/").status_code == 404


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
    assert user_client.get("/v2/").status_code == 404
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
    assert "Admin master" in login(app, "dono@best.com").get("/v2/").get_data(as_text=True)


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
    for path in ["/v2/", "/v2/comercial/", "/v2/comercial/bestpipe", "/v2/comercial/prospeccao", "/v2/comercial/cof",
                 "/v2/comercial/base", "/v2/comercial/comissoes", "/v2/gestao/", "/v2/gestao/simulador",
                 "/v2/gestao/metas", "/v2/marketing/", "/v2/marketing/copy", "/v2/onboarding/", "/v2/ongoing/",
                 "/v2/versoes"]:
        assert master.get(path).status_code == 200, path
    home = master.get("/v2/").get_data(as_text=True)
    for block in ["Marketing", "Comercial", "Onboarding", "Ongoing", "Gestão à Vista"]:
        assert block in home
    assert "Simulador de funil comercial" in home and "Gestão de comissões" in home
    assert master.get("/v2/comercial/inexistente").status_code == 404
    assert master.get("/v2/blocoerrado/").status_code == 404


def test_hosted_prototypes(app):
    make_master(app)
    master = login(app, "admin")
    bestpipe = master.get("/v2/prototipos/bestpipe/")
    assert bestpipe.status_code == 200 and b"BestPipe" in bestpipe.data
    assert "private" in bestpipe.headers["Cache-Control"]
    assert master.get("/v2/prototipos/bestpipe/assets/logo-best-branco.png").status_code == 200
    assert master.get("/v2/prototipos/bestpipe/../../__init__.py").status_code == 404
    simulator = master.get("/v2/prototipos/simulador/").get_data(as_text=True)
    assert "window.__V2_DB" in simulator and "v2-db.js" in simulator
    assert "self.claude?.hot" not in simulator and "frame-runtime" not in simulator
    assert master.get("/v2/prototipos/simulador/logo.png").status_code == 200
    assert master.get("/v2/prototipos/simulador/v2-db.js").status_code == 200
    # quem não é administrador não alcança os arquivos
    assert login(app, "comum").get("/v2/prototipos/bestpipe/").status_code == 404


def test_shared_documents_api(app):
    make_master(app)
    master = login(app, "admin")
    api = "/v2/api/docs/simulador"
    put = lambda path, body: master.put(api + path, data=json.dumps(body), content_type="application/json")
    assert put("/metas/2027-sdr-time", {"ano": 2027, "equipe": "sdr", "tipo": "time", "m": [20] * 12}).status_code == 200
    assert put("/metas/c1", {"ano": 2027, "equipe": "sdr", "tipo": "colab", "nome": "Ana", "m": [10] * 12}).status_code == 200
    assert put("/metas/c2", {"ano": 2026, "equipe": "sdr", "tipo": "colab", "nome": "Velho", "m": []}).status_code == 200
    rows = master.get(api + "/metas?ano=2027").get_json()["docs"]
    assert sorted(r["id"] for r in rows) == ["2027-sdr-time", "c1"]
    assert put("/metas/c1", {"ano": 2027, "nome": "Ana Souza"}).status_code == 200  # sobrescreve
    assert [r["data"]["nome"] for r in master.get(api + "/metas?ano=2027").get_json()["docs"] if r["id"] == "c1"] == ["Ana Souza"]
    assert master.delete(api + "/metas/c1").status_code == 200
    assert len(master.get(api + "/metas?ano=2027").get_json()["docs"]) == 1
    assert put("/equipes/sdr", {"indicador": "reuniões realizadas"}).status_code == 200
    assert put("/outra/x", {}).status_code == 404  # coleção que o simulador não usa
    assert put("/metas/inválido id", {}).status_code in (400, 404)
    assert master.put(api + "/metas/x", data="[1,2]", content_type="application/json").status_code == 400
    assert put("/metas/grande", {"x": "a" * 30_000}).status_code == 413
    with app.app_context():
        doc = V2Document.query.filter_by(doc_id="2027-sdr-time").one()
        assert doc.updated_by == User.query.filter_by(username="admin").one().id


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
    """O job marcar-versao do deploy: marca cada versão do CHANGELOG no commit da linha "Commit:" ou, se for a versão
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
    """A nova versão só lê: abrir as telas dela não grava nada nas tabelas do sistema atual."""
    make_master(app)
    master = login(app, "admin")
    with app.app_context():
        before = {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                  for t in db.metadata.sorted_tables if not t.name.startswith("v2_")}
    for path in ["/v2/", "/v2/comercial/", "/v2/comercial/prospeccao", "/v2/gestao/", "/v2/versoes"]:
        master.get(path)
    with app.app_context():
        after = {t.name: db.session.execute(db.select(db.func.count()).select_from(t)).scalar()
                 for t in db.metadata.sorted_tables if not t.name.startswith("v2_")}
    assert before == after

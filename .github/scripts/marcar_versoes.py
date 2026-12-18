"""Cria no repositório as marcas de versão (tags vX.Y.Z) que ainda não existem.

Roda no workflow de deploy, depois de publicar (só o Python da máquina, sem dependências). Para cada versão do
CHANGELOG.md que ainda não tem marca no GitHub:
- se a entrada tem a linha "Commit: <hash>", a marca vai nesse commit (versões de antes desta automação);
- se é a versão atual de uma das linhas (LEGACY ou NEXT em app/version.py), vai no commit que acabou de ser publicado;
- senão, fica sem marca e o log avisa.
Marca que já existe nunca é mexida.

Cada marca é enviada sozinha. O token do Actions não pode criar uma referência para um commit cujo arquivo de workflow
é diferente do atual (o GitHub recusa: "refusing to allow a GitHub App to create or update workflow"). Nesse caso
a marca fica para alguém criar com o próprio acesso, o log mostra o comando, e o job não falha: as outras marcas e
o deploy já valeram.
"""

import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class GitError(Exception):
    pass


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip()


def load_version_module():
    """Carrega app/version.py sozinho (sem importar o app, que precisaria do Flask)."""
    spec = importlib.util.spec_from_file_location("versao", os.path.join(ROOT, "app", "version.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def remote_tags() -> set[str]:
    tags = set()
    for line in git("ls-remote", "--tags", "origin").splitlines():
        ref = line.split("\t")[-1]
        if ref.startswith("refs/tags/"):
            tags.add(ref[len("refs/tags/"):].removesuffix("^{}"))
    return tags


def main() -> int:
    versao = load_version_module()
    current = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD")
    entries = versao.changelog()
    listed = {e["version"] for e in entries}
    for number in (versao.LEGACY, versao.NEXT):
        if number not in listed:
            print(f"::warning::A versão {number} (app/version.py) não tem entrada no CHANGELOG.md: fica sem marca.")
    existing = remote_tags()
    created = []
    for entry in entries:
        tag = "v" + entry["version"]
        if tag in existing:
            continue
        commit = entry.get("commit") or (current if entry["version"] in (versao.LEGACY, versao.NEXT) else None)
        if not commit:
            print(f"::warning::{tag} fica sem marca: não é a versão atual e o CHANGELOG não diz o commit (linha 'Commit:').")
            continue
        title = f"{entry['version']} · {entry['title']}" if entry["title"] else entry["version"]
        git("tag", "-a", tag, commit, "-m", title)
        created.append(tag)
        print(f"Marca {tag} → {git('rev-parse', '--short', tag + '^{commit}')} ({title})")
    if not created:
        print("Nenhuma marca nova: as versões do CHANGELOG já estão marcadas.")
        return 0
    sent, blocked = [], []
    for tag in created:
        try:
            git("push", "origin", f"refs/tags/{tag}")
            sent.append(tag)
        except GitError as error:
            if "workflow" not in str(error) or "permission" not in str(error):
                raise
            commit = git("rev-parse", tag + "^{commit}")
            message = git("tag", "-l", "--format=%(contents:subject)", tag)
            git("tag", "-d", tag)
            blocked.append(tag)
            print(f"::warning::{tag} não foi criada: o commit {commit[:7]} tem outra versão do arquivo de workflow e o "
                  "token do Actions não pode publicar mudanças de workflow. Crie com o seu acesso: "
                  f"git tag -a {tag} {commit} -m \"{message}\" && git push origin refs/tags/{tag}")
    if sent:
        print("Marcas enviadas:", ", ".join(sent))
    if blocked:
        print("Ficaram para criar à mão:", ", ".join(blocked))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GitError as error:
        print(f"::error::Não deu para criar as marcas de versão. {error}")
        sys.exit(1)

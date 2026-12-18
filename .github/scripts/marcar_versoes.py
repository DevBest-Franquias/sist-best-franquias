"""Cria no repositório as marcas de versão (tags vX.Y.Z) que ainda não existem.

Roda no workflow de deploy, depois de publicar (só o Python da máquina, sem dependências). Para cada versão do
CHANGELOG.md que ainda não tem marca no GitHub:
- se a entrada tem a linha "Commit: <hash>", a marca vai nesse commit (versões de antes desta automação);
- se é a versão atual de uma das linhas (LEGACY ou NEXT em app/version.py), vai no commit que acabou de ser publicado;
- senão, fica sem marca e o log avisa.
Marca que já existe nunca é mexida.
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
    if created:
        git("push", "origin", *[f"refs/tags/{tag}" for tag in created])
        print("Marcas enviadas:", ", ".join(created))
    else:
        print("Nenhuma marca nova: as versões do CHANGELOG já estão marcadas.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GitError as error:
        print(f"::error::Não deu para criar as marcas de versão. {error}")
        sys.exit(1)

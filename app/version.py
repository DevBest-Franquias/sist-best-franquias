"""Versões do sistema.

Duas linhas convivem enquanto o revamp é construído:

- 1.x: o sistema atual (Prospecção ativa). A 1.0.0 é a foto dele antes do revamp (tag git v1.0.0):
  dá para voltar a ela a qualquer momento. Correções nele sobem o último número (1.0.1, 1.0.2…).
- 2.x: a nova versão (v2). Desde a V0 (2.0.0-alfa.3) todos entram, cada um com o seu perfil de acesso. Enquanto
  estiver em construção é "alfa"
  (2.0.0-alfa.1, alfa.2…); quando for liberada para todos, vira 2.0.0.

Toda versão nova ganha uma entrada no CHANGELOG.md (a tela de versões lê de lá). A marca no git (tag vX.Y.Z) é
criada pelo workflow de deploy (.github/scripts/marcar_versoes.py) no primeiro deploy que traz o número novo.
"""

import os
import re
import subprocess
from functools import lru_cache

LEGACY = "1.0.3"
NEXT = "2.0.0-alfa.113"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
BUILD_FILE = os.path.join(ROOT, "app", "build.txt")  # gravado pelo deploy (GitHub Actions), fora do git


@lru_cache(maxsize=1)
def build() -> str:
    """Commit publicado: o arquivo gravado pelo deploy, VERCEL_GIT_COMMIT_SHA ou, localmente, o git."""
    try:
        with open(BUILD_FILE, encoding="utf-8") as fh:
            sha = fh.read().strip()
    except OSError:
        sha = ""
    sha = sha or os.environ.get("VERCEL_GIT_COMMIT_SHA", "").strip()
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                 timeout=2).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            sha = ""
    return sha[:7]


COMMIT = re.compile(r"^Commit:\s*`?(?P<sha>[0-9a-f]{7,40})`?\s*$")  # versões de antes da marcação automática
HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]\s*[—-]\s*(?P<date>[^·]+?)\s*(?:·\s*(?P<title>.+))?$")


@lru_cache(maxsize=1)
def changelog() -> list[dict]:
    """Entradas do CHANGELOG.md, da mais nova para a mais antiga: versão, data, título e itens."""
    try:
        with open(CHANGELOG, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    entries: list[dict] = []
    for line in lines:
        match = HEADING.match(line.strip())
        if match:
            entries.append({"version": match["version"], "date": match["date"].strip(),
                            "title": (match["title"] or "").strip(), "items": [], "commit": None, "line": "v2" if
                            match["version"].startswith("2") else "v1"})
        elif entries and COMMIT.match(line.strip()):
            entries[-1]["commit"] = COMMIT.match(line.strip())["sha"]
        elif entries and line.startswith("- "):
            entries[-1]["items"].append(line[2:].strip())
        elif entries and line.startswith("  ") and entries[-1]["items"]:
            entries[-1]["items"][-1] += " " + line.strip()
    return entries

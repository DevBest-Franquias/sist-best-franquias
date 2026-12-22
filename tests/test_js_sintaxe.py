"""Os scripts das telas precisam abrir sem erro de sintaxe: um bloco sem fechar derruba o arquivo inteiro."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = sorted((Path(__file__).parent.parent / "public" / "static").glob("*.js"))


@pytest.mark.skipif(shutil.which("node") is None, reason="sem node")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_script_syntax(script):
    result = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

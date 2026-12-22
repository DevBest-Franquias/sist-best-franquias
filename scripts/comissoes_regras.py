"""Traz a tabela de regras de comissão do repositório do sistema de comissões para o BestPipe.

    python scripts/comissoes_regras.py ../comissoes-best-franquias

As telas não são mais copiadas: desde a 2.0.0-alfa.76 elas são do BestPipe (public/static/comissoes/).
A tabela de regras é confidencial: vai para app/ (só o servidor lê), nunca para public/.
"""

import json
import subprocess
import sys
from pathlib import Path

REGRAS = Path(__file__).resolve().parent.parent / "app" / "v2" / "com_regras.json"


def regras(origem: Path) -> None:
    src = origem / "api" / "src"
    codigo = "".join((src / nome).read_text().replace("export const ", "const ").replace(": any", "")
                     for nome in ("regras-comissao.ts", "guia-comissoes.ts"))
    codigo += "\nprocess.stdout.write(JSON.stringify({regras: REGRAS_COMISSAO, guia: GUIA_COMISSOES}));"
    saida = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, check=True).stdout
    REGRAS.write_text(json.dumps(json.loads(saida), ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "api" / "src" / "regras-comissao.ts").exists():
        sys.exit(__doc__)
    regras(Path(sys.argv[1]).resolve())
    print("Regras atualizadas.")

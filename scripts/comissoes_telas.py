"""Traz as telas e a tabela de regras do sistema de comissões para o BestPipe (fase 2).

    python scripts/comissoes_telas.py ../comissoes-best-franquias

Enquanto os dois sistemas convivem, as telas continuam sendo editadas lá: rode de novo a cada mudança. Não edite à mão
public/static/comissoes/ nem app/v2/com_regras.json. Aqui só mudam os endereços e a trava de consulta; o visual próprio
do BestPipe fica em public/static/comissoes.css. Se um trecho adaptado mudar lá, o script para e avisa.

A tabela de regras é confidencial: vai para app/ (só o servidor lê), nunca para public/.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TELAS = RAIZ / "public" / "static" / "comissoes"
REGRAS = RAIZ / "app" / "v2" / "com_regras.json"
API, ASSETS = "/v2/comissoes/api", "/static/comissoes/assets/"

# trechos do app.js trocados um a um (cada um existe uma vez)
TROCAS = [
    ('  const op = {method: metodo,',
     '  if (window.BESTPIPE.consulta && metodo !== "GET") throw new Error(window.BESTPIPE.consulta);\n'
     '  const op = {method: metodo,'),
    # recusa em JSON, para a mensagem aparecer na tela
    ('headers: {"X-Requested-With": "comissoes"}', 'headers: {"X-Requested-With": "comissoes", Accept: "application/json"}'),
    # sessão do BestPipe vencida: o servidor manda para a tela de login, que não cabe dentro do quadro
    ('  const j = await r.json().catch(() => ({}));',
     '  if (r.redirected) { window.top.location.reload(); throw new Error("Sessão expirada"); }\n'
     '  const j = await r.json().catch(() => ({}));'),
    # link de venda do franqueado: continua no endereço de sempre
    ('location.origin + location.pathname + "#/registrar/"', 'window.BESTPIPE.publico + "#/registrar/"'),
    # anexo da nota sem login (vai no PDF de solicitação de pagamento)
    ('${location.origin}/api/publico/anexo/', '${location.origin}/comissoes/anexo/'),
    # arquivo que não passa pela Vercel (acima de 4 MB): o navegador sobe direto no R2
    ('  const fd = new FormData(); fd.append("arquivo", a.file);\n',
     '  if (a.file.size > 4000000) {\n'
     '    const s = await api("POST", "/arquivos/envio", {nome: a.file.name, tipo: a.file.type, tamanho: a.file.size});\n'
     '    let foi; try { foi = (await fetch(s.url, {method: "PUT", body: a.file, headers: {"Content-Type": s.tipo}})).ok; } '
     'catch (e) { foi = false; }\n'
     '    if (!foi) throw new Error("O arquivo não subiu. Se ele tem mais de 4 MB, avise o administrador do BestPipe.");\n'
     '    return (await api("POST", "/arquivos/pronto", {envio: s.envio})).id;\n'
     '  }\n'
     '  const fd = new FormData(); fd.append("arquivo", a.file);\n'),
    # senha, só do franqueado: o time entra com o login do BestPipe
    ('else if (!id) return fail("Defina uma senha', 'else if (!id && perfil === "franqueado") return fail("Defina uma senha'),
    ('$("#u-uni-box").hidden = $("#u-p").value !== "franqueado";',
     '$("#u-uni-box").hidden = $("#u-s-box").hidden = $("#u-p").value !== "franqueado";'),
]


def telas(origem: Path) -> None:
    js = (origem / "frontend" / "app.js").read_text()
    for antes, depois in TROCAS:
        if js.count(antes) != 1:
            sys.exit(f"O trecho mudou no sistema de comissões, confira TROCAS: {antes}")
        js = js.replace(antes, depois)
    js = js.replace('fetch("/api" + caminho', f'fetch("{API}" + caminho').replace("/api/arquivos/", f"{API}/arquivos/")
    for aspas in ('"', "`"):
        js = js.replace(f"{aspas}assets/", f"{aspas}{ASSETS}")
    sobras = [linha.strip()[:120] for linha in js.splitlines()
              if '"/api' in linha and "/api/publico/" not in linha]  # (o link público não abre por aqui)
    if sobras:
        sys.exit("Endereço da API sem adaptar: " + " | ".join(sobras))
    shutil.rmtree(TELAS, ignore_errors=True)
    shutil.copytree(origem / "frontend" / "assets", TELAS / "assets")
    (TELAS / "app.js").write_text(js)
    shutil.copy(origem / "frontend" / "styles.css", TELAS / "styles.css")


def regras(origem: Path) -> None:
    src = origem / "api" / "src"
    codigo = "".join((src / nome).read_text().replace("export const ", "const ").replace(": any", "")
                     for nome in ("regras-comissao.ts", "guia-comissoes.ts"))
    codigo += "\nprocess.stdout.write(JSON.stringify({regras: REGRAS_COMISSAO, guia: GUIA_COMISSOES}));"
    saida = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, check=True).stdout
    REGRAS.write_text(json.dumps(json.loads(saida), ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "frontend" / "app.js").exists():
        sys.exit(__doc__)
    pasta = Path(sys.argv[1]).resolve()
    telas(pasta)
    regras(pasta)
    commit = subprocess.run(["git", "-C", str(pasta), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    (TELAS / "ORIGEM.txt").write_text(f"comissoes-best-franquias {commit.stdout.strip()}\n"
                                      "Gerado por scripts/comissoes_telas.py: não edite aqui.\n")
    print("Telas e regras atualizadas.")

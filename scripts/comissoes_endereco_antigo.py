"""Muda o endereço antigo de comissões para buscar no BestPipe: é o passo 2 da virada (docs/comissoes-integracao.md).

    python scripts/comissoes_endereco_antigo.py ../comissoes-best-franquias

Só altera os arquivos de frontend/ de lá; publicar é um commit na main daquele repositório. A partir daí o sistema antigo
para de receber gravações e o endereço mostra "em atualização" até a virada ser ligada no BestPipe. Para voltar atrás,
desfaça o commit (git revert). Se um trecho mudou lá, o script para sem alterar nada.
"""

import re
import sys
from pathlib import Path

ANTES = "https://comissoes-best-api.bestfranquias.workers.dev/api/:path*"
DEPOIS = "https://sist-bestpipe.vercel.app/comissoes/api/:path*"

SOBE = ('async function sobeDireto(rota, file) {  // acima de 4 MB não passa pela Vercel: vai direto ao armazenamento\n'
        '  const s = await api("POST", rota, {nome: file.name, tipo: file.type, tamanho: file.size});\n'
        '  let foi; try { foi = (await fetch(s.url, {method: "PUT", body: file, headers: {"Content-Type": s.tipo}})).ok; } '
        'catch (e) { foi = false; }\n'
        '  if (!foi) throw new Error("O arquivo não subiu. Tente um arquivo de até 4 MB ou fale com a Best Franquias.");\n'
        '  return s.envio;\n}\n')

TROCAS = {
    "vercel.json": [(ANTES, DEPOIS)],
    "app.js": [
        ("async function enviaArquivo(a) {", SOBE + "async function enviaArquivo(a) {"),
        ('  const fd = new FormData(); fd.append("arquivo", a.file);\n',
         '  if (a.file.size > 4000000) return (await api("POST", "/arquivos/pronto", '
         '{envio: await sobeDireto("/arquivos/envio", a.file)})).id;\n'
         '  const fd = new FormData(); fd.append("arquivo", a.file);\n'),
        # link de venda: o recibo do envio direto vai no lugar do arquivo
        ('      if (apolice && apolice.file) fd.append("apolice", apolice.file);\n', ""),
        ('      try { await api("POST", `/publico/${token}/vendas`, fd); }\n',
         '      try {\n'
         '        if (apolice.file.size > 4000000) fd.append("envio", await sobeDireto(`/publico/${token}/envio`, '
         'apolice.file));\n'
         '        else fd.append("apolice", apolice.file);\n'
         '        await api("POST", `/publico/${token}/vendas`, fd);\n'
         '      }\n'),
        ("Use o e-mail e a senha cadastrados pelo administrador.",
         "Use o e-mail e a senha da sua unidade. Equipe da Best Franquias: entre pelo sistema interno."),
    ],
}


def main(origem: Path) -> None:
    novos = {}
    for nome, trocas in TROCAS.items():
        texto = (origem / "frontend" / nome).read_text()
        for antes, depois in trocas:
            if texto.count(antes) != 1:
                sys.exit(f"O trecho mudou em {nome}, confira TROCAS: {antes.strip()[:100]}")
            texto = texto.replace(antes, depois)
        novos[nome] = texto
    # o navegador guarda o app.js pelo ?v=: sem trocar, a tela antiga continuaria
    pagina = (origem / "frontend" / "index.html").read_text()
    novos["index.html"], n = re.subn(r"(app\.js\?v=)[\w.-]+", r"\1bestpipe1", pagina)
    if n != 1:
        sys.exit("Não achei o ?v= do app.js em index.html.")
    for nome, texto in novos.items():
        (origem / "frontend" / nome).write_text(texto)
    print("Endereço antigo pronto para publicar:", ", ".join(novos))


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "frontend" / "vercel.json").exists():
        sys.exit(__doc__)
    main(Path(sys.argv[1]))

"""PDF da COF: confere o modelo e gera a COF de cada candidato (fase 4 do envio de COF).

Mesmas regras do envio-cof (src/lib/pdf-core.ts, que usava o pdf-lib):
- o modelo é um PDF com campos de formulário de texto: `candidato_cof` (ou o antigo `nome_completo`, obrigatório),
  `cpf_cof`, `email_cof`, `data_cof` e `id_cof` (opcionais). Cópias de um campo ("cpf_cof.0", "cpf_cof#1") recebem o
  mesmo valor;
- os campos são preenchidos e o formulário é achatado (o texto deixa de ser editável). Campo com fonte negrito no
  modelo sai em Helvetica Bold; numa linha só, o texto que não cabe na largura diminui até caber;
- o "ID da COF", pequeno e em cinza, vai no rodapé de todas as páginas;
- o texto do modelo nunca é alterado: só os campos recebem os dados do candidato.

O texto dos campos é desenhado do mesmo jeito que o pdf-lib desenhava (posição, tamanho e cor da aparência padrão do
campo), para a COF gerada aqui sair igual à que o envio-cof gerava.
"""

from __future__ import annotations

import hashlib
import io
import re
import secrets
import unicodedata
from dataclasses import dataclass

from pypdf import PdfReader, PdfWriter
from pypdf.errors import FileNotDecryptedError, PdfReadError
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

CAMPO_NOME = "nome_completo"
CAMPOS_COF = {"candidato": "candidato_cof", "cpf": "cpf_cof", "email": "email_cof", "data": "data_cof",
              "id": "id_cof"}
CONHECIDOS = [CAMPO_NOME, *CAMPOS_COF.values()]
TAMANHO_MAXIMO = 25 * 1024 * 1024  # 25 MB

ALFABETO_ID = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # sem 0/O e 1/I
TAMANHO_ID = 12

FONTE, NEGRITO = "Helvetica", "Helvetica-Bold"
ASCENT, DESCENT = 718, -207  # métricas da Helvetica (as do pdf-lib)
ID_TAMANHO, ID_MARGEM, ID_CINZA = 7, 36, (0.6, 0.6, 0.62)

MULTILINHA = 1 << 12
OCULTO = 1 << 1  # /F da anotação (não confundir com /Ff do campo)
COMB = 1 << 24
COMBO = 1 << 17  # lista suspensa (/Ch); sem ele é uma lista de opções, que o sistema não preenche
EDITAVEL = 1 << 18  # lista suspensa que aceita texto fora das opções


class ModeloInvalido(ValueError):
    pass


@dataclass
class DadosCof:
    nome_completo: str
    cpf: str  # com pontos e traço
    email: str
    data: str  # por extenso
    id_cof: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gerar_id_cof() -> str:
    """ID aleatório de cada COF (12 caracteres, 60 bits), impresso em todas as páginas."""
    return "".join(ALFABETO_ID[b & 31] for b in secrets.token_bytes(TAMANHO_ID))


def nome_base(nome: str) -> str:
    """Nome do campo sem o sufixo de cópia ("cpf_cof.1" e "cpf_cof#0" viram "cpf_cof")."""
    return re.split(r"[.#]", (nome or "").strip().lower())[0]


# --- leitura do modelo -----------------------------------------------------------------------------------------

def _abrir(data: bytes) -> PdfReader:
    if not data:
        raise ModeloInvalido("O arquivo está vazio.")
    if len(data) > TAMANHO_MAXIMO:
        raise ModeloInvalido("O arquivo passa de 25 MB. Reduza o PDF e tente de novo.")
    if b"%PDF-" not in data[:1024]:
        raise ModeloInvalido("O arquivo não é um PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ModeloInvalido("O PDF está protegido por senha. Envie uma versão sem proteção.")
        len(reader.pages)
    except ModeloInvalido:
        raise
    except FileNotDecryptedError as exc:
        raise ModeloInvalido("O PDF está protegido por senha. Envie uma versão sem proteção.") from exc
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise ModeloInvalido("Não foi possível ler o PDF. O arquivo pode estar corrompido.") from exc
    return reader


def _herdado(d: DictionaryObject, chave: str):
    """Atributo do campo, subindo pelos pais (/FT, /Ff, /DA, /Q, /MaxLen são herdados)."""
    seen = 0
    while d is not None and seen < 50:
        if chave in d:
            return d[chave]
        d = d.get("/Parent")
        d = d.get_object() if d is not None else None
        seen += 1
    return None


def _nome_completo(d: DictionaryObject) -> str:
    partes, seen = [], 0
    while d is not None and seen < 50:
        if "/T" in d:
            partes.append(str(d["/T"]))
        d = d.get("/Parent")
        d = d.get_object() if d is not None else None
        seen += 1
    return ".".join(reversed(partes))


@dataclass
class Widget:
    pagina: int
    annot: DictionaryObject
    nome: str
    tipo: str  # /Tx, /Ch, /Btn, /Sig
    flags: int
    rect: tuple[float, float, float, float]


def _widgets(reader: PdfReader) -> list[Widget]:
    out = []
    for i, page in enumerate(reader.pages):
        for ref in page.get("/Annots") or []:
            a = ref.get_object()
            if a.get("/Subtype") != "/Widget":
                continue
            r = [float(x) for x in a.get("/Rect", [0, 0, 0, 0])]
            rect = (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
            out.append(Widget(i, a, _nome_completo(a), str(_herdado(a, "/FT") or ""),
                              int(_herdado(a, "/Ff") or 0), rect))
    return out


def validar_modelo(data: bytes) -> tuple[int, list[str]]:
    """Confere o PDF do modelo de COF. Devolve (páginas, campos que o sistema vai preencher) ou ModeloInvalido."""
    reader = _abrir(data)
    widgets = _widgets(reader)
    conhecidos = [w for w in widgets if nome_base(w.nome) in CONHECIDOS]
    nao_texto = next((w for w in conhecidos if w.tipo != "/Tx"), None)
    if nao_texto:
        raise ModeloInvalido(f'O campo "{nao_texto.nome}" existe, mas não é um campo de texto.')
    achados = [n for n in CONHECIDOS if any(nome_base(w.nome) == n for w in conhecidos)]
    if CAMPOS_COF["candidato"] not in achados and CAMPO_NOME not in achados:
        existentes = list(dict.fromkeys(w.nome for w in widgets))
        raise ModeloInvalido(
            f'O PDF não tem o campo de formulário "{CAMPOS_COF["candidato"]}" (nome do candidato). Crie um campo de '
            "texto com esse nome exato (por exemplo, no Adobe Acrobat em Preparar formulário) e envie de novo. "
            f"Os campos {CAMPOS_COF['cpf']}, {CAMPOS_COF['email']} e {CAMPOS_COF['data']} são opcionais."
            + (f" Campos encontrados: {', '.join(existentes[:10])}." if existentes
               else " O arquivo não tem nenhum campo de formulário."))
    return len(reader.pages), achados


# --- desenho ---------------------------------------------------------------------------------------------------

def texto_compativel(texto: str) -> str:
    """Troca o que a Helvetica padrão (WinAnsi) não desenha pela letra sem acento, ou tira."""
    out = []
    for ch in texto:
        try:
            ch.encode("cp1252")
            out.append(ch)
            continue
        except UnicodeEncodeError:
            pass
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        try:
            base.encode("cp1252")
            out.append(base)
        except UnicodeEncodeError:
            pass
    return "".join(out)


def _aparencia(da: str) -> tuple[bool, float, tuple]:
    """(negrito, tamanho, cor) da aparência padrão do campo (ex.: "/HeBo 11 Tf 0 g")."""
    m = re.search(r"/([^\s/]+)\s+([\d.]+)\s+Tf", da or "")
    negrito = bool(m and re.search(r"bo", m[1], re.I))
    tamanho = float(m[2]) if m else 0.0
    cor = (0, 0, 0)
    if c := re.search(r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+rg", da or ""):
        cor = (float(c[1]), float(c[2]), float(c[3]))
    elif c := re.search(r"([\d.]+)\s+g(?:\s|$)", da or ""):
        cor = (float(c[1]),) * 3
    return negrito, tamanho, cor


def _altura(tamanho: float, descendente: bool = True) -> float:
    return ((ASCENT - DESCENT) if descendente else ASCENT) / 1000 * tamanho


def _tamanho_automatico(linhas: list[str], fonte: str, largura: float, altura: float, multilinha: bool) -> float:
    """Tamanho automático (0 no modelo): o maior que cabe, igual ao computeFontSize do pdf-lib."""
    tamanho = 4
    while tamanho < 500:
        usadas = 0
        for linha in linhas:
            usadas += 1
            sobra = largura
            palavras = linha.split(" ")
            for i, palavra in enumerate(palavras):
                largura_palavra = stringWidth(palavra if i == len(palavras) - 1 else palavra + " ", fonte, tamanho)
                sobra -= largura_palavra
                if sobra <= 0:
                    usadas += 1
                    sobra = largura - largura_palavra
        if not multilinha and usadas > len(linhas):
            return tamanho - 1
        if _altura(tamanho) * 1.2 * usadas > abs(altura):
            return tamanho - 1
        tamanho += 1
    return tamanho


def _quebrar(texto: str, fonte: str, tamanho: float, largura: float) -> list[str]:
    linhas = []
    for paragrafo in texto.split("\n"):
        atual = ""
        for palavra in paragrafo.split(" "):
            tentativa = f"{atual} {palavra}" if atual else palavra
            if atual and stringWidth(tentativa, fonte, tamanho) > largura:
                linhas.append(atual)
                atual = palavra
            else:
                atual = tentativa
        linhas.append(atual)
    return linhas


def _desenhar_campo(c, w: Widget, texto: str, da_padrao: str, sem_moldura: bool) -> None:
    da = str(_herdado(w.annot, "/DA") or da_padrao or "")
    negrito, tamanho, cor = _aparencia(da)
    fonte = NEGRITO if negrito else FONTE
    x0, y0, x1, y1 = w.rect
    largura, altura = x1 - x0, y1 - y0

    mk = w.annot.get("/MK")
    mk = mk.get_object() if mk is not None else {}
    bs = w.annot.get("/BS")
    borda = float(bs.get_object().get("/W", 1)) if bs is not None and not sem_moldura else 0.0
    if not sem_moldura:  # fundo e borda que o modelo define para o campo
        fundo, contorno = mk.get("/BG"), mk.get("/BC")
        if fundo and len(fundo) == 3:
            c.setFillColorRGB(*[float(v) for v in fundo])
            c.rect(x0, y0, largura, altura, stroke=0, fill=1)
        if contorno and len(contorno) == 3 and borda > 0:
            c.setStrokeColorRGB(*[float(v) for v in contorno])
            c.setLineWidth(borda)
            c.rect(x0 + borda / 2, y0 + borda / 2, largura - borda, altura - borda, stroke=1, fill=0)

    multilinha = bool(w.flags & MULTILINHA)
    texto = texto_compativel(texto)
    if not multilinha:
        texto = re.sub(r"\s*\r?\n\s*", " ", texto)
    max_len = _herdado(w.annot, "/MaxLen")
    if max_len is not None and len(texto) > int(max_len):
        texto = texto[:int(max_len)]
    if not texto:
        return
    pad = 0 if w.flags & COMB else 1
    bx, by = x0 + borda + pad, y0 + borda + pad
    bw, bh = largura - (borda + pad) * 2, altura - (borda + pad) * 2
    alinhamento = int(_herdado(w.annot, "/Q") or 0)

    c.saveState()
    p = c.beginPath()
    p.rect(bx, by, bw, bh)
    c.clipPath(p, stroke=0, fill=0)
    c.setFillColorRGB(*cor)
    if multilinha:
        if not tamanho:
            tamanho = _tamanho_automatico(texto.split("\n"), fonte, bw, bh, True)
        linhas = _quebrar(texto, fonte, tamanho, bw)
        y = by + bh
        for linha in linhas:
            y -= _altura(tamanho) * 1.2
            c.setFont(fonte, tamanho)
            c.drawString(_x(linha, fonte, tamanho, bx, bw, alinhamento), y, linha)
    else:
        if not tamanho:
            tamanho = _tamanho_automatico([texto], fonte, bw, bh, False)
        elif w.tipo == "/Tx":  # não cabe na largura: diminui até caber (mínimo 6)
            disponivel = largura - 4
            ocupado = stringWidth(texto, fonte, tamanho)
            if ocupado > disponivel:
                tamanho = max(6.0, int(tamanho * disponivel / ocupado * 10) / 10)
        y = by + (bh / 2 - _altura(tamanho, descendente=False) / 2)
        c.setFont(fonte, tamanho)
        c.drawString(_x(texto, fonte, tamanho, bx, bw, alinhamento), y, texto)
    c.restoreState()


def _x(texto, fonte, tamanho, bx, bw, alinhamento) -> float:
    w = stringWidth(texto, fonte, tamanho)
    return bx + bw / 2 - w / 2 if alinhamento == 1 else (bx + bw - w if alinhamento == 2 else bx)


def _carimbar_id(c, page, id_cof: str) -> None:
    """ "ID da COF: ..." centralizado embaixo de cada página, como ela aparece na tela (respeita a rotação)."""
    texto = f"ID da COF: {id_cof}"
    largura = stringWidth(texto, FONTE, ID_TAMANHO)
    box = page.cropbox
    x, y, w, h = float(box.left), float(box.bottom), float(box.width), float(box.height)
    rot = (int(page.get("/Rotate", 0) or 0) % 360 + 360) % 360
    c.saveState()
    c.setFont(FONTE, ID_TAMANHO)
    c.setFillColorRGB(*ID_CINZA)
    pos = {90: (x + w - ID_MARGEM, y + h / 2 - largura / 2), 180: (x + w / 2 + largura / 2, y + h - ID_MARGEM),
           270: (x + ID_MARGEM, y + h / 2 + largura / 2)}.get(rot, (x + w / 2 - largura / 2, y + ID_MARGEM))
    c.translate(*pos)
    if rot:
        c.rotate(rot)
    c.drawString(0, 0, texto)
    c.restoreState()


def carimbar_envio(pdf: bytes, texto: str) -> bytes:
    """Escreve `texto` no topo da primeira página, numa etiqueta clara (lê-se também sobre capa escura)."""
    writer = PdfWriter(clone_from=_abrir(pdf))
    page = writer.pages[0]
    box = page.cropbox
    x, y, w, h = float(box.left), float(box.bottom), float(box.width), float(box.height)
    rot = (int(page.get("/Rotate", 0) or 0) % 360 + 360) % 360
    # canto de baixo, à esquerda, de como a página aparece na tela
    origem, largura, altura = {90: ((x + w, y), h, w), 180: ((x + w, y + h), w, h),
                               270: ((x, y + h), h, w)}.get(rot, ((x, y), w, h))
    tamanho = min(9.0, 9.0 * (largura - 48) / stringWidth(texto, NEGRITO, 9))
    etiqueta = stringWidth(texto, NEGRITO, tamanho) + 20
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(page.mediabox.right), float(page.mediabox.top)))
    c.translate(*origem)
    c.rotate(rot)
    c.setFillColorRGB(1, 1, 1)
    c.setStrokeColorRGB(0.8, 0.76, 0.88)
    c.setLineWidth(0.6)
    c.roundRect((largura - etiqueta) / 2, altura - 32, etiqueta, 20, 10, stroke=1, fill=1)
    c.setFillColorRGB(0.306, 0, 0.557)  # #4E008E
    c.setFont(NEGRITO, tamanho)
    c.drawCentredString(largura / 2, altura - 25.2, texto)
    c.showPage()
    c.save()
    buf.seek(0)
    page.merge_page(PdfReader(buf).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _achatar_aparencia(writer: PdfWriter, page, w: Widget, n: int) -> None:
    """Campo que o sistema não preenche: a aparência que ele já tem vai para o conteúdo da página."""
    ap = w.annot.get("/AP")
    ap = ap.get_object() if ap is not None else None
    stream = ap.get("/N") if ap else None
    if stream is None or int(w.annot.get("/F", 0) or 0) & OCULTO:
        return
    obj = stream.get_object()
    if isinstance(obj, DictionaryObject) and "/BBox" not in obj:  # aparência por estado (caixas de seleção)
        estado = w.annot.get("/AS")
        if estado is None or estado not in obj:
            return
        stream = obj[estado]
        obj = stream.get_object()
    bbox = [float(v) for v in obj.get("/BBox", [0, 0, 1, 1])]
    m = [float(v) for v in obj.get("/Matrix", [1, 0, 0, 1, 0, 0])]
    cantos = [(bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[0], bbox[3]), (bbox[2], bbox[3])]
    pts = [(m[0] * a + m[2] * b + m[4], m[1] * a + m[3] * b + m[5]) for a, b in cantos]
    tx0, ty0 = min(p[0] for p in pts), min(p[1] for p in pts)
    tw, th = (max(p[0] for p in pts) - tx0) or 1, (max(p[1] for p in pts) - ty0) or 1
    x0, y0, x1, y1 = w.rect
    sx, sy = (x1 - x0) / tw, (y1 - y0) / th
    nome = NameObject(f"/CofCampo{n}")
    recursos = page["/Resources"].get_object()
    if "/XObject" not in recursos:
        recursos[NameObject("/XObject")] = DictionaryObject()
    recursos["/XObject"].get_object()[nome] = writer._add_object(obj)
    writer._merge_content_stream_to_page(
        page, f"q {sx:.6f} 0 0 {sy:.6f} {x0 - tx0 * sx:.6f} {y0 - ty0 * sy:.6f} cm {nome} Do Q".encode())


def preencher(modelo: bytes, valor_de, id_cof: str | None = None, sem_moldura: bool = False,
              paragrafos: dict | None = None) -> bytes:
    """Preenche os campos de texto (e listas suspensas) com o valor que `valor_de(nome)` devolve, achata o
    formulário e, com `id_cof`, carimba o ID no rodapé. Campos com valor None ficam como estão no modelo.
    `paragrafos` ({chave: função(texto do campo no modelo) -> trechos}) escreve texto corrido no lugar do campo."""
    reader = _abrir(modelo)
    writer = PdfWriter(clone_from=reader)
    acro = writer._root_object.get("/AcroForm")
    acro = acro.get_object() if acro is not None else {}
    da_padrao = str(acro.get("/DA", "") or "")
    widgets = _widgets(reader)
    por_pagina: dict[int, list[Widget]] = {}
    for w in widgets:
        por_pagina.setdefault(w.pagina, []).append(w)

    n = 0
    for i, page in enumerate(writer.pages):
        box = page.mediabox
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(float(box.right), float(box.top)))
        desenhou = False
        for w in por_pagina.get(i, []):
            # o writer é uma cópia: o widget dele é o da mesma posição na página
            preenchivel = w.tipo == "/Tx" or (w.tipo == "/Ch" and w.flags & COMBO)
            valor = valor_de(w.nome) if preenchivel else None
            if valor is not None and w.tipo == "/Ch":
                # lista suspensa: o valor sai como texto; fora das opções, só nas listas editáveis
                valor = re.sub(r"\s+", " ", valor).strip()
                if valor and valor not in _opcoes(w.annot) and not w.flags & EDITAVEL:
                    valor = ""
            if valor is None:
                n += 1
                _achatar_aparencia(writer, page, _widget_do_writer(page, w), n)
                continue
            montar = (paragrafos or {}).get(nome_base(w.nome)) if w.tipo == "/Tx" else None
            if montar is not None:
                _desenhar_paragrafo(c, w, montar(_texto_do_campo(w.annot)), da_padrao)
            else:
                _desenhar_campo(c, w, valor, da_padrao, sem_moldura)
            desenhou = True
        if id_cof:
            _carimbar_id(c, page, id_cof)
            desenhou = True
        # tira os campos (widgets) da página: o formulário fica achatado
        annots = page.get("/Annots")
        if annots is not None:
            resto = ArrayObject([a for a in annots.get_object() if a.get_object().get("/Subtype") != "/Widget"])
            if resto:
                page[NameObject("/Annots")] = resto
            else:
                del page["/Annots"]
        if desenhou:
            c.showPage()
            c.save()
            buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
    if "/AcroForm" in writer._root_object:
        del writer._root_object["/AcroForm"]
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _widget_do_writer(page, w: Widget) -> Widget:
    for ref in page.get("/Annots") or []:
        a = ref.get_object()
        if a.get("/Subtype") != "/Widget":
            continue
        r = [float(x) for x in a.get("/Rect", [0, 0, 0, 0])]
        if (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])) == w.rect \
                and _nome_completo(a) == w.nome:
            return Widget(w.pagina, a, w.nome, w.tipo, w.flags, w.rect)
    return w


def gerar_cof(modelo: bytes, dados: DadosCof) -> bytes:
    """COF personalizada do candidato: campos preenchidos, formulário achatado e o ID em todas as páginas."""
    valores = {CAMPO_NOME: dados.nome_completo, CAMPOS_COF["candidato"]: dados.nome_completo,
               CAMPOS_COF["cpf"]: dados.cpf, CAMPOS_COF["email"]: dados.email, CAMPOS_COF["data"]: dados.data,
               CAMPOS_COF["id"]: dados.id_cof}
    return preencher(modelo, lambda nome: valores.get(nome_base(nome)), id_cof=dados.id_cof)


# --- contratos e aditivos --------------------------------------------------------------------------------------
# O modelo é um PDF com campos de texto ou listas suspensas; cada campo (pelo nome, sem o sufixo de cópia) vira uma
# variável que o time confere e completa antes de gerar o documento (pdf-core.ts do envio-cof).

def _opcoes(annot) -> list[str]:
    out = []
    for o in _herdado(annot, "/Opt") or []:
        o = o.get_object() if hasattr(o, "get_object") else o
        if isinstance(o, list) and o:
            o = o[-1]  # [valor exportado, texto mostrado]
        out.append(str(o))
    return out


def _texto_do_campo(annot) -> str:
    v = _herdado(annot, "/V")
    return str(v).strip() if v is not None and not isinstance(v, (list, DictionaryObject)) else ""


def campos_contrato(reader: PdfReader) -> list[dict]:
    """Campos de texto e listas suspensas, sem repetir as cópias, na ordem do documento (página, de cima para baixo,
    da esquerda para a direita). Lista suspensa traz `opcoes` e `livre` (aceita texto fora delas); campo de texto
    que já vem escrito no modelo traz `texto`."""
    posicoes: dict[str, tuple] = {}
    for w in _widgets(reader):
        if not (w.tipo == "/Tx" or (w.tipo == "/Ch" and w.flags & COMBO)):
            continue
        nome = re.split(r"[.#]", w.nome.strip())[0].strip()
        chave = nome_base(nome)
        if not chave:
            continue
        if w.tipo == "/Ch":
            campo = {"chave": chave, "nome": nome, "opcoes": _opcoes(w.annot), "livre": bool(w.flags & EDITAVEL)}
        else:
            texto = _texto_do_campo(w.annot)
            campo = {"chave": chave, "nome": nome, **({"texto": texto} if texto else {})}
        pos = (w.pagina, -w.rect[1], w.rect[0])
        if chave not in posicoes or pos < posicoes[chave][0]:
            posicoes[chave] = (pos, campo)
    return [campo for _, campo in sorted(posicoes.values(), key=lambda p: p[0])]


def validar_modelo_contrato(data: bytes) -> tuple[int, list[dict]]:
    """Confere o modelo de contrato ou aditivo: PDF legível com pelo menos um campo de texto ou lista suspensa."""
    reader = _abrir(data)
    campos = campos_contrato(reader)
    if not campos:
        raise ModeloInvalido(
            "O PDF não tem nenhum campo de formulário de texto (nem lista suspensa). Crie um campo para cada variável "
            "do contrato (por exemplo, no Adobe Acrobat em Preparar formulário) e envie de novo.")
    return len(reader.pages), campos


def gerar_contrato_pdf(modelo: bytes, valores: dict[str, str], paragrafos: dict | None = None) -> bytes:
    """Contrato ou aditivo: cada campo recebe o valor da sua variável (vazio fica em branco), sem borda nem fundo;
    os `paragrafos` saem em texto corrido justificado, na fonte da marca; o formulário é achatado."""
    chaves = set(paragrafos or {})
    return preencher(modelo, lambda nome: "" if nome_base(nome) in chaves else valores.get(nome_base(nome), ""),
                     sem_moldura=True, paragrafos=paragrafos)


# Parágrafo em texto corrido (o de qualificação do franqueado), na Zalando Sans dos contratos da Best.
ENTRELINHA = 1.275  # 12,75 pt na fonte de 10 pt, como o contrato CFE
ASCENDENTE = 1.17  # do topo do campo até a base da primeira linha
DESCENDENTE = 0.3  # espaço abaixo da última linha (g, p, ç)
_FONTES_PARAGRAFO: tuple[str, str] | None = None


def _fontes_paragrafo() -> tuple[str, str]:
    global _FONTES_PARAGRAFO
    if _FONTES_PARAGRAFO is None:
        import os

        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        pasta = os.path.join(os.path.dirname(__file__), "fontes")
        pdfmetrics.registerFont(TTFont("ZalandoSans", os.path.join(pasta, "ZalandoSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("ZalandoSans-Bold", os.path.join(pasta, "ZalandoSans-Bold.ttf")))
        _FONTES_PARAGRAFO = ("ZalandoSans", "ZalandoSans-Bold")
    return _FONTES_PARAGRAFO


def _texto_na_fonte(texto: str, fonte: str) -> str:
    from reportlab.pdfbase import pdfmetrics

    glifos = pdfmetrics.getFont(fonte).face.charToGlyph
    out = []
    for ch in texto:
        if ord(ch) in glifos or ch.isspace():
            out.append(ch)
            continue
        base = "".join(x for x in unicodedata.normalize("NFD", ch) if not unicodedata.combining(x))
        out.append("".join(x for x in base if ord(x) in glifos))
    return "".join(out)


def _desenhar_paragrafo(c, w: Widget, segmentos: list[dict], da_padrao: str) -> None:
    """Escreve os trechos ({"texto", "negrito"}) justificados dentro do campo; diminui a fonte (de 0,25 em 0,25 pt,
    até 6 pt) se não couber na altura. Mesmo desenho do envio-cof."""
    regular, negrito = _fontes_paragrafo()
    da = str(_herdado(w.annot, "/DA") or da_padrao or "")
    m = re.search(r"([\d.]+)\s+Tf", da)
    tamanho = float(m[1]) if m and float(m[1]) else 10.0
    cor = (0, 0, 0)
    if k := re.search(r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+rg", da):
        cor = (float(k[1]), float(k[2]), float(k[3]))
    palavras, atual = [], None
    for seg in segmentos:
        fonte = negrito if seg.get("negrito") else regular
        for pedaco in re.split(r"(\s+)", _texto_na_fonte(seg.get("texto", ""), fonte)):
            if not pedaco:
                continue
            if pedaco.isspace():
                atual = None
                continue
            if atual is None:
                atual = []
                palavras.append(atual)
            atual.append((pedaco, fonte))
    if not palavras:
        return
    x0, y0, x1, y1 = w.rect
    largura, altura = x1 - x0, y1 - y0

    def larg(p, t):
        return sum(stringWidth(txt, f, t) for txt, f in p)

    def quebrar(t):
        espaco = stringWidth(" ", regular, t)
        linhas, linha, usado = [], [], 0.0
        for p in palavras:
            wp = larg(p, t)
            if linha and usado + espaco + wp > largura:
                linhas.append(linha)
                linha, usado = [], 0.0
            usado += (espaco if linha else 0) + wp
            linha.append(p)
        if linha:
            linhas.append(linha)
        return linhas, espaco

    def alt(t, n):
        return t * ASCENDENTE + (n - 1) * t * ENTRELINHA + t * DESCENDENTE

    linhas, espaco = quebrar(tamanho)
    while tamanho > 6 and alt(tamanho, len(linhas)) > altura:
        tamanho -= 0.25
        linhas, espaco = quebrar(tamanho)
    c.saveState()
    c.setFillColorRGB(*cor)
    base = y0 + altura - tamanho * ASCENDENTE
    for i, linha in enumerate(linhas):
        ocupado = sum(larg(p, tamanho) for p in linha)
        ultima = i == len(linhas) - 1
        vao = (largura - ocupado) / (len(linha) - 1) if not ultima and len(linha) > 1 else espaco
        x = x0
        for p in linha:
            for txt, fonte in p:
                c.setFont(fonte, tamanho)
                c.drawString(x, base, txt)
                x += stringWidth(txt, fonte, tamanho)
            x += vao
        base -= tamanho * ENTRELINHA
    c.restoreState()


# --- PDF das respostas do formulário de qualificação (gerarPdfQualificacao do envio-cof) ------------------------

_A4 = (595.28, 841.89)
_MARGEM = 48
_ROXO = (0x4E / 255, 0x00 / 255, 0x8E / 255)
_ROXO_CLARO = (0x99 / 255, 0x66 / 255, 0xFF / 255)
_CINZA = (0.42, 0.42, 0.45)
_TEXTO = (0.1, 0.1, 0.12)
_LINHA = (0.9, 0.9, 0.92)


def quebrar_linhas(texto: str, fonte: str, tamanho: float, largura: float) -> list[str]:
    """Linhas que cabem na largura (respeita as quebras do próprio texto; palavra maior que a linha é cortada)."""
    linhas = []
    for paragrafo in re.split(r"\r?\n", texto):
        palavras = paragrafo.split()
        if not palavras:
            linhas.append("")
            continue
        atual = ""
        for palavra in palavras:
            tentativa = f"{atual} {palavra}" if atual else palavra
            if stringWidth(tentativa, fonte, tamanho) <= largura:
                atual = tentativa
                continue
            if atual:
                linhas.append(atual)
            resto = palavra
            while stringWidth(resto, fonte, tamanho) > largura:
                n = len(resto) - 1
                while n > 1 and stringWidth(resto[:n], fonte, tamanho) > largura:
                    n -= 1
                linhas.append(resto[:n])
                resto = resto[n:]
            atual = resto
        linhas.append(atual)
    return linhas


def gerar_pdf_qualificacao(titulo: str, candidato: str, email: str, telefone: str, preenchido_em: str, versao,
                           secoes: list[dict]) -> bytes:
    """secoes: [{"titulo", "descricao", "itens": [{"pergunta", "resposta"}]}]. Desenha duas vezes: a primeira só
    conta as páginas, para o rodapé "Página N de T"."""
    paginas = _desenhar_qualificacao(titulo, candidato, email, telefone, preenchido_em, versao, secoes, None)[1]
    return _desenhar_qualificacao(titulo, candidato, email, telefone, preenchido_em, versao, secoes, paginas)[0]


def _desenhar_qualificacao(titulo, candidato, email, telefone, preenchido_em, versao, secoes, total):
    regular, negrito = "Helvetica", "Helvetica-Bold"
    largura = _A4[0] - _MARGEM * 2
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=_A4)
    c.setTitle(f"{titulo} - {candidato}")
    c.setAuthor("Best Franquias")

    def t(s: str) -> str:
        return texto_compativel((s or "").replace("**", ""))

    estado = {"y": 0.0, "pagina": 1}

    def texto(x, y, s, fonte, tamanho, cor):
        c.setFillColorRGB(*cor)
        c.setFont(fonte, tamanho)
        c.drawString(x, y, s)

    def cabecalho(primeira: bool):
        altura = 150 if primeira else 44
        c.setFillColorRGB(*_ROXO)
        c.rect(0, _A4[1] - altura, _A4[0], altura, stroke=0, fill=1)
        texto(_MARGEM, _A4[1] - 30, "best", negrito, 18, (1, 1, 1))
        texto(_MARGEM + stringWidth("best", negrito, 18) + 6, _A4[1] - 29, "FRANQUIAS", regular, 7, (1, 1, 1))
        if primeira:
            ty = _A4[1] - 74
            for linha in quebrar_linhas(t(titulo), negrito, 20, largura):
                texto(_MARGEM, ty, linha, negrito, 20, (1, 1, 1))
                ty -= 24
            texto(_MARGEM, ty - 2, t(candidato), regular, 12, (1, 1, 1))
        else:
            nome = t(candidato)
            texto(_A4[0] - _MARGEM - stringWidth(nome, regular, 9), _A4[1] - 28, nome, regular, 9, (1, 1, 1))
        estado["y"] = _A4[1] - altura - 28

    def rodape():
        if total:
            texto(_MARGEM, 24, texto_compativel(
                f"Best Franquias · Formulário de qualificação · Página {estado['pagina']} de {total}"), regular, 8, _CINZA)

    def nova_pagina():
        rodape()
        c.showPage()
        estado["pagina"] += 1
        cabecalho(False)

    def garantir(espaco: float):
        if estado["y"] - espaco < _MARGEM + 20:
            nova_pagina()

    def paragrafo(s: str, fonte: str, tamanho: float, cor=_TEXTO, recuo: float = 0, entre: float = 1.35):
        for linha in quebrar_linhas(t(s), fonte, tamanho, largura - recuo):
            garantir(tamanho * entre)
            estado["y"] -= tamanho
            texto(_MARGEM + recuo, estado["y"], linha, fonte, tamanho, cor)
            estado["y"] -= tamanho * (entre - 1)

    cabecalho(True)
    for k, v in [("E-mail", email), ("Telefone", telefone), ("Preenchido em", preenchido_em),
                 ("Versão do formulário", str(versao))]:
        garantir(16)
        estado["y"] -= 10
        texto(_MARGEM, estado["y"], t(k), regular, 10, _CINZA)
        texto(_MARGEM + 130, estado["y"], t(v), negrito, 10, _TEXTO)
        estado["y"] -= 6
    estado["y"] -= 10

    for secao in secoes:
        garantir(70)
        estado["y"] -= 14
        topo, pagina_do_titulo = estado["y"], estado["pagina"]
        paragrafo(secao.get("titulo") or "", negrito, 14, _ROXO, 10)
        base = estado["y"] + 14 * 0.35 - 3
        if estado["pagina"] == pagina_do_titulo:  # barrinha ao lado do título
            c.setFillColorRGB(*_ROXO_CLARO)
            c.rect(_MARGEM, base, 3, topo - 1 - base, stroke=0, fill=1)
        if secao.get("descricao"):
            estado["y"] -= 2
            paragrafo(secao["descricao"], regular, 9, _CINZA, 10)
        estado["y"] -= 6
        for item in secao.get("itens") or []:
            garantir(36)
            estado["y"] -= 6
            c.setStrokeColorRGB(*_LINHA)
            c.setLineWidth(0.6)
            c.line(_MARGEM, estado["y"], _MARGEM + largura, estado["y"])
            estado["y"] -= 8
            paragrafo(item.get("pergunta") or "", regular, 9, _CINZA)
            estado["y"] -= 2
            resposta = item.get("resposta") or ""
            paragrafo(resposta or "Sem resposta", negrito if resposta else regular, 10.5, _TEXTO if resposta else _CINZA)
            estado["y"] -= 2
        estado["y"] -= 8
    rodape()
    c.showPage()
    c.save()
    return buf.getvalue(), estado["pagina"]

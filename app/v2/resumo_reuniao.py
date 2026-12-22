"""Resumo da reunião presencial (2.0.0-alfa.95): lê as anotações do link do Granola e monta um PDF da Best.

- O resumo é o que o Granola escreveu na página compartilhada; nada é inventado nem completado aqui.
- Só o site do Granola é acessado (também nos redirecionamentos): o link vem de um formulário.
- O texto lido fica em `v2_meeting.summary` (JSON); o PDF é montado a cada abertura."""

from __future__ import annotations

import html
import io
import json
import os
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlsplit

from ..goals import now_br
from ..models import db

TIMEOUT = 15
MAX_PAGE = 5 * 1024 * 1024
MIN_TEXT = 80  # menos que isso não é uma anotação: página de login, link privado ou removido
MAX_BLOCKS = 600
ASSETS = os.path.join(os.path.dirname(__file__), "..", "..", "public", "static", "brand")


class SummaryError(ValueError):
    """Não deu para ler o link (a mensagem vai para a pessoa)."""


# ------------------------------------------------------------------ link

def is_granola(url: str) -> bool:
    try:
        parts = urlsplit(url or "")
        host = (parts.hostname or "").lower()
        return (parts.scheme == "https" and parts.port in (None, 443) and not parts.username
                and (host == "granola.ai" or host.endswith(".granola.ai")) and len(parts.path) > 1)
    except ValueError:
        return False


class _OnlyGranola(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_granola(newurl):
            raise SummaryError("O link do Granola não está aberto para quem tem o link.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> str:
    if not is_granola(url):
        raise SummaryError("O link precisa ser do Granola (https://notes.granola.ai/…).")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; BestPipe)",
                                                   "Accept": "text/html", "Accept-Language": "pt-BR,pt;q=0.9"})
    try:
        with urllib.request.build_opener(_OnlyGranola).open(request, timeout=TIMEOUT) as response:
            return response.read(MAX_PAGE).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 404, 410):
            raise SummaryError("O Granola não abriu esse link. Confira se a nota está compartilhada com qualquer "
                               "pessoa que tenha o link.") from exc
        raise SummaryError("O Granola não respondeu agora. Tente de novo em alguns minutos.") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise SummaryError("O Granola não respondeu agora. Tente de novo em alguns minutos.") from exc


# ------------------------------------------------------------------ leitura da página

SKIP = {"script", "style", "noscript", "nav", "header", "footer", "button", "svg", "form", "head", "template", "aside"}
VOID = {"br", "img", "input", "meta", "link", "hr", "source", "path", "wbr", "area", "base", "col", "embed", "track"}
BLOCK = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "td", "th"}


class _Reader(HTMLParser):
    """Títulos, parágrafos e listas do texto visível (com o nível de cada item)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.title, self.og = [], "", ""
        self._skip, self._lists, self._text, self._kind, self._in_title = [], 0, [], None, False

    def _flush(self):
        text = " ".join("".join(self._text).split())
        if text and self._kind:
            kind = "h" if self._kind[0] == "h" else "li" if self._kind == "li" else "p"
            self.blocks.append({"t": kind, "x": text, "l": max(self._lists - 1, 0) if kind == "li" else 0})
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            if values.get("property") == "og:title":
                self.og = values.get("content") or ""
        if tag == "title":
            self._in_title = True
        if tag in SKIP:
            self._skip.append(tag)
        if self._skip:
            return
        if tag in ("ul", "ol"):
            self._flush()
            self._lists += 1
        elif tag in BLOCK:
            if tag == "p" and self._kind == "li" and not "".join(self._text).strip():
                return  # <li><p>…</p></li>: continua sendo o item da lista
            self._flush()
            self._kind = tag
        elif tag == "br":
            self._text.append(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self._skip:
            while self._skip and self._skip.pop() != tag:
                pass
            return
        if self._skip:
            return
        if tag in ("ul", "ol"):
            self._flush()
            self._lists = max(self._lists - 1, 0)
            self._kind = None
        elif tag in BLOCK:
            self._flush()
            if tag != "p" or self._kind != "li":
                self._kind = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self._skip and self._kind:
            self._text.append(data)


def _from_html(page: str) -> tuple[list[dict], str]:
    reader = _Reader()
    reader.feed(page)
    reader.close()
    return reader.blocks, reader.og or reader.title


def _node_text(node) -> str:
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "text":
        return str(node.get("text") or "")
    if node.get("type") == "hardBreak":
        return " "
    return "".join(_node_text(n) for n in node.get("content") or [])


def _from_doc(node: dict, level: int = -1) -> list[dict]:
    """Documento no formato do editor (ProseMirror), que a página traz junto com os dados."""
    out: list[dict] = []
    for child in node.get("content") or []:
        if not isinstance(child, dict):
            continue
        kind = child.get("type")
        if kind in ("bulletList", "orderedList", "taskList"):
            for item in child.get("content") or []:
                parts = item.get("content") or [] if isinstance(item, dict) else []
                nested = [p for p in parts if isinstance(p, dict) and str(p.get("type")).endswith("List")]
                text = " ".join(" ".join(_node_text(p) for p in parts if p not in nested).split())
                if text:
                    out.append({"t": "li", "x": text, "l": level + 1})
                out += _from_doc({"content": nested}, level + 1)
        elif kind in ("heading", "paragraph", "blockquote"):
            text = " ".join(_node_text(child).split())
            if text:
                out.append({"t": "h" if kind == "heading" else "p", "x": text, "l": 0})
        elif child.get("content"):
            out += _from_doc(child, level)
    return out


def _embedded(page: str) -> list[list[dict]]:
    """Documentos dentro dos dados da página (Next.js: __NEXT_DATA__ e self.__next_f)."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\]\)', page)
    sources = []
    try:
        sources.append("".join(json.loads(c) for c in chunks))
    except ValueError:
        pass
    data = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if data:
        sources.append(data.group(1))
    decoder, found = json.JSONDecoder(), []
    for source in sources:
        for match in re.finditer(r'\{"type":\s*"doc"', source):
            try:
                doc, _end = decoder.raw_decode(source, match.start())
            except ValueError:
                continue
            found.append(_from_doc(doc))
    return found


def _size(blocks: list[dict]) -> int:
    return sum(len(b["x"]) for b in blocks)


CLOSED = re.compile(r'needsAccess\\*"\s*:\s*true|page you are looking for does not exist')  # nota privada ou apagada


def parse(page: str) -> dict:
    if CLOSED.search(page):
        raise SummaryError("Essa nota do Granola não está aberta. Compartilhe com qualquer pessoa que tenha o link e tente "
                           "de novo.")
    visible, title = _from_html(page)
    best = max(_embedded(page), key=_size, default=[])
    blocks = best if _size(best) >= MIN_TEXT else visible
    if _size(blocks) < MIN_TEXT:
        raise SummaryError("Não encontrei as anotações nesse link do Granola. Confira se a nota está compartilhada com "
                           "qualquer pessoa que tenha o link.")
    title = re.sub(r"\s*[|·–—-]\s*Granola.*$", "", html.unescape(title or "")).strip()[:200]
    if blocks and blocks[0]["x"] == title:
        blocks = blocks[1:]
    return {"title": "" if title.lower() == "granola" else title, "blocks": blocks[:MAX_BLOCKS]}


# ------------------------------------------------------------------ gravação

def generate(meeting, user_id: int) -> None:
    """Lê o link do Granola da reunião e guarda o resumo. SummaryError: o que já estava guardado não muda."""
    from . import crm
    from .models import V2Lead

    data = parse(fetch(meeting.granola_link))
    meeting.summary, meeting.summary_at = json.dumps(data, ensure_ascii=False), now_br()
    lead = db.session.get(V2Lead, meeting.lead_id)
    crm._log(lead, "reuniao", funnel="vendas", user_id=user_id, at=now_br(),
             text=f"Resumo da reunião de {meeting.starts_at:%d/%m às %H:%M} criado com as anotações do Granola")
    db.session.commit()


# ------------------------------------------------------------------ PDF

def _fonts() -> tuple[str, str]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    names = ("BestResumo", "BestResumo-Bold")
    if names[0] not in pdfmetrics.getRegisteredFontNames():
        folder = os.path.join(os.path.dirname(__file__), "fontes")
        pdfmetrics.registerFont(TTFont(names[0], os.path.join(folder, "ZalandoSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont(names[1], os.path.join(folder, "ZalandoSans-Bold.ttf")))
    return names


def pdf(meeting, lead_name: str, closer: str) -> bytes:
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageTemplate, Paragraph, Spacer, Table

    from .cof_publico import MESES

    regular, bold = _fonts()
    glyphs = pdfmetrics.getFont(regular).face.charToGlyph
    data = json.loads(meeting.summary)
    purple, lilac, ink, body, muted = (HexColor(c) for c in ("#4E008E", "#9966FF", "#0E0C12", "#34303D", "#6C6679"))
    soft, line = HexColor("#F5F0FF"), HexColor("#DDD9E6")
    width, height = A4
    margin, band = 48, 190

    def clean(text: str) -> str:  # sem os sinais que a fonte da marca não tem (emoji)
        text = " ".join("".join(c for c in str(text or "") if ord(c) in glyphs or c == " ").split())
        return html.escape(re.sub(r" ([.,;:!?])", r"\1", text), quote=False)

    styles = {
        "title": ParagraphStyle("title", fontName=bold, fontSize=25, leading=28, textColor=white),
        "h": ParagraphStyle("h", fontName=bold, fontSize=13.5, leading=18, textColor=purple, spaceBefore=16, spaceAfter=5,
                            keepWithNext=1),
        "p": ParagraphStyle("p", fontName=regular, fontSize=10.5, leading=16, textColor=body, spaceAfter=6),
        "label": ParagraphStyle("label", fontName=regular, fontSize=8.5, leading=12, textColor=muted),
        "value": ParagraphStyle("value", fontName=bold, fontSize=10.5, leading=14, textColor=ink),
    }

    def item(level: int) -> ParagraphStyle:
        level = min(level, 3)
        return ParagraphStyle(f"li{level}", parent=styles["p"], leftIndent=14 + 14 * level, bulletIndent=3 + 14 * level,
                              spaceAfter=4, bulletFontName=bold, bulletFontSize=10.5, bulletColor=lilac)

    def footer(c, doc):
        c.setStrokeColor(line)
        c.setLineWidth(.6)
        c.line(margin, 44, width - margin, 44)
        c.setFillColor(muted)
        c.setFont(regular, 8.5)
        c.drawString(margin, 30, "Best Franquias · Resumo da reunião")
        c.drawRightString(width - margin, 30, f"Página {doc.page}")

    def cover(c, doc):
        c.saveState()
        path = c.beginPath()
        path.rect(0, height - band, width, band)
        c.clipPath(path, stroke=0)
        c.linearGradient(0, height, width, height, (HexColor("#000000"), lilac))
        c.saveState()  # vidro no canto direito, inclinado, longe do texto
        c.translate(width - 150, height - band - 62)
        c.rotate(-12)
        c.setFillAlpha(.55)
        c.drawImage(os.path.join(ASSETS, "vidro.webp"), 0, 0, 260, 260, mask="auto")
        c.restoreState()
        c.restoreState()
        c.drawImage(os.path.join(ASSETS, "logo-branco.png"), margin, height - 76, 92, 92 * 249 / 600, mask="auto")
        c.setFillColor(white)
        c.setFont(regular, 11)
        c.drawString(margin, height - 112, "Resumo da reunião")
        name = Paragraph(clean(lead_name), styles["title"])
        _w, used = name.wrap(width - margin - 190, 60)
        name.drawOn(c, margin, height - 122 - used)
        footer(c, doc)

    at = meeting.starts_at
    facts = [("Data", f"{at.day} de {MESES[at.month - 1]} de {at.year}"), ("Horário", f"{at:%H:%M}"), ("Closer", closer),
             ("Formato", f"Presencial · {meeting.place}" if meeting.place else "Presencial")]
    usable = width - 2 * margin
    card = Table([[[Paragraph(k, styles["label"]), Paragraph(clean(v), styles["value"])] for k, v in facts]],
                 colWidths=[usable * f for f in (.31, .12, .22, .35)],
                 style=[("BACKGROUND", (0, 0), (-1, -1), soft), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 14)],
                 cornerRadii=(14, 14, 14, 14))
    story = [NextPageTemplate("next"), card, Spacer(1, 8)]
    if clean(data.get("title")):
        story.append(Paragraph(clean(data["title"]), styles["h"]))
    for block in data["blocks"]:
        text = clean(block["x"])
        if not text:
            continue
        if block["t"] == "li":
            story.append(Paragraph(text, item(block.get("l", 0)), bulletText="•"))
        else:
            story.append(Paragraph(text, styles[block["t"]]))
    out = io.BytesIO()
    doc = BaseDocTemplate(out, pagesize=A4, title=f"Resumo da reunião · {lead_name}", author="Best Franquias")
    doc.addPageTemplates([
        PageTemplate("cover", [Frame(margin, 56, usable, height - band - 80, 0, 0, 0, 0)], onPage=cover),
        PageTemplate("next", [Frame(margin, 56, usable, height - 56 - 48, 0, 0, 0, 0)], onPage=footer)])
    doc.build(story)
    return out.getvalue()

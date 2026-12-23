"""Duração da reunião gravada (2.0.0-alfa.101): descobre pelo link quantos minutos ela teve.

- Google Drive (onde o Google Meet guarda a gravação): lê só o cabeçalho do MP4, em pedaços pequenos, sem baixar o vídeo.
  O arquivo precisa estar compartilhado com qualquer pessoa que tenha o link.
- Loom e Vimeo: a duração vem do oEmbed deles. YouTube: da própria página do vídeo.
- Qualquer outro link não é acessado pelo servidor: quem tenta ler é o navegador de quem colou (v2.js).

Só os sites da lista são acessados, também nos redirecionamentos: o link vem de um formulário."""

from __future__ import annotations

import json
import re
import struct
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit

TIMEOUT = 6  # por pedido
BUDGET = 15  # no total
MAX_SECONDS = 86400
MAX_PAGE = 3 * 1024 * 1024
CHUNK = 4096
MAX_BOXES = 40

DRIVE = ("drive.google.com", "docs.google.com", "drive.usercontent.google.com")
YOUTUBE = ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be")
LOOM = ("loom.com", "www.loom.com")
VIMEO = ("vimeo.com", "www.vimeo.com", "player.vimeo.com")

UNREADABLE = "Não deu para ler a duração por esse link."
DRIVE_TIP = UNREADABLE + " No Google Drive, compartilhe a gravação com qualquer pessoa que tenha o link."


def _host(url: str) -> str:
    try:
        parts = urlsplit(url or "")
        if parts.scheme != "https" or parts.port not in (None, 443) or parts.username:
            return ""
        return (parts.hostname or "").lower()
    except ValueError:
        return ""


def _allowed(url: str) -> bool:
    host = _host(url)
    return host in DRIVE + YOUTUBE + LOOM + VIMEO or host.endswith(".googleusercontent.com")


def knows(url: str) -> bool:
    """O servidor sabe ler esse link? Se não, quem tenta é o navegador."""
    return _host(url) in DRIVE + YOUTUBE + LOOM + VIMEO


def is_drive(url: str) -> bool:
    return _host(url) in DRIVE


class _Known(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):  # ex.: a página de login do Google, quando o arquivo não está compartilhado
            raise urllib.error.URLError("fora da lista")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str, start: int | None = None, size: int = MAX_PAGE) -> tuple[int, bytes]:
    """(status, corpo). Com start, pede só aquele pedaço do arquivo."""
    if not _allowed(url):
        raise urllib.error.URLError("fora da lista")
    headers = {"User-Agent": "Mozilla/5.0 (compatible; BestPipe)", "Accept-Language": "pt-BR,pt;q=0.9"}
    if start is not None:
        headers["Range"] = f"bytes={start}-{start + size - 1}"
    with urllib.request.build_opener(_Known).open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
        return r.status, r.read(size)


# ------------------------------------------------------------------ cabeçalho do MP4

def _mvhd(data: bytes) -> int | None:
    """Duração no conteúdo da caixa mvhd (versão 0 ou 1)."""
    if len(data) >= 32 and data[0] == 1:
        scale, length = struct.unpack(">IQ", data[20:32])
    elif len(data) >= 20 and data[0] == 0:
        scale, length = struct.unpack(">II", data[12:20])
    else:
        return None
    return round(length / scale) if scale and length else None


def mp4_seconds(read) -> int | None:
    """Anda pelas caixas do MP4 (moov → mvhd) pulando o vídeo. `read(início, tamanho)` devolve um pedaço do arquivo."""
    at, chunk_at, chunk = 0, 0, b""
    for _ in range(MAX_BOXES):
        if not chunk_at <= at <= chunk_at + len(chunk) - 64:
            chunk_at, chunk = at, read(at, CHUNK)
        data = chunk[at - chunk_at:]
        if len(data) < 8:
            return None
        size, kind, head = struct.unpack(">I", data[:4])[0], data[4:8], 8
        if at == 0 and kind != b"ftyp":
            return None  # não é um MP4 (ex.: a página de aviso do Drive)
        if size == 1 and len(data) >= 16:
            size, head = struct.unpack(">Q", data[8:16])[0], 16
        if kind == b"mvhd":
            return _mvhd(data[head:head + 32])
        if kind == b"moov":
            at += head  # entra: o mvhd fica dentro
            continue
        if size < head:
            return None
        at += size
    return None


# ------------------------------------------------------------------ cada site

def _drive(url: str, deadline: float) -> int | None:
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    found = re.search(r"/d/([\w-]{10,})", parts.path)
    file_id = found.group(1) if found else (query.get("id") or [""])[0]
    if not re.fullmatch(r"[\w-]{10,}", file_id):
        return None
    params = {"id": file_id, "export": "download", "confirm": "t"}
    if query.get("resourcekey"):
        params["resourcekey"] = query["resourcekey"][0]
    source = "https://drive.usercontent.google.com/download?" + urlencode(params)

    def read(start: int, size: int) -> bytes:
        if time.monotonic() > deadline:
            raise TimeoutError
        status, body = _get(source, start, size)
        return body if status == 206 or start == 0 else b""  # sem pedaços, só o começo serve

    return mp4_seconds(read)


def _oembed(endpoint: str, url: str) -> int | None:
    data = json.loads(_get(f"{endpoint}?url={quote(url, safe='')}")[1])
    return round(float(data.get("duration") or 0)) if isinstance(data, dict) else None


def _youtube(url: str) -> int | None:
    found = re.search(rb'"lengthSeconds":\s*"(\d{1,6})"', _get(url)[1])
    return int(found.group(1)) if found else None


def seconds(url: str) -> int | None:
    """Duração em segundos, ou None quando o site não é conhecido ou não respondeu com ela."""
    host = _host(url)
    try:
        if host in DRIVE:
            value = _drive(url, time.monotonic() + BUDGET)
        elif host in LOOM:
            value = _oembed("https://www.loom.com/v1/oembed", url)
        elif host in VIMEO:
            value = _oembed("https://vimeo.com/api/oembed.json", url)
        elif host in YOUTUBE:
            value = _youtube(url)
        else:
            return None
    except (OSError, ValueError, TypeError, struct.error):  # URLError e TimeoutError são OSError
        return None
    return value if value and 0 < value <= MAX_SECONDS else None

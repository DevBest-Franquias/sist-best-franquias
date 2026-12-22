"""Foto de perfil de cada pessoa (2.0.0-alfa.28).

A pessoa escolhe a imagem em Minha conta, ajusta o recorte redondo no navegador (arrastar e zoom) e o navegador manda
só o quadrado recortado, já pequeno (SIZE × SIZE). Aqui a imagem é conferida (tipo pelo conteúdo, tamanho) e guardada
em v2_user_photo. O endereço da foto leva a data da última troca, para o navegador guardar a imagem sem mostrar uma
antiga depois da troca.
"""

import base64
import binascii
import re

from flask import g, url_for
from markupsafe import Markup, escape

from ..models import db, utcnow
from .models import V2UserPhoto

SIZE = 320  # lado do quadrado que o navegador manda (px)
MAX_BYTES = 400 * 1024
DATA_URL = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)$")
MAGIC = {"jpeg": (b"\xff\xd8\xff",), "png": (b"\x89PNG\r\n\x1a\n",), "webp": (b"RIFF",)}


class Refused(ValueError):
    """Imagem recusada (a mensagem vai para a pessoa)."""


def decode(data_url: str) -> tuple[str, bytes]:
    """(mime, bytes) da imagem recortada que o navegador mandou como data URL."""
    match = DATA_URL.match((data_url or "").strip())
    if not match:
        raise Refused("Escolha uma imagem JPG, PNG ou WebP.")
    kind, payload = match.groups()
    try:
        content = base64.b64decode(re.sub(r"\s+", "", payload), validate=True)
    except (binascii.Error, ValueError):
        raise Refused("Não deu para ler a imagem. Tente de novo.") from None
    if not content:
        raise Refused("A imagem veio vazia. Tente de novo.")
    if len(content) > MAX_BYTES:
        raise Refused("A foto ficou grande demais. Tente outra imagem.")
    if not content.startswith(MAGIC[kind]) or (kind == "webp" and content[8:12] != b"WEBP"):
        raise Refused("O arquivo não é uma imagem válida.")
    return f"image/{kind}", content


def save(user_id: int, data_url: str) -> None:
    mime, content = decode(data_url)
    photo = db.session.get(V2UserPhoto, user_id)
    if photo is None:
        photo = V2UserPhoto(user_id=user_id)
        db.session.add(photo)
    photo.mime, photo.content, photo.size, photo.updated_at = mime, content, len(content), utcnow()
    db.session.commit()
    g.pop("v2_photo_versions", None)


def remove(user_id: int) -> bool:
    photo = db.session.get(V2UserPhoto, user_id)
    if photo is None:
        return False
    db.session.delete(photo)
    db.session.commit()
    g.pop("v2_photo_versions", None)
    return True


def load(user_id: int) -> V2UserPhoto | None:
    return db.session.get(V2UserPhoto, user_id)


def _versions() -> dict[int, int]:
    """Data da última troca de foto de cada pessoa (uma consulta por página)."""
    if "v2_photo_versions" not in g:
        try:
            rows = db.session.query(V2UserPhoto.user_id, V2UserPhoto.updated_at).all()
        except Exception:  # tabela ainda não criada (antes da migração): ninguém tem foto
            db.session.rollback()
            rows = []
        g.v2_photo_versions = {uid: int(at.timestamp()) for uid, at in rows}
    return g.v2_photo_versions


def url(user) -> str | None:
    """Endereço da foto da pessoa, ou None quando ela ainda não subiu uma."""
    version = _versions().get(getattr(user, "id", None))
    return url_for("v2.user_photo", user_id=user.id, v=version) if version else None


def avatar(user, cls: str = "v2-avatar") -> Markup:
    """Bolinha da pessoa (2.0.0-alfa.33): a foto, quando ela subiu uma; sem foto, a inicial do nome. Serve as telas da
    nova versão (v2-avatar) e as do sistema atual (avatar)."""
    photo = url(user) if user is not None else None
    if photo:
        return Markup('<span class="{} has-photo" aria-hidden="true"><img src="{}" alt=""></span>').format(cls, photo)
    initial = ((getattr(user, "display_name", "") or "?")[:1]).upper()
    return Markup('<span class="{}" aria-hidden="true">{}</span>').format(cls, escape(initial))


def person_option(user, selected=False) -> Markup:
    """Opção de uma lista de pessoas (2.0.0-alfa.90), com a foto para a lista do BestPipe (v2.js, peopleField)."""
    return Markup('<option value="{}"{}{}>{}</option>').format(
        user.id, Markup(' data-photo="{}"').format(url(user)) if url(user) else "",
        Markup(" selected") if selected else "", user.display_name)

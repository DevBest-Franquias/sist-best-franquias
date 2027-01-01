"""Notificações de cada pessoa (2.0.0-alfa.167), no sino do menu e num aviso na tela.

2.0.0-alfa.271: as que existiam (reunião confirmada, apto para CFE e os alertas da prospecção) saíram do sino. As novas são
criadas no código, a pedido: uma entrada em KINDS, com a explicação que aparece em Configurações → Notificações, e a chamada
de send() onde ela acontece. A lista já vem com a tela: abrir o sino não consulta nem calcula nada."""

from __future__ import annotations

from datetime import timedelta
from typing import NamedTuple

from flask import jsonify, render_template, request
from flask_login import current_user

from ..goals import now_br
from ..models import db
from . import atividades, bp
from .models import V2Notice

DAYS, SHOWN = 30, 20
PREFIX = "aviso:"


class Kind(NamedTuple):
    title: str
    when: str  # quando acontece
    who: str  # quem recebe
    example: str  # como o texto chega


# Tudo o que avisa no sino. send() recusa o que não está aqui, e o sino só mostra o que está: tirar daqui já tira do sino
KINDS: dict[str, Kind] = {}


def send(kind: str, user_ids, title: str, link: str = "") -> None:
    """Uma notificação para cada pessoa (repetida ou vazia não conta). Quem chama é que grava."""
    if kind not in KINDS:
        raise ValueError(f"Notificação fora da lista (avisos.KINDS): {kind}")
    now = now_br()
    for user_id in dict.fromkeys(u for u in user_ids if u):
        db.session.add(V2Notice(user_id=user_id, kind=kind, title=title[:255], link=link[:255], created_at=now))


def bell() -> dict:
    """O sino, em toda tela: as últimas da pessoa (novas e lidas dos últimos 30 dias) e quantas são novas."""
    if not KINDS:
        return {"count": 0, "items": []}
    rows = V2Notice.query.filter(V2Notice.user_id == current_user.id, V2Notice.kind.in_(KINDS),
                                 V2Notice.created_at >= now_br() - timedelta(days=DAYS)
                                 ).order_by(V2Notice.id.desc()).limit(SHOWN).all()
    items = [{"id": n.id, "key": f"{PREFIX}{n.id}", "level": "ok", "title": n.title, "link": n.link,
              "detail": atividades.when_label(n.created_at), "read": n.seen_at is not None} for n in rows]
    return {"count": sum(not n["read"] for n in items), "items": items}


@bp.route("/notificacoes/novas.json")
def notices_new():
    """Consulta leve, de tempos em tempos, com a tela aberta. Antes, os prazos que venceram (podem gerar aviso)."""
    atividades.safe_expire()
    return jsonify(bell())


@bp.route("/notificacoes/vistas", methods=["POST"])
def notices_seen():
    keys = [k for k in (request.get_json(silent=True) or {}).get("keys", []) if isinstance(k, str)][:200]
    ids = [int(k[len(PREFIX):]) for k in keys if k.startswith(PREFIX) and k[len(PREFIX):].isdigit()]
    if ids:
        V2Notice.query.filter(V2Notice.user_id == current_user.id, V2Notice.seen_at.is_(None), V2Notice.id.in_(ids)
                              ).update({"seen_at": now_br()}, synchronize_session=False)
        db.session.commit()
    return jsonify(ok=True)


@bp.route("/configuracoes/avisos")
def notices_config():
    """Notificações que existem e a explicação de cada uma, só para consulta e só para administradores."""
    return render_template("v2/avisos_sino.html", kinds=KINDS.values())

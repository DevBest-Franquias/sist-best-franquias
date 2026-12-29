"""Notificações de cada pessoa (2.0.0-alfa.167), no sino do menu e num aviso na tela. A primeira é a de reunião confirmada
pelo potencial franqueado, para o SDR e o closer. Quem tem a seção Alertas vê também os alertas da prospecção no sino."""

from __future__ import annotations

from datetime import timedelta

from flask import jsonify, render_template, request, url_for
from flask_login import current_user

from .. import alerts
from ..goals import now_br
from ..models import db
from . import atividades, bp, secoes
from .models import V2Notice

DAYS, SHOWN = 30, 20
PREFIX = "aviso:"
# Tudo o que o sistema manda para o sino de uma pessoa. Aviso novo entra aqui: send() recusa o que não está na lista, que é
# a da tela Configurações → Avisos do sino (2.0.0-alfa.200). (título, quando, quem recebe, exemplo do texto)
KINDS = {
    "reuniao_confirmada": ("Reunião confirmada", "O potencial franqueado confirma a presença pelo link.",
                           "SDR e closer do lead", "Reunião confirmada com Maria Souza - 08/01/2027, sexta às 10:00"),
    "apto_cfe": ("Franqueado apto para CFE", "Completam 10 dias desde que o potencial franqueado confirmou o recebimento da COF. "
                 "O card vai sozinho para Apto para CFE.", "Closer do lead",
                 "Maria Souza já está apto para CFE: o prazo de 10 dias da COF terminou"),
}


def send(kind: str, user_ids, title: str, link: str = "") -> None:
    """Uma notificação para cada pessoa (repetida ou vazia não conta). Quem chama é que grava."""
    if kind not in KINDS:
        raise ValueError(f"Aviso fora da lista de avisos do sino: {kind}")
    now = now_br()
    for user_id in dict.fromkeys(u for u in user_ids if u):
        db.session.add(V2Notice(user_id=user_id, title=title[:255], link=link[:255], created_at=now))


def _unseen(user_id: int):
    return V2Notice.query.filter(V2Notice.user_id == user_id, V2Notice.seen_at.is_(None))


def bell() -> dict:
    """O que o menu precisa em toda tela: quantas novas e as últimas novas, para o aviso na tela."""
    items = _unseen(current_user.id).order_by(V2Notice.id.desc()).limit(SHOWN).all()
    extra = alerts.unseen_count(current_user.id) if secoes.can("alertas") else 0
    return {"count": len(items) + extra, "items": [_short(n) for n in items[:3]]}


def _short(notice: V2Notice) -> dict:
    return {"id": notice.id, "title": notice.title, "link": notice.link}


@bp.route("/notificacoes.json")
def notices_json():
    """Lista do sino: as da pessoa (novas e lidas dos últimos 30 dias) e os alertas ainda não vistos."""
    rows = V2Notice.query.filter(V2Notice.user_id == current_user.id, V2Notice.created_at >= now_br() - timedelta(days=DAYS)
                                 ).order_by(V2Notice.id.desc()).limit(SHOWN).all()
    items = [{"key": f"{PREFIX}{n.id}", "level": "ok", "title": n.title, "detail": atividades.when_label(n.created_at),
              "link": n.link, "read": n.seen_at is not None} for n in rows]
    if secoes.can("alertas"):
        alerts.refresh()
        items += [{"key": a.key, "level": a.level, "title": a.title, "detail": a.detail, "link": a.link}
                  for a in alerts.unseen(current_user.id)]
    return jsonify(alerts=items)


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
        _unseen(current_user.id).filter(V2Notice.id.in_(ids)).update({"seen_at": now_br()}, synchronize_session=False)
    alerts.mark_seen(current_user.id, [k for k in keys if not k.startswith(PREFIX)])  # grava as duas coisas
    return jsonify(ok=True)


def team_alerts() -> list[dict]:
    """Os alertas da prospecção (app/alerts.py), com os limites de hoje: vão para o sino de quem tem Alertas."""
    n = alerts.settings()
    return [
        {"title": "SDR abaixo do ritmo de hoje", "when": f"Menos de {n['atividade_pct']}% das ligações esperadas até agora, a "
                                                         f"partir das {n['atividade_hora']}h."},
        {"title": "Saldo de reposição negativo", "when": "Há 2 semanas seguidas saem mais negócios do que entram no funil."},
        {"title": "Cobertura baixa", "when": "A cobertura do funil fica abaixo do mínimo definido na tela Pipeline."},
        {"title": "Negócios parados", "when": "Negócios sem mudar de etapa além do limite de dias da tela Pipeline."},
        {"title": "Leads A sem toque", "when": f"Lead A sem contato há mais de {n['tier_a_dias']} dias."},
        {"title": "Leads descartados cedo", "when": f"Descartados como sem perfil com menos de {n['descarte_min']} tentativas, nos "
                                                    "últimos 30 dias."},
        {"title": "Dependência de um canal", "when": f"Um canal com mais de {n['canal_pct']}% dos toques, nos últimos 30 dias."},
        {"title": "Poucos leads novos nas bases", "when": f"Leads novos para menos de {n['combustivel_dias']} dias úteis."},
        {"title": "Leads sem SDR responsável", "when": "Negócios abertos no pré-vendas cujo dono não é SDR."},
    ]


@bp.route("/configuracoes/avisos")
def notices_config():
    """Tudo o que avisa no sino, só para administradores (2.0.0-alfa.200)."""
    return render_template("v2/avisos_sino.html", kinds=KINDS.values(), team_alerts=team_alerts(),
                           limits_url=url_for("v2_alerts.index", limites=1) + "#limites")

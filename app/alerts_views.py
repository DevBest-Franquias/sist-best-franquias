"""Alertas: dropdown do sino (novos, somem depois de vistos) e tela com todos e os limites."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import alerts
from .models import StoredAlert, db

bp = Blueprint("alerts", __name__, url_prefix="/alertas")


@bp.before_request
@login_required
def require_login():
    """Todos veem; só o admin muda os limites."""


@bp.route("")
def index():
    alerts.refresh()
    items = StoredAlert.query.order_by(StoredAlert.level.desc(), StoredAlert.title).all()
    alerts.mark_seen(current_user.id, [a.key for a in items])
    return render_template("alerts.html", items=items, limits=alerts.settings(), labels=alerts.LABELS)


@bp.route("/novos.json")
def new_alerts():
    """Para o dropdown do sino: recalcula se estiver velho (fora da renderização das páginas)."""
    alerts.refresh()
    items = alerts.unseen(current_user.id)
    return jsonify(alerts=[{"key": a.key, "level": a.level, "title": a.title, "detail": a.detail, "link": a.link}
                           for a in items])


@bp.route("/vistos", methods=["POST"])
def seen():
    keys = [k for k in (request.get_json(silent=True) or {}).get("keys", []) if isinstance(k, str)][:200]
    alerts.mark_seen(current_user.id, keys)
    return jsonify(ok=True)


@bp.route("/limites", methods=["POST"])
def save():
    if not current_user.is_admin:
        abort(403)
    try:
        alerts.save_settings({key: request.form.get(key, "") for key in alerts.DEFAULTS})
    except (ValueError, KeyError):
        flash("Os limites precisam ser números inteiros entre 0 e 1000.", "error")
        return redirect(url_for("alerts.index") + "#limites")
    db.session.commit()
    flash("Limites dos alertas salvos.", "success")
    return redirect(url_for("alerts.index"))

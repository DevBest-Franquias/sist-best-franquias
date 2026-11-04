"""Tela Alertas."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import alerts
from .models import db

bp = Blueprint("alerts", __name__, url_prefix="/alertas")


@bp.before_request
@login_required
def require_login():
    """Todos veem; só o admin muda os limites."""


@bp.route("")
def index():
    items = alerts.compute()
    alerts._cache.update(at=None)  # o sino acompanha o que acabou de ser calculado
    return render_template("alerts.html", items=items, limits=alerts.settings(), labels=alerts.LABELS)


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

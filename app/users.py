"""Tela de usuários (somente administradores)."""

import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from .models import MIN_PASSWORD_LENGTH, User, db
from .permissions import admin_required

bp = Blueprint("users", __name__, url_prefix="/usuarios")

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,80}$")


@bp.before_request
@login_required
@admin_required
def require_admin():
    """Todas as rotas exigem login de administrador."""


def _active_admins() -> int:
    return User.query.filter_by(is_admin=True, active=True).count()


def _target(user_id: int) -> User:
    user = db.session.get(User, user_id) or abort(404)
    if user.id == current_user.id:
        # Evita que o admin se tranque fora do sistema
        flash("Você não pode alterar o próprio perfil ou status por aqui. Peça a outro administrador.", "error")
        return None
    return user


@bp.route("", methods=["GET", "POST"])
def index():
    form = {"username": "", "is_admin": False}
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        is_admin = request.form.get("is_admin") == "1"
        form = {"username": username, "is_admin": is_admin}
        if not USERNAME_RE.match(username):
            flash("Usuário deve ter de 3 a 80 caracteres: letras minúsculas, números, ponto, hífen ou _.", "error")
        elif User.query.filter(func.lower(User.username) == username).first():
            flash(f"Já existe o usuário '{username}'.", "error")
        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        else:
            user = User(username=username, is_admin=is_admin)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash(f"{user.role_label} '{username}' criado. Passe a senha para a pessoa por um canal seguro.", "success")
            return redirect(url_for("users.index"))
    users = User.query.order_by(User.active.desc(), User.username).all()
    return render_template("users.html", users=users, form=form, min_password=MIN_PASSWORD_LENGTH)


@bp.route("/<int:user_id>/perfil", methods=["POST"])
def set_role(user_id):
    user = _target(user_id)
    if user:
        make_admin = request.form.get("is_admin") == "1"
        if not make_admin and user.is_admin and user.active and _active_admins() <= 1:
            flash("O sistema precisa de pelo menos um administrador ativo.", "error")
        else:
            user.is_admin = make_admin
            db.session.commit()
            flash(f"'{user.username}' agora é {user.role_label.lower()}.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/status", methods=["POST"])
def set_status(user_id):
    user = _target(user_id)
    if user:
        activate = request.form.get("active") == "1"
        if not activate and user.is_admin and user.active and _active_admins() <= 1:
            flash("O sistema precisa de pelo menos um administrador ativo.", "error")
        else:
            user.active = activate
            db.session.commit()
            if activate:
                flash(f"'{user.username}' foi reativado.", "success")
            else:
                flash(f"'{user.username}' foi desativado e não consegue mais entrar. O histórico dele foi mantido.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/senha", methods=["POST"])
def reset_password(user_id):
    user = db.session.get(User, user_id) or abort(404)
    password = request.form.get("password", "")
    if len(password) < MIN_PASSWORD_LENGTH:
        flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
    elif user.id == current_user.id:
        flash("Para trocar a sua própria senha, use 'Minha conta'.", "error")
    else:
        user.set_password(password)
        db.session.commit()
        flash(f"Senha de '{user.username}' redefinida. As sessões abertas dele foram encerradas.", "success")
    return redirect(url_for("users.index"))

"""Tela de usuários (somente administradores)."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user
from sqlalchemy import func

from .models import MIN_PASSWORD_LENGTH, User, db
from .normalize import normalize_username
from .permissions import admin_required

bp = Blueprint("users", __name__, url_prefix="/usuarios")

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
        typed = request.form.get("username", "")
        username = normalize_username(typed)
        password = request.form.get("password", "")
        is_admin = request.form.get("is_admin") == "1"
        form = {"username": typed.strip(), "is_admin": is_admin}
        if len(username) < 3:
            flash("O usuário precisa ter pelo menos 3 letras ou números.", "error")
        elif User.query.filter(func.lower(User.username) == username).first():
            flash(f"Já existe o usuário '{username}'.", "error")
        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        else:
            user = User(username=username, is_admin=is_admin, must_change_password=True)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash(f"{user.role_label} criado. Login: '{username}'. Passe a senha temporária por um canal seguro; "
                  "no primeiro acesso a pessoa vai criar a própria senha.", "success")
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
    """Admin redefine a senha de qualquer usuário, inclusive a própria.

    Para outra pessoa a senha é temporária (ela cria a dela no próximo acesso);
    para o próprio admin vale como senha definitiva.
    """
    user = db.session.get(User, user_id) or abort(404)
    password = request.form.get("password", "")
    confirm = request.form.get("confirm_password", "")
    is_me = user.id == current_user.id
    if len(password) < MIN_PASSWORD_LENGTH:
        flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
    elif password != confirm:
        flash("A confirmação não é igual à senha. Nada foi alterado.", "error")
    else:
        user.set_password(password)
        user.must_change_password = not is_me
        db.session.commit()
        if is_me:
            login_user(user)  # mantém esta sessão; as outras são encerradas
            flash("Sua senha foi alterada. Outras sessões abertas com a senha antiga foram encerradas.", "success")
        else:
            flash(f"Senha temporária de '{user.username}' definida. As sessões abertas foram encerradas e, "
                  "no próximo acesso, a pessoa vai criar uma senha nova.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/login", methods=["POST"])
def rename(user_id):
    """Admin altera o login de qualquer usuário, inclusive o próprio."""
    user = db.session.get(User, user_id) or abort(404)
    username = normalize_username(request.form.get("username", ""))
    if len(username) < 3:
        flash("O usuário precisa ter pelo menos 3 letras ou números.", "error")
    elif username == user.username:
        flash("O login continua o mesmo.", "success")
    elif User.query.filter(func.lower(User.username) == username, User.id != user.id).first():
        flash(f"Já existe o usuário '{username}'.", "error")
    else:
        old = user.username
        user.username = username
        db.session.commit()
        who = "Seu login" if user.id == current_user.id else f"O login de '{old}'"
        flash(f"{who} agora é '{username}'. A senha continua a mesma.", "success")
    return redirect(url_for("users.index"))

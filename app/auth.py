from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from sqlalchemy import func

from .models import MIN_PASSWORD_LENGTH, User, db, find_user_by_email, utcnow
from .normalize import normalize_username

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        login_text = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = find_user_by_email(login_text) if "@" in login_text else None
        if user is None and "@" not in login_text:
            # Transição: enquanto houver usuários sem e-mail, o login antigo (nome) também vale
            candidates = {login_text.lower(), normalize_username(login_text)}
            user = User.query.filter(func.lower(User.username).in_(candidates)).first()
        if user and user.check_password(password):
            if not user.active:
                flash("Este usuário está desativado. Fale com um administrador.", "error")
                return render_template("login.html"), 403
            login_user(user, remember=bool(request.form.get("remember")))
            user.last_login_at = utcnow()
            db.session.commit()
            if user.must_change_password:
                return redirect(url_for("auth.first_password"))
            next_url = request.args.get("next", "")
            # Só redireciona para caminhos internos
            if not next_url.startswith("/") or next_url.startswith("//") or urlsplit(next_url).netloc:
                next_url = url_for("main.dashboard")
            return redirect(next_url)
        flash("E-mail ou senha inválidos.", "error")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/conta", methods=["GET", "POST"])
@login_required
def account():
    """Qualquer usuário pode trocar a própria senha."""
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not current_user.check_password(current):
            flash("A senha atual não confere.", "error")
        elif len(new) < MIN_PASSWORD_LENGTH:
            flash(f"A nova senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        elif new != confirm:
            flash("A confirmação não é igual à nova senha.", "error")
        else:
            current_user.set_password(new)
            db.session.commit()
            # A troca de senha encerra as outras sessões; esta continua logada
            login_user(current_user._get_current_object())
            flash("Senha alterada. Outras sessões abertas com a senha antiga foram encerradas.", "success")
            return redirect(url_for("auth.account"))
    return render_template("account.html")


@bp.route("/primeiro-acesso", methods=["GET", "POST"])
@login_required
def first_password():
    """Troca obrigatória da senha temporária definida por um administrador."""
    if not current_user.must_change_password:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if len(new) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        elif new != confirm:
            flash("A confirmação não é igual à senha.", "error")
        elif current_user.check_password(new):
            flash("Escolha uma senha diferente da temporária.", "error")
        else:
            current_user.set_password(new)
            current_user.must_change_password = False
            db.session.commit()
            login_user(current_user._get_current_object())
            flash("Senha criada. Boas-vindas!", "success")
            return redirect(url_for("main.dashboard"))
    return render_template("first_password.html", min_password=MIN_PASSWORD_LENGTH)

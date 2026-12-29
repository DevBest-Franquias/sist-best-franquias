from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .models import MIN_PASSWORD_LENGTH, User, db, find_user_by_email, utcnow
from .normalize import normalize_email, normalize_username

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("v2.home"))
    if request.method == "POST":
        login_text = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = find_user_by_email(login_text) if "@" in login_text else None
        if user is None and "@" not in login_text:
            # O login é por e-mail. Só quem ainda não tem e-mail cadastrado entra pelo
            # nome antigo, para ninguém ficar trancado até o admin cadastrar o e-mail.
            candidates = {login_text.lower(), normalize_username(login_text)}
            user = User.query.filter(func.lower(User.username).in_(candidates), User.email.is_(None)).first()
        if user and user.check_password(password):
            if not user.active:
                flash("Este usuário está desativado. Fale com um administrador.", "error")
                return render_template("login.html"), 403
            login_user(user, remember=bool(request.form.get("remember")))
            user.last_login_at = utcnow()
            db.session.commit()
            if user.needs_setup:
                return redirect(url_for("auth.first_password"))
            next_url = request.args.get("next", "")
            # Só redireciona para caminhos internos
            if not next_url.startswith("/") or next_url.startswith("//") or urlsplit(next_url).netloc:
                # Nova versão (V0): começa pela primeira seção que o perfil da pessoa abre (SDR: as metas dele)
                next_url = url_for("v2.home")
            return redirect(next_url)
        flash("E-mail ou senha inválidos.", "error")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


def _clean_name(value) -> str:
    return " ".join((value or "").split())[:120]


@bp.route("/conta", methods=["GET", "POST"])
@login_required
def account():
    """Qualquer usuário troca o próprio nome de exibição e a própria senha."""
    if request.method == "POST" and request.form.get("action") == "name":
        name = _clean_name(request.form.get("name"))
        if len(name) < 2:
            flash("Informe como você quer ser chamado (pelo menos 2 letras).", "error")
        else:
            current_user.name = name
            db.session.commit()
            flash("Nome atualizado.", "success")
        return redirect(url_for("auth.account"))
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
    """Primeiro acesso: troca da senha temporária, nome de exibição e foto (obrigatória desde a 2.0.0-alfa.216)."""
    from .v2 import fotos

    if not current_user.needs_setup:
        return redirect(url_for("main.dashboard"))
    needs_password = current_user.must_change_password
    needs_photo, photo = fotos.url(current_user) is None, ""
    name = current_user.name or ""
    if request.method == "POST":
        photo, photo_error = request.form.get("foto", "").strip() if needs_photo else "", ""
        try:
            if photo:
                fotos.decode(photo)
        except fotos.Refused as refused:
            photo, photo_error = "", str(refused)
        name = _clean_name(request.form.get("name"))
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if len(name) < 2:
            flash("Informe como você quer ser chamado (pelo menos 2 letras).", "error")
        elif needs_password and len(new) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        elif needs_password and new != confirm:
            flash("A confirmação não é igual à senha.", "error")
        elif needs_password and current_user.check_password(new):
            flash("Escolha uma senha diferente da temporária.", "error")
        elif needs_photo and not photo:
            flash(photo_error or "Escolha a sua foto para continuar.", "error")
        else:
            current_user.name = name
            if needs_password:
                current_user.set_password(new)
                current_user.must_change_password = False
            db.session.commit()
            if needs_photo:
                fotos.save(current_user.id, photo)
            if needs_password:
                login_user(current_user._get_current_object())
            flash(f"Tudo pronto, {name.split(' ')[0]}. Boas-vindas!", "success")
            return redirect(url_for("v2.home"))
    return render_template("first_password.html", min_password=MIN_PASSWORD_LENGTH,
                           needs_password=needs_password, name=name, needs_photo=needs_photo, photo=photo)


@bp.route("/configuracao-inicial", methods=["GET", "POST"])
def setup():
    """Sistema sem nenhum usuário: a primeira pessoa se cadastra como administradora.

    Só funciona com o banco vazio; depois disso, usuários são criados pela tela Usuários.
    """
    if User.query.first():
        return redirect(url_for("auth.login"))
    form = {"name": "", "email": ""}
    if request.method == "POST":
        form = {"name": _clean_name(request.form.get("name")), "email": request.form.get("email", "").strip()}
        email = normalize_email(form["email"])
        password = request.form.get("password", "")
        if len(form["name"]) < 2:
            flash("Informe como você quer ser chamado.", "error")
        elif not email:
            flash("Informe um e-mail válido.", "error")
        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        elif password != request.form.get("confirm_password", ""):
            flash("A confirmação não é igual à senha.", "error")
        else:
            user = User(username=email[:80], email=email, name=form["name"], is_admin=True, last_login_at=utcnow())
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:  # outra pessoa configurou ao mesmo tempo
                db.session.rollback()
                return redirect(url_for("auth.login"))
            login_user(user)
            flash(f"Sistema configurado. Boas-vindas, {form['name'].split(' ')[0]}!", "success")
            return redirect(url_for("v2.home"))
    return render_template("setup.html", form=form, min_password=MIN_PASSWORD_LENGTH)

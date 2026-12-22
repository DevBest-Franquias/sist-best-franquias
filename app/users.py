"""Tela de usuários (somente administradores)."""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user
from sqlalchemy import func

from .models import (
    MIN_PASSWORD_LENGTH,
    PD_ROLES,
    ActivityUpload,
    Base,
    BaseFile,
    PipedriveUser,
    User,
    db,
    find_user_by_email,
    master_emails,
    record_role_change,
    role_history_label,
)
from .normalize import normalize_email
from .permissions import admin_required

bp = Blueprint("users", __name__, url_prefix="/usuarios")

@bp.before_request
@login_required
@admin_required
def require_admin():
    """Todas as rotas exigem login de administrador."""


def _users_with_history() -> set[int]:
    """Usuários que criaram bases ou enviaram planilhas: não podem ser excluídos, só desativados."""
    ids = set()
    for column in (Base.created_by_id, BaseFile.uploaded_by_id, ActivityUpload.uploaded_by_id):
        ids.update(i for (i,) in db.session.query(column).filter(column.isnot(None)).distinct())
    return ids


def _active_admins() -> int:
    return User.query.filter_by(is_admin=True, active=True).count()


def _v2_cargo(user: User, cargo: str) -> None:
    """Cargo escolhido ao criar a pessoa pela nova versão (SDR, closer, implantador...)."""
    from .v2 import secoes

    if g.get("v2_shell") and cargo in secoes.FUNCTIONS:
        secoes.save_access(user, cargo, [], current_user.id)


def _target(user_id: int) -> User:
    user = db.session.get(User, user_id) or abort(404)
    if user.id == current_user.id:
        # Evita que o admin se tranque fora do sistema
        flash("Você não pode alterar o próprio perfil ou status por aqui. Peça a outro administrador.", "error")
        return None
    return user


@bp.route("", methods=["GET", "POST"])
def index():
    form = {"email": "", "is_admin": False}
    if request.method == "POST":
        typed = request.form.get("email", "").strip()
        email = normalize_email(typed)
        password = request.form.get("password", "")
        is_admin = request.form.get("is_admin") == "1"
        form = {"email": typed, "is_admin": is_admin}
        if not email:
            flash("Informe um e-mail válido.", "error")
        elif find_user_by_email(email) or User.query.filter(func.lower(User.username) == email[:80]).first():
            flash(f"Já existe um usuário com o e-mail '{email}'.", "error")
        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        else:
            # O login é o e-mail; o campo antigo de nome recebe o mesmo valor
            user = User(username=email[:80], email=email, is_admin=is_admin, must_change_password=True)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            _v2_cargo(user, request.form.get("cargo", ""))
            flash(f"{user.role_label} '{email}' criado. Passe a senha temporária por um canal seguro; "
                  "no primeiro acesso a pessoa vai criar a própria senha.", "success")
            return redirect(url_for("users.index"))
    users = User.query.order_by(User.active.desc(), func.lower(func.coalesce(User.email, User.username))).all()
    missing_email = [u for u in users if u.active and not u.email]
    if g.get("v2_shell"):
        # Nova versão: lista enxuta com cargo e crachás; as ações de cada pessoa ficam num modal (v2/__init__.py)
        from .v2 import acessos, secoes

        return render_template("v2/usuarios.html", users=users, form=form, min_password=MIN_PASSWORD_LENGTH,
                               missing_email=missing_email, profiles=secoes.PROFILES, functions=secoes.FUNCTIONS,
                               function_of=secoes.function_of, custom_of=secoes.is_custom,
                               functions_of=secoes.functions_of, sessions_of=acessos.summary)
    from .fila_views import pd_user_of
    from .goals import today_br

    pd_users = PipedriveUser.query.order_by(PipedriveUser.name).all()
    pd_matches = {u.id: pd_user_of(u) for u in users} if pd_users else {}
    linked = {}
    for u in users:
        match = pd_matches.get(u.id)
        if match and u.active:
            linked.setdefault(match.id, u.display_name)
    return render_template("users.html", users=users, form=form, min_password=MIN_PASSWORD_LENGTH,
                           missing_email=missing_email, with_history=_users_with_history(),
                           pd_users=pd_users, pd_matches=pd_matches, linked=linked, pd_roles=PD_ROLES,
                           role_history={p.id: role_history_label(p.id) for p in pd_users}, today=today_br(),
                           has_master=any_master(), env_masters=master_emails())


@bp.route("/pipedrive/<int:pd_id>/papel", methods=["POST"])
def set_pd_role(pd_id):
    """Papel da pessoa no Pipedrive (SDR, closer, não prospecta ou desligado) a partir de um dia: os números
    de antes continuam com o papel que ela tinha na época."""
    from datetime import datetime

    from .goals import today_br

    person = db.session.get(PipedriveUser, pd_id) or abort(404)
    role = request.form.get("papel", "")
    role = role if role in PD_ROLES else None
    try:  # vazio = vale para todo o histórico
        since = min(datetime.strptime(request.form.get("desde", ""), "%Y-%m-%d").date(), today_br())
    except ValueError:
        since = None
    if role == person.role and since is not None:
        flash(f"{person.name} já está como {PD_ROLES.get(role, 'SDR (não definido)').lower()}.", "info")
        return redirect(url_for("users.index") + "#pipedrive")
    record_role_change(person, role, since, current_user.id)
    db.session.commit()
    label = PD_ROLES.get(role, "papel não definido (conta como SDR)")
    if since:
        flash(f"{person.name}: {label} desde {since:%d/%m/%Y}. Os números de antes dessa data continuam com o "
              "papel anterior.", "success")
    else:
        flash(f"{person.name}: {label}, em todo o histórico.", "success")
    return redirect(url_for("users.index") + "#pipedrive")


@bp.route("/<int:user_id>/pipedrive", methods=["POST"])
def set_pipedrive(user_id):
    """Liga a pessoa ao usuário dela no Pipedrive (vazio = pelo e-mail, se houver um igual)."""
    user = db.session.get(User, user_id) or abort(404)
    value = request.form.get("pd_user_id", "")
    pd_user = db.session.get(PipedriveUser, int(value)) if value.isdigit() else None
    user.pd_user_id = pd_user.id if pd_user else None
    db.session.commit()
    flash(f"{user.display_name} ligado a {pd_user.name} no Pipedrive." if pd_user
          else f"{user.display_name} sem usuário do Pipedrive escolhido (vale o de mesmo e-mail, se houver).", "success")
    return redirect(url_for("users.index"))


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
            flash(f"'{user.display_name}' agora é {user.role_label.lower()}.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/master", methods=["POST"])
def set_master(user_id):
    """Dá ou tira o acesso de admin master (só outro admin master pode)."""
    if not current_user.is_master:
        abort(403)
    user = _target(user_id)
    if user:
        make = request.form.get("master") == "1"
        if make and not (user.active and user.is_admin):
            flash("Só um administrador ativo pode virar admin master.", "error")
        elif not make and user.email and user.email.lower() in master_emails():
            flash(f"'{user.display_name}' é admin master pela variável SUPERADMIN_EMAILS da Vercel: "
                  "tire o e-mail de lá para retirar o acesso.", "error")
        else:
            user.is_superadmin = make
            db.session.commit()
            flash(f"'{user.display_name}' {'agora é admin master' if make else 'não é mais admin master'}.",
                  "success")
    return redirect(url_for("users.index") + "#master")


@bp.route("/master/ativar", methods=["POST"])
def claim_master():
    """Primeiro admin master: enquanto não existe nenhum, o administrador que ativar vira o primeiro."""
    if any_master():
        flash("Já existe admin master: peça a ele para liberar o nível.", "error")
        return redirect(url_for("users.index") + "#master")
    current_user.is_superadmin = True
    db.session.commit()
    flash("Você é o primeiro admin master. A partir de agora, só admin master decide quem mais é master.", "success")
    return redirect(url_for("users.index") + "#master")


def any_master() -> bool:
    if User.query.filter_by(is_superadmin=True, active=True).first():
        return True
    emails = master_emails()
    return bool(emails) and User.query.filter(func.lower(User.email).in_(emails), User.active.is_(True)).first() is not None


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
                flash(f"'{user.display_name}' foi reativado.", "success")
            else:
                flash(f"'{user.display_name}' foi desativado e não consegue mais entrar. O histórico dele foi mantido.", "success")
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
            flash(f"Senha temporária de '{user.display_name}' definida. As sessões abertas foram encerradas e, "
                  "no próximo acesso, a pessoa vai criar uma senha nova.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/email", methods=["POST"])
def set_email(user_id):
    """Admin cadastra ou altera o e-mail de login de qualquer usuário, inclusive o próprio."""
    user = db.session.get(User, user_id) or abort(404)
    email = normalize_email(request.form.get("email", ""))
    if not email:
        flash("Informe um e-mail válido.", "error")
    elif email == user.email:
        flash("O e-mail continua o mesmo.", "success")
    elif find_user_by_email(email, exclude_id=user.id):
        flash(f"Já existe um usuário com o e-mail '{email}'.", "error")
    else:
        old = user.display_name
        user.email = email
        db.session.commit()
        who = "Seu e-mail de login" if user.id == current_user.id else f"O e-mail de login de '{old}'"
        flash(f"{who} agora é '{email}'. A senha continua a mesma.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/excluir", methods=["POST"])
def delete(user_id):
    """Exclui de vez uma conta sem histórico (ex.: conta criada por engano)."""
    user = _target(user_id)
    if user:
        if user.id in _users_with_history():
            flash(f"'{user.display_name}' já criou bases ou enviou planilhas; para manter o histórico, "
                  "desative em vez de excluir.", "error")
        elif user.is_admin and user.active and _active_admins() <= 1:
            flash("O sistema precisa de pelo menos um administrador ativo.", "error")
        else:
            name = user.display_name
            db.session.delete(user)
            db.session.commit()
            flash(f"Conta '{name}' excluída.", "success")
    return redirect(url_for("users.index"))

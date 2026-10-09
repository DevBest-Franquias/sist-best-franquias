"""Regras de permissão.

Todo usuário logado vê e usa o sistema inteiro (bases, importações, atividades,
exportação). O perfil de administrador libera só o que apaga ou desfaz dados de
outras pessoas e a gestão de usuários.
"""

from functools import wraps

from flask import abort
from flask_login import current_user

ADMIN_ONLY_MESSAGE = "Apenas administradores podem fazer isso."


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper

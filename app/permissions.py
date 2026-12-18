"""Regras de permissão.

- Admin master: tudo do administrador e o nível mais alto da nova versão (v2): decide quem mais é admin master
  e, quando a v2 abrir para o time, vai liberar os outros perfis e acessos temporários.
- Nova versão (v2): todo usuário ativo entra; o perfil de acesso de cada pessoa (v2/secoes.py, tabela
  v2_user_access) decide as seções que ela vê. SDR e closer, por padrão, só as próprias metas e ligações.
- Administrador: tudo, inclusive o que apaga ou desfaz dados e a gestão de usuários.
- SDR (usuário que não é admin e está ligado a um usuário do Pipedrive): só Metas e Ligações,
  e só com os próprios números.
- Demais usuários (gestores sem perfil de admin): veem e usam o sistema inteiro.
- Gestor na nova versão (perfil de acesso "gestor"): vê os números do time inteiro, mesmo ligado ao Pipedrive.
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


# Telas que o SDR pode abrir (o resto redireciona para as metas dele)
SDR_BLUEPRINTS = {"goals", "calls", "auth", "static"}


def sdr_owner_id() -> int | None:
    """Id no Pipedrive do SDR logado, quando o acesso dele é restrito aos próprios números; senão None."""
    from flask import g

    if not current_user.is_authenticated or current_user.is_admin:
        return None
    if "_sdr_owner" not in g:
        from sqlalchemy import func

        from .models import PipedriveUser, db

        owner = None
        if current_user.pd_user_id:
            owner = db.session.get(PipedriveUser, current_user.pd_user_id)
        elif current_user.email:
            owner = PipedriveUser.query.filter(func.lower(PipedriveUser.email) == current_user.email.lower()).first()
        g._sdr_owner = owner.id if owner else None
        if owner is not None:
            from .v2.secoes import sees_team

            if sees_team(current_user):
                g._sdr_owner = None  # gestor (nova versão): vê os números do time, mesmo ligado ao Pipedrive
    return g._sdr_owner

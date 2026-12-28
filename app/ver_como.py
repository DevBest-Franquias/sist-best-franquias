"""Ver como (2.0.0-alfa.126): o admin entra na visão de outra pessoa e vê o sistema exatamente como ela vê, para conferir
se as regras de acesso estão certas.

O carregador do login (load_user) devolve a pessoa escolhida no lugar do admin; por isso current_user, o menu, as telas e
os filtros são os dela, sem regra repetida em lugar nenhum. É só visualização: nada que grave passa (gate), então nenhuma
ação sai no nome da pessoa. O admin master só pode ser visto por outro admin master."""

from flask import flash, g, has_request_context, jsonify, redirect, request, session, url_for
from flask_login import current_user

from .models import User, db

KEY = "ver_como"
STOP = "v2.ver_como_sair"
# o que a sessão do navegador guarda da navegação: não passa da visão do admin para a da pessoa, nem de volta
TRAIL = ("v2_area", "v2_lead_funil")
MESSAGE = "Você está vendo como outra pessoa: é só visualização, nada foi alterado."


def allowed(real: User, target: User | None) -> bool:
    if target is None or not target.active or target.id == real.id or not real.active:
        return False
    return real.is_master or (real.is_admin and not target.is_master)


def swap(real: User) -> User:
    """Quem a requisição enxerga como logado. Confere tudo a cada tela: se o admin perder o crachá ou a pessoa for
    desativada, a visão acaba na hora."""
    data = session.get(KEY) if has_request_context() else None
    if not data:
        return real
    target = db.session.get(User, data["id"]) if data.get("por") == real.id else None
    if not allowed(real, target):
        session.pop(KEY, None)
        return real
    g.ver_como_real = real
    return target


def active() -> bool:
    return bool(current_user) and g.get("ver_como_real") is not None


def start(target: User) -> None:
    for key in TRAIL:
        session.pop(key, None)
    session[KEY] = {"id": target.id, "por": current_user.id}


def stop() -> int | None:
    """Volta para o admin. Devolve quem estava sendo visto."""
    data = session.pop(KEY, None)
    for key in TRAIL:
        session.pop(key, None)
    return data["id"] if data else None


def gate():
    """Roda antes de todas as outras regras: vendo como outra pessoa, nada que grave passa."""
    if request.method in ("GET", "HEAD", "OPTIONS") or not active() or request.endpoint == STOP:
        return None
    if request.endpoint == "auth.logout":  # Sair, na visão da pessoa, volta para a conta do admin
        stop()
        return redirect(url_for("v2_users.index"))
    if request.headers.get("X-Modal-Form") != "1" and (
            request.is_json or request.headers.get("X-Requested-With") == "fetch"
            or request.accept_mimetypes.best == "application/json"):
        return jsonify(erro=MESSAGE, error=MESSAGE), 403
    flash(MESSAGE, "error")
    back = request.referrer or ""
    return redirect(back if back.startswith(request.host_url) else url_for("v2.home"))

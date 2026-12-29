"""Ver como (2.0.0-alfa.126): o admin entra na visão de outra pessoa e vê o sistema exatamente como ela vê, para conferir
se as regras de acesso estão certas.

O carregador do login (load_user) devolve a pessoa escolhida no lugar do admin; por isso current_user, o menu, as telas e
os filtros são os dela, sem regra repetida em lugar nenhum.

O que grava (2.0.0-alfa.163):
- Admin master: o que ele faz vale. Só as telas (GET) são as da pessoa; em todo pedido que grava, current_user é o próprio
  admin master, com a permissão dele, e os registros do lead saem no nome dele. Onde quem faz vira também o responsável
  (lead novo, atividade nova, play), o responsável é a pessoa vista: ver person_id().
- O que é da conta de quem está logado (nome, senha, foto, API4COM, cenário, avisos lidos) fica bloqueado (OWN): gravaria
  na conta do admin o que está na tela da pessoa.
- Admin comum: continua só visualizando. O admin master só pode ser visto por outro admin master."""

from flask import flash, g, has_request_context, jsonify, redirect, request, session, url_for
from flask_login import current_user

from .models import User, db

KEY = "ver_como"
STOP = "v2.ver_como_sair"
# o que a sessão do navegador guarda da navegação: não passa da visão do admin para a da pessoa, nem de volta
TRAIL = ("v2_area", "v2_lead_funil")
MESSAGE = "Você está vendo como outra pessoa: é só visualização, nada foi alterado."
OWN_MESSAGE = "Isso é da conta da pessoa e não muda por aqui: volte para a sua conta. Nada foi alterado."
READ = ("GET", "HEAD", "OPTIONS")
OWN = {"auth.account", "auth.first_password", "v2.account", "v2.account_photo", "v2.crm_ligacoes_conectar",
       "v2.crm_ligacoes_desconectar", "v2.crm_ligacoes_power", "v2.save_scenario", "alerts.seen", "v2_alerts.seen", "v2.notices_seen", "fila.power_hour_start",
       "fila.power_hour_stop", "v2_fila.power_hour_start", "v2_fila.power_hour_stop", "v2.ver_como_entrar"}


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
    g.ver_como_real, g.ver_como_pessoa = real, target
    return real if real.is_master and request.method not in READ else target


def active() -> bool:
    return bool(current_user) and g.get("ver_como_real") is not None


def seen() -> User | None:
    """A pessoa que está sendo vista (nos pedidos que gravam, current_user é o admin master)."""
    return g.get("ver_como_pessoa") if active() else None


def can_act() -> bool:
    """O admin master age de verdade enquanto vê como a pessoa; o admin comum só visualiza."""
    return active() and g.ver_como_real.is_master


def person_id(user_id: int | None) -> int | None:
    """Responsável pelo que é criado sem escolher um: a pessoa vista, e não o admin master que está fazendo."""
    who = seen()
    return who.id if who is not None else user_id


def is_me(user_id: int | None) -> bool:
    """Se é de quem está logado: na visão de outra pessoa, o que o admin master fez por ali também é."""
    return user_id is not None and (user_id == current_user.id or (can_act() and user_id == g.ver_como_real.id))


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
    """Roda antes de todas as outras regras: na visão de outra pessoa, só o admin master grava, e nunca o que é da conta."""
    if request.method in READ or not active() or request.endpoint == STOP:
        return None
    if request.endpoint == "auth.logout":  # Sair, na visão da pessoa, volta para a conta do admin
        stop()
        return redirect(url_for("v2_users.index"))
    if can_act() and request.endpoint not in OWN:
        return None
    message = OWN_MESSAGE if can_act() else MESSAGE
    if request.headers.get("X-Modal-Form") != "1" and (
            request.is_json or request.headers.get("X-Requested-With") == "fetch"
            or request.accept_mimetypes.best == "application/json"):
        return jsonify(erro=message, error=message), 403
    flash(message, "error")
    back = request.referrer or ""
    return redirect(back if back.startswith(request.host_url) else url_for("v2.home"))

"""Confirmação de presença por link (2.0.0-alfa.93): /reuniao/{token}, página aberta pelo potencial franqueado.

- O link é de uma reunião (`v2_meeting.confirm_token`): remarcada, a nova tem outro link e começa sem confirmação.
- Abrir a página confirma, mas quem grava é o navegador (POST pelo script da página): o WhatsApp e os filtros de e-mail
  abrem o link sozinhos para montar a prévia, e isso não pode valer como confirmação. Sem script, há um botão.
- Pessoa do time logada vê a página como o cliente vê, sem confirmar nada.
- A página não usa sessão: a chave do link é a autorização (por isso fica fora do CSRF)."""

from __future__ import annotations

import re
import secrets

from flask import Blueprint, abort, g, jsonify, make_response, render_template, url_for
from flask_login import current_user

from ..goals import now_br
from ..models import User, db
from . import atividades, avisos, crm, fotos
from .cof_publico import MESES, permitir, primeiro_nome
from .models import V2Activity, V2Lead, V2Meeting

bp = Blueprint("reuniao_publica", __name__)

TOKEN = re.compile(r"^[A-Za-z0-9_-]{22}$")


# ------------------------------------------------------------------ regras

def link(meeting: V2Meeting) -> str:
    """Endereço de confirmação da reunião (a chave nasce no primeiro uso)."""
    if not meeting.confirm_token:
        # duas telas ao mesmo tempo: vale a primeira chave, para nenhum link copiado parar de funcionar
        V2Meeting.query.filter_by(id=meeting.id, confirm_token=None).update({"confirm_token": secrets.token_urlsafe(16)})
        db.session.commit()
        db.session.refresh(meeting)
    return url_for("reuniao_publica.pagina", token=meeting.confirm_token, _external=True)


def status(meeting: V2Meeting | None) -> str | None:
    """Situação para o time: confirmada (só pelo link), nao (o SDR marcou Não confirmada ou o horário chegou sem
    confirmação, 2.0.0-alfa.250), aguardando ou None (reunião encerrada)."""
    if meeting is None or meeting.status != "agendada":
        return None
    if meeting.confirmed_at:
        return "confirmada"
    if meeting.id in _marked():
        return "nao"
    return "aguardando" if meeting.starts_at > now_br() else "nao"


def to_copy(meeting: V2Meeting) -> str | None:
    """Link para copiar na ficha do lead (2.0.0-alfa.245), enquanto ele ainda serve para confirmar."""
    return link(meeting) if status(meeting) in ("aguardando", "nao") and meeting.starts_at > now_br() else None


def _marked() -> set[int]:
    """Reuniões agendadas marcadas como Não confirmada; uma consulta por página, para os cards dos funis."""
    if "nao_confirmadas" not in g:
        rows = db.session.query(V2Activity.meeting_id).join(V2Meeting, V2Meeting.id == V2Activity.meeting_id).filter(
            V2Activity.kind == "confirm", V2Activity.result == "nao_confirmou", V2Activity.cancelled.is_(False),
            V2Meeting.status == "agendada")
        g.nao_confirmadas = {meeting_id for (meeting_id,) in rows}
    return g.nao_confirmadas


def of_activity(activity: V2Activity) -> V2Meeting | None:
    """Reunião da atividade do closer ou da de confirmar presença, do SDR (para o status em Atividades)."""
    if activity.kind not in ("meeting", "confirm") or not activity.meeting_id:
        return None
    return db.session.get(V2Meeting, activity.meeting_id)


def confirm_by_link(meeting: V2Meeting) -> bool:
    """O potencial franqueado abriu o link: a presença fica confirmada, a atividade Confirmar presença, concluída, e o SDR
    e o closer recebem a notificação."""
    if meeting.status != "agendada":
        return False
    if meeting.confirmed_at:
        return True
    now = now_br()
    if meeting.starts_at <= now:
        return False
    # dois pedidos ao mesmo tempo: só o primeiro registra e avisa
    if not V2Meeting.query.filter_by(id=meeting.id, confirmed_at=None).update({"confirmed_at": now}):
        db.session.rollback()
        return True
    lead = db.session.get(V2Lead, meeting.lead_id)
    closer = db.session.get(User, meeting.closer_id)
    # a que o SDR já tinha marcado como Não confirmada também passa a Confirmada via link
    for activity in V2Activity.query.filter_by(meeting_id=meeting.id, kind="confirm", cancelled=False):
        if not activity.done or activity.result == "nao_confirmou":
            activity.done, activity.done_at, activity.done_by = True, now, None
            activity.result, activity.result_label = "confirmou", atividades.BY_LINK
    crm._log(lead, "reuniao", at=now, text=f"Presença confirmada pelo potencial franqueado, pelo link: reunião de "
                                           f"{meeting.starts_at:%d/%m às %H:%M}"
                                           f"{' com ' + closer.display_name if closer else ''}")
    at, sdr_id = meeting.starts_at, lead.sdr_id or meeting.sdr_id
    title = (f"Reunião confirmada com {lead.name} - {at:%d/%m/%Y}, {atividades.WEEKDAYS_LONG[at.weekday()].lower()} às "
             f"{at:%H:%M}")
    avisos.send("reuniao_confirmada", [sdr_id], title, url_for("v2.crm_lead", lead_id=lead.id, funil="sdr"))
    if meeting.closer_id != sdr_id:
        avisos.send("reuniao_confirmada", [meeting.closer_id], title, url_for("v2.crm_lead", lead_id=lead.id, funil="vendas"))
    lead.updated_at = now
    db.session.commit()
    return True


# ------------------------------------------------------------------ páginas

@bp.after_request
def _private(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _meeting(token: str) -> V2Meeting | None:
    return V2Meeting.query.filter_by(confirm_token=token).first() if TOKEN.match(token or "") else None


def _notice(title: str, text: str, code: int = 200):
    return render_template("v2/reuniao_publica.html", state="aviso", title=title, text=text), code


@bp.route("/reuniao/<token>")
def pagina(token):
    if not permitir("reuniao-pagina"):
        return _notice("Muitas tentativas", "Aguarde um minuto e recarregue a página.", 429)
    meeting = _meeting(token)
    if meeting is None:
        return _notice("Link não encontrado", "Confira se o endereço foi copiado inteiro ou peça um novo link pelo "
                                              "WhatsApp.", 404)
    if meeting.status == "compareceu":
        return _notice("Esta reunião já aconteceu", "Obrigado pela conversa! Qualquer dúvida, fale com a gente pelo "
                                                    "WhatsApp.")
    if meeting.status != "agendada":
        lead = db.session.get(V2Lead, meeting.lead_id)
        if crm.open_meeting(lead) is not None:
            return _notice("Esta reunião foi remarcada", "Use o link mais recente que enviamos pelo WhatsApp.")
        return _notice("Esta reunião não está mais marcada", "Fale com a gente pelo WhatsApp para escolher um novo "
                                                             "horário.")
    team = current_user.is_authenticated
    if not team and not meeting.confirmed_at and meeting.starts_at <= now_br():
        return _notice("O horário desta reunião já passou", "Fale com a gente pelo WhatsApp para escolher um novo "
                                                            "horário.")
    lead = db.session.get(V2Lead, meeting.lead_id)
    closer = db.session.get(User, meeting.closer_id)
    at = meeting.starts_at
    return render_template(
        "v2/reuniao_publica.html", state="confirmada" if team or meeting.confirmed_at else "abrindo", team=team,
        token=token, meeting=meeting, mode=crm.MODES[meeting.mode], closer=closer,
        first=primeiro_nome(lead.name), has_photo=closer is not None and fotos.load(closer.id) is not None,
        day=f"{atividades.WEEKDAYS_LONG[at.weekday()]}, {at.day} de {MESES[at.month - 1]} de {at.year}")


@bp.route("/reuniao/<token>/confirmar", methods=["POST"])
def confirmar(token):
    if not permitir("reuniao-confirmar", 20):
        return jsonify(ok=False), 429
    meeting = _meeting(token)
    if meeting is None:
        return jsonify(ok=False), 404
    if current_user.is_authenticated:  # o time abrindo para conferir não confirma pelo cliente
        return jsonify(ok=False, team=True)
    return jsonify(ok=confirm_by_link(meeting))


@bp.route("/reuniao/<token>/foto")
def foto(token):
    """Foto do closer, só de quem está na reunião deste link."""
    meeting = _meeting(token)
    photo = fotos.load(meeting.closer_id) if meeting is not None else None
    if photo is None:
        abort(404)
    response = make_response(photo.content)
    response.headers["Content-Type"] = photo.mime
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

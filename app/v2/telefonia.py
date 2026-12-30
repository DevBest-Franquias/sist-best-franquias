"""Ligações pela API4COM: cada pessoa conecta o próprio token, liga pelo botão Ligar e fala no Webphone da API4COM
(extensão do Chrome). A ligação entra sozinha no lead, com duração, resultado e gravação.

Dois caminhos trazem as ligações:
- botão Ligar: POST /calls leva um identificador nosso (callRef) e a API4COM avisa quando atende e quando termina;
- discada direto no Webphone (ou recebida): não gera aviso. sync() lê a lista de chamadas da pessoa e acha o lead
  pelo telefone. Sem card no CRM, o número é procurado nas bases e no Pipedrive (known), só para mostrar de quem é; o
  que não está em lugar nenhum fica em "Números sem cadastro" até o lead existir ou alguém vincular.

O token fica criptografado e nunca volta para a tela. Documentação: https://developers.api4com.com
"""

import base64
import hashlib
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app, g
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from ..goals import now_br
from ..models import Base, Contact, PipedrivePerson, User, db
from ..normalize import BRASILIA_OFFSET
from .crm import Refused
from .models import V2Activity, V2Call, V2CallUser, V2Lead, V2LeadEvent

API = "https://api.api4com.com/api/v1"
GATEWAY = "bestpipe"  # identificador da integração na conta de cada pessoa
DIAL_TIMEOUT = 50  # a API só responde depois que o Webphone atende
SYNC_EVERY = timedelta(minutes=5)
SYNC_FIRST = timedelta(days=1)  # ao conectar, traz as ligações do último dia
SYNC_OVERLAP = timedelta(hours=4)  # lê de novo o fim da busca anterior: chamada longa só entra na lista ao terminar
SYNC_PAGES = 10
RECORD_FRESH = timedelta(minutes=10)  # link recebido, mas o áudio ainda pode estar sendo gerado
STUCK_AFTER = timedelta(hours=3)  # sem aviso de fim: a ligação deixa de aparecer como em andamento
RING_MAX = timedelta(minutes=3)  # chamando há mais que isso, sem aviso nenhum: a API4COM não vai mais responder
CHECK_EVERY = timedelta(minutes=1)  # ligação em andamento: confere na lista da API4COM se ela já terminou

CAUSES = {"NORMAL_CLEARING": "Atendida", "NO_ANSWER": "Não atendida", "USER_BUSY": "Ocupado",
          "UNALLOCATED_NUMBER": "Número não existe", "NUMBER_CHANGED": "Caixa postal",
          "ORIGINATOR_CANCEL": "Cancelada antes de atender", "ALLOTTED_TIMEOUT": "Tempo expirado",
          "CALL_REJECTED": "Recusada", "NO_USER_RESPONSE": "Não atendida"}
OPEN = ("discando", "chamando", "falando")


class ApiError(Exception):
    """A API4COM respondeu com erro (code) ou não respondeu (code 0)."""

    def __init__(self, code: int):
        super().__init__(f"API4COM respondeu {code}" if code else "A API4COM não respondeu")
        self.code = code


# ------------------------------------------------------------------ API

def request_api(method: str, path: str, token: str, *, params: dict | None = None, payload: dict | None = None,
                timeout: int = 15):
    """Uma chamada à API4COM. O token só vai no cabeçalho, e nenhum erro leva o token nem o número junto."""
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": token, "Accept": "application/json", "Content-Type": "application/json",
        "User-Agent": "BestPipe/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read()
        return json.loads(body.decode("utf-8")) if body else {}
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code) from None
    except (OSError, ValueError):  # URLError e TimeoutError são OSError
        raise ApiError(0) from None


# ------------------------------------------------------------------ conexão de cada pessoa

def _box() -> Fernet:
    key = hashlib.sha256(b"api4com-token|" + str(current_app.config["SECRET_KEY"]).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def link_of(user_id: int) -> V2CallUser | None:
    return db.session.get(V2CallUser, user_id)


def is_on(user_id: int) -> bool:
    link = link_of(user_id)
    return bool(link and link.active)


def _token(link: V2CallUser) -> str:
    try:
        return _box().decrypt(link.token_enc.encode("ascii")).decode("utf-8")
    except InvalidToken:  # a SECRET_KEY do sistema mudou
        link.active = False
        db.session.commit()
        raise Refused("A conexão com a API4COM precisa ser refeita: cole um token novo em Ligações.") from None


def _items(body) -> list[dict]:
    rows = body.get("data") if isinstance(body, dict) else body
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _integration(token: str, gateway: str) -> dict | None:
    rows = _items(request_api("GET", "/integrations", token, params={"filter[where][gateway]": gateway}))
    return next((r for r in rows if r.get("gateway") == gateway), None)


def _extension(token: str) -> tuple[str, str]:
    data = (_integration(token, "sippulse") or {}).get("metadata") or {}
    if not data.get("username"):
        raise Refused("A API4COM ainda não tem um ramal ligado a esse usuário. Confira o plano dele no portal.")
    return str(data["username"])[:20], str(data.get("domain") or "")[:120]


def connect(user_id: int, token: str, hook_url) -> V2CallUser:
    """Confere o token, busca o ramal e cadastra o aviso das ligações. hook_url(chave) monta o endereço do aviso."""
    token = (token or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-.]{20,300}", token):
        raise Refused("Cole o token inteiro, como aparece no portal da API4COM.")
    try:
        me = request_api("GET", "/users/me", token)
        extension, domain = _extension(token)
        other = V2CallUser.query.filter(V2CallUser.extension == extension, V2CallUser.domain == domain,
                                        V2CallUser.user_id != user_id).first()
        if other is not None:
            raise Refused(f"O ramal {extension} já está conectado por outra pessoa. Use o token do seu usuário.")
        key = secrets.token_urlsafe(32)
        payload = {"gateway": GATEWAY, "webhook": True, "webhookConstraint": {"metadata": {"gateway": GATEWAY}},
                   "metadata": {"webhookUrl": hook_url(key), "webhookVersion": "v1.8",
                                "webhookTypes": ["channel-answer", "channel-hangup"]}}
        current = _integration(token, GATEWAY)
        if current and current.get("id") is not None:
            payload["id"] = current["id"]
        saved = request_api("PATCH", "/integrations", token, payload=payload)
    except ApiError as exc:
        if exc.code == 401:
            raise Refused("A API4COM não aceitou esse token. Gere um novo no portal e cole aqui.") from None
        raise Refused(f"Não deu para conectar agora ({exc}). Tente de novo em alguns minutos.") from None
    now = now_br()
    link = link_of(user_id)
    if link is None:
        link = V2CallUser(user_id=user_id, synced_until=now - SYNC_FIRST)
        db.session.add(link)
    link.token_enc = _box().encrypt(token.encode("utf-8")).decode("ascii")
    link.hook_hash, link.extension, link.domain = _hash(key), extension, domain
    link.email = str(me.get("email") or "")[:255] or None
    integration = (saved.get("id") if isinstance(saved, dict) else None) or payload.get("id")
    link.integration_id = str(integration)[:40] if integration is not None else None
    link.active, link.connected_at, link.synced_at = True, now, None
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise Refused(f"O ramal {extension} já está conectado por outra pessoa.") from None
    return link


def disconnect(user_id: int) -> bool:
    """Apaga o token e o ramal daqui. False: a API4COM não confirmou a retirada do aviso (ele passa a ser recusado)."""
    link = link_of(user_id)
    if link is None:
        return True
    clean = True
    if link.integration_id:
        try:
            request_api("DELETE", "/integrations/" + urllib.parse.quote(link.integration_id, safe=""), _token(link))
        except (ApiError, Refused):
            clean = False
    db.session.delete(link)
    db.session.commit()
    return clean


def _expired(link: V2CallUser) -> None:
    link.active = False
    db.session.commit()


# ------------------------------------------------------------------ ligar

def dial(user_id: int, lead: V2Lead, activity: V2Activity | None) -> V2Call:
    """Liga para o lead. A API4COM chama primeiro o Webphone da pessoa, que atende sozinho, e depois o lead."""
    link = link_of(user_id)
    if link is None or not link.active:
        raise Refused("Conecte a sua API4COM em Ligações para ligar por aqui.")
    if not lead.phone:
        raise Refused("O lead está sem telefone.")
    token, now = _token(link), now_br()
    # trava a linha da pessoa: dois cliques juntos não viram duas ligações
    V2CallUser.query.filter_by(user_id=user_id).with_for_update().one()
    busy = V2Call.query.filter(V2Call.user_id == user_id, V2Call.status.in_(OPEN),
                               V2Call.started_at > now - timedelta(seconds=20)).first()
    if busy is not None:
        db.session.rollback()
        raise Refused("Já tem uma ligação começando. Espere alguns segundos.")
    call = V2Call(ref=secrets.token_hex(16), user_id=user_id, lead_id=lead.id, phone=lead.phone, source="bestpipe",
                  activity_id=activity.id if activity is not None else None, direction="saida", status="discando",
                  started_at=now, created_at=now)
    db.session.add(call)
    db.session.flush()
    call_id, extension, phone, ref = call.id, link.extension, lead.phone, call.ref
    # a ligação já fica aqui se o aviso chegar antes da resposta, e o commit solta a conexão com o banco enquanto o
    # Webphone toca (nada abaixo lê o banco antes de a API4COM responder)
    db.session.commit()

    def send(ext: str) -> dict:
        return request_api("POST", "/calls", token, timeout=DIAL_TIMEOUT, payload={
            "extension": ext, "caller": ext, "called": "+55" + phone,
            "metadata": {"gateway": GATEWAY, "callRef": ref}})

    code, body = 200, {}
    try:
        try:
            body = send(extension)
        except ApiError as exc:
            if exc.code != 404:
                raise
            new, domain = _extension(token)  # o ramal mudou: busca de novo e tenta uma vez
            fresh = link_of(user_id)
            fresh.extension, fresh.domain = new, domain
            db.session.commit()
            body = send(new)
    except ApiError as exc:
        code = exc.code
    except (Refused, IntegrityError):
        db.session.rollback()
        code = 404
    call = V2Call.query.filter_by(id=call_id).with_for_update().one()
    if code == 200:
        if isinstance(body, dict) and body.get("id") and not call.api_id:
            call.api_id = _free_id(body["id"], call)
        if call.status == "discando":
            call.status = "chamando"
        db.session.commit()
        return call
    if code == 0:  # sem resposta: pode ter ligado; não repete, e o aviso (ou a lista) diz o que aconteceu
        db.session.commit()
        return call
    if call.status != "discando":  # o aviso já chegou: a ligação aconteceu
        db.session.commit()
        return call
    call.status, call.ended_at, call.cause = "falhou", now_br(), f"HTTP_{code}"
    if code == 401:
        link_of(user_id).active = False
    db.session.commit()
    raise Refused({
        401: "O seu token da API4COM não vale mais (a senha pode ter mudado). Conecte de novo em Ligações.",
        402: "O plano da API4COM não permite ligar agora. Fale com quem administra a conta.",
        403: "O plano da API4COM não permite ligar agora. Fale com quem administra a conta.",
        404: "A API4COM não achou o seu ramal. Conecte de novo em Ligações.",
        422: "A API4COM recusou o número. Confira o telefone do lead.",
        424: "O Webphone não atendeu. Abra a extensão da API4COM no Chrome, espere aparecer “Você está online” e "
             "ligue de novo.",
        429: "Muitas ligações no último minuto. Espere um pouco e tente de novo.",
    }.get(code, "A API4COM está fora do ar agora. Tente de novo em alguns segundos."))


def _free_id(value, call: V2Call) -> str | None:
    """O id da API4COM, se nenhuma outra ligação já tem ele."""
    value = str(value)[:80]
    taken = V2Call.query.filter(V2Call.api_id == value, V2Call.id != call.id).first() if value else True
    return None if taken else value


def hangup(call: V2Call) -> None:
    link = link_of(call.user_id)
    if link is None or not link.active or call.status not in OPEN or not call.api_id:
        raise Refused("Desligue pelo Webphone.")
    try:
        request_api("POST", f"/calls/{urllib.parse.quote(call.api_id, safe='')}/hangup", _token(link))
    except ApiError:
        raise Refused("Não deu para desligar por aqui. Desligue pelo Webphone.") from None


# ------------------------------------------------------------------ aviso da API4COM

def receive(key: str, body) -> bool | None:
    """Aviso de ligação atendida ou terminada. None: endereço desconhecido. Só mexe em ligação que saiu daqui, da
    mesma pessoa dona do endereço; aviso repetido ou fora de ordem não muda o que já terminou."""
    link = V2CallUser.query.filter_by(hook_hash=_hash(key)).first()
    if link is None:
        return None
    meta = body.get("metadata") if isinstance(body, dict) else None
    ref = meta.get("callRef") if isinstance(meta, dict) else None
    if not isinstance(ref, str) or not ref:
        return False
    call = V2Call.query.filter_by(ref=ref, user_id=link.user_id).with_for_update().first()
    if call is None:
        return False
    if body.get("id") and call.status in OPEN:
        call.api_id = _free_id(body["id"], call) or call.api_id
    if body.get("eventType") == "channel-answer" and call.status in OPEN and not call.answered_at:
        call.status, call.answered_at = "falando", now_br()
    elif body.get("eventType") == "channel-hangup":
        _finish(call, body.get("duration"), body.get("hangupCause"), body.get("recordUrl"))
    db.session.commit()
    return True


def _record_url(value) -> str | None:
    """Só aceita link de gravação da própria API4COM."""
    try:
        parts = urllib.parse.urlsplit(str(value or "")[:500])
        host = parts.hostname or ""
    except ValueError:
        return None
    return parts.geturl() if parts.scheme == "https" and host.endswith(".api4com.com") else None


def _seconds(value) -> int:
    try:
        return min(max(int(float(value or 0)), 0), 86400)
    except (TypeError, ValueError, OverflowError):
        return 0


def _finish(call: V2Call, duration, cause, record_url, ended_at: datetime | None = None) -> None:
    if call.status == "encerrada":
        if call.duration and not call.record_url:  # a gravação pode ficar pronta depois do aviso de fim
            call.record_url = _record_url(record_url)
        return
    call.status, call.duration = "encerrada", _seconds(duration)
    call.cause = re.sub(r"[^A-Z_]", "", str(cause or "").upper())[:40] or None
    if call.cause == "NORMAL_CLEARING" and not call.duration:
        call.cause = "NO_ANSWER"
    call.answered = bool(call.duration) and call.cause != "NUMBER_CHANGED"  # caixa postal não é conversa
    call.ended_at = ended_at or now_br()
    call.record_url = _record_url(record_url) if call.duration else None
    _log(call)


def _log(call: V2Call) -> None:
    """Uma linha nos registros do lead, quando a ligação termina."""
    if not call.lead_id:
        return
    who = "Ligação recebida" if call.direction == "entrada" else "Ligação"
    text = f"{who} · {result_label(call)}" + (f" · {clock(call.duration)}" if call.duration else "")
    db.session.add(V2LeadEvent(lead_id=call.lead_id, at=call.started_at, user_id=call.user_id, kind="ligacao",
                               text=text, activity_id=call.activity_id))


# ------------------------------------------------------------------ ligações que não saíram do botão

def _when(value) -> datetime | None:
    """Data da lista de chamadas no horário de Brasília. Com fuso (o Z do UTC) converte; sem fuso já é de Brasília."""
    try:
        at = datetime.fromisoformat(str(value).strip())
    except ValueError:
        return None
    if at.tzinfo is not None:
        at = (at - at.utcoffset()).replace(tzinfo=None) + BRASILIA_OFFSET
    return at.replace(microsecond=0)


def dialed_phone(value) -> str | None:
    """DDD + número como foi discado. Não usa crm.clean_phone, que põe o 9 em número de 10 dígitos: aqui ele é fixo."""
    digits = re.sub(r"\D", "", str(value or "")).lstrip("0")
    if len(digits) in (12, 13) and digits.startswith("55"):
        digits = digits[2:]
    return digits if len(digits) in (10, 11) else None


def phone_variants(phone: str) -> set[str]:
    """O número com e sem o 9 depois do DDD: lead de planilha pode ter sido guardado com o 9 a mais."""
    if len(phone) == 11 and phone[2] == "9":
        return {phone, phone[:2] + phone[3:]}
    return {phone, phone[:2] + "9" + phone[2:]} if len(phone) == 10 else {phone}


def _best_lead(rows: list[V2Lead], phone: str, user_id: int) -> V2Lead | None:
    """De preferência o número exato. Com mais de um, o da pessoa que ligou; depois, o mexido por último."""
    return max(rows, key=lambda l: (l.phone == phone, user_id in (l.sdr_id, l.closer_id, l.impl_id, l.consultor_id),
                                    l.updated_at, l.id), default=None)


def lead_by_phone(phone: str | None, user_id: int) -> V2Lead | None:
    """Lead do telefone."""
    if not phone:
        return None
    return _best_lead(V2Lead.query.filter(V2Lead.phone.in_(phone_variants(phone))).all(), phone, user_id)


def sync(user_id: int, force: bool = False, every: timedelta = SYNC_EVERY) -> int:
    """Traz da lista da API4COM as ligações da pessoa que ainda não estão aqui. No máximo uma vez a cada 5 minutos."""
    now = now_br()
    claimed = V2CallUser.query.filter(
        V2CallUser.user_id == user_id, V2CallUser.active.is_(True),
        *([] if force else [or_(V2CallUser.synced_at.is_(None), V2CallUser.synced_at < now - every)])
    ).update({"synced_at": now}, synchronize_session=False)
    db.session.commit()
    if not claimed:
        return 0
    link = link_of(user_id)
    db.session.refresh(link)
    since = (link.synced_until or now - SYNC_FIRST) - SYNC_OVERLAP
    extension, token = link.extension, _token(link)
    utc = (since - BRASILIA_OFFSET).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    query = json.dumps({"where": {"started_at": {"gte": utc}}, "order": "started_at ASC", "limit": 100})
    db.session.commit()
    rows, page = [], 1
    try:
        while page and page <= SYNC_PAGES:
            body = request_api("GET", "/calls", token, params={"page": page, "filter": query})
            rows += _items(body)
            page = _seconds((body.get("meta") or {}).get("nextPage")) if isinstance(body, dict) else 0
    except ApiError as exc:
        if exc.code == 401:
            _expired(link_of(user_id))
        raise
    new = 0
    for row in rows:
        new += _import(user_id, extension, row, since)
    link = link_of(user_id)
    # com a lista cortada no limite de páginas, a próxima busca continua de onde esta parou
    seen = [w for w in (_when(r.get("started_at")) for r in rows) if w]
    if link is not None:
        link.synced_until = min(max(seen), now) if page and seen else now
    rematch(loose(user_id))
    db.session.commit()
    return new


def _import(user_id: int, extension: str, row: dict, since: datetime) -> int:
    """Uma linha da lista: completa a ligação que já está aqui ou cria a que veio de fora."""
    started, ended = _when(row.get("started_at")), _when(row.get("ended_at"))
    if started is None or started < since or not ended or not row.get("id"):
        return 0  # sem fim: ainda em andamento, entra na próxima busca
    ends = {str(row.get("from") or ""): "saida", str(row.get("to") or ""): "entrada"}
    if extension not in ends:
        return 0  # chamada de outro ramal
    direction = ends[extension]
    api_id = str(row["id"])[:80]
    meta = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    ref = meta.get("callRef") if isinstance(meta.get("callRef"), str) else None
    known = V2Call.query.filter_by(api_id=api_id).first()
    if known is None and ref:
        known = V2Call.query.filter_by(ref=ref, user_id=user_id).first()
    if known is not None:
        if known.user_id == user_id and (known.status != "encerrada" or known.duration and not known.record_url):
            known = V2Call.query.filter_by(id=known.id).with_for_update().populate_existing().one()
            _finish(known, row.get("duration"), row.get("hangup_cause"), row.get("record_url"), ended)
            db.session.commit()
        return 0
    number = str(row.get("to") if direction == "saida" else row.get("from") or "")
    phone = dialed_phone(number)
    if phone is None:
        return 0  # ligação entre ramais
    lead = lead_by_phone(phone, user_id)
    call = V2Call(ref=secrets.token_hex(16), api_id=api_id, user_id=user_id, lead_id=lead.id if lead else None,
                  phone=phone, source="webphone", direction=direction, status="chamando", started_at=started,
                  created_at=now_br())
    try:
        with db.session.begin_nested():
            db.session.add(call)
            _finish(call, row.get("duration"), row.get("hangup_cause"), row.get("record_url"), ended)
    except IntegrityError:  # outra busca trouxe a mesma ligação ao mesmo tempo
        return 0
    db.session.commit()
    return 1


def sync_all() -> dict:
    """Todos os conectados, uma vez por dia (agendador): garante a lista mesmo de quem não abriu o sistema."""
    done, new, failed = 0, 0, 0
    for (user_id,) in db.session.query(V2CallUser.user_id).join(User, User.id == V2CallUser.user_id).filter(
            V2CallUser.active.is_(True), User.active.is_(True)).all():
        try:
            new += sync(user_id, force=True)
            done += 1
        except (ApiError, Refused):
            db.session.rollback()
            failed += 1
    return {"pessoas": done, "novas": new, "falhas": failed}


def rematch(calls: list[V2Call]) -> int:
    """Ligações sem lead cujo telefone agora é de um lead (ou de um contato de base que tem card). Uma consulta para
    todas."""
    if not calls:
        return 0
    phones = set().union(*(phone_variants(c.phone) for c in calls))
    by_phone: dict[str, list[V2Lead]] = {}
    for lead in V2Lead.query.filter(V2Lead.phone.in_(phones)):
        by_phone.setdefault(lead.phone, []).append(lead)
    # o card veio da base e o telefone dele foi corrigido na ficha: o número antigo continua sendo dele
    for phone, lead in (db.session.query(Contact.phone, V2Lead).join(V2Lead, V2Lead.contact_id == Contact.id)
                        .filter(Contact.phone.in_(phones - set(by_phone)))):
        by_phone.setdefault(phone, []).append(lead)
    found = 0
    for call in calls:
        lead = _best_lead([l for p in phone_variants(call.phone) for l in by_phone.get(p, ())], call.phone, call.user_id)
        if lead is not None:
            attach(call, lead)
            found += 1
    return found


@dataclass
class Known:
    """De quem é o telefone que ainda não tem card no CRM."""
    name: str
    origin: str  # "Base Varejo" ou "Pipedrive"
    contact_id: int | None = None


def known(calls: list[V2Call]) -> dict[str, Known]:
    """Telefone da ligação -> contato das bases ou, sem ele, pessoa do Pipedrive. Só leitura do sistema atual."""
    phones = {c.phone for c in calls}
    wanted = set().union(*(phone_variants(p) for p in phones)) if phones else set()
    found: dict[str, Known] = {}
    if not wanted:
        return found
    rows = (db.session.query(Contact.id, Contact.full_name, Contact.phone, Base.name).join(Base, Base.id == Contact.base_id)
            .filter(Contact.phone.in_(wanted)).order_by(Contact.id.desc()))
    for contact_id, name, phone, base in sorted(rows, key=lambda r: r[2] not in phones):  # o número exato primeiro
        for number in phone_variants(phone) & phones:
            found.setdefault(number, Known(name, base, contact_id))
    left = sorted(phones - set(found))[:200]
    if left:
        variants = {v: p for p in left for v in phone_variants(p)}
        people = (db.session.query(PipedrivePerson.name, PipedrivePerson.phones)
                  .filter(or_(*[PipedrivePerson.phones.contains(v) for v in variants])))
        for name, numbers_text in people:
            for number in (numbers_text or "").split(","):
                if number in variants and name:
                    found.setdefault(variants[number], Known(name, "Pipedrive"))
    return found


def attach(call: V2Call, lead: V2Lead) -> None:
    call.lead_id = lead.id
    if call.status == "encerrada":
        _log(call)


# ------------------------------------------------------------------ telas

def clock(seconds: int | None) -> str:
    """269 → 4min29; 3700 → 1h01min."""
    seconds = seconds or 0
    if seconds >= 3600:
        return f"{seconds // 3600}h{seconds % 3600 // 60:02d}min"
    return f"{seconds // 60}min{seconds % 60:02d}" if seconds >= 60 else f"{seconds}s"


def is_stuck(call: V2Call) -> bool:
    limit = STUCK_AFTER if call.status == "falando" else RING_MAX
    return call.status in OPEN and call.started_at < now_br() - limit


def ongoing(call: V2Call) -> bool:
    """A ligação ainda não terminou (ou o fim ainda não ficou registrado aqui)."""
    return call.status in OPEN and not is_stuck(call)


def last_of(activity: V2Activity) -> V2Call | None:
    """A ligação feita pelo botão Ligar da atividade."""
    return (V2Call.query.filter(V2Call.activity_id == activity.id, V2Call.source == "bestpipe", V2Call.status != "falhou")
            .order_by(V2Call.id.desc()).first())


def check_end(call: V2Call) -> bool:
    """Ainda em andamento? (2.0.0-alfa.260) O aviso de fim da API4COM pode se perder: depois do primeiro minuto, confere
    também na lista de chamadas dela, no máximo uma vez por minuto."""
    if ongoing(call) and call.started_at < now_br() - CHECK_EVERY:
        call_id = call.id
        try:
            sync(call.user_id, every=CHECK_EVERY)
        except (ApiError, Refused):
            db.session.rollback()
        call = db.session.get(V2Call, call_id, populate_existing=True)
    return ongoing(call)


def dialed() -> dict[int, set[int]]:
    """Atividades abertas em que alguém já clicou em Ligar, e quem ligou (2.0.0-alfa.123): contam como realizadas e só
    falta o resultado. Lido uma vez por página."""
    if "v2_dialed" not in g:
        g.v2_dialed = {}
        for act, user in (db.session.query(V2Call.activity_id, V2Call.user_id)
                          .join(V2Activity, V2Activity.id == V2Call.activity_id)
                          .filter(V2Activity.done.is_(False), V2Activity.cancelled.is_(False), V2Call.source == "bestpipe",
                                  V2Call.status != "falhou").distinct()):
            g.v2_dialed.setdefault(act, set()).add(user)
    return g.v2_dialed


def no_talk_reason(call: V2Call) -> str | None:
    """Motivo sugerido na janela do resultado quando a ligação termina sem conversa (chave de atividades.REASONS)."""
    if call.status != "encerrada" or call.answered or call.cause == "UNALLOCATED_NUMBER":
        return None
    return {"NUMBER_CHANGED": "caixa", "USER_BUSY": "ocupado", "CALL_REJECTED": "ocupado"}.get(call.cause, "nao")


def talked(calls: list[V2Call]) -> bool:
    """Alguma ligação atendida ou em andamento."""
    return any(c.answered or c.status in OPEN and not is_stuck(c) for c in calls)


def record_state(call: V2Call) -> str:
    """Gravação da ligação (2.0.0-alfa.121): andamento (só entra ao desligar), espera (a API4COM ainda não mandou), recente
    (já tem link, o áudio pode demorar), pronta, sem (não veio no prazo da busca) ou vazio (não houve conversa)."""
    if call.status in OPEN:
        return "" if is_stuck(call) else "andamento"
    if not call.duration:
        return ""
    ended = call.ended_at or call.started_at
    if call.record_url:
        return "recente" if ended > now_br() - RECORD_FRESH else "pronta"
    return "espera" if ended > now_br() - SYNC_OVERLAP else "sem"


def result_label(call: V2Call) -> str:
    if is_stuck(call):
        return "Sem retorno da API4COM"
    if call.status in OPEN:
        return {"discando": "Abrindo o Webphone", "chamando": "Chamando", "falando": "Em ligação"}[call.status]
    if call.status == "falhou":
        return "Não completou"
    if call.answered:
        return "Atendida"
    return CAUSES.get(call.cause, "Não atendida") if call.cause != "NORMAL_CLEARING" else "Não atendida"


def of_lead(lead: V2Lead) -> list[V2Call]:
    return (V2Call.query.filter(V2Call.lead_id == lead.id, V2Call.status != "falhou")
            .order_by(V2Call.started_at.desc(), V2Call.id.desc()).all())


def of_activities(calls: list[V2Call], activities) -> dict[int, list[V2Call]]:
    """Ligações de cada atividade concluída, da mais antiga para a mais nova (2.0.0-alfa.118): as do botão Ligar já têm a
    atividade; a discada direto no Webphone fica na primeira atividade de ligação que a mesma pessoa concluiu depois
    dela, no mesmo dia. Calculado na hora: a do Webphone pode chegar depois de a atividade ser concluída."""
    from .atividades import HAS_CALL

    done = sorted((a for a in activities if a.done and not a.cancelled and a.done_at), key=lambda a: a.done_at)
    found: dict[int, list[V2Call]] = {}
    for call in sorted(calls, key=lambda c: (c.started_at, c.id)):
        if call.status != "encerrada":
            continue
        owner = call.activity_id
        if owner is None:
            owner = next((a.id for a in done if a.type in HAS_CALL and a.done_by == call.user_id
                          and a.done_at >= call.started_at and a.done_at.date() == call.started_at.date()), None)
        if owner is not None:
            found.setdefault(owner, []).append(call)
    return found


def of_qualification(lead: V2Lead, activity_ids: set[int]) -> V2Call | None:
    """Ligação em que a qualificação foi feita (2.0.0-alfa.90): a atendida da mesma atividade; sem ela, a última
    atendida no dia, antes de salvar as respostas. Sem uma dessas, nenhuma (não adivinha)."""
    data = lead.fields()
    try:
        saved = datetime.strptime(data.get("qual_at") or "", "%Y-%m-%dT%H:%M") + timedelta(minutes=1)
    except ValueError:
        return None
    calls = [c for c in of_lead(lead) if c.answered and c.started_at <= saved]  # da mais nova para a mais antiga
    same = [c for c in calls if c.activity_id and c.activity_id in activity_ids]
    day = [c for c in calls if c.started_at.date() == saved.date()]
    return next(iter(same or day), None)


@dataclass
class Row:
    """Números de uma pessoa no período. Contam as ligações feitas; as recebidas entram à parte."""
    user_id: int
    made: int = 0
    answered: int = 0
    talk: int = 0
    received: int = 0
    leads: int = 0

    @property
    def rate(self) -> int:
        return round(self.answered * 100 / self.made) if self.made else 0

    @property
    def average(self) -> int:
        return round(self.talk / self.answered) if self.answered else 0


def _period(start: date, end: date):
    return (V2Call.status == "encerrada", V2Call.started_at >= datetime.combine(start, time.min),
            V2Call.started_at < datetime.combine(end + timedelta(days=1), time.min))


def numbers(start: date, end: date, user_id: int | None) -> list[Row]:
    query = (db.session.query(V2Call.user_id, V2Call.direction, V2Call.answered, func.count(V2Call.id),
                              func.coalesce(func.sum(V2Call.duration), 0))
             .filter(*_period(start, end)).group_by(V2Call.user_id, V2Call.direction, V2Call.answered))
    leads = (db.session.query(V2Call.user_id, func.count(func.distinct(V2Call.lead_id)))
             .filter(*_period(start, end), V2Call.direction == "saida").group_by(V2Call.user_id))
    if user_id:
        query, leads = query.filter(V2Call.user_id == user_id), leads.filter(V2Call.user_id == user_id)
    rows: dict[int, Row] = {}
    for owner, direction, answered, count, seconds in query:
        row = rows.setdefault(owner, Row(owner))
        if direction == "entrada":
            row.received += count
            continue
        row.made += count
        if answered:
            row.answered += count
            row.talk += int(seconds)
    for owner, count in leads:
        if owner in rows:
            rows[owner].leads = count
    return sorted(rows.values(), key=lambda r: (-r.made, r.user_id))


def total(rows: list[Row]) -> Row:
    return Row(0, *(sum(getattr(r, f) for r in rows) for f in ("made", "answered", "talk", "received", "leads")))


def listed(start: date, end: date, user_id: int | None, limit: int = 200) -> list[V2Call]:
    query = V2Call.query.filter(*_period(start, end))
    if user_id:
        query = query.filter(V2Call.user_id == user_id)
    return query.order_by(V2Call.started_at.desc(), V2Call.id.desc()).limit(limit).all()


def loose(user_id: int | None, limit: int = 1000) -> list[V2Call]:
    """Ligações sem lead: da pessoa, ou do time inteiro (user_id vazio)."""
    query = V2Call.query.filter(V2Call.lead_id.is_(None), V2Call.status == "encerrada", V2Call.hidden.is_(False))
    if user_id:
        query = query.filter(V2Call.user_id == user_id)
    return query.order_by(V2Call.started_at.desc()).limit(limit).all()

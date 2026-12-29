"""Espelho das atividades do Pipedrive.

As mensagens chegam pelo webhook (formatos v1 e v2 do Pipedrive) ou pela API
(importação de histórico e conferência diária). Tudo passa pelas mesmas funções
de "upsert", então importar de novo nunca duplica.

Regras:
- A ligação é reconhecida pelo tipo da atividade (configurável) ou pelo título.
- O resultado sai do título escrito pela API4COM ("... não atendida - Ocupado").
- Só atividades concluídas (done) contam como contato realizado.
- Com o telefone da pessoa, a atividade também entra nas bases (tabela Activity),
  e passa a contar no "% da base trabalhada".
"""

import hashlib
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from .models import (
    CHANNELS,
    NOT_A_CALL,
    PIPEDRIVE_UPLOAD_PREFIX,
    Activity,
    ActivityUpload,
    AppSetting,
    CallTitleRule,
    Contact,
    DealOwnerChange,
    DealStageChange,
    DealStatusChange,
    PipedriveActivity,
    PipedriveActivityType,
    PipedriveDeal,
    PipedriveEvent,
    PipedrivePerson,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    clear_request_cache,
    request_cache,
    db,
    utcnow,
)
from .normalize import BRASILIA_OFFSET, normalize_email, normalize_phones

DEFAULT_TITLE_RULES = [
    ("não atendida", "nao_atendida", 10),
    ("atendida", "atendida", 50),
]

# --------------------------------------------------------------- conversões
# O Pipedrive manda o mesmo campo de jeitos diferentes conforme a versão:
# texto, número ou objeto {"value": ...}; ids como número ou texto.


def _scalar(value):
    if isinstance(value, dict):
        return value.get("value", value.get("id"))
    return value


def _int(value):
    value = _scalar(value)
    if value in (None, "", False):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float(value) -> float | None:
    value = _scalar(value)
    if value in (None, "", False):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _bool(value) -> bool:
    value = _scalar(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "sim")
    return bool(value)


def parse_datetime(value) -> datetime | None:
    """'2026-11-03 14:31:22', '2026-11-03T14:31:22Z' ou com fuso -> UTC sem fuso."""
    value = _scalar(value)
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def parse_duration(value) -> int | None:
    """'00:05' (HH:MM), '00:05:30', 'PT5M30S' ou segundos -> segundos."""
    value = _scalar(value)
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    match = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", text)
    if match:
        hours, minutes, seconds = (int(g or 0) for g in match.groups())
        return hours * 3600 + minutes * 60 + seconds
    match = re.fullmatch(r"P(?:T)?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text.upper())
    if match and any(match.groups()):
        hours, minutes, seconds = (int(g or 0) for g in match.groups())
        return hours * 3600 + minutes * 60 + seconds
    return None


DURATION_FORMATS = {
    "hhmm": "HH:MM (padrão do Pipedrive: 00:05 = 5 minutos)",
    "mmss": "MM:SS (00:05 = 5 segundos)",
}
DURATION_WORDS = r"(?:dura[cç][aã]o|tempo|conversa|falado|chamada|liga[cç][aã]o)"
NOTE_CLOCK = re.compile(DURATION_WORDS + r"[^0-9]{0,30}?(\d{1,2}:\d{2}(?::\d{2})?)", re.IGNORECASE)
NOTE_UNITS = re.compile(
    DURATION_WORDS + r"[^0-9]{0,30}?(?=\d)(?:(\d+)\s*h(?:oras?|rs?)?\s*)?(?:(\d+)\s*m(?:in(?:utos?)?)?\s*(?:e\s*)?)?"
    r"(?:(\d+)\s*s(?:eg(?:undos?)?)?)?\b", re.IGNORECASE)


def note_text(data: dict) -> str:
    note = _scalar(data.get("note")) or ""
    if not isinstance(note, str):
        return ""
    text = re.sub(r"<[^>]+>", " ", note).replace("&nbsp;", " ")
    return " ".join(text.split())


def note_duration(text: str) -> str | None:
    """Duração escrita na nota pela integração de telefonia, como "H:MM:SS" (None se não houver)."""
    if not text:
        return None
    match = NOTE_CLOCK.search(text)
    if match:
        parts = [int(p) for p in match.group(1).split(":")]
        hours, minutes, seconds = (parts if len(parts) == 3 else [0, *parts])  # na nota, "02:35" = min:seg
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    for match in NOTE_UNITS.finditer(text):
        hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
        if any(match.groups()):
            total = hours * 3600 + minutes * 60 + seconds
            return f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}"
    return None


def raw_duration(data: dict) -> str | None:
    """Duração como veio: "nota:H:MM:SS" quando a nota traz a duração (com segundos), senão o
    campo duração do Pipedrive (HH:MM, sem segundos)."""
    from_note = note_duration(note_text(data))
    if from_note:
        return f"nota:{from_note}"
    value = _scalar(data.get("duration"))
    return str(value)[:40] if value not in (None, "") else None


def duration_format() -> str:
    value = AppSetting.get("ligacao.formato_duracao", "hhmm")
    return value if value in DURATION_FORMATS else "hhmm"


def read_duration(raw: str | None, fmt: str | None = None) -> int | None:
    """Segundos a partir do valor guardado. Na nota, "01:23" é sempre minutos:segundos."""
    if not raw:
        return None
    if raw.startswith("nota:"):
        try:
            parts = [int(p) for p in raw[5:].split(":")]
        except ValueError:
            return None  # valor estranho guardado: sem duração, mas a tela não pode cair
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        return parts[0] * 60 + parts[1] if len(parts) == 2 else None
    fmt = fmt or duration_format()
    match = re.fullmatch(r"(\d+):(\d{1,2})", raw.strip())
    if match and fmt == "mmss":
        return int(match.group(1)) * 60 + int(match.group(2))
    return parse_duration(raw)


def reread_durations() -> int:
    """Relê a duração de todas as ligações com o formato escolhido."""
    fmt = duration_format()
    count = 0
    # Ligações recebidas antes de o sistema guardar o valor original: refaz a partir dos segundos
    for activity in PipedriveActivity.query.filter(PipedriveActivity.duration_raw.is_(None),
                                                   PipedriveActivity.duration_seconds.isnot(None)):
        hours, rest = divmod(activity.duration_seconds, 3600)
        minutes, seconds = divmod(rest, 60)
        activity.duration_raw = f"{hours:02d}:{minutes:02d}" if not seconds else f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    for activity in PipedriveActivity.query.filter(PipedriveActivity.duration_raw.isnot(None)):
        seconds = read_duration(activity.duration_raw, fmt)
        if seconds != activity.duration_seconds:
            activity.duration_seconds = seconds
            count += 1
    db.session.commit()
    return count


def _occurred_at(data: dict) -> datetime | None:
    """Quando a ligação aconteceu (UTC): data/hora da atividade, ou quando foi concluída/criada."""
    due_date = _scalar(data.get("due_date"))
    due_time = _scalar(data.get("due_time"))
    if due_date and due_time:
        parsed = parse_datetime(f"{due_date} {str(due_time)[:8]}")
        if parsed:
            # Tarefa concluída em outro dia (atrasada ou adiantada): vale o dia em que foi feita, não o
            # agendado. Assim concluir tarefas antigas não muda dias e meses que já passaram.
            done_at = parse_datetime(data.get("marked_as_done_time")) if _bool(data.get("done")) else None
            if done_at and to_brasilia(done_at).date() != to_brasilia(parsed).date():
                return done_at
            return parsed
    for key in ("marked_as_done_time", "add_time"):
        parsed = parse_datetime(data.get(key))
        if parsed:
            return parsed
    if due_date:
        return parse_datetime(f"{due_date} 00:00:00")
    return None


def to_brasilia(value: datetime | None) -> datetime | None:
    return value + BRASILIA_OFFSET if value else None


def brasilia_day_range_utc(start: date, end: date) -> tuple[datetime, datetime]:
    """Dias no horário de Brasília -> intervalo [início, fim) em UTC."""
    begin = datetime.combine(start, datetime.min.time()) - BRASILIA_OFFSET
    finish = datetime.combine(end + timedelta(days=1), datetime.min.time()) - BRASILIA_OFFSET
    return begin, finish


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


# ---------------------------------------------------------------- mensagens

@dataclass
class ParsedEvent:
    version: str
    action: str  # create | change | delete
    entity: str
    entity_id: int | None
    data: dict | None
    previous: dict | None
    uid: str
    actor: int | None = None  # usuário do Pipedrive que fez a alteração


V1_ACTIONS = {"added": "create", "updated": "change", "deleted": "delete", "merged": "change"}


def parse_event(payload: dict, raw: bytes) -> ParsedEvent:
    meta = payload.get("meta") or {}
    if "entity" in meta:  # webhooks v2
        version = "v2"
        entity = str(meta.get("entity") or "")
        action = str(meta.get("action") or "")
        data = payload.get("data")
        previous = payload.get("previous")
        entity_id = _int(meta.get("entity_id"))
        uid = f"v2:{meta['id']}" if meta.get("id") else None
    else:  # webhooks v1
        version = "v1"
        entity = str(meta.get("object") or "")
        if not entity and isinstance(payload.get("event"), str) and "." in payload["event"]:
            entity = payload["event"].split(".", 1)[1]
        raw_action = str(meta.get("action") or "")
        if not raw_action and isinstance(payload.get("event"), str):
            raw_action = payload["event"].split(".", 1)[0]
        action = V1_ACTIONS.get(raw_action, raw_action)
        data = payload.get("current")
        previous = payload.get("previous")
        entity_id = _int(meta.get("id"))
        uid = None
    if entity_id is None:
        entity_id = _int((data or {}).get("id")) or _int((previous or {}).get("id"))
    if not uid:
        # Reenvio da mesma mensagem tem o mesmo conteúdo: o hash identifica a repetição
        uid = "sha256:" + hashlib.sha256(raw).hexdigest()
    return ParsedEvent(version, action, entity.lower(), entity_id, data or None, previous or None, uid[:80],
                       _int(meta.get("user_id")))


# ----------------------------------------------------------- classificação

def ensure_defaults() -> None:
    if not CallTitleRule.query.first():
        for contains, result, priority in DEFAULT_TITLE_RULES:
            db.session.add(CallTitleRule(contains=contains, result=result, priority=priority))


def _rules() -> list[CallTitleRule]:
    return CallTitleRule.query.order_by(CallTitleRule.priority, CallTitleRule.id).all()


def _normalize(text: str) -> tuple[str, list[int]]:
    """Texto sem acento, minúsculo e com pontuação/espaços repetidos virando um espaço só
    ("NÃO-ATENDIDA", "não  atendida" -> "nao atendida"), e a posição de cada letra no original."""
    out, positions = [], []
    for index, ch in enumerate(text or ""):
        for folded in _fold(ch):
            if not folded.isalnum():
                folded = " "
                if out and out[-1] == " ":
                    continue
            out.append(folded)
            positions.append(index)
    return "".join(out), positions


NEGATIONS = ("nao", "sem", "nunca")
REASON_PREFIXES = ("pelo seguinte motivo", "motivo")


def clean_reason(text: str | None) -> str | None:
    """Tira o texto fixo da telefonia antes do motivo: "Pelo seguinte motivo: Cancelada" -> "Cancelada"."""
    if not text:
        return text
    folded = _normalize(text)[0].strip()
    for prefix in REASON_PREFIXES:
        if folded.startswith(prefix + " ") or folded == prefix:
            rest = text.split(":", 1)[1] if ":" in text else text[len(prefix):]
            rest = rest.strip(" -–—:|,.").strip()
            return (rest[:1].upper() + rest[1:]) if rest else None
    return text
TITLE_REASON = re.compile(r"motivo\s*[:\-–—]\s*(.+?)\s*$", re.IGNORECASE)


def title_reason(subject: str | None) -> str | None:
    """Motivo escrito pela telefonia no título ("... pelo seguinte motivo: Cancelada" -> "Cancelada")."""
    match = TITLE_REASON.search(subject or "")
    if not match:
        return None
    text = match.group(1).strip(" -–—:|,.()[]").strip()
    return (text[:1].upper() + text[1:])[:200] if text else None


NAME_STOPWORDS = {"da", "de", "do", "das", "dos", "e"}


def title_model(subject: str, person_name: str | None = None) -> str:
    """Modelo do título: sem acento e minúsculo, com o nome da pessoa virando {pessoa} e números virando
    {n} ("Ligar para Ana Souza 2" e "Ligar para João 3" -> "ligar para {pessoa} {n}")."""
    names = {t for t in _normalize(person_name or "")[0].split() if len(t) >= 2 and t not in NAME_STOPWORDS}
    out: list[str] = []
    for token in _normalize(subject or "")[0].split():
        if token.isdigit():
            token = "{n}"
        elif token in names:
            token = "{pessoa}"
        if out and token == out[-1] and token.startswith("{"):
            continue  # "Ana Souza" vira um {pessoa} só; "12/11" vira um {n} só
        out.append(token)
    return " ".join(out)


def model_label(model: str) -> str:
    """Modelo para mostrar na tela: {pessoa} -> [pessoa], {n} -> #."""
    return (model or "").replace("{pessoa}", "[pessoa]").replace("{n}", "#")



def classify_title(subject: str, rules, person_name: str | None = None) -> tuple[str | None, str | None]:
    """(resultado, motivo) pelo título; (None, None) se nenhuma regra bate.

    Uma regra de "atendida" com negação logo antes ("não foi atendida") vale como não atendida.
    Uma correção (regra exata) vale para o título igual ou para o mesmo modelo de título.
    """
    text, positions = _normalize(subject)
    model = None
    for rule in rules:
        if getattr(rule, "exact", False):
            if model is None:
                model = title_model(subject, person_name)
            wanted = rule.contains if "{" in rule.contains else _normalize(rule.contains)[0].strip()
            if wanted and (text.strip() == wanted or model == wanted):
                # a correção define o resultado; o motivo escrito no título continua valendo
                return rule.result, title_reason(subject) if rule.result == "nao_atendida" else None
            continue
        needle = _normalize(rule.contains)[0].strip()
        if not needle:
            continue
        position = f" {text} ".find(f" {needle}")
        if position < 0:
            position = text.find(needle)
            if position < 0:
                continue
        result = rule.result
        if result == "atendida":
            before = text[:position].split()[-3:]
            if any(word in NEGATIONS for word in before):
                result = "nao_atendida"
        reason = None
        if result == "nao_atendida":
            # o motivo é o que vem depois do texto da regra: "Não atendida - Ocupado" -> "Ocupado"
            end = position + len(needle)
            tail = subject[positions[end]:] if end < len(positions) else ""
            tail = clean_reason(tail.strip(" -–—:|,.()[]").strip())
            reason = (tail[:1].upper() + tail[1:])[:200] if tail else None
            reason = reason or title_reason(subject)
            if not reason and "atendida" not in needle:
                # regra específica ("caixa postal", "fora de serviço") sem texto depois: a própria regra é o motivo
                label = rule.contains.strip()
                reason = (label[:1].upper() + label[1:].lower())[:200]
        return result, reason
    return None, None


def _default_channel(type_key: str) -> str | None:
    key = (type_key or "").lower()
    if key == "call" or "liga" in key or "call" in key:
        return "ligacao"
    if "whats" in key:
        return "whatsapp"
    if "mail" in key:
        return "email"
    return None


def _activity_type(key: str | None) -> PipedriveActivityType | None:
    if not key:
        return None
    activity_type = db.session.get(PipedriveActivityType, key)
    if activity_type is None:
        activity_type = PipedriveActivityType(key=key, name=key, channel=_default_channel(key))
        db.session.add(activity_type)
        db.session.flush()
    return activity_type


TOUCH_PREFIX_KEY = "toques.prefixo"
MEETING_TYPE = "reuniao"  # tipo de atividade marcado como reunião (não é canal de contato)


def touch_prefix() -> str | None:
    """Prefixo dos títulos de toque da cadência ("T" -> T1, T2…). Vazio desliga."""
    value = AppSetting.get(TOUCH_PREFIX_KEY, "T")
    return None if value == "-" else value


def touch_number(subject: str, prefix: str | None = None) -> int | None:
    """"T1", "t2 - Fulano", "T 3", "T-4" -> 1, 2, 3, 4; o resto -> None."""
    prefix = touch_prefix() if prefix is None else prefix
    if not prefix:
        return None
    text = _normalize(subject or "")[0].strip()
    match = re.match(rf"{re.escape(_normalize(prefix)[0].strip())}\s?(\d{{1,2}})(?!\d)", text)
    return int(match.group(1)) if match else None


ANSWERED_SECONDS_KEY = "ligacao.atendida_segundos"
DEFAULT_ANSWERED_SECONDS = 60


def _seconds_label(seconds: int) -> str:
    minutes, rest = divmod(int(seconds), 60)
    if minutes and not rest:
        return f"{minutes} min"
    return f"{minutes}min {rest}s" if minutes else f"{rest}s"


def answered_seconds() -> int:
    """Limite de atendida (0 = vale só o título): com a duração conhecida, ligação com pelo menos esse tempo
    falado conta como atendida, e "atendida" com menos que isso conta como não atendida."""
    try:
        return max(int(AppSetting.get(ANSWERED_SECONDS_KEY, DEFAULT_ANSWERED_SECONDS)), 0)
    except (TypeError, ValueError):
        return DEFAULT_ANSWERED_SECONDS


def _person_name(person_id: int | None, names: dict | None) -> str | None:
    if not person_id:
        return None
    if names is not None:
        return names.get(person_id)
    person = db.session.get(PipedrivePerson, person_id)
    return person.name if person else None


def resolve(activity: PipedriveActivity, rules=None, prefix: str | None = None, threshold: int | None = None,
            names: dict | None = None) -> None:
    """Define canal, resultado e motivo da atividade a partir do tipo, do título e da duração."""
    rules = _rules() if rules is None else rules
    activity_type = _activity_type(activity.type)
    channel = activity_type.channel if activity_type else None
    activity.touch_number = touch_number(activity.subject or "", prefix)
    if channel == MEETING_TYPE:
        activity.channel, activity.result, activity.reason = MEETING_TYPE, None, None
        return
    if activity.touch_number:
        # Toque da cadência: o resultado vem da ligação da API4COM registrada depois. Toque de ligação
        # não conta como ligação (a API4COM já registra a ligação); WhatsApp/e-mail contam no seu canal.
        activity.channel = channel if channel in ("whatsapp", "email") else None
        activity.result = activity.reason = None
        return
    result, reason = classify_title(activity.subject or "", rules, _person_name(activity.person_id, names))
    if result == NOT_A_CALL:
        # "Enviar mensagem", "follow"…: não entra nas ligações; WhatsApp/e-mail seguem contando no canal
        activity.channel = channel if channel in ("whatsapp", "email") else None
        activity.result = activity.reason = None
        return
    if channel is None and result is not None:
        channel = "ligacao"  # tipo não mapeado, mas o título é de ligação da API4COM
    activity.channel = channel
    if channel == "ligacao":
        activity.result = result or "sem_classificacao"
        activity.reason = reason
        limit = answered_seconds() if threshold is None else threshold
        seconds = activity.duration_seconds
        from_note = (activity.duration_raw or "").startswith("nota:")
        # "00:00" no campo do Pipedrive costuma ser "não preenchido": só vale zero quando veio da nota
        known = seconds is not None and (seconds > 0 or from_note)
        # A nota (e o campo lido como MM:SS) traz os segundos. O campo em HH:MM vem em minutos inteiros,
        # possivelmente arredondados para cima: "00:01" pode ser 5 segundos. Só promove com folga de 1 min.
        precise = from_note or duration_format() == "mmss"
        enough = known and seconds >= (limit if precise else limit + 59)
        if limit and known:
            if enough and activity.result != "atendida" and not activity.reason:
                # Falou com alguém e o título não diz o contrário ("Ligação não atendida" sem motivo, ou título
                # desconhecido). Motivo explícito (caixa postal, ocupado, cancelada…) vale mais que a duração:
                # caixa postal longa não é conversa.
                activity.result, activity.reason = "atendida", None
            elif seconds < limit and activity.result == "atendida":
                # "atendida" de poucos segundos (caixa postal, desligou na cara): não é conversa
                activity.result = "nao_atendida"
                # um motivo só para o relatório (a duração de cada uma fica na coluna Duração)
                activity.reason = f"Atendida por menos de {_seconds_label(limit)}"
    else:
        activity.result = None
        activity.reason = None


def reclassify_all(subjects=None) -> int:
    """Reaplica tipos e regras no espelho (todo, ou só nas atividades com esses títulos) e devolve
    quantas mudaram. Só refaz a contagem nas bases das atividades que mudaram de canal."""
    rules = _rules()
    prefix = touch_prefix()
    threshold = answered_seconds()
    names = dict(db.session.execute(select(PipedrivePerson.id, PipedrivePerson.name)).all())
    query = PipedriveActivity.query
    if subjects is not None:
        query = query.filter(PipedriveActivity.subject.in_(list(subjects) or [""]))
    changed = 0
    for activity in query.yield_per(1000):
        before = (activity.channel, activity.result, activity.reason, activity.touch_number)
        resolve(activity, rules, prefix, threshold, names)
        if (activity.channel, activity.result, activity.reason, activity.touch_number) != before:
            changed += 1
            if activity.channel != before[0]:
                sync_base_activity(activity)
            if subjects is not None:
                mark_redials(activity.owner_id, activity.person_id, activity.occurred_at)
    if subjects is None:
        changed += mark_redials_range()
    db.session.commit()
    return changed


# -------------------------------------------------------------- rediscagem

REDIAL_WINDOW = timedelta(minutes=2)


def _flag_redials(calls: list, only=None) -> list:
    """Recebe as ligações de um SDR para uma pessoa, em ordem, e marca as rediscagens: tentativa não
    atendida seguida de outra ligação em até 2 min. Devolve as que mudaram."""
    changed = []
    for index, call in enumerate(calls):
        if only is not None and not only(call):
            continue
        following = calls[index + 1] if index + 1 < len(calls) else None
        flag = bool(following and call.result != "atendida"
                    and following.occurred_at - call.occurred_at <= REDIAL_WINDOW)
        if bool(call.redial) != flag:
            call.redial = flag
            changed.append(call)
    return changed


def _calls_of(owner_id: int, person_id: int):
    return PipedriveActivity.query.filter(
        PipedriveActivity.owner_id == owner_id, PipedriveActivity.person_id == person_id,
        PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
        PipedriveActivity.occurred_at.isnot(None))


def mark_redials(owner_id: int | None, person_id: int | None, around: datetime | None) -> None:
    """Refaz a marcação de rediscagem das ligações do SDR para a pessoa perto de um horário
    (chamado a cada atividade recebida: a ligação seguinte pode chegar antes ou depois)."""
    if not (owner_id and person_id and around):
        return
    margin = timedelta(hours=1)
    calls = (_calls_of(owner_id, person_id)
             .filter(PipedriveActivity.occurred_at >= around - margin, PipedriveActivity.occurred_at <= around + margin)
             .order_by(PipedriveActivity.occurred_at, PipedriveActivity.id).all())
    for call in _flag_redials(calls, lambda c: abs(c.occurred_at - around) <= timedelta(minutes=10)):
        sync_base_activity(call)


def mark_redials_range(begin: datetime | None = None, finish: datetime | None = None) -> int:
    """Refaz a marcação de rediscagem de todas as ligações (ou das do intervalo, em UTC)."""
    changed = 0
    # o que deixou de ser ligação concluída não é rediscagem
    stale = PipedriveActivity.query.filter(PipedriveActivity.redial.is_(True), db.or_(
        PipedriveActivity.channel.is_(None), PipedriveActivity.channel != "ligacao",
        PipedriveActivity.done.is_(False), PipedriveActivity.person_id.is_(None),
        PipedriveActivity.owner_id.is_(None), PipedriveActivity.occurred_at.is_(None)))
    for activity in stale:
        activity.redial = False
        changed += 1
    query = select(PipedriveActivity).where(
        PipedriveActivity.channel == "ligacao", PipedriveActivity.done.is_(True),
        PipedriveActivity.owner_id.isnot(None), PipedriveActivity.person_id.isnot(None),
        PipedriveActivity.occurred_at.isnot(None))
    if begin is not None:
        query = query.where(PipedriveActivity.occurred_at >= begin - REDIAL_WINDOW)
    if finish is not None:
        query = query.where(PipedriveActivity.occurred_at < finish + REDIAL_WINDOW)
    query = query.order_by(PipedriveActivity.owner_id, PipedriveActivity.person_id,
                           PipedriveActivity.occurred_at, PipedriveActivity.id)

    def inside(call) -> bool:
        return (begin is None or call.occurred_at >= begin) and (finish is None or call.occurred_at < finish)

    group, key = [], None
    for call in db.session.scalars(query):
        if (call.owner_id, call.person_id) != key:
            for item in _flag_redials(group, inside):
                sync_base_activity(item)
                changed += 1
            group, key = [], (call.owner_id, call.person_id)
        group.append(call)
    for item in _flag_redials(group, inside):
        sync_base_activity(item)
        changed += 1
    return changed


# ------------------------------------------------------------------ upserts

def upsert_user(data: dict) -> None:
    user_id = _int(data.get("id"))
    if not user_id:
        return
    user = db.session.get(PipedriveUser, user_id) or PipedriveUser(id=user_id)
    user.name = (_scalar(data.get("name")) or user.name or "")[:255] or None
    user.email = (_scalar(data.get("email")) or user.email or "")[:255] or None
    db.session.add(user)


def _remember_owner(owner_id: int | None, name) -> None:
    name = _scalar(name)
    if owner_id and name:
        user = db.session.get(PipedriveUser, owner_id) or PipedriveUser(id=owner_id)
        user.name = str(name)[:255]
        db.session.add(user)


def _values(raw) -> list[str]:
    """Telefones/e-mails do Pipedrive: lista de {value}, lista de textos ou texto."""
    if raw is None:
        return []
    if isinstance(raw, (str, int)):
        raw = [raw]
    values = []
    for item in raw:
        value = _scalar(item) if isinstance(item, dict) else item
        if value not in (None, ""):
            values.append(str(value))
    return values


def _phones(data: dict) -> list[str]:
    """Telefones da pessoa, sem repetir. Um campo pode ter mais de um número."""
    return list(dict.fromkeys(p for raw in _values(data.get("phones", data.get("phone"))) for p in normalize_phones(raw)))


def upsert_person(data: dict) -> PipedrivePerson | None:
    person_id = _int(data.get("id"))
    if not person_id:
        return None
    phones = _phones(data)
    emails = []
    for raw in _values(data.get("emails", data.get("email"))):
        email = normalize_email(raw)
        if email and email not in emails:
            emails.append(email)
    person = db.session.get(PipedrivePerson, person_id) or PipedrivePerson(id=person_id)
    person.name = (_scalar(data.get("name")) or person.name or "")[:255] or None
    person.phones = ",".join(phones)
    person.emails = ",".join(emails)
    db.session.add(person)
    db.session.flush()
    for activity in PipedriveActivity.query.filter_by(person_id=person_id):
        sync_base_activity(activity)
    return person


def upsert_activity(data: dict, rules=None, redials: bool = True) -> PipedriveActivity | None:
    activity_id = _int(data.get("id"))
    if not activity_id:
        return None
    activity = db.session.get(PipedriveActivity, activity_id) or PipedriveActivity(id=activity_id)
    activity.subject = (_scalar(data.get("subject")) or "")[:500]
    activity.type = (_scalar(data.get("type")) or None)
    activity.owner_id = _int(data.get("owner_id")) or _int(data.get("user_id")) or _int(data.get("assigned_to_user_id"))
    activity.person_id = _int(data.get("person_id"))
    activity.deal_id = _int(data.get("deal_id"))
    activity.org_id = _int(data.get("org_id"))
    activity.done = _bool(data.get("done"))
    activity.occurred_at = _occurred_at(data)
    # Mensagens do webhook nem sempre trazem a nota (onde está a duração com segundos) nem a duração:
    # o que não veio não apaga o que já se sabia
    new_raw = raw_duration(data)
    keep_note = activity.duration_raw and activity.duration_raw.startswith("nota:") and "note" not in data
    if new_raw and not keep_note:
        activity.duration_raw = new_raw
    elif "duration" in data and "note" in data and not new_raw:
        activity.duration_raw = None
    if "note" in data:
        activity.note_excerpt = note_text(data)[:255] or None
    activity.duration_seconds = read_duration(activity.duration_raw)
    activity.add_time = parse_datetime(data.get("add_time"))
    activity.update_time = parse_datetime(data.get("update_time"))
    _remember_owner(activity.owner_id, data.get("owner_name") or data.get("user_name"))
    if activity.type:
        activity_type = _activity_type(activity.type)
        type_name = _scalar(data.get("type_name"))
        if type_name and activity_type.name == activity_type.key:
            activity_type.name = str(type_name)[:120]
    resolve(activity, rules)
    if activity.redial and not (activity.channel == "ligacao" and activity.done):
        activity.redial = False
    db.session.add(activity)
    db.session.flush()
    if redials:  # na importação em lote, a marcação é feita uma vez no fim (mark_redials_range)
        mark_redials(activity.owner_id, activity.person_id, activity.occurred_at)
    sync_base_activity(activity)
    return activity


def delete_activity(activity_id: int | None) -> None:
    if not activity_id:
        return
    Activity.query.filter_by(pd_activity_id=activity_id).delete()
    activity = db.session.get(PipedriveActivity, activity_id)
    if activity:
        neighbors = (activity.owner_id, activity.person_id, activity.occurred_at)
        db.session.delete(activity)
        db.session.flush()
        mark_redials(*neighbors)  # a ligação anterior pode ter deixado de ser rediscagem


# ------------------------------------------------------------------ negócios

def _deal_owner(data: dict) -> int | None:
    return _int(data.get("owner_id")) or _int(data.get("user_id"))


def record_stage_change(deal_id: int, from_stage: int | None, to_stage: int, changed_at: datetime,
                        owner_id: int | None, moved_by: int | None = None) -> None:
    """Grava a mudança de etapa (uma vez só: reenvio do mesmo evento não duplica).
    Mudança de funil também é mudança de etapa: as etapas de cada funil têm ids próprios."""
    exists = DealStageChange.query.filter_by(deal_id=deal_id, to_stage_id=to_stage, changed_at=changed_at).first()
    if exists is None:
        db.session.add(DealStageChange(deal_id=deal_id, from_stage_id=from_stage, to_stage_id=to_stage,
                                       changed_at=changed_at, owner_id=owner_id, moved_by=moved_by))
    elif moved_by and not exists.moved_by:
        exists.moved_by = moved_by


def record_owner_change(deal_id: int, from_owner: int | None, to_owner: int | None, changed_at: datetime,
                        pipeline_id: int | None) -> None:
    exists = DealOwnerChange.query.filter_by(deal_id=deal_id, to_owner_id=to_owner, changed_at=changed_at).first()
    if exists is None:
        db.session.add(DealOwnerChange(deal_id=deal_id, from_owner_id=from_owner, to_owner_id=to_owner,
                                       changed_at=changed_at, pipeline_id=pipeline_id))


def record_status_change(deal_id: int, status: str, changed_at: datetime, pipeline_id: int | None,
                         stage_id: int | None, owner_id: int | None) -> None:
    exists = DealStatusChange.query.filter_by(deal_id=deal_id, status=status, changed_at=changed_at).first()
    if exists is None:
        db.session.add(DealStatusChange(deal_id=deal_id, status=status, changed_at=changed_at,
                                        pipeline_id=pipeline_id, stage_id=stage_id, owner_id=owner_id))


def _status_time(deal: PipedriveDeal) -> datetime | None:
    if deal.status == "won":
        return deal.won_time or deal.update_time
    if deal.status == "lost":
        return deal.lost_time or deal.update_time
    return deal.update_time


def upsert_deal(data: dict, previous: dict | None = None, created: bool = False,
                actor: int | None = None) -> PipedriveDeal | None:
    """Atualiza o negócio e registra as mudanças de etapa, de funil e de status.

    Negócio que o sistema ainda não conhecia (importação ou primeiro webhook de alteração) entra
    com o que o Pipedrive informa: a etapa atual na data da última mudança de etapa e, se fechado,
    a data do ganho/perda. O histórico exato vem depois, por fetch_deal_history. Negócio criado
    com o webhook ligado (created=True) já nasce com o histórico completo.
    """
    deal_id = _int(data.get("id"))
    if not deal_id:
        return None
    deal = db.session.get(PipedriveDeal, deal_id)
    is_new = deal is None
    old_stage = None if is_new else deal.stage_id
    old_pipeline = None if is_new else deal.pipeline_id
    old_status = None if is_new else deal.status
    old_owner = None if is_new else deal.owner_id
    if is_new:
        deal = PipedriveDeal(id=deal_id)
        if previous and _int(previous.get("stage_id")):
            old_stage = _int(previous.get("stage_id"))
        if created:
            deal.history_at = utcnow()
    deal.title = (_scalar(data.get("title")) or deal.title or "")[:500]
    deal.pipeline_id = _int(data.get("pipeline_id")) or deal.pipeline_id
    deal.stage_id = _int(data.get("stage_id")) or deal.stage_id
    deal.owner_id = _deal_owner(data) or deal.owner_id
    deal.person_id = _int(data.get("person_id"))
    deal.status = (_scalar(data.get("status")) or deal.status or "open")[:20]
    deal.add_time = parse_datetime(data.get("add_time")) or deal.add_time
    deal.update_time = parse_datetime(data.get("update_time")) or deal.update_time
    deal.stage_change_time = parse_datetime(data.get("stage_change_time")) or deal.stage_change_time
    deal.won_time = parse_datetime(data.get("won_time"))
    deal.lost_time = parse_datetime(data.get("lost_time"))
    deal.lost_reason = (_scalar(data.get("lost_reason")) or "")[:255] or None
    deal.origin = (_scalar(data.get("origin")) or deal.origin or "")[:40] or None
    deal.value = _float(data.get("value"))
    deal.currency = (_scalar(data.get("currency")) or deal.currency or "")[:8] or None
    owner = data.get("owner_id") if isinstance(data.get("owner_id"), dict) else data.get("user_id")
    _remember_owner(deal.owner_id, data.get("owner_name") or (owner.get("name") if isinstance(owner, dict) else None))
    db.session.add(deal)
    if deal.stage_id and (is_new or deal.stage_id != old_stage):
        if is_new and old_stage is None:
            changed_at = deal.stage_change_time or deal.add_time
        else:
            changed_at = deal.stage_change_time or deal.update_time
        # dono no momento da mudança: se o dono trocou junto (ex.: passou para o closer), vale o anterior
        record_stage_change(deal_id, old_stage, deal.stage_id, changed_at or utcnow(), old_owner or deal.owner_id,
                            moved_by=actor)
    if deal.owner_id and (created or (not is_new and deal.owner_id != old_owner)):
        # lead passado a alguém (ou criado já com dono)
        when = (deal.add_time if created else deal.update_time) or utcnow()
        record_owner_change(deal_id, None if created else old_owner, deal.owner_id, when, deal.pipeline_id)
    if deal.status != old_status and (deal.status in ("won", "lost") or not is_new):
        # Ganho/perda conta no funil em que o negócio estava antes desta alteração
        record_status_change(deal_id, deal.status, _status_time(deal) or utcnow(),
                             old_pipeline or deal.pipeline_id, old_stage if old_pipeline else deal.stage_id,
                             old_owner or deal.owner_id)
    db.session.flush()
    return deal


def delete_deal(deal_id: int | None) -> None:
    if not deal_id:
        return
    DealStageChange.query.filter_by(deal_id=deal_id).delete()
    DealStatusChange.query.filter_by(deal_id=deal_id).delete()
    DealOwnerChange.query.filter_by(deal_id=deal_id).delete()
    deal = db.session.get(PipedriveDeal, deal_id)
    if deal:
        db.session.delete(deal)


def upsert_pipeline(data: dict) -> None:
    pipeline_id = _int(data.get("id"))
    if pipeline_id:
        pipeline = db.session.get(PipedrivePipeline, pipeline_id) or PipedrivePipeline(id=pipeline_id)
        pipeline.name = (_scalar(data.get("name")) or pipeline.name or "")[:255]
        db.session.add(pipeline)


def upsert_stage(data: dict) -> None:
    stage_id = _int(data.get("id"))
    if stage_id:
        stage = db.session.get(PipedriveStage, stage_id) or PipedriveStage(id=stage_id)
        stage.pipeline_id = _int(data.get("pipeline_id")) or stage.pipeline_id
        stage.name = (_scalar(data.get("name")) or stage.name or "")[:255]
        stage.order_nr = _int(data.get("order_nr")) or 0
        db.session.add(stage)


# Etapas do funil que viram marcos: o admin escolhe na Integração; sem escolha, o sistema
# reconhece pelo nome ("Conectado" e "Reunião agendada").
MILESTONES = {
    "decisor": ("Conversou com o cliente", lambda name: "conect" in name or "decisor" in name),
    "reuniao": ("Reunião agendada", lambda name: "reuni" in name and "agend" in name),
    # meta dos SDRs: reunião que o closer realizou (etapa no funil dos closers)
    "realizada": ("Reunião realizada", lambda name: "realiz" in name),
    # cliente não apareceu: o negócio volta para "Reagendar" no funil de pré-vendas
    "noshow": ("No-show (reagendar)", lambda name: "reagend" in name or "no show" in name or "noshow" in name),
}


def milestone_stage(key: str) -> PipedriveStage | None:
    cache = request_cache("milestones")
    if ("stage", key) not in cache:
        cache[("stage", key)] = _milestone_stage(key)
    return cache[("stage", key)]


def _milestone_stage(key: str) -> PipedriveStage | None:
    saved = AppSetting.get(f"funil.{key}")
    if saved is not None:
        stage = db.session.get(PipedriveStage, _int(saved)) if _int(saved) else None
        if stage or saved == "0":  # "0" = o admin escolheu não contar
            return stage
    matches = MILESTONES[key][1]
    candidates = [s for s in PipedriveStage.query.order_by(PipedriveStage.pipeline_id, PipedriveStage.order_nr)
                  if matches(_fold(s.name or ""))]
    return candidates[0] if candidates else None


def import_pipelines_and_stages() -> None:
    for item in _api_get("/pipelines").get("data") or []:
        upsert_pipeline(item)
    for item in _api_get("/stages").get("data") or []:
        upsert_stage(item)
    db.session.commit()


def import_deals(start: int = 0, budget_seconds: float = 40, since: datetime | None = None) -> dict:
    """Importa os negócios (abertos, ganhos e perdidos), em páginas, do mais recente para o mais antigo.
    Com since, para ao chegar em negócios sem mudança desde então."""
    deadline = time.monotonic() + budget_seconds
    imported = 0
    next_start = start
    while True:
        body = _api_get("/deals", {"status": "all_not_deleted", "start": next_start, "limit": 500,
                                   "sort": "update_time DESC"})
        reached_old = False
        for data in body.get("data") or []:
            updated = parse_datetime(data.get("update_time"))
            if since and updated and updated < since:
                reached_old = True
                break
            upsert_deal(data)
            imported += 1
        db.session.commit()
        pagination = (body.get("additional_data") or {}).get("pagination") or {}
        if reached_old or not pagination.get("more_items_in_collection"):
            return {"deals": imported, "next_deal_start": None}
        next_start = pagination.get("next_start") or next_start + 500
        if time.monotonic() > deadline:
            return {"deals": imported, "next_deal_start": next_start}


# ------------------------------------------------- histórico completo do negócio

HISTORY_FIELDS = ("status", "pipeline_id", "stage_id", "user_id")


def _deal_flow(deal_id: int) -> list[dict]:
    """Alterações do negócio (dealChange) pela API, da mais antiga para a mais nova."""
    changes, start = [], 0
    while True:
        # sem filtro "items": o filtro errado faz o Pipedrive devolver a lista vazia
        body = _api_get(f"/deals/{deal_id}/flow", {"start": start, "limit": 100}, timeout=10)
        for item in body.get("data") or []:
            data = item.get("data") or {}
            if item.get("object") == "dealChange" and data.get("field_key") in HISTORY_FIELDS:
                changes.append(data)
        pagination = (body.get("additional_data") or {}).get("pagination") or {}
        if not pagination.get("more_items_in_collection"):
            break
        start = pagination.get("next_start") or start + 100
    # No mesmo instante: status, depois funil/etapa, depois dono. Assim o ganho conta no funil em que
    # o negócio estava e a passagem para outro funil fica com o dono de antes (o SDR)
    order = {"status": 0, "pipeline_id": 1, "stage_id": 1, "user_id": 2}
    changes.sort(key=lambda c: (parse_datetime(c.get("log_time")) or datetime.min, order[c.get("field_key")]))
    return changes


def rebuild_deal_history(deal: PipedriveDeal, changes: list[dict]) -> None:
    """Refaz as mudanças de etapa e de status do negócio a partir do histórico do Pipedrive.

    Nunca piora o que já se sabia: sem histórico devolvido, mantém o que havia; e o resultado
    sempre termina na etapa e no status atuais do negócio (com as datas que o Pipedrive informa).
    """
    if not changes:  # o Pipedrive não devolveu nada: não apaga o que o sistema já tinha
        deal.history_at = utcnow()
        return

    def first_old(field, current):
        for change in changes:
            if change.get("field_key") == field:
                return change.get("old_value")
        return current

    has_stage_changes = any(c.get("field_key") == "stage_id" for c in changes)
    has_status_changes = any(c.get("field_key") == "status" for c in changes)
    stage = _int(first_old("stage_id", deal.stage_id))
    pipeline = _int(first_old("pipeline_id", deal.pipeline_id))
    owner = _int(first_old("user_id", deal.owner_id))
    DealStageChange.query.filter_by(deal_id=deal.id).delete()
    DealStatusChange.query.filter_by(deal_id=deal.id).delete()
    DealOwnerChange.query.filter_by(deal_id=deal.id).delete()
    db.session.flush()
    started = deal.add_time or utcnow()
    if owner:
        db.session.add(DealOwnerChange(deal_id=deal.id, from_owner_id=None, to_owner_id=owner, changed_at=started,
                                       pipeline_id=pipeline))
    if stage:
        # sem mudança de etapa no histórico, a etapa atual vale desde a última mudança informada
        first_at = started if has_stage_changes else (deal.stage_change_time or started)
        db.session.add(DealStageChange(deal_id=deal.id, from_stage_id=None, to_stage_id=stage,
                                       changed_at=first_at, owner_id=owner))
    for change in changes:
        when = parse_datetime(change.get("log_time")) or started
        field, new = change.get("field_key"), change.get("new_value")
        if field == "user_id":
            if _int(new) and _int(new) != owner:
                db.session.add(DealOwnerChange(deal_id=deal.id, from_owner_id=owner, to_owner_id=_int(new),
                                               changed_at=when, pipeline_id=pipeline))
            owner = _int(new) or owner
        elif field == "pipeline_id":
            pipeline = _int(new) or pipeline
        elif field == "stage_id" and _int(new) and _int(new) != stage:
            db.session.add(DealStageChange(deal_id=deal.id, from_stage_id=stage, to_stage_id=_int(new),
                                           changed_at=when, owner_id=owner, moved_by=_int(change.get("user_id"))))
            stage = _int(new)
        elif field == "status" and new in ("won", "lost", "open"):
            db.session.add(DealStatusChange(deal_id=deal.id, status=new, changed_at=when,
                                            pipeline_id=pipeline, stage_id=stage, owner_id=owner))
    if deal.stage_id and stage != deal.stage_id:  # o histórico não chegou até a etapa atual
        db.session.add(DealStageChange(deal_id=deal.id, from_stage_id=stage, to_stage_id=deal.stage_id,
                                       changed_at=deal.stage_change_time or deal.update_time or utcnow(),
                                       owner_id=deal.owner_id))
    if not has_status_changes and deal.status in ("won", "lost"):
        when = (deal.won_time if deal.status == "won" else deal.lost_time) or deal.update_time or utcnow()
        db.session.add(DealStatusChange(deal_id=deal.id, status=deal.status, changed_at=when,
                                        pipeline_id=deal.pipeline_id, stage_id=deal.stage_id, owner_id=deal.owner_id))
    deal.history_at = utcnow()


REPAIR_KEY = "reparo.historico_negocios.v1"
HISTORY_V2_KEY = "reparo.historico_negocios.v2"  # quem moveu e trocas de dono


def repair_flattened_histories() -> int:
    """Conserta (uma vez) negócios cujo histórico foi refeito com a lista vazia do Pipedrive: a única
    mudança de etapa ficou na data de criação (a reunião "sumia" do mês) e ganhos/perdas se perderam.
    Volta para a aproximação (última mudança de etapa e data do ganho/perda) e marca para buscar de novo."""
    if AppSetting.get(REPAIR_KEY):
        return 0
    repaired = 0
    stage_counts = dict(db.session.query(DealStageChange.deal_id, db.func.count()).group_by(DealStageChange.deal_id))
    with_status = {d for (d,) in db.session.query(DealStatusChange.deal_id).distinct()}
    for deal in PipedriveDeal.query.filter(PipedriveDeal.history_at.isnot(None)):
        if stage_counts.get(deal.id, 0) != 1 or not deal.stage_change_time or not deal.add_time:
            continue
        change = DealStageChange.query.filter_by(deal_id=deal.id).first()
        flattened = change.from_stage_id is None and change.changed_at == deal.add_time
        if not flattened or deal.stage_change_time - deal.add_time < timedelta(minutes=1):
            continue
        change.changed_at = deal.stage_change_time
        if deal.status in ("won", "lost") and deal.id not in with_status:
            when = (deal.won_time if deal.status == "won" else deal.lost_time) or deal.update_time
            if when:
                db.session.add(DealStatusChange(deal_id=deal.id, status=deal.status, changed_at=when,
                                                pipeline_id=deal.pipeline_id, stage_id=deal.stage_id,
                                                owner_id=deal.owner_id))
        deal.history_at = None  # busca o histórico de novo, agora do jeito certo
        repaired += 1
    AppSetting.put(REPAIR_KEY, utcnow().isoformat(timespec="seconds"))
    db.session.commit()
    return repaired


def recalculate(budget_seconds: float = 30) -> dict:
    """Refaz tudo o que alimenta as metas: reaplica tipos e regras nas atividades, conserta históricos
    achatados, apaga mudanças de etapa de negócios que não existem mais no espelho e, com a chave da API,
    busca o histórico exato dos negócios pendentes (até o tempo acabar)."""
    from .alerts import refresh

    result = {"activities": reclassify_all()}
    AppSetting.put(REPAIR_KEY, None)
    result["repaired"] = repair_flattened_histories()
    if not AppSetting.get(HISTORY_V2_KEY):
        # Históricos gravados antes de o sistema guardar quem moveu o negócio e as trocas de dono: busca de novo
        # (em lotes, a cada Recalcular) os negócios mexidos nos últimos 120 dias
        since = utcnow() - timedelta(days=120)
        PipedriveDeal.query.filter(PipedriveDeal.update_time >= since).update({"history_at": None},
                                                                             synchronize_session=False)
        AppSetting.put(HISTORY_V2_KEY, utcnow().isoformat(timespec="seconds"))
    deals = select(PipedriveDeal.id)
    orphans = DealStageChange.query.filter(DealStageChange.deal_id.notin_(deals)).delete(synchronize_session=False)
    orphans += DealStatusChange.query.filter(DealStatusChange.deal_id.notin_(deals)).delete(synchronize_session=False)
    orphans += DealOwnerChange.query.filter(DealOwnerChange.deal_id.notin_(deals)).delete(synchronize_session=False)
    result["orphans"] = orphans
    db.session.commit()
    if api_token():
        result.update(fetch_deal_histories(budget_seconds=budget_seconds))
    else:
        result.update(histories=0, histories_remaining=PipedriveDeal.query.filter(
            PipedriveDeal.history_at.is_(None)).count())
    refresh(force=True)
    return result


def fetch_deal_histories(limit: int = 300, budget_seconds: float = 40) -> dict:
    """Busca o histórico exato dos negócios que só têm a aproximação da importação."""
    deadline = time.monotonic() + budget_seconds
    pending = (PipedriveDeal.query.filter(PipedriveDeal.history_at.is_(None))
               .order_by(PipedriveDeal.update_time.desc().nulls_last(), PipedriveDeal.id.desc()).limit(limit).all())
    fetched = 0
    for deal in pending:
        if time.monotonic() > deadline:
            break
        rebuild_deal_history(deal, _deal_flow(deal.id))
        db.session.commit()
        fetched += 1
    remaining = PipedriveDeal.query.filter(PipedriveDeal.history_at.is_(None)).count()
    return {"histories": fetched, "histories_remaining": remaining}

# ------------------------------------------------------ ligação com as bases

def _pipedrive_upload(channel: str) -> ActivityUpload:
    file_hash = f"{PIPEDRIVE_UPLOAD_PREFIX}{channel}"
    upload = ActivityUpload.query.filter_by(file_hash=file_hash).first()
    if upload is None:
        upload = ActivityUpload(channel=channel, filename="Pipedrive (automático)", file_hash=file_hash)
        db.session.add(upload)
        db.session.flush()
    return upload


_CALL_RECORD = re.compile(r"ligacao (?:para|de|recebida de) [+(]?\d")  # "Ligação para (51) 99999-9999 atendida às…"


def base_channel(activity: PipedriveActivity) -> str | None:
    """Canal em que a atividade conta nas bases. A API4COM às vezes escreve a ligação no próprio toque da cadência ("T1 - Ligação
    1_Ligação para (51)… atendida às…"): não há outra atividade com ela, então o contato foi feito (2.0.0-alfa.210)."""
    if activity.channel is None and activity.touch_number and _CALL_RECORD.search(_normalize(activity.subject or "")[0]):
        return "ligacao"
    return activity.channel


def fix_base_touches() -> int:
    """Conta nas bases os toques já copiados que trazem a ligação no título. Devolve quantos entraram; não faz commit."""
    rows = (PipedriveActivity.query.outerjoin(Activity, Activity.pd_activity_id == PipedriveActivity.id)
            .filter(PipedriveActivity.touch_number.isnot(None), PipedriveActivity.channel.is_(None),
                    PipedriveActivity.done.is_(True), PipedriveActivity.person_id.isnot(None), Activity.id.is_(None)).all())
    return sum(sync_base_activity(a) for a in rows if base_channel(a))


def _base_phone(phones: list[str]) -> str | None:
    """Telefone em que a atividade conta nas bases: com mais de um no cadastro, o que está numa base (2.0.0-alfa.206)."""
    if len(phones) > 1:
        there = {p for (p,) in db.session.query(Contact.phone).filter(Contact.phone.in_(phones))}
        return next((p for p in phones if p in there), phones[0])
    return phones[0] if phones else None


def fix_base_phones() -> int:
    """Pessoa com mais de um telefone: passa as atividades já copiadas para o número que está numa base. Sem isso o contato
    aparecia sem nenhuma abordagem (2.0.0-alfa.206). Devolve quantas mudaram; não faz commit."""
    people = {p.id: p.phone_list for p in PipedrivePerson.query.filter(PipedrivePerson.phones.contains(","))}
    numbers, there, ids = sorted({n for phones in people.values() for n in phones}), set(), sorted(people)
    for i in range(0, len(numbers), 500):
        there.update(p for (p,) in db.session.query(Contact.phone).filter(Contact.phone.in_(numbers[i:i + 500])))
    moved = 0
    for i in range(0, len(ids), 500):
        rows = (db.session.query(Activity, PipedriveActivity.person_id)
                .join(PipedriveActivity, PipedriveActivity.id == Activity.pd_activity_id)
                .filter(PipedriveActivity.person_id.in_(ids[i:i + 500])))
        for row, person_id in rows:
            if row.phone not in there and (phone := next((p for p in people[person_id] if p in there), None)):
                row.phone, row.email = phone, None
                moved += 1
    return moved


def sync_base_activity(activity: PipedriveActivity) -> bool:
    """Mantém a cópia da atividade na tabela das bases (cruzada pelo telefone/e-mail).
    Devolve se ela conta."""
    Activity.query.filter_by(pd_activity_id=activity.id).delete()
    channel = base_channel(activity)
    if (not activity.done or channel not in CHANNELS or not activity.person_id or not activity.occurred_at
            or activity.redial):
        return False
    person = db.session.get(PipedrivePerson, activity.person_id)
    if person is None:
        return False
    phone = _base_phone(person.phone_list)
    email = (person.email_list or [None])[0]
    if not phone and not email:
        return False
    db.session.add(Activity(
        upload_id=_pipedrive_upload(channel).id,
        channel=channel,
        phone=phone,
        email=None if phone else email,
        contact_date=to_brasilia(activity.occurred_at).date(),
        pd_activity_id=activity.id,
    ))
    return True


# ------------------------------------------------------------------ webhook

# Campos que o sistema usa de cada objeto: o log guarda só estes (o JSON inteiro do Pipedrive chega a vários KB, e
# uma edição em massa manda centenas de milhares de mensagens). Os de RELEVANT decidem se uma alteração importa.
KEPT_FIELDS = {
    "activity": {"id", "subject", "type", "type_name", "owner_id", "user_id", "assigned_to_user_id", "owner_name",
                 "user_name", "person_id", "deal_id", "org_id", "done", "due_date", "due_time",
                 "marked_as_done_time", "add_time", "update_time", "duration", "note"},
    "deal": {"id", "title", "pipeline_id", "stage_id", "owner_id", "user_id", "owner_name", "person_id", "status",
             "add_time", "update_time", "stage_change_time", "won_time", "lost_time", "lost_reason", "value",
             "currency", "origin"},
    "person": {"id", "name", "phone", "phones", "email", "emails"},
    "user": {"id", "name", "email"},
    "stage": {"id", "pipeline_id", "name", "order_nr"},
    "pipeline": {"id", "name"},
}
IGNORED_FOR_CHANGE = {"update_time", "add_time", "owner_name", "user_name", "type_name"}
NOTE_LIMIT = 2000  # a nota só serve para achar a duração escrita pela telefonia
SEEN_KEY = "webhook.visto."  # última mensagem de cada objeto, inclusive as descartadas


def _slim(entity: str, data):
    if not isinstance(data, dict):
        return data
    keep = KEPT_FIELDS.get(entity)
    slim = {k: v for k, v in data.items() if keep is None or k in keep}
    if isinstance(slim.get("note"), str):
        slim["note"] = slim["note"][:NOTE_LIMIT]
    if isinstance(slim.get("person_id"), dict):  # v1 manda a pessoa inteira dentro do negócio
        slim["person_id"] = {k: slim["person_id"].get(k) for k in ("value", "name")}
    for key in ("owner_id", "user_id"):
        if isinstance(slim.get(key), dict):
            slim[key] = {k: slim[key].get(k) for k in ("id", "value", "name")}
    return slim


def compact_payload(payload: dict, entity: str) -> dict:
    """A mensagem só com o que o sistema usa, no mesmo formato (dá para reprocessar)."""
    meta = payload.get("meta") or {}
    keep_meta = ("action", "entity", "entity_id", "id", "object", "user_id", "version", "v", "timestamp")
    slim = {"meta": {k: meta[k] for k in keep_meta if k in meta}}
    for key in ("v", "event"):
        if key in payload:
            slim[key] = payload[key]
    for key in ("data", "current", "previous"):
        if key in payload:
            slim[key] = _slim(entity, payload[key])
    return slim


def relevant_change(parsed: ParsedEvent) -> bool:
    """Uma alteração mexeu em algum campo que o sistema usa? Sem "previous" para comparar, considera que sim."""
    if parsed.action != "change" or not parsed.previous or not parsed.data:
        return True
    keep = KEPT_FIELDS.get(parsed.entity)
    if keep is None:
        return True
    for key in keep - IGNORED_FOR_CHANGE:
        if key in parsed.previous and _scalar(parsed.previous.get(key)) != _scalar(parsed.data.get(key)):
            return True
    return False


def handle_webhook(raw: bytes) -> PipedriveEvent:
    """Guarda a mensagem (só os campos usados) e aplica no espelho. Erros ficam registrados no evento.
    Alteração sem efeito (só campos que o sistema não usa) é descartada sem gravar nada."""
    try:
        payload = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(payload, dict):
            raise ValueError("mensagem não é um objeto JSON")
        parsed = parse_event(payload, raw)
    except (ValueError, UnicodeDecodeError) as exc:
        event = PipedriveEvent(uid="sha256:" + hashlib.sha256(raw).hexdigest(),
                               payload=raw.decode("utf-8", "replace")[:100000], error=f"Mensagem inválida: {exc}")
        existing = PipedriveEvent.query.filter_by(uid=event.uid).first()
        if existing:
            return existing
        db.session.add(event)
        db.session.commit()
        return event

    if not relevant_change(parsed):
        # ex.: edição em massa de um campo personalizado: nada a aplicar, nada a guardar
        AppSetting.put(SEEN_KEY + parsed.entity, utcnow().isoformat(timespec="seconds"))
        db.session.commit()
        return PipedriveEvent(uid=parsed.uid, entity=parsed.entity, action=parsed.action, processed=True)
    existing = PipedriveEvent.query.filter_by(uid=parsed.uid).first()
    if existing and existing.processed:
        return existing  # mensagem repetida: já aplicada
    stored = json.dumps(compact_payload(payload, parsed.entity), ensure_ascii=False, separators=(",", ":"))
    event = existing or PipedriveEvent(uid=parsed.uid, payload=stored)
    event.entity, event.action, event.entity_id = parsed.entity, parsed.action, parsed.entity_id
    db.session.add(event)
    db.session.commit()
    return process_event(event, parsed)


def process_event(event: PipedriveEvent, parsed: ParsedEvent | None = None) -> PipedriveEvent:
    try:
        if parsed is None:
            parsed = parse_event(json.loads(event.payload), event.payload.encode("utf-8"))
        ensure_defaults()
        if parsed.entity == "activity":
            if parsed.action == "delete":
                delete_activity(parsed.entity_id)
            elif parsed.data:
                activity = upsert_activity(parsed.data)
                if activity and activity.person_id and not db.session.get(PipedrivePerson, activity.person_id):
                    fetch_person(activity.person_id)
                if (activity and activity.result == "atendida" and "note" not in parsed.data
                        and not (activity.duration_raw or "").startswith("nota:")):
                    fetch_activity(activity.id)  # a nota (com a duração em segundos) só vem pela API
        elif parsed.entity == "person":
            if parsed.action == "delete":
                person = db.session.get(PipedrivePerson, parsed.entity_id)
                if person:
                    # o registro da abordagem fica (2.0.0-alfa.175): excluir o cadastro lá não desfaz o contato feito
                    db.session.delete(person)
            elif parsed.data:
                upsert_person(parsed.data)
        elif parsed.entity == "deal":
            if parsed.action == "delete":
                delete_deal(parsed.entity_id)
            elif parsed.data:
                deal = upsert_deal(parsed.data, parsed.previous, created=parsed.action == "create", actor=parsed.actor)
                if deal and deal.person_id and not db.session.get(PipedrivePerson, deal.person_id):
                    fetch_person(deal.person_id)  # sem o telefone, o BestPipe não sabe quem está sendo trabalhado
        elif parsed.entity == "stage" and parsed.data and parsed.action != "delete":
            upsert_stage(parsed.data)
        elif parsed.entity == "pipeline" and parsed.data and parsed.action != "delete":
            upsert_pipeline(parsed.data)
        elif parsed.entity == "user" and parsed.data:
            upsert_user(parsed.data)
        event.processed = True
        event.error = None
        db.session.commit()
    except Exception as exc:  # o webhook nunca pode derrubar: registra e segue
        db.session.rollback()
        event = db.session.get(PipedriveEvent, event.id)
        event.processed = False
        event.error = f"{type(exc).__name__}: {exc}"[:2000]
        db.session.commit()
    return event


# ---------------------------------------------------------------------- API

class PipedriveAPIError(RuntimeError):
    pass


def api_token() -> str:
    return os.environ.get("PIPEDRIVE_API_TOKEN", "").strip()


def _api_get(path: str, params: dict | None = None, timeout: int = 15):
    token = api_token()
    if not token:
        raise PipedriveAPIError("Chave da API do Pipedrive não configurada (PIPEDRIVE_API_TOKEN).")
    base = os.environ.get("PIPEDRIVE_API_URL", "https://api.pipedrive.com/v1").rstrip("/")
    query = urllib.parse.urlencode({**(params or {}), "api_token": token})
    request = urllib.request.Request(f"{base}{path}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise PipedriveAPIError(f"Pipedrive respondeu {exc.code} em {path}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise PipedriveAPIError(f"Falha ao falar com o Pipedrive ({path}): {exc}") from None
    if not body.get("success", True):
        raise PipedriveAPIError(f"Pipedrive recusou {path}: {body.get('error') or body}")
    return body


def fetch_activity(activity_id: int) -> PipedriveActivity | None:
    """Relê a atividade completa pela API (com a nota). Falha em silêncio: o webhook não pode parar."""
    if not api_token():
        return None
    try:
        body = _api_get(f"/activities/{int(activity_id)}", timeout=8)
    except PipedriveAPIError:
        return None
    return upsert_activity(body["data"]) if body.get("data") else None


def fetch_person(person_id: int) -> PipedrivePerson | None:
    if not api_token():
        return None
    try:
        body = _api_get(f"/persons/{int(person_id)}", timeout=8)
    except PipedriveAPIError:
        return None
    return upsert_person(body.get("data") or {}) if body.get("data") else None


def import_users_and_types() -> None:
    for user in _api_get("/users").get("data") or []:
        upsert_user(user)
    for item in _api_get("/activityTypes").get("data") or []:
        key = _scalar(item.get("key_string"))
        if not key:
            continue
        activity_type = db.session.get(PipedriveActivityType, key)
        if activity_type is None:
            activity_type = PipedriveActivityType(key=key, channel=_default_channel(key))
            db.session.add(activity_type)
        activity_type.name = (_scalar(item.get("name")) or key)[:120]
    db.session.commit()


def import_activities(start_date: date, end_date: date, start: int = 0, budget_seconds: float = 40) -> dict:
    """Importa as atividades do período pela API, em páginas. Para no orçamento de tempo
    e devolve onde parou (next_start) para continuar; repetir nunca duplica."""
    deadline = time.monotonic() + budget_seconds
    ensure_defaults()
    rules = _rules()
    imported = 0
    next_start = start
    while True:
        body = _api_get("/activities", {
            # no Pipedrive a data final não entra (de 30/11 até 30/11 devolve nada): pede até o dia seguinte
            "user_id": 0, "start_date": start_date.isoformat(), "end_date": (end_date + timedelta(days=1)).isoformat(),
            "start": next_start, "limit": 500,
        })
        for data in body.get("data") or []:
            upsert_activity(data, rules, redials=False)
            imported += 1
        db.session.commit()
        pagination = (body.get("additional_data") or {}).get("pagination") or {}
        more = pagination.get("more_items_in_collection")
        next_start = pagination.get("next_start") or next_start + 500
        if not more or time.monotonic() > deadline:
            # as atividades vêm por data agendada; a ligação pode cair um dia antes ou depois no horário real
            begin, finish = brasilia_day_range_utc(start_date - timedelta(days=1), end_date + timedelta(days=1))
            mark_redials_range(begin, finish)
            db.session.commit()
            return {"imported": imported, "next_start": next_start if more else None}


def missing_people():
    """Pessoas que aparecem em atividade ou negócio (não excluído) e cujo cadastro ainda não foi copiado."""
    known = select(PipedrivePerson.id)
    acts = db.session.query(PipedriveActivity.person_id.label("id")).filter(
        PipedriveActivity.person_id.isnot(None), PipedriveActivity.person_id.notin_(known))
    deals = db.session.query(PipedriveDeal.person_id.label("id")).filter(
        PipedriveDeal.person_id.isnot(None), PipedriveDeal.status != "deleted", PipedriveDeal.person_id.notin_(known))
    return acts.union(deals)


def fetch_missing_persons(limit: int = 150, budget_seconds: float = 40) -> dict:
    """Busca na API o telefone das pessoas que aparecem nas atividades e nos negócios e ainda não conhecemos."""
    deadline = time.monotonic() + budget_seconds
    fetched = 0
    for (person_id,) in missing_people().limit(limit).all():
        if time.monotonic() > deadline:
            break
        try:
            body = _api_get(f"/persons/{person_id}", timeout=8)
        except PipedriveAPIError as exc:
            if not re.search(r"respondeu (404|410) ", str(exc)):
                raise
            body = {}  # excluída lá: fica sem telefone, para não travar a fila todos os dias
        if body.get("data"):
            upsert_person(body["data"])
            fetched += 1
        else:
            db.session.add(PipedrivePerson(id=person_id, phones="", emails=""))
        db.session.commit()
    return {"fetched": fetched, "remaining": missing_people().count()}


REREAD_KEY = "pipedrive.pessoas_relidas"  # onde a releitura parou; "fim" quando terminou


def phones_reread() -> bool:
    return AppSetting.get(REREAD_KEY) == "fim"


def reread_phones(budget_seconds: float = 40) -> dict:
    """Relê uma vez o cadastro das pessoas: corrige os telefones já copiados (2.0.0-alfa.168: campo com dois números juntos
    era descartado) e traz quem está num negócio ou atividade e faltava (2.0.0-alfa.175). Vai em páginas, para no
    orçamento de tempo e continua de onde parou. Só mexe em quem mudou."""
    deadline = time.monotonic() + budget_seconds
    fixed = 0
    missing = set() if phones_reread() else {pid for (pid,) in missing_people()}
    while not phones_reread() and time.monotonic() < deadline:
        start = int(AppSetting.get(REREAD_KEY) or 0)
        body = _api_get("/persons", {"start": start, "limit": 500})
        rows = {_int(data.get("id")): data for data in body.get("data") or []}
        known = {p.id: p for p in PipedrivePerson.query.filter(PipedrivePerson.id.in_(list(rows) or [0]))}
        for person_id, data in rows.items():
            phones = _phones(data)
            if (phones and phones != known[person_id].phone_list) if person_id in known else person_id in missing:
                upsert_person(data)
                fixed += 1
        pagination = (body.get("additional_data") or {}).get("pagination") or {}
        more = pagination.get("more_items_in_collection")
        AppSetting.put(REREAD_KEY, (pagination.get("next_start") or start + 500) if more else "fim")
        db.session.commit()
    return {"phones_fixed": fixed}


def daily_sync() -> dict:
    """Conferência diária: atividades dos últimos 3 dias, negócios mexidos nesse tempo
    e telefones que faltam."""
    import_users_and_types()
    import_pipelines_and_stages()
    today = (utcnow() + BRASILIA_OFFSET).date()
    result = import_activities(today - timedelta(days=3), today, budget_seconds=25)
    deals = import_deals(budget_seconds=10, since=utcnow() - timedelta(days=3))
    histories = fetch_deal_histories(limit=50, budget_seconds=8)
    until = time.monotonic() + 10
    persons = fetch_missing_persons(budget_seconds=10)
    try:
        persons.update(reread_phones(until - time.monotonic()))
    except PipedriveAPIError:
        db.session.rollback()  # não impede o resto da conferência: continua no dia seguinte
    persons["base_fixed"] = fix_base_phones() + fix_base_touches()
    cleaned = purge_old_events()
    AppSetting.put("pipedrive.ultima_conferencia", utcnow().isoformat(timespec="seconds"))
    db.session.commit()
    return {**result, **deals, **histories, **persons, "events_purged": cleaned}


EVENTS_KEEP_KEY = "pipedrive.log_dias"
DEFAULT_EVENTS_KEEP_DAYS = 60


def events_keep_days() -> int:
    try:
        return max(0, int(AppSetting.get(EVENTS_KEEP_KEY, DEFAULT_EVENTS_KEEP_DAYS)))
    except ValueError:
        return DEFAULT_EVENTS_KEEP_DAYS


def purge_old_events(keep_days: int | None = None) -> int:
    """Apaga o log cru do webhook (mensagens já processadas) com mais de N dias. As ligações,
    pessoas e negócios já estão no espelho e não mudam; mensagens com erro ficam até serem resolvidas.
    0 dias = nunca apagar."""
    keep_days = events_keep_days() if keep_days is None else keep_days
    if not keep_days:
        return 0
    limit = utcnow() - timedelta(days=keep_days)
    removed = (PipedriveEvent.query.filter(PipedriveEvent.received_at < limit, PipedriveEvent.processed.is_(True))
               .delete(synchronize_session=False))
    db.session.commit()
    return removed


# --------------------------------------------------------- desfazer espelho

def _delete_activities(ids: list[int]) -> None:
    for i in range(0, len(ids), 500):  # em blocos, para não estourar o limite de parâmetros
        chunk = ids[i:i + 500]
        Activity.query.filter(Activity.pd_activity_id.in_(chunk)).delete(synchronize_session=False)
        PipedriveActivity.query.filter(PipedriveActivity.id.in_(chunk)).delete(synchronize_session=False)


def clear_period(start: date, end: date) -> int:
    """Apaga do espelho (e das bases) as atividades do período, no horário de Brasília.
    Não mexe no Pipedrive; reimportar o período traz tudo de volta."""
    begin, finish = brasilia_day_range_utc(start, end)
    ids = [i for (i,) in db.session.query(PipedriveActivity.id)
           .filter(PipedriveActivity.occurred_at >= begin, PipedriveActivity.occurred_at < finish)]
    _delete_activities(ids)
    db.session.commit()
    return len(ids)


def clear_all(clear_log: bool = False) -> dict:
    """Apaga todo o espelho: atividades, pessoas e negócios do Pipedrive (e a contagem nas bases).
    Regras de título, tipos de atividade, usuários, etapas do funil e metas ficam: são configuração."""
    counts = {
        "activities": PipedriveActivity.query.count(),
        "persons": PipedrivePerson.query.count(),
        "deals": PipedriveDeal.query.count(),
        "events": PipedriveEvent.query.count() if clear_log else 0,
    }
    Activity.query.filter(Activity.pd_activity_id.isnot(None)).delete(synchronize_session=False)
    uploads = ActivityUpload.query.filter(ActivityUpload.file_hash.startswith(PIPEDRIVE_UPLOAD_PREFIX))
    for upload in uploads:
        Activity.query.filter_by(upload_id=upload.id).delete(synchronize_session=False)
        db.session.delete(upload)
    PipedriveActivity.query.delete(synchronize_session=False)
    PipedrivePerson.query.delete(synchronize_session=False)
    DealStageChange.query.delete(synchronize_session=False)
    DealStatusChange.query.delete(synchronize_session=False)
    DealOwnerChange.query.delete(synchronize_session=False)
    PipedriveDeal.query.delete(synchronize_session=False)
    if clear_log:
        PipedriveEvent.query.delete(synchronize_session=False)
    db.session.commit()
    return counts


def mirror_range() -> tuple[datetime | None, datetime | None]:
    """Primeira e última atividade espelhada (horário de Brasília)."""
    first, last = db.session.query(db.func.min(PipedriveActivity.occurred_at),
                                   db.func.max(PipedriveActivity.occurred_at)).one()
    return to_brasilia(first), to_brasilia(last)

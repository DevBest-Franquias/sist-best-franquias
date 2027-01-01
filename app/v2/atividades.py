"""Atividades, cadências e mensagens de WhatsApp do CRM da 2.0 (2.0.0-alfa.15), como no protótipo do BestPipe.

Regras (as mesmas do protótipo):
- toda atividade tem tipo (Ligação, WhatsApp, Ligação + WhatsApp, Videoconferência), o que fazer, quando e dono;
- ao concluir, a pessoa escolhe o resultado; o resultado pode mover o lead de etapa e cria o próximo passo;
- Lead novo não tem atividade. Ao mover para Tentativa de contato, nasce a T1 - Primeira tentativa de ligação
  (cadência de tentativas de ligação, a padrão). T1 não conectada cria a T2 pela regra manhã/tarde: T1 feita de
  manhã → T2 à tarde do mesmo dia; feita à tarde → manhã do próximo dia de operação;
- intensidade de mensagens: cada T2 não conectada conta para o SDR. Quando completa N tentativas (5, 6 ou 7,
  configurável), a T2 não conectada libera 1 envio de WhatsApp (atividade Enviar WhatsApp); senão o lead vai para
  Perdido. Depois do envio, contam 2 dias úteis do SDR: sem resposta, o lead vai sozinho para Perdido;
- as atividades criadas pelo sistema caem dentro do horário de operação de cada pessoa (padrão: seg a sex, 9h às
  18h) e ninguém agenda fora dele;
- reunião agendada cria a Videoconferência do closer e a confirmação de presença do SDR; o resultado da reunião
  fecha essas atividades e, no no-show, cria a atividade de reagendar para o SDR.
Tudo fica em tabelas v2_ (v2_activity, v2_cadence, v2_template) e num documento de configuração (v2_document).
"""

import json
import random
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from flask import current_app
from flask_login import current_user

from .. import ver_como
from ..goals import now_br
from ..models import User, db
from ..pipedrive import to_brasilia
from . import variacoes
from .models import V2Activity, V2Cadence, V2CadenceTask, V2Document, V2Lead, V2LeadEvent, V2Meeting, V2Message, V2Template

TYPES = {"ligacao": "Ligação", "whatsapp": "WhatsApp", "ligacao_whatsapp": "Ligação + WhatsApp",
         "video": "Videoconferência"}
TYPE_ICONS = {"ligacao": "phone", "whatsapp": "message-circle", "ligacao_whatsapp": "message-circle-phone",
              "video": "video"}
HAS_CALL = {"ligacao", "ligacao_whatsapp"}
HAS_WA = {"whatsapp", "ligacao_whatsapp"}
# Ligação não conectada: por que não falamos (2.0.0-alfa.123). Vai no resultado como "nao_con:caixa"
BY_LINK = "Confirmada via link"  # só o link confirma a presença (2.0.0-alfa.162)
ONLY_LINK = "Marcada automaticamente quando o potencial franqueado abre o link"
NO_TALK = ("nao_con", "nao_atendeu")  # tentativa do SDR (cria a próxima sozinha) | demais etapas
# Conectada: só o que a pessoa classificou assim conta como ligação atendida (2.0.0-alfa.262). Mantida e reagendar saíram das ligações
# na 261 e continuam valendo nas antigas; as da segunda linha são do funil de vendas. Fora: Atividade feita e o que o sistema encerra
CONNECTED = ("agendou", "sem_interesse", "ligar_depois", "desligou", "invalido", "mantida", "reagendar",
             "realizada", "cfe", "alinhado", "contrato", "assinou", "seguir", "desistiu")
NEG_RESULTS = ("nao_con", "nao_confirmou", "nao_atendeu", "wa_nao", "meet_noshow_lead", "meet_noshow_closer")  # em vermelho
REASONS = {"nao": "Não atendeu", "caixa": "Caixa postal", "ocupado": "Ocupado",
           "fora": "Desligado ou fora de área"}
# Ligação conectada que não rendeu (2.0.0-alfa.156)
HUNG_UP, NOT_KEEN = "atendeu e desligou logo no início", "atendeu, ouviu a proposta e não desejou seguir"
T_KINDS = ("t1", "t2", "wa_send", "wa_wait")  # fases da Tentativa de contato
WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
WEEKDAYS_LONG = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MAX_TITLE = 200
MAX_NOTE = 2000
WA_CHOICES = (5, 6, 7)


class Refused(ValueError):
    """Ação que as regras não deixam fazer (a mensagem vai para a pessoa)."""


# ------------------------------------------------------------------ configuração (v2_document)

SPACE, COLLECTION, DOC = "crm", "config", "atividades"
OP_DEFAULT = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "18:00"}


def _doc() -> V2Document | None:
    return V2Document.query.filter_by(space=SPACE, collection=COLLECTION, doc_id=DOC).first()


def config() -> dict:
    item = _doc()
    data = item.as_dict() if item else {}
    data.setdefault("wa_every", 5)
    data.setdefault("wa_count", {})
    data.setdefault("op", {})
    return data


def save_config(data: dict, user_id: int | None, commit: bool = True) -> None:
    item = _doc()
    if item is None:
        item = V2Document(space=SPACE, collection=COLLECTION, doc_id=DOC)
        db.session.add(item)
    item.data = json.dumps(data, ensure_ascii=False)
    item.updated_by = user_id
    if commit:
        db.session.commit()


def wa_every() -> int:
    value = config().get("wa_every")
    return value if value in WA_CHOICES else 5


def wa_count(user_id: int | None) -> int:
    try:
        return int(config()["wa_count"].get(str(user_id), 0))
    except (TypeError, ValueError):
        return 0


def set_wa_every(value, user_id: int) -> None:
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise Refused("Escolha 5, 6 ou 7 tentativas.") from None
    if value not in WA_CHOICES:
        raise Refused("Escolha 5, 6 ou 7 tentativas.")
    data = config()
    data["wa_every"] = value
    save_config(data, user_id)


# ------------------------------------------------------------------ horário de operação

def _hm(value: str) -> int:
    try:
        hours, minutes = str(value).split(":")
        return int(hours) * 60 + int(minutes)
    except (TypeError, ValueError):
        return 0


def op_of(user_id: int | None) -> dict:
    saved = config()["op"].get(str(user_id)) if user_id else None
    if isinstance(saved, dict) and isinstance(saved.get("days"), list) and saved.get("start") and saved.get("end"):
        return saved
    return OP_DEFAULT


def set_op(user_id: int, days, start: str, end: str, editor_id: int) -> dict:
    try:
        days = sorted({int(d) for d in days if 0 <= int(d) <= 6})
    except (TypeError, ValueError):
        days = []
    if not days:
        raise Refused("Escolha pelo menos um dia de operação.")
    if not re.fullmatch(r"\d\d:\d\d", start or "") or not re.fullmatch(r"\d\d:\d\d", end or "") \
            or _hm(start) >= _hm(end):
        raise Refused("O início do expediente precisa ser antes do fim.")
    data = config()
    data["op"][str(user_id)] = {"days": days, "start": start, "end": end}
    save_config(data, editor_id)
    return data["op"][str(user_id)]


def op_summary(op: dict) -> str:
    days = sorted(op.get("days") or [])
    if not days:
        text = "Sem dias"
    elif len(days) > 2 and all(b == a + 1 for a, b in zip(days, days[1:])):
        text = f"{WEEKDAYS[days[0]]} a {WEEKDAYS[days[-1]].lower()}"
    else:
        text = ", ".join(WEEKDAYS[d] for d in days)
    return f"{text} · {op.get('start')} às {op.get('end')}"


def _at(day: date, minutes: int) -> datetime:
    return datetime.combine(day, time(minutes // 60, minutes % 60))


def _next_op_day(day: date, op: dict, n: int = 1) -> date:
    count = 0
    for _ in range(60):
        day = day + timedelta(days=1)
        if day.weekday() in op["days"]:
            count += 1
            if count >= n:
                return day
    return day


def in_op(when: datetime, user_id: int | None) -> bool:
    op = op_of(user_id)
    minutes = when.hour * 60 + when.minute
    return when.weekday() in op["days"] and _hm(op["start"]) <= minutes < _hm(op["end"])


def op_error(when: datetime, user_id: int | None) -> str:
    if when is None or in_op(when, user_id):
        return ""
    user = db.session.get(User, user_id) if user_id else None
    who = user.display_name if user else "o responsável"
    return (f"Fora do horário de operação de {who} ({op_summary(op_of(user_id))}). Escolha um dia e horário dentro "
            "desse período.")


def fit_op(when: datetime, user_id: int | None) -> datetime:
    """Primeiro horário de operação a partir de when."""
    op = op_of(user_id)
    start, end = _hm(op["start"]), _hm(op["end"])
    minutes = when.hour * 60 + when.minute
    if when.weekday() in op["days"]:
        if minutes < start:
            return _at(when.date(), start)
        if minutes < end:
            return when.replace(second=0, microsecond=0)
    return _at(_next_op_day(when.date(), op), start)


def slot_next(user_id: int | None, start_from: datetime | None = None) -> datetime:
    """Regra manhã/tarde: feita de manhã → tarde do mesmo dia (14h); à tarde → manhã do próximo dia de operação."""
    start_from = start_from or now_br()
    op = op_of(user_id)
    begin, end = _hm(op["start"]), _hm(op["end"])
    afternoon = max(14 * 60, begin)
    if start_from.weekday() in op["days"] and start_from.hour < 12 and afternoon < end:
        return _at(start_from.date(), afternoon)
    return _at(_next_op_day(start_from.date(), op), begin)


def wa_deadline(user_id: int | None, start_from: datetime | None = None) -> datetime:
    """Prazo de resposta do WhatsApp: fim do expediente do 2º dia útil do SDR depois do envio."""
    op = op_of(user_id)
    return _at(_next_op_day((start_from or now_br()).date(), op, 2), _hm(op["end"]))


# ------------------------------------------------------------------ textos de data

def when_label(when: datetime, now: datetime | None = None) -> str:
    now = now or now_br()
    day, hour = when.date(), when.strftime("%H:%M")
    if day == now.date():
        return f"Hoje, {hour}"
    if day == now.date() + timedelta(days=1):
        return f"Amanhã, {hour}"
    if day == now.date() - timedelta(days=1):
        return f"Ontem, {hour}"
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}, {hour}"


def state(activity: V2Activity, now: datetime | None = None) -> str:
    """late (atrasada), today (hoje, ainda no horário) ou plan (mais para frente)."""
    now = now or now_br()
    if activity.due_at < now:
        return "late"
    return "today" if activity.due_at.date() == now.date() else "plan"


def line(activity: V2Activity, now: datetime | None = None) -> str:
    now = now or now_br()
    text = when_label(activity.due_at, now)
    return f"Atrasada · {text}" if state(activity, now) == "late" else text


def duration(delta: timedelta) -> str:
    minutes = max(int(delta.total_seconds() // 60), 0)
    days, rest = divmod(minutes, 24 * 60)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h" if hours else f"{days}d"
    if hours:
        return f"{hours}h {mins}min" if mins else f"{hours}h"
    return f"{mins}min"


# ------------------------------------------------------------------ cadências e modelos

CADENCES_SEED = [
    ("tentativas", "Cadência de tentativas de ligação", True,
     [{"day": 0, "type": "ligacao", "title": "T1 - Primeira tentativa de ligação"},
      {"day": 0, "type": "ligacao", "title": "T2 - Segunda tentativa de ligação"}]),
    ("reativacao", "Reativação de leads antigos", False,
     [{"day": 0, "type": "ligacao", "title": "Ligação de reativação"},
      {"day": 2, "type": "ligacao", "title": "Segunda ligação de reativação"},
      {"day": 5, "type": "ligacao", "title": "Última ligação de reativação"}]),
]
CONFIRM_VAR = "{{link_confirmacao}}"
CONFIRM_TEXT = "\n\nClique no link ao lado para confirmar e manter a agenda com {{closer}}: " + CONFIRM_VAR
TEMPLATES_SEED = [
    ("t1", "Apresentação (primeiro contato)",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{sdr}}, da Best Franquias. {Vi que você|Recebi seu contato e vi que "
     "você} demonstrou interesse em ter seu próprio negócio no mercado financeiro. Posso te ligar rapidinho para "
     "explicar como funciona?"),
    ("t2", "Follow-up sem resposta",
     "Oi, {{primeiro_nome}}, tudo bem? Passando para saber se você conseguiu ver minha mensagem. Quando for um bom "
     "momento para conversarmos?"),
    ("t3", "Confirmação de reunião",
     "{{saudacao}}, {{primeiro_nome}}! Confirmando nossa reunião {{data_reuniao}} às {{hora_reuniao}} com "
     "{{closer}}, especialista em expansão da Best. Posso contar com você?" + CONFIRM_TEXT),
    ("t4", "Encerramento da cadência",
     "{{primeiro_nome}}, como não consegui falar com você, vou encerrar seu atendimento por aqui. Se quiser retomar "
     "a conversa sobre a franquia, é só responder esta mensagem."),
    ("t6", "Informações da reunião",
     "{{saudacao}}, {{primeiro_nome}}! Hoje é o dia da nossa reunião: às {{hora_reuniao}}, com {{closer}}, "
     "especialista em expansão da Best Franquias. Ela será por videoconferência e o link de acesso segue abaixo. "
     "Qualquer dúvida, é só me chamar por aqui.\n\n{{link_reuniao}}"),
    ("t5", "Reativação de lead antigo",
     "{{saudacao}}, {{primeiro_nome}}! Tudo bem? Aqui é {{sdr}}, da Best Franquias. {Há um tempo|Algum tempo atrás} "
     "você {conversou com a gente|demonstrou interesse} sobre ter uma franquia. Ainda faz sentido para você?"),
    # 2.0.0-alfa.164: uma mensagem para cada atividade que o sistema cria com WhatsApp
    ("t7", "Reagendar reunião",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{remetente}}, da Best Franquias. Não conseguimos fazer nossa reunião no "
     "horário combinado. Vamos marcar um novo horário? Qual é o melhor dia para você?"),
    ("t8", "Acompanhamento da COF",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{remetente}}, da Best Franquias. Passando para saber se você conseguiu "
     "ver a COF e se ficou alguma dúvida. Posso te ligar para conversarmos sobre os próximos passos?"),
    ("t9", "Envio do contrato",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{remetente}}, da Best Franquias. Vou te enviar o contrato da sua "
     "franquia para assinatura. Qualquer dúvida, é só me chamar por aqui."),
    ("t10", "Acompanhamento da assinatura",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{remetente}}, da Best Franquias. Passando para saber se você conseguiu "
     "ver o contrato e se ficou alguma dúvida para a assinatura. Fico à disposição para ajudar."),
    ("t11", "Boas-vindas ao franqueado",
     "{{saudacao}}, {{primeiro_nome}}! Seja bem-vindo(a) à Best Franquias! Aqui é {{remetente}} e vou acompanhar você "
     "na implantação da sua franquia. Posso te ligar para começarmos?"),
    ("t12", "Acompanhamento da implantação",
     "{{saudacao}}, {{primeiro_nome}}! Aqui é {{remetente}}, da Best Franquias. Passando para saber como está a "
     "implantação da sua franquia. Precisa de ajuda com alguma etapa?"),
]
# Mensagem padrão de cada atividade (2.0.0-alfa.164): (chave, atividade, mensagem que vem escolhida). A escolha da equipe
# fica em config()["wa_msgs"]; a mensagem escolhida na própria atividade vale mais que a padrão.
MESSAGE_SLOTS = [("wa_send", "Enviar WhatsApp", "t1"),
                 ("confirm", "Confirmar presença na reunião", "t3"),
                 ("no_show", "Reagendar reunião", "t7"),
                 ("cof", "Prazo da COF", "t8"),
                 ("contrato_envio", "Enviar contrato para assinatura", "t9"),
                 ("contrato", "Acompanhar assinatura do contrato", "t10"),
                 ("outras", "Follow-up", "t2"),
                 ("onb_inicio", "Boas-vindas ao franqueado", "t11"),
                 ("onb", "Follow-up do onboarding e Acompanhar a implantação", "t12")]
# De quem é e quando o sistema cria cada uma (lista de Mensagens, 2.0.0-alfa.199)
SLOT_WHEN = {"wa_send": ("SDR", "Quando a T2 não conecta e o envio está liberado"),
             "confirm": ("SDR", "Ao agendar a reunião"),
             "no_show": ("SDR", "Quando a reunião não acontece (no-show)"),
             "cof": ("Closer", "10 dias depois do envio da COF"),
             "contrato_envio": ("Closer", "Depois dos alinhamentos finais"),
             "contrato": ("Closer", "Depois do envio do contrato"),
             "outras": ("SDR e closer", "Próximo passo sugerido ao concluir uma atividade"),
             "onb_inicio": ("Implantação", "Quando o contrato é assinado"),
             "onb": ("Implantação", "Próximo passo das atividades do onboarding")}
VARS = [("primeiro_nome", "Primeiro nome"), ("nome_completo", "Nome completo"), ("saudacao", "Bom dia/Boa tarde"),
        ("sdr", "Nome do SDR"), ("closer", "Nome do closer"), ("data_reuniao", "Data da reunião"),
        ("dia_semana", "Dia da semana da reunião (ex.: quarta-feira)"),
        ("hora_reuniao", "Hora da reunião"), ("link_reuniao", "Link da reunião online"),
        ("link_confirmacao", "Link para confirmar a reunião"), ("remetente", "Nome de quem envia")]
MISSING = {"data_reuniao": "a data da reunião", "dia_semana": "o dia da semana da reunião", "hora_reuniao": "a hora da reunião", "link_reuniao": "o link da reunião online",
           "link_confirmacao": "o link de confirmação"}


def seed(conn=None) -> None:
    """Cadências e mensagens que vêm prontas (migração 9). Só cria o que ainda não existe."""
    now = now_br()
    for key, name, default, steps in CADENCES_SEED:
        if V2Cadence.query.filter_by(key=key).first() is None:
            db.session.add(V2Cadence(key=key, name=name, funnel="sdr", is_default=default,
                                     steps_json=json.dumps(steps, ensure_ascii=False), updated_at=now))
    for key, title, text in TEMPLATES_SEED:
        if V2Template.query.filter_by(key=key).first() is None:
            db.session.add(V2Template(key=key, title=title, text=text, updated_at=now, variations_json=_variations(text)))
    db.session.commit()


def cadences() -> list[V2Cadence]:
    return V2Cadence.query.order_by(V2Cadence.is_default.desc(), V2Cadence.id).all()


def default_cadence() -> V2Cadence | None:
    return V2Cadence.query.filter_by(is_default=True, funnel="sdr").first() or \
        V2Cadence.query.filter_by(key="tentativas").first()


def cadence_of(lead: V2Lead) -> V2Cadence | None:
    """Cadência do lead: a escolhida ao criar os cards a partir da base (2.0.0-alfa.129); sem ela, a padrão."""
    chosen = db.session.get(V2Cadence, lead.cadence_id) if lead.cadence_id else None
    return chosen if chosen is not None and chosen.steps else default_cadence()


def next_cadence_step(activity: V2Activity) -> V2Activity | None:
    """Passo seguinte, já agendado, da cadência escolhida para o lead (na padrão, a T2 só nasce quando a T1 não conecta)."""
    if not activity.cadence_id or activity.cadence_step is None or activity.kind in T_KINDS:
        return None
    return V2Activity.query.filter(
        V2Activity.lead_id == activity.lead_id, V2Activity.cadence_id == activity.cadence_id,
        V2Activity.cadence_step > activity.cadence_step, V2Activity.done.is_(False),
        V2Activity.cancelled.is_(False)).order_by(V2Activity.cadence_step).first()


def templates() -> list[V2Template]:
    return V2Template.query.order_by(V2Template.id).all()


def template_by_key(key: str) -> V2Template | None:
    return V2Template.query.filter_by(key=key).first()


def _variations(text: str) -> str:
    return json.dumps(variacoes.generate(text), ensure_ascii=False)


def variations(template: V2Template) -> list[str]:
    """As variações guardadas da mensagem (feitas ao salvar)."""
    try:
        found = json.loads(template.variations_json or "[]")
    except ValueError:
        found = []
    return found or [template.text]


def renew_variations(template: V2Template, user_id: int) -> int:
    template.variations_json, template.updated_at, template.updated_by = _variations(template.text), now_br(), user_id
    db.session.commit()
    return len(variations(template))


def message_slot(activity: V2Activity, lead: V2Lead) -> str:
    """Qual linha de "Mensagem de cada atividade" vale para esta atividade."""
    from . import crm

    title = (activity.title or "").lower()
    if activity.kind in ("wa_send", "confirm"):
        return activity.kind
    if activity.kind == "wa_wait":
        return "wa_send"  # reenviar: a mesma mensagem do envio
    if activity.title == crm.ONB_WELCOME:
        return "onb_inicio"
    if title.startswith("reagendar reunião"):
        return "no_show"
    if title.startswith("prazo da cof"):
        return "cof"
    if title.startswith("enviar contrato"):
        return "contrato_envio"
    if title.startswith("acompanhar assinatura"):
        return "contrato"
    return "onb" if lead.onb_stage else "outras"


def slot_templates() -> dict[str, V2Template | None]:
    """A mensagem padrão de cada atividade: a escolhida pela equipe ou, sem escolha (ou se foi excluída), a que vem
    pronta."""
    chosen, rows = config().get("wa_msgs") or {}, templates()
    by_id, by_key = {t.id: t for t in rows}, {t.key: t for t in rows if t.key}
    spare = by_key.get("t2") or (rows[0] if rows else None)
    return {slot: by_id.get(chosen.get(slot)) or by_key.get(key) or spare for slot, _label, key in MESSAGE_SLOTS}


def template_for(activity: V2Activity, lead: V2Lead) -> V2Template | None:
    own = db.session.get(V2Template, activity.template_id) if activity.template_id else None
    return own or slot_templates()[message_slot(activity, lead)]


def save_slots(form, user_id: int) -> None:
    ids = {t.id for t in templates()}
    data = config()
    chosen = dict(data.get("wa_msgs") or {})
    for slot, _label, _key in MESSAGE_SLOTS:
        value = form.get(f"msg_{slot}", type=int)
        if value in ids:
            chosen[slot] = value
    data["wa_msgs"] = chosen
    save_config(data, user_id)
    for cadence in cadences():  # passos de WhatsApp das cadências (2.0.0-alfa.199)
        steps, changed = cadence.steps, False
        for index, step in enumerate(steps):
            value = form.get(f"msg_cad_{cadence.id}_{index}", type=int)
            if step.get("type") in HAS_WA and value in ids and value != step.get("template"):
                step["template"], changed = value, True
        if changed:
            cadence.steps_json = json.dumps(steps, ensure_ascii=False)
            cadence.updated_at, cadence.updated_by = now_br(), user_id
    for task in V2CadenceTask.query.filter(V2CadenceTask.type.in_(HAS_WA)):
        value = form.get(f"msg_task_{task.id}", type=int)
        if value in ids and value != task.template_id:
            task.template_id, task.updated_at, task.updated_by = value, now_br(), user_id
    db.session.commit()


def message_links() -> list[dict]:
    """As atividades com WhatsApp que o sistema cria sozinho e a mensagem de cada uma (2.0.0-alfa.199). Enviar COF usa a
    mensagem das telas da COF: vem sem template, só com o texto."""
    from . import cof_mensagens

    chosen, by_id, rows = slot_templates(), {t.id: t for t in templates()}, []
    for slot, label, _key in MESSAGE_SLOTS:
        if slot == "cof":
            rows.append({"name": COF_TITLE, "who": "Closer", "when": "Depois que o cliente comparece à reunião", "field": None,
                         "template": None, "text": cof_mensagens.atual("whatsapp_cof")["texto"]})
        who, when = SLOT_WHEN[slot]
        rows.append({"name": label, "who": who, "when": when, "field": f"msg_{slot}", "template": chosen[slot],
                     "text": chosen[slot].text if chosen[slot] else ""})
    for cadence in cadences():
        for index, step in enumerate(cadence.steps):
            if step.get("type") in HAS_WA:
                own = by_id.get(step.get("template")) or chosen["outras"]
                rows.append({"name": step.get("title") or "Passo", "who": "SDR",
                             "when": f"Cadência {cadence.name}, dia {int(step.get('day') or 0)}",
                             "field": f"msg_cad_{cadence.id}_{index}", "template": own, "text": own.text if own else ""})
    from . import cadencia

    for task in cadencia.tasks():
        if task.type in HAS_WA and task.status == "ativa":  # em teste, a mensagem segue livre para as atividades à mão
            own = by_id.get(task.template_id) or chosen["outras"]
            rows.append({"name": task.title, "who": cadencia.PIPELINES[task.funnel], "when": f"Cadência, {cadencia.when_text(task)}",
                         "field": f"msg_task_{task.id}", "template": own, "text": own.text if own else ""})
    return rows


def auto_uses(links: list[dict] | None = None) -> dict[int, list[str]]:
    """Mensagens usadas em automação e em quais atividades. As outras são as manuais: a pessoa escolhe ao agendar."""
    uses: dict[int, list[str]] = {}
    for row in message_links() if links is None else links:
        if row["template"] is not None:
            uses.setdefault(row["template"].id, []).append(row["name"])
    return uses


def manual_templates() -> list[V2Template]:
    auto = auto_uses()
    return [t for t in templates() if t.id not in auto]


def template_vars(text: str) -> list[str]:
    seen = []
    for name in re.findall(r"\{\{\s*(\w+)\s*\}\}", text or ""):
        if name not in seen:
            seen.append(name)
    return seen


def save_template(template: V2Template | None, form, user_id: int) -> V2Template:
    title = " ".join((form.get("titulo") or "").split())[:120]
    text = (form.get("texto") or "").strip()[:2000]
    if not title or not text:
        raise Refused("Informe o título e o texto da mensagem.")
    unknown = [v for v in template_vars(text) if v not in dict(VARS)]
    if unknown:
        raise Refused(f"Variável que não existe: {', '.join(unknown)}. Use as da lista abaixo do texto.")
    if template is None:
        template = V2Template()
        db.session.add(template)
    if template.text != text or not template.variations_json:
        template.variations_json = _variations(text)
    template.title, template.text, template.updated_at, template.updated_by = title, text, now_br(), user_id
    db.session.commit()
    return template


def delete_template(template: V2Template) -> None:
    used = V2CadenceTask.query.filter_by(template_id=template.id).filter(V2CadenceTask.type.in_(HAS_WA)).first()
    if used is not None:  # 2.0.0-alfa.269: a atividade da cadência nunca fica sem mensagem
        raise Refused(f"Esta mensagem está vinculada à atividade {used.title}, em Cadências: escolha outra para ela antes de excluir.")
    db.session.delete(template)
    db.session.commit()


def steps_from_form(form) -> list[dict]:
    """Passos do formulário de cadência: dia, tipo, o que fazer e mensagem (linhas vazias são ignoradas)."""
    steps = []
    days, types_, titles, tpls = (form.getlist("passo_dia"), form.getlist("passo_tipo"),
                                  form.getlist("passo_titulo"), form.getlist("passo_msg"))
    for i, title in enumerate(titles):
        title = " ".join((title or "").split())[:MAX_TITLE]
        if not title:
            continue
        try:
            day = max(0, min(int(days[i]), 60))
        except (IndexError, TypeError, ValueError):
            day = 0
        kind = types_[i] if i < len(types_) and types_[i] in TYPES else "ligacao"
        step = {"day": day, "type": kind, "title": title}
        try:
            if tpls[i]:
                step["template"] = int(tpls[i])
        except (IndexError, TypeError, ValueError):
            pass
        steps.append(step)
    steps.sort(key=lambda s: s["day"])
    return steps


def save_cadence(cadence: V2Cadence | None, form, user_id: int) -> V2Cadence:
    name = " ".join((form.get("nome") or "").split())[:120]
    if not name:
        raise Refused("Dê um nome para a cadência.")
    steps = steps_from_form(form)
    if not steps:
        raise Refused("A cadência precisa de pelo menos um passo.")
    if cadence is None:
        cadence = V2Cadence(funnel="sdr", is_default=False)
        db.session.add(cadence)
    cadence.name, cadence.steps_json = name, json.dumps(steps, ensure_ascii=False)
    cadence.updated_at, cadence.updated_by = now_br(), user_id
    db.session.commit()
    return cadence


def save_attempt(index: int, form, user_id: int) -> dict:
    """T1 (0) ou T2 (1) da cadência padrão, editada na tela Cadências (2.0.0-alfa.272). Vale para as próximas criadas."""
    cadence, type_ = default_cadence(), form.get("tipo", "")
    title = " ".join((form.get("titulo") or "").split())[:MAX_TITLE]
    if type_ not in TYPES:
        raise Refused("Escolha o tipo da atividade.")
    if not title:
        raise Refused("Informe o que fazer.")
    template = db.session.get(V2Template, form.get("mensagem", type=int) or 0) if type_ in HAS_WA else None
    if type_ in HAS_WA and template is None:
        raise Refused("Escolha a mensagem de WhatsApp da atividade.")
    steps = cadence.steps
    steps[index] = steps[index] | {"type": type_, "title": title, "template": template.id if template else None}
    cadence.steps_json = json.dumps(steps, ensure_ascii=False)
    cadence.updated_at, cadence.updated_by = now_br(), user_id
    db.session.commit()
    return steps[index]


def delete_cadence(cadence: V2Cadence) -> None:
    if cadence.is_default:
        raise Refused("A cadência padrão (tentativas de ligação) não pode ser excluída.")
    db.session.delete(cadence)
    db.session.commit()


# ------------------------------------------------------------------ registro e criação

def _log(lead: V2Lead, text: str, user_id: int | None, kind: str = "agenda", at: datetime | None = None):
    db.session.add(V2LeadEvent(lead_id=lead.id, at=at or now_br(), user_id=user_id, kind=kind, text=text))


def create(lead: V2Lead, type_: str, title: str, due: datetime, owner_id: int | None, user_id: int | None, *,
           kind: str | None = None, template_id: int | None = None, meeting_id: int | None = None,
           cadence_id: int | None = None, cadence_step: int | None = None, auto: bool = False,
           fit: bool = True) -> V2Activity:
    from . import crm

    # toda atividade tem responsável (2.0.0-alfa.147): sem ninguém no papel, quem cuida do lead agora ou quem criou
    owner_id = owner_id or crm.owner_of(lead) or lead.sdr_id or lead.closer_id or lead.impl_id or user_id
    if fit and owner_id:
        due = fit_op(due, owner_id)
    activity = V2Activity(lead_id=lead.id, owner_id=owner_id, type=type_, title=title[:MAX_TITLE],
                          due_at=due.replace(second=0, microsecond=0), kind=kind, template_id=template_id,
                          meeting_id=meeting_id, cadence_id=cadence_id, cadence_step=cadence_step,
                          created_at=now_br(), created_by=user_id)
    db.session.add(activity)
    verb = "Criou automaticamente" if auto else "Agendou"
    _log(lead, f"{verb} {TYPES[type_]}: {activity.title} para {when_label(activity.due_at)}", user_id)
    return activity


def open_of(lead: V2Lead) -> list[V2Activity]:
    return (V2Activity.query.filter_by(lead_id=lead.id, done=False, cancelled=False)
            .order_by(V2Activity.due_at, V2Activity.id).all())


def shown_of(lead: V2Lead) -> list[V2Activity]:
    """Atividades abertas que a pessoa logada vê na ficha (2.0.0-alfa.147): só as que são dela e as em que ela já
    clicou em Ligar e falta o resultado. Líder e administrador veem as de todos."""
    from . import crm

    team = crm.is_team()
    return [a for a in open_of(lead) if team or (a.owner_id is not None and can_report(a, lead))]


def closed_of(lead: V2Lead) -> list[V2Activity]:
    return (V2Activity.query.filter(V2Activity.lead_id == lead.id,
                                    (V2Activity.done.is_(True)) | (V2Activity.cancelled.is_(True)))
            .order_by(V2Activity.done_at.desc()).all())


def cancel_open(lead: V2Lead, why: str, *, kinds=None, owner_id: int | None = None, exclude_kinds=(),
                keep_stage: str | None = None) -> int:
    """keep_stage: as que a cadência acabou de criar na etapa para onde o lead foi ("sdr:reagendar") ficam."""
    now, count = now_br(), 0
    for activity in open_of(lead):
        if keep_stage and activity.cadence_stage == keep_stage:
            continue
        if (kinds is not None and activity.kind not in kinds) or activity.kind in exclude_kinds:
            continue
        if owner_id is not None and activity.owner_id != owner_id:
            continue
        activity.cancelled, activity.done_at, activity.result_label = True, now, why
        count += 1
    return count


def close_rest(lead: V2Lead, why: str, current: int | None = None) -> None:
    """O lead avançou (2.0.0-alfa.135): a atividade em que a pessoa trabalha continua aberta até ela marcar o check. Só
    encerra o que perdeu o sentido: o envio de WhatsApp da prospecção que não saiu, a confirmação de uma reunião anterior e
    os próximos passos da cadência. current: o passo em que a ação foi feita (sem ele, o primeiro em aberto)."""
    now, opened = now_br(), open_of(lead)
    steps = [a.id for a in opened if a.cadence_id and a.kind not in T_KINDS]
    here = current if current in steps else (steps[0] if steps else None)
    for activity in opened:
        if activity.id == current:
            continue
        if activity.kind in ("wa_send", "confirm") or (activity.id in steps and activity.id != here
                                                       and activity.due_at > now):
            activity.cancelled, activity.done_at, activity.result_label = True, now, why


def before_meeting(activity: V2Activity, lead: V2Lead) -> bool:
    """Atividade que já existia (ou mensagem que já tinha saído) quando uma reunião do lead foi agendada."""
    if activity.kind in ("meeting", "confirm") or (activity.cadence_stage or "").startswith(("sdr:reuniao", "sdr:realizada", "vendas:")):
        return False
    since = activity.wait_from or activity.created_at
    return since is not None and db.session.query(
        V2Meeting.query.filter(V2Meeting.lead_id == lead.id, V2Meeting.created_at > since).exists()).scalar()


def from_prospecting(activity: V2Activity, lead: V2Lead) -> bool:
    """Atividade da prospecção (de antes da primeira reunião do lead), mesmo quando o SDR também é o closer dele."""
    return before_meeting(activity, lead) and not db.session.query(
        V2Meeting.query.filter(V2Meeting.lead_id == lead.id, V2Meeting.created_at <= activity.created_at).exists()).scalar()


def start_contact(lead: V2Lead, user_id: int | None) -> V2Activity | None:
    """Lead novo → Tentativa de contato: cria a T1 (primeiro passo da cadência padrão) ou, com outra cadência escolhida
    para o lead, todos os passos dela."""
    if any(a.kind in T_KINDS for a in open_of(lead)):
        return None
    cadence = cadence_of(lead)
    if cadence is not None and not cadence.is_default:
        return apply_cadence(lead, cadence, user_id)
    step = (cadence.steps[0] if cadence and cadence.steps else
            {"type": "ligacao", "title": "T1 - Primeira tentativa de ligação"})
    owner = lead.sdr_id or ver_como.person_id(user_id)
    return create(lead, step.get("type", "ligacao"), step["title"], now_br() + timedelta(minutes=15), owner, user_id,
                  kind="t1", cadence_id=cadence.id if cadence else None, cadence_step=0, auto=True)


def start_onboarding(lead: V2Lead, user_id: int | None) -> V2Activity | None:
    """Contrato ganho → Início do onboarding: cria para o implantador a atividade de boas-vindas, no horário de
    operação dele."""
    from . import crm

    if lead.impl_id is None:
        return None
    db.session.flush()
    return create(lead, "ligacao_whatsapp", crm.ONB_WELCOME, now_br() + timedelta(minutes=15), lead.impl_id, user_id,
                  kind="onb", auto=True)


def _t2_step() -> dict:
    cadence = default_cadence()
    steps = cadence.steps if cadence else []
    return steps[1] if len(steps) > 1 else {"type": "ligacao", "title": "T2 - Segunda tentativa de ligação"}


# ------------------------------------------------------------------ ganchos nas mudanças do funil (crm.py)

def on_stage(lead: V2Lead, funnel: str, from_stage: str | None, to_stage: str | None, user_id: int | None) -> None:
    from . import cadencia

    changed = from_stage != to_stage
    if changed and from_stage and (funnel, to_stage) != ("sdr", "reuniao"):  # em reuniao, on_meeting cuida
        cadencia.leave(lead, f"{funnel}:{from_stage}")
    _on_stage(lead, funnel, from_stage, to_stage, user_id)
    if changed and to_stage:
        cadencia.enter(lead, funnel, to_stage, user_id)


def _on_stage(lead: V2Lead, funnel: str, from_stage: str | None, to_stage: str | None, user_id: int | None) -> None:
    if funnel == "sdr":
        if from_stage == "novo" and to_stage == "tentativa":
            db.session.flush()
            start_contact(lead, user_id)
        if from_stage == "tentativa" and to_stage not in ("tentativa", "reuniao", "perdido"):
            close_rest(lead, "Encerrada: lead saiu de Tentativa de contato")  # em reuniao, on_meeting cuida
        if from_stage == "reuniao" and to_stage not in ("reuniao", "realizada"):
            cancel_open(lead, "Encerrada: reunião desmarcada", kinds=("meeting", "confirm"))
        if to_stage == "perdido":
            cancel_open(lead, "Cancelada: lead perdido")
    elif funnel == "onboarding":
        if to_stage in ("ganho", "perda"):
            cancel_open(lead, "Encerrada: onboarding concluído" if to_stage == "ganho" else
                        "Cancelada: franqueado perdido no onboarding")
        if from_stage is None and to_stage == "inicio":
            start_onboarding(lead, user_id)
    else:
        if to_stage in ("ganho", "perda"):
            cancel_open(lead, "Encerrada: contrato assinado" if to_stage == "ganho" else "Cancelada: lead perdido")
        if to_stage is None and lead.closer_id:
            cancel_open(lead, "Encerrada: saiu do funil de vendas", owner_id=lead.closer_id,
                        exclude_kinds=("meeting",), keep_stage=f"sdr:{lead.sdr_stage}")


def confirm_due(starts_at: datetime, now: datetime | None = None) -> datetime | None:
    """Confirmação de presença: às 9h do dia da reunião (ou 2h antes, se a reunião for cedo)."""
    now = now or now_br()
    due = datetime.combine(starts_at.date(), time(9, 0))
    if due >= starts_at - timedelta(hours=1):
        due = starts_at - timedelta(hours=2)
    if due < now:
        due = now + timedelta(minutes=15)
    return due if due < starts_at else None


def on_meeting(lead: V2Lead, meeting: V2Meeting, user_id: int | None, keep: int | None = None) -> None:
    """Reunião agendada: cria a reunião do closer e a confirmação do SDR. As atividades abertas seguem até alguém
    marcar o check (2.0.0-alfa.135). keep: a atividade em que a reunião foi agendada."""
    from . import cadencia

    db.session.flush()
    close_rest(lead, "Encerrada: reunião agendada", keep)
    for stage in ("tentativa", "retorno", "reagendar"):
        cadencia.leave(lead, f"sdr:{stage}", keep)
    first = lead.name.split()[0] if lead.name else "o potencial franqueado"
    # 2.0.0-alfa.91: da segunda reunião em diante, a atividade diz que é remarcação e qual
    before = V2Meeting.query.filter(V2Meeting.lead_id == lead.id, V2Meeting.id != meeting.id).count()
    title = f"Remarcação de reunião ({before})" if before else f"Reunião com {first}"
    create(lead, "video", title, meeting.starts_at, meeting.closer_id, user_id, kind="meeting",
           meeting_id=meeting.id, auto=True, fit=False)
    due = confirm_due(meeting.starts_at)
    if due is not None:
        # confirmação de presença só por WhatsApp (2.0.0-alfa.72)
        create(lead, "whatsapp", "Confirmar presença na reunião", due, meeting.sdr_id, user_id,
               kind="confirm", meeting_id=meeting.id, auto=True, fit=False)


def on_meeting_replaced(meeting: V2Meeting, why: str = "Encerrada: reunião remarcada", status: str = "noshow_lead") -> None:
    """Reunião remarcada (2.0.0-alfa.91) ou cancelada (2.0.0-alfa.92): a atividade da reunião antiga é cancelada com o no-show dela
    e a confirmação de presença dela, encerrada."""
    from . import crm

    for activity in V2Activity.query.filter_by(meeting_id=meeting.id, done=False, cancelled=False):
        activity.cancelled, activity.done_at = True, now_br()
        activity.result_label = crm.MEETING_STATUS[status] if activity.kind == "meeting" else why


MEETING_LABEL = {"compareceu": "Compareceu", "noshow_lead": "Não compareceu · No-show potencial franqueado",
                 "noshow_closer": "No-show closer"}


def on_meeting_result(lead: V2Lead, meeting: V2Meeting, status: str, user_id: int | None) -> None:
    """Resultado registrado pelo closer: a reunião do closer fica concluída e a confirmação do SDR, encerrada."""
    now = now_br()
    for activity in V2Activity.query.filter_by(meeting_id=meeting.id, done=False, cancelled=False):
        if activity.kind == "meeting":
            activity.done, activity.done_at, activity.done_by = True, now, user_id
            activity.result, activity.result_label = f"meet_{status}", MEETING_LABEL.get(status)
        else:
            activity.cancelled, activity.done_at = True, now
            activity.result_label = "Encerrada: reunião registrada pelo closer"


COF_KIND, COF_TITLE, COF_MINUTES = "cof", "Enviar COF", 10
COF_DAYS = 10
# 2.0.0-alfa.197: criada sozinha com a COF enviada, sem perguntar nada (cof_due)
COF_NEXT = {"type": "ligacao_whatsapp", "cof": True, "title": "Prazo da COF: falar sobre o vencimento dos 10 dias"}


def cof_due(owner_id: int | None, now: datetime | None = None) -> datetime:
    """Dez dias depois do envio da COF (now), às 10h ou, se o prazo terminar mais tarde, na hora em que ele termina (alfa.208). Se
    cair em fim de semana, feriado, dia em que a pessoa não trabalha ou depois do expediente, vai para o próximo dia útil."""
    from ..goals import HOLIDAYS_KEY
    from ..models import AppSetting
    from .onboarding import DaysOff

    # só lê a lista: onboarding.days_off também recalcularia os cronogramas
    off, op = DaysOff(AppSetting.get(HOLIDAYS_KEY)), op_of(owner_id)
    sent = now or now_br()
    ends = sent.hour * 60 + sent.minute + (1 if sent.second or sent.microsecond else 0)
    start, end = _hm(op["start"]), _hm(op["end"])
    usual = 10 * 60 if start <= 10 * 60 < end else start
    day = release = sent.date() + timedelta(days=COF_DAYS)
    for _ in range(60):
        if (day not in off and (day.weekday() in op["days"] or not set(op["days"]) & set(range(5)))
                and (day > release or ends < end)):
            break
        day += timedelta(days=1)
    return _at(day, max(usual, ends) if day == release else usual)


def cof_hold(activity: V2Activity, lead: V2Lead) -> str:
    """Quando libera a mensagem e a ligação da atividade Prazo da COF (2.0.0-alfa.208): só depois dos 10 dias do envio. Vazio:
    liberada, ou não é essa atividade."""
    from ..models import utcnow
    from . import cof_publico, cof_telas

    if message_slot(activity, lead) != "cof" or not cof_publico.ligado():
        return ""
    cof = cof_telas.atual(cof_telas.do_lead(lead))
    if cof is None:
        return ""
    released = cof_telas.liberado(cof.mandado_em)
    if released is None:
        return "10 dias após o envio da COF"
    return cof_telas.br(released, "%d/%m/%Y, às %H:%M") if released > utcnow() else ""


COF_HELD = "A mensagem e a ligação desta atividade só são liberadas quando termina o prazo de 10 dias da COF."


def align_cofs() -> int:
    """A atividade Prazo da COF não vence antes do fim do prazo, nem fica Aguardando resposta de uma mensagem mandada antes
    dele (2.0.0-alfa.208): as antigas, as com a data trocada à mão e as de quem recebeu uma nova COF voltam para a data certa."""
    from ..models import utcnow
    from . import cof_publico, cof_telas
    from .cof_models import V2CofEnvio

    if not cof_publico.ligado():
        return 0
    limit = utcnow() - timedelta(days=cof_telas.DIAS_PARA_ASSINAR)
    rows = (db.session.query(V2Activity, V2CofEnvio.mandado_em).join(V2CofEnvio, V2CofEnvio.lead_id == V2Activity.lead_id)
            .filter(V2Activity.title.like("Prazo da COF%"), V2Activity.done.is_(False), V2Activity.cancelled.is_(False),
                    V2CofEnvio.mandado_em > limit, V2CofEnvio.cancelada_em.is_(None), V2CofEnvio.excluido_em.is_(None)).all())
    count = 0
    for activity, sent in rows:
        sent = to_brasilia(sent)
        waiting = reply_status(activity) in ("aguardando", "nao_existe")
        if waiting or activity.due_at < (sent + timedelta(days=COF_DAYS)).replace(second=0, microsecond=0):
            if waiting:
                activity.wait_from = activity.no_wa_at = None
            activity.due_at = cof_due(activity.owner_id, sent)
            count += 1
    if count:
        db.session.commit()
    return count


def after_held(lead: V2Lead, meeting: V2Meeting, user_id: int | None) -> None:
    """Compareceu e a COF ainda não foi enviada (2.0.0-alfa.99; desde a 185, também a gerada e não mandada): o closer recebe Enviar COF na hora, com 10 minutos de prazo. O
    horário de operação não empurra o prazo: a reunião acabou de acontecer."""
    from . import cof_publico, cof_telas

    cof = cof_telas.atual(cof_telas.do_lead(lead))
    if not cof_publico.ligado() or (cof is not None and cof.foi_mandada) or any(a.kind == COF_KIND for a in open_of(lead)):
        return
    create(lead, "whatsapp", COF_TITLE, now_br() + timedelta(minutes=COF_MINUTES), lead.closer_id or meeting.closer_id,
           user_id, kind=COF_KIND, auto=True, fit=False)


def after_no_show(lead: V2Lead, status: str, user_id: int | None) -> None:
    label = "No-show potencial franqueado" if status == "noshow_lead" else "No-show closer"
    create(lead, "ligacao_whatsapp", f"Reagendar reunião ({label})", now_br() + timedelta(hours=1), lead.sdr_id,
           user_id, auto=True)


# ------------------------------------------------------------------ resultados

@dataclass
class Result:
    id: str
    label: str
    to: str | None = None  # etapa de destino
    loss: str | None = None  # motivo da perda
    next: dict | None = None  # {"type", "title", "hours" | "days"}
    meet: bool = False  # agenda a reunião (ganho do SDR)
    ret: bool = False  # retorno de contato: a pessoa informa quando
    no_next: bool = False
    auto: bool = False  # próximo passo criado pelo sistema (T2, envio de WhatsApp)
    hint: str = ""
    funnel: str = "sdr"
    pick: str | None = None  # quem a pessoa escolhe ao concluir: "implantador" (ganho) ou "consultor" (onboarding)
    note: str | None = None  # texto de baixo no lugar de "Move para …" (2.0.0-alfa.78)
    blocked: str = ""  # por que ainda não dá para escolher (2.0.0-alfa.99)
    qual: bool = False  # ligação que só se registra com a Qualificação SDR respondida (2.0.0-alfa.256)


def _no_talk(funnel: str) -> Result:
    """Não conectada fora da tentativa do SDR: segue na etapa, com nova tentativa que a pessoa pode ajustar."""
    return Result("nao_atendeu", "Não conectada", funnel=funnel, hint="Não conseguimos falar com a pessoa",
                  next={"type": "ligacao", "days": 1, "title": "Nova tentativa de contato"})


BACK_TO_SDR = 'Move automaticamente para "Reagendar" e volta para o SDR'


def _call_results(activity: V2Activity, lead: V2Lead) -> list[Result]:
    """Ligação da prospecção (2.0.0-alfa.261): as classificações são sempre as mesmas, na mesma ordem, em qualquer etapa e também
    na atividade criada à mão. A etapa só muda o que acontece com o lead depois de cada uma."""
    from . import crm

    stage, kind = lead.sdr_stage, activity.kind
    no = Result("nao_con", "Não conectada", hint="Não conseguimos falar com a pessoa")
    booked = Result("agendou", "Conectada · reunião agendada com o closer", no_next=True)
    refused = Result("sem_interesse", f"Conectada · {NOT_KEEN}")
    later = Result("ligar_depois", "Conectada · pediu para retornar contato")
    hung = Result("desligou", f"Conectada · {HUNG_UP}")
    wrong = Result("invalido", "Conectada · número errado / não é a pessoa")
    found = [no, booked, refused, later, hung, wrong]
    if stage in ("tentativa", "retorno", "reagendar"):
        no.auto = hung.auto = booked.meet = later.ret = True
        booked.to, later.to, refused.to, wrong.to = "reuniao", "retorno", "perdido", "perdido"
        refused.loss, wrong.loss = "Sem interesse no momento", "Contato inválido"
        # 2.0.0-alfa.159: a próxima tentativa já aparece em Próximo passo; aqui, só o que ele não mostra
        if stage == "tentativa" and kind == "t2":
            total, count = wa_every(), wa_count(lead.sdr_id) + 1
            if count >= total:
                no.hint += f" · {total} de {total} tentativas da T2: WhatsApp liberado, cria a atividade de envio"
            else:
                no.to, no.loss, no.auto = "perdido", "Não atende / sem retorno", False
                no.hint += f" · {count} de {total} tentativas da T2: WhatsApp não liberado (faltam {total - count})"
        elif next_cadence_step(activity) is not None:
            no.hint += " · segue para o próximo passo da cadência, já agendado"
        if not activity.manual:  # 2.0.0-alfa.256: na criada à mão, a qualificação não aparece nem é cobrada
            booked.qual = refused.qual = True
        return found
    # reunião já marcada (ou lead já com o closer, ganho ou perdido): só registra a ligação, e a reunião continua. Para remarcar ou
    # desmarcar, os botões da seção Reunião
    for result in found:
        result.no_next, result.note = True, ""
    if stage in ("reuniao", "realizada"):
        later.no_next, later.ret = False, True  # combina o retorno, sem mexer na reunião
        if stage == "reuniao" and before_meeting(activity, lead) and not activity.manual:
            booked.qual = refused.qual = True
        elif stage == "reuniao":
            meeting = crm.open_meeting(lead)
            if meeting is not None and not crm.meeting_passed(meeting):
                refused.to, refused.note, refused.no_next = "reagendar", BACK_TO_SDR, False
                refused.next = {"type": "ligacao", "hours": 1, "title": "Retomar contato (sem interesse na reunião)"}
    elif stage == "novo":
        booked.blocked = "Antes, mova o lead para Tentativa de contato"
    return found


def _sdr_results(activity: V2Activity, lead: V2Lead) -> list[Result]:
    """Atividade da prospecção sem ligação (WhatsApp, videoconferência, confirmação de presença)."""
    stage, kind = lead.sdr_stage, activity.kind
    out = []
    if stage in ("reuniao", "realizada") and before_meeting(activity, lead):
        # 2.0.0-alfa.135: a reunião já foi agendada por fora desta atividade; aqui só se registra o que aconteceu nela
        return [Result("agendou", "Reunião agendada com o closer", no_next=True, note="")]
    if kind == "wa_wait":
        out.append(Result("agendou", "Respondeu · reunião agendada com o closer", to="reuniao", meet=True,
                          no_next=True))
        out.append(Result("ligar_depois", "Respondeu · pediu para conversar depois", to="retorno", ret=True))
        out.append(Result("sem_interesse", "Respondeu · sem interesse", to="perdido",
                          loss="Sem interesse no momento"))
        out.append(Result("invalido", "Respondeu · número errado / não é a pessoa", to="perdido",
                          loss="Contato inválido"))
        out.append(Result("wa_nao", "Não respondeu ao WhatsApp", to="perdido", loss="Não atende / sem retorno",
                          hint="Encerrar agora, sem esperar o fim do prazo"))
        return out
    if kind == "confirm" or stage == "reuniao":
        # 2.0.0-alfa.78: pedir para reagendar e sem interesse levam o lead de volta para o SDR, em Reagendar (a
        # reunião é cancelada); "número inválido" saiu daqui
        again = Result("reagendar", "Potencial franqueado pediu para reagendar (antes da reunião)", to="reagendar",
                       next={"type": "ligacao", "hours": 1, "title": "Reagendar reunião"}, note=BACK_TO_SDR)
        if kind == "confirm":
            return [Result("confirmou", BY_LINK, no_next=True, blocked=ONLY_LINK), again,
                    Result("nao_confirmou", "Não confirmada", no_next=True, note="A reunião continua marcada")]
        return [Result("mantida", "Conversa feita, reunião mantida", no_next=True), again,
                Result("sem_interesse", "Sem interesse", to="reagendar", note=BACK_TO_SDR,
                       next={"type": "ligacao", "hours": 1, "title": "Retomar contato (sem interesse na reunião)"})]
    if stage not in ("tentativa", "retorno", "reagendar"):
        return out
    # 2.0.0-alfa.268: na da cadência dá para encerrar e seguir na etapa, e a próxima da sequência é criada
    done = [Result("feita", "Atividade feita, segue na mesma etapa")] if activity.cadence_task_id else []
    return done + [Result("agendou", "Reunião agendada com o closer", to="reuniao", meet=True, no_next=True),
            Result("ligar_depois", "Pediu para falar depois", to="retorno", ret=True),
            Result("sem_interesse", "Sem interesse", to="perdido", loss="Sem interesse no momento"),
            Result("invalido", "Número inválido / não é a pessoa", to="perdido", loss="Contato inválido")]


def _sales_results(lead: V2Lead) -> list[Result]:
    from . import crm

    stage = lead.sales_stage
    held = crm.held(lead)  # compareceu à reunião ou entrou direto em COF enviada (2.0.0-alfa.77)
    items = []
    if held:
        items += [
            Result("realizada", "COF enviada" if stage == "aguarda_cof" else "Reunião realizada · COF enviada", to="cof", funnel="vendas",
                   next=COF_NEXT),
            # já em Apto para CFE (o card vai sozinho no fim do prazo, 2.0.0-alfa.200): só marca o próximo passo
            Result("cfe", "Conversa feita, marcar alinhamentos finais", funnel="vendas",
                   next={"type": "video", "days": 2, "title": "Reunião de alinhamentos finais"}) if stage == "apto_cfe" else
            Result("cfe", "Prazo da COF cumprido · apto para CFE", to="apto_cfe", funnel="vendas",
                   next={"type": "video", "days": 2, "title": "Reunião de alinhamentos finais"}),
            Result("alinhado", "Alinhamentos finais feitos", to="alinhamentos", funnel="vendas",
                   next={"type": "whatsapp", "days": 1, "title": "Enviar contrato para assinatura"}),
            Result("contrato", "Contrato enviado para assinatura", to="assinatura", funnel="vendas",
                   next={"type": "ligacao_whatsapp", "days": 2, "title": "Acompanhar assinatura do contrato"}),
            Result("assinou", "Contrato assinado", to="ganho", funnel="vendas", pick="implantador",
                   hint="O lead vai para o onboarding com o implantador escolhido"),
        ]
    allowed_from = {"realizada": crm.BEFORE_COF, "cfe": ("cof", "apto_cfe"), "alinhado": ("apto_cfe",),
                    "contrato": ("apto_cfe", "alinhamentos"), "assinou": ("assinatura",)}
    items = [r for r in items if stage in allowed_from[r.id]]
    if items and stage in crm.BEFORE_COF and crm.cof_missing(lead):
        items[0].blocked = crm.COF_FIRST
    after = [r for r in items if r.to in crm.AFTER_COF]
    if after and (wait := crm.cof_wait(lead)):  # os 10 dias da COF ainda não passaram (2.0.0-alfa.201)
        for r in after:
            r.blocked = wait
    items.append(Result("seguir", "Conversa feita, segue na mesma etapa", funnel="vendas",
                        next={"type": "ligacao_whatsapp", "days": 2, "title": "Follow-up"}))
    if held:
        items.append(Result("desistiu", "Desistiu / sem fit", to="perda", loss="Desistiu do negócio", funnel="vendas"))
    return items


def _cof_results(lead: V2Lead) -> list[Result]:
    """Atividade Enviar COF (2.0.0-alfa.195): a COF foi enviada ou não precisa mais. O clique em Enviar pelo WhatsApp já
    conclui com a primeira (cof_enviada)."""
    from . import crm

    sent = Result("realizada", "COF enviada", funnel="vendas", no_next=True)  # reenvio: o lead já passou para COF
    if lead.sales_stage in crm.BEFORE_COF:
        sent = Result("realizada", "COF enviada", to="cof", funnel="vendas", next=COF_NEXT,
                      blocked=crm.COF_FIRST if crm.cof_missing(lead) else "")
    return [sent, Result("desistiu", "Envio não necessário: cliente não seguiu", to="perda", loss="Desistiu do negócio",
                         funnel="vendas")]


def cof_enviada(lead: V2Lead, user_id: int) -> str | None:
    """COF enviada pelo WhatsApp: a atividade Enviar COF em aberto é concluída como COF enviada (2.0.0-alfa.195)."""
    for activity in open_of(lead):
        if activity.kind == COF_KIND and can_complete(activity, lead):
            return complete(activity, lead, {"resultado": "realizada"}, user_id)
    return None


def _onb_results(lead: V2Lead) -> list[Result]:
    """Resultados das atividades do implantador (regras do protótipo, 5.1)."""
    follow = {"type": "ligacao_whatsapp", "days": 2, "title": "Follow-up do onboarding"}
    items = [Result("feita", "Atividade feita", funnel="onboarding", next=follow)]
    if lead.onb_stage == "inicio":
        items.append(Result("iniciada", "Implantação iniciada", to="implantacao", funnel="onboarding",
                            next={"type": "ligacao_whatsapp", "days": 2, "title": "Acompanhar a implantação"}))
    items.append(Result("concluido", "Onboarding concluído", to="ganho", funnel="onboarding", pick="consultor",
                        hint="O franqueado vai para o Ongoing com o consultor estratégico escolhido"))
    items.append(Result("desistiu", "Franqueado desistiu", to="perda", loss="Franqueado desistiu",
                        funnel="onboarding"))
    return items


def funnel_of(activity: V2Activity, lead: V2Lead) -> str:
    from . import crm

    if activity.kind in ("confirm", "wa_wait", "wa_send", "t1", "t2"):
        return "sdr"
    if lead.onb_stage in crm.ONB_OPEN:
        return "onboarding"
    if lead.sales_stage and from_prospecting(activity, lead):
        return "sdr"
    if lead.sales_stage and lead.sales_stage not in ("ganho", "perda") and activity.owner_id == lead.closer_id:
        return "vendas"
    if lead.sales_stage and lead.sdr_stage in ("reuniao", "realizada") and activity.owner_id != lead.sdr_id:
        return "vendas"
    return "sdr"


def results_for(activity: V2Activity, lead: V2Lead) -> list[Result]:
    from . import crm

    if activity.kind == "meeting":
        return []
    if activity.kind == COF_KIND and lead.sales_stage and lead.sales_stage not in ("ganho", "perda"):
        return _cof_results(lead)
    funnel = funnel_of(activity, lead)
    is_call = activity.type in HAS_CALL and activity.kind not in ("wa_wait", "wa_send", "confirm")
    if is_call and (funnel == "sdr" or lead.sales_stage == "reuniao" and not crm.held(lead)):  # antes de a reunião acontecer
        return _call_results(activity, lead)
    if funnel in ("onboarding", "vendas"):
        found = _onb_results(lead) if funnel == "onboarding" else _sales_results(lead)
        return ([_no_talk(funnel)] if activity.type in HAS_CALL else []) + found
    # 2.0.0-alfa.106: atividade do SDR que ficou aberta depois da parte dele (reunião realizada, por exemplo) não tem
    # resultado de prospecção: só se marca como feita, sem mexer na etapa
    return _sdr_results(activity, lead) or [Result("feita", "Atividade feita", no_next=True)]


def asks_report(results: list[Result], lead: V2Lead) -> bool:
    """A janela do resultado traz a Qualificação SDR aberta, para quem trabalha a prospecção do lead, enquanto ela não estiver
    preenchida (2.0.0-alfa.261)."""
    from . import crm

    return any(r.qual for r in results) and crm.qual_missing(lead) > 0 and crm.can_work_sdr(lead)


def shows_schedule(activity: V2Activity, lead: V2Lead, results: list[Result]) -> bool:
    """Agendamento da reunião já à vista na janela (2.0.0-alfa.261): não na ligação criada à mão, nem com uma videoconferência em
    aberto. Nesses casos, os campos só aparecem ao escolher Reunião agendada com o closer."""
    return (any(r.meet and r.qual for r in results) and not activity.manual
            and not any(a.type == "video" for a in open_of(lead)))


def stage_name(result: Result) -> str:
    from . import crm

    return crm.FUNNEL_LABELS[result.funnel].get(result.to, result.to or "")


def _owner_for(result: Result, activity: V2Activity, lead: V2Lead) -> int | None:
    if result.funnel == "onboarding":
        return lead.impl_id or activity.owner_id
    if result.ret and lead.sdr_stage in ("reuniao", "realizada"):
        return activity.owner_id or lead.sdr_id  # o retorno é de quem combinou: pode ser o closer
    return lead.closer_id if result.funnel == "vendas" else (lead.sdr_id or activity.owner_id)


def _stage_of(lead: V2Lead, funnel: str) -> str | None:
    return {"sdr": lead.sdr_stage, "vendas": lead.sales_stage, "onboarding": lead.onb_stage}[funnel]


def next_due(spec: dict, owner_id: int | None, now: datetime | None = None) -> datetime:
    now = now or now_br()
    if spec.get("hours"):
        due = now + timedelta(hours=spec["hours"])
        if due.hour >= 19:
            due = datetime.combine(now.date() + timedelta(days=1), time(9, 0))
    elif spec.get("days"):
        due = datetime.combine(now.date() + timedelta(days=spec["days"]), time(10, 0))
    else:
        due = now + timedelta(hours=2)
    return fit_op(due, owner_id)


RETURN_TITLE = "Retorno de contato"


def return_title(lead: V2Lead) -> str:
    """Retorno de contato numerado (2.0.0-alfa.65): Retorno de contato (1), (2)… pelos retornos já agendados do lead."""
    done = V2Activity.query.filter(V2Activity.lead_id == lead.id, V2Activity.title.like(f"{RETURN_TITLE}%")).count()
    return f"{RETURN_TITLE} ({done + 1})"


def suggestion(result: Result, activity: V2Activity, lead: V2Lead) -> dict | None:
    """Próximo passo sugerido pelo resultado (o formulário mostra e a pessoa pode mudar, menos no automático)."""
    from . import cadencia

    planned = cadencia.follow(result, activity, lead)
    if planned is not None:
        return planned or None
    if result.no_next or (result.to in ("perdido", "perda", "ganho")):
        return None
    owner = _owner_for(result, activity, lead)
    again = result.id in ("nao_con", "desligou")  # nova tentativa criada pelo sistema
    if again and next_cadence_step(activity) is not None:
        return None  # o próximo passo da cadência escolhida já está agendado (2.0.0-alfa.129)
    if again:
        due = slot_next(owner)
        if lead.sdr_stage == "tentativa" and activity.kind == "t1":
            step = _t2_step()
            return {"type": step.get("type", "ligacao"), "title": step["title"], "due": due, "auto": True,
                    "kind": "t2", "info": "Criada automaticamente · regra manhã/tarde no horário de operação"}
        if lead.sdr_stage == "tentativa" and activity.kind == "t2" and result.id == "nao_con":
            return {"type": "whatsapp", "title": "Enviar WhatsApp", "due": due, "auto": True, "kind": "wa_send",
                    "info": "Criada automaticamente · WhatsApp liberado pela intensidade de mensagens"}
        title = "Nova tentativa: reagendar reunião" if lead.sdr_stage == "reagendar" else \
            "Nova tentativa de retorno de contato" if lead.sdr_stage == "retorno" else "Nova tentativa de contato"
        return {"type": "ligacao", "title": title, "due": due, "auto": True,
                "info": "Criada automaticamente · regra manhã/tarde no horário de operação"}
    if result.ret:
        return {"type": "ligacao", "title": return_title(lead), "due": None, "need": True,
                "info": "Quando o potencial franqueado pediu para falar de novo?"}
    if result.next and result.next.get("cof"):
        return {"type": result.next["type"], "title": result.next["title"], "due": cof_due(owner), "auto": True,
                "owner": owner, "quiet": True}
    if result.next:
        return {"type": result.next["type"], "title": result.next["title"], "due": next_due(result.next, owner),
                "info": "Sugerido pela regra deste resultado"}
    return {"type": "ligacao_whatsapp", "title": "Follow-up", "due": next_due({"days": 1}, owner),
            "info": "Sugerido pela regra deste resultado"}


def parse_when(value) -> datetime | None:
    try:
        return datetime.strptime(str(value or "")[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


PAST = "Esse dia e horário já passaram: escolha uma data e hora a partir de agora."


def is_past(when: datetime) -> bool:
    """Antes do minuto atual (2.0.0-alfa.242): nenhuma atividade se agenda para trás."""
    return when < now_br().replace(second=0, microsecond=0)


def can_complete(activity: V2Activity, lead: V2Lead) -> bool:
    from . import crm

    return crm.is_team() or activity.owner_id == current_user.id or \
        (activity.owner_id is None and (crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead)))


def can_report(activity: V2Activity, lead: V2Lead, dialing: bool = False) -> bool:
    """Quem registra o resultado: quem conclui a atividade ou quem ligou por ela (2.0.0-alfa.123). dialing: a janela
    abre junto com a chamada, antes de a ligação estar gravada."""
    from . import crm, telefonia

    if can_complete(activity, lead):
        return True
    return (dialing and activity.type in HAS_CALL or any(map(ver_como.is_me, telefonia.dialed().get(activity.id, ())))) and (
        crm.can_work_sdr(lead) or crm.can_work_sales(lead) or crm.can_work_onb(lead))


def answered(activity: V2Activity) -> bool:
    """WhatsApp já em Respondido: a bolinha encerra na hora, sem perguntar o resultado (2.0.0-alfa.247). Com ligação junto ou
    na de enviar a COF, ainda há o que registrar."""
    return activity.type == "whatsapp" and activity.kind != COF_KIND and reply_status(activity) == "respondido"


def close_answered(activity: V2Activity, lead: V2Lead, user_id: int) -> str:
    from . import cadencia

    if not answered(activity):
        raise Refused("Essa atividade não está mais em Respondido. Atualize a página.")
    now = now_br()
    activity.done, activity.done_at, activity.done_by = True, now, user_id
    activity.result, activity.result_label = "feita", "Respondido"
    lead.updated_at = now
    cadencia.on_close(activity, lead, user_id)
    db.session.commit()
    return "Atividade encerrada." if open_of(lead) else "Atividade encerrada. O lead ficou sem próximo passo: agende uma atividade."


def complete(activity: V2Activity, lead: V2Lead, form, user_id: int) -> str:
    """Conclui a atividade com o resultado escolhido. Devolve a mensagem para a pessoa."""
    from . import cadencia, crm

    if not activity.is_open:
        raise Refused("Essa atividade já foi concluída.")
    if activity.kind == "meeting":
        raise Refused("Registre o resultado da reunião (compareceu ou no-show).")
    if activity.kind == "wa_send":
        raise Refused("Envie o WhatsApp para concluir esta atividade.")
    options = {r.id: r for r in results_for(activity, lead)}
    chosen, _, reason = form.get("resultado", "").partition(":")
    result = options.get(chosen)
    if result is None:
        raise Refused("Escolha o resultado da atividade.")
    if result.blocked:
        raise Refused(result.blocked)
    note = (form.get("obs") or "").strip()[:MAX_NOTE]
    if asks_report(list(options.values()), lead):  # vai junto com o resultado: se ele for recusado, nada é gravado
        crm.save_qualification(lead, form, user_id, activity=activity, commit=False)
        missing = crm.qual_missing(lead)
        if result.qual and missing:
            raise Refused("Preencha a Qualificação SDR para salvar este resultado: "
                          + ("falta 1 resposta." if missing == 1 else f"faltam {missing} respostas."))
    sug = suggestion(result, activity, lead)
    next_spec = None
    if sug is not None and not sug.get("auto"):
        type_ = form.get("prox_tipo") if form.get("prox_tipo") in TYPES else sug["type"]
        title = " ".join((form.get("prox_titulo") or sug["title"] or "").split())[:MAX_TITLE]
        due = parse_when(form.get("prox_quando")) or sug.get("due")
        if not title or due is None:
            raise Refused("Informe a data e a hora do retorno de contato." if sug.get("need") else
                          "Defina o próximo passo: o lead não pode ficar sem atividade.")
        if sug.get("need") and due <= now_br():
            raise Refused("O retorno de contato precisa ser em uma data e hora futuras.")
        if form.get("prox_quando") and is_past(due):
            raise Refused(PAST)
        owner = _owner_for(result, activity, lead)
        error = op_error(due, owner) if form.get("prox_quando") else ""
        if error:
            raise Refused(error)
        next_spec = {"type": type_, "title": title, "due": due, "owner": owner, "template": sug.get("template")}
    now = now_br()
    t2_count_msg = ""
    stage_before = _stage_of(lead, result.funnel)
    # 1) mover de etapa (pode recusar: nada muda)
    if result.meet:
        crm.schedule(lead, form, user_id, commit=False, activity=activity)
    elif result.to and result.to != stage_before:
        if result.funnel == "sdr":
            crm.move_sdr(lead, result.to, user_id, result.loss or "", note, commit=False, auto=result.id == "nao_con",
                         by_result=True)
        elif result.funnel == "onboarding":
            crm.move_onb(lead, result.to, user_id, result.loss or "", note, commit=False,
                         consultor=form.get("consultor"))
        else:
            crm.move_sales(lead, result.to, user_id, result.loss or "", note, commit=False,
                           implantador=form.get("implantador"))
    # 2) concluir (a mudança de etapa cancela as atividades abertas; esta foi concluída, não cancelada)
    activity.done, activity.done_at, activity.done_by, activity.cancelled = True, now, user_id, False
    activity.result, activity.note = result.id, note or None
    activity.result_label = result.label
    if result.id in NO_TALK and reason in REASONS:
        activity.result_label += f" · {REASONS[reason][0].lower()}{REASONS[reason][1:]}"
    # 3) intensidade de mensagens (T2 não conectada)
    if result.id == "nao_con" and activity.kind == "t2" and stage_before == "tentativa":
        data = config()
        total, key = wa_every(), str(lead.sdr_id)
        count = int(data["wa_count"].get(key, 0)) + 1
        if count >= total:
            data["wa_count"][key] = 0
            t2_count_msg = " · WhatsApp liberado (intensidade de mensagens)"
            _log(lead, f"WhatsApp liberado pela intensidade de mensagens: 1 envio a cada {total} tentativas de "
                       "ligação da T2", None, kind="whatsapp")
        else:
            data["wa_count"][key] = count
            t2_count_msg = f" · WhatsApp: {count} de {total} tentativas da T2"
        save_config(data, user_id, commit=False)
    # 4) próximo passo
    created = None
    if result.funnel == "onboarding":
        lead_open = lead.onb_stage in crm.ONB_OPEN
    else:
        lead_open = lead.sdr_stage != "perdido" and lead.sales_stage not in ("ganho", "perda")
    planned = [] if result.ret else cadencia.on_close(activity, lead, user_id)  # a sequência da cadência (2.0.0-alfa.268)
    if planned:
        created = planned[0]
    elif sug is not None and sug.get("cad"):
        pass  # as da nova etapa já foram criadas quando o lead entrou nela
    elif sug is not None and sug.get("auto") and lead_open:
        owner = sug.get("owner") or lead.sdr_id or activity.owner_id
        created = create(lead, sug["type"], sug["title"], sug["due"], owner, user_id, kind=sug.get("kind"),
                         template_id=sug.get("template"), auto=True, fit=False)
    elif next_spec is not None and lead_open:
        created = create(lead, next_spec["type"], next_spec["title"], next_spec["due"], next_spec["owner"], user_id,
                         template_id=next_spec["template"] if next_spec["type"] in HAS_WA else None,
                         fit=not form.get("prox_quando"))
    lead.updated_at = now
    stage_now = _stage_of(lead, result.funnel)
    # 5) cópia do que foi salvo, para abrir a atividade depois (2.0.0-alfa.260)
    detail = {}
    if result.qual and "qual" not in activity.saved:  # já estava preenchida antes desta ligação
        detail["qual"] = crm.qual_answers(lead)
    if stage_now != stage_before:
        detail["stage"] = crm.FUNNEL_LABELS[result.funnel].get(stage_now, stage_now)
    if created is not None:
        detail["next"] = {"title": created.title, "type": created.type, "due": created.due_at.strftime("%Y-%m-%dT%H:%M"),
                          "owner": created.owner_id}
    if detail:
        activity.save_detail(**detail)
    db.session.commit()
    message = "Atividade concluída"
    if stage_now != stage_before:
        labels = crm.FUNNEL_LABELS[result.funnel]
        message += f" · lead movido para {labels.get(stage_now, stage_now)}"
        if result.funnel == "vendas" and lead.onb_stage == "inicio":
            message += " · onboarding iniciado com o implantador"
    if created is not None and sug and sug.get("auto"):
        message += f" · {created.title} criada para {when_label(created.due_at)}"
    return message + t2_count_msg + "."


MEETING_LOCKED = "A atividade segue a reunião: use Remarcar ou Cancelar na seção Reunião da ficha do lead."


FREE_TEXT = "livre"  # opção Texto livre em Template da mensagem (2.0.0-alfa.258)


def schedule_from_form(lead: V2Lead, form, user_id: int, activity: V2Activity | None = None) -> V2Activity:
    """Agendar (ou editar) uma atividade à mão: tipo, o que fazer, quando e, para o time, o responsável."""
    from . import crm

    if activity is not None and activity.kind == "meeting":
        raise Refused(MEETING_LOCKED)
    type_ = form.get("tipo", "")
    if type_ not in TYPES:
        raise Refused("Escolha o tipo da atividade: WhatsApp, Ligação, Ligação + WhatsApp ou Videoconferência.")
    title = " ".join((form.get("titulo") or "").split())[:MAX_TITLE]
    due = parse_when(form.get("quando"))
    if not title or due is None:
        raise Refused("Informe o que fazer e quando.")
    # a atrasada pode ser editada (título, responsável) sem trocar a data
    if is_past(due) and (activity is None or due != activity.due_at.replace(second=0, microsecond=0)):
        raise Refused(PAST)
    # quem não é do time agenda para si (2.0.0-alfa.147: antes, com a reunião marcada, a do SDR ia para o closer)
    seen = ver_como.person_id(None)  # o admin master, na visão de outra pessoa, agenda para ela
    owner = seen or (crm.owner_of(lead) if crm.is_team() else None) or user_id
    if crm.is_team():
        picked = crm._user_id(form.get("responsavel"))
        if activity is None and not picked and seen is None:  # 2.0.0-alfa.235: o time sempre diz de quem é a atividade
            raise Refused("Escolha o responsável pela atividade.")
        owner = picked or owner
    if activity is not None and not (crm.is_team() and form.get("responsavel")):
        owner = activity.owner_id
    confirm = activity is not None and activity.kind == "confirm"  # aguarda o link, não uma resposta: pode reagendar
    if activity is not None and not confirm and reply_status(activity) == "aguardando":
        raise Refused("A atividade está aguardando a resposta do cliente: mude o status para Respondido antes de reagendar.")
    error = op_error(due, owner)
    if error:
        raise Refused(error)
    template_id, free = None, type_ in HAS_WA and form.get("mensagem") == FREE_TEXT and (activity is None or activity.manual)
    if type_ in HAS_WA and form.get("mensagem"):
        try:
            template_id = int(form.get("mensagem"))
        except ValueError:
            template_id = None
    if activity is None:
        if type_ in HAS_WA and not free and db.session.get(V2Template, template_id or 0) is None and manual_templates():
            raise Refused("Escolha a mensagem de WhatsApp da atividade.")  # 2.0.0-alfa.199
        activity = create(lead, type_, title, due, owner, user_id, template_id=template_id, fit=False)
        activity.manual, activity.free_text = True, free
    else:
        activity.free_text = free
        activity.type, activity.title, activity.due_at = type_, title, due
        activity.owner_id, activity.template_id = owner, template_id
        if not confirm:
            activity.wait_from = activity.replied_at = activity.no_wa_at = None  # começa de novo, sem mensagem enviada
        _log(lead, f"Reagendou {TYPES[type_]}: {title} para {when_label(due)}", user_id)
    lead.updated_at = now_br()
    db.session.commit()
    return activity


def delete(activity: V2Activity, lead: V2Lead, user_id: int) -> None:
    if activity.kind == "meeting":
        raise Refused(MEETING_LOCKED)
    activity.cancelled, activity.done_at, activity.result_label = True, now_br(), "Excluída"
    _log(lead, f"Excluiu a atividade {activity.title}", user_id)
    db.session.commit()


def apply_cadence(lead: V2Lead, cadence: V2Cadence, user_id: int | None) -> V2Activity | None:
    """Cria as atividades de uma cadência (dia 0 = agora; os outros dias às 10h), no horário do SDR. Devolve a
    primeira. Quem chama grava."""
    owner = lead.sdr_id or ver_como.person_id(user_id)
    now, first = now_br(), None
    for index, step in enumerate(cadence.steps):
        day = int(step.get("day") or 0)
        due = now + timedelta(minutes=15) if day == 0 else datetime.combine(now.date() + timedelta(days=day),
                                                                            time(10, 0))
        activity = create(lead, step.get("type") if step.get("type") in TYPES else "ligacao",
                          step.get("title") or "Passo", due, owner, user_id, cadence_id=cadence.id, cadence_step=index,
                          template_id=step.get("template"), auto=True)
        first = first or activity
    _log(lead, f"Cadência aplicada: {cadence.name} ({len(cadence.steps)} passos)", user_id)
    lead.updated_at = now
    return first


# ------------------------------------------------------------------ WhatsApp

def reply_status(activity: V2Activity) -> str | None:
    """Status da mensagem enviada na atividade: aguardando, respondido, nao_existe (o telefone não tem WhatsApp) ou None
    (nada enviado por ela). Confirmar presença fica só aguardando: quem encerra é o link (2.0.0-alfa.167)."""
    if not activity.is_open or not (activity.wait_from or activity.kind == "wa_wait"):
        return None
    if activity.kind == "confirm":
        return "aguardando"
    return "nao_existe" if activity.no_wa_at else "respondido" if activity.replied_at else "aguardando"


def loses_without_reply(activity: V2Activity, lead: V2Lead) -> bool:
    """Sem resposta no prazo, o lead vai sozinho para Perdido? Só na prospecção do SDR: com reunião marcada, com o
    closer ou no onboarding, o lead já avançou e a falta de uma resposta não pode tirá-lo do funil."""
    from . import cadencia

    if lead.sales_stage or lead.onb_stage or activity.kind in ("confirm", "meeting") or cadencia.continues(activity, lead):
        return False
    if lead.sdr_stage == "tentativa":
        return True
    # mensagem de antes de uma reunião agendada: a pessoa respondeu, o prazo dela não derruba mais o lead (alfa.135)
    return (activity.kind != "wa_wait" and lead.sdr_stage in ("retorno", "reagendar")
            and not before_meeting(activity, lead))


def reply_tip(activity: V2Activity, lead: V2Lead) -> str:
    if reply_status(activity) == "nao_existe":
        return ("Este telefone não tem WhatsApp, e o prazo de resposta parou. Fale por ligação e conclua a atividade com o "
                "resultado. Se corrigir o telefone do lead, use Reenviar mensagem.")
    from . import cadencia

    text = 'Caso o cliente responda a mensagem, mude o status para "Respondido".'
    if cadencia.continues(activity, lead):
        return text + " Sem isso, em 2 dias úteis a atividade é encerrada sozinha e a cadência segue."
    if loses_without_reply(activity, lead):
        return text + " Sem isso, em 2 dias úteis o lead vai automaticamente para Perdido, como sem resposta."
    return text + " O prazo de resposta é de 2 dias úteis."


def set_reply(activity: V2Activity, lead: V2Lead, status: str, user_id: int) -> str:
    """Muda o status da mensagem enviada: respondido ou não existe (param o prazo), ou de volta para aguardando."""
    now, current = now_br(), reply_status(activity)
    if current is None or activity.kind == "confirm" or status not in ("respondido", "aguardando", "nao_existe"):
        raise Refused("Esta atividade não tem mensagem aguardando resposta.")
    if status == current:
        return "Nada mudou."
    if status == "aguardando" and activity.due_at <= now:
        raise Refused("O prazo de resposta já passou: conclua a atividade com o resultado.")
    activity.replied_at = now if status == "respondido" else None
    activity.no_wa_at = now if status == "nao_existe" else None
    what = {"respondido": "o cliente respondeu a mensagem", "nao_existe": "o telefone não existe no WhatsApp",
            "aguardando": "voltou para Aguardando resposta"}[status]
    _log(lead, f"{activity.title}: {what}", user_id, kind="whatsapp")
    lead.updated_at = now
    db.session.commit()
    return {"respondido": "Status: Respondido. Quando terminar a conversa, conclua a atividade com o resultado.",
            "nao_existe": "Status: Não existe. O prazo de resposta parou; fale por ligação e conclua a atividade.",
            "aguardando": "Status: Aguardando resposta."}[status]


def wa_locked(lead: V2Lead, activity: V2Activity | None = None) -> bool:
    """No funil de prospecção, enquanto o lead não respondeu (Lead novo e Tentativa de contato), o contato é só por
    ligação: o WhatsApp só sai pela atividade de envio liberada pela intensidade de mensagens ou pela que a pessoa
    agendou à mão (2.0.0-alfa.259) ou a cadência criou (2.0.0-alfa.268)."""
    if activity is not None and (activity.kind == "wa_send" or activity.manual or activity.cadence_task_id or reply_status(activity)):
        return False
    return not lead.sales_stage and lead.sdr_stage in ("novo", "tentativa")


def lock_tip(lead: V2Lead) -> str:
    if any(a.kind == "wa_wait" for a in open_of(lead)):
        return "WhatsApp já enviado para este lead: aguardando a resposta (prazo de 2 dias úteis)"
    return ("WhatsApp bloqueado nesta etapa: o contato é só por ligação. O envio só é liberado quando a T2 não conecta, "
            f"pela intensidade de mensagens (1 envio a cada {wa_every()} tentativas de ligação da T2)")


def variables(lead: V2Lead, now: datetime | None = None, sender=None) -> dict:
    """Valor de cada variável neste lead. Sem reunião marcada (ou sem link), as dela ficam de fora."""
    from . import confirmacao, crm

    now = now or now_br()
    names = crm.people()
    sdr = names.get(lead.sdr_id)
    closer = names.get(lead.closer_id)
    meeting = crm.open_meeting(lead)
    if meeting is not None:
        day = meeting.starts_at.date()
        data = "hoje" if day == now.date() else "amanhã" if day == now.date() + timedelta(days=1) else \
            f"{WEEKDAYS_LONG[day.weekday()].lower()}, {day:%d/%m}"
        hora = meeting.starts_at.strftime("%Hh%M").replace("h00", "h")
        week = WEEKDAYS_LONG[day.weekday()].lower() + ("-feira" if day.weekday() < 5 else "")
        about = {"data_reuniao": data, "dia_semana": week, "hora_reuniao": hora, "link_confirmacao": confirmacao.link(meeting)}
        if meeting.link:
            about["link_reuniao"] = meeting.link
    else:
        about = {}
    me = sender.display_name.split()[0] if sender else ""
    return {"primeiro_nome": (lead.name or "").split()[0] if lead.name else "",
            "nome_completo": lead.name or "",
            "saudacao": "Bom dia" if now.hour < 12 else "Boa tarde" if now.hour < 18 else "Boa noite",
            "sdr": sdr.display_name.split()[0] if sdr else me, "remetente": me,
            "closer": closer.display_name if closer else "nosso especialista",
            **about}


def message_text(text: str, activity: V2Activity | None) -> str:
    """Em Confirmar presença, o link de confirmação vai sempre, mesmo que a mensagem não o tenha."""
    if activity is not None and activity.kind == "confirm" and CONFIRM_VAR not in re.sub(r"\s", "", text or ""):
        return (text or "").rstrip() + CONFIRM_TEXT
    return text


def draw(template: V2Template, activity: V2Activity | None, lead: V2Lead, sender, pick: int | None = None) -> str:
    """Sorteia uma das variações da mensagem (ou usa a `pick`, que a pessoa viu na janela) e preenche as variáveis. Não
    deixa sair mensagem com variável vazia."""
    options = variations(template)
    text = message_text(options[pick] if pick is not None and 0 <= pick < len(options) else random.choice(options), activity)
    ready, missing = _filled(text, variables(lead, sender=sender))
    if missing:
        raise Refused(f"A mensagem {template.title} usa {missing}, e este lead ainda não tem. "
                      + ("Edite a atividade e escolha outra mensagem." if activity is not None else "Escolha outra mensagem."))
    return ready


def _filled(text: str, values: dict) -> tuple[str, str]:
    """O texto com as variáveis preenchidas e o que falta no lead para ele ("" quando não falta nada)."""
    used = template_vars(text)
    if "dia_semana" in used and "data_reuniao" in values:  # 2.0.0-alfa.189: "quarta, 30/12" repetiria o dia da semana
        values = {**values, "data_reuniao": values["data_reuniao"].split(", ")[-1]}
    return fill(text, values), " e ".join(MISSING.get(v, v) for v in used if v not in values)


# Contato feito pelos ícones ao lado do telefone (2.0.0-alfa.208): não é de nenhuma atividade agendada, então cria uma já
# concluída, só para o registro. Não muda a etapa nem abre prazo de resposta.
CONTACT_KIND = "contato"


CONTACT_OPTIONS = 6  # quantas variações de cada mensagem vão para a janela (botão Outra variação)


def contact_messages(lead: V2Lead, sender) -> list[dict]:
    """As mensagens cadastradas, com algumas variações já preenchidas com os dados do lead; `missing`: por que ainda não dá
    para mandar."""
    values, out = variables(lead, sender=sender), []
    for template in sorted(templates(), key=lambda t: t.title.casefold()):
        found = variations(template)
        picks = random.sample(range(len(found)), min(CONTACT_OPTIONS, len(found)))
        filled = [_filled(found[i], values) for i in picks]
        missing = filled[0][1]
        out.append({"id": f"{template.id}:{picks[0]}", "title": template.title, "missing": missing,
                    "vars": template_vars(template.text), "options": [] if missing else [text for text, gap in filled if not gap]})
    return sorted(out, key=lambda m: bool(m["missing"]))


def contact_variables(lead: V2Lead, sender) -> list[dict]:
    """As variáveis com o valor neste lead (vazio: o lead ainda não tem). As que ele tem vêm primeiro."""
    values = variables(lead, sender=sender)
    out = [{"name": name, "label": label.split(" (")[0], "value": values.get(name, "")} for name, label in VARS]
    return sorted(out, key=lambda v: not v["value"])


def contact_text(text: str, lead: V2Lead, sender) -> str:
    """O texto que a pessoa deixou na janela. Variável digitada à mão também é preenchida."""
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        raise Refused("Escolha uma mensagem ou escreva o texto.")
    if len(text) > 4000:
        raise Refused("A mensagem passou de 4.000 letras. Diminua o texto.")
    ready, missing = _filled(text, variables(lead, sender=sender))
    if missing:
        raise Refused(f"O texto usa {missing}, e este lead ainda não tem.")
    return ready


def log_contact(lead: V2Lead, type_: str, user_id: int, template: V2Template | None = None) -> V2Activity:
    now = now_br()
    title = (f"WhatsApp: {template.title}" if template is not None else
             "WhatsApp para o potencial franqueado" if type_ == "whatsapp" else "Ligação para o potencial franqueado")
    activity = V2Activity(lead_id=lead.id, owner_id=ver_como.person_id(user_id), type=type_, title=title[:MAX_TITLE],
                          due_at=now.replace(second=0, microsecond=0), kind=CONTACT_KIND,
                          template_id=template.id if template is not None else None, created_at=now, created_by=user_id,
                          done=True, done_at=now, done_by=user_id, result="contato",
                          result_label="Mensagem enviada" if type_ == "whatsapp" else "Ligação feita")
    db.session.add(activity)
    if type_ == "whatsapp":
        message_sent(lead, user_id)
    lead.updated_at = now
    db.session.flush()
    return activity


def fill(text: str, values: dict) -> str:
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values.get(m.group(1), m.group(0)), text or "")


def wa_link(phone: str, text: str) -> str:
    from urllib.parse import quote

    digits = re.sub(r"\D", "", phone or "")
    if not digits.startswith("55"):
        digits = "55" + digits
    return f"https://wa.me/{digits}" + (f"?text={quote(text)}" if text else "")


def message_sent(lead: V2Lead, user_id: int, again: bool = False) -> None:
    """Clique que abre o WhatsApp com a mensagem: conta em Mensagens enviadas, no Painel (2.0.0-alfa.226)."""
    db.session.add(V2Message(user_id=user_id, lead_id=lead.id, at=now_br(), again=bool(again)))


def register_whatsapp(lead: V2Lead, activity: V2Activity, template: V2Template | None, user_id: int, again: bool = False) -> str:
    """Registra o envio. Na atividade de envio liberada pela intensidade: conclui e abre o prazo de 2 dias úteis.
    `again` (2.0.0-alfa.166): reenvio de quem está Aguardando resposta, que não renova o prazo."""
    now, status = now_br(), reply_status(activity)
    title = template.title if template is not None else "Texto livre"
    if again and status is None:
        raise Refused("Esta atividade não tem mensagem para reenviar.")
    if again and status == "aguardando":
        _log(lead, f"WhatsApp reenviado: {title}", user_id, kind="whatsapp")
        message_sent(lead, user_id, again=True)
        lead.updated_at = now
        db.session.commit()
        if activity.kind == "confirm":
            return "Mensagem reenviada · aguardando confirmação pelo link."
        return f"Mensagem reenviada · o prazo de resposta segue até {activity.due_at:%d/%m} às {activity.due_at:%H:%M}."
    if status == "aguardando":
        raise Refused("A mensagem desta atividade já foi enviada e está aguardando resposta.")
    _log(lead, f"WhatsApp {'reenviado' if again else 'enviado'}: {title}", user_id, kind="whatsapp")
    message_sent(lead, user_id, again)
    if activity.kind == "wa_send" and activity.is_open:
        due = wa_deadline(lead.sdr_id, now)
        activity.done, activity.done_at, activity.done_by = True, now, user_id
        activity.result, activity.result_label = "wa_env", "WhatsApp enviado"
        create(lead, "whatsapp", "Mensagem enviada", due, lead.sdr_id, user_id, kind="wa_wait", template_id=activity.template_id,
               auto=True, fit=False).wait_from = now
        _log(lead, f"Prazo de resposta do WhatsApp: {due:%d/%m} às {due:%H:%M} (2 dias úteis). Sem resposta até lá, "
                   "o lead vai automaticamente para Perdido.", None, kind="whatsapp")
        lead.updated_at = now
        db.session.commit()
        return f"WhatsApp registrado · prazo de resposta até {due:%d/%m} às {due:%H:%M}."
    if activity.is_open:
        # 2.0.0-alfa.87: a própria atividade fica Aguardando resposta, com o prazo de 2 dias úteis no lugar do dela
        due = wa_deadline(activity.owner_id or lead.sdr_id, now)
        if activity.kind == "confirm" and activity.meeting_id:
            meeting = db.session.get(V2Meeting, activity.meeting_id)
            if meeting is not None and now < meeting.starts_at < due:
                due = meeting.starts_at  # a confirmação só serve até a hora da reunião
        activity.wait_from, activity.replied_at, activity.no_wa_at, activity.due_at = now, None, None, due
        if loses_without_reply(activity, lead):
            _log(lead, f"Prazo de resposta da mensagem: {due:%d/%m} às {due:%H:%M} (2 dias úteis). Sem resposta até lá, "
                       "o lead vai automaticamente para Perdido.", None, kind="whatsapp")
        lead.updated_at = now
        db.session.commit()
        if activity.kind == "confirm":
            return "Mensagem registrada · aguardando confirmação pelo link."
        return f"Mensagem registrada · aguardando resposta até {due:%d/%m} às {due:%H:%M}."
    lead.updated_at = now
    db.session.commit()
    return "Mensagem registrada."


def expire_whatsapp() -> int:
    """Mensagem sem resposta em 2 dias úteis: o lead que está na prospecção do SDR vai sozinho para Perdido. Se a cadência
    ainda tem o que fazer na etapa, só a atividade é encerrada, e a sequência segue (2.0.0-alfa.268)."""
    from . import cadencia, crm

    now = now_br()
    waiting = (V2Activity.query.filter((V2Activity.kind == "wa_wait") | V2Activity.wait_from.isnot(None),
                                       V2Activity.replied_at.is_(None), V2Activity.no_wa_at.is_(None), V2Activity.done.is_(False),
                                       V2Activity.cancelled.is_(False), V2Activity.due_at <= now).all())
    count = 0
    for activity in waiting:
        lead = db.session.get(V2Lead, activity.lead_id)
        if lead is None:
            continue
        if cadencia.continues(activity, lead):
            activity.done, activity.done_at = True, now
            activity.result, activity.result_label = "wa_nao", "Sem resposta em 2 dias úteis (automático)"
            cadencia.on_close(activity, lead, activity.created_by)
            count += 1
            continue
        if not loses_without_reply(activity, lead):
            continue
        activity.done, activity.done_at = True, now
        activity.result, activity.result_label = "wa_nao", "Sem resposta em 2 dias úteis (automático)"
        lead.lost_reason = "Não atende / sem retorno"
        crm._set_sdr(lead, "perdido", None, "Motivo: Não atende / sem retorno · sem resposta ao WhatsApp em 2 dias "
                                            "úteis (automático)", now)
        count += 1
    if count:
        db.session.commit()
    return count


def release_cofs() -> int:
    """Prazo da COF cumprido (2.0.0-alfa.200): 10 dias depois do envio da COF (desde a 201), na mesma hora, o card vai
    sozinho de COF para Apto para CFE. COF gerada e não enviada não conta."""
    from ..models import utcnow
    from . import cof_telas, crm
    from .cof_models import V2CofEnvio

    limit = utcnow() - timedelta(days=cof_telas.DIAS_PARA_ASSINAR)
    ready = {lead_id for (lead_id,) in db.session.query(V2CofEnvio.lead_id).filter(
        V2CofEnvio.mandado_em <= limit, V2CofEnvio.cancelada_em.is_(None), V2CofEnvio.excluido_em.is_(None)).distinct()}
    if not ready:
        return 0
    waiting = V2Lead.query.filter(V2Lead.sales_stage == "cof", V2Lead.onb_stage.is_(None))
    if None not in ready:  # COF sem lead ligado (veio do envio-cof): vale pelo e-mail ou telefone, como na ficha
        waiting = waiting.filter(V2Lead.id.in_(ready))
    now, due = utcnow(), []
    for lead in waiting:
        cof = cof_telas.atual(cof_telas.do_lead(lead))
        released = cof_telas.liberado(cof.mandado_em) if cof is not None else None
        if released and released <= now:
            due.append((lead.id, cof_telas.br(cof.mandado_em)))
    count = 0
    for lead_id, sent in due:
        # duas telas abertas ao mesmo tempo: só a primeira move
        lead = (V2Lead.query.filter_by(id=lead_id, sales_stage="cof").populate_existing()
                .with_for_update(skip_locked=True).first())
        if lead is None:
            continue
        crm._set_sales(lead, "apto_cfe", None, f"Automático: 10 dias desde o envio da COF, em {sent}")
        db.session.commit()
        count += 1
    return count


def safe_expire() -> None:
    """Rotinas de prazo: rodam ao abrir as telas do CRM, com o sino (de tempos em tempos) e no agendador diário."""
    for routine in (expire_whatsapp, align_cofs, release_cofs):
        try:
            routine()
        except Exception:  # noqa: BLE001 - a tela não pode cair por causa da rotina
            db.session.rollback()
            current_app.logger.exception("Rotina de prazo falhou: %s", routine.__name__)


def wa_progress(sdrs: list[User]) -> list[dict]:
    total = wa_every()
    ready = dict(db.session.query(V2Activity.owner_id, db.func.count(V2Activity.id))
                 .filter(V2Activity.kind == "wa_send", V2Activity.done.is_(False), V2Activity.cancelled.is_(False))
                 .group_by(V2Activity.owner_id).all())
    return [{"user": u, "count": min(wa_count(u.id), total), "total": total, "ready": ready.get(u.id, 0),
             "pct": round(min(wa_count(u.id), total) * 100 / total)} for u in sdrs]


# ------------------------------------------------------------------ telas: listas e próximo passo

@dataclass
class NextStep:
    text: str
    late: bool = False
    today: bool = False
    icon: str = "calendar"


def with_activity(lead_ids) -> set[int]:
    """Leads que têm atividade aberta, de quem for (o alerta "Sem atividade agendada" do card)."""
    ids = list(lead_ids)
    rows = db.session.query(V2Activity.lead_id).filter(
        V2Activity.lead_id.in_(ids), V2Activity.done.is_(False), V2Activity.cancelled.is_(False)).distinct() if ids else []
    return {lead_id for (lead_id,) in rows}


def next_by_lead(lead_ids) -> dict[int, V2Activity]:
    """Próxima atividade de cada lead, entre as que a pessoa logada vê: só as dela, desde a 2.0.0-alfa.147; líder e administrador veem as de todos."""
    from . import crm

    ids = list(lead_ids)
    if not ids:
        return {}
    query = V2Activity.query.filter(V2Activity.lead_id.in_(ids), V2Activity.done.is_(False), V2Activity.cancelled.is_(False))
    if not crm.is_team():
        query = query.filter(V2Activity.owner_id == current_user.id)
    out = {}
    for activity in query.order_by(V2Activity.due_at, V2Activity.id).all():
        out.setdefault(activity.lead_id, activity)
    return out


def next_step(activity: V2Activity | None, now: datetime | None = None) -> NextStep | None:
    if activity is None:
        return None
    now = now or now_br()
    st = state(activity, now)
    return NextStep(text=line(activity, now), late=st == "late", today=st == "today",
                    icon=TYPE_ICONS.get(activity.type, "calendar"))


# Atividades por função (2.0.0-alfa.33): a tela abre dentro de SDR, de Closer ou do Onboarding no menu, e cada uma mostra
# as atividades que a pessoa faz naquele papel no lead (SDR, closer ou implantador dele)
ROLES = {"sdr": "sdr_id", "closer": "closer_id", "onboarding": "impl_id"}


def role_arg() -> str:
    """Função da tela de atividades: funcao no endereço; sem ele, a da pessoa (quem trabalha só o funil de vendas cai
    no Closer, quem só tem o onboarding no Onboarding, o resto no SDR)."""
    from flask import request

    from . import secoes

    role = request.args.get("funcao")
    if role in ROLES:
        return role
    sdr, closer = secoes.can("funil_sdr"), secoes.can("funil_vendas")
    if closer and not sdr:
        return "closer"
    if not sdr and not closer and secoes.can("onboarding"):
        return "onboarding"
    return "sdr"


def of_role(activity: V2Activity, lead: V2Lead, role: str) -> bool:
    """A atividade é do papel: o dono dela é o SDR, o closer ou o implantador do lead."""
    return activity.owner_id is not None and activity.owner_id == getattr(lead, ROLES[role])


def lead_in_role(lead: V2Lead, role: str) -> bool:
    """O lead está na fase do papel: funil de prospecção, de vendas ou de onboarding."""
    if role == "sdr":
        return not lead.sales_stage and not lead.onb_stage
    if role == "closer":
        return bool(lead.sales_stage) and not lead.onb_stage
    return bool(lead.onb_stage)


def visible_activities(owner_id: int | None = None):
    """Atividades abertas que a pessoa vê: as dela; o time vê todas (ou as de uma pessoa)."""
    from . import crm

    query = V2Activity.query.filter(V2Activity.done.is_(False), V2Activity.cancelled.is_(False))
    if crm.is_team():
        return query.filter(V2Activity.owner_id == owner_id) if owner_id else query
    return query.filter(V2Activity.owner_id == current_user.id)


def is_new(lead: V2Lead) -> bool:
    return not lead.sales_stage and lead.sdr_stage == "novo"


def is_open_lead(lead: V2Lead) -> bool:
    if lead.onb_stage:
        return lead.onb_stage in ("inicio", "implantacao")
    if lead.sales_stage:
        return lead.sales_stage not in ("ganho", "perda")
    return lead.sdr_stage != "perdido"


def open_filter():
    """Leads em aberto fora de Lead novo: em contato na prospecção, no funil de vendas ou no onboarding."""
    from sqlalchemy import or_

    return or_(V2Lead.sales_stage.is_(None) & ~V2Lead.sdr_stage.in_(("novo", "perdido")),
               V2Lead.onb_stage.is_(None) & V2Lead.sales_stage.isnot(None)
               & ~V2Lead.sales_stage.in_(("ganho", "perda")),
               V2Lead.onb_stage.in_(("inicio", "implantacao")))


def stale_leads(owner_id: int | None = None, limit: int = 50) -> list[V2Lead]:
    """Leads em aberto (fora de Lead novo) sem nenhuma atividade aberta: etapa sem atividade é negócio parado."""
    from sqlalchemy import exists, or_

    from . import crm

    has_open = exists().where((V2Activity.lead_id == V2Lead.id) & V2Activity.done.is_(False)
                              & V2Activity.cancelled.is_(False))
    query = crm.visible().filter(~has_open, V2Lead.sdr_id.isnot(None))
    query = query.filter(open_filter())
    if not crm.is_team():
        owner_id = current_user.id
    if owner_id:
        query = query.filter(or_(V2Lead.sales_stage.is_(None) & (V2Lead.sdr_id == owner_id),
                                 V2Lead.onb_stage.is_(None) & V2Lead.sales_stage.isnot(None)
                                 & (V2Lead.closer_id == owner_id),
                                 V2Lead.onb_stage.isnot(None) & (V2Lead.impl_id == owner_id)))
    return query.order_by(V2Lead.updated_at).limit(limit).all()


def calendar_weeks(year: int, month: int) -> list[list[date]]:
    first = date(year, month, 1)
    start = first - timedelta(days=first.weekday())
    return [[start + timedelta(days=w * 7 + d) for d in range(7)] for w in range(6)]

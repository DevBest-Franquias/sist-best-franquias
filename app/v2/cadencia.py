"""Cadências (2.0.0-alfa.268): atividades padronizadas que o sistema cria sozinho em cada pipeline.

Cada atividade da cadência (V2CadenceTask) diz o tipo, o que fazer, o responsável, o que a cria e para quando:
- gatilho "etapa": o lead entrou numa etapa do Kanban; gatilho "atividade": outra atividade da cadência foi encerrada;
- a sequência só segue enquanto o lead está na etapa em que começou. Ao sair dela, o que estava agendado para frente é
  cancelado (a que já venceu continua até alguém marcar o check). Retorno combinado com a pessoa também para a sequência;
- prazo D+N em dias úteis ou corridos (business_days), com o horário escolhido; dia ou hora sem expediente do responsável vai para o próximo;
- situação "teste": só cria quando um administrador ou líder move o lead ou encerra a atividade anterior.
As automações que já existiam (T1, T2, confirmação de presença, COF, onboarding) continuam em atividades.py."""

from datetime import date, datetime, timedelta

from flask import g
from flask_login import current_user

from .. import ver_como
from ..goals import HOLIDAYS_KEY, now_br
from ..models import User, db
from . import atividades as at
from .models import V2Activity, V2CadenceTask, V2Lead, V2Template

PIPELINES = {"sdr": "SDR", "vendas": "Closer", "onboarding": "Onboarding"}
OWNERS = {"quem": "Quem moveu o lead ou encerrou a anterior", "sdr": "SDR do lead", "closer": "Closer do lead",
          "implantador": "Implantador do lead", "pessoa": "Usuário específico"}
TRIGGERS = {"etapa": "Ao entrar em uma etapa", "atividade": "Ao encerrar outra atividade"}
TIMES = {"fixo": "Horário certo", "mesmo": "No mesmo horário em que for criada", "depois": "Alguns minutos depois",
         "inicio": "No início do expediente", "turno": "No turno contrário (manhã ou tarde)"}
COUNTS = {"uteis": "Dias úteis", "corridos": "Dias corridos"}
STATUS = {"teste": "Em teste", "ativa": "Ativa", "pausada": "Pausada"}
MAX_DAYS, MAX_MINUTES, NOW_MINUTES = 365, 1440, 15


# ------------------------------------------------------------------ cadastro

def stages(funnel: str) -> list[tuple[str, str]]:
    """Etapas que criam atividade. Lead novo fica de fora: espera o SDR começar o contato."""
    from . import crm

    return [(k, v) for k, v in crm.BOARDS[funnel][0] if (funnel, k) != ("sdr", "novo")]


def tasks(funnel: str | None = None) -> list[V2CadenceTask]:
    query = V2CadenceTask.query.filter_by(funnel=funnel) if funnel else V2CadenceTask.query
    return query.order_by(V2CadenceTask.days, V2CadenceTask.id).all()


def when_text(task: V2CadenceTask) -> str:
    more = {"fixo": f"às {task.time_value}", "mesmo": "no mesmo horário", "depois": f"{task.time_value} min depois",
            "inicio": "no início do expediente", "turno": "no turno contrário"}[task.time_rule]
    kind = ("dia útil", "dias úteis") if task.business_days else ("dia corrido", "dias corridos")
    return f"D+{task.days}{f' {kind[task.days > 1]}' if task.days else ''} · {more}"


def owner_text(task: V2CadenceTask, people: dict) -> str:
    if task.owner_rule == "pessoa":
        return people[task.owner_id].display_name if task.owner_id in people else "Usuário removido"
    return "Quem moveu ou encerrou" if task.owner_rule == "quem" else OWNERS[task.owner_rule]


def built_in(funnel: str) -> dict[str, list[dict]]:
    """O que o sistema já cria em cada etapa, com o tipo e a mensagem vinculada (2.0.0-alfa.269). field: o campo que troca a
    mensagem (atividades.save_slots); sem ele, a mensagem é a das telas da COF."""
    from . import crm

    chosen, default = at.slot_templates(), at.default_cadence()

    def item(type_, title, when, owner, slot=None):
        template = chosen[slot] if slot else None
        return {"type": type_, "title": title, "when": when, "owner": owner, "field": f"msg_{slot}" if slot else None,
                "template_id": template.id if template else None}

    if funnel == "vendas":
        return {"reuniao": [item("video", "Reunião com o potencial franqueado", "na data e hora da reunião", "Closer do lead")],
                "aguarda_cof": [item("whatsapp", at.COF_TITLE, f"{at.COF_MINUTES} min depois de o cliente comparecer", "Closer do lead")],
                "cof": [item("ligacao_whatsapp", "Prazo da COF", f"{at.COF_DAYS} dias depois do envio da COF", "Closer do lead", "cof")]}
    if funnel == "onboarding":
        return {"inicio": [item("ligacao_whatsapp", crm.ONB_WELCOME, "15 min depois de entrar na etapa", "Implantador do lead", "onb_inicio")]}
    first = []
    steps = (default.steps if default else [])[:2]
    for index, when in enumerate(("15 min depois de entrar na etapa", "no turno contrário, se a T1 não conectar")):
        step = steps[index] if index < len(steps) else {"type": "ligacao", "title": f"T{index + 1}"}
        row = {"attempt": index if index < len(steps) else None} | item(step.get("type") if step.get("type") in at.TYPES else "ligacao", step.get("title") or f"T{index + 1}", when, "SDR do lead")
        if row["type"] in at.HAS_WA:
            own = step.get("template") or (chosen["outras"].id if chosen["outras"] else None)
            row |= {"field": f"msg_cad_{default.id}_{index}", "template_id": own}
        first.append(row)
    return {"tentativa": first + [item("whatsapp", "Enviar WhatsApp", "se a T2 não conectar e o envio estiver liberado", "SDR do lead", "wa_send")],
            "retorno": [item("ligacao", at.RETURN_TITLE, "na data combinada com a pessoa", "SDR do lead")],
            "reagendar": [item("ligacao_whatsapp", "Reagendar reunião", "1 hora depois de um no-show", "SDR do lead", "no_show")],
            "reuniao": [item("whatsapp", "Confirmar presença na reunião", "às 9h do dia da reunião", "SDR do lead", "confirm")]}


def board(funnel: str, everything: bool) -> list[dict]:
    """As etapas do Kanban, com as atividades de cada uma e, recuadas, as que vêm depois delas."""
    found = [t for t in tasks(funnel) if everything or t.status == "ativa"]

    def branch(items, depth):
        out = []
        for task in items:
            out.append((task, depth))
            out += branch([t for t in found if t.trigger == "atividade" and t.after_id == task.id], depth + 1)
        return out

    auto = built_in(funnel)
    return [{"key": key, "label": label, "auto": auto.get(key, []),
             "rows": branch([t for t in found if t.trigger == "etapa" and t.stage == key], 0)} for key, label in stages(funnel)]


def _number(value, top: int, what: str) -> int:
    try:
        number = int(str(value or "").strip())
    except ValueError:
        number = -1
    if not 0 <= number <= top:
        raise at.Refused(f"{what}: use um número de 0 a {top}.")
    return number


def _after(task: V2CadenceTask, value, funnel: str) -> int:
    parent = db.session.get(V2CadenceTask, value or 0)
    if parent is None or parent.funnel != funnel:
        raise at.Refused("Escolha depois de qual atividade ela será criada.")
    step = parent
    while step is not None:  # não pode depender dela mesma, nem de uma que vem depois dela
        if task.id is not None and step.id == task.id:
            raise at.Refused("Essa atividade já vem depois desta: escolha outra.")
        step = db.session.get(V2CadenceTask, step.after_id) if step.trigger == "atividade" and step.after_id else None
    return parent.id


def save(task: V2CadenceTask | None, form, user_id: int) -> V2CadenceTask:
    from . import crm

    task = task or V2CadenceTask(created_at=now_br(), created_by=user_id)
    funnel, type_ = form.get("pipeline", ""), form.get("tipo", "")
    if funnel not in PIPELINES:
        raise at.Refused("Escolha o pipeline.")
    if type_ not in at.TYPES:
        raise at.Refused("Escolha o tipo da atividade.")
    if task.id is not None and funnel != task.funnel and V2CadenceTask.query.filter_by(after_id=task.id).count():
        raise at.Refused("Outra atividade é criada depois desta: mude ou exclua a outra antes de trocar o pipeline.")
    title = " ".join((form.get("titulo") or "").split())[:at.MAX_TITLE]
    if not title:
        raise at.Refused("Informe o que fazer.")
    template = db.session.get(V2Template, form.get("mensagem", type=int) or 0) if type_ in at.HAS_WA else None
    if type_ in at.HAS_WA and template is None:
        raise at.Refused("Escolha a mensagem de WhatsApp da atividade.")
    owner_rule, person = form.get("responsavel", ""), None
    if owner_rule not in OWNERS:
        raise at.Refused("Escolha o responsável.")
    if owner_rule == "pessoa":
        person = form.get("pessoa", type=int)
        if person not in {u.id for u in crm.team_choices()}:
            raise at.Refused("Escolha o usuário responsável.")
    trigger, stage, after = form.get("gatilho", ""), None, None
    if trigger == "etapa":
        stage = form.get(f"etapa_{funnel}", "")
        if stage not in dict(stages(funnel)):
            raise at.Refused("Escolha a etapa do Kanban.")
    elif trigger == "atividade":
        after = _after(task, form.get(f"depois_{funnel}", type=int), funnel)
    else:
        raise at.Refused("Escolha quando a atividade será criada.")
    days = _number(form.get("dias"), MAX_DAYS, "D +")
    if form.get("contagem") not in COUNTS:
        raise at.Refused("Escolha se o prazo conta dias úteis ou corridos.")
    rule, value = form.get("horario", ""), ""
    if rule not in TIMES:
        raise at.Refused("Escolha o horário.")
    if rule == "fixo":
        try:
            value = datetime.strptime(form.get("hora") or "", "%H:%M").strftime("%H:%M")
        except ValueError:
            raise at.Refused("Informe o horário certo da atividade.") from None
    elif rule == "depois":
        value = str(_number(form.get("minutos"), MAX_MINUTES, "Minutos depois"))
    status = form.get("situacao", "teste")
    if status not in STATUS:
        raise at.Refused("Escolha a situação.")
    task.funnel, task.type, task.title, task.template_id = funnel, type_, title, template.id if template else None
    task.owner_rule, task.owner_id = owner_rule, person
    task.trigger, task.stage, task.after_id = trigger, stage, after
    task.days, task.time_rule, task.time_value, task.status = days, rule, value, status
    task.business_days = form.get("contagem") == "uteis"
    task.updated_at, task.updated_by = now_br(), user_id
    db.session.add(task)
    db.session.commit()
    return task


def set_status(task: V2CadenceTask, status: str, user_id: int) -> None:
    if status not in STATUS:
        raise at.Refused("Escolha a situação.")
    task.status, task.updated_at, task.updated_by = status, now_br(), user_id
    db.session.commit()


def delete(task: V2CadenceTask) -> None:
    after = V2CadenceTask.query.filter_by(after_id=task.id).first()
    if after is not None:
        raise at.Refused(f"{after.title} é criada depois desta: mude ou exclua essa antes.")
    db.session.delete(task)
    db.session.commit()


# ------------------------------------------------------------------ criação das atividades

def _running(found, user_id: int | None) -> list[V2CadenceTask]:
    """As que valem agora: as ativas e, quando quem age é administrador ou líder, também as em teste."""
    from . import crm

    user = db.session.get(User, user_id) if user_id else None
    team = user is not None and crm.is_team(user)
    return [t for t in found if t.status == "ativa" or t.status == "teste" and team]


def entering(funnel: str, stage: str, user_id: int | None) -> list[V2CadenceTask]:
    return _running(V2CadenceTask.query.filter_by(funnel=funnel, trigger="etapa", stage=stage)
                    .order_by(V2CadenceTask.days, V2CadenceTask.id), user_id)


def following(activity: V2Activity, user_id: int | None) -> list[V2CadenceTask]:
    if not activity.cadence_task_id:
        return []
    return _running(V2CadenceTask.query.filter_by(trigger="atividade", after_id=activity.cadence_task_id)
                    .order_by(V2CadenceTask.days, V2CadenceTask.id), user_id)


def owner_for(task: V2CadenceTask, lead: V2Lead, user_id: int | None) -> int | None:
    """Sem ninguém no papel (ou com o usuário desativado), vazio: a atividade fica com quem cuida do lead."""
    if task.owner_rule == "pessoa":
        user = db.session.get(User, task.owner_id) if task.owner_id else None
        return user.id if user is not None and user.active else None
    if task.owner_rule == "quem":
        return ver_como.person_id(user_id) if user_id else None
    return {"sdr": lead.sdr_id, "closer": lead.closer_id, "implantador": lead.impl_id}[task.owner_rule]


def _calendar(op: dict):
    """Dia útil do responsável: dia de operação dele que não é feriado (a lista "Dias úteis e feriados" das Metas)."""
    from ..models import AppSetting
    from .onboarding import DaysOff

    off = DaysOff(AppSetting.get(HOLIDAYS_KEY))

    def working(day: date) -> bool:
        return day.weekday() in op["days"] and day not in off.names(day.year)

    def forward(day: date, n: int = 1) -> date:
        """O n-ésimo dia útil depois de day."""
        for _ in range(MAX_DAYS * 8):  # quem opera 1 dia por semana também chega ao D+365
            if n <= 0:
                break
            day += timedelta(days=1)
            n -= working(day)
        return day

    return working, forward


def due(task: V2CadenceTask, owner_id: int | None, now: datetime | None = None) -> datetime:
    """Data e hora da atividade: D+N em dias úteis ou corridos. Dia ou hora sem expediente vai para o próximo dia útil."""
    now, op = now or now_br(), at.op_of(owner_id)
    start, end = at._hm(op["start"]), at._hm(op["end"])
    working, forward = _calendar(op)
    day = forward(now.date(), task.days) if task.business_days else now.date() + timedelta(days=task.days)
    if task.time_rule in ("mesmo", "depois"):
        minutes = int(task.time_value or 0) if task.time_rule == "depois" else 0 if task.days else NOW_MINUTES
        when = datetime.combine(day, now.time()) + timedelta(minutes=minutes)
    else:
        afternoon = max(14 * 60, start)
        when = at._at(day, at._hm(task.time_value) if task.time_rule == "fixo" else
                      afternoon if task.time_rule == "turno" and now.hour < 12 and afternoon < end else start)
    if when < now or not working(when.date()):  # D+0 num horário que já passou, fim de semana ou feriado
        when = datetime.combine(forward(max(when, now).date()), when.time())
    minutes = when.hour * 60 + when.minute
    if minutes < start:
        return at._at(when.date(), start)
    return when.replace(second=0, microsecond=0) if minutes < end else at._at(forward(when.date()), start)


def _stage_key(lead: V2Lead, funnel: str) -> str:
    return f"{funnel}:{at._stage_of(lead, funnel)}"


def still_there(activity: V2Activity, lead: V2Lead) -> bool:
    """O lead continua na etapa em que a sequência desta atividade começou."""
    key = activity.cadence_stage
    return bool(key) and _stage_key(lead, key.split(":")[0]) == key


def _open_here(lead: V2Lead, key: str, skip: int | None = None) -> list[V2Activity]:
    return [a for a in at.open_of(lead) if a.cadence_stage == key and a.id != skip]


def _spawn(lead: V2Lead, found: list[V2CadenceTask], key: str, user_id: int | None) -> list[V2Activity]:
    already, made = {a.cadence_task_id for a in at.open_of(lead)}, []
    for task in found:
        if task.id in already:
            continue
        from . import crm

        owner = owner_for(task, lead, user_id) or crm.owner_of(lead) or lead.sdr_id or lead.closer_id or lead.impl_id or user_id
        activity = at.create(lead, task.type, task.title, due(task, owner), owner, user_id, template_id=task.template_id,
                             auto=True, fit=False)
        activity.cadence_task_id, activity.cadence_stage = task.id, key
        made.append(activity)
    return sorted(made, key=lambda a: a.due_at)


def enter(lead: V2Lead, funnel: str, stage: str, user_id: int | None) -> list[V2Activity]:
    """O lead entrou na etapa: cria as atividades dela."""
    found = entering(funnel, stage, user_id)
    if not found:
        return []
    db.session.flush()
    return _spawn(lead, found, f"{funnel}:{stage}", user_id)


def leave(lead: V2Lead, key: str, keep: int | None = None) -> None:
    """O lead saiu da etapa: o que a cadência tinha agendado para frente não vale mais. Continuam a que venceu, a em que a
    pessoa está trabalhando (keep) e a que já mandou mensagem."""
    now = now_br()
    for activity in _open_here(lead, key, keep):
        if activity.due_at > now and not at.reply_status(activity):
            activity.cancelled, activity.done_at, activity.result_label = True, now, "Encerrada: o lead mudou de etapa"


def on_close(activity: V2Activity, lead: V2Lead, user_id: int | None) -> list[V2Activity]:
    """A atividade foi encerrada: cria as que vêm depois dela, se o lead continua na etapa. Quem chama grava."""
    if not still_there(activity, lead):
        return []
    db.session.flush()
    return _spawn(lead, following(activity, user_id), activity.cadence_stage, user_id)


def continues(activity: V2Activity, lead: V2Lead) -> bool:
    """A sequência não termina nesta atividade: há outra depois dela ou já agendada na mesma etapa."""
    return still_there(activity, lead) and bool(following(activity, activity.created_by)
                                                or _open_here(lead, activity.cadence_stage, activity.id))


def follow(result, activity: V2Activity, lead: V2Lead) -> dict | None:
    """Próximo passo na janela do resultado, no lugar do sugerido. None: a cadência não muda nada; {}: já está agendado."""
    if result.ret or result.meet or (result.next and result.next.get("cof")):
        return None
    user = getattr(g, "ver_como_real", None) or current_user  # na visão de outra pessoa, quem age é o admin master
    if result.to and result.to != at._stage_of(lead, result.funnel):
        found = [] if result.to in ("perdido", "perda", "ganho") else entering(result.funnel, result.to, user.id)
    elif still_there(activity, lead):
        found = following(activity, user.id)
        if not found and _open_here(lead, activity.cadence_stage, activity.id):
            return {}
    else:
        found = []
    if not found:
        return None
    dues = {t.id: due(t, owner_for(t, lead, user.id) or activity.owner_id) for t in found}
    found.sort(key=lambda t: dues[t.id])
    more = f" e mais {len(found) - 1}" if len(found) > 1 else ""
    return {"type": found[0].type, "title": found[0].title + more, "due": dues[found[0].id], "auto": True, "cad": True,
            "info": "Criada automaticamente pela cadência"}

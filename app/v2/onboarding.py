"""Implantação do franqueado: cronograma de cada um, copiado de um modelo, e o painel por semana.

Um plano (v2_onb_plan) é um conjunto de etapas (v2_onb_step) com fase (semana 1 a 4), dia de início e de fim,
responsável e dependências. Sem lead, o plano é um modelo; com lead, é o cronograma daquele franqueado. As etapas
guardam dias (1 = dia do início), e a data sai do início do plano: mudar o início anda o cronograma inteiro.

Os dados do franqueado não são copiados: ficam no próprio lead (V2Lead.data) e no registro dele (V2LeadEvent), que é o
mesmo que o SDR e o closer abrem. A anotação de uma etapa é uma anotação do lead, com o número da etapa.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from flask import g
from sqlalchemy.exc import IntegrityError

from ..goals import HOLIDAYS_KEY, national_holidays, now_br
from ..models import AppSetting, db
from . import crm, secoes
from .crm import Refused
from .models import V2Lead, V2LeadEvent, V2OnbPlan, V2OnbStep

WEEKS = (1, 2, 3, 4)
DAYS = 30  # prazo padrão da implantação
MIN_DAYS, MAX_DAYS = 28, 180
MAX_STEP_DAY = 365
MAX_DESC = 6000
MAX_SUBTASKS = 40

# Dados da unidade, na ficha do lead (visíveis para todas as áreas): chave em V2Lead.data, nome, tipo
UNIT_FIELDS = [("onb_unidade", "Unidade", "text"), ("onb_cidade", "Cidade e estado", "text"),
               ("onb_cnpj", "CNPJ", "cnpj"), ("onb_email", "E-mail da unidade", "email"),
               ("onb_numero", "Número profissional", "phone"),
               ("onb_custo_cnpj", "Valor gasto na abertura do CNPJ", "money"),
               ("onb_custo_total", "Valor gasto no onboarding", "money")]

# Modelo sugerido da alfa.61, trocado na migração 19 pelo da Best Franquias (onb_modelo.py). Fica aqui porque a
# migração 18 ainda o usa em banco novo: (semana, título, dia de início, dia de fim, posições das dependências, descrição)
MODEL_NAME = "Implantação padrão (30 dias)"
MODEL_SEED = [
    (1, "Boas-vindas e reunião de início", 1, 2, (), "Apresentar o cronograma, os contatos e os próximos passos."),
    (1, "Conferir contrato, aditivos e pagamento", 1, 3, (), ""),
    (1, "Reunir dados e documentos do franqueado", 3, 7, (0,), ""),
    (2, "Abertura de CNPJ / Acréscimo de CNAE", 8, 14, (1, 2),
     "- Após assinatura do contrato e aditivos, e pagamento. CNAE necessário: 74.90-1-04 - Atividades de intermediação "
     "e agenciamento de serviços e negócios em geral, exceto imobiliários.\n"
     "- Sugerir que busque um contador para auxiliar.\n"
     "- Ver se no CNPJ do franqueado tem o CNAE necessário, que é o 74.90-1-04. Importante ressaltar que a decisão de "
     "se poderá ser usado o mesmo CNPJ é da Franqueadora, identificando se o negócio atual da empresa do Franqueado "
     "tem alguma relação com a da Franquia."),
    (2, "Cadastro do e-mail e da filial", 10, 11, (2,), ""),
    (2, "Cadastrar comissão do franqueado", 11, 12, (4,), ""),
    (2, "Acesso ao Bittrix", 11, 12, (4,), ""),
    (2, "Acesso ao HubSmart", 11, 12, (4,), ""),
    (2, "Acesso ao Split C e à Smart", 11, 12, (4,), ""),
    (2, "Treinamentos da Smart", 12, 14, (8,), ""),
    (3, "Treinamento presencial", 15, 16, (9,), ""),
    (3, "Definir número profissional", 15, 15, (), ""),
    (3, "Auxiliar na configuração do número profissional", 16, 17, (11,), ""),
    (3, "Enviar os acessos ao franqueado", 15, 16, (6, 7, 8), ""),
    (3, "Briefing e reunião de alinhamento", 18, 19, (), ""),
    (3, "Planejamento e execução", 19, 21, (14,), ""),
    (4, "Abertura de conta bancária", 22, 25, (3,), ""),
    (4, "Revisão final e entrega da unidade", 28, 30, (15, 16), ""),
]


# ------------------------------------------------------------------ quem mexe

def can_models() -> bool:
    """Modelos: quem tem o Onboarding no perfil (e não está como visualizador da tela de modelos)."""
    from . import acessos

    return secoes.can("onboarding") and (acessos.levels() or {}).get("onboarding.modelos") != "ver"


def can_edit(plan: V2OnbPlan) -> bool:
    if plan.lead_id is None:
        return can_models()
    lead = db.session.get(V2Lead, plan.lead_id)
    return lead is not None and crm.can_work_onb(lead)


# ------------------------------------------------------------------ etapas

def steps(plan: V2OnbPlan) -> list[V2OnbStep]:
    return (V2OnbStep.query.filter_by(plan_id=plan.id)
            .order_by(V2OnbStep.week, V2OnbStep.end_day, V2OnbStep.start_day, V2OnbStep.id).all())


def day_date(plan: V2OnbPlan, day: int) -> date | None:
    return plan.starts_on + timedelta(days=day - 1) if plan.starts_on else None


def date_day(plan: V2OnbPlan, value: date) -> int:
    return (value - plan.starts_on).days + 1


class DaysOff:
    """Dias sem expediente: fins de semana, feriados nacionais e a lista "Dias úteis e feriados" das Metas (feriado da
    cidade, emenda, recesso). Carnaval e Corpus Christi, que são facultativos, contam até a lista do ano ser preenchida
    sem eles."""

    OPTIONAL = ("Carnaval (segunda)", "Carnaval (terça)", "Corpus Christi")

    def __init__(self, saved: str | None = None, only_weekends: bool = False):
        self.saved = set()
        for part in (saved or "").split(","):
            try:
                self.saved.add(date.fromisoformat(part.strip()))
            except ValueError:
                continue
        self.only_weekends, self._years = only_weekends, {}

    def names(self, year: int) -> dict[date, str]:
        if self.only_weekends:
            return {}
        if year not in self._years:
            saved = {d for d in self.saved if d.year == year}
            found = {d: n for d, n in national_holidays(year).items()
                     if d in saved or not (saved and n in self.OPTIONAL)}
            self._years[year] = {**{d: "Sem expediente" for d in saved}, **found}
        return self._years[year]

    def __contains__(self, day: date) -> bool:
        return day.weekday() >= 5 or day in self.names(day.year)


WEEKENDS = DaysOff(only_weekends=True)
APPLIED_KEY = "onboarding.feriados"  # a lista das Metas com que os cronogramas foram calculados


def days_off() -> DaysOff:
    """O calendário de hoje. Se a lista das Metas mudou, antes recalcula os cronogramas em dias úteis (sem commit: a
    lista aplicada e as etapas vão juntas, ou nenhuma das duas)."""
    if "onb_days_off" not in g:
        current = AppSetting.get(HOLIDAYS_KEY) or ""
        g.onb_days_off = DaysOff(current)
        applied = AppSetting.query.filter_by(key=APPLIED_KEY).first()
        if applied is None:
            db.session.add(AppSetting(key=APPLIED_KEY, value=current))
        elif (applied.value or "") != current:
            applied = AppSetting.query.filter_by(key=APPLIED_KEY).populate_existing().with_for_update().one()
            if (applied.value or "") != current:  # ninguém recalculou enquanto esperava
                _recount(DaysOff(applied.value), g.onb_days_off)
                applied.value = current
        db.session.flush()
    return g.onb_days_off


def _recount(old: DaysOff, new: DaysOff) -> None:
    for plan in V2OnbPlan.query.filter(V2OnbPlan.starts_on.isnot(None), V2OnbPlan.workdays.is_(True)):
        for s in steps(plan):
            s.start_day = work_day(plan.starts_on, work_number(plan.starts_on, s.start_day, old), new)
            s.end_day = work_day(plan.starts_on, work_number(plan.starts_on, s.end_day, old), new)


def work_day(start: date, number: int, off: DaysOff = WEEKENDS) -> int:
    """Dia corrido (1 = início) do dia útil de número dado (1 = o início, ou o primeiro dia útil depois dele)."""
    day = 1
    while True:
        if start + timedelta(days=day - 1) not in off:
            number -= 1
            if number <= 0:
                return day
        day += 1


def work_number(start: date, day: int, off: DaysOff = WEEKENDS) -> int:
    """O contrário de work_day: o número do dia útil. Dia sem expediente conta como o dia útil anterior."""
    return max(sum(1 for n in range(day) if start + timedelta(days=n) not in off), 1)


def clock(plan: V2OnbPlan):
    """(dia da etapa → número que conta no prazo, o contrário). Só muda no cronograma com data em dias úteis: no modelo
    e em dias corridos o dia já é o número."""
    if not (plan.workdays and plan.starts_on):
        return (lambda n: n), (lambda n: n)
    start, off = plan.starts_on, days_off()
    return (lambda d: work_number(start, d, off)), (lambda n: work_day(start, n, off))


def suggest_start(week: int, end: int, before: list[int], workdays: bool) -> int:
    """Início de uma etapa que só tem prazo: o dia seguinte ao da última etapa que ela espera ou, sem dependência que
    caiba, o começo da semana dela. Os dias são números que contam no prazo."""
    if before and max(before) < end:
        return max(before) + 1
    return min((week - 1) * (5 if workdays else 7) + 1, end)


def parse_date(value) -> date:
    try:
        return date.fromisoformat(str(value or "").strip())
    except ValueError:
        raise Refused("Informe a data.") from None


def _int(value, label: str, low: int, high: int) -> int:
    try:
        number = int(str(value or "").strip())
    except ValueError:
        raise Refused(f"{label}: informe um número.") from None
    if not low <= number <= high:
        raise Refused(f"{label}: use um número de {low} a {high}.")
    return number


def _reaches(deps: dict[int, list[int]], start: int, target: int) -> bool:
    """start depende (direta ou indiretamente) de target?"""
    stack, seen = [start], set()
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(deps.get(node, []))
    return False


def _dependents(all_steps: list[V2OnbStep], step_id: int) -> list[V2OnbStep]:
    """Etapas que dependem desta, direta ou indiretamente."""
    deps = {s.id: s.dep_ids for s in all_steps}
    return [s for s in all_steps if s.id != step_id and _reaches(deps, s.id, step_id)]


def save_step(plan: V2OnbPlan, step: V2OnbStep | None, form, user_id: int) -> V2OnbStep:
    """Cria ou edita uma etapa (do modelo, em dias; do franqueado, em datas). Com "empurrar", as etapas em aberto que
    dependem dela andam os mesmos dias que o prazo andou. Não faz commit se recusar."""
    title = " ".join(str(form.get("titulo") or "").split())[:200]
    if not title:
        raise Refused("Informe o nome da etapa.")
    week = _int(form.get("semana"), "Semana", 1, 4)
    if plan.starts_on:
        end = date_day(plan, parse_date(form.get("prazo")))
        start = date_day(plan, parse_date(form.get("inicio"))) if form.get("inicio") else None
        if end < 1 or (start is not None and start < 1):
            raise Refused(f"A etapa não pode começar antes do início do onboarding ({plan.starts_on:%d/%m/%Y}).")
        if end > MAX_STEP_DAY:
            raise Refused("O prazo está longe demais do início do onboarding.")
    else:
        end = _int(form.get("prazo"), "Prazo", 0, MAX_STEP_DAY - 1) + 1  # na tela, 0 = no dia do início
        start = _int(form.get("inicio"), "Início", 0, MAX_STEP_DAY - 1) + 1 if form.get("inicio") else None
    if start is not None and end < start:
        raise Refused("O prazo não pode ser antes do início da etapa.")
    owner = crm._user_id(form.get("responsavel")) if form.get("responsavel") else None
    every = steps(plan)
    known = {s.id for s in every}
    deps = sorted({int(v) for v in form.getlist("depende") if str(v).isdigit()} & known)
    if step is not None:
        graph = {s.id: s.dep_ids for s in every}
        if step.id in deps or any(_reaches(graph, d, step.id) for d in deps):
            raise Refused("Essa dependência fecha um ciclo: a etapa acabaria dependendo dela mesma.")
    if start is None:
        number, back = clock(plan)
        start = min(back(suggest_start(week, number(end), [number(s.end_day) for s in every if s.id in deps],
                                       plan.workdays)), end)
    now = now_br()
    old_end = step.end_day if step is not None else None
    if step is None:
        step = V2OnbStep(plan_id=plan.id, created_at=now)
        db.session.add(step)
    step.title, step.week, step.start_day, step.end_day, step.owner_id = title, week, start, end, owner
    step.description = str(form.get("descricao") or "").strip()[:MAX_DESC] or None
    step.set_deps(deps)
    if "subtarefas" in form:
        _save_subtasks(step, form.get("subtarefas"))
    step.updated_at = plan.updated_at = now
    db.session.flush()
    moved = 0
    if old_end is not None and end != old_end:
        if form.get("empurrar"):
            for other in _dependents(steps(plan), step.id):
                if other.done_at:
                    continue
                if _push(plan, other, old_end, end):
                    moved += 1
        if plan.lead_id:
            text = (f"Prazo da etapa {title}: {day_date(plan, old_end):%d/%m/%Y} → {day_date(plan, end):%d/%m/%Y}")
            if moved:
                text += f" · {moved} {'etapa dependente acompanhou' if moved == 1 else 'etapas dependentes acompanharam'}"
            _log(plan, text, user_id)
    db.session.commit()
    return step


def _push(plan: V2OnbPlan, other: V2OnbStep, old_end: int, end: int) -> bool:
    """Anda uma etapa o tanto que o prazo da outra andou (em dias úteis, se o cronograma pula fim de semana)."""
    number, back = clock(plan)
    start, finish = number(other.start_day), number(other.end_day)
    delta = max(number(end) - number(old_end), 1 - start)  # nunca antes do dia 1
    if not delta:
        return False
    other.start_day, other.end_day = back(start + delta), back(finish + delta)
    return True


def _save_subtasks(step: V2OnbStep, raw) -> None:
    """Uma subtarefa por linha. A que continua com o mesmo texto continua feita."""
    old = {i["text"]: i for i in step.subtasks}
    texts = list(dict.fromkeys(t for t in (" ".join(line.split())[:200] for line in str(raw or "").splitlines()) if t))
    if len(texts) > MAX_SUBTASKS:
        raise Refused(f"Use até {MAX_SUBTASKS} subtarefas por etapa.")
    step.set_subtasks([old.get(t, {"text": t}) for t in texts])


def set_subtask(step: V2OnbStep, text: str, done: bool, user_id: int) -> None:
    plan = db.session.get(V2OnbPlan, step.plan_id)
    if plan.lead_id is None:
        raise Refused("Subtarefa de modelo não é concluída.")
    items = step.subtasks
    item = next((i for i in items if i["text"] == text), None)
    if item is None:
        raise Refused("Essa subtarefa não existe mais. Abra a etapa de novo.")
    if done:
        item.update(at=now_br().isoformat(timespec="minutes"), by=user_id)
        _begin(db.session.get(V2Lead, plan.lead_id), user_id)
    else:
        item.pop("at", None)
        item.pop("by", None)
    step.set_subtasks(items)
    step.updated_at = now_br()
    db.session.commit()


def delete_step(step: V2OnbStep, user_id: int) -> None:
    """Tira a etapa e as dependências dela. As anotações continuam no registro do lead."""
    plan = db.session.get(V2OnbPlan, step.plan_id)
    for other in steps(plan):
        if step.id in other.dep_ids:
            other.set_deps([d for d in other.dep_ids if d != step.id])
    if plan.lead_id:
        _log(plan, f"Etapa excluída do cronograma: {step.title}", user_id)
        V2LeadEvent.query.filter_by(onb_step_id=step.id).update({"onb_step_id": None})
    db.session.delete(step)
    db.session.commit()


def _log(plan: V2OnbPlan, text: str, user_id: int | None) -> None:
    db.session.add(V2LeadEvent(lead_id=plan.lead_id, at=now_br(), user_id=user_id, kind="dados",
                               funnel="onboarding", text=text))


def _begin(lead: V2Lead, user_id: int | None) -> None:
    """A implantação andou: o lead sai de Início do onboarding sozinho no funil."""
    if lead.onb_stage == "inicio":
        crm._set_onb(lead, "implantacao", user_id)


def set_done(step: V2OnbStep, done: bool, user_id: int) -> None:
    plan = db.session.get(V2OnbPlan, step.plan_id)
    if plan.lead_id is None:
        raise Refused("Etapa de modelo não é concluída.")
    if bool(step.done_at) == done:
        return
    step.done_at, step.done_by = (now_br(), user_id) if done else (None, None)
    _log(plan, f"Etapa {'concluída' if done else 'reaberta'}: {step.title}", user_id)
    if done:
        _begin(db.session.get(V2Lead, plan.lead_id), user_id)
    db.session.commit()


def add_note(step: V2OnbStep, text: str, user_id: int) -> None:
    """Anotação da etapa: fica no registro do lead, à vista das outras áreas."""
    plan = db.session.get(V2OnbPlan, step.plan_id)
    if plan.lead_id is None:
        raise Refused("Anotações ficam no cronograma do franqueado, não no modelo.")
    text = (text or "").strip()[:crm.MAX_NOTE]
    if not text:
        raise Refused("Escreva a anotação.")
    db.session.add(V2LeadEvent(lead_id=plan.lead_id, at=now_br(), user_id=user_id, kind="nota", text=text,
                               onb_step_id=step.id))
    db.session.commit()


def notes(step: V2OnbStep) -> list[V2LeadEvent]:
    return (V2LeadEvent.query.filter_by(onb_step_id=step.id, kind="nota")
            .order_by(V2LeadEvent.at.desc(), V2LeadEvent.id.desc()).all())


def note_counts(plan: V2OnbPlan) -> dict[int, int]:
    if plan.lead_id is None:
        return {}
    rows = (db.session.query(V2LeadEvent.onb_step_id, db.func.count(V2LeadEvent.id))
            .filter(V2LeadEvent.lead_id == plan.lead_id, V2LeadEvent.onb_step_id.isnot(None))
            .group_by(V2LeadEvent.onb_step_id))
    return dict(rows.all())


def step_titles(lead: V2Lead) -> dict[int, str]:
    """Nome das etapas do cronograma do lead (para as anotações no registro)."""
    plan = V2OnbPlan.query.filter_by(lead_id=lead.id).first()
    return {s.id: s.title for s in steps(plan)} if plan else {}


# ------------------------------------------------------------------ modelos

def models() -> list[V2OnbPlan]:
    return (V2OnbPlan.query.filter(V2OnbPlan.lead_id.is_(None))
            .order_by(V2OnbPlan.is_default.desc(), V2OnbPlan.name, V2OnbPlan.id).all())


def default_model() -> V2OnbPlan | None:
    return next(iter(models()), None)


def _find_model(value) -> V2OnbPlan:
    model = next((m for m in models() if str(m.id) == str(value or "").strip()), None)
    if model is None:
        raise Refused("Escolha um modelo da lista.")
    return model


def _model_name(value, except_id: int | None = None) -> str:
    name = " ".join(str(value or "").split())[:120]
    if not name:
        raise Refused("Informe o nome do modelo.")
    if any(m.name.lower() == name.lower() and m.id != except_id for m in models()):
        raise Refused(f"Já existe um modelo chamado {name}.")
    return name


def _copy_steps(source: V2OnbPlan, target: V2OnbPlan) -> None:
    """Modelo em dias úteis vira datas do franqueado, pulando fins de semana e feriados a partir do início dele."""
    now, ids = now_br(), {}
    target.workdays = bool(source.workdays)
    place = clock(target)[1]
    originals = steps(source)
    for s in originals:
        copy = V2OnbStep(plan_id=target.id, week=s.week, title=s.title, description=s.description,
                         start_day=place(s.start_day), end_day=place(s.end_day), owner_id=s.owner_id, created_at=now,
                         updated_at=now)
        copy.set_subtasks([{"text": i["text"]} for i in s.subtasks])
        db.session.add(copy)
        db.session.flush()
        ids[s.id] = copy
    for s in originals:
        ids[s.id].set_deps([ids[d].id for d in s.dep_ids if d in ids])


def create_model(form, user_id: int) -> V2OnbPlan:
    """Modelo novo, vazio ou começando pela cópia de outro."""
    name = _model_name(form.get("nome"))
    source = None
    if form.get("copiar"):
        source = _find_model(form.get("copiar"))
    now = now_br()
    model = V2OnbPlan(name=name, workdays=True, is_default=not models(), days=source.days if source else DAYS, week=1,
                      created_at=now, created_by=user_id, updated_at=now)
    db.session.add(model)
    db.session.flush()
    if source:
        _copy_steps(source, model)
    db.session.commit()
    return model


def save_model(model: V2OnbPlan, form) -> None:
    name = _model_name(form.get("nome"), model.id)
    days = _int(form.get("dias"), "Prazo total em dias", MIN_DAYS, MAX_DAYS)
    if form.get("padrao") and not model.is_default:
        for other in models():
            other.is_default = other.id == model.id
    model.name, model.days, model.updated_at = name, days, now_br()
    model.workdays = _counting(form, model.workdays)
    db.session.commit()


def _counting(form, current: bool) -> bool:
    return {"uteis": True, "corridos": False}.get(form.get("contagem"), current)


def delete_model(model: V2OnbPlan) -> None:
    """Os cronogramas já criados são cópias: não mudam quando o modelo sai."""
    if model.is_default:
        raise Refused("O modelo padrão não pode ser excluído: marque outro como padrão antes.")
    V2OnbStep.query.filter_by(plan_id=model.id).delete()
    db.session.delete(model)
    db.session.commit()


# ------------------------------------------------------------------ cronograma do franqueado

def ensure_plan(lead: V2Lead, user_id: int | None = None, starts_on: date | None = None) -> V2OnbPlan | None:
    """Cronograma do lead; se ele está no onboarding e ainda não tem, cria pelo modelo padrão, começando no dia em que
    entrou no onboarding. Não faz commit."""
    plan = V2OnbPlan.query.filter_by(lead_id=lead.id).first()
    if plan is not None or lead.onb_stage not in crm.ONB_OPEN:
        return plan
    model, now = default_model(), now_br()
    plan = V2OnbPlan(lead_id=lead.id, name=model.name if model else "Cronograma", days=model.days if model else DAYS,
                     is_default=False, starts_on=starts_on or (lead.onb_stage_at or now).date(), week=1,
                     created_at=now, created_by=user_id, updated_at=now)
    try:
        with db.session.begin_nested():  # duas pessoas abrindo juntas: vale o primeiro (lead_id é único)
            db.session.add(plan)
            db.session.flush()
            if model:
                _copy_steps(model, plan)
    except IntegrityError:
        plan = V2OnbPlan.query.filter_by(lead_id=lead.id).first()
    return plan


def has_plan(lead: V2Lead) -> bool:
    return bool(lead.onb_stage) and (lead.onb_stage in crm.ONB_OPEN
                                     or V2OnbPlan.query.filter_by(lead_id=lead.id).first() is not None)


def save_plan(plan: V2OnbPlan, form, user_id: int) -> None:
    """Início e prazo total. As etapas acompanham o início, porque guardam o dia e não a data."""
    starts = parse_date(form.get("inicio"))
    days = _int(form.get("dias"), "Prazo total em dias", MIN_DAYS, MAX_DAYS)
    changes = []
    if starts != plan.starts_on:
        changes.append(f"início {plan.starts_on:%d/%m/%Y} → {starts:%d/%m/%Y}")
    workdays = _counting(form, plan.workdays)
    if workdays and (starts != plan.starts_on or not plan.workdays):
        off = days_off()
        for s in steps(plan):
            s.start_day = work_day(starts, work_number(plan.starts_on, s.start_day, off), off)
            s.end_day = work_day(starts, work_number(plan.starts_on, s.end_day, off), off)
    if workdays != plan.workdays:
        changes.append("prazos em dias " + ("úteis" if workdays else "corridos"))
    plan.workdays = workdays
    if days != plan.days:
        changes.append(f"prazo {plan.days} → {days} dias")
    plan.starts_on, plan.days, plan.updated_at = starts, days, now_br()
    if changes:
        _log(plan, "Cronograma do onboarding: " + "; ".join(changes), user_id)
    db.session.commit()


def apply_model(plan: V2OnbPlan, model_id, user_id: int) -> V2OnbPlan:
    """Troca as etapas do cronograma pelas de outro modelo (só enquanto nada foi concluído nem anotado)."""
    model = _find_model(model_id)
    if any(s.done_at or any(i.get("at") for i in s.subtasks) for s in steps(plan)) or note_counts(plan):
        raise Refused("O cronograma já tem etapa concluída ou anotação: ajuste as etapas em vez de trocar o modelo.")
    V2OnbStep.query.filter_by(plan_id=plan.id).delete()
    _copy_steps(model, plan)
    plan.name, plan.days, plan.updated_at = model.name, model.days, now_br()
    _log(plan, f"Modelo do cronograma: {model.name}", user_id)
    db.session.commit()
    return model


def move_week(lead: V2Lead, week, user_id: int) -> V2OnbPlan:
    """Arrasta o card no painel."""
    plan = ensure_plan(lead, user_id)
    if plan is None or lead.onb_stage not in crm.ONB_OPEN:
        raise Refused("O franqueado não está em implantação.")
    week = _int(week, "Semana", 1, 4)
    if week != plan.week:
        _log(plan, f"Painel de implantação: semana {plan.week} → semana {week}", user_id)
        plan.week = week
        if week > 1:
            _begin(lead, user_id)
    db.session.commit()
    return plan


# ------------------------------------------------------------------ dados da unidade

def _clean_unit(kind: str, label: str, raw) -> str:
    value = " ".join(str(raw or "").split())[:200]
    if not value:
        return ""
    if kind == "cnpj":  # letras valem: CNPJ alfanumérico desde julho de 2026
        code = re.sub(r"[^0-9A-Za-z]", "", value).upper()
        if not re.fullmatch(r"[0-9A-Z]{12}\d{2}", code):
            raise Refused("CNPJ inválido: são 14 caracteres.")
        return f"{code[:2]}.{code[2:5]}.{code[5:8]}/{code[8:12]}-{code[12:]}"
    if kind == "email":
        email = crm.normalize_email(value)
        if not email:
            raise Refused(f"{label} inválido.")
        return email
    if kind == "phone":
        phone = crm.clean_phone(value)
        if not phone:
            raise Refused(f"{label} inválido: use DDD + número.")
        return phone
    if kind == "money":
        text = re.sub(r"[R$\s]", "", value)
        if "," in text:
            text = text.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):  # 1.500 é mil e quinhentos
            text = text.replace(".", "")
        if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", text):
            raise Refused(f"{label}: informe um valor em reais, como 1.500,00.")
        return f"{float(text):.2f}"
    return value


def show_unit(kind: str, value) -> str:
    from ..normalize import format_phone

    if not value:
        return ""
    if kind == "money":
        return "R$ " + f"{float(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return format_phone(value) if kind == "phone" else str(value)


def unit_name(lead: V2Lead) -> str:
    """"Unidade 0002", com ou sem a palavra Unidade no que foi digitado; vazio enquanto não foi definida."""
    text = re.sub(r"^unidade\b[\s:nº°.-]*", "", str(lead.field("onb_unidade") or "").strip(), flags=re.I)
    return f"Unidade {text}" if text else ""


def project_name(lead: V2Lead) -> str:
    """Título do projeto de onboarding: o nome do cliente e, depois de escolhida, a unidade (2.0.0-alfa.145)."""
    unit = unit_name(lead) if lead.onb_stage else ""
    return f"{lead.name} • " + unit.replace(" ", "\N{NO-BREAK SPACE}", 1) if unit else lead.name


SENDER = re.compile(r"(Meu nome é )(?:Matheus Sant['’]Ana|\[Implantador\])")


def step_text(step: V2OnbStep, lead: V2Lead, responsible: str) -> str:
    """Texto da etapa pronto para usar: o nome do cliente e o de quem responde pela etapa no lugar dos marcadores (o
    modelo trazia um nome fixo em "Meu nome é…"). O que está gravado na etapa não muda."""
    text = step.description or ""
    if (lead.name or "").strip():
        text = text.replace("[Nome]", lead.name.split()[0])
    return SENDER.sub(lambda m: m[1] + responsible, text) if responsible else text


def unit_rows(lead: V2Lead) -> list[dict]:
    data = lead.fields()
    return [{"key": k, "label": label, "kind": kind, "text": show_unit(kind, data.get(k))}
            for k, label, kind in UNIT_FIELDS]


def save_unit(lead: V2Lead, form, user_id: int) -> int:
    data, changes = lead.fields(), []
    for key, label, kind in UNIT_FIELDS:
        if key not in form:
            continue
        new, old = _clean_unit(kind, label, form.get(key)), data.get(key) or ""
        if new != old:
            changes.append(f"{label}: {show_unit(kind, old) or '—'} → {show_unit(kind, new) or '—'}")
            data[key] = new
    if changes:
        lead.set_fields(data)
        lead.updated_at = now_br()
        crm._log(lead, "dados", text="; ".join(changes), user_id=user_id)
        db.session.commit()
    return len(changes)


# ------------------------------------------------------------------ telas

@dataclass
class Summary:
    """Andamento de um cronograma, para o card e o topo do cronograma."""
    total: int
    done: int
    late: int  # etapas em atraso
    today: int  # dia da implantação, em dias corridos (1 = início; pode passar do prazo)
    days: int
    ends_on: date | None

    @property
    def pct(self) -> int:
        return round(self.done * 100 / self.total) if self.total else 0

    @property
    def finished(self) -> bool:
        return bool(self.total) and self.done == self.total

    @property
    def over(self) -> int:
        """Dias depois do prazo total, com etapa em aberto."""
        return 0 if self.finished else max(self.today - self.days, 0)

    @property
    def elapsed_pct(self) -> int:
        return min(max(round(self.today * 100 / self.days), 0), 100)


def state(step: V2OnbStep, today: int | None) -> str:
    """done | late | doing | next (modelo: sempre next)."""
    if step.done_at:
        return "done"
    if today is None or step.start_day > today:
        return "next"
    return "late" if step.end_day < today else "doing"


STATES = {"done": "Concluída", "late": "Atrasada", "doing": "Em andamento", "next": "A fazer"}


def summary(plan: V2OnbPlan, items: list[V2OnbStep], today: date) -> Summary:
    day = date_day(plan, today)
    return Summary(len(items), sum(1 for s in items if s.done_at), sum(1 for s in items if state(s, day) == "late"),
                   day, plan.days, day_date(plan, plan.days))


@dataclass
class Card:
    lead: V2Lead
    plan: V2OnbPlan
    sum: Summary
    unit: str
    step: V2OnbStep | None  # a etapa em que o projeto está: a primeira em aberto, pelo prazo


def current_step(items: list[V2OnbStep], day: int) -> V2OnbStep | None:
    """A etapa em aberto que já começou e vence primeiro; se nenhuma começou, a próxima."""
    still = [s for s in items if not s.done_at]
    return min(still, key=lambda s: (s.start_day > day, s.end_day, s.start_day, s.id), default=None)


def cards(leads: list[V2Lead]) -> dict[int, Card]:
    """Andamento da implantação de cada lead que tem cronograma (painel e funil de onboarding)."""
    plans = {p.lead_id: p for p in V2OnbPlan.query.filter(V2OnbPlan.lead_id.in_([l.id for l in leads]))}
    for lead in leads:  # quem já estava no onboarding antes do cronograma existir
        if lead.id not in plans and (plan := ensure_plan(lead)) is not None:
            plans[lead.id] = plan
    days_off()
    db.session.commit()
    by_plan: dict[int, list[V2OnbStep]] = {}
    for step in V2OnbStep.query.filter(V2OnbStep.plan_id.in_([p.id for p in plans.values()])):
        by_plan.setdefault(step.plan_id, []).append(step)
    today, out = now_br().date(), {}
    for lead in leads:
        plan = plans.get(lead.id)
        if plan is not None:
            items = by_plan.get(plan.id, [])
            out[lead.id] = Card(lead, plan, summary(plan, items, today), unit_name(lead),
                                current_step(items, date_day(plan, today)))
    return out


def board(owner_id: int | None, search: str) -> dict[int, list[Card]]:
    """Franqueados em implantação, por semana, do prazo mais próximo ao mais distante."""
    query = crm.visible().filter(V2Lead.onb_stage.in_(crm.ONB_OPEN))
    if owner_id:
        query = query.filter(V2Lead.impl_id == owner_id)
    leads = crm.search_filter(query, search).all()
    out = {w: [] for w in WEEKS}
    for card in cards(leads).values():
        out[card.plan.week if card.plan.week in out else 1].append(card)
    for column in out.values():
        column.sort(key=lambda c: (c.sum.ends_on, c.lead.name.lower()))
    return out


def overview(items: list[Card], today: date) -> dict:
    """Resumo do alto do painel: em que situação está cada projeto e o andamento de todos juntos."""
    def kind(c: Card) -> str:
        if c.sum.finished:
            return "done"
        if c.sum.over or c.sum.late:
            return "late"
        return "soon" if c.sum.today < 1 else "ok"

    kinds = [kind(c) for c in items]
    total, done = sum(c.sum.total for c in items), sum(c.sum.done for c in items)
    ending = sum(1 for c in items if not c.sum.finished and c.sum.ends_on and 0 <= (c.sum.ends_on - today).days <= 7)
    parts = [("ok", "Em dia"), ("late", "Com atraso"), ("soon", "A começar"), ("done", "Etapas concluídas")]
    return {"total": len(items), "parts": [(k, label, kinds.count(k)) for k, label in parts if k in kinds],
            "steps": total, "done": done, "pct": round(done * 100 / total) if total else 0,
            "late_steps": sum(c.sum.late for c in items), "ending": ending}


def gantt(plan: V2OnbPlan, items: list[V2OnbStep]) -> dict:
    """Tudo o que o desenho precisa: cada coluna é um dia, e o normal é caber o prazo inteiro (30 dias) na tela."""
    now = now_br()  # horário de Brasília
    today = date_day(plan, now.date()) if plan.starts_on else None
    clock_now = today - 1 + (now.hour * 60 + now.minute) / 1440 if today else 0  # dias desde o início, com a hora
    off = days_off() if plan.workdays else WEEKENDS
    week_len = 5 if plan.starts_on is None and plan.workdays else 7  # no modelo em dias úteis, cada coluna é um dia útil
    # o prazo total é em dias corridos; no modelo em dias úteis, o equivalente (30 corridos = uns 21 úteis)
    days_total = max(round(plan.days * 5 / 7), 20) if week_len == 5 else plan.days
    total = max([days_total] + [s.end_day for s in items])
    titles = {s.id: s for s in items}
    counts = note_counts(plan)
    rows = {w: [] for w in WEEKS}
    for s in items:
        status = state(s, today)
        length = s.end_day - s.start_day + 1
        rows[s.week if s.week in rows else 1].append({
            "step": s, "state": status,
            # quanto da barra já passou, e a sobra entre o prazo e hoje quando atrasou
            "gone": (clock_now - s.start_day + 1) * 100 / length if status == "doing" else 100,
            "tail": (min(today, total) - s.end_day) * 100 / total if status == "late" else 0,
            "left": (s.start_day - 1) * 100 / total,
            "width": length * 100 / total, "start": day_date(plan, s.start_day),
            "end": day_date(plan, s.end_day), "notes": counts.get(s.id, 0),
            "sub": (sum(1 for i in s.subtasks if i.get("at")), len(s.subtasks)),
            "deps": ",".join(str(d) for d in s.dep_ids if d in titles),
            "waiting": [titles[d].title for d in s.dep_ids if d in titles and not titles[d].done_at]})
    bands = []
    for w in WEEKS:
        first, last = (w - 1) * week_len + 1, days_total if w == 4 else w * week_len
        bands.append({"label": f"Semana {w}", "first": first, "last": last, "start": day_date(plan, first),
                      "end": day_date(plan, last), "span": last - first + 1})
    if total > days_total:
        bands.append({"label": "Depois do prazo", "first": days_total + 1, "last": total,
                      "start": day_date(plan, days_total + 1), "end": day_date(plan, total),
                      "span": total - days_total})
    days = []
    for n in range(1, total + 1):
        when = day_date(plan, n)
        days.append({"n": n, "date": when, "off": bool(when) and when in off, "today": n == today,
                     "name": off.names(when.year).get(when, "") if when else ""})
    return {"holidays": [d for d in days if d["name"]], "total": total, "today": today, "rows": rows, "bands": bands, "days": days,
            "today_left": clock_now * 100 / total if today and 1 <= today <= total else None, "now": now,
            "week_done": {w: sum(1 for r in rows[w] if r["state"] == "done") for w in WEEKS}}


# ------------------------------------------------------------------ dados iniciais (migração)

def seed(conn, now: datetime) -> None:
    """Modelo padrão. Só roda na migração, se ainda não houver nenhum plano."""
    plans, table = V2OnbPlan.__table__, V2OnbStep.__table__
    if conn.execute(plans.select().limit(1)).first() is not None:
        return
    plan_id = conn.execute(plans.insert().values(name=MODEL_NAME, is_default=True, days=DAYS, week=1, created_at=now,
                                                 updated_at=now)).inserted_primary_key[0]
    ids = []
    for week, title, start, end, deps, description in MODEL_SEED:
        ids.append(conn.execute(table.insert().values(
            plan_id=plan_id, week=week, title=title, start_day=start, end_day=end, description=description or None,
            deps=json.dumps([ids[d] for d in deps]), created_at=now, updated_at=now)).inserted_primary_key[0])


def load_company_model(conn, now: datetime) -> None:
    """Migração 19: entra o modelo da Best Franquias (onb_modelo.py) no lugar do modelo sugerido na alfa.61. O sugerido
    sai se ninguém mexeu nele, e os cronogramas feitos por ele em que ninguém mexeu passam para o modelo novo. O que a
    equipe já editou, concluiu ou anotou fica como está."""
    from . import onb_modelo

    plans, table, events = V2OnbPlan.__table__, V2OnbStep.__table__, V2LeadEvent.__table__

    def add_steps(plan_id: int, start: date | None) -> None:
        ids = {}
        for key, week, title, due, deps, description in onb_modelo.STEPS:
            first, last = due if isinstance(due, tuple) else (due, due)
            place = (lambda n: work_day(start, n + 1)) if start else (lambda n: n + 1)
            check = [{"text": t} for t in onb_modelo.CHECKLISTS.get(key, [])]
            ids[key] = conn.execute(table.insert().values(
                plan_id=plan_id, week=week, title=title, start_day=place(first), end_day=place(last),
                description=description or None, deps="[]",
                checklist=json.dumps(check, ensure_ascii=False) if check else None, created_at=now,
                updated_at=now)).inserted_primary_key[0]
        for key, _week, _title, _due, deps, _description in onb_modelo.STEPS:
            conn.execute(table.update().where(table.c.id == ids[key]).values(deps=json.dumps([ids[d] for d in deps])))

    def untouched(plan) -> bool:
        rows = conn.execute(table.select().where(table.c.plan_id == plan.id)).all()
        if plan.updated_at != plan.created_at or len(rows) != len(MODEL_SEED):
            return False
        if any(r.done_at or r.updated_at != r.created_at for r in rows):
            return False
        return conn.execute(events.select().where(events.c.onb_step_id.in_([r.id for r in rows])).limit(1)).first() is None

    every = conn.execute(plans.select()).all()
    company = [p for p in every if p.lead_id is None]
    suggested = next((p for p in company if p.name == MODEL_NAME), None)
    default = next((p for p in company if p.is_default), None)
    name = onb_modelo.NAME
    if any(p.name.lower() == name.lower() for p in company):
        name += " (Pipedrive)"
    make_default = default is None or (suggested is not None and default.id == suggested.id)
    if make_default and default is not None:
        conn.execute(plans.update().where(plans.c.id == default.id).values(is_default=False))
    model_id = conn.execute(plans.insert().values(name=name, is_default=make_default, days=DAYS, week=1, workdays=True,
                                                  created_at=now, updated_at=now)).inserted_primary_key[0]
    add_steps(model_id, None)
    if suggested is None:
        return
    for plan in every:
        if plan.lead_id is None or plan.name != MODEL_NAME or not make_default or not untouched(plan):
            continue
        conn.execute(table.delete().where(table.c.plan_id == plan.id))
        conn.execute(plans.update().where(plans.c.id == plan.id).values(name=name, workdays=True))
        add_steps(plan.id, plan.starts_on)
    if make_default and untouched(suggested):
        conn.execute(table.delete().where(table.c.plan_id == suggested.id))
        conn.execute(plans.delete().where(plans.c.id == suggested.id))


DP_STEP = "Cadastro do e-mail, filial e sigla única do DP"


def stretch_company_model(conn, now: datetime) -> None:
    """Migração 20: feriados fora do prazo, etapas com começo (viram barra) e o cadastro no DP na semana 1, em até 3
    dias úteis depois do formulário e sem esperar o CNPJ. Vale para o modelo e os cronogramas em dias úteis; o cadastro
    no DP que alguém já mudou ou concluiu fica como está."""
    plans, table, settings = V2OnbPlan.__table__, V2OnbStep.__table__, AppSetting.__table__
    text = conn.execute(settings.select().where(settings.c.key == HOLIDAYS_KEY)).first()
    saved = (text.value if text else "") or ""
    if conn.execute(settings.select().where(settings.c.key == APPLIED_KEY)).first() is None:
        conn.execute(settings.insert().values(key=APPLIED_KEY, value=saved))
    off = DaysOff(saved)
    for plan in conn.execute(plans.select().where(plans.c.workdays.is_(True))).all():
        number = (lambda d: work_number(plan.starts_on, d)) if plan.starts_on else (lambda d: d)
        back = (lambda n: work_day(plan.starts_on, n, off)) if plan.starts_on else (lambda n: n)
        items = {}
        for r in conn.execute(table.select().where(table.c.plan_id == plan.id)).all():
            items[r.id] = {"week": r.week, "title": r.title, "start": number(r.start_day), "end": number(r.end_day),
                           "deps": json.loads(r.deps or "[]"), "done": r.done_at}
        cnpj = {i for i, s in items.items() if s["title"] == "Abertura de CNPJ / Acréscimo de CNAE"}
        for s in items.values():
            if s["title"] == DP_STEP and (s["week"], s["end"]) == (2, 15) and not s["done"]:
                s.update(week=1, start=3, end=5, deps=[d for d in s["deps"] if d not in cnpj])
        for s in items.values():
            if s["start"] == s["end"]:
                s["start"] = suggest_start(s["week"], s["end"], [items[d]["end"] for d in s["deps"] if d in items], True)
        for step_id, s in items.items():
            conn.execute(table.update().where(table.c.id == step_id).values(
                week=s["week"], start_day=back(s["start"]), end_day=back(s["end"]), deps=json.dumps(s["deps"])))

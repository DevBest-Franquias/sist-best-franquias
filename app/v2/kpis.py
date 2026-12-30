"""Metas e KPI’s (2.0.0-alfa.169): os indicadores de cada área, com a meta do mês da área e de cada colaborador.

Uma tela só (Liderança → Metas e KPI’s) para acompanhar e para definir. Cada área tem quantos indicadores quiser:
- medidos pelo BestPipe (metric preenchido): SDR e closer por resultados.py; no Onboarding, os franqueados implantados;
- lançados à mão (metric vazio): a pessoa dá o nome e a unidade, e lança o resultado de cada mês.
Desde a 2.0.0-alfa.177 a tela Nova meta chama o indicador de Objetivo, com a descrição da meta (note), e Novo KPI cria um
número para acompanhar todo mês, com ou sem meta (tracked).

As metas ficam em v2_kpi (o indicador) e v2_kpi_goal (uma linha por mês e por dono). O dono (person) é "" para a área,
"u<id>" para um colaborador e "n:<nome>" para a meta antiga de um nome que não é de nenhum usuário. As metas de antes
(v2_document) foram copiadas pela migração 30 e continuam guardadas lá.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..goals import now_br
from ..models import db
from . import resultados as rs
from .metas import format_number
from .models import V2Kpi, V2KpiGoal, V2Lead, V2LeadEvent

# área -> nome, ícone e as funções (Usuários) de quem é dela; na ordem do menu
AREAS = {
    "marketing": {"label": "Marketing", "icon": "megaphone", "functions": ()},
    "sdr": {"label": "SDR", "icon": "phone", "functions": ("sdr",)},
    "closer": {"label": "Closer", "icon": "trophy", "functions": ("closer",)},
    "onboarding": {"label": "Onboarding", "icon": "rocket", "functions": ("implantador",)},
    "ongoing": {"label": "Ongoing", "icon": "repeat", "functions": ("consultor", "acelerador")},
}
METRICS = {"marketing": [], "sdr": rs.IND["sdr"], "closer": rs.IND["closer"], "ongoing": [],
           "onboarding": [{"k": "o_done", "l": "Franqueados implantados", "s": "Franqueados implantados",
                           "h": "Entradas em Ganho no funil de onboarding"}]}
METRIC = {x["k"]: x for items in METRICS.values() for x in items}
rs.INDK.update({x["k"]: dict(x, role="onboarding") for x in METRICS["onboarding"]})  # total() e fmt() usam a mesma lista
UNITS = {"": "Número", "pct": "Porcentagem (%)", "brl": "Valor (R$)"}
MAX_KPIS = 30  # por área
MAX_NAME = 80
MAX_NOTE = 300


class Refused(ValueError):
    """Motivo mostrado à pessoa."""


# ------------------------------------------------------------------ pessoas

def members(area: str) -> list:
    """Colaboradores da área: quem tem a função dela em Usuários."""
    from . import crm, secoes

    functions = AREAS[area]["functions"]
    return [u for u in crm.team_choices() if set(functions) & set(secoes.functions_of(u))] if functions else []


def group_ids(area: str) -> set[int]:
    """De quem são os números medidos da área (sem ninguém na função, todos: igual às telas do SDR e do closer)."""
    from . import crm

    return {u.id for u in members(area) or crm.team_choices()}


def slug(person: str) -> str:
    """Nome do dono nos campos do formulário."""
    if not person:
        return "area"
    return person if person.startswith("u") else "x" + hashlib.md5(person.encode()).hexdigest()[:10]


def user_id_of(person: str) -> int | None:
    return int(person[1:]) if re.fullmatch(r"u\d+", person) else None


# ------------------------------------------------------------------ leitura

@dataclass
class View:
    """Um indicador com as metas de um ano."""

    row: V2Kpi
    cells: dict = field(default_factory=dict)  # (dono, mês) -> V2KpiGoal

    @property
    def id(self) -> int:
        return self.row.id

    @property
    def name(self) -> str:
        return self.row.name

    @property
    def tracked(self) -> bool:
        return bool(self.row.tracked)

    @property
    def measured(self) -> bool:
        return self.row.metric in METRIC

    @property
    def pct(self) -> bool:
        return self.row.unit == "pct"

    def owners(self, month: int | None = None) -> list[str]:
        return sorted({p for (p, m), g in self.cells.items() if p and (month is None or m == month)
                       and (g.target is not None or g.actual is not None)})

    def target(self, person: str, month: int) -> float | None:
        cell = self.cells.get((person, month))
        return cell.target if cell else None

    def actual(self, person: str, month: int) -> float | None:
        cell = self.cells.get((person, month))
        return cell.actual if cell else None

    def _joined(self, month: int, what: str) -> float | None:
        """Sem o número da área: a soma dos colaboradores (em porcentagem, a média)."""
        values = [getattr(g, what) for (p, m), g in self.cells.items() if p and m == month and getattr(g, what) is not None]
        if not values:
            return None
        return round(sum(values) / len(values), 2) if self.pct else sum(values)

    def area_target(self, month: int) -> float | None:
        own = self.target("", month)
        return own if own is not None else self._joined(month, "target")

    def area_actual(self, month: int) -> float | None:
        own = self.actual("", month)
        return own if own is not None else self._joined(month, "actual")

    def months(self, person: str) -> list:
        return [self.target(person, m) for m in range(1, 13)]

    def year_total(self, values: list) -> float | None:
        filled = [v for v in values if v is not None]
        if not filled:
            return None
        return round(sum(filled) / len(filled), 2) if self.pct else sum(filled)


def load(year: int, area: str | None = None) -> dict[str, list[View]]:
    query = V2Kpi.query.filter_by(active=True)
    if area:
        query = query.filter_by(area=area)
    views = {row.id: View(row) for row in query.order_by(V2Kpi.position, V2Kpi.id)}
    if views:
        for goal in V2KpiGoal.query.filter(V2KpiGoal.kpi_id.in_(views), V2KpiGoal.year == year):
            views[goal.kpi_id].cells[(goal.person, goal.month)] = goal
    out = {key: [] for key in AREAS}
    for view in views.values():
        if view.row.area in out:
            out[view.row.area].append(view)
    return out


def text_of(unit: str, value) -> str:
    if value is None:
        return "—"
    number = format_number(value) or "0"
    return f"{number}%" if unit == "pct" else f"R$ {number}" if unit == "brl" else number


class Period:
    """Os resultados de um mês, com as contas já feitas guardadas (cada pessoa pede algumas consultas)."""

    def __init__(self, month: date, today: date | None = None):
        self.month, self.today = month, today or now_br().date()
        self.days = [d for d in rs.month_days(month) if d <= self.today]
        self.current = (month.year, month.month) == (self.today.year, self.today.month)
        self.future = month > self.today
        business = [d for d in rs.month_days(month) if rs.is_business(d)]
        self.business, self.elapsed = len(business) or 1, len([d for d in business if d <= self.today]) or 1
        self._rows: dict = {}

    def rows(self, area: str, ids: set[int]) -> dict[date, dict]:
        key = (area, frozenset(ids))
        if key not in self._rows:
            self._rows[key] = _onboarding(ids, self.month) if area == "onboarding" else rs.compute(area, ids, self.month)
        return self._rows[key]

    def total(self, area: str, metric: str, ids: set[int]):
        rows = self.rows(area, ids)
        return rs.total([rows[d] for d in self.days], metric)

    def card(self, view: View, person: str | None = None) -> dict:
        """O indicador no mês, da área (person None) ou de um colaborador: valor, meta, situação e barra. "target" vazio
        quando não há meta."""
        i, unit = self.month.month, view.row.unit
        target = view.area_target(i) if person is None else view.target(person, i)
        sub, number = "", None
        if view.measured:
            uid = user_id_of(person) if person else None
            ids = group_ids(view.row.area) if person is None else ({uid} if uid else set())
            value = self.total(view.row.area, view.row.metric, ids)
            number = value.pct if view.pct else value
            if view.pct:
                sub = f"{value.n} de {value.d} reuniões no mês" if value.d else "Nenhuma reunião no período"
        else:
            number = view.area_actual(i) if person is None else view.actual(person, i)
            sub = "" if number is not None else "Ainda não lançado"
        out = {"id": view.id, "label": view.name, "measured": view.measured, "big": text_of(unit, number),
               "of": text_of(unit, target) if target is not None else "", "target": target, "number": number,
               "pct": None, "bar": 0, "st": "", "tag": "", "sub": sub, "note": view.row.note, "tracked": view.tracked}
        if target is None:
            return {**out, "tag": "Sem meta"} if view.tracked else out
        if self.future:
            return {**out, "tag": "Ainda não começou", "big": "—", "sub": "Meta definida para o mês"}
        if number is None:
            return out
        out["pct"] = round(number * 100 / target) if target else None
        out["bar"] = min(100, out["pct"]) if target else (100 if number else 0)
        if view.row.lower:
            good = number <= target
            return {**out, "st": "ok" if good else "low", "tag": "Dentro da meta" if good else "Acima da meta"}
        if number >= target:
            return {**out, "st": "ok", "tag": "Meta batida"}
        if not self.current:
            return {**out, "st": "low", "tag": "Não batida"}
        if not view.measured:
            return {**out, "tag": "Em andamento"}
        if view.pct:
            return {**out, "st": "low", "tag": "Abaixo da meta"}
        expected = round(target * self.elapsed / self.business)
        projection = round(number / self.elapsed * self.business)
        good = number >= expected
        return {**out, "st": "ok" if good else "low", "tag": "No ritmo" if good else "Abaixo do ritmo",
                "sub": f"Esperado até hoje: {expected} · projeção do mês: {projection}"}

    def cards(self, views: list[View], person: str | None = None) -> list[dict]:
        """Os indicadores com meta no mês e os KPIs, que aparecem mesmo sem meta (de uma pessoa, só se ela tem resultado)."""
        return [c for c in (self.card(v, person) for v in views) if c["target"] is not None
                or (c["tracked"] and (person is None or c["number"] is not None))]

    def measured(self, area: str, views: list[View], cards: list[dict], person: str | None = None) -> list[dict]:
        """Os números que o BestPipe mede na área e ainda não estão nos cartões: aparecem como Sem meta (2.0.0-alfa.219)."""
        shown = {c["id"] for c in cards}
        used = {v.row.metric for v in views if v.id in shown}
        return [self.card(View(V2Kpi(area=area, name=x["l"], metric=x["k"], unit="pct" if x.get("pct") else "", lower=False,
                                     note="", tracked=True)), person) for x in METRICS[area] if x["k"] not in used]

    def table(self, area: str, views: list[View], people: list[dict]) -> dict:
        """Colaboradores × indicadores com meta no mês; depois deles, os outros números que o BestPipe mede."""
        i = self.month.month
        shown = [v for v in views if v.tracked or v.area_target(i) is not None]
        used = {v.row.metric for v in shown}
        others = [] if self.future else [x for x in METRICS[area] if x["k"] not in used]
        rows = []
        for p in people:
            uid = user_id_of(p["key"])
            rows.append({**p, "cells": [self.card(v, p["key"]) for v in shown],
                         "others": [rs.fmt(x["k"], self.total(area, x["k"], {uid} if uid else set())) for x in others]})
        return {"kpis": shown, "others": others, "rows": rows}


def _onboarding(ids: set[int], month: date) -> dict[date, dict]:
    days = rs.month_days(month)
    rows = {d: {"o_done": 0} for d in days}
    start = datetime.combine(days[0], datetime.min.time())
    end = datetime.combine(days[-1] + timedelta(days=1), datetime.min.time())
    done = (db.session.query(V2LeadEvent.at).join(V2Lead, V2Lead.id == V2LeadEvent.lead_id)
            .filter(V2LeadEvent.kind == "etapa", V2LeadEvent.funnel == "onboarding", V2LeadEvent.to_stage == "ganho",
                    V2LeadEvent.at >= start, V2LeadEvent.at < end, V2Lead.impl_id.in_(ids)).all()) if ids else []
    for (at,) in done:
        rows[at.date()]["o_done"] += 1
    return rows


def people_of(area: str, views: list[View], month: int | None = None) -> list[dict]:
    """Colaboradores da área e quem mais tiver meta nela (outra função, conta desativada ou só o nome antigo)."""
    from . import crm

    users = crm.people()
    out = [{"key": f"u{u.id}", "user": u, "name": u.display_name} for u in members(area)]
    known = {p["key"] for p in out}
    for key in dict.fromkeys(k for v in views for k in v.owners(month)):
        if key in known:
            continue
        user = users.get(user_id_of(key))
        out.append({"key": key, "user": user,
                    "name": user.display_name if user else (key[2:] if key.startswith("n:") else "Usuário removido")})
    return out


# ------------------------------------------------------------------ gravação

def _put(kpi_id: int, person: str, year: int, month: int, user_id: int | None, **values) -> bool:
    cell = V2KpiGoal.query.filter_by(kpi_id=kpi_id, person=person, year=year, month=month).first()
    if cell is None:
        if all(v is None for v in values.values()):
            return False
        cell = V2KpiGoal(kpi_id=kpi_id, person=person, year=year, month=month)
        db.session.add(cell)
    elif all(getattr(cell, k) == v for k, v in values.items()):
        return False
    for key, value in values.items():
        setattr(cell, key, value)
    cell.updated_by, cell.updated_at = user_id, now_br()
    if cell.target is None and cell.actual is None:
        db.session.delete(cell)
    return True


def _name(area: str, raw: str, skip: int | None = None, what: str = "objetivo") -> str:
    name = " ".join((raw or "").split())[:MAX_NAME]
    if not name:
        raise Refused(f"Informe o nome do {what}.")
    same = [k for k in V2Kpi.query.filter_by(area=area, active=True) if k.id != skip and rs.norm(k.name) == rs.norm(name)]
    if same or any(rs.norm(x["l"]) == rs.norm(name) for x in METRICS[area]):
        raise Refused(f"{AREAS[area]['label']} já tem {name}: escolha na lista de objetivos em Nova meta.")
    return name


def _add(area: str, **data) -> V2Kpi:
    if V2Kpi.query.filter_by(area=area, active=True).count() >= MAX_KPIS:
        raise Refused(f"Limite de {MAX_KPIS} objetivos e KPIs por área.")
    last = db.session.query(db.func.max(V2Kpi.position)).filter_by(area=area).scalar() or 0
    kpi = V2Kpi(area=area, position=last + 1, active=True, created_at=now_br(), **data)
    db.session.add(kpi)
    db.session.flush()
    return kpi


def note_of(raw: str | None) -> str:
    return " ".join((raw or "").split())[:MAX_NOTE]


def create_kpi(area: str, name: str, note: str = "", unit: str = "", lower: bool = False) -> V2Kpi:
    """Novo KPI: acompanhado todo mês, com o resultado lançado à mão. A tela exige o indicador (set_range)."""
    if area not in AREAS:
        raise Refused("Escolha a área.")
    kpi = _add(area, name=_name(area, name, what="KPI"), metric="", unit=unit if unit in UNITS else "", lower=lower,
               note=note_of(note), tracked=True)
    db.session.commit()
    return kpi


def find_or_create(area: str, choice: str, name: str = "", unit: str = "", lower: bool = False) -> V2Kpi:
    """Objetivo escolhido em Nova meta: "m:<medido>", "k:<id>" (já criado na área) ou "novo"."""
    if area not in AREAS:
        raise Refused("Escolha a área.")
    kind, _, key = (choice or "").partition(":")
    active = V2Kpi.query.filter_by(area=area, active=True)
    if kind == "k" and key.isdigit():
        found = active.filter_by(id=int(key)).first()
        if found is None:
            raise Refused("Este objetivo não existe mais. Escolha outro.")
        return found
    metric = next((x for x in METRICS[area] if x["k"] == key), None) if kind == "m" else None
    if metric:
        found = active.filter_by(metric=key).first()
        if found:
            return found
        data = {"name": metric["l"], "metric": key, "unit": "pct" if metric.get("pct") else "", "lower": False}
    elif choice == "novo":
        data = {"name": _name(area, name), "metric": "", "unit": unit if unit in UNITS else "", "lower": lower}
    else:
        raise Refused("Escolha o objetivo.")
    return _add(area, **data)


def set_range(kpi: V2Kpi, start: date, end: date, values: dict[str, float], user_id: int | None) -> int:
    """A mesma meta em todos os meses do período, para a área ("") e os colaboradores informados."""
    if end < start:
        raise Refused("O último mês vem antes do primeiro.")
    if not values:
        raise Refused("Informe a meta da área ou de pelo menos um colaborador.")
    months, day = 0, start
    while day <= end and months < 24:
        for person, value in values.items():
            _put(kpi.id, person, day.year, day.month, user_id, target=value)
        months, day = months + 1, (day + timedelta(days=32)).replace(day=1)
    db.session.commit()
    return months


def save_year(kpi: V2Kpi, year: int, values: dict[str, list], user_id: int | None) -> int:
    """Os 12 meses de cada dono enviado (slug). Dono que não é da área nem tem meta nela é ignorado."""
    view = next(v for v in load(year, kpi.area)[kpi.area] if v.id == kpi.id)
    owners = {slug(p["key"]): p["key"] for p in people_of(kpi.area, [view])} | {"area": ""}
    changed = 0
    for key, months in values.items():
        if key in owners:
            changed += sum(_put(kpi.id, owners[key], year, i + 1, user_id, target=v) for i, v in months.items())
    db.session.commit()
    return changed


def save_results(kpi: V2Kpi, month: date, values: dict[str, float | None], user_id: int | None) -> int:
    changed = sum(_put(kpi.id, person, month.year, month.month, user_id, actual=v) for person, v in values.items())
    db.session.commit()
    return changed


def edit(kpi: V2Kpi, name: str, note: str, unit: str, lower: bool) -> None:
    """A descrição muda em todos; o nome e a unidade, só no lançado à mão (o medido segue o BestPipe)."""
    if not kpi.metric:
        kpi.name = _name(kpi.area, name, kpi.id, "KPI" if kpi.tracked else "objetivo")
        kpi.unit, kpi.lower = unit if unit in UNITS else "", lower
    kpi.note = note_of(note)
    db.session.commit()


def remove(kpi: V2Kpi) -> None:
    """Sai das telas; as metas dele continuam no banco."""
    kpi.active = False
    db.session.commit()

"""Dashboard TV (Liderança): as páginas que passam na TV do escritório, uma de cada vez (2.0.0-alfa.236).

Cada página tem uma função que devolve os dados e um modelo em templates/v2/tv/<chave>.html. Página nova: a função, o modelo e
uma linha em PAGES, na ordem em que ela passa. O v2.js troca de página a cada SECONDS e busca os números de novo a cada minuto.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from flask import flash, redirect, request, url_for

from ..goals import holidays, is_workday, now_br
from ..models import AppSetting, db
from . import bp, painel

SECONDS = 20
SHIFT = ((9, 12), (13, 18))  # expediente, sem a hora do almoço
MAX_GOAL = 5000
# metas do time por dia, definidas na própria tela: página -> (chave em app_setting, valor inicial, nome)
GOALS = {"ligacoes": ("v2.tv_ligacoes_dia", 80, "Ligações"),
         "agendadas": ("v2.tv_agendadas_dia", 5, "Reuniões agendadas")}
CALLS, MEETINGS = ("ligação", "ligações"), ("reunião", "reuniões")


def goal_of(key: str) -> int:
    setting, initial, _name = GOALS[key]
    raw = AppSetting.get(setting)
    return int(raw) if raw and raw.isdigit() and 0 < int(raw) <= MAX_GOAL else initial


def expected(goal: int, now: datetime) -> int:
    """Quanto da meta já deveria estar feito a esta hora: a meta dividida por igual pelas horas de trabalho."""
    minute = now.hour * 60 + now.minute
    worked = sum(min(max(minute - a * 60, 0), (b - a) * 60) for a, b in SHIFT)
    return goal * worked // sum((b - a) * 60 for a, b in SHIFT)


@dataclass
class Gauge:
    """Velocímetro: feito, onde deveria estar e a meta. level: ok, warn, bad ou off (fora do expediente)."""
    done: int
    goal: int
    ideal: int | None  # None: hoje não tem expediente
    level: str
    title: str
    detail: str = ""
    noun: tuple = CALLS

    def share(self, value: int) -> float:
        return round(min(value / self.goal, 1) * 100, 2)

    def spot(self, share: float, radius: float) -> tuple[float, float]:
        """Ponto do arco (centro em 200, 200) para uma fração da escala, em %."""
        angle = math.pi * (1 - share / 100)
        return round(200 + radius * math.cos(angle), 1), round(200 - radius * math.sin(angle), 1)

    @property
    def scale(self) -> list[tuple[int, float, float]]:
        """Números do arco, cada um no lugar certo: todos numa meta pequena; nas outras, de quarto em quarto."""
        values = range(self.goal + 1) if self.goal <= 10 else [round(self.goal * k / 4) for k in range(5)]
        return [(n, *self.spot(self.share(n), 122)) for n in values]


def _count(n: int, noun: tuple) -> str:
    return f"{n:,} {noun[n != 1]}".replace(",", ".")


def gauge(done: int, goal: int, now: datetime, workday: bool = True, noun: tuple = CALLS) -> Gauge:
    out = _gauge(done, goal, now, workday, noun)
    out.noun = noun
    return out


def _gauge(done: int, goal: int, now: datetime, workday: bool, noun: tuple) -> Gauge:
    ideal = expected(goal, now) if workday else None
    if done >= goal:
        return Gauge(done, goal, ideal, "ok", "Meta do dia batida", f"{_count(done - goal, noun)} acima da meta" if done > goal else "")
    if not workday:
        return Gauge(done, goal, None, "off", "Sem expediente hoje")
    if now.hour < SHIFT[0][0]:
        return Gauge(done, goal, ideal, "off", f"O dia começa às {SHIFT[0][0]}h")
    if now.hour >= SHIFT[-1][1]:
        return Gauge(done, goal, ideal, "bad", f"{'Faltou' if goal - done == 1 else 'Faltaram'} {_count(goal - done, noun)}",
                     f"O expediente terminou às {SHIFT[-1][1]}h")
    lunch = "Horário de almoço: a conta volta às 13h" if SHIFT[0][1] <= now.hour < SHIFT[1][0] else "do ritmo para bater a meta"
    gap = done - ideal
    if gap >= 0:
        return Gauge(done, goal, ideal, "ok", f"{_count(gap, noun)} à frente" if gap else "No ritmo da meta",
                     lunch if gap or lunch.startswith("H") else "")
    return Gauge(done, goal, ideal, "warn" if done >= ideal * .8 else "bad", f"{_count(-gap, noun)} atrás", lunch)


def _today(now: datetime) -> tuple[datetime, datetime]:
    start = datetime.combine(now.date(), time.min)
    return start, start + timedelta(days=1)


def _ligacoes(now: datetime) -> dict:
    """As tentativas de hoje do time de SDR, contadas como no Painel do Comercial."""
    ids = {u.id for u in painel.sdrs()}
    done = len(painel.clicks(ids, *_today(now))) if ids else 0
    return {"g": gauge(done, goal_of("ligacoes"), now, is_workday(now.date(), holidays()))}


def _agendadas(now: datetime) -> dict:
    """As reuniões criadas hoje, com as reagendadas (como no Painel), do time e de cada SDR."""
    people = painel.sdrs()
    by_sdr = Counter(sdr for _when, sdr, _again in painel.booked({u.id for u in people}, *_today(now)))
    rows = sorted(((u, by_sdr[u.id]) for u in people if u.active or by_sdr[u.id]),
                  key=lambda r: (-r[1], r[0].display_name.lower()))
    return {"g": gauge(by_sdr.total(), goal_of("agendadas"), now, is_workday(now.date(), holidays()), MEETINGS), "rows": rows}


PAGES = (("ligacoes", "Ligações de hoje", "phone", _ligacoes),
         ("agendadas", "Reuniões agendadas hoje", "calendar-plus", _agendadas))


def page() -> dict:
    now = now_br()
    return {"pages": [{"key": key, "title": title, "icon": icon, "data": build(now)} for key, title, icon, build in PAGES],
            "seconds": SECONDS, "now": now, "goals": [(key, name, goal_of(key)) for key, (_s, _i, name) in GOALS.items()]}


@bp.route("/gestao/tv/metas", methods=["POST"])
def tv_save_goals():
    """As metas do dia de todas as páginas, num formulário só; um valor errado não grava nenhuma."""
    values = {key: (request.form.get(key) or "").strip().replace(".", "") for key in GOALS}
    if all(raw.isdigit() and 0 < int(raw) <= MAX_GOAL for raw in values.values()):
        for key, raw in values.items():
            AppSetting.put(GOALS[key][0], int(raw))
        db.session.commit()
        flash("Metas da TV salvas.", "success")
    else:
        flash("Informe cada meta do dia com um número inteiro, por exemplo 80.", "error")
    return redirect(url_for("v2.block_tab", block="gestao", tab="tv"))

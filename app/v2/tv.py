"""Dashboard TV (Liderança): as páginas que passam na TV do escritório, uma de cada vez (2.0.0-alfa.236).

Cada página tem uma função que devolve os dados e um modelo em templates/v2/tv/<chave>.html. Página nova: a função, o modelo e
uma linha em PAGES, na ordem em que ela passa. O v2.js troca de página a cada SECONDS e busca os números de novo a cada minuto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from flask import flash, redirect, request, url_for

from ..goals import holidays, is_workday, now_br
from ..models import AppSetting, db
from . import bp, painel

SECONDS = 20
SHIFT = ((9, 12), (13, 18))  # expediente, sem a hora do almoço
CALLS_KEY, CALLS_DEFAULT, CALLS_MAX = "v2.tv_ligacoes_dia", 80, 5000


def call_goal() -> int:
    """Meta de ligações do time no dia, definida na própria tela."""
    raw = AppSetting.get(CALLS_KEY)
    return int(raw) if raw and raw.isdigit() and 0 < int(raw) <= CALLS_MAX else CALLS_DEFAULT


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

    def share(self, value: int) -> float:
        return round(min(value / self.goal, 1) * 100, 2)

    def spot(self, share: float, radius: float) -> tuple[float, float]:
        """Ponto do arco (centro em 200, 200) para uma fração da escala, em %."""
        angle = math.pi * (1 - share / 100)
        return round(200 + radius * math.cos(angle), 1), round(200 - radius * math.sin(angle), 1)

    @property
    def scale(self) -> list[tuple[int, float, float]]:
        return [(round(self.goal * k / 4), *self.spot(k * 25, 122)) for k in range(5)]


def _calls(n: int) -> str:
    return f"{n:,} ligaç{'ão' if n == 1 else 'ões'}".replace(",", ".")


def gauge(done: int, goal: int, now: datetime, workday: bool = True) -> Gauge:
    ideal = expected(goal, now) if workday else None
    if done >= goal:
        return Gauge(done, goal, ideal, "ok", "Meta do dia batida", f"{_calls(done - goal)} acima da meta" if done > goal else "")
    if not workday:
        return Gauge(done, goal, None, "off", "Sem expediente hoje")
    if now.hour < SHIFT[0][0]:
        return Gauge(done, goal, ideal, "off", f"O dia começa às {SHIFT[0][0]}h")
    if now.hour >= SHIFT[-1][1]:
        return Gauge(done, goal, ideal, "bad", f"{'Faltou' if goal - done == 1 else 'Faltaram'} {_calls(goal - done)}",
                     f"O expediente terminou às {SHIFT[-1][1]}h")
    lunch = "Horário de almoço: a conta volta às 13h" if SHIFT[0][1] <= now.hour < SHIFT[1][0] else "do ritmo para bater a meta"
    gap = done - ideal
    if gap >= 0:
        return Gauge(done, goal, ideal, "ok", f"{_calls(gap)} à frente" if gap else "No ritmo da meta",
                     lunch if gap or lunch.startswith("H") else "")
    return Gauge(done, goal, ideal, "warn" if done >= ideal * .8 else "bad", f"{_calls(-gap)} atrás", lunch)


def _ligacoes(now: datetime) -> dict:
    """As tentativas de hoje do time de SDR, contadas como no Painel do Comercial."""
    start = datetime.combine(now.date(), time.min)
    ids = {u.id for u in painel.sdrs()}
    done = len(painel.clicks(ids, start, start + timedelta(days=1))) if ids else 0
    return {"g": gauge(done, call_goal(), now, is_workday(now.date(), holidays()))}


PAGES = (("ligacoes", "Ligações de hoje", "phone", _ligacoes),)


def page() -> dict:
    now = now_br()
    return {"pages": [{"key": key, "title": title, "icon": icon, "data": build(now)} for key, title, icon, build in PAGES],
            "seconds": SECONDS, "now": now, "calls_goal": call_goal()}


@bp.route("/gestao/tv/ligacoes", methods=["POST"])
def tv_save_calls():
    raw = (request.form.get("meta") or "").strip().replace(".", "")
    if raw.isdigit() and 0 < int(raw) <= CALLS_MAX:
        AppSetting.put(CALLS_KEY, int(raw))
        db.session.commit()
        flash(f"Meta da TV salva: {_calls(int(raw))} por dia.", "success")
    else:
        flash("Informe a meta de ligações do dia com um número inteiro, por exemplo 80.", "error")
    return redirect(url_for("v2.block_tab", block="gestao", tab="tv"))

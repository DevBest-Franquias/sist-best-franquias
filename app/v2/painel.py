"""Painel do Comercial (2.0.0-alfa.223): a produção do time de SDR, dia a dia. Não mostra metas (elas ficam em Metas e KPI’s).

O que conta em cada número (ligações e mensagens, só as feitas por quem tem a função SDR; decisão de 30/12/2026):
- tentativa de ligação: cada clique em Ligar numa atividade de Ligação ou Ligação + WhatsApp, mesmo que seja o mesmo contato.
  Quem usa a API4COM tem a ligação em v2_call (a que não saiu, com erro, não conta); quem liga pelo aparelho, o clique em v2_dial;
- contatos únicos (antes, "diferentes"): potenciais franqueados com pelo menos uma tentativa, contados uma vez no dia (ou no período);
- contatos novos (2.0.0-alfa.227): desses, os que receberam a primeira tentativa de ligação da vida, de quem a fez. Quem já tinha
  ligação concluída sem o clique registrado (pelo aparelho, antes da 2.0.0-alfa.223) não é novo. O % é das tentativas, como o de
  atendidas (2.0.0-alfa.253; antes, dos contatos);
- ligação atendida: atividade de ligação concluída com um dos resultados de Conectada, na hora do clique em Ligar (ou na do
  resultado, se não houve clique no mesmo dia);
- mensagens enviadas (2.0.0-alfa.226): cada clique num botão que abre o WhatsApp com a mensagem (Enviar, Enviar mensagem e
  Reenviar mensagem), em v2_message. Contato novo nelas é quem recebeu a primeira mensagem, de quem a mandou (2.0.0-alfa.228);
- novas agendadas (a primeira reunião do lead) e reagendadas (as seguintes): no dia em que foram criadas;
- reuniões para o dia: as com data nele, já feitas ou por fazer, sem as canceladas;
- reuniões realizadas: as que o closer marcou como Compareceu, no dia da reunião;
- no show, sempre por reunião (o por lead saiu na 2.0.0-alfa.232): das reuniões cuja data já passou, as que não aconteceram, no
  dia da reunião. Sem resultado ainda, a reunião fica de fora e aparece à parte;
- reuniões pendentes: as de hoje cujo horário ainda não chegou (o período termina sempre em hoje).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import func

from ..goals import now_br
from ..models import User, db
from . import atividades as at
from . import crm, secoes
from .models import V2Activity, V2Call, V2Dial, V2Meeting, V2Message

PERIODS = {"hoje": "Hoje", "ontem": "Ontem", "semana": "Esta semana", "mes": "Este mês", "mes_passado": "Mês passado",
           "ano": "Este ano"}
SECTIONS = ("ligacoes", "mensagens", "agendadas", "realizadas", "noshow")
MONTHLY_FROM = 62  # com mais dias que isso, a evolução é mês a mês
MAX_DAYS = 732
HOURS = (8, 19)  # faixa sempre visível no hora a hora; ligação fora dela alarga
WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def period(key: str | None, start: str | None = None, end: str | None = None) -> tuple[str, date, date]:
    """(período, primeiro dia, último dia). O dia de hoje é o limite; datas trocadas são desviradas."""
    today = now_br().date()
    if key == "datas":
        try:
            a, b = sorted((date.fromisoformat(start or ""), date.fromisoformat(end or start or "")))
        except ValueError:
            pass
        else:
            b = min(b, today)
            return "datas", max(min(a, b), b - timedelta(days=MAX_DAYS)), b
    month = today.replace(day=1)
    last = month - timedelta(days=1)
    spans = {"hoje": (today, today), "ontem": (today - timedelta(days=1),) * 2,
             "semana": (today - timedelta(days=today.weekday()), today), "mes": (month, today),
             "mes_passado": (last.replace(day=1), last), "ano": (today.replace(month=1, day=1), today)}
    key = key if key in spans else "hoje"
    return key, *spans[key]


def _rate(part: int, whole: int) -> int | None:
    return round(part * 100 / whole) if whole else None


@dataclass
class Num:
    tries: int = 0
    contacts: set = field(default_factory=set)
    new: int = 0  # contatos que nunca tinham tido uma tentativa
    answered: int = 0
    sent: int = 0  # mensagens enviadas
    resent: int = 0  # dessas, as reenviadas
    texted: set = field(default_factory=set)
    text_new: int = 0  # contatos que nunca tinham recebido mensagem
    first: int = 0  # novas agendadas: a primeira reunião do lead
    again: int = 0  # reagendadas
    due: int = 0  # com data no dia, menos as canceladas
    held: int = 0
    no_lead: int = 0  # a reunião não aconteceu: o lead faltou, desmarcou ou remarcou
    no_closer: int = 0
    canceled: int = 0
    pending: int = 0  # passou da data e ninguém registrou o resultado
    ahead: int = 0  # é hoje e o horário ainda não chegou

    @property
    def people(self) -> int:
        return len(self.contacts)

    @property
    def answer_rate(self) -> int | None:
        return _rate(self.answered, self.tries) if self.answered <= self.tries else None

    @property
    def new_rate(self) -> int | None:
        return _rate(self.new, self.tries)

    @property
    def text_people(self) -> int:
        return len(self.texted)

    @property
    def text_new_rate(self) -> int | None:
        return _rate(self.text_new, self.text_people)

    @property
    def booked(self) -> int:
        return self.first + self.again

    @property
    def missed(self) -> int:
        return self.no_lead + self.no_closer + self.canceled

    @property
    def past(self) -> int:
        return self.held + self.missed

    @property
    def noshow(self) -> int | None:
        return _rate(self.missed, self.past)

    @property
    def show(self) -> int | None:
        return _rate(self.held, self.past)


@dataclass
class Panel:
    start: date
    end: date
    total: Num = field(default_factory=Num)
    by_sdr: dict = field(default_factory=dict)
    by_slot: dict = field(default_factory=dict)  # dia (ou 1º dia do mês)
    by_slot_sdr: dict = field(default_factory=dict)
    by_hour: dict = field(default_factory=dict)
    by_hour_sdr: dict = field(default_factory=dict)
    waiting: list = field(default_factory=list)

    @property
    def monthly(self) -> bool:
        return (self.end - self.start).days + 1 > MONTHLY_FROM

    @property
    def one_day(self) -> bool:
        return self.start == self.end

    def _slot(self, day: date) -> date:
        return day.replace(day=1) if self.monthly else day

    def targets(self, when: datetime, sdr: int, hour: bool = False) -> list[Num]:
        slot = self._slot(when.date())
        out = [self.total, self.by_sdr.setdefault(sdr, Num()), self.by_slot.setdefault(slot, Num()),
               self.by_slot_sdr.setdefault((slot, sdr), Num())]
        if hour:
            out += [self.by_hour.setdefault(when.hour, Num()), self.by_hour_sdr.setdefault((when.hour, sdr), Num())]
        return out

    def slots(self, section: str) -> list[date]:
        """Dias do período (fim de semana só se teve movimento nesta análise) ou meses, na ordem."""
        out, day = [], self._slot(self.start)
        while day <= self.end:
            num = self.by_slot.get(day)
            if self.monthly or day.weekday() < 5 or num and any(getattr(num, k) for k, _t, _p in COLUMNS[section]):
                out.append(day)
            day = (day + timedelta(days=32)).replace(day=1) if self.monthly else day + timedelta(days=1)
        return out

    @property
    def hours(self) -> list[int]:
        return list(range(min([HOURS[0], *self.by_hour]), max([HOURS[1], *self.by_hour]) + 1))

    def label(self, slot: date) -> str:
        return f"{MONTHS[slot.month - 1]}/{slot:%y}" if self.monthly else f"{slot:%d/%m}"

    def long_label(self, slot: date) -> str:
        return self.label(slot) if self.monthly else f"{slot:%d/%m} ({WEEKDAYS[slot.weekday()]})"


def sdrs() -> list[User]:
    """Quem tem a função SDR, com os desativados: o que eles fizeram continua no histórico."""
    return [u for u in User.query.order_by(User.name, User.username).all() if "sdr" in secoes.functions_of(u)]


def compute(ids: set[int], start: date, end: date) -> Panel:
    panel = Panel(start, end)
    if ids:
        a, b = datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)
        _calls(panel, ids, a, b)
        _messages(panel, ids, a, b)
        _meetings(panel, ids, a, b)
    return panel


def for_today(ids: set[int]) -> int:
    """Reuniões com data de hoje, já feitas ou por fazer, sem as canceladas. Não depende do período escolhido (2.0.0-alfa.231)."""
    start = datetime.combine(now_br().date(), time.min)
    return V2Meeting.query.filter(V2Meeting.sdr_id.in_(ids), V2Meeting.starts_at >= start,
                                  V2Meeting.starts_at < start + timedelta(days=1), V2Meeting.status.notin_(crm.OFF)).count()


def _calls(panel: Panel, ids: set[int], a: datetime, b: datetime) -> None:
    made, firsts = clicks(ids, a, b), {}
    if made:
        firsts = _first_clicks(b)
    for when, sdr, lead_id in made:
        new = firsts.get(lead_id) == when
        if new:
            del firsts[lead_id]
        for num in panel.targets(when, sdr, hour=True):
            num.tries += 1
            num.contacts.add(lead_id)
            num.new += new
    for when, sdr, _lead in answered(ids, a, b):
        for num in panel.targets(when, sdr, hour=True):
            num.answered += 1


# As duas contas abaixo valem também para Metas e KPI's (resultados.py, 2.0.0-alfa.225)
DIALED = (V2Call.source == "bestpipe", V2Call.status != "falhou", V2Activity.type.in_(at.HAS_CALL))


def clicks(ids: set[int], a: datetime, b: datetime) -> list[tuple]:
    """Tentativas: (quando, SDR, lead) de cada clique em Ligar, de "a" até antes de "b"."""
    calls = (db.session.query(V2Call.started_at, V2Call.user_id, V2Activity.lead_id)
             .join(V2Activity, V2Activity.id == V2Call.activity_id)
             .filter(*DIALED, V2Call.user_id.in_(ids), V2Call.started_at >= a, V2Call.started_at < b).all())
    return calls + (db.session.query(V2Dial.at, V2Dial.user_id, V2Dial.lead_id)
                    .filter(V2Dial.user_id.in_(ids), V2Dial.at >= a, V2Dial.at < b).all())


def _first_clicks(b: datetime) -> dict[int, datetime]:
    """lead -> a primeira tentativa dele, de qualquer pessoa. Fora quem já tinha ligação concluída antes dela, sem clique."""
    out = {}
    for query in (db.session.query(V2Activity.lead_id, func.min(V2Call.started_at)).select_from(V2Call)
                  .join(V2Activity, V2Activity.id == V2Call.activity_id).filter(*DIALED, V2Call.started_at < b)
                  .group_by(V2Activity.lead_id),
                  db.session.query(V2Dial.lead_id, func.min(V2Dial.at)).filter(V2Dial.at < b).group_by(V2Dial.lead_id)):
        for lead_id, when in query:
            out[lead_id] = min(when, out.get(lead_id, when))
    clicked = (db.session.query(V2Call.activity_id).filter(V2Call.activity_id.isnot(None))
               .union(db.session.query(V2Dial.activity_id)))
    for lead_id, when in (db.session.query(V2Activity.lead_id, func.min(V2Activity.done_at))
                          .filter(V2Activity.done.is_(True), V2Activity.done_at < b, V2Activity.type.in_(at.HAS_CALL),
                                  V2Activity.result.isnot(None), V2Activity.id.notin_(clicked),
                                  V2Activity.kind.is_(None) | V2Activity.kind.notin_(("wa_wait", "wa_send", "meeting")))
                          .group_by(V2Activity.lead_id)):
        if lead_id in out and when < out[lead_id]:
            del out[lead_id]
    return out


def answered(ids: set[int], a: datetime, b: datetime) -> list[tuple]:
    """Atendidas: (quando, SDR, lead) de cada ligação que o SDR classificou como Conectada. O que a API4COM diz da
    chamada não entra aqui."""
    talked = (V2Activity.done.is_(True), V2Activity.done_at >= a, V2Activity.done_at < b, V2Activity.type.in_(at.HAS_CALL),
              V2Activity.kind.is_(None) | V2Activity.kind.notin_(("wa_wait", "wa_send", "meeting", at.CONTACT_KIND)),
              V2Activity.result.in_(at.CONNECTED))
    last = {}  # atividade -> o último clique em Ligar dela
    for query in (db.session.query(V2Call.activity_id, V2Call.started_at, V2Call.user_id)
                  .join(V2Activity, V2Activity.id == V2Call.activity_id).filter(*DIALED, *talked),
                  db.session.query(V2Dial.activity_id, V2Dial.at, V2Dial.user_id)
                  .join(V2Activity, V2Activity.id == V2Dial.activity_id).filter(*talked)):
        for activity_id, when, who in query:
            if activity_id not in last or when > last[activity_id][0]:
                last[activity_id] = (when, who)
    out = []
    for activity_id, lead_id, done_at, done_by in db.session.query(
            V2Activity.id, V2Activity.lead_id, V2Activity.done_at, V2Activity.done_by).filter(*talked):
        when, who = last.get(activity_id, (done_at, done_by))
        if who in ids:
            out.append((when if when.date() == done_at.date() else done_at, who, lead_id))
    return out


def _messages(panel: Panel, ids: set[int], a: datetime, b: datetime) -> None:
    # a primeira mensagem de cada lead, de qualquer pessoa
    firsts = dict(db.session.query(V2Message.lead_id, func.min(V2Message.at)).filter(V2Message.at < b)
                  .group_by(V2Message.lead_id).having(func.min(V2Message.at) >= a).all())
    for m in V2Message.query.filter(V2Message.user_id.in_(ids), V2Message.at >= a, V2Message.at < b):
        new = firsts.get(m.lead_id) == m.at
        if new:
            del firsts[m.lead_id]
        for num in panel.targets(m.at, m.user_id):
            num.sent += 1
            num.resent += m.again
            num.texted.add(m.lead_id)
            num.text_new += new


def booked(ids: set[int], a: datetime, b: datetime) -> list[tuple]:
    """Reuniões agendadas e reagendadas: (quando foi criada, SDR, se é reagendada)."""
    return (db.session.query(V2Meeting.created_at, V2Meeting.sdr_id, V2Meeting.rescheduled)
            .filter(V2Meeting.sdr_id.in_(ids), V2Meeting.created_at >= a, V2Meeting.created_at < b).all())


def _meetings(panel: Panel, ids: set[int], a: datetime, b: datetime) -> None:
    now = now_br()
    for when, sdr, again in booked(ids, a, b):
        for num in panel.targets(when, sdr):
            if again:
                num.again += 1
            else:
                num.first += 1
    kinds = {"compareceu": "held", "noshow_lead": "no_lead", "noshow_closer": "no_closer", "cancelada": "canceled",
             "agendada": "pending"}
    for m in (V2Meeting.query.filter(V2Meeting.sdr_id.in_(ids), V2Meeting.starts_at >= a, V2Meeting.starts_at < b,
                                       V2Meeting.status != "antecipada")  # conta só na nova data (2.0.0-alfa.264)
              .order_by(V2Meeting.starts_at)):
        if m.status != "cancelada":
            for num in panel.targets(m.starts_at, m.sdr_id):
                num.due += 1
        kind = kinds[m.status]
        if m.status != "compareceu" and m.starts_at > now:  # a hora ainda não chegou
            if m.status != "agendada":
                continue
            kind = "ahead"
        elif m.status == "agendada":
            panel.waiting.append(m)
        for num in panel.targets(m.starts_at, m.sdr_id):
            setattr(num, kind, getattr(num, kind) + 1)


def top(values) -> int:
    """Topo da escala do gráfico: o maior valor arredondado para cima, com a metade inteira para a linha do meio."""
    high = max([0, *values])
    step = next(s for s in (2, 4, 10, 20, 50, 100, 200, 500, 1000, 5000, 100000) if high <= s * 5)
    return max(step, -(-high // step) * step)


# ------------------------------------------------------------------ telas: o que cada parte mostra
# colunas da tabela (campo, título, se é taxa) e séries do gráfico (campo, nome, cor em v2.css)

COLUMNS = {
    "ligacoes": (("tries", "Tentativas", False), ("people", "Contatos únicos", False), ("new", "Contatos novos", False),
                 ("new_rate", "% de novos", True), ("answered", "Atendidas", False), ("answer_rate", "% de atendidas", True)),
    "mensagens": (("sent", "Enviadas", False), ("text_people", "Contatos únicos", False),
                  ("text_new", "Contatos novos", False), ("text_new_rate", "% de novos", True), ("resent", "Reenviadas", False)),
    "agendadas": (("booked", "Total", False), ("first", "Novas agendadas", False), ("again", "Reagendadas", False)),
    "realizadas": (("held", "Realizadas", False), ("past", "Reuniões que passaram", False), ("show", "Comparecimento", True)),
    "noshow": (("noshow", "No show", True), ("ahead", "Pendentes", False), ("held", "Realizadas", False),
               ("missed", "Não realizadas", False)),
}
# a tabela Por SDR, igual em todas as análises (2.0.0-alfa.253): grupo -> (campo, título, análise que destaca a coluna, o que é)
TABLE = (
    ("Ligações", (("tries", "Tentativas", "ligacoes", "Cliques em Ligar"),
                  ("people", "Contatos únicos", "ligacoes", "Leads com pelo menos uma tentativa"),
                  ("new", "Contatos novos", "ligacoes", "Leads que receberam a primeira tentativa, com o % das tentativas"),
                  ("answered", "Atendidas", "ligacoes", "Ligações com resultado de Conectada, com o % das tentativas"))),
    ("Mensagens", (("sent", "Enviadas", "mensagens", "Cliques que abrem o WhatsApp com a mensagem"),)),
    ("Reuniões", (("first", "Novas agendadas", "agendadas", "Leads que tiveram a primeira reunião agendada"),
                  ("again", "Reagendadas", "agendadas", "Da segunda reunião em diante do mesmo lead"),
                  ("booked", "Total agendadas", "agendadas", "Novas agendadas mais reagendadas"),
                  ("due", "Para o dia", "realizadas", "Reuniões com data no dia ou período escolhido, menos as canceladas"),
                  ("held", "Realizadas", "realizadas", "O closer marcou Compareceu"),
                  ("noshow", "% de no show", "noshow", "Das reuniões que já passaram do horário, as que não aconteceram"))),
)
CHARTS = {
    "ligacoes": (("Ligações", (("tries", "Tentativas", "a"), ("answered", "Atendidas", "b"))),
                 ("Contatos", (("people", "Contatos únicos", "a"), ("new", "Contatos novos", "c")))),
    "mensagens": (("Mensagens", (("sent", "Enviadas", "a"),)),
                  ("Contatos", (("text_people", "Contatos únicos", "a"), ("text_new", "Contatos novos", "c")))),
    "agendadas": (("", (("first", "Novas agendadas", "a"), ("again", "Reagendadas", "c"))),),
    "realizadas": (("", (("held", "Realizadas", "b"),)),),
    "noshow": (("", (("held", "Realizadas", "a"), ("missed", "Não realizadas", "d"))),),
}
MAIN = {"ligacoes": "tries", "mensagens": "sent", "agendadas": "booked", "realizadas": "held", "noshow": "noshow"}
# MAIN: o número que ordena os SDRs


def _people(n: int) -> str:
    return f"{n} contato{'' if n == 1 else 's'}"


RATES = {"answered": "answer_rate", "new": "new_rate", "text_new": "text_new_rate"}  # número que leva o % ao lado


def with_rate(num: Num, name: str) -> str:
    """O número com o % ao lado: "4 (10%)". Sem nada para comparar, 0%."""
    value = getattr(num, name)
    shown = f"{value:,}".replace(",", ".")
    if name not in RATES:
        return shown
    rate = getattr(num, RATES[name])
    return f"{shown} ({rate if rate is not None else 0}%)" if rate is not None or not value else shown


def cell(section: str, num: Num | None) -> tuple[str, ...] | None:
    """(número, complementos) de um dia de um SDR, na tabela Por SDR; None quando não houve movimento."""
    if num is None:
        return None
    if section == "ligacoes" and (num.tries or num.answered):
        return (str(num.tries), _people(num.people), f"novos: {with_rate(num, 'new')}",
                f"atend.: {with_rate(num, 'answered')}")
    if section == "mensagens" and num.sent:
        return str(num.sent), _people(num.text_people), f"novos: {with_rate(num, 'text_new')}"
    if section == "agendadas" and num.booked:
        return str(num.booked), f"{num.first} novas · {num.again} reag."
    if section == "realizadas" and num.past:
        return str(num.held), f"de {num.past}"
    if section == "noshow" and (num.past or num.ahead):
        parts = ([f"{num.missed} de {num.past}"] if num.past else []) + ([f"pendentes: {num.ahead}"] if num.ahead else [])
        return f"{num.noshow}%" if num.past else "—", *parts
    return None


@dataclass
class Bars:
    series: tuple
    rows: list  # (rótulo, rótulo completo, Num)
    top: int

    def height(self, num: Num, name: str) -> float:
        return round(getattr(num, name) * 100 / self.top, 2)

    def tip(self, long: str, num: Num) -> str:
        return "|".join([long, *(f"{title}: {with_rate(num, name)}" for name, title, _c in self.series)])


def bars(series: tuple, rows: list, high: int | None = None) -> Bars:
    rows = [(a, b, n or Num()) for a, b, n in rows]
    return Bars(series, rows, high or top(getattr(n, s[0]) for _a, _b, n in rows for s in series))


def slot_charts(panel: Panel, section: str) -> list[tuple[str, Bars]]:
    rows = [(panel.label(s), panel.long_label(s), panel.by_slot.get(s)) for s in panel.slots(section)]
    return [(title, bars(series, rows)) for title, series in CHARTS[section]]


@dataclass
class PeopleBars:
    """Hora a hora com uma barra para cada SDR (2.0.0-alfa.254)."""
    people: list  # (pessoa, cor em v2.css)
    rows: list  # (rótulo, linhas da dica, [(cor, tentativas, altura em %)])
    top: int


COLORS = 6  # cores de SDR em v2.css (s1 a s6); do sétimo em diante, cinza


def hour_chart(panel: Panel, people: list[User], everyone: list[User]) -> Bars | PeopleBars:
    """Com uma pessoa só, tentativas e atendidas; com mais, as tentativas de cada uma, na cor dela em qualquer período."""
    span = lambda h: f"{h:02d}h às {(h + 1) % 24:02d}h"  # noqa: E731
    if len(people) < 2:
        return bars(CHARTS["ligacoes"][0][1], [(f"{h:02d}h", span(h), panel.by_hour.get(h)) for h in panel.hours])
    order = [u.id for u in sorted(everyone, key=lambda u: (not u.active, u.id))]
    shown = sorted(people, key=lambda u: order.index(u.id))
    colors = {u.id: f"s{order.index(u.id) + 1}" if order.index(u.id) < COLORS else "s0" for u in shown}
    high = top(n.tries for n in panel.by_hour_sdr.values())

    def line(name: str, num: Num) -> str:
        return f"{name}: {num.tries} · atendidas: {with_rate(num, 'answered')}"

    rows = []
    for h in panel.hours:
        nums = [(u, panel.by_hour_sdr.get((h, u.id), Num())) for u in shown]
        tip = [span(h), *(line(u.display_name.replace("|", " "), n) for u, n in nums), line("Time", panel.by_hour.get(h, Num()))]
        rows.append((f"{h:02d}h", tip, [(colors[u.id], n.tries, round(n.tries * 100 / high, 2)) for u, n in nums]))
    return PeopleBars([(u, colors[u.id]) for u in shown], rows, high)

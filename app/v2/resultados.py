"""Metas e resultados do CRM da 2.0 (2.0.0-alfa.15), como no protótipo do BestPipe: indicadores do SDR e do closer
por dia e no mês, com metas (por dia ou por mês, uma principal) e o que cada função vê.

De onde vem cada número (só dados da 2.0, nada do Pipedrive):
- ligações realizadas: atividades de Ligação ou Ligação + WhatsApp em que o SDR clicou em Ligar (2.0.0-alfa.123: contam
  no dia do primeiro clique, mesmo antes do resultado) ou, sem ligação por aqui, as que ele concluiu no dia;
- ligações conectadas: as concluídas com resultado de conversa (agendou, pediu para falar depois, sem interesse,
  número errado);
- contatos únicos: cada potencial franqueado conta uma vez por dia;
- reuniões agendadas e reagendadas: v2_meeting criadas no dia (a primeira de um lead ou as seguintes);
- reuniões realizadas: as marcadas como Compareceu, no dia da reunião;
- comparecimento: realizadas ÷ reuniões que estavam marcadas para o dia (sem as canceladas);
- COFs e contratos: entradas em COF enviada e em Ganho no funil de vendas, pelo registro do lead.
As metas vêm de Gestão à Vista → Metas do time (desde a 2.0.0-alfa.35; ver mirror): a meta do mês de cada time e de
cada colaborador, no indicador escolhido lá. O documento v2_document (space "crm", "metas") guarda só o que cada função
vê (vis); as metas antigas dele (goals) não são mais usadas.
"""

import json
import unicodedata
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..goals import now_br
from ..models import db
from .models import V2Activity, V2Call, V2Document, V2Lead, V2LeadEvent, V2Meeting

IND = {
    "sdr": [
        {"k": "calls", "l": "Ligações realizadas", "s": "Ligações realizadas"},
        {"k": "conv", "l": "Ligações conectadas", "s": "Ligações conectadas",
         "h": "Ligações classificadas como conectadas (falamos com a pessoa)"},
        {"k": "uTry", "l": "Contatos únicos com tentativa de ligação", "s": "Contatos únicos com tentativa"},
        {"k": "uConv", "l": "Contatos únicos com conversa", "s": "Contatos únicos com conversa"},
        {"k": "meet", "l": "Reuniões agendadas", "s": "Reuniões agendadas",
         "h": "Reuniões criadas no dia para algum closer"},
        {"k": "resch", "l": "Reuniões reagendadas", "s": "Reuniões reagendadas", "h": "Reagendamentos criados no dia"},
        {"k": "show", "l": "Reuniões realizadas", "s": "Reuniões realizadas", "h": "Marcadas como Compareceu pelo closer"},
        {"k": "rate", "l": "Comparecimento (Show)", "s": "Comparecimento (Show)", "pct": True,
         "h": "Realizadas ÷ reuniões que estavam marcadas para o dia"},
    ],
    "closer": [
        {"k": "c_meet", "l": "Reuniões marcadas para o dia", "s": "Reuniões do dia"},
        {"k": "c_show", "l": "Reuniões realizadas", "s": "Reuniões realizadas"},
        {"k": "c_rate", "l": "Comparecimento (Show)", "s": "Comparecimento (Show)", "pct": True},
        {"k": "c_cof", "l": "COFs enviadas", "s": "COFs enviadas"},
        {"k": "c_won", "l": "Contratos assinados", "s": "Contratos assinados"},
    ],
}
INDK = {x["k"]: dict(x, role=role) for role, items in IND.items() for x in items}
GOALS0 = {"sdr": [{"ind": "show", "per": "mes", "qty": 20, "main": True}, {"ind": "calls", "per": "dia", "qty": 60},
                  {"ind": "conv", "per": "dia", "qty": 12}, {"ind": "meet", "per": "dia", "qty": 2},
                  {"ind": "rate", "per": "mes", "qty": 70}],
          "closer": [{"ind": "c_won", "per": "mes", "qty": 4, "main": True}, {"ind": "c_show", "per": "mes", "qty": 20},
                     {"ind": "c_cof", "per": "mes", "qty": 10}]}
CONNECTED = ("agendou", "ligar_depois", "desligou", "sem_interesse", "invalido")
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]
WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
SPACE, COLLECTION, DOC = "crm", "metas", "principal"


# ------------------------------------------------------------------ configuração

def _doc():
    return V2Document.query.filter_by(space=SPACE, collection=COLLECTION, doc_id=DOC).first()


def config() -> dict:
    item = _doc()
    data = item.as_dict() if item else {}
    goals = data.get("goals") if isinstance(data.get("goals"), dict) else {}
    out = {"goals": {}, "vis": {}}
    for role in IND:
        rows = goals.get(role) if isinstance(goals.get(role), list) else GOALS0[role]
        out["goals"][role] = [g for g in rows if isinstance(g, dict) and g.get("ind") in INDK
                              and INDK[g["ind"]]["role"] == role]
        vis = (data.get("vis") or {}).get(role) if isinstance(data.get("vis"), dict) else None
        out["vis"][role] = {x["k"]: bool((vis or {}).get(x["k"], True)) for x in IND[role]}
    return out


def save_from_form(form, user_id: int) -> None:
    """Configurar metas: para cada função, as linhas (indicador, período, quantidade, principal) e o que a função
    vê. Linhas com "remover" marcado ou sem quantidade saem. Só mudam as funções que vieram no formulário
    ("funcoes"; desde a 2.0.0-alfa.22 cada tela de metas configura a sua); as outras ficam como estavam."""
    current = config()
    goals, vis = dict(current["goals"]), dict(current["vis"])
    sent = [r for r in form.getlist("funcoes") if r in IND] or list(IND)
    for role in sent:
        rows = []
        inds, pers, qtys = (form.getlist(f"{role}_ind"), form.getlist(f"{role}_per"), form.getlist(f"{role}_qty"))
        removed = set(form.getlist(f"{role}_remover"))
        main = form.get(f"{role}_main", "")
        for i, ind in enumerate(inds):
            if str(i) in removed or ind not in INDK or INDK[ind]["role"] != role:
                continue
            try:
                qty = int(qtys[i])
            except (IndexError, TypeError, ValueError):
                continue
            if qty < 1:
                continue
            per = pers[i] if i < len(pers) and pers[i] in ("dia", "mes") else "mes"
            rows.append({"ind": ind, "per": per, "qty": min(qty, 100000), "main": main == str(i)})
        if form.get(f"{role}_nova"):
            rows.append({"ind": IND[role][0]["k"], "per": "dia", "qty": 1, "main": False})
        if rows and not any(r["main"] for r in rows):
            rows[0]["main"] = True
        goals[role] = rows
        vis[role] = {x["k"]: bool(form.get(f"{role}_vis_{x['k']}")) for x in IND[role]}
    item = _doc()
    if item is None:
        item = V2Document(space=SPACE, collection=COLLECTION, doc_id=DOC)
        db.session.add(item)
    item.data = json.dumps({"goals": goals, "vis": vis}, ensure_ascii=False)
    item.updated_by = user_id
    db.session.commit()


# ------------------------------------------------------------------ metas espelhadas de Gestão à Vista

def norm(text: str | None) -> str:
    """Minúsculas, sem acento e sem espaços repetidos: para comparar indicador e nome digitados à mão."""
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


def ind_from_label(role: str, label: str | None) -> str | None:
    """Indicador medido no BestPipe com esse nome (o escolhido em Gestão à Vista → Metas do time), ou None."""
    wanted = norm(label)
    if not wanted:
        return None
    return next((x["k"] for x in IND[role] if wanted in (norm(x["l"]), norm(x["s"]))), None)


def _match(user, rows: list) -> object | None:
    """Linha de colaborador de Gestão à Vista desta pessoa: o nome igual ao do usuário (nome de exibição, nome ou
    login, sem acento e sem diferença de maiúsculas); senão, o primeiro nome, se só uma linha tiver ele."""
    names = {norm(getattr(user, a, "")) for a in ("display_name", "name", "username")} - {""}
    exact = next((r for r in rows if norm(r.name) in names), None)
    if exact:
        return exact
    first = norm(getattr(user, "display_name", "")).split()[:1]
    same = [r for r in rows if norm(r.name).split()[:1] == first] if first else []
    return same[0] if len(same) == 1 else None


def mirror(role: str, month: date, people_list: list) -> dict:
    """Metas do mês do time (SDR ou closer) em Gestão à Vista → Metas do time: o indicador, a meta do time (sem ela,
    a soma dos colaboradores) e a de cada pessoa da lista (pelo nome)."""
    from . import metas

    team = next(t for t in metas.load(month.year) if t.key == role)
    i = month.month - 1
    team_target = team.team_row.months[i]
    if team_target is None:
        filled = [p.months[i] for p in team.people if p.months[i] is not None]
        team_target = sum(filled) if filled else None
    people = {}
    for u in people_list:
        row = _match(u, team.people)
        if row is not None and row.months[i] is not None:
            people[u.id] = row.months[i]
    return {"indicator": team.indicator, "ind": ind_from_label(role, team.indicator), "team": team_target,
            "people": people}


def _qty(value: float):
    return int(value) if float(value).is_integer() else round(value, 2)


def mirror_card(m: dict, goal_value, rows: dict, people: int, month: date, today: date) -> dict | None:
    """Cartão da meta espelhada (a principal): com o indicador medido no BestPipe, o andamento do mês; com outro
    indicador, só a meta. Sem meta no mês, None."""
    if goal_value is None:
        return None
    if m["ind"]:
        out = card({"ind": m["ind"], "per": "mes", "qty": _qty(goal_value), "main": True}, rows, 1, month, today)
        out.update(team=people > 1, people=people)
        return out
    return {"main": True, "label": m["indicator"] or "Meta", "per": "mes", "team": people > 1, "people": people,
            "unit": "", "big": "—", "of": str(_qty(goal_value)), "bar": 0, "st": "",
            "sub": "Indicador sem medição no BestPipe: escolha um dos indicadores em Liderança → Metas do time"}


# ------------------------------------------------------------------ cálculo

def month_days(month: date) -> list[date]:
    return [date(month.year, month.month, d) for d in range(1, monthrange(month.year, month.month)[1] + 1)]


def is_business(day: date) -> bool:
    return day.weekday() < 5


@dataclass
class Rate:
    n: int = 0
    d: int = 0

    @property
    def pct(self) -> int | None:
        return round(self.n * 100 / self.d) if self.d else None

    def __add__(self, other):
        return Rate(self.n + other.n, self.d + other.d)


def compute(role: str, people: set[int], month: date) -> dict[date, dict]:
    """Indicadores por dia do mês para um grupo de pessoas (uma ou a equipe)."""
    days = month_days(month)
    start = datetime.combine(days[0], datetime.min.time())
    end = datetime.combine(days[-1] + timedelta(days=1), datetime.min.time())
    now = now_br()
    rows = {d: ({"calls": 0, "conv": 0, "uTry": set(), "uConv": set(), "meet": 0, "resch": 0, "show": 0,
                 "rate": Rate()} if role == "sdr" else
                {"c_meet": 0, "c_show": 0, "c_rate": Rate(), "c_cof": 0, "c_won": 0}) for d in days}
    if not people:
        return _finish(rows)
    if role == "sdr":
        first = (db.session.query(db.func.min(V2Call.id).label("id")).filter(
            V2Call.activity_id.isnot(None), V2Call.source == "bestpipe", V2Call.status != "falhou")
            .group_by(V2Call.activity_id).subquery())
        calls = db.session.query(V2Call.activity_id, V2Call.user_id, V2Call.started_at).join(
            first, first.c.id == V2Call.id).subquery()
        when = db.func.coalesce(calls.c.started_at, V2Activity.done_at)
        who = db.func.coalesce(calls.c.user_id, V2Activity.done_by)
        acts = (db.session.query(V2Activity, when).outerjoin(calls, calls.c.activity_id == V2Activity.id)
                .filter(calls.c.user_id.isnot(None) | V2Activity.done.is_(True), when >= start, when < end,
                        who.in_(people), V2Activity.type.in_(("ligacao", "ligacao_whatsapp")),
                        ~V2Activity.kind.in_(("wa_wait", "wa_send", "meeting")) | V2Activity.kind.is_(None))
                .all())
        for a, at in acts:
            row = rows[at.date()]
            row["calls"] += 1
            row["uTry"].add(a.lead_id)
            if a.done and a.result in CONNECTED:
                row["conv"] += 1
                row["uConv"].add(a.lead_id)
        for m in V2Meeting.query.filter(V2Meeting.created_at >= start, V2Meeting.created_at < end,
                                        V2Meeting.sdr_id.in_(people)):
            rows[m.created_at.date()]["resch" if m.rescheduled else "meet"] += 1
        for m in V2Meeting.query.filter(V2Meeting.starts_at >= start, V2Meeting.starts_at < end,
                                        V2Meeting.sdr_id.in_(people), V2Meeting.status != "cancelada"):
            row = rows[m.starts_at.date()]
            if m.status == "compareceu":
                row["show"] += 1
            if m.starts_at <= now:
                row["rate"] = row["rate"] + Rate(1 if m.status == "compareceu" else 0, 1)
    else:
        for m in V2Meeting.query.filter(V2Meeting.starts_at >= start, V2Meeting.starts_at < end,
                                        V2Meeting.closer_id.in_(people), V2Meeting.status != "cancelada"):
            row = rows[m.starts_at.date()]
            row["c_meet"] += 1
            if m.status == "compareceu":
                row["c_show"] += 1
            if m.starts_at <= now:
                row["c_rate"] = row["c_rate"] + Rate(1 if m.status == "compareceu" else 0, 1)
        events = (db.session.query(V2LeadEvent.at, V2LeadEvent.to_stage)
                  .join(V2Lead, V2Lead.id == V2LeadEvent.lead_id)
                  .filter(V2LeadEvent.kind == "etapa", V2LeadEvent.funnel == "vendas",
                          V2LeadEvent.to_stage.in_(("cof", "ganho")), V2LeadEvent.at >= start, V2LeadEvent.at < end,
                          V2Lead.closer_id.in_(people)).all())
        for at, stage in events:
            rows[at.date()]["c_cof" if stage == "cof" else "c_won"] += 1
    return _finish(rows)


def _finish(rows):
    for row in rows.values():
        for key in ("uTry", "uConv"):
            if key in row:
                row[key] = len(row[key])
    return rows


def total(rows: list[dict], key: str):
    if INDK[key].get("pct"):
        out = Rate()
        for r in rows:
            out = out + r[key]
        return out
    return sum(r[key] for r in rows)


def value_of(key: str, value) -> int | None:
    return value.pct if INDK[key].get("pct") else value


def fmt(key: str, value) -> str:
    if INDK[key].get("pct"):
        return f"{value.pct}%" if value.d else "—"
    return str(value)


def target(goal: dict, people: int) -> int:
    return goal["qty"] if INDK[goal["ind"]].get("pct") else goal["qty"] * max(people, 1)


def card(goal: dict, rows: dict[date, dict], people: int, month: date, today: date) -> dict:
    """Cartão de uma meta: número grande, barra, situação e o texto de baixo (como no protótipo)."""
    ind = INDK[goal["ind"]]
    tgt = target(goal, people)
    days = [d for d in rows if d <= today]
    current = (month.year, month.month) == (today.year, today.month)
    business = [d for d in month_days(month) if is_business(d)]
    elapsed = len([d for d in business if d <= today]) or 1
    out = {"main": goal.get("main"), "label": ind["l"], "per": goal["per"], "team": people > 1 and not ind.get("pct"),
           "people": people, "unit": "%" if ind.get("pct") else ""}
    if goal["per"] == "mes":
        value = total([rows[d] for d in days], goal["ind"])
        if ind.get("pct"):
            pct = value.pct
            out.update(big=f"{pct if pct is not None else '—'}{'%' if pct is not None else ''}", of=f"{tgt}%",
                       bar=0 if pct is None else min(100, round(pct * 100 / tgt)),
                       sub=f"{value.n} de {value.d} reuniões no mês" if value.d else "Nenhuma reunião no período",
                       st="" if pct is None else ("ok" if pct >= tgt else "low"))
        else:
            expected = round(tgt * elapsed / len(business)) if business else tgt
            projection = round(value / elapsed * len(business)) if business else value
            sub = "Meta batida" if value >= tgt else (f"Esperado até hoje: {expected} · projeção do mês: {projection}"
                                                       if current else f"Faltaram {tgt - value}")
            out.update(big=str(value), of=str(tgt), bar=min(100, round(value * 100 / tgt)) if tgt else 0, sub=sub,
                       st="ok" if value >= tgt or (current and value >= expected) else "low")
    else:
        past = [d for d in days if is_business(d) and d != today]
        hit = sum(1 for d in past if (value_of(goal["ind"], rows[d][goal["ind"]]) or -1 if ind.get("pct")
                                      else rows[d][goal["ind"]]) >= tgt)
        if current and today in rows:
            value = rows[today][goal["ind"]]
            shown = value_of(goal["ind"], value)
            vv = shown or 0
            out.update(big=f"{shown if shown is not None else ('—' if ind.get('pct') else 0)}"
                           f"{'%' if ind.get('pct') and shown is not None else ''}",
                       of=f"{tgt}{'%' if ind.get('pct') else ''} hoje", bar=min(100, round(vv * 100 / tgt)) if tgt else 0,
                       st="ok" if vv >= tgt else "")
        else:
            out.update(big=str(hit), of=f"{len(past)} dias", bar=round(hit * 100 / len(past)) if past else 0,
                       st="ok" if past and hit >= len(past) / 2 else "low")
        out["sub"] = f"Meta batida em {hit} de {len(past)} dia{'s' if len(past) != 1 else ''} úteis"
    return out

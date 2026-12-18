"""Metas do time (Gestão à Vista): meta mensal de cada time (SDR e closer) e de cada colaborador.

Os dados ficam em v2_document (space "simulador"), no mesmo formato que o simulador hospedado (2.0.0-alfa.1)
usava, para nada do que já foi digitado se perder:
- metas/<ano>-<equipe>-time: {"ano", "equipe", "tipo": "time", "m": [12 valores]}
- metas/<id>: {"ano", "equipe", "tipo": "colab", "nome", "ordem", "m": [12 valores]}
- equipes/<equipe>: {"indicador": "reuniões agendadas"}
"""

import json
import math
import re
import secrets
import time
from dataclasses import dataclass, field

from ..models import db
from .models import V2Document

SPACE = "simulador"
TEAMS = {"sdr": "Time SDR", "closer": "Time closer"}
INDICATOR_HINT = {"sdr": "Ex.: reuniões agendadas", "closer": "Ex.: contratos assinados"}
MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MAX_PEOPLE = 60  # colaboradores por time e ano
MAX_NAME = 80
MAX_INDICATOR = 80
DOC_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def team_doc_id(year: int, team: str) -> str:
    return f"{year}-{team}-time"


def parse_number(raw: str | None) -> float | None:
    """'1.234,5' ou '1234.5' ou '12' -> número; vazio -> None. Texto inválido levanta ValueError."""
    text = (raw or "").strip().replace(" ", "")
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    value = float(text)
    if not math.isfinite(value) or value < 0 or value > 10_000_000:
        raise ValueError(raw)
    return round(value, 2)


def format_number(value) -> str:
    """12 -> '12'; 1234.5 -> '1.234,5'; None -> ''."""
    if value is None:
        return ""
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def months_of(data: dict) -> list:
    values = list(data.get("m") or [])[:12]
    values += [None] * (12 - len(values))
    clean = []
    for v in values:
        try:
            clean.append(None if v is None or v == "" else float(v))
        except (TypeError, ValueError):
            clean.append(None)
    return clean


@dataclass
class Row:
    doc_id: str
    name: str
    months: list
    is_team: bool = False

    @property
    def total(self) -> float:
        return sum(v or 0 for v in self.months)


@dataclass
class Team:
    key: str
    label: str
    indicator: str
    team_row: Row
    people: list = field(default_factory=list)

    @property
    def sums(self) -> list:
        return [sum(p.months[i] or 0 for p in self.people) for i in range(12)]

    @property
    def sum_total(self) -> float:
        return sum(self.sums)

    @property
    def diffs(self) -> list:
        return [s - (t or 0) for s, t in zip(self.sums, self.team_row.months)]


def _docs(collection: str):
    return V2Document.query.filter_by(space=SPACE, collection=collection)


def load(year: int) -> list[Team]:
    indicators = {d.doc_id: str(d.as_dict().get("indicador") or "") for d in _docs("equipes")}
    rows = [(d.doc_id, d.as_dict()) for d in _docs("metas")]
    teams = []
    for key, label in TEAMS.items():
        team_id = team_doc_id(year, key)
        team_data = next((data for doc_id, data in rows if doc_id == team_id), {})
        people = sorted(((doc_id, data) for doc_id, data in rows
                         if data.get("tipo") == "colab" and data.get("equipe") == key and data.get("ano") == year),
                        key=lambda item: (item[1].get("ordem") or 0, item[0]))
        teams.append(Team(key, label, indicators.get(key, ""), Row(team_id, "Meta do time", months_of(team_data), True),
                          [Row(doc_id, str(data.get("nome") or "Sem nome"), months_of(data)) for doc_id, data in people]))
    return teams


def _put(collection: str, doc_id: str, data: dict, user_id: int | None) -> None:
    item = _docs(collection).filter_by(doc_id=doc_id).first()
    if item is None:
        item = V2Document(space=SPACE, collection=collection, doc_id=doc_id)
        db.session.add(item)
    item.data = json.dumps(data, ensure_ascii=False)
    item.updated_by = user_id


def save(year: int, team: str, indicator: str, values: dict[str, list], user_id: int | None) -> int:
    """Grava os 12 meses de cada linha enviada (meta do time e colaboradores do time naquele ano).
    Devolve quantas linhas mudaram. Linha de outro time ou ano é ignorada."""
    if team not in TEAMS:
        raise ValueError(team)
    changed = 0
    current = {doc_id: data for doc_id, data in ((d.doc_id, d.as_dict()) for d in _docs("metas"))}
    team_id = team_doc_id(year, team)
    for doc_id, months in values.items():
        if doc_id == team_id:
            data = current.get(doc_id) or {"ano": year, "equipe": team, "tipo": "time"}
        else:
            data = current.get(doc_id)
            if not data or data.get("tipo") != "colab" or data.get("equipe") != team or data.get("ano") != year:
                continue
        if months_of(data) == [None if v is None else float(v) for v in months]:
            continue
        _put("metas", doc_id, {**data, "m": months}, user_id)
        changed += 1
    indicator = indicator.strip()[:MAX_INDICATOR]
    saved = _docs("equipes").filter_by(doc_id=team).first()
    if (saved.as_dict().get("indicador") if saved else "") != indicator and (saved or indicator):
        _put("equipes", team, {"indicador": indicator}, user_id)
        changed += 1
    db.session.commit()
    return changed


def add_person(year: int, team: str, name: str, user_id: int | None) -> str:
    name = " ".join(name.split())[:MAX_NAME]
    if team not in TEAMS or not name:
        raise ValueError("nome")
    people = [d for d in _docs("metas") if d.as_dict().get("tipo") == "colab"
              and d.as_dict().get("equipe") == team and d.as_dict().get("ano") == year]
    if len(people) >= MAX_PEOPLE:
        raise OverflowError(team)
    doc_id = "c" + secrets.token_hex(6)
    _put("metas", doc_id, {"ano": year, "equipe": team, "tipo": "colab", "nome": name,
                           "ordem": int(time.time() * 1000), "m": [None] * 12}, user_id)
    db.session.commit()
    return doc_id


def remove_person(doc_id: str) -> str | None:
    """Remove um colaborador (nunca a meta do time). Devolve o nome removido."""
    if not DOC_ID.match(doc_id or ""):
        return None
    item = _docs("metas").filter_by(doc_id=doc_id).first()
    if item is None or item.as_dict().get("tipo") != "colab":
        return None
    name = item.as_dict().get("nome")
    db.session.delete(item)
    db.session.commit()
    return name


# ------------------------------------------------------------------ cenário do simulador

SCENARIO_FIELDS = {
    "dias": 21, "sdr": 3, "cpd": 50, "p-atd": 30, "p-agd": 15, "p-rea": 70, "p-ctr": 20, "meta": 10,
    "jor": 8, "tlig": 8, "ttent": 1.5, "ocio": 60, "fu": 30,
    "clo": 2, "jor2": 8, "treu": 60, "tns": 15, "aln": 2, "tal": 30, "fu2": 60, "ocio2": 60,
}


def scenario_id(user_id: int) -> str:
    return f"u{user_id}"


def load_scenario(user_id: int) -> dict:
    item = _docs("cenarios").filter_by(doc_id=scenario_id(user_id)).first()
    saved = item.as_dict() if item else {}
    return {k: saved[k] for k in SCENARIO_FIELDS if isinstance(saved.get(k), (int, float))}


def save_scenario(user_id: int, data: dict) -> dict:
    """Guarda o cenário do simulador de cada pessoa (só os campos conhecidos, números de 0 a 100.000)."""
    clean = {}
    for key in SCENARIO_FIELDS:
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if not math.isfinite(value) or not 0 <= value <= 100_000:
            continue
        clean[key] = round(float(value), 2)
    _put("cenarios", scenario_id(user_id), clean, user_id)
    db.session.commit()
    return clean

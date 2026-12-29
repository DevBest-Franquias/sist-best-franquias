"""Números das metas (ler e escrever em português) e o cenário do simulador de cada pessoa. As metas em si ficam em
kpis.py desde a 2.0.0-alfa.169; as de antes continuam guardadas em v2_document (space "simulador", coleções "metas" e
"equipes") e não são mais lidas."""

import json
import math
import re

from ..models import db
from .models import V2Document

SPACE = "simulador"
MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
DOC_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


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


def _docs(collection: str):
    return V2Document.query.filter_by(space=SPACE, collection=collection)


def _put(collection: str, doc_id: str, data: dict, user_id: int | None) -> None:
    item = _docs(collection).filter_by(doc_id=doc_id).first()
    if item is None:
        item = V2Document(space=SPACE, collection=collection, doc_id=doc_id)
        db.session.add(item)
    item.data = json.dumps(data, ensure_ascii=False)
    item.updated_by = user_id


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

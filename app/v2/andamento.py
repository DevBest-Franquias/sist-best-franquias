"""Andamento da 2.0: o backlog (o que já entrou, o que está sendo feito, o que falta) e a porcentagem pronta.

O backlog fica num documento de v2_document (space "andamento"); sem nada salvo vale DEFAULT. A porcentagem conta
cada item feito como 1 e cada item em andamento como meio.
"""

import json
import secrets
from dataclasses import dataclass

from ..models import db
from .models import V2Document

SPACE, COLLECTION, DOC = "andamento", "backlog", "itens"
STATUSES = {"feito": "Feito", "andamento": "Em andamento", "fazer": "A fazer"}
WEIGHT = {"feito": 1.0, "andamento": 0.5, "fazer": 0.0}
PHASES = ["Fase 0 · Fundação", "Fase 1 · Sistemas acoplados", "Fase 2 · CRM próprio", "Fase 3 · Abrir para o time"]
GOAL = "2.0.0 para todo o time em 31/01/2027"
MAX_ITEMS = 120
MAX_TITLE = 140

DEFAULT = [
    ("Área nova com admin master, versionamento e migrações numeradas", PHASES[0], "feito"),
    ("Telas nativas espelhando o sistema atual ao vivo (comercial, simulador e metas do time)", PHASES[0], "feito"),
    ("V0 no ar para o time, com perfis de acesso por seção", PHASES[0], "feito"),
    ("Sistema atual dentro da nova versão (mesmas telas e dados em /v2)", PHASES[0], "feito"),
    ("Menu em seções, configurável pelo admin master", PHASES[0], "feito"),
    ("CRM com a conferência dos dados do Pipedrive", PHASES[0], "feito"),
    ("COF integrado como sistema próprio", PHASES[1], "andamento"),
    ("Comissões integradas como sistema próprio", PHASES[1], "andamento"),
    ("Guia de copy e contratos dentro do sistema", PHASES[1], "fazer"),
    ("CRM próprio: base de leads (Bases de leads da 2.0 e cadastro à mão)", PHASES[2], "feito"),
    ("CRM próprio: funil de prospecção e funil de vendas, com registro de cada movimento", PHASES[2], "feito"),
    ("Fluxo T1 → T2 → WhatsApp → 2 dias úteis → perdido", PHASES[2], "feito"),
    ("Contador de capacidade diária (500 leads por SDR na semana, ~200 ligações por dia)", PHASES[2], "fazer"),
    ("Onboarding e Ongoing com etapas próprias", PHASES[2], "fazer"),
    ("WhatsApp oficial (API do Meta Business)", PHASES[2], "fazer"),
    ("Teste com o time e acesso temporário dado pelo master", PHASES[3], "fazer"),
    ("Pipedrive deixa de ser a fonte (depois do CRM validado com o time)", PHASES[3], "fazer"),
    ("Seção Dados do Pipedrive, para conferência enquanto ele estiver ativo", PHASES[0], "feito"),
    ("Reuniões no CRM: agendada é o ganho do SDR, comparecimento e no-show", PHASES[2], "feito"),
    ("CRM próprio: atividades, cadências e metas do lead", PHASES[2], "feito"),
    ("Desenho final dos funis com o time", PHASES[2], "andamento"),
    ("Bases da prospecção ativa dentro do CRM, alimentado pelo Pipedrive", PHASES[2], "feito"),
    ("Leads e bases numa área só; Lead novo só para o SDR direcionado", PHASES[2], "feito"),
    ("Etapas dos funis do Pipedrive trazidas uma vez; filtros automáticos; tabela por base", PHASES[2], "feito"),
    ("Sincronizar com o Pipedrive em cada lead e indicador de sincronia no topo", PHASES[2], "feito"),
    ("Funil de pré-vendas de cada SDR na carga do Pipedrive e conferência da carga", PHASES[2], "feito"),
    ("Registro do lead separado pela jornada (prospecção, closers, onboarding)", PHASES[2], "feito"),
    ("Datas pelo admin master, seta de voltar, fim da jornada e crachás de admin", PHASES[2], "feito"),
    ("Bases de leads próprias da 2.0, separadas de Leads; bases do sistema atual de volta em Dados do Pipedrive",
     PHASES[2], "feito"),
    ("Ficha do lead como no desenho, mensagens de WhatsApp e Configurações → Dados e integrações", PHASES[2], "feito"),
    ("Ligações pela API4COM: botão Ligar, registro e gravação no lead e números de cada pessoa", PHASES[2], "feito"),
]


@dataclass
class Progress:
    percent: int
    done: int
    doing: int
    todo: int

    @property
    def total(self) -> int:
        return self.done + self.doing + self.todo


def _doc():
    return V2Document.query.filter_by(space=SPACE, collection=COLLECTION, doc_id=DOC).first()


def _default() -> list[dict]:
    return [{"id": f"d{i}", "title": t, "phase": p, "status": s} for i, (t, p, s) in enumerate(DEFAULT, 1)]


def _clean(items) -> list[dict]:
    out, ids = [], set()
    for raw in items if isinstance(items, list) else []:
        if not isinstance(raw, dict) or len(out) >= MAX_ITEMS:
            continue
        item_id = str(raw.get("id") or "")[:20]
        title = " ".join(str(raw.get("title") or "").split())[:MAX_TITLE]
        if not item_id or item_id in ids or not title:
            continue
        ids.add(item_id)
        phase = raw.get("phase") if raw.get("phase") in PHASES else PHASES[-1]
        status = raw.get("status") if raw.get("status") in STATUSES else "fazer"
        out.append({"id": item_id, "title": title, "phase": phase, "status": status})
    return out


def load() -> list[dict]:
    from .espelho import safe

    def run():
        item = _doc()
        return _clean(item.as_dict().get("items")) if item else _default()
    result = safe(run, None)
    return result if result is not None else _default()


def progress(items: list[dict] | None = None) -> Progress:
    items = load() if items is None else items
    count = {key: sum(1 for i in items if i["status"] == key) for key in STATUSES}
    total = len(items)
    score = sum(WEIGHT[i["status"]] for i in items)
    return Progress(round(100 * score / total) if total else 0, count["feito"], count["andamento"], count["fazer"])


def by_phase(items: list[dict]) -> list[tuple[str, list[dict]]]:
    return [(phase, [i for i in items if i["phase"] == phase]) for phase in PHASES
            if any(i["phase"] == phase for i in items)]


def _save(items: list[dict], user_id: int | None) -> None:
    item = _doc()
    if item is None:
        item = V2Document(space=SPACE, collection=COLLECTION, doc_id=DOC)
        db.session.add(item)
    item.data = json.dumps({"items": _clean(items)}, ensure_ascii=False)
    item.updated_by = user_id
    db.session.commit()


def update_statuses(form, user_id: int | None) -> int:
    """Grava a situação de cada item vinda do formulário (situacao:<id>). Devolve quantos mudaram."""
    items = load()
    changed = 0
    for item in items:
        status = form.get(f"situacao:{item['id']}")
        if status in STATUSES and status != item["status"]:
            item["status"] = status
            changed += 1
    if changed:
        _save(items, user_id)
    return changed


def add(title: str, phase: str, status: str, user_id: int | None) -> None:
    title = " ".join((title or "").split())[:MAX_TITLE]
    if not title:
        raise ValueError("título vazio")
    items = load()
    if len(items) >= MAX_ITEMS:
        raise OverflowError
    items.append({"id": "i" + secrets.token_hex(5), "title": title,
                  "phase": phase if phase in PHASES else PHASES[-1],
                  "status": status if status in STATUSES else "fazer"})
    _save(items, user_id)


def remove(item_id: str, user_id: int | None) -> str | None:
    items = load()
    found = next((i for i in items if i["id"] == item_id), None)
    if found is None:
        return None
    _save([i for i in items if i["id"] != item_id], user_id)
    return found["title"]

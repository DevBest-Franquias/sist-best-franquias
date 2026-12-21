"""Menu da nova versão: uma seção por área (Marketing, Comercial, Onboarding, Ongoing, Gestão à Vista…), cada uma com os
botões das telas. A área se escolhe na lista do topo (à direita) e o menu lateral mostra só as telas dela.

O admin master decide quais seções existem, o nome, o ícone, a ordem e quais telas ficam em cada uma
(Configurações → Menu). Fica num documento de v2_document (space "menu"); sem nada salvo vale DEFAULT.
O menu só decide onde cada tela aparece: quem pode abrir cada tela continua sendo o perfil de acesso (secoes.py).
Configurações fica sempre no rodapé do menu (não entra aqui, para ninguém se trancar fora).
"""

import json
import re
import secrets
from dataclasses import dataclass, field

from flask import request, url_for

from ..models import db
from . import secoes
from .models import V2Document

SPACE, COLLECTION, DOC = "menu", "config", "principal"


@dataclass(frozen=True)
class Page:
    key: str
    label: str
    icon: str
    endpoint: str
    args: dict = field(default_factory=dict, hash=False)
    access: str = ""  # chave do perfil de acesso (secoes.py)
    home: str = ""  # seção padrão
    hint: str = ""  # descrição curta (tela de configuração do menu)
    group: str = ""  # grupo (sanfona) dentro da área: GROUPS


# Grupos dentro de uma área (2.0.0-alfa.22): as duas operações do comercial. Cada grupo vira uma sanfona no menu
# lateral, no lugar da primeira tela dele; quem não tem o funil do grupo no perfil não vê o grupo.
GROUPS = {
    "sdr": {"label": "SDR", "icon": "phone", "access": "funil_sdr"},
    "closer": {"label": "Closer", "icon": "trophy", "access": "funil_vendas"},
}


def _block(block: str, tab: str = "painel") -> dict:
    return {"block": block, "tab": tab}


_PAGES = [
    # CRM próprio: onde o time atua (atividades, leads, bases de leads da 2.0, os funis, reuniões, metas, cadências e
    # mensagens de WhatsApp, como no protótipo do BestPipe)
    Page("crm.atividades", "Atividades", "list-checks", "v2.crm_atividades", {}, "atividades", "crm",
         "O que fazer hoje: atrasadas, para hoje, reuniões e leads sem próximo passo (lista e calendário)"),
    Page("crm.painel", "Painel do CRM", "layout-dashboard", "v2.crm_painel", {}, "crm", "crm",
         "Funis, reuniões agendadas, comparecimento e no-show"),
    Page("crm.leads", "Leads", "users", "v2.crm_leads", {}, "crm", "crm",
         "Todos os leads do CRM: funil, etapa, responsável e próximo passo"),
    Page("crm.bases", "Bases de leads", "layers", "v2.lead_bases", {}, "crm_bases", "crm",
         "Planilhas importadas que viram leads, e direcionar para os SDRs"),
    Page("crm.sdr", "Pipeline SDR", "funnel", "v2.crm_sdr", {}, "funil_sdr", "crm",
         "Funil de prospecção do SDR: o ganho é a reunião agendada", group="sdr"),
    Page("crm.vendas", "Pipeline Closer", "kanban", "v2.crm_vendas", {}, "funil_vendas", "crm",
         "Funil de vendas do closer, da reunião ao contrato", group="closer"),
    Page("crm.reunioes", "Reuniões", "calendar", "v2.crm_reunioes", {}, "reunioes", "crm",
         "Agendadas, realizadas e no-show"),
    Page("crm.metas", "Metas e resultados", "target", "v2.crm_metas", {"funcao": "sdr"}, "crm_metas", "crm",
         "Indicadores do dia e do mês de cada SDR, com as metas do SDR", group="sdr"),
    Page("crm.metas_closer", "Metas e resultados", "target", "v2.crm_metas", {"funcao": "closer"}, "crm_metas",
         "crm", "Indicadores do dia e do mês de cada closer, com as metas do closer", group="closer"),
    Page("crm.cadencias", "Cadências", "repeat", "v2.crm_cadencias", {}, "cadencias", "crm",
         "Tentativas de ligação (T1 e T2), reativação e horário de operação"),
    Page("crm.mensagens", "Mensagens", "message-circle", "v2.crm_mensagens", {}, "mensagens", "crm",
         "Modelos de WhatsApp e intensidade de mensagens"),
    # Dados que chegam do Pipedrive, para conferência enquanto ele estiver ativo, e a prospecção ativa com as bases
    # do sistema atual (de volta aqui desde a 2.0.0-alfa.14)
    Page("painel", "Painel do mês", "layout-dashboard", "v2.block_tab", _block("comercial"), "painel", "pipedrive",
         "Metas, conformidade, funil e ligações do mês"),
    Page("bestpipe", "Quadro de negócios", "kanban", "v2.block_tab", _block("comercial", "bestpipe"), "bestpipe",
         "pipedrive", "Negócios de cada funil do Pipedrive"),
    Page("pipeline", "Funil do Pipedrive", "funnel", "v2_pipeline.index", {}, "pipeline", "pipedrive",
         "Lei da Substituição com os dados do Pipedrive"),
    Page("metas", "Metas de reuniões", "target", "v2_goals.index", {}, "metas", "pipedrive",
         "Metas de reuniões pelo Pipedrive"),
    Page("prospeccao", "Resumo do mês", "calendar-range", "v2.block_tab", _block("comercial", "prospeccao"),
         "prospeccao", "pipedrive", "Metas, funil e ligações por mês"),
    Page("bases", "Bases", "layers", "v2_main.dashboard", {}, "bases", "pipedrive",
         "Bases de contatos do sistema atual (Envios fica dentro de Bases)"),
    Page("fila", "Fila", "list-checks", "v2_fila.index", {}, "fila", "pipedrive", "Fila de contatos do dia"),
    Page("ligacoes", "Ligações", "phone", "v2_calls.index", {}, "ligacoes", "pipedrive", "Ligações e WhatsApp"),
    Page("integracao", "Integração com o Pipedrive", "plug", "v2_integration_admin.index", {}, "integracao",
         "pipedrive", "Webhook, sincronização e usuários do Pipedrive (legado, saiu de Configurações)"),
    Page("envios", "Envios", "upload", "v2_main.activity_uploads", {}, "envios", "",
         "Planilhas de atividades (fica dentro de Bases)"),
    # COF fica no time comercial e as comissões no Ongoing (2.0.0-alfa.17)
    Page("cof", "COF", "clipboard-check", "v2.cof_envios", {}, "cof", "crm",
         "COFs enviadas, recebimento, formulário de qualificação, contratos e aditivos (consulta)"),
    Page("comissoes", "Comissões", "coins", "v2.block_tab", _block("comercial", "comissoes"),
         "comissoes", "ongoing", "Sistema próprio, em integração"),
    Page("gestao.painel", "Painel", "gauge", "v2.block_tab", _block("gestao"), "gestao", "gestao",
         "Planejado × real"),
    Page("gestao.simulador", "Simulador de funil", "calculator", "v2.block_tab", _block("gestao", "simulador"),
         "gestao", "gestao", "Gestão de rendimento"),
    Page("gestao.metas", "Metas do time", "target", "v2.block_tab", _block("gestao", "metas"), "gestao", "gestao",
         "Metas mensais por time e colaborador"),
    Page("marketing.painel", "Painel", "megaphone", "v2.block_tab", _block("marketing"), "marketing", "marketing"),
    Page("marketing.copy", "Guia de copy e contratos", "file-text", "v2.block_tab", _block("marketing", "copy"),
         "marketing", "marketing", "Sistema próprio, em integração"),
    Page("onboarding.funil", "Funil de onboarding", "kanban", "v2.crm_onboarding", {}, "onboarding", "onboarding",
         "Do contrato assinado ao franqueado implantado, com o implantador"),
    Page("onboarding.painel", "Painel do Pipedrive", "rocket", "v2.block_tab", _block("onboarding"), "onboarding",
         "onboarding", "Funil de onboarding do Pipedrive (espelho)"),
    Page("ongoing.painel", "Painel", "repeat", "v2.block_tab", _block("ongoing"), "ongoing", "ongoing"),
]
PAGES = {p.key: p for p in _PAGES}

# Ícones que o master pode escolher para uma seção
SECTION_ICONS = {"briefcase": "Maleta", "kanban": "Quadro", "clipboard-check": "Prancheta", "coins": "Moedas",
                 "gauge": "Velocímetro", "megaphone": "Megafone", "rocket": "Foguete", "repeat": "Ciclo",
                 "target": "Alvo", "layers": "Camadas", "funnel": "Funil", "phone": "Telefone",
                 "calculator": "Calculadora", "file-text": "Documento", "users": "Pessoas", "inbox": "Caixa de entrada",
                 "sparkles": "Brilho", "layout-dashboard": "Painel", "database": "Banco de dados",
                 "calendar": "Calendário"}
# "andamento": sistema próprio que ainda está sendo integrado (selo no menu e no andamento da 2.0)
STATUSES = {"": "No ar", "andamento": "Em andamento"}

# Uma seção por área da empresa, na ordem da lista de áreas do topo (2.0.0-alfa.21); os dados do Pipedrive (legado)
# no fim
DEFAULT = [
    {"id": "marketing", "label": "Marketing", "icon": "megaphone", "status": "",
     "pages": ["marketing.painel", "marketing.copy"]},
    {"id": "crm", "label": "Comercial", "icon": "briefcase", "status": "",
     "pages": ["crm.atividades", "crm.painel", "crm.leads", "crm.bases", "crm.sdr", "crm.metas", "crm.vendas",
               "crm.metas_closer", "crm.reunioes", "crm.cadencias", "crm.mensagens", "cof"]},
    {"id": "onboarding", "label": "Onboarding", "icon": "rocket", "status": "", "pages": ["onboarding.funil", "onboarding.painel"]},
    {"id": "ongoing", "label": "Ongoing", "icon": "repeat", "status": "", "pages": ["ongoing.painel", "comissoes"]},
    {"id": "gestao", "label": "Gestão à Vista", "icon": "gauge", "status": "",
     "pages": ["gestao.painel", "gestao.simulador", "gestao.metas"]},
    {"id": "pipedrive", "label": "Dados do Pipedrive", "icon": "database", "status": "",
     "pages": ["painel", "bestpipe", "pipeline", "metas", "prospeccao", "bases", "fila", "ligacoes", "integracao"]},
]
# Seção do legado: o menu desenha ela à parte, compacta, no rodapé (longe das áreas da 2.0)
LEGACY_SECTION = "pipedrive"
MAX_SECTIONS = 20
MAX_LABEL = 40
SECTION_ID = re.compile(r"^[a-z0-9-]{1,24}$")


def _doc():
    return V2Document.query.filter_by(space=SPACE, collection=COLLECTION, doc_id=DOC).first()


def _clean(sections, hidden) -> tuple[list[dict], list[str]]:
    """Valida o que veio do banco ou do formulário. Tela desconhecida some; tela que não está em nenhuma seção nem
    oculta (uma tela nova, criada depois da última configuração) entra na seção padrão dela; tela sem seção padrão
    (Envios, que mora dentro de Bases) fica fora do menu."""
    clean, used, ids = [], set(), set()
    for raw in sections if isinstance(sections, list) else []:
        if not isinstance(raw, dict) or len(clean) >= MAX_SECTIONS:
            continue
        sid = str(raw.get("id") or "")
        label = " ".join(str(raw.get("label") or "").split())[:MAX_LABEL]
        if not SECTION_ID.match(sid) or sid in ids or not label:
            continue
        pages = [k for k in raw.get("pages") or [] if isinstance(k, str) and k in PAGES and k not in used]
        used.update(pages)
        ids.add(sid)
        icon = raw.get("icon") if raw.get("icon") in SECTION_ICONS else "layers"
        status = raw.get("status") if raw.get("status") in STATUSES else ""
        clean.append({"id": sid, "label": label, "icon": icon, "status": status, "pages": pages})
    hidden_clean = [k for k in hidden if isinstance(k, str) and k in PAGES and k not in used] \
        if isinstance(hidden, list) else []
    used.update(hidden_clean)
    by_id = {s["id"]: s for s in clean}
    for page in _PAGES:
        if page.key in used:
            continue
        if not page.home:
            hidden_clean.append(page.key)
            continue
        target = by_id.get(page.home)
        if target is None:
            default = next(s for s in DEFAULT if s["id"] == page.home)
            target = dict(default, pages=[])
            clean.append(target)
            by_id[target["id"]] = target
        target["pages"].append(page.key)
    return clean, hidden_clean


def _default() -> tuple[list[dict], list[str]]:
    return _clean([dict(s, pages=list(s["pages"])) for s in DEFAULT], [])


def _load() -> tuple[list[dict], list[str]]:
    item = _doc()
    data = item.as_dict() if item else {}
    return _clean(data.get("sections"), data.get("hidden")) if data else _default()


def load() -> tuple[list[dict], list[str]]:
    """(seções, telas ocultas) em vigor. Se a leitura falhar, o menu padrão (a tela não cai)."""
    from .espelho import safe

    return safe(_load, None) or _default()


def is_custom() -> bool:
    return _doc() is not None


def save(sections: list[dict], hidden: list[str], user_id: int | None) -> None:
    clean, hidden_clean = _clean(sections, hidden)
    item = _doc()
    if item is None:
        item = V2Document(space=SPACE, collection=COLLECTION, doc_id=DOC)
        db.session.add(item)
    item.data = json.dumps({"sections": clean, "hidden": hidden_clean}, ensure_ascii=False)
    item.updated_by = user_id
    db.session.commit()


def reset() -> bool:
    item = _doc()
    if item is None:
        return False
    db.session.delete(item)
    db.session.commit()
    return True


def from_form(form) -> tuple[list[dict], list[str]]:
    """Formulário de Configurações → Menu: cada seção (nome, ícone, situação, ordem, apagar) e, para cada tela,
    a seção onde ela fica ("" = oculta) e a ordem dentro da seção. Seções novas vêm como novo-1, novo-2…
    Tela de uma seção apagada sai do menu; tela mandada para uma seção nova sem nome volta para a seção padrão."""
    rows, dropped = [], set()
    for sid in form.getlist("secao"):
        if not (SECTION_ID.match(sid) or sid.startswith("novo-")):
            continue
        label = form.get(f"nome:{sid}", "")
        if form.get(f"apagar:{sid}") or not label.strip():
            dropped.add(sid)  # seção apagada: as telas dela saem do menu
            continue
        real_id = sid if not sid.startswith("novo-") else "s" + secrets.token_hex(4)
        rows.append({"form_id": sid, "id": real_id, "label": label, "icon": form.get(f"icone:{sid}", ""),
                     "status": form.get(f"situacao:{sid}", ""), "order": _number(form.get(f"ordem:{sid}")),
                     "pages": []})
    rows.sort(key=lambda r: r["order"])
    by_form = {r["form_id"]: r for r in rows}
    placed, hidden = [], []
    for key in PAGES:
        where = form.get(f"tela:{key}")
        if where is None:
            continue
        if where == "" or (where in dropped and not where.startswith("novo-")):
            hidden.append(key)
        elif where in by_form:
            placed.append((by_form[where], _number(form.get(f"pos:{key}")), key))
    for row, _pos, key in sorted(placed, key=lambda t: t[1]):
        row["pages"].append(key)
    return [{k: r[k] for k in ("id", "label", "icon", "status", "pages")} for r in rows], hidden


def _number(value) -> float:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return 999.0


# ------------------------------------------------------------------ menu da pessoa logada

def current_key() -> str | None:
    """Tela aberta (chave de PAGES ou da seção de configurações)."""
    endpoint, args = request.endpoint, request.view_args or {}
    if endpoint and endpoint.startswith("v2.crm_"):
        name = endpoint[len("v2.crm_"):]
        if name in ("painel", "sdr", "vendas", "reunioes", "atividades", "cadencias", "mensagens"):
            return f"crm.{name}"
        if name in ("onboarding", "move_onb"):
            return "onboarding.funil"
        if name.startswith(("cadencia", "horario")):
            return "crm.cadencias"
        if name.startswith(("mensage", "intensidade")):
            return "crm.mensagens"
        if name == "metas" or name.startswith("metas_"):
            return _metas_key()
        if name in ("leads", "lead_new"):
            return "crm.leads"
        # ficha do lead: o botão do menu de onde a pessoa costuma vir
        for key, access in (("crm.leads", "crm"), ("crm.sdr", "funil_sdr"), ("crm.vendas", "funil_vendas"),
                            ("onboarding.funil", "onboarding")):
            if secoes.can(access):
                return key
        return None
    if endpoint and endpoint.startswith("v2.cof_"):
        return "cof"
    if endpoint and endpoint.startswith("v2.lead_base"):
        return "crm.bases"
    if endpoint and endpoint.startswith("v2_main.") and secoes.section_of(endpoint, args) in ("envios", "bases"):
        return "bases"  # envios mora dentro de Bases
    if endpoint == "v2.block_tab":
        block, tab = args.get("block"), args.get("tab", "painel")
        if block == "comercial":
            return "bases" if tab == "base" else tab
        return f"{block}.{tab}"
    return secoes.section_of(endpoint, args)


def _metas_key() -> str:
    """Metas e resultados do SDR ou do closer: o que a tela mostra (funcao no endereço; sem ele, a função da pessoa
    quando ela só trabalha um dos funis)."""
    role = request.args.get("funcao")
    if role not in ("sdr", "closer"):
        role = "closer" if secoes.can("funil_vendas") and not secoes.can("funil_sdr") else "sdr"
    return "crm.metas_closer" if role == "closer" else "crm.metas"


def _visible(page: Page) -> bool:
    return secoes.can(page.access) and (not page.group or secoes.can(GROUPS[page.group]["access"]))


def _blocks(items: list[dict]) -> list[dict]:
    """Telas da seção na ordem do menu; as de um grupo entram juntas numa sanfona, no lugar da primeira delas."""
    blocks, by_group = [], {}
    for item in items:
        group = item["group"]
        if not group:
            blocks.append({"kind": "item", "item": item})
            continue
        if group not in by_group:
            by_group[group] = {"kind": "group", "id": group, "label": GROUPS[group]["label"],
                               "icon": GROUPS[group]["icon"], "items": [], "active": False}
            blocks.append(by_group[group])
        by_group[group]["items"].append(item)
        by_group[group]["active"] = by_group[group]["active"] or item["active"]
    return blocks


def sidebar() -> dict:
    """Seções com os botões que a pessoa pode abrir, a seção e a tela abertas."""
    sections, _hidden = load()
    here = current_key()
    out, current_section, current_page = [], None, None
    for section in sections:
        items = []
        for key in section["pages"]:
            page = PAGES[key]
            if not _visible(page):
                continue
            item = {"key": key, "label": page.label, "icon": page.icon, "url": url_for(page.endpoint, **page.args),
                    "active": key == here, "group": page.group,
                    "group_label": GROUPS[page.group]["label"] if page.group else ""}
            items.append(item)
            if item["active"]:
                current_page = item
        if not items:
            continue
        entry = dict(section, items=items, blocks=_blocks(items), active=any(i["active"] for i in items),
                     status_label=STATUSES.get(section["status"], ""))
        if entry["active"]:
            current_section = entry
        out.append(entry)
    return {"sections": out, "section": current_section, "page": current_page, "here": here}


def first_url() -> str | None:
    """Primeira tela do menu que a pessoa pode abrir."""
    for section in sidebar()["sections"]:
        return section["items"][0]["url"]
    return None

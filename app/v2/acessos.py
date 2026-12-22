"""Sessões liberadas de cada pessoa (2.0.0-alfa.51): tela por tela, como editor ou visualizador.

A lista sai do próprio menu (menu.MENU): as telas de cada área, as que ficam dentro das sanfonas (SDR, Closer), os
dados do Pipedrive, o que fica no topo (Versão 2.0 e o sino de alertas) e as configurações. Quem não tem nada marcado
fica com as sessões padrão das funções (secoes.PROFILES), como editor em todas.

- Editor: abre a tela e mexe nela.
- Visualizador: abre a tela, mas nada que grava passa (qualquer envio de formulário ou ação da tela é recusado).

Administrador e admin master (crachás) veem e mexem em tudo. Usuários, dados e integrações e a integração com o
Pipedrive continuam só para quem tem crachá: as telas do sistema atual por trás delas conferem isso.
"""

from flask import g, request
from flask_login import current_user

from . import secoes

LEVELS = {"editar": "Editor", "ver": "Visualizador"}
# Só com crachá de administrador (as telas conferem o crachá; marcar aqui não abriria)
ADMIN_ONLY = {"usuarios", "dados", "integracao"}
# Telas que ficam dentro de outra (não estão no menu, mas entram na lista logo depois dela)
INSIDE = {"bases": ["envios"]}
TOP = [("andamento", "Versão 2.0 (andamento)"), ("alertas", "Alertas (sino)")]
CONFIG = [("usuarios", "Usuários"), ("dados", "Dados e integrações"), ("versoes", "Versões")]
# Ações que gravam e não são uma tela do menu: a sessão de onde elas saem
WRITE_KEYS = {"v2.save_goals": "gestao.metas", "v2.add_goal_person": "gestao.metas",
              "v2.remove_goal_person": "gestao.metas", "v2.save_goal_vis": "gestao.metas",
              "v2.save_scenario": "crm.metas_operacao"}
# Ações nos leads (ficha, mover, registrar): valem as sessões do CRM
CRM_SECTIONS = {"crm", "funil_sdr", "funil_vendas", "reunioes", "onboarding", "atividades"}


def _page_sections(page) -> set[str]:
    keys = set(page.access if isinstance(page.access, tuple) else (page.access,))
    if page.also:
        keys.add(page.also)
    return keys


def catalog() -> list[dict]:
    """Grupos (área, dados do Pipedrive, topo, configurações), cada um com as sessões na ordem do menu."""
    from . import menu

    groups = []

    def item(page, sub="", kind=""):
        # kind: "group" (dentro de uma sanfona do menu, como SDR e Closer) ou "inner" (dentro de outra tela)
        return {"key": page.key, "label": page.label, "sub": sub, "kind": kind, "sections": _page_sections(page),
                "locked": page.key in ADMIN_ONLY}

    for section in menu.MENU:
        items = []
        for key in section["pages"]:
            page = menu.PAGES[key]
            items.append(item(page, menu.GROUPS[page.group]["label"], "group") if page.group else item(page))
            for inner in INSIDE.get(key, []):
                items.append(item(menu.PAGES[inner], page.label, "inner"))
        groups.append({"id": section["id"], "label": section["label"], "items": items})
    for gid, label, entries in (("topo", "Topo", TOP), ("configuracoes", "Configurações", CONFIG)):
        groups.append({"id": gid, "label": label, "items": [
            {"key": key, "label": text, "sub": "", "kind": "", "sections": {key}, "locked": key in ADMIN_ONLY}
            for key, text in entries]})
    return groups


def items() -> dict[str, dict]:
    return {i["key"]: i for grp in catalog() for i in grp["items"]}


def sections_of(pages: dict) -> set[str]:
    """Seções (secoes.py) que as sessões marcadas abrem."""
    every = items()
    out = set()
    for key in pages:
        if key in every and key not in ADMIN_ONLY:
            out |= every[key]["sections"]
    return out


def defaults_for(sections: set[str]) -> dict[str, str]:
    """As sessões que um conjunto de seções abre (para começar a marcar uma a uma a partir do que a pessoa já vê)."""
    from . import menu

    out = {}
    for key, it in items().items():
        if it["locked"]:
            continue
        page = menu.PAGES.get(key)
        if page is None:
            ok = key in sections
        else:
            access = page.access if isinstance(page.access, tuple) else (page.access,)
            ok = (any(a in sections for a in access) and (not page.also or page.also in sections)
                  and (not page.group or menu.GROUPS[page.group]["access"] in sections))
        if ok:
            out[key] = "editar"
    return out


# ------------------------------------------------------------------ pessoa logada

def levels() -> dict | None:
    """Sessões marcadas uma a uma da pessoa logada ({chave: nível}); None: sem marcação (padrão das funções, ou
    crachá de administrador), editor em tudo o que vê."""
    if not current_user.is_authenticated or current_user.is_admin or current_user.is_master:
        return None
    if "_v2_levels" not in g:
        g._v2_levels = secoes.page_levels(current_user)
    return g._v2_levels


def _writing() -> bool:
    return request.method not in ("GET", "HEAD", "OPTIONS")


def current_page() -> str | None:
    """Sessão da tela aberta (ou da ação enviada); None quando a rota não é uma sessão da lista."""
    from . import menu

    if request.endpoint in WRITE_KEYS:
        return WRITE_KEYS[request.endpoint]
    key = menu.current_key(fallback=False)
    return key if key in items() else None


def check() -> str | None:
    """"page": a pessoa não tem essa sessão; "readonly": tem, como visualizador, e a requisição grava algo."""
    lv = levels()
    if lv is None:
        return None
    key = current_page()
    if key is not None:
        if key not in lv:
            return "page"
        return "readonly" if _writing() and lv[key] == "ver" else None
    if not _writing():
        return None
    # ação sem sessão própria: recusada só se todas as sessões marcadas que abrem a seção dela forem de visualizar
    endpoint = request.endpoint or ""
    section = secoes.section_of(endpoint, request.view_args)
    wanted = CRM_SECTIONS if endpoint.startswith("v2.crm_") else ({section} if section else set())
    if not wanted:
        return None
    every = items()
    related = [lv[k] for k in lv if k in every and every[k]["sections"] & wanted]
    return "readonly" if related and all(v == "ver" for v in related) else None


def readonly_here() -> bool:
    lv = levels()
    if lv is None:
        return False
    key = current_page()
    return key is not None and lv.get(key) == "ver"


# ------------------------------------------------------------------ lista de Usuários

def summary(user) -> dict:
    """O que a coluna Sessões liberadas mostra para uma pessoa."""
    if user.is_admin or user.is_master:
        return {"label": "Todas", "detail": "pelo crachá", "custom": False}
    lv = secoes.page_levels(user)
    if lv is None:
        return {"label": "Padrão da função", "detail": "", "custom": False}
    every = items()
    marked = [k for k in lv if k in every]
    viewer = sum(1 for k in marked if lv[k] == "ver")
    detail = f"{viewer} só visualiza" if viewer == 1 else (f"{viewer} só visualizam" if viewer else "todas como editor")
    return {"label": f"{len(marked)} {'sessão' if len(marked) == 1 else 'sessões'}", "detail": detail, "custom": True}

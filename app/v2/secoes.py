"""Seções da nova versão (V0): o que existe em cada bloco, onde mora e quem pode ver.

As telas do sistema atual (Fila, Bases, Ligações, Metas, Pipeline, Envios, Usuários, Integração, Alertas) entram
na nova versão com o mesmo código e os mesmos dados: os blueprints do sistema atual são registrados uma segunda vez
com o prefixo /v2/... (ver shell.py) e as páginas são desenhadas dentro da moldura da nova versão. Nada do que grava
dados do Pipedrive muda.

Cada seção tem uma chave. O perfil de acesso de cada pessoa (tabela v2_user_access) diz quais chaves ela vê.
"""

from flask import url_for
from flask_login import current_user

# Seções de cada bloco, na ordem das abas. endpoint/args: para onde a aba leva.
SECTIONS = {
    "crm": [
        ("atividades", "Atividades", "v2.crm_atividades", {}),
        ("crm", "CRM: painel e leads", "v2.crm_painel", {}),
        ("crm_bases", "Bases de leads", "v2.lead_bases", {}),
        ("funil_sdr", "Funil de prospecção", "v2.crm_sdr", {}),
        ("funil_vendas", "Funil de vendas", "v2.crm_vendas", {}),
        ("reunioes", "Reuniões", "v2.crm_reunioes", {}),
        ("crm_metas", "Metas e resultados", "v2.crm_metas", {}),
        ("cadencias", "Cadências", "v2.crm_cadencias", {}),
        ("mensagens", "Mensagens de WhatsApp", "v2.crm_mensagens", {}),
    ],
    "comercial": [
        ("painel", "Painel", "v2.block_tab", {"block": "comercial", "tab": "painel"}),
        ("fila", "Fila", "v2_fila.index", {}),
        ("bases", "Bases", "v2_main.dashboard", {}),
        ("ligacoes", "Ligações", "v2_calls.index", {}),
        ("metas", "Metas", "v2_goals.index", {}),
        ("pipeline", "Funil do Pipedrive", "v2_pipeline.index", {}),
        ("envios", "Envios", "v2_main.activity_uploads", {}),
        ("bestpipe", "Quadro do Pipedrive", "v2.block_tab", {"block": "comercial", "tab": "bestpipe"}),
        ("prospeccao", "Resumo do mês", "v2.block_tab", {"block": "comercial", "tab": "prospeccao"}),
        ("cof", "COF", "v2.block_tab", {"block": "comercial", "tab": "cof"}),
        ("comissoes", "Comissões", "v2.block_tab", {"block": "comercial", "tab": "comissoes"}),
    ],
    "configuracoes": [
        ("usuarios", "Usuários", "v2_users.index", {}),
        ("acessos", "Perfis de acesso", "v2.access", {}),
        ("dados", "Dados e integrações", "v2.data_integrations", {}),
        ("integracao", "Integração", "v2_integration_admin.index", {}),
        ("alertas", "Alertas", "v2_alerts.index", {}),
        ("versoes", "Versões", "v2.versions", {}),
        ("andamento", "Andamento da 2.0", "v2.overview", {}),
        ("menu", "Menu", "v2.menu_config", {}),
    ],
}
CONFIG_BLOCK = {"key": "configuracoes", "label": "Configurações", "icon": "settings",
                "summary": "Usuários, perfis de acesso, dados e integrações, alertas, versões e menu."}
# Ficam no perfil de acesso, mas o botão mora em outro lugar do menu (a integração legada foi para Dados do Pipedrive)
CONFIG_ELSEWHERE = {"integracao"}

# Blocos que, por enquanto, são uma seção só (todas as abas juntas)
WHOLE_BLOCKS = ["gestao", "marketing", "onboarding", "ongoing"]

LABELS = {key: label for items in SECTIONS.values() for key, label, _e, _a in items}
LABELS.update({"gestao": "Gestão à Vista", "marketing": "Marketing", "onboarding": "Onboarding",
               "ongoing": "Ongoing"})
ALL = [key for items in SECTIONS.values() for key, *_ in items] + WHOLE_BLOCKS
# Só administradores (alertas ficam liberados para os outros perfis: é onde o sino leva)
CONFIG = [key for key, *_ in SECTIONS["configuracoes"] if key != "alertas"]

# Perfis prontos. Admin e admin master vêm do cadastro do usuário (Usuários); os outros, da tabela de acessos.
PROFILES = {
    "admin": ("Administrador", "Tudo, inclusive usuários, integração e configurações.", ALL),
    "gestor": ("Gestor (sub-admin)", "Todos os painéis e telas do comercial e da gestão; sem usuários, "
               "integração nem configurações.", [k for k in ALL if k not in CONFIG]),
    "sdr": ("SDR", "No CRM, as próprias atividades, o funil de prospecção, as reuniões, metas e resultados, as "
            "cadências e as mensagens; e as próprias metas e ligações do Pipedrive (sistema atual).",
            ["atividades", "funil_sdr", "reunioes", "crm_metas", "cadencias", "mensagens", "metas", "ligacoes"]),
    "closer": ("Closer", "No CRM, as próprias atividades, o funil de vendas, as reuniões, metas e resultados, as "
               "cadências e as mensagens; e as próprias metas e ligações do Pipedrive (sistema atual).",
               ["atividades", "funil_vendas", "reunioes", "crm_metas", "cadencias", "mensagens", "metas",
                "ligacoes"]),
    "implantador": ("Implantador", "O onboarding dos franqueados depois do contrato assinado.", ["onboarding", "alertas"]),
    "consultor": ("Consultor estratégico", "O acompanhamento dos franqueados no Ongoing.", ["ongoing", "alertas"]),
    "usuario": ("Usuário", "As telas de trabalho do comercial (fila, bases, ligações, metas, funil e envios) "
                "e os alertas.", ["fila", "bases", "ligacoes", "metas", "pipeline", "envios", "alertas"]),
    "personalizado": ("Personalizado", "Marque seção por seção.", []),
}

# Blueprint do sistema atual -> seção (o que não estiver aqui decide pela regra de endpoint abaixo)
BLUEPRINT_SECTION = {"v2_fila": "fila", "v2_calls": "ligacoes", "v2_goals": "metas", "v2_pipeline": "pipeline",
                     "v2_users": "usuarios", "v2_integration_admin": "integracao", "v2_alerts": "alertas"}
ENVIOS_ENDPOINTS = {"activity_uploads", "upload_activity", "activity_upload_delete", "template_download"}
# Telas do CRM próprio -> seção
CRM_ENDPOINTS = {"crm_painel": "crm", "crm_leads": "crm", "crm_direct_leads": "crm_bases", "crm_sdr": "funil_sdr",
                 "crm_vendas": "funil_vendas", "crm_reunioes": "reunioes", "crm_atividades": "atividades",
                 "crm_metas": "crm_metas", "crm_metas_salvar": "crm_metas", "crm_cadencias": "cadencias",
                 "crm_mensagens": "mensagens"}
# Endpoints que qualquer pessoa logada usa, de qualquer seção (sino de notificações)
OPEN_ENDPOINTS = {"v2_alerts.new_alerts", "v2_alerts.seen", "v2.home", "v2.account", "v2.back_to_legacy"}


def section_of(endpoint: str | None, view_args: dict | None = None) -> str | None:
    """Seção de uma rota da nova versão (None: liberada para qualquer pessoa logada)."""
    if not endpoint or endpoint in OPEN_ENDPOINTS:
        return None
    blueprint, _, name = endpoint.partition(".")
    if blueprint == "v2_main":
        return "envios" if name in ENVIOS_ENDPOINTS else "bases"
    if blueprint in BLUEPRINT_SECTION:
        return BLUEPRINT_SECTION[blueprint]
    if blueprint == "v2":
        args = view_args or {}
        if name == "block_tab":
            block = args.get("block")
            if block == "configuracoes":
                return None  # a rota leva à primeira aba de configurações que a pessoa vê
            if block != "comercial":
                return block if block in LABELS else None  # bloco que não existe: a rota responde 404
            tab = args.get("tab", "painel")
            if tab == "base":
                return "bases"  # gestão de base nativa: mesma seção das Bases
            return tab if tab in LABELS else None  # aba que não existe: a rota responde 404
        if name in ("save_scenario", "save_goals", "add_goal_person", "remove_goal_person"):
            return "gestao"
        if name == "bestpipe_files":
            return "bestpipe"
        if name.startswith("access"):
            return "acessos"
        if name in ("versions", "legacy_switch"):
            return "versoes"
        if name in ("overview", "backlog_save", "backlog_add", "backlog_remove"):
            return "andamento"
        if name.startswith("menu_"):
            return "menu"
        if name.startswith("data_"):
            return "dados"
        if name.startswith("lead_base"):
            return "crm_bases"  # Bases de leads da 2.0 (lead_bases_views.py)
        if name.startswith("crm_"):
            return CRM_ENDPOINTS.get(name)  # ficha e ações do lead: a tela confere quem vê o lead (crm_views.py)
    return None


def profile_of(user) -> tuple[str, list[str]]:
    """Perfil e seções de uma pessoa. Admin e master: tudo. Os outros: o que está salvo ou o padrão do perfil."""
    if user.is_admin or user.is_master:
        return "admin", list(ALL)
    from .models import V2UserAccess

    from ..models import db

    saved = db.session.get(V2UserAccess, user.id) if user.id else None
    if saved and saved.profile in PROFILES:
        sections = saved.section_list if saved.profile == "personalizado" else PROFILES[saved.profile][2]
        return saved.profile, [s for s in sections if s in ALL and s not in CONFIG]
    return default_profile(user), PROFILES[default_profile(user)][2]


# Perfis que veem os números do time inteiro em Metas, Ligações e Fila, mesmo ligados a um usuário do Pipedrive
TEAM_VIEW = {"gestor"}


def sees_team(user) -> bool:
    saved = saved_access(user)
    return saved is not None and saved.profile in TEAM_VIEW


def default_profile(user) -> str:
    """Sem perfil salvo: o mesmo acesso do sistema atual (ligado a um usuário do Pipedrive = SDR/closer)."""
    from ..models import PipedriveUser, db
    from sqlalchemy import func

    owner = None
    if user.pd_user_id:
        owner = db.session.get(PipedriveUser, user.pd_user_id)
    elif user.email:
        owner = PipedriveUser.query.filter(func.lower(PipedriveUser.email) == user.email.lower()).first()
    if owner is None:
        return "usuario"
    return "closer" if owner.role == "closer" else "sdr"


def allowed() -> set[str]:
    """Seções que a pessoa logada vê (calculado uma vez por requisição)."""
    from flask import g

    if not current_user.is_authenticated:
        return set()
    if "_v2_sections" not in g:
        g._v2_sections = set(profile_of(current_user)[1])
    return g._v2_sections


def can(section: str | None) -> bool:
    return section is None or section in allowed()


LANDING = ["atividades", "crm", "painel", "fila", "metas"]


def first_url() -> str | None:
    """Primeira tela que a pessoa pode abrir (entrada da nova versão e para onde vai quem cai numa seção sem
    acesso): o painel do CRM; sem ele, o painel comercial; sem ele, a fila; sem ela, as metas (SDR e closer);
    senão a primeira aba."""
    where = {key: (endpoint, args) for items in SECTIONS.values() for key, _l, endpoint, args in items}
    for key in LANDING:
        if key in allowed():
            return url_for(where[key][0], **where[key][1])
    for block in ("crm", "comercial", "configuracoes"):
        for key, _label, endpoint, args in SECTIONS[block]:
            if key in allowed():
                return url_for(endpoint, **args)
    for key in WHOLE_BLOCKS:
        if key in allowed():
            return url_for("v2.block_tab", block=key)
    return None


def tabs(block: str) -> list[dict]:
    """Abas de um bloco que a pessoa vê."""
    return [{"key": key, "label": label, "url": url_for(endpoint, **args)}
            for key, label, endpoint, args in SECTIONS.get(block, []) if key in allowed()]


def current_section() -> tuple[str | None, str | None]:
    """(bloco, seção) da página aberta, para destacar o menu e a aba."""
    from flask import request

    section = section_of(request.endpoint, request.view_args)
    for block, items in SECTIONS.items():
        if section in [k for k, *_ in items]:
            return block, section
    if request.endpoint == "v2.block_tab" and request.view_args:
        return request.view_args.get("block"), section
    return None, section


def section_groups(keys: list[str]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Seções agrupadas por bloco, para as caixas do perfil personalizado."""
    groups = [("CRM", [(k, LABELS[k]) for k, *_ in SECTIONS["crm"] if k in keys])]
    groups.append(("Comercial e dados do Pipedrive", [(k, LABELS[k]) for k, *_ in SECTIONS["comercial"] if k in keys]))
    groups.append(("Outros blocos", [(k, LABELS[k]) for k in WHOLE_BLOCKS if k in keys]))
    groups.append(("Configurações", [(k, LABELS[k]) for k, *_ in SECTIONS["configuracoes"] if k in keys]))
    return [g for g in groups if g[1]]


# Função de cada pessoa no time, que vale também para quem tem o crachá de admin ou admin master: os crachás dão
# acesso a tudo, mas não mudam o que a pessoa faz (Ramon Capone continua gestor comercial, quem é SDR continua SDR).
FUNCTIONS = ("sdr", "closer", "implantador", "consultor", "gestor", "usuario")


def function_of(user) -> str:
    """Função no time (sdr, closer, implantador, consultor, gestor ou usuario): a salva em Perfis de acesso, senão a padrão."""
    saved = saved_access(user)
    if saved is not None:
        return saved.profile if saved.profile in FUNCTIONS else "usuario"
    return default_profile(user)


def badges(user) -> list[str]:
    """Crachás: dão acesso a tudo, sem tirar a função da pessoa."""
    if getattr(user, "is_master", False):
        return ["Admin master"]
    return ["Administrador"] if getattr(user, "is_admin", False) else []


CARGO = ("acessos", "cargo")  # v2_document: cargo escrito de cada pessoa ("Implantador", "Gestor comercial")


def cargo_of(user) -> str | None:
    import json

    from .models import V2Document

    if not user or not user.id:
        return None
    doc = V2Document.query.filter_by(space=CARGO[0], collection=CARGO[1], doc_id=str(user.id)).first()
    try:
        return (json.loads(doc.data or "{}").get("cargo") or None) if doc else None
    except ValueError:
        return None


def set_cargo(user, cargo: str, editor_id: int | None) -> bool:
    """Grava o cargo escrito (vazio apaga). Devolve se mudou."""
    import json

    from ..models import db
    from .models import V2Document

    cargo = " ".join((cargo or "").split())[:80]
    doc = V2Document.query.filter_by(space=CARGO[0], collection=CARGO[1], doc_id=str(user.id)).first()
    if (cargo_of(user) or "") == cargo:
        return False
    if not cargo:
        db.session.delete(doc)
    else:
        if doc is None:
            doc = V2Document(space=CARGO[0], collection=CARGO[1], doc_id=str(user.id))
            db.session.add(doc)
        doc.data, doc.updated_by = json.dumps({"cargo": cargo}), editor_id
    db.session.commit()
    return True


def saved_access(user):
    from ..models import db
    from .models import V2UserAccess

    return db.session.get(V2UserAccess, user.id) if user.id else None


def save_access(user, profile: str, sections: list[str], editor_id: int | None) -> None:
    """Grava o perfil (e, no personalizado, as seções) de uma pessoa. Só a tabela v2_user_access muda."""
    import json
    from datetime import datetime, timezone

    from ..models import db
    from .models import V2UserAccess

    clean = [k for k in ALL if k in set(sections) and k not in CONFIG] if profile == "personalizado" else []
    row = saved_access(user)
    if row is None:
        row = V2UserAccess(user_id=user.id)
        db.session.add(row)
    row.profile = profile
    row.sections = json.dumps(clean)
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    row.updated_by = editor_id
    db.session.commit()


def reset_access(user) -> bool:
    """Volta a pessoa ao perfil padrão (apaga o que estava salvo para ela)."""
    from ..models import db

    row = saved_access(user)
    if row is None:
        return False
    db.session.delete(row)
    db.session.commit()
    return True

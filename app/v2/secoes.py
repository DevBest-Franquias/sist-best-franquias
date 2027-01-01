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
        ("funil_sdr", "Pipeline SDR", "v2.crm_sdr", {}),
        ("funil_vendas", "Pipeline Closer", "v2.crm_vendas", {}),
        ("reunioes", "Reuniões", "v2.crm_painel", {"_anchor": "reunioes"}),
        ("crm_metas", "Metas e KPI’s", "v2.crm_metas", {}),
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
        ("dados", "Dados e integrações", "v2.data_integrations", {}),
        ("integracao", "Integração", "v2_integration_admin.index", {}),
        ("alertas", "Alertas", "v2_alerts.index", {}),
        ("avisos", "Notificações", "v2.notices_config", {}),
        ("versoes", "Versões", "v2.versions", {}),
        ("andamento", "Backlog", "v2.overview", {}),
    ],
}
CONFIG_BLOCK = {"key": "configuracoes", "label": "Configurações", "icon": "settings",
                "summary": "Usuários (função, crachás e telas de cada pessoa), dados e integrações, alertas, versões e menu."}
# Ficam no perfil de acesso, mas o botão mora em outro lugar do menu (a integração legada foi para Dados do Pipedrive)
CONFIG_ELSEWHERE = {"integracao"}

# Blocos que, por enquanto, são uma seção só (todas as abas juntas)
WHOLE_BLOCKS = ["gestao", "marketing", "onboarding", "ongoing"]

LABELS = {key: label for items in SECTIONS.values() for key, label, _e, _a in items}
LABELS.update({"gestao": "Liderança", "marketing": "Marketing", "onboarding": "Onboarding",
               "ongoing": "Ongoing"})
ALL = [key for items in SECTIONS.values() for key, *_ in items] + WHOLE_BLOCKS
# Só administradores (alertas ficam liberados para os outros perfis: é onde o sino leva)
CONFIG = [key for key, *_ in SECTIONS["configuracoes"] if key != "alertas"]

# Perfis prontos. Admin e admin master vêm do cadastro do usuário (Usuários); os outros, da tabela de acessos.
PROFILES = {
    "admin": ("Administrador", "Tudo, inclusive usuários, integração e configurações.", ALL),
    "gestor": ("Gestor comercial", "Todos os painéis e telas do comercial e da gestão; sem usuários, "
               "integração nem configurações.", [k for k in ALL if k not in CONFIG]),
    "sdr": ("SDR", "No CRM, as próprias atividades, o funil de prospecção, as reuniões, metas e KPI’s, as "
            "cadências e as mensagens; e as próprias metas e ligações do Pipedrive (sistema atual).",
            ["atividades", "funil_sdr", "reunioes", "crm_metas", "cadencias", "mensagens", "metas", "ligacoes"]),
    "closer": ("Closer", "No CRM, as próprias atividades, o funil de vendas, as reuniões, metas e KPI’s, as "
               "cadências e as mensagens; as COFs enviadas; e as próprias metas e ligações do Pipedrive (sistema "
               "atual).",
               ["atividades", "funil_vendas", "reunioes", "crm_metas", "cadencias", "mensagens", "cof", "metas",
                "ligacoes"]),
    "implantador": ("Implantador", "O onboarding dos franqueados depois do contrato assinado: o funil de onboarding "
                    "e as próprias atividades.", ["onboarding", "atividades", "alertas"]),
    "consultor": ("Consultor estratégico", "O acompanhamento dos franqueados no Ongoing.", ["ongoing", "alertas"]),
    # 2.0.0-alfa.115: começa só com os alertas; as telas se marcam em cada pessoa (Usuários → Sessões liberadas)
    "acelerador": ("Acelerador", "Só os alertas; as outras telas se marcam em cada pessoa, nas sessões liberadas.",
                   ["alertas"]),
    "usuario": ("Usuário", "As telas de trabalho do comercial (fila, bases, ligações, metas, funil e envios) "
                "e os alertas.", ["fila", "bases", "ligacoes", "metas", "pipeline", "envios", "alertas"]),
    "personalizado": ("Personalizado", "Marque tela por tela.", []),  # antigo; hoje o cargo leva as telas marcadas
}

# Blueprint do sistema atual -> seção (o que não estiver aqui decide pela regra de endpoint abaixo)
BLUEPRINT_SECTION = {"v2_fila": "fila", "v2_calls": "ligacoes", "v2_goals": "metas", "v2_pipeline": "pipeline",
                     "v2_users": "usuarios", "v2_integration_admin": "integracao", "v2_alerts": "alertas"}
ENVIOS_ENDPOINTS = {"activity_uploads", "upload_activity", "activity_upload_delete", "template_download"}
# Telas do CRM próprio -> seção
CRM_ENDPOINTS = {"crm_painel": "crm", "crm_leads": "crm", "crm_manual_leads": "bases", "crm_base_search": "bases", "crm_lead_delete": "bases", "crm_cadastrar_lead": "bases",
                 "crm_importar_base": "bases", "crm_direct_leads": "crm_bases", "crm_sdr": "funil_sdr", "crm_play": "funil_sdr",
                 "crm_base_pipeline": "bases", "crm_contact_pipeline": "bases", "crm_contact_done": "bases", "crm_pipe_search": "bases", "crm_pipe_person": "bases", "crm_conferencia_pipedrive": "bases", "crm_devolver_base": "funil_sdr",
                 "crm_vendas": "funil_vendas", "crm_reunioes": "reunioes", "crm_atividades": "atividades",
                 "crm_ligacoes": "atividades", "crm_ligacoes_conectar": "atividades",
                 "crm_ligacoes_desconectar": "atividades",
                 "crm_ligacoes_power": "atividades", "crm_ligacoes_power_agora": "atividades",
                 "crm_metas": "crm_metas", "crm_cadencias": "cadencias", "crm_cadencia_atividade": "cadencias", "crm_cadencia_situacao": "cadencias",
                 "crm_cadencia_atividade_excluir": "cadencias", "crm_cadencia_mensagem": "cadencias", "crm_cadencia_tentativa": "cadencias",
                 "crm_mensagens": "mensagens", "crm_mensagens_atividades": "mensagens",
                 "crm_mensagem_variacoes": "mensagens", "crm_onboarding": "onboarding",
                 "crm_onb_board": "onboarding", "crm_onb_metas": "onboarding", "crm_onb_move": "onboarding", "crm_onb_models": "onboarding",
                 "crm_onb_model": "onboarding",
                 "crm_onb_model_save": "onboarding"}
# Endpoints que qualquer pessoa logada usa, de qualquer seção (sino de notificações)
OPEN_ENDPOINTS = {"v2.notices_new", "v2.notices_seen",
                  "v2_alerts.new_alerts", "v2_alerts.seen", "v2.home", "v2.account", "v2.back_to_legacy",
                  "v2.account_photo", "v2.user_photo", "v2.ver_como_sair"}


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
        if name in ("save_scenario", "save_goals", "save_goal_vis", "save_goals_day") or name.startswith("goal_"):
            return "gestao"
        if name == "bestpipe_files":
            return "bestpipe"
        if name.startswith(("access", "user_")):
            return "usuarios"  # perfis de acesso moram em Usuários (2.0.0-alfa.18)
        if name == "notices_config":
            return "avisos"  # só administradores (avisos.py)
        if name in ("versions", "legacy_switch"):
            return "versoes"
        if name in ("overview", "backlog_save", "backlog_add", "backlog_remove"):
            return "andamento"
        if name.startswith("data_"):
            return "dados"
        if name.startswith("cof_"):
            return "cof"  # telas do envio de COF (cof_views.py)
        if name.startswith("com_"):
            return "comissoes"  # telas e API de comissões (com_views.py)
        if name.startswith("lead_base"):
            return "crm_bases"  # Bases de leads da 2.0 (lead_bases_views.py)
        if name == "crm_painel":
            # o painel traz as reuniões (2.0.0-alfa.28): abre para quem tem o painel ou as reuniões no perfil
            return "crm" if can("crm") or not can("reunioes") else "reunioes"
        if name.startswith("crm_"):
            return CRM_ENDPOINTS.get(name)  # ficha e ações do lead: a tela confere quem vê o lead (crm_views.py)
    return None


def profile_of(user) -> tuple[str, list[str]]:
    """Perfil e telas de uma pessoa. Admin e master: tudo. Os outros: as telas do cargo salvo ou as marcadas uma a
    uma (quando o cargo foi personalizado); sem nada salvo, usuário."""
    if user.is_admin or user.is_master:
        return "admin", list(ALL)
    saved = saved_access(user)
    if saved and saved.profile in PROFILES:
        levels = page_levels(user)
        if levels is not None:  # sessões liberadas uma a uma (2.0.0-alfa.51): podem incluir topo e configurações
            from . import acessos

            opened = acessos.sections_of(levels)
            return saved.profile, [s for s in ALL if s in opened]
        custom = saved.profile == "personalizado" or bool(saved.section_list)
        if custom:
            sections = saved.section_list
        else:  # várias funções: as telas de todas elas
            sections = {s for f in functions_of(user) for s in PROFILES[f][2]}
        return saved.profile, [s for s in ALL if s in set(sections) and s not in CONFIG]
    return default_profile(user), PROFILES[default_profile(user)][2]


def page_levels(user) -> dict | None:
    """Sessões liberadas uma a uma ({chave: "editar" | "ver"}); None: valem as sessões padrão das funções."""
    saved = saved_access(user)
    if saved is None or not saved.pages:
        return None
    return saved.page_levels or None


def is_custom(user) -> bool:
    saved = saved_access(user)
    return bool(saved) and (saved.profile == "personalizado" or bool(saved.section_list)
                            or page_levels(user) is not None)


# Perfis que veem os números do time inteiro em Metas, Ligações e Fila, mesmo ligados a um usuário do Pipedrive
TEAM_VIEW = {"gestor"}


def sees_team(user) -> bool:
    return any(f in TEAM_VIEW for f in functions_of(user))


def default_profile(user) -> str:
    """Sem cargo salvo: usuário. Desde a 2.0.0-alfa.18 o cargo não vem mais do vínculo com o Pipedrive (a migração 12
    gravou o cargo de quem dependia dele)."""
    return "usuario"


def allowed() -> set[str]:
    """Seções que a pessoa logada vê (calculado uma vez por requisição)."""
    from flask import g

    if not current_user.is_authenticated:
        return set()
    if "_v2_sections" not in g:  # (as sessões marcadas uma a uma entram aqui pelas seções que abrem)
        g._v2_sections = set(profile_of(current_user)[1])
    return g._v2_sections


def can(section: str | None) -> bool:
    return section is None or section in allowed()


LANDING = ["atividades", "crm", "painel", "fila", "metas"]


def first_url() -> str | None:
    """Primeira tela que a pessoa pode abrir (entrada da nova versão e para onde vai quem cai numa seção sem
    acesso): o painel do CRM; sem ele, o painel comercial; sem ele, a fila; sem ela, as metas (SDR e closer);
    senão a primeira aba."""
    if page_levels(current_user) is not None and not (current_user.is_admin or current_user.is_master):
        from . import menu  # sessões marcadas uma a uma: a primeira do menu (ou do topo e das configurações)

        target = menu.first_url()
        if target:
            return target
        for key, _l, endpoint, args in SECTIONS["configuracoes"]:
            if key in allowed():
                return url_for(endpoint, **args)
        return None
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
FUNCTIONS = ("sdr", "closer", "implantador", "consultor", "acelerador", "gestor", "usuario")


def function_of(user) -> str:
    """Função principal no time (sdr, closer, implantador, consultor, acelerador, gestor ou usuario), salva em Usuários; sem
    nada, usuário. Quem tem várias (2.0.0-alfa.51): a primeira, na ordem de FUNCTIONS; todas em functions_of."""
    saved = saved_access(user)
    if saved is not None:
        return saved.profile if saved.profile in FUNCTIONS else "usuario"
    return default_profile(user)


def functions_of(user) -> list[str]:
    """Todas as funções da pessoa, na ordem de FUNCTIONS: ela entra nos pipelines e nas metas de cada uma."""
    saved = saved_access(user)
    if saved is None:
        return [default_profile(user)]
    chosen = set(saved.function_list) | {function_of(user)}
    return [f for f in FUNCTIONS if f in chosen]


def functions_label(user) -> str:
    return " · ".join(PROFILES[f][0] for f in functions_of(user))


def badges(user) -> list[str]:
    """Crachás de permissão: dão acesso a tudo, sem tirar o cargo da pessoa. Admin master também promove outras
    pessoas a admin master."""
    if getattr(user, "is_master", False):
        return ["Admin master"]
    return ["Administrador"] if getattr(user, "is_admin", False) else []


def saved_access(user):
    from ..models import db
    from .models import V2UserAccess

    return db.session.get(V2UserAccess, user.id) if user.id else None


def save_access(user, profile: str, sections: list[str], editor_id: int | None, functions: list[str] | None = None,
                pages: dict | None = None) -> None:
    """Grava as funções (profile é a principal) e, se marcadas uma a uma, as sessões liberadas com o nível de cada
    uma. Só a tabela v2_user_access muda."""
    import json
    from datetime import datetime, timezone

    from ..models import db
    from .models import V2UserAccess

    clean = [k for k in ALL if k in set(sections) and k not in CONFIG]  # vazio: as telas do cargo
    row = saved_access(user)
    if row is None:
        row = V2UserAccess(user_id=user.id)
        db.session.add(row)
    chosen = set(functions or []) | {profile}
    row.profile = profile
    row.functions = json.dumps([f for f in FUNCTIONS if f in chosen])
    row.pages = json.dumps(pages) if pages else None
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

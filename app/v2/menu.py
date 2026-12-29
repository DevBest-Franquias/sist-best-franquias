"""Menu da nova versão: uma seção por área (Marketing, Comercial, Onboarding, Ongoing, Gestão à Vista…), cada uma com os
botões das telas. A área se escolhe na lista do topo (à direita) e o menu lateral mostra só as telas dela.

O menu é definido aqui, no código (MENU): quais seções existem, o nome, o ícone, a ordem e as telas de cada uma. Até a
2.0.0-alfa.28 o admin master mudava isso em Configurações → Menu; essa tela saiu, e o que ficou salvo dela no banco não
vale mais. O menu só decide onde cada tela aparece: quem pode abrir cada tela continua sendo o perfil de acesso
(secoes.py). Configurações fica sempre no rodapé do menu (não entra aqui, para ninguém se trancar fora).
"""

from dataclasses import dataclass, field

from flask import g, request, url_for

from . import atividades, secoes


@dataclass(frozen=True)
class Page:
    key: str
    label: str
    icon: str
    endpoint: str
    args: dict = field(default_factory=dict, hash=False)
    access: str | tuple = ""  # chave do perfil de acesso (secoes.py); várias: basta uma delas
    home: str = ""  # seção do MENU onde a tela fica ("" = fora do menu, como Envios, que mora dentro de Bases)
    hint: str = ""  # descrição curta da tela
    group: str = ""  # grupo (sanfona) dentro da área: GROUPS
    also: str = ""  # outra chave do perfil que a pessoa também precisa ter para ver a tela no menu
    team: bool = False  # só para quem vê o time (líder, admin e admin master)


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
    # Atividades dentro de SDR, de Closer e do Onboarding (2.0.0-alfa.33): cada uma com as atividades daquele papel
    Page("crm.atividades", "Atividades", "list-checks", "v2.crm_atividades", {"funcao": "sdr"}, "atividades", "crm",
         "O que o SDR faz hoje: atrasadas, para hoje, reuniões e leads sem próximo passo (lista e calendário)",
         group="sdr"),
    Page("crm.atividades_closer", "Atividades", "list-checks", "v2.crm_atividades", {"funcao": "closer"},
         "atividades", "crm", "O que o closer faz hoje: atrasadas, para hoje, reuniões e leads sem próximo passo",
         group="closer"),
    Page("onboarding.atividades", "Atividades", "list-checks", "v2.crm_atividades", {"funcao": "onboarding"},
         "atividades", "onboarding", "O que o implantador faz hoje: atrasadas, para hoje e leads sem próximo passo",
         also="onboarding"),
    Page("crm.ligacoes", "Ligações", "phone", "v2.crm_ligacoes", {}, "atividades", "crm",
         "Ligações pela API4COM: conectar, números de cada pessoa e gravações"),
    Page("crm.painel", "Painel", "layout-dashboard", "v2.crm_painel", {}, ("crm", "reunioes"), "crm",
         "Funis, números do mês e as reuniões: para registrar, próximas, comparecimento e no-show"),
    Page("crm.bases", "Bases de leads", "layers", "v2.lead_bases", {}, "crm_bases", "crm",
         "Planilhas importadas que viram leads, e direcionar para os SDRs"),
    Page("crm.sdr", "Pipeline SDR", "funnel", "v2.crm_sdr", {}, "funil_sdr", "crm",
         "Funil de prospecção do SDR: o ganho é a reunião agendada", group="sdr"),
    Page("crm.vendas", "Pipeline Closer", "kanban", "v2.crm_vendas", {}, "funil_vendas", "crm",
         "Funil de vendas do closer, da reunião ao contrato", group="closer"),
    Page("crm.metas", "Metas e KPI’s", "target", "v2.crm_metas", {"funcao": "sdr"}, "crm_metas", "crm",
         "Indicadores do dia e do mês de cada SDR, com as metas do SDR", group="sdr"),
    Page("crm.metas_closer", "Metas e KPI’s", "target", "v2.crm_metas", {"funcao": "closer"}, "crm_metas",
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
    # Bases de leads é a tela de bases do sistema atual desde a 2.0.0-alfa.45 (antes em Dados do Pipedrive), com o
    # quadro dos leads inseridos individualmente; as bases do CRM saíram do menu (Envios fica dentro dela)
    Page("bases", "Bases de leads", "layers", "v2_main.dashboard", {}, "bases", "crm",
         "Bases de contatos do sistema atual (Envios fica dentro de Bases)"),
    Page("fila", "Fila", "list-checks", "v2_fila.index", {}, "fila", "pipedrive", "Fila de contatos do dia"),
    Page("ligacoes", "Ligações", "phone", "v2_calls.index", {}, "ligacoes", "pipedrive", "Ligações e WhatsApp"),
    Page("integracao", "Integração com o Pipedrive", "plug", "v2_integration_admin.index", {}, "integracao",
         "pipedrive", "Webhook, sincronização e usuários do Pipedrive (legado, saiu de Configurações)"),
    Page("envios", "Envios", "upload", "v2_main.activity_uploads", {}, "envios", "",
         "Planilhas de atividades (fica dentro de Bases)"),
    # COF fica no time comercial e as comissões no Ongoing (2.0.0-alfa.17)
    Page("cof", "COF", "clipboard-check", "v2.cof_envios", {}, "cof", "crm",
         "COFs enviadas, abertura, formulário de qualificação, contratos e aditivos (consulta)"),
    # Contratos e aditivos (uma tela com as duas abas) e o formulário de qualificação: fora da tela do COF, direto no
    # menu do Comercial (2.0.0-alfa.41); as mensagens padrão da COF viraram uma aba de Mensagens
    Page("cof.contratos", "Contratos e aditivos", "file-text", "v2.cof_contratos", {}, "cof", "crm",
         "Contratos e aditivos de franquia em PDF, a partir dos modelos"),
    Page("cof.formulario", "Formulário de qualificação", "list-checks", "v2.cof_formulario_editar", {}, "cof", "crm",
         "Perguntas que o candidato responde no link do formulário"),
    Page("comissoes", "Comissões", "coins", "v2.com_inicio", {}, "comissoes", "ongoing",
         "Vendas, parcelas, notas e SplitC das unidades (consulta)"),
    Page("gestao.painel", "Painel", "gauge", "v2.block_tab", _block("gestao"), "gestao", "gestao",
         "Planejado × real"),
    # dentro de Metas e KPI’s (aba), fora do menu desde a 2.0.0-alfa.33
    Page("gestao.simulador", "Simulador de produtividade", "calculator", "v2.block_tab", _block("gestao", "simulador"),
         "gestao", "", "Gestão de rendimento"),
    Page("gestao.metas", "Metas e KPI’s", "target", "v2.block_tab", _block("gestao", "metas"), "gestao", "gestao",
         "Metas e resultados de cada área e de cada colaborador"),
    Page("gestao.tv", "Dashboard TV", "tv", "v2.block_tab", _block("gestao", "tv"), "gestao", "gestao",
         "A produção do dia do Comercial em tela cheia, para a TV do escritório"),
    Page("marketing.painel", "Painel", "megaphone", "v2.block_tab", _block("marketing"), "marketing", "marketing"),
    Page("marketing.copy", "Guia de copy e contratos", "file-text", "v2.block_tab", _block("marketing", "copy"),
         "marketing", "marketing", "Sistema próprio, em integração"),
    Page("onboarding.implantacao", "Painel de implantação", "layout-dashboard", "v2.crm_onb_board", {}, "onboarding",
         "onboarding", "Franqueados em implantação por semana, com o cronograma de cada um"),
    Page("onboarding.metas", "Metas e KPI’s", "target", "v2.crm_onb_metas", {}, "onboarding", "onboarding",
         "Metas do Onboarding e de cada implantador, definidas na Liderança"),
    # fora do menu desde a 2.0.0-alfa.192: abrem pelo Ajustar do cronograma e pelo painel (acessos.INSIDE)
    Page("onboarding.modelos", "Cronograma padrão", "layers", "v2.crm_onb_models", {}, "onboarding", "",
         "Etapas, prazos, responsáveis e dependências que cada franqueado novo recebe"),
    Page("onboarding.funil", "Funil de onboarding", "kanban", "v2.crm_onboarding", {}, "onboarding", "",
         "Do contrato assinado ao franqueado implantado, com os concluídos e perdidos"),
    Page("onboarding.painel", "Painel do Pipedrive", "rocket", "v2.block_tab", _block("onboarding"), "onboarding",
         "", "Funil de onboarding do Pipedrive (espelho)"),
    Page("ongoing.painel", "Painel", "repeat", "v2.block_tab", _block("ongoing"), "ongoing", "ongoing"),
]
PAGES = {p.key: p for p in _PAGES}

# "andamento": sistema próprio que ainda está sendo integrado (selo no menu)
STATUSES = {"": "No ar", "andamento": "Em andamento"}

# Uma seção por área da empresa, na ordem da lista de áreas do topo (2.0.0-alfa.21), com as telas na ordem do menu
# lateral; os dados do Pipedrive (legado) no fim. Para mudar o menu, mude aqui (e o home da tela, em _PAGES).
MENU = [
    {"id": "marketing", "label": "Marketing", "icon": "megaphone", "status": "",
     "pages": ["marketing.painel", "marketing.copy"]},
    # Comercial (2.0.0-alfa.28): Painel, SDR e Closer em cima; as outras telas embaixo, ainda sem ordem decidida. Leads
    # saiu do menu na 2.0.0-alfa.35 (os leads se veem nos pipelines e em Bases de leads; a lista abre pelo pipeline)
    {"id": "crm", "label": "Comercial", "icon": "briefcase", "status": "",
     "pages": ["crm.painel", "crm.atividades", "crm.sdr", "crm.metas", "crm.atividades_closer", "crm.vendas",
               "crm.metas_closer", "crm.ligacoes", "bases", "crm.cadencias", "crm.mensagens",
               "cof", "cof.contratos", "cof.formulario"]},
    {"id": "onboarding", "label": "Onboarding", "icon": "rocket", "status": "",
     "pages": ["onboarding.implantacao", "onboarding.atividades", "onboarding.metas"]},
    {"id": "ongoing", "label": "Ongoing", "icon": "repeat", "status": "", "pages": ["ongoing.painel", "comissoes"]},
    {"id": "gestao", "label": "Liderança", "icon": "gauge", "status": "",
     "pages": ["gestao.painel", "gestao.metas", "gestao.tv"]},
    {"id": "pipedrive", "label": "Dados do Pipedrive", "icon": "database", "status": "",
     "pages": ["painel", "bestpipe", "pipeline", "metas", "prospeccao", "fila", "ligacoes", "integracao"]},
]
# Seção do legado: o menu desenha ela à parte (tela de Andamento da 2.0 ou rodapé do menu), longe das áreas da 2.0
LEGACY_SECTION = "pipedrive"


def load() -> tuple[list[dict], list[str]]:
    """(seções, telas fora do menu). Cópias: quem chama pode mexer nelas à vontade."""
    sections = [dict(s, pages=list(s["pages"])) for s in MENU]
    placed = {key for s in MENU for key in s["pages"]}
    return sections, [key for key in PAGES if key not in placed]


# ------------------------------------------------------------------ menu da pessoa logada

def current_key(fallback: bool = True) -> str | None:
    """Tela aberta (chave de PAGES ou da seção de configurações). fallback=False: na ficha e nas ações do lead, None
    em vez do funil de onde a pessoa costuma vir (as sessões liberadas decidem essas pelo CRM, acessos.py)."""
    endpoint, args = request.endpoint, request.view_args or {}
    if endpoint and endpoint.startswith("v2.crm_"):
        name = endpoint[len("v2.crm_"):]
        if name == "atividades":
            role = atividades.role_arg()
            return {"sdr": "crm.atividades", "closer": "crm.atividades_closer"}.get(role, "onboarding.atividades")
        if name.startswith("ligacoes"):  # tela Ligações; crm_ligar* são ações do lead
            return "crm.ligacoes"
        if name in ("painel", "sdr", "vendas", "cadencias", "mensagens"):
            return f"crm.{name}"
        if name == "onb_metas":
            return "onboarding.metas"
        if name in ("onb_board", "onb_move"):
            return "onboarding.implantacao"
        if name.startswith("onb_model"):
            return "onboarding.implantacao" if fallback else "onboarding.modelos"  # no menu, o painel
        if name.startswith("onb_") and fallback and secoes.can("onboarding"):
            return "onboarding.implantacao"  # cronograma e etapas de um franqueado
        if name in ("onboarding", "move_onb"):
            return "onboarding.implantacao" if fallback else "onboarding.funil"
        if name.startswith(("cadencia", "horario")):
            return "crm.cadencias"
        if name.startswith(("mensage", "intensidade")):
            return "crm.mensagens"
        if name == "metas" or name.startswith("metas_"):
            return _metas_key()
        if name == "manual_leads" or name.startswith("pipe_"):  # Inseridos individualmente, dentro de Bases de leads (2.0.0-alfa.57)
            return "bases"
        # lista e ficha do lead (Leads está fora do menu desde a 2.0.0-alfa.35): o funil de onde a pessoa costuma vir
        if not fallback:
            return None
        key = g.get("v2_menu_key")  # pipeline mostrado na ficha do lead (2.0.0-alfa.68)
        if key and secoes.can({"crm.sdr": "funil_sdr", "crm.vendas": "funil_vendas"}.get(key, "onboarding")):
            return key
        for key, access in (("crm.sdr", "funil_sdr"), ("crm.vendas", "funil_vendas"),
                            ("onboarding.implantacao", "onboarding")):
            if secoes.can(access):
                return key
        return None
    if endpoint and endpoint.startswith(("v2.cof_contrat", "v2.cof_aditivo")):
        return "cof.contratos"
    if endpoint and endpoint.startswith("v2.cof_formulario"):
        return "cof.formulario"
    if endpoint and endpoint.startswith(("v2.cof_mensage", "v2.cof_variavel")):
        return "crm.mensagens"  # aba COF de Mensagens
    if endpoint and endpoint.startswith("v2.cof_"):
        return "cof"
    if endpoint and endpoint.startswith("v2.lead_base"):
        return "bases"  # bases do CRM, fora do menu desde a 2.0.0-alfa.45
    if endpoint and endpoint.startswith("v2_main.") and secoes.section_of(endpoint, args) in ("envios", "bases"):
        return "bases"  # envios mora dentro de Bases
    if endpoint and endpoint.startswith("v2.goal_"):
        return "gestao.metas"  # janelas de Metas e KPI’s
    if endpoint == "v2.block_tab":
        block, tab = args.get("block"), args.get("tab", "painel")
        if block == "comercial":
            return "bases" if tab == "base" else tab
        if (block, tab) == ("gestao", "simulador"):
            return "gestao.metas"  # aba de Metas e KPI’s
        return f"{block}.{tab}"
    return secoes.section_of(endpoint, args)


def _metas_key() -> str:
    """Metas e KPI’s do SDR ou do closer: o que a tela mostra (funcao no endereço; sem ele, a função da pessoa
    quando ela só trabalha um dos funis)."""
    role = request.args.get("funcao")
    if role not in ("sdr", "closer"):
        role = "closer" if secoes.can("funil_vendas") and not secoes.can("funil_sdr") else "sdr"
    return "crm.metas_closer" if role == "closer" else "crm.metas"


def _team() -> bool:
    from . import crm

    return crm.is_team()


def _visible(page: Page) -> bool:
    from . import acessos

    levels = acessos.levels()
    if levels is not None:  # sessões liberadas uma a uma (2.0.0-alfa.51): só as marcadas
        return page.key in levels and (not page.team or _team())
    keys = page.access if isinstance(page.access, tuple) else (page.access,)
    return (any(secoes.can(k) for k in keys) and (not page.also or secoes.can(page.also)) and (not page.team or _team())
            and (not page.group or secoes.can(GROUPS[page.group]["access"])))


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

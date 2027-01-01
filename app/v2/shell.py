"""As telas do sistema atual dentro da nova versão (V0).

Cada blueprint do sistema atual é registrado uma segunda vez, com o nome "v2_<nome>" e um endereço /v2/...: mesmas
funções, mesmas consultas, mesmos dados. Numa rota "v2_*":
- a página é desenhada com a moldura da nova versão (layout.html escolhe v2/shell.html);
- os links das páginas (url_for nos templates) e os redirecionamentos apontam para o endereço /v2 equivalente,
  para ninguém cair no sistema atual sem querer;
- o perfil de acesso da pessoa decide se ela vê a seção (secoes.py).
Desde a 2.0.0-alfa.4 os endereços do sistema atual (/metas, /fila...) abrem a mesma tela na nova versão. A chave
"Sistema atual" em Configurações → Versões religa o 1.x nos endereços de sempre, sem deploy (volta rápida).
Webhook e tarefa diária do Pipedrive (blueprint integrations) não passam por aqui.
"""

from urllib.parse import urlsplit, urlunsplit

from flask import abort, flash, g, has_request_context, redirect, request, session, url_for
from flask_login import current_user
from werkzeug.exceptions import HTTPException
from werkzeug.routing import RequestRedirect

from . import secoes

# blueprint do sistema atual -> endereço dele na nova versão
PREFIXES = {
    "main": "/v2/comercial/bases",
    "fila": "/v2/comercial/fila",
    "calls": "/v2/comercial/ligacoes",
    "goals": "/v2/comercial/metas",
    "pipeline": "/v2/comercial/pipeline",
    "users": "/v2/configuracoes/usuarios",
    "integration_admin": "/v2/configuracoes/integracao",
}


def register(app, blueprints) -> None:
    for blueprint in blueprints:
        app.register_blueprint(blueprint, name=f"v2_{blueprint.name}", url_prefix=PREFIXES[blueprint.name])
    app.before_request_funcs.setdefault(None, []).insert(0, _enter_shell)  # antes das outras regras de acesso
    app.before_request_funcs[None].insert(1, _leave_legacy)
    app.after_request(_keep_in_shell)
    plain_url_for = app.url_for

    def shell_url_for(endpoint, *args, **values):
        # Dentro da nova versão, url_for("goals.index") (templates e views) leva ao endereço /v2 da mesma tela
        if has_request_context() and g.get("v2_shell"):
            endpoint = alias(endpoint)
        return plain_url_for(endpoint, *args, **values)

    app.url_for = shell_url_for
    app.jinja_env.globals["url_for"] = shell_url_for

    @app.context_processor
    def shell_context():
        if not g.get("v2_shell"):
            return {}
        from .. import version

        from . import atividades, base_pipeline, busca_leads, crm

        return {"v2_nav": nav, "app_version": version.NEXT, "legacy_version": version.LEGACY,
                "build": version.build(), "manual_leads": crm.manual_leads, "find_leads": busca_leads.search,
                # Bases de leads → Pipeline SDR (2.0.0-alfa.75)
                "pipeline_summary": base_pipeline.summary, "pipeline_by_base": base_pipeline.with_card_by_base, "pipeline_cards": base_pipeline.cards_by_contact, "pipeline_entries": base_pipeline.entries,
                "pipeline_cadences": atividades.cadences,  # cadência dos cards criados da base (2.0.0-alfa.129)
                "sdr_choices": crm.sdr_choices, "crm_team": crm.is_team}


# telas avulsas do sistema atual que a nova versão serve com outro endpoint
ENDPOINTS = {"auth.account": "v2.account"}

# telas do sistema atual que saíram da nova versão: o endereço antigo leva à entrada (Alertas, 2.0.0-alfa.273)
GONE = {"alerts"}

# app_setting: "ligado" = o sistema atual (1.x) continua respondendo nos endereços de sempre
LEGACY_KEY = "v2.sistema_atual"


def legacy_on() -> bool:
    from ..models import AppSetting

    return AppSetting.get(LEGACY_KEY) == "ligado"


def set_legacy(on: bool) -> None:
    from ..models import AppSetting, db

    AppSetting.put(LEGACY_KEY, "ligado" if on else "")
    db.session.commit()


def alias(endpoint: str) -> str:
    """Endpoint do sistema atual -> o mesmo na nova versão (se ele mora lá)."""
    if endpoint in ENDPOINTS:
        return ENDPOINTS[endpoint]
    blueprint, dot, name = endpoint.partition(".")
    if dot and blueprint in PREFIXES:
        return f"v2_{blueprint}.{name}"
    return endpoint


def in_shell() -> bool:
    return bool(request.blueprint) and (request.blueprint.startswith("v2_") or request.blueprint == "v2")


def _enter_shell():
    if not in_shell():
        return None
    g.v2_shell = True
    if not current_user.is_authenticated:
        return None  # o login_required de cada tela manda para o login
    if not secoes.can(secoes.section_of(request.endpoint, request.view_args)):
        target = secoes.first_url()
        if target is None or request.method != "GET":
            abort(404)
        flash("Seu perfil de acesso não inclui essa tela.", "info")
        return redirect(target)
    return _sessions_gate()


def _sessions_gate():
    """Sessões liberadas uma a uma (2.0.0-alfa.51): a tela precisa estar marcada, e o visualizador não grava nada."""
    from flask import jsonify

    from . import acessos

    verdict = acessos.check()
    if verdict is None:
        return None
    if verdict == "readonly":
        message = "Você tem acesso só de visualização nesta tela: nada foi alterado."
        if request.is_json or request.accept_mimetypes.best == "application/json":
            return jsonify(erro=message), 403
        flash(message, "error")
        back = request.referrer
        if back and back.startswith(request.host_url):
            return redirect(back)
        abort(403)
    target = secoes.first_url()
    if target is None or request.method != "GET" or target == request.full_path.rstrip("?"):
        abort(404)
    flash("Essa sessão não está liberada para você.", "info")
    return redirect(target)


def _leave_legacy():
    """Endereço do sistema atual abre a mesma tela na nova versão (com os mesmos filtros), a não ser que o 1.x esteja
    religado. A página inicial antiga (/) vai para a entrada da nova versão."""
    if g.get("v2_shell") or not request.endpoint:
        return None
    target = "v2.home" if request.endpoint == "main.dashboard" else alias(request.endpoint)
    if request.blueprint in GONE and not legacy_on():
        return redirect(url_for("v2.home"))
    if target == request.endpoint or legacy_on():
        return None
    url = url_for(target, **(request.view_args or {}))
    if request.query_string:
        url += "?" + request.query_string.decode("latin-1")
    # formulário enviado de uma página antiga ainda aberta: 307 mantém o método e os dados
    return redirect(url, 302 if request.method in ("GET", "HEAD") else 307)


def _keep_in_shell(response):
    """Redirecionamento de uma tela do sistema atual, aberta na nova versão, continua na nova versão."""
    if not g.get("v2_shell") or response.status_code not in (301, 302, 303, 307, 308):
        return response
    location = response.headers.get("Location", "")
    parts = urlsplit(location)
    if parts.netloc and parts.netloc != request.host:
        return response
    if parts.path.startswith("/v2/") or parts.path == "/v2":
        return response
    from flask import current_app

    adapter = current_app.url_map.bind(request.host)
    try:
        endpoint, args = adapter.match(parts.path, method="GET")
    except RequestRedirect as moved:
        endpoint, args = adapter.match(urlsplit(moved.new_url).path, method="GET")
    except HTTPException:
        return response
    target = alias(endpoint)
    if target == endpoint:
        return response
    new_path = url_for(target, **args)
    response.headers["Location"] = urlunsplit(("", "", new_path, parts.query, parts.fragment))
    return response


CONFIG_ICONS = {"usuarios": "users", "acessos": "shield", "integracao": "plug", "avisos": "bell", "dados": "database",
                "versoes": "tag", "andamento": "sparkles"}


# Última área aberta (sessão do navegador): o menu lateral continua nela nas telas que não são de área nenhuma
# (Configurações, Dados do Pipedrive, Minha conta)
AREA_KEY = "v2_area"


def _choose_area(areas: list[dict]) -> dict | None:
    """Área do menu lateral: a da tela aberta; fora das áreas, a última aberta; sem ela, a primeira."""
    current = next((a for a in areas if a["active"]), None)
    if current is not None:
        if session.get(AREA_KEY) != current["id"]:
            session[AREA_KEY] = current["id"]
        return current
    return next((a for a in areas if a["id"] == session.get(AREA_KEY)), areas[0] if areas else None)


def _readonly() -> bool:
    from . import acessos

    return acessos.readonly_here()


def nav() -> dict:
    """Menu lateral (as telas da área escolhida), a lista de áreas do topo, o cabeçalho de onde a pessoa está e o
    andamento da 2.0."""
    from . import andamento, menu

    from . import avisos

    side = menu.sidebar()
    here = side["here"]
    config = [dict(t, icon=CONFIG_ICONS.get(t["key"], "settings"), active=t["key"] == here)
              for t in secoes.tabs("configuracoes") if t["key"] not in secoes.CONFIG_ELSEWHERE]
    config_open = any(t["active"] for t in config)
    if side["section"]:
        group = side["page"]["group_label"]
        header = {"icon": side["section"]["icon"],
                  "section": side["section"]["label"] + (f" · {group}" if group else ""),
                  "page": side["page"]["label"], "status": side["section"]["status_label"]
                  if side["section"]["status"] else ""}
    elif config_open:
        page = next(t for t in config if t["active"])
        header = {"icon": page["icon"], "section": "Configurações", "page": page["label"], "status": ""}
    else:
        header = None
    can_progress = secoes.can("andamento")
    # Dados do Pipedrive (legado): fora das áreas da 2.0, compacto no rodapé do menu
    legacy = next((sec for sec in side["sections"] if sec["id"] == menu.LEGACY_SECTION), None)
    sections = [sec for sec in side["sections"] if sec is not legacy]
    area = _choose_area(sections)
    for sec in sections:
        sec["url"], sec["chosen"] = sec["items"][0]["url"], sec is area  # trocar de área abre a primeira tela dela
    return {"sections": sections, "area": area, "pipedrive": legacy, "config": config, "config_open": config_open, "header": header,
            "progress": andamento.progress() if can_progress else None,
            "bell": avisos.bell(), "readonly": _readonly(),
            "can_versions": secoes.can("versoes"), "legacy_on": legacy_on()}

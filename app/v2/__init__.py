"""Nova versão do sistema (v2, revamp), em /v2.

Convive com o sistema atual sem mexer nele:
- V0 (2.0.0-alfa.3): todo usuário logado entra, e o perfil de acesso de cada pessoa (secoes.py, tabela
  v2_user_access) decide quais seções ela vê; o login já cai aqui;
- as telas do sistema atual (Fila, Bases, Ligações, Metas, Pipeline, Envios, Usuários, Integração, Alertas)
  aparecem dentro da moldura da nova versão com o mesmo código e os mesmos dados (shell.py);
- as telas nativas e espelham, ao vivo e só para leitura, os dados do sistema atual (metas, ligações,
  funil do Pipedrive e bases): ver espelho.py;
- o que é dela (metas do time, cenários do simulador) fica em tabelas "v2_" (ver models.py e migrations.py).

Organização (reunião de 18/12/2026): menu vertical com 5 blocos e, dentro de cada bloco, um painel
inicial e abas no topo.
"""

import os
from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required

from .. import version
from . import espelho, metas, secoes
from . import models  # noqa: F401 (registra as tabelas v2_ no banco)

bp = Blueprint("v2", __name__, url_prefix="/v2")

HERE = os.path.dirname(os.path.abspath(__file__))
PROTOTYPES = os.path.join(HERE, "prototipos")

BLOCKS = [
    {"key": "comercial", "label": "Comercial", "icon": "briefcase",
     "summary": "Prospecção ativa, BestPipe, COF, gestão de base e comissões.",
     "tabs": [("painel", "Painel"), ("bestpipe", "BestPipe"), ("prospeccao", "Prospecção ativa"),
              ("cof", "COF"), ("base", "Gestão de base"), ("comissoes", "Comissões")]},
    {"key": "gestao", "label": "Gestão à Vista", "icon": "gauge",
     "summary": "Gestão de rendimento: simulador de funil, capacidade do time e metas.",
     "tabs": [("painel", "Painel"), ("simulador", "Simulador de funil"), ("metas", "Metas do time")]},
    {"key": "marketing", "label": "Marketing", "icon": "megaphone",
     "summary": "Guia de copy e contratos e a origem dos leads.",
     "tabs": [("painel", "Painel"), ("copy", "Guia de copy e contratos")]},
    {"key": "onboarding", "label": "Onboarding", "icon": "rocket",
     "summary": "Implantação do franqueado depois do contrato assinado.",
     "tabs": [("painel", "Painel")]},
    {"key": "ongoing", "label": "Ongoing", "icon": "repeat",
     "summary": "Acompanhamento contínuo do franqueado pelo consultor estratégico.",
     "tabs": [("painel", "Painel")]},
]
# Ordem do menu (reunião): Marketing, Comercial, Onboarding, Ongoing, Gestão à Vista
MENU_ORDER = ["marketing", "comercial", "onboarding", "ongoing", "gestao"]
BLOCK = {b["key"]: b for b in BLOCKS}

# status: "no-ar" (tela nativa com dados reais), "espelho" (nativa, só leitura do Pipedrive),
# "em-breve" (aguardando material)
SYSTEMS = [
    {"name": "Prospecção ativa (Base Prospect)", "block": "comercial", "tab": "prospeccao", "status": "no-ar",
     "note": "Metas, conformidade, funil e ligações lidos ao vivo do sistema atual, que continua igual para o time."},
    {"name": "Gestão de base", "block": "comercial", "tab": "base", "status": "no-ar",
     "note": "Bases de contatos com o % trabalhado por canal e o tempo para abordar a base inteira."},
    {"name": "BestPipe (CRM)", "block": "comercial", "tab": "bestpipe", "status": "espelho",
     "note": "Quadro dos negócios do Pipedrive por etapa. O protótipo do CRM próprio segue como referência."},
    {"name": "Gestão de rendimento (simulador de funil)", "block": "gestao", "tab": "simulador", "status": "no-ar",
     "note": "Simulador com as taxas reais do time e metas mensais por time e colaborador, salvas no sistema."},
    {"name": "Gestão de comissões (provisionamento)", "block": "comercial", "tab": "comissoes", "status": "em-breve",
     "note": "Aguardando os arquivos do sistema para trazer."},
    {"name": "Guia de copy e contratos", "block": "marketing", "tab": "copy", "status": "em-breve",
     "note": "Aguardando os arquivos do sistema para trazer."},
]
STATUS_LABEL = {"no-ar": "No ar", "espelho": "Espelho do Pipedrive", "em-breve": "Aguardando material"}


@bp.before_request
@login_required
def logged_in():
    """Qualquer pessoa logada; o que cada uma vê é decidido pelo perfil de acesso (shell.py e secoes.py)."""


@bp.context_processor
def v2_context():
    return {"month_label": espelho.month_label, "goal_num": metas.format_number}


@bp.route("/")
def home():
    """Entrada da nova versão (o login cai aqui): a primeira seção que a pessoa pode abrir, começando pelo
    comercial."""
    target = secoes.first_url()
    if target is None:
        return render_template("v2/sem_acesso.html")
    return redirect(target)


@bp.route("/andamento")
def overview():
    """Andamento da construção da 2.0 (o que já está no ar e o que falta), para os administradores."""
    return render_template("v2/home.html", systems=SYSTEMS, status_label=STATUS_LABEL, blocks=BLOCKS,
                           block_by_key=BLOCK)


@bp.route("/conta", methods=["GET", "POST"])
def account():
    """Minha conta (nome e senha), a mesma tela do sistema atual dentro da nova versão."""
    from ..auth import account as legacy_account

    return legacy_account()


# ------------------------------------------------------------------ perfis de acesso (Configurações)

@bp.route("/configuracoes/acessos")
def access():
    from ..models import User

    people = User.query.order_by(User.active.desc(), User.name, User.username).all()
    rows = []
    for person in people:
        profile, sections = secoes.profile_of(person)
        rows.append({"user": person, "profile": profile, "sections": set(sections),
                     "fixed": bool(person.is_admin or person.is_master),
                     "saved": secoes.saved_access(person) is not None,
                     "default": secoes.default_profile(person)})
    choosable = [key for key in secoes.ALL if key not in secoes.CONFIG]
    groups = secoes.section_groups(choosable)
    return render_template("v2/acessos.html", rows=rows, profiles=secoes.PROFILES, groups=groups,
                           labels=secoes.LABELS)


@bp.route("/configuracoes/acessos/<int:user_id>", methods=["POST"])
def access_save(user_id):
    from ..models import User, db

    if not (current_user.is_admin or current_user.is_master):
        abort(403)
    person = db.session.get(User, user_id) or abort(404)
    if person.is_admin or person.is_master:
        flash("Administradores e admin master veem tudo; o perfil deles muda em Usuários.", "info")
        return redirect(url_for("v2.access"))
    profile = request.form.get("perfil", "")
    if profile == "padrao":
        changed = secoes.reset_access(person)
        flash(f"{person.display_name} voltou ao perfil padrão." if changed else "Nada mudou.", "success")
        return redirect(url_for("v2.access") + f"#u{person.id}")
    if profile not in secoes.PROFILES or profile == "admin":
        abort(400)
    chosen = request.form.getlist("secao") if profile == "personalizado" else []
    secoes.save_access(person, profile, chosen, current_user.id)
    flash(f"Acesso de {person.display_name} salvo: {secoes.PROFILES[profile][0]}.", "success")
    return redirect(url_for("v2.access") + f"#u{person.id}")


# ------------------------------------------------------------------ telas de cada aba

def _comercial_painel() -> dict:
    panel = espelho.panel()
    return {"panel": panel, "funnel": espelho.month_funnel(panel), "pipelines": espelho.pipelines_overview(),
            "bases": espelho.bases_overview(), "mirror": espelho.mirror_status()}


def _comercial_prospeccao() -> dict:
    from ..goals import month_end, today_br

    month = espelho.month_arg(request.args.get("mes"))
    panel = espelho.panel(month)
    today = today_br()
    this_month = date(today.year, today.month, 1)
    return {"panel": panel, "month": month, "prev_month": espelho.shift_month(month, -1),
            "next_month": espelho.shift_month(month, 1) if month < this_month else None,
            "funnel": espelho.month_funnel(panel),
            "calls": espelho.calls(month, min(month_end(month), today)) if month <= this_month else None,
            "mirror": espelho.mirror_status()}


def _comercial_base() -> dict:
    return {"data": espelho.bases()}


def _board_context(pipeline_id: int | None) -> dict:
    return {"board": espelho.board(pipeline_id), "options": espelho.pipelines()}


def _comercial_bestpipe() -> dict:
    chosen = request.args.get("funil", type=int) or espelho.default_pipeline_id()
    return _board_context(chosen)


def _gestao_painel() -> dict:
    panel = espelho.panel()
    real = espelho.real_rates(panel)
    return {"panel": panel, "real": real, "estimate": espelho.contracts_estimate(real["values"]),
            "scenario": metas.load_scenario(current_user.id)}


def _gestao_simulador() -> dict:
    return {"real": espelho.real_rates(), "scenario": metas.load_scenario(current_user.id),
            "defaults": metas.SCENARIO_FIELDS}


def _gestao_metas() -> dict:
    from ..goals import today_br

    today = today_br()
    default = today.year + 1 if today.month >= 11 else today.year  # em novembro já se planeja o ano seguinte
    year = request.args.get("ano", type=int) or default
    if not 2000 <= year <= 2100:
        abort(404)
    panel = espelho.panel() if year == today.year else None
    return {"year": year, "teams": metas.load(year), "months": metas.MONTHS, "hints": metas.INDICATOR_HINT,
            "panel": panel}


def _pipeline_painel(*words: str):
    def build() -> dict:
        pipeline = espelho.find_pipeline(*words)
        return _board_context(pipeline.id) if pipeline else {}
    return build


VIEWS = {
    ("comercial", "painel"): _comercial_painel,
    ("comercial", "prospeccao"): _comercial_prospeccao,
    ("comercial", "base"): _comercial_base,
    ("comercial", "bestpipe"): _comercial_bestpipe,
    ("gestao", "painel"): _gestao_painel,
    ("gestao", "simulador"): _gestao_simulador,
    ("gestao", "metas"): _gestao_metas,
    ("onboarding", "painel"): _pipeline_painel("onboard", "implanta"),
    ("ongoing", "painel"): _pipeline_painel("ongoing", "acompanhamento"),
}


@bp.route("/<block>/")
@bp.route("/<block>/<tab>")
def block_tab(block, tab="painel"):
    if block == "configuracoes":
        target = next((t["url"] for t in secoes.tabs("configuracoes")), None)
        return redirect(target) if target else abort(404)
    info = BLOCK.get(block)
    if info is None or tab not in dict(info["tabs"]):
        abort(404)
    context = {"block": info, "tab": tab, "tab_label": dict(info["tabs"])[tab], "systems": SYSTEMS,
               "status_label": STATUS_LABEL}
    builder = VIEWS.get((block, tab))
    if builder:
        context.update(builder())
    template = f"v2/{block}_{tab}.html"
    if block in ("onboarding", "ongoing") and context.get("board"):
        template = "v2/funil_painel.html"
    elif not _has_template(block, tab):
        template = "v2/placeholder.html"
    return render_template(template, **context)


def _has_template(block: str, tab: str) -> bool:
    return os.path.exists(os.path.join(os.path.dirname(HERE), "templates", "v2", f"{block}_{tab}.html"))


# ------------------------------------------------------------------ simulador e metas (gravam em v2_)

@bp.route("/gestao/simulador/cenario", methods=["POST"])
def save_scenario():
    """Cenário do simulador de cada pessoa, salvo sozinho enquanto ela mexe."""
    if len(request.get_data() or b"") > 4_000:
        return jsonify(ok=False, error="grande demais"), 413
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    return jsonify(ok=True, scenario=metas.save_scenario(current_user.id, data))


def _back_to_goals(year: int, team: str = ""):
    anchor = f"#time-{team}" if team in metas.TEAMS else ""
    return redirect(url_for("v2.block_tab", block="gestao", tab="metas", ano=year) + anchor)


def _year_arg() -> int:
    year = request.form.get("ano", type=int)
    if not year or not 2000 <= year <= 2100:
        abort(400)
    return year


@bp.route("/gestao/metas/salvar", methods=["POST"])
def save_goals():
    year = _year_arg()
    team = request.form.get("equipe", "")
    if team not in metas.TEAMS:
        abort(400)
    values: dict[str, list] = {}
    wrong = 0
    for key, raw in request.form.items():
        if not key.startswith("m:"):
            continue
        parts = key.split(":")
        if len(parts) != 3 or not metas.DOC_ID.match(parts[1]) or not parts[2].isdigit() or int(parts[2]) > 11:
            abort(400)
        try:
            value = metas.parse_number(raw)
        except ValueError:
            wrong += 1
            value = None
        values.setdefault(parts[1], [None] * 12)[int(parts[2])] = value
    if wrong:
        flash(f"{wrong} valor(es) não são números válidos e nada foi salvo. Use, por exemplo, 12 ou 12,5.", "error")
        return _back_to_goals(year, team)
    changed = metas.save(year, team, request.form.get("indicador", ""), values, current_user.id)
    label = metas.TEAMS[team]
    flash(f"Metas do {label[0].lower() + label[1:]} em {year} salvas." if changed else "Nada mudou nas metas.",
          "success")
    return _back_to_goals(year, team)


@bp.route("/gestao/metas/colaborador", methods=["POST"])
def add_goal_person():
    year = _year_arg()
    team = request.form.get("equipe", "")
    try:
        metas.add_person(year, team, request.form.get("nome", ""), current_user.id)
    except OverflowError:
        flash(f"Limite de {metas.MAX_PEOPLE} colaboradores por time no ano.", "error")
    except ValueError:
        flash("Informe o nome do colaborador.", "error")
    else:
        flash("Colaborador adicionado. Preencha as metas e salve.", "success")
    return _back_to_goals(year, team)


@bp.route("/gestao/metas/remover", methods=["POST"])
def remove_goal_person():
    year = _year_arg()
    name = metas.remove_person(request.form.get("id", ""))
    if name is None:
        abort(404)
    flash(f"{name} removido das metas de {year}.", "success")
    return _back_to_goals(year, request.form.get("equipe", ""))


# ------------------------------------------------------------------ versões e protótipo de referência

@bp.route("/versoes")
def versions():
    from . import shell

    return render_template("v2/versoes.html", entries=version.changelog(), migrations=_applied_migrations(),
                           legacy_on=shell.legacy_on())


def _applied_migrations() -> list:
    from .models import V2SchemaMigration

    return V2SchemaMigration.query.order_by(V2SchemaMigration.version.desc()).all()


@bp.route("/prototipos/bestpipe/")
@bp.route("/prototipos/bestpipe/<path:path>")
def bestpipe_files(path="index.html"):
    """Protótipo do BestPipe (referência de design do CRM próprio), atrás do login de administrador."""
    response = send_from_directory(os.path.join(PROTOTYPES, "bestpipe"), path, max_age=0)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@bp.route("/sair")
def back_to_legacy():
    from flask import g

    from . import shell

    if not shell.legacy_on():
        flash("O sistema atual está desligado: os endereços dele abrem a nova versão.", "info")
        return redirect(url_for("v2.home"))
    g.v2_shell = False  # sai da moldura: o link e o redirecionamento vão para o sistema atual
    return redirect(url_for("main.dashboard"))


@bp.route("/configuracoes/sistema-atual", methods=["POST"])
def legacy_switch():
    """Liga ou desliga o sistema atual (1.x) nos endereços de sempre. Desligado, eles abrem a nova versão."""
    from . import shell

    if not (current_user.is_admin or current_user.is_master):
        abort(403)
    on = request.form.get("ligado") == "1"
    shell.set_legacy(on)
    flash("Sistema atual religado nos endereços de sempre." if on
          else "Sistema atual desligado: os endereços dele abrem a nova versão.", "success")
    return redirect(url_for("v2.versions"))

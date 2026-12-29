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

from flask import (Blueprint, abort, flash, jsonify, make_response, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import current_user, login_required
from markupsafe import Markup

from .. import version
from . import andamento, espelho, fotos, menu, metas, secoes
from . import models  # noqa: F401 (registra as tabelas v2_ no banco)

bp = Blueprint("v2", __name__, url_prefix="/v2")

HERE = os.path.dirname(os.path.abspath(__file__))
PROTOTYPES = os.path.join(HERE, "prototipos")

BLOCKS = [
    {"key": "comercial", "label": "Comercial", "icon": "briefcase",
     "summary": "Prospecção ativa com as bases do sistema e a conferência com os dados do Pipedrive.",
     "tabs": [("painel", "Painel do mês"), ("bestpipe", "Quadro de negócios"), ("prospeccao", "Resumo do mês"),
              ("cof", "COF"), ("base", "Gestão de base"), ("comissoes", "Comissões")]},
    {"key": "gestao", "label": "Liderança", "icon": "gauge",
     "summary": "Gestão de rendimento: simulador de produtividade, capacidade do time e metas.",
     "tabs": [("painel", "Painel"), ("simulador", "Simulador de produtividade"), ("metas", "Metas do time")]},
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
# Ordem do menu (reunião): Marketing, Comercial, Onboarding, Ongoing, Liderança (antes Gestão à Vista, até a 2.0.0-alfa.72)
MENU_ORDER = ["marketing", "comercial", "onboarding", "ongoing", "gestao"]
BLOCK = {b["key"]: b for b in BLOCKS}

# status: "no-ar" (tela nativa com dados reais), "andamento" (sistema próprio sendo integrado),
# "em-breve" (aguardando material)
SYSTEMS = [
    {"name": "Prospecção ativa (Base Prospect)", "block": "comercial", "tab": "prospeccao", "status": "no-ar",
     "note": "Fila, bases, ligações, metas, funil e envios do sistema atual, com os mesmos dados, dentro do BestPipe."},
    {"name": "Gestão de base", "block": "comercial", "tab": "base", "status": "no-ar",
     "note": "Bases de contatos com o % trabalhado por canal e o tempo para abordar a base inteira."},
    {"name": "CRM próprio (BestPipe)", "block": "crm", "tab": "", "endpoint": "v2.crm_painel", "where": "CRM",
     "status": "andamento",
     "note": "Leads (das bases do sistema ou criados à mão), funil de prospecção, funil de vendas e reuniões com "
             "no-show no ar; cadências, atividades e metas do CRM em construção."},
    {"name": "Dados do Pipedrive", "block": "comercial", "tab": "bestpipe", "where": "Dados do Pipedrive",
     "status": "no-ar",
     "note": "Painel do mês, quadro de negócios, funil, metas e resumo do mês com os dados que ainda chegam do "
             "Pipedrive, para conferência."},
    {"name": "Gestão de rendimento (simulador de produtividade)", "block": "gestao", "tab": "simulador", "status": "no-ar",
     "note": "Simulador com as taxas reais do time e metas mensais por time e colaborador, salvas no sistema."},
    {"name": "COF", "block": "comercial", "tab": "cof", "status": "andamento",
     "note": "Sistema próprio, com seção no menu; integração em andamento."},
    {"name": "Gestão de comissões (provisionamento)", "block": "comercial", "tab": "comissoes", "status": "andamento",
     "note": "Sistema próprio, com seção no menu; integração em andamento."},
    {"name": "Guia de copy e contratos", "block": "marketing", "tab": "copy", "status": "em-breve",
     "note": "Aguardando os arquivos do sistema para trazer."},
]
STATUS_LABEL = {"no-ar": "No ar", "andamento": "Em andamento", "em-breve": "Aguardando material"}


@bp.before_request
@login_required
def logged_in():
    """Qualquer pessoa logada; o que cada uma vê é decidido pelo perfil de acesso (shell.py e secoes.py)."""


def _op_tabs() -> list[tuple]:
    """Abas de Metas e KPI’s da operação inteira (2.0.0-alfa.33): os resultados de SDRs e closers juntos, para
    quem vê o time, e o simulador de produtividade, para quem tem a Gestão à Vista."""
    from . import crm

    tabs = []
    if crm.is_team() and secoes.can("crm_metas") and secoes.can("gestao"):
        tabs.append(("resultados", "Resultados", "bar-chart", url_for("v2.crm_metas", funcao="operacao")))
    if secoes.can("gestao"):
        tabs.append(("simulador", "Simulador de produtividade", "calculator",
                     url_for("v2.block_tab", block="gestao", tab="simulador")))
    return tabs


def _msg_tabs() -> list[tuple]:
    """Abas de Mensagens (2.0.0-alfa.41): os modelos de WhatsApp do time e as mensagens padrão do envio de COF."""
    tabs = []
    if secoes.can("mensagens"):
        tabs.append(("whatsapp", "WhatsApp", "message-circle", url_for("v2.crm_mensagens")))
    if secoes.can("cof"):
        tabs.append(("cof", "COF", "clipboard-check", url_for("v2.cof_mensagens_padrao")))
    return tabs


@bp.context_processor
def v2_context():
    return {"month_label": espelho.month_label, "goal_num": metas.format_number, "op_tabs": _op_tabs,
            "msg_tabs": _msg_tabs}


@bp.app_context_processor
def _calls_context():
    """Ligações (telefonia.py): se a pessoa pode ligar por aqui e os textos de uma ligação."""
    from flask import g

    from .. import ver_como
    from . import telefonia

    def dial_on() -> bool:
        if "_v2_dial_on" not in g:
            # o admin master vendo como outra pessoa liga pelo ramal dele (2.0.0-alfa.163)
            who = g.ver_como_real if ver_como.can_act() else current_user
            g._v2_dial_on = current_user.is_authenticated and telefonia.is_on(who.id)
        return g._v2_dial_on

    def calls_sync() -> Markup:
        """Marca a tela que, aberta, busca em segundo plano as ligações discadas direto no Webphone."""
        return Markup('<i hidden data-calls-sync="{}"></i>').format(url_for("v2.crm_ligar_sync")) if dial_on() else ""

    def cof_step(activity, lead):
        """Atividade Enviar COF (2.0.0-alfa.99): o botão gera a COF ou, já gerada, abre os links para enviar."""
        from . import cof_envio, cof_publico, cof_telas

        if activity.kind != "cof" or not secoes.can("cof") or not cof_publico.ligado():
            return None
        cofs = cof_telas.do_lead(lead)
        if cofs:
            return {"label": "Enviar COF", "url": url_for("v2.cof_gerada", envio_id=cofs[0].id)}
        if not cof_envio.no_pipeline(lead):
            return None
        return {"label": "Gerar COF", "url": url_for("v2.cof_nova", lead=lead.id, modal=1)}

    return {"cof_step": cof_step, "dial_on": dial_on, "calls_sync": calls_sync, "call_label": telefonia.result_label,
            "call_clock": telefonia.clock, "call_record": telefonia.record_state, "dialed": telefonia.dialed}


@bp.app_context_processor
def photo_context():
    # foto de perfil em qualquer tela (Minha conta é a mesma no sistema atual e na nova versão)
    from . import onboarding

    return {"photo_url": fotos.url, "avatar": fotos.avatar, "person_option": fotos.person_option,
            "project_name": onboarding.project_name}


@bp.app_context_processor
def meeting_context():
    from . import confirmacao

    return {"meeting_of": confirmacao.of_activity, "confirm_status": confirmacao.status}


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
    """Andamento da construção da 2.0: porcentagem pronta, backlog, sistemas e o log das versões da 2.x."""
    items = andamento.load()
    log = [e for e in version.changelog() if e.get("line") == "v2"]
    # Dados do Pipedrive (legado) moram aqui desde a 2.0.0-alfa.28, fora do menu lateral
    pipedrive = next((s for s in menu.sidebar()["sections"] if s["id"] == menu.LEGACY_SECTION), None)
    return render_template("v2/home.html", pipedrive=pipedrive, systems=SYSTEMS, status_label=STATUS_LABEL, blocks=BLOCKS,
                           block_by_key=BLOCK, items=items, phases=andamento.by_phase(items),
                           progress=andamento.progress(items), statuses=andamento.STATUSES,
                           phase_names=andamento.PHASES, goal=andamento.GOAL, log=log,
                           can_edit=current_user.is_admin or current_user.is_master)


def _only_admins():
    if not (current_user.is_admin or current_user.is_master):
        abort(403)


@bp.route("/andamento/backlog", methods=["POST"])
def backlog_save():
    _only_admins()
    changed = andamento.update_statuses(request.form, current_user.id)
    flash(f"Backlog salvo: {changed} item(ns) mudaram." if changed else "Nada mudou no backlog.", "success")
    return redirect(url_for("v2.overview") + "#backlog")


@bp.route("/andamento/backlog/novo", methods=["POST"])
def backlog_add():
    _only_admins()
    try:
        andamento.add(request.form.get("titulo", ""), request.form.get("fase", ""), request.form.get("situacao", ""),
                      current_user.id)
    except OverflowError:
        flash(f"Limite de {andamento.MAX_ITEMS} itens no backlog.", "error")
    except ValueError:
        flash("Escreva o que entra no backlog.", "error")
    else:
        flash("Item adicionado ao backlog.", "success")
    return redirect(url_for("v2.overview") + "#backlog")


@bp.route("/andamento/backlog/remover", methods=["POST"])
def backlog_remove():
    _only_admins()
    title = andamento.remove(request.form.get("id", ""), current_user.id)
    if title is None:
        abort(404)
    flash(f"Removido do backlog: {title}", "success")
    return redirect(url_for("v2.overview") + "#backlog")


# ------------------------------------------------------------------ Minha conta

@bp.route("/conta", methods=["GET", "POST"])
def account():
    """Minha conta (nome e senha), a mesma tela do sistema atual dentro da nova versão."""
    from ..auth import account as legacy_account

    return legacy_account()


@bp.route("/conta/foto", methods=["POST"])
def account_photo():
    """Minha conta: sobe a foto (já recortada em círculo no navegador) ou tira a foto."""
    if request.form.get("action") == "remover":
        if fotos.remove(current_user.id):
            flash("Foto removida.", "success")
    else:
        try:
            fotos.save(current_user.id, request.form.get("foto", ""))
        except fotos.Refused as refused:
            flash(str(refused), "error")
        else:
            flash("Foto atualizada.", "success")
    return redirect(url_for("v2.account"))


@bp.route("/fotos/<int:user_id>")
def user_photo(user_id):
    """Foto de perfil de uma pessoa (qualquer pessoa logada vê: aparece no topo, em listas e nas fichas)."""
    photo = fotos.load(user_id)
    if photo is None:
        abort(404)
    response = make_response(photo.content)
    response.headers["Content-Type"] = photo.mime
    response.headers["X-Content-Type-Options"] = "nosniff"
    # o endereço leva a data da troca (?v=): o navegador guarda; sem ela, confere a cada vez
    response.headers["Cache-Control"] = ("private, max-age=31536000, immutable" if request.args.get("v")
                                         else "private, no-cache")
    return response


# ------------------------------------------------------------------ usuários: cargo, crachás e telas (Configurações)
# A lista é a tela de Usuários do sistema atual, desenhada por v2/usuarios.html dentro da nova versão (users.py); as
# ações de login (e-mail, senha, ativar, excluir) continuam nas rotas dela. Aqui ficam o modal de cada pessoa e o
# salvar do cargo, dos crachás e das telas. Perfis de acesso moravam numa tela à parte até a 2.0.0-alfa.17.

def _team_admin_only():
    if not (current_user.is_admin or current_user.is_master):
        abort(403)


@bp.route("/configuracoes/acessos")
def access():
    return redirect(url_for("v2_users.index"))


@bp.route("/configuracoes/usuarios/<int:user_id>/editar")
def user_edit(user_id):
    from ..models import MIN_PASSWORD_LENGTH, User, db, master_emails
    from ..users import _users_with_history

    _team_admin_only()
    person = db.session.get(User, user_id) or abort(404)
    from . import acessos

    return render_template("v2/usuario_editar.html", person=person, profiles=secoes.PROFILES,
                           functions=secoes.FUNCTIONS, person_functions=secoes.functions_of(person),
                           levels=secoes.page_levels(person), catalog=acessos.catalog(),
                           defaults=acessos.defaults_for(set(secoes.profile_of(person)[1])),
                           is_me=person.id == current_user.id,
                           env_master=bool(person.email) and person.email.lower() in master_emails(),
                           with_history=person.id in _users_with_history(), min_password=MIN_PASSWORD_LENGTH,
                           phone=_phone_of(person.id), has_photo=fotos.url(person) is not None)


@bp.route("/configuracoes/usuarios/<int:user_id>/ver-como", methods=["POST"])
def ver_como_entrar(user_id):
    """O admin passa a ver o sistema como a pessoa; o admin master também age, no nome dele (app/ver_como.py)."""
    from .. import ver_como
    from ..models import User, db

    _team_admin_only()
    person = db.session.get(User, user_id) or abort(404)
    if not ver_como.allowed(current_user, person):
        flash("Não dá para ver como essa pessoa: ela está desativada, é admin master ou é você.", "error")
        return redirect(url_for("v2_users.index"))
    ver_como.start(person)
    return redirect(url_for("v2.home"))


@bp.route("/ver-como/sair", methods=["POST"])
def ver_como_sair():
    from .. import ver_como

    seen = ver_como.stop()
    return redirect(url_for("v2_users.index") + (f"#u{seen}" if seen else ""))


def _phone_of(user_id: int) -> str:
    """Telefone da pessoa, formatado (2.0.0-alfa.72; vazio se não tiver)."""
    from ..models import db
    from ..normalize import format_phone
    from .models import V2UserProfile

    row = db.session.get(V2UserProfile, user_id)
    return format_phone(row.phone) if row and row.phone else ""


@bp.route("/configuracoes/usuarios/<int:user_id>/dados", methods=["POST"])
def user_data(user_id):
    """Nome, e-mail de login e telefone da pessoa (2.0.0-alfa.72), pelos três pontinhos de Usuários."""
    from ..models import User, db, find_user_by_email
    from ..normalize import normalize_email
    from .crm import typed_phone
    from .models import V2UserProfile

    _team_admin_only()
    person = db.session.get(User, user_id) or abort(404)
    back = redirect(url_for("v2_users.index") + f"#u{person.id}")
    name = " ".join((request.form.get("nome") or "").split())[:120]
    typed_email = (request.form.get("email") or "").strip()
    email = normalize_email(typed_email) if typed_email else None
    typed = (request.form.get("telefone") or "").strip()
    phone = typed_phone(typed) if typed else None
    if not name:
        flash("Informe o nome da pessoa.", "error")
        return back
    if typed_email and not email:
        flash("Informe um e-mail válido.", "error")
        return back
    if email and find_user_by_email(email, exclude_id=person.id):
        flash(f"Já existe um usuário com o e-mail '{email}'.", "error")
        return back
    if typed and not phone:
        flash("Telefone inválido: DDD + número (10 ou 11 dígitos).", "error")
        return back
    person.name = name
    if email:
        person.email = email
    row = db.session.get(V2UserProfile, person.id)
    if row is None:
        row = V2UserProfile(user_id=person.id)
        db.session.add(row)
    row.phone, row.updated_by = phone, current_user.id
    db.session.commit()
    flash(f"Dados de {person.display_name} salvos.", "success")
    return back


@bp.route("/configuracoes/usuarios/<int:user_id>/foto", methods=["POST"])
def user_photo_set(user_id):
    """Foto da pessoa (2.0.0-alfa.72): o admin sobe (recortada em círculo no navegador) ou tira."""
    from ..models import User, db

    _team_admin_only()
    person = db.session.get(User, user_id) or abort(404)
    if request.form.get("action") == "remover":
        if fotos.remove(person.id):
            flash(f"Foto de {person.display_name} removida.", "success")
    else:
        try:
            fotos.save(person.id, request.form.get("foto", ""))
        except fotos.Refused as refused:
            flash(str(refused), "error")
        else:
            flash(f"Foto de {person.display_name} atualizada.", "success")
    return redirect(url_for("v2_users.index") + f"#u{person.id}")


@bp.route("/configuracoes/usuarios/<int:user_id>/acesso", methods=["POST"])
def user_access(user_id):
    """Funções, sessões liberadas (as padrão das funções ou marcadas uma a uma, como editor ou visualizador) e
    crachás de permissão. Administrador: qualquer admin dá ou tira. Admin master: só outro admin master dá ou tira, e
    quem é master também é administrador. Ninguém mexe nos próprios crachás (para não se trancar fora)."""
    from ..models import User, db, master_emails
    from . import acessos

    _team_admin_only()
    person = db.session.get(User, user_id) or abort(404)
    cargo = request.form.get("cargo", "")  # o formulário de antes (uma função só)
    asked = request.form.getlist("funcao") or ([cargo] if cargo else ["usuario"])  # nenhuma marcada: usuário
    if any(f not in secoes.FUNCTIONS for f in asked):
        abort(400)
    functions = [f for f in secoes.FUNCTIONS if f in asked]
    custom = request.form.get("personalizar") == "1" and request.form.get("padrao") != "1"
    pages = None
    notes = []
    if custom:
        marked = set(request.form.getlist("pagina"))
        pages = {key: ("ver" if request.form.get(f"nivel_{key}") == "ver" else "editar")
                 for key, it in acessos.items().items() if key in marked and not it["locked"]}
        if not pages and not (person.is_admin or person.is_master):
            notes.append("nenhuma sessão marcada; ficam as sessões padrão das funções")
        custom = bool(pages)
    secoes.save_access(person, functions[0], [], current_user.id, functions=functions, pages=pages or None)
    if person.id != current_user.id:
        want_master = request.form.get("master") == "1" if current_user.is_master else person.is_master
        want_admin = request.form.get("admin") == "1" or want_master
        if current_user.is_master and want_master != person.is_master:
            if not want_master and person.email and person.email.lower() in master_emails():
                notes.append("é admin master pela variável SUPERADMIN_EMAILS da Vercel (tire o e-mail de lá)")
            elif want_master and not person.active:
                notes.append("conta desativada não vira admin master")
            else:
                person.is_superadmin = want_master
        if person.is_master:
            want_admin = True
        active_admins = User.query.filter_by(is_admin=True, active=True).count()
        if not want_admin and person.is_admin and person.active and active_admins <= 1:
            notes.append("o sistema precisa de pelo menos um administrador ativo")
        else:
            person.is_admin = want_admin
        db.session.commit()
    badges = ", ".join(secoes.badges(person))
    flash(f"{person.display_name}: {person.v2_level}{' · ' + badges if badges else ''}"
          f"{' (sessões marcadas uma a uma)' if custom else ''}." + (f" Atenção: {'; '.join(notes)}." if notes else ""),
          "error" if notes else "success")
    return redirect(url_for("v2_users.index") + f"#u{person.id}")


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
    """Quadro de negócios do Pipedrive (conferência; o CRM próprio fica em /v2/crm, ver crm_views.py)."""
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
    from . import crm, resultados

    # 2.0.0-alfa.35: Metas e KPI’s espelha estas metas; o indicador sai da lista do que o BestPipe mede e o nome do
    # colaborador sugere as pessoas do time (é pelo nome que a meta chega a cada um)
    return {"year": year, "teams": metas.load(year), "months": metas.MONTHS, "hints": metas.INDICATOR_HINT,
            "panel": panel, "kpis": {role: [x["l"] for x in items] for role, items in resultados.IND.items()},
            "known": lambda role, label: resultados.ind_from_label(role, label) is not None,
            "same": lambda saved, label: bool(saved) and resultados.norm(saved) == resultados.norm(label),
            "team_names": {"sdr": [u.display_name for u in crm.sdr_choices()],
                           "closer": [u.display_name for u in crm.closer_choices()]},
            # o que cada função vê em Metas e KPI’s (antes na aba de lá, aqui desde a 2.0.0-alfa.35)
            "vis": resultados.config()["vis"], "ind": resultados.IND}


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
    if block == "comercial" and tab == "cof":
        return redirect(url_for("v2.cof_envios"))  # telas próprias desde a 2.0.0-alfa.24
    if block == "comercial" and tab == "comissoes":
        return redirect(url_for("v2.com_inicio"))  # telas próprias desde a fase 2 de comissões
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


@bp.route("/gestao/metas/visibilidade", methods=["POST"])
def save_goal_vis():
    """O que o SDR e o closer veem nos próprios Metas e KPI’s (2.0.0-alfa.35; antes na aba de lá)."""
    from . import crm, resultados

    if not crm.is_team():
        abort(403)
    resultados.save_from_form(request.form, current_user.id)
    flash("Salvo o que cada função vê.", "success")
    return redirect(url_for("v2.block_tab", block="gestao", tab="metas", ano=request.form.get("ano", type=int))
                    + "#o-que-cada-um-ve")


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
    if path.startswith("intro/"):  # a vinheta mora nos arquivos públicos (toca depois do login, para todos)
        return redirect(url_for("static", filename=path))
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


from . import crm_views  # noqa: E402,F401 (rotas do CRM próprio, no mesmo blueprint)
from . import onboarding_views  # noqa: E402,F401 (implantação do franqueado: painel, cronograma e modelos)
from . import lead_bases_views  # noqa: E402,F401 (Bases de leads da 2.0, no mesmo blueprint)
from . import avisos  # noqa: E402,F401 (notificações de cada pessoa, no sino)
from . import atividades_views  # noqa: E402,F401 (atividades, cadências, mensagens e metas do CRM)
from . import telefonia_views  # noqa: E402,F401 (ligações pela API4COM)
from . import cof_views  # noqa: E402,F401 (envio de COF: dados trazidos do envio-cof, 2.0.0-alfa.19)
from . import cof_contratos_views  # noqa: E402,F401 (contratos, 2.0.0-alfa.27)
from . import cof_mensagens_views  # noqa: E402,F401 (mensagens padrão do envio de COF)
from . import cof_formulario_views  # noqa: E402,F401 (editor do formulário de qualificação)
from . import com_views  # noqa: E402,F401 (comissões: dados trazidos do sistema de comissões)

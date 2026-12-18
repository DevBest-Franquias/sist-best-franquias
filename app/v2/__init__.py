"""Nova versão do sistema (v2, revamp), em /v2.

Convive com o sistema atual sem mexer nele:
- só administradores e admin master entram; SDR, closer e os outros perfis ainda não (para eles as rotas
  respondem 404, como se não existissem);
- lê os dados do sistema atual (metas, ligações, Pipedrive) sem alterar nada;
- o que é dela fica em tabelas "v2_" (ver models.py e migrations.py).

Organização (reunião de 18/12/2026): menu vertical com 5 blocos e, dentro de cada bloco, um painel
inicial e abas no topo.
"""

import json
import os
import re

from flask import Blueprint, Response, abort, jsonify, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf

from ..models import db
from ..permissions import v2_required
from .. import version
from . import models  # noqa: F401 (registra as tabelas v2_ no banco)
from .models import V2Document

bp = Blueprint("v2", __name__, url_prefix="/v2")

HERE = os.path.dirname(os.path.abspath(__file__))
PROTOTYPES = os.path.join(HERE, "prototipos")
BRAND = os.path.join(os.path.dirname(HERE), os.pardir, "public", "static", "brand")

# status: "no-ar" (funcionando), "prototipo" (hospedado para teste), "em-breve" (aguardando material)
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

# Os 4 sistemas que entram aqui (reunião de 18/12/2026) e a gestão de rendimento
SYSTEMS = [
    {"name": "Prospecção ativa (Base Prospect)", "block": "comercial", "tab": "prospeccao", "status": "no-ar",
     "note": "O sistema atual. Continua funcionando igual, recebendo os dados do Pipedrive; a nova versão só lê."},
    {"name": "BestPipe (CRM)", "block": "comercial", "tab": "bestpipe", "status": "prototipo",
     "note": "Protótipo clicável hospedado aqui. Próximo passo: virar sistema de verdade, com banco e login."},
    {"name": "Gestão de rendimento (simulador de funil)", "block": "gestao", "tab": "simulador", "status": "prototipo",
     "note": "Simulador de funil e metas do time. As metas já ficam salvas no banco do sistema."},
    {"name": "Gestão de comissões (provisionamento)", "block": "comercial", "tab": "comissoes", "status": "em-breve",
     "note": "Aguardando os arquivos do sistema para trazer."},
    {"name": "Guia de copy e contratos", "block": "marketing", "tab": "copy", "status": "em-breve",
     "note": "Aguardando os arquivos do sistema para trazer."},
]
STATUS_LABEL = {"no-ar": "No ar", "prototipo": "Protótipo hospedado", "em-breve": "Aguardando material"}

# Páginas trazidas de fora que salvavam dados por conta própria: onde cada uma pode gravar
DOC_SPACES = {"simulador": {"metas", "equipes"}}
DOC_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_DOC_BYTES = 20_000
MAX_DOCS_PER_SPACE = 2_000


@bp.before_request
@login_required
@v2_required
def only_admins():
    """Nova versão: só administradores e admin master (os outros recebem 404)."""


@bp.context_processor
def v2_context():
    return {"v2_blocks": [BLOCK[k] for k in MENU_ORDER], "app_version": version.NEXT,
            "legacy_version": version.LEGACY, "build": version.build()}


@bp.route("/")
def home():
    return render_template("v2/home.html", systems=SYSTEMS, status_label=STATUS_LABEL, blocks=BLOCKS,
                           block_by_key=BLOCK)


@bp.route("/<block>/")
@bp.route("/<block>/<tab>")
def block_tab(block, tab="painel"):
    info = BLOCK.get(block)
    if info is None or tab not in dict(info["tabs"]):
        abort(404)
    context = {"block": info, "tab": tab, "tab_label": dict(info["tabs"])[tab], "systems": SYSTEMS,
               "status_label": STATUS_LABEL}
    if block == "comercial" and tab == "painel":
        context["numbers"] = _comercial_numbers()
    if block == "comercial" and tab == "prospeccao":
        context["mirror"] = _mirror_numbers()
    return render_template(f"v2/{block}_{tab}.html" if _has_template(block, tab) else "v2/placeholder.html",
                           **context)


def _has_template(block: str, tab: str) -> bool:
    return os.path.exists(os.path.join(os.path.dirname(HERE), "templates", "v2", f"{block}_{tab}.html"))


def _comercial_numbers() -> dict:
    """Números do mês, lidos do sistema atual (mesmas contas da tela Metas, sem alterar nada)."""
    from ..goals import build_panel, today_br

    try:
        panel = build_panel(today_br())
    except Exception:  # a nova versão nunca pode derrubar nem travar por causa do sistema atual
        db.session.rollback()
        return {}
    return {"panel": panel, "today_calls": panel.today_calls_total,
            "month_calls": sum(s.month_calls for s in panel.sdrs)}


def _mirror_numbers() -> dict:
    """Prova de que o espelho do Pipedrive continua recebendo: última mensagem e volume guardado."""
    from .. import pipedrive_status
    from ..models import Activity, Base, PipedriveActivity, PipedriveDeal, PipedriveEvent

    return {"status": pipedrive_status(), "activities": PipedriveActivity.query.count(),
            "deals": PipedriveDeal.query.count(), "events": PipedriveEvent.query.count(),
            "bases": Base.query.count(), "touches": Activity.query.count()}


@bp.route("/versoes")
def versions():
    return render_template("v2/versoes.html", entries=version.changelog(), migrations=_applied_migrations())


def _applied_migrations() -> list:
    from .models import V2SchemaMigration

    return V2SchemaMigration.query.order_by(V2SchemaMigration.version.desc()).all()


# ------------------------------------------------------------ páginas hospedadas

@bp.route("/prototipos/bestpipe/")
@bp.route("/prototipos/bestpipe/<path:path>")
def bestpipe_files(path="index.html"):
    """Protótipo do BestPipe (HTML de teste, dados no próprio navegador), atrás do login de administrador."""
    return _private_file(os.path.join(PROTOTYPES, "bestpipe"), path)


@bp.route("/prototipos/simulador/")
def simulator_page():
    """Simulador de funil comercial, com as metas salvas no banco do sistema (v2-db.js)."""
    with open(os.path.join(PROTOTYPES, "simulador", "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    setup = ('<script>window.__V2_DB={api:%s,csrf:%s};</script>'
             '<script src="v2-db.js"></script>') % (
        json.dumps(url_for("v2.docs", space="simulador", collection="_")[:-2]), json.dumps(generate_csrf()))
    html = html.replace("</head>", setup + "\n</head>", 1)
    response = Response(html, mimetype="text/html")
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.route("/prototipos/simulador/<path:path>")
def simulator_files(path):
    if path == "logo.png":  # o simulador usa a logo branca da marca
        return _private_file(os.path.normpath(BRAND), "logo-branco.png")
    return _private_file(os.path.join(PROTOTYPES, "simulador"), path)


def _private_file(folder: str, path: str):
    response = send_from_directory(folder, path, max_age=0)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


# ------------------------------------------------------------ dados compartilhados das páginas

def _space(space: str, collection: str) -> None:
    if collection not in DOC_SPACES.get(space, ()):
        abort(404)


@bp.route("/api/docs/<space>/<collection>", methods=["GET"])
def docs(space, collection):
    """Lista os documentos de uma coleção; filtros simples por igualdade (?ano=2027)."""
    _space(space, collection)
    filters = {k: v for k, v in request.args.items()}
    rows = []
    for doc in V2Document.query.filter_by(space=space, collection=collection).order_by(V2Document.id):
        data = doc.as_dict()
        if all(str(data.get(k)) == v for k, v in filters.items()):
            rows.append({"id": doc.doc_id, "data": data})
    return jsonify(docs=rows)


@bp.route("/api/docs/<space>/<collection>/<doc_id>", methods=["PUT", "DELETE"])
def doc(space, collection, doc_id):
    _space(space, collection)
    if not DOC_ID.match(doc_id):
        abort(400)
    item = V2Document.query.filter_by(space=space, collection=collection, doc_id=doc_id).first()
    if request.method == "DELETE":
        if item:
            db.session.delete(item)
            db.session.commit()
        return jsonify(ok=True)
    raw = request.get_data(cache=False) or b""
    if len(raw) > MAX_DOC_BYTES:
        return jsonify(error="quota_exceeded"), 413
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        abort(400)
    if not isinstance(data, dict):
        abort(400)
    if item is None:
        if V2Document.query.filter_by(space=space).count() >= MAX_DOCS_PER_SPACE:
            return jsonify(error="quota_exceeded"), 413
        item = V2Document(space=space, collection=collection, doc_id=doc_id)
        db.session.add(item)
    item.data = json.dumps(data, ensure_ascii=False)
    item.updated_by = current_user.id
    db.session.commit()
    return jsonify(ok=True)


@bp.route("/sair")
def back_to_legacy():
    return redirect(url_for("main.dashboard"))

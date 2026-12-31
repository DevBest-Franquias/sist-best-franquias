"""Migrações numeradas da nova versão.

Regras (para não perder dado do sistema atual):
- uma migração nunca muda de número nem de conteúdo depois de publicada: corrigir = migração nova;
- só mexe em tabelas "v2_"; tabela do sistema atual só ganha coluna nova (e pela lista NEW_COLUMNS);
- nada de apagar ou renomear coluna com dado. Primeiro copia, confere, e só numa versão seguinte remove.

As tabelas novas nascem pelo create_all (models.py); aqui ficam os passos que o create_all não faz
(dados iniciais, índices, ajustes) e o registro de que cada passo já rodou, com data.
"""

import json
import re
import unicodedata
import uuid

from sqlalchemy import text


def _initial(conn) -> None:
    """2.0.0-alfa.1: tabelas v2_document e v2_schema_migration (criadas pelo create_all)."""


def _user_access(conn) -> None:
    """2.0.0-alfa.3: tabela v2_user_access (perfis de acesso da V0), criada pelo create_all."""


# Perfil de cada pessoa do time (combinado em 18/12/2026), pelo nome dela no Pipedrive
TEAM_PROFILES = [
    ("Mikael Fernandes", "sdr"),
    ("Paulo Victor dos Santos Brazilino", "sdr"),
    ("Thiago Pereira", "closer"),
    ("Ramon Capone", "closer"),
    ("Leina Figueiredo", "gestor"),
    ("Filipe Figueiredo", "gestor"),
    ("André Perdomo", "usuario"),
    ("Ramon Sereno", "usuario"),
]


def _tokens(name) -> list[str]:
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z]+", plain)


def _same_person(a, b) -> bool:
    """Mesmo nome: o mais curto (2 palavras ou mais) cabe, na ordem, no mais longo e o primeiro nome é igual.
    "Paulo Victor" = "Paulo Victor dos Santos Brazilino"; "Ramon" sozinho não casa com ninguém."""
    short, long_ = sorted([_tokens(a), _tokens(b)], key=len)
    if len(short) < 2 or short[0] != long_[0]:
        return False
    rest = iter(long_)
    return all(word in rest for word in short)


def _team_profiles(conn) -> None:
    """2.0.0-alfa.4: perfil de acesso inicial do time. O login de cada pessoa é achado pelo vínculo com o usuário
    do Pipedrive (como nas Metas), pelo e-mail dele ou pelo nome. Não mexe em administradores, em quem já tem perfil
    salvo nem em quem casa com mais de uma pessoa; grava só em v2_user_access."""
    from ..models import PipedriveUser, User

    people = conn.execute(PipedriveUser.__table__.select()).mappings().all()
    logins = conn.execute(User.__table__.select()).mappings().all()
    saved = {row[0] for row in conn.execute(text("SELECT user_id FROM v2_user_access"))}
    chosen: dict[int, set[str]] = {}
    for name, profile in TEAM_PROFILES:
        pd_people = [p for p in people if _same_person(p["name"], name)]
        pd_ids = {p["id"] for p in pd_people}
        pd_emails = {p["email"].lower() for p in pd_people if p["email"]}
        for login in logins:
            linked = login["pd_user_id"] in pd_ids if login["pd_user_id"] else (
                (login["email"] or "").lower() in pd_emails)
            if linked or _same_person(login["name"], name):
                chosen.setdefault(login["id"], set()).add(profile)
    for login in logins:
        profiles = chosen.get(login["id"], set())
        if len(profiles) != 1 or login["id"] in saved or login["is_admin"] or login["is_superadmin"]:
            continue
        conn.execute(text("INSERT INTO v2_user_access (user_id, profile, sections, updated_at) "
                          "VALUES (:u, :p, :s, CURRENT_TIMESTAMP)"),
                     {"u": login["id"], "p": profiles.pop(), "s": json.dumps([])})


def _crm(conn) -> None:
    """2.0.0-alfa.6: CRM próprio (v2_lead, v2_lead_event, v2_meeting, criadas pelo create_all). O menu volta ao
    padrão novo (seção CRM, seção Dados do Pipedrive, Envios dentro de Bases): apaga só o documento do menu."""
    conn.execute(text("DELETE FROM v2_document WHERE space = 'menu'"))


def _bases_no_crm(conn) -> None:
    """2.0.0-alfa.7: as bases da prospecção ativa entram no CRM (colunas novas de v2_lead pelo NEW_COLUMNS). Bases,
    Fila e Ligações passam para a seção CRM do menu: apaga só o documento do menu, que volta ao padrão novo."""
    conn.execute(text("DELETE FROM v2_document WHERE space = 'menu'"))


def _leads_sao_bases(conn) -> None:
    """2.0.0-alfa.8: Leads e Bases viram uma área só (as bases são os leads agrupados) e Lead novo só cai para o
    SDR direcionado pelo time (nenhuma tabela muda). O menu volta ao padrão novo, sem o botão Bases."""
    conn.execute(text("DELETE FROM v2_document WHERE space = 'menu'"))


def _refazer_carga(conn) -> None:
    """2.0.0-alfa.11: a carga única dos funis do Pipedrive passa a contar todos os funis de pré-vendas (um por SDR) e
    liga o dono no Pipedrive ao login também pelo e-mail ou pelo nome. Apaga só a marca da carga (v2_document), para
    ela rodar de novo na próxima atualização."""
    conn.execute(text("DELETE FROM v2_document WHERE space = 'crm' AND collection = 'sync' AND doc_id = 'carga_funis'"))


# Telas das bases do sistema atual que voltam para a seção Dados do Pipedrive (2.0.0-alfa.14)
LEGACY_BASE_PAGES = ["bases", "fila", "ligacoes"]


def _bases_de_volta(conn) -> None:
    """2.0.0-alfa.14: o CRM para de trazer os contatos das bases do sistema atual e as pessoas do Pipedrive (os leads
    que já estão nele ficam como estão). Bases, Fila e Ligações voltam para a seção Dados do Pipedrive do menu e a
    2.0 ganha as próprias Bases de leads (v2_lead_base, v2_lead_base_file, pelo create_all; v2_lead.lead_base_id pelo
    NEW_COLUMNS). No menu salvo pelo master, só essas três telas mudam de lugar; o resto fica como ele deixou."""
    row = conn.execute(text("SELECT id, data FROM v2_document WHERE space = 'menu' AND collection = 'config' "
                            "AND doc_id = 'principal'")).first()
    if row is None:
        return
    try:
        data = json.loads(row[1] or "{}")
    except ValueError:
        data = {}
    sections = data.get("sections") if isinstance(data.get("sections"), list) else None
    if not sections:
        conn.execute(text("DELETE FROM v2_document WHERE id = :i"), {"i": row[0]})
        return
    for section in sections:
        if isinstance(section, dict) and isinstance(section.get("pages"), list):
            section["pages"] = [k for k in section["pages"] if k not in LEGACY_BASE_PAGES]
    hidden = data.get("hidden") if isinstance(data.get("hidden"), list) else []
    data["hidden"] = [k for k in hidden if k not in LEGACY_BASE_PAGES]
    target = next((s for s in sections if isinstance(s, dict) and s.get("id") == "pipedrive"), None)
    if target is None:
        target = {"id": "pipedrive", "label": "Dados do Pipedrive", "icon": "database", "status": "", "pages": []}
        sections.append(target)
    target.setdefault("pages", []).extend(LEGACY_BASE_PAGES)
    conn.execute(text("UPDATE v2_document SET data = :d WHERE id = :i"),
                 {"d": json.dumps(data, ensure_ascii=False), "i": row[0]})


def _atividades(conn) -> None:
    """2.0.0-alfa.15: atividades, cadências e mensagens de WhatsApp (v2_activity, v2_cadence, v2_template,
    v2_lead_file, pelo create_all; v2_lead.data pelo NEW_COLUMNS). Cria as cadências e as mensagens que vêm prontas
    (as do protótipo) e, no menu salvo pelo master, põe Atividades no topo da seção CRM (as outras telas novas entram
    no fim da seção dela sozinhas)."""
    from datetime import datetime

    from .atividades import CADENCES_SEED, TEMPLATES_SEED

    now = datetime.now()
    for key, name, default, steps in CADENCES_SEED:
        if conn.execute(text("SELECT 1 FROM v2_cadence WHERE key = :k"), {"k": key}).first() is None:
            conn.execute(text("INSERT INTO v2_cadence (key, name, funnel, is_default, steps_json, updated_at) "
                              "VALUES (:k, :n, 'sdr', :d, :s, :u)"),
                         {"k": key, "n": name, "d": default, "s": json.dumps(steps, ensure_ascii=False), "u": now})
    for key, title, body in TEMPLATES_SEED:
        if conn.execute(text("SELECT 1 FROM v2_template WHERE key = :k"), {"k": key}).first() is None:
            conn.execute(text("INSERT INTO v2_template (key, title, text, updated_at) VALUES (:k, :t, :x, :u)"),
                         {"k": key, "t": title, "x": body, "u": now})
    row = conn.execute(text("SELECT id, data FROM v2_document WHERE space = 'menu' AND collection = 'config' "
                            "AND doc_id = 'principal'")).first()
    if row is None:
        return
    try:
        data = json.loads(row[1] or "{}")
    except ValueError:
        return
    for section in data.get("sections") or []:
        if isinstance(section, dict) and section.get("id") == "crm" and isinstance(section.get("pages"), list):
            section["pages"] = ["crm.atividades"] + [k for k in section["pages"] if k != "crm.atividades"]
            conn.execute(text("UPDATE v2_document SET data = :d WHERE id = :i"),
                         {"d": json.dumps(data, ensure_ascii=False), "i": row[0]})
            return


# Leads que vieram da carga antiga (bases do sistema atual e Pipedrive, de 2.0.0-alfa.7 a alfa.13): têm alguma das
# marcas que só aquela carga gravava. Cadastro à mão e Bases de leads da 2.0 não têm nenhuma.
OLD_LOAD = ("contact_id IS NOT NULL OR base_id IS NOT NULL OR pd_deal_id IS NOT NULL OR pd_status IS NOT NULL "
            "OR pd_stage IS NOT NULL OR pd_mark IS NOT NULL OR pd_synced_at IS NOT NULL OR touch_count > 0 "
            "OR last_contact_on IS NOT NULL")


def _apagar_carga_antiga(conn) -> None:
    """2.0.0-alfa.16: a 2.0 começa do zero. Apaga do CRM da 2.0 os leads da carga antiga, com o registro, as reuniões,
    as atividades e os arquivos deles (só tabelas v2_; as bases do sistema atual e os dados do Pipedrive não mudam)."""
    old = f"SELECT id FROM v2_lead WHERE {OLD_LOAD}"
    for table in ("v2_lead_file", "v2_activity", "v2_meeting", "v2_lead_event"):
        conn.execute(text(f"DELETE FROM {table} WHERE lead_id IN ({old})"))
    conn.execute(text(f"DELETE FROM v2_lead WHERE {OLD_LOAD}"))


def _menu_por_area(conn) -> None:
    """2.0.0-alfa.17: menu por área. No menu salvo pelo master, a seção CRM vira Time comercial e recebe o COF, as
    Comissões vão para o Ongoing e as seções COF e Comissões, vazias, saem. O resto fica como ele deixou."""
    row = conn.execute(text("SELECT id, data FROM v2_document WHERE space = 'menu' AND collection = 'config' "
                            "AND doc_id = 'principal'")).first()
    if row is None:
        return
    try:
        data = json.loads(row[1] or "{}")
    except ValueError:
        return
    sections = [s for s in data.get("sections") or [] if isinstance(s, dict) and isinstance(s.get("pages"), list)]
    if not sections:
        return
    moves = {"cof": ("crm", "Time comercial", "briefcase"), "comissoes": ("ongoing", "Ongoing", "repeat")}
    for page, (target_id, label, icon) in moves.items():
        for section in sections:
            section["pages"] = [k for k in section["pages"] if k != page]
        target = next((s for s in sections if s.get("id") == target_id), None)
        if target is None:
            target = {"id": target_id, "label": label, "icon": icon, "status": "", "pages": []}
            sections.append(target)
        target["pages"].append(page)
    for section in sections:
        if section.get("id") == "crm" and section.get("label") == "CRM":
            section["label"], section["icon"] = "Time comercial", "briefcase"
    data["sections"] = [s for s in sections if s["pages"] or s.get("id") not in ("cof", "comissoes")]
    if isinstance(data.get("hidden"), list):
        data["hidden"] = [k for k in data["hidden"] if k not in moves]
    conn.execute(text("UPDATE v2_document SET data = :d WHERE id = :i"),
                 {"d": json.dumps(data, ensure_ascii=False), "i": row[0]})


def _cargo_sem_pipedrive(conn) -> None:
    """2.0.0-alfa.18: o cargo deixa de vir do vínculo com o Pipedrive. Quem não tinha cargo salvo e era SDR ou closer
    por esse vínculo ganha o mesmo cargo gravado em v2_user_access, para nada mudar para ninguém hoje."""
    from datetime import datetime

    from ..models import PipedriveUser, User

    people = conn.execute(PipedriveUser.__table__.select()).mappings().all()
    by_id = {p["id"]: p for p in people}
    by_email = {}
    for p in people:
        if p["email"]:
            by_email.setdefault(p["email"].lower(), p)
    saved = {row[0] for row in conn.execute(text("SELECT user_id FROM v2_user_access"))}
    for login in conn.execute(User.__table__.select()).mappings().all():
        if login["id"] in saved:
            continue
        owner = by_id.get(login["pd_user_id"]) if login["pd_user_id"] else \
            by_email.get((login["email"] or "").lower()) if login["email"] else None
        if owner is None:
            continue
        conn.execute(text("INSERT INTO v2_user_access (user_id, profile, sections, updated_at) "
                          "VALUES (:u, :p, '[]', :t)"),
                     {"u": login["id"], "p": "closer" if owner["role"] == "closer" else "sdr", "t": datetime.now()})


def _cof(conn) -> None:
    """2.0.0-alfa.19: tabelas do envio de COF (v2_cof_*, pelo create_all). Os dados vêm do envio-cof pela cópia
    (cof_copia.py), que o admin master roda em Configurações → Dados e integrações."""


# Ordem das áreas na lista do topo (2.0.0-alfa.21)
AREA_ORDER = ["marketing", "crm", "onboarding", "ongoing", "gestao"]


def _areas_no_topo(conn) -> None:
    """2.0.0-alfa.21: as áreas passam para uma lista no topo, na ordem Marketing, Comercial, Onboarding, Ongoing e
    Gestão à Vista. No menu salvo pelo master, essas cinco seções vão para essa ordem (as outras seções ficam
    depois delas, na ordem em que estavam) e "Time comercial" vira "Comercial". O resto fica como ele deixou."""
    row = conn.execute(text("SELECT id, data FROM v2_document WHERE space = 'menu' AND collection = 'config' "
                            "AND doc_id = 'principal'")).first()
    if row is None:
        return
    try:
        data = json.loads(row[1] or "{}")
    except ValueError:
        return
    sections = data.get("sections")
    if not isinstance(sections, list) or not sections:
        return
    rank = {sid: i for i, sid in enumerate(AREA_ORDER)}
    keyed = [(rank.get(s.get("id") if isinstance(s, dict) else None, len(AREA_ORDER)), i, s)
             for i, s in enumerate(sections)]
    data["sections"] = [s for _r, _i, s in sorted(keyed, key=lambda t: (t[0], t[1]))]
    for section in data["sections"]:
        if isinstance(section, dict) and section.get("id") == "crm" and section.get("label") == "Time comercial":
            section["label"] = "Comercial"
    conn.execute(text("UPDATE v2_document SET data = :d WHERE id = :i"),
                 {"d": json.dumps(data, ensure_ascii=False), "i": row[0]})


def _fotos(conn) -> None:
    """2.0.0-alfa.28: tabela v2_user_photo (foto de perfil de cada pessoa), criada pelo create_all."""


def _bases_trazidas(conn) -> None:
    """2.0.0-alfa.44: coluna v2_lead_base.legacy_base_id (base do sistema atual trazida para as Bases de leads),
    criada por NEW_COLUMNS; nada a mudar nos dados. O botão de trazer saiu na alfa.45 (a coluna fica)."""


def _comissoes(conn) -> None:
    """2.0.0-alfa.56: tabelas do sistema de comissões (v2_com_*, pelo create_all, em com_tabelas.py). Os dados vêm pela
    cópia (com_copia.py), que o admin master roda em Configurações → Dados e integrações."""


def _implantacao(conn) -> None:
    """Implantação do franqueado: cria o modelo padrão do cronograma (tabelas v2_onb_plan e v2_onb_step pelo
    create_all; v2_lead_event.onb_step_id pelo NEW_COLUMNS) e dá as telas novas a quem tem as sessões marcadas uma a
    uma e já via o Funil de onboarding, com o mesmo nível."""
    from datetime import datetime

    from .onboarding import seed

    seed(conn, datetime.now())
    for user_id, raw in conn.execute(text("SELECT user_id, pages FROM v2_user_access WHERE pages IS NOT NULL")).all():
        try:
            pages = json.loads(raw or "{}")
        except ValueError:
            continue
        if not isinstance(pages, dict) or "onboarding.funil" not in pages:
            continue
        for key in ("onboarding.implantacao", "onboarding.modelos"):
            pages.setdefault(key, pages["onboarding.funil"])
        conn.execute(text("UPDATE v2_user_access SET pages = :p WHERE user_id = :u"),
                     {"p": json.dumps(pages), "u": user_id})


def _modelo_onboarding(conn) -> None:
    """2.0.0-alfa.63: modelo de onboarding da Best Franquias, vindo do Pipedrive, com prazos em dias úteis e subtarefas
    (colunas v2_onb_plan.workdays e v2_onb_step.checklist pelo NEW_COLUMNS)."""
    from datetime import datetime

    from .onboarding import load_company_model

    load_company_model(conn, datetime.now())


def _comissoes_franqueado(conn):
    """Senha e sessão do franqueado (com_publico.py). O create_all já cria; aqui é para bancos que não passam por ele."""
    from .com_tabelas import SENHAS, SESSOES

    for tabela in (SENHAS, SESSOES):
        tabela.create(conn, checkfirst=True)


def _perfil_usuario(conn) -> None:
    """2.0.0-alfa.72: tabela v2_user_profile (telefone de cada pessoa), criada pelo create_all."""


def _reuniao_realizada(conn) -> None:
    """2.0.0-alfa.74: o ganho do SDR passa a ser a reunião realizada. Leads em Reunião agendada cuja reunião já teve
    comparecimento vão para a nova etapa Reunião realizada do funil de prospecção."""
    conn.execute(text("UPDATE v2_lead SET sdr_stage = 'realizada' WHERE sdr_stage = 'reuniao' AND EXISTS "
                      "(SELECT 1 FROM v2_meeting m WHERE m.lead_id = v2_lead.id AND m.status = 'compareceu')"))


def _onboarding_dias_uteis(conn) -> None:
    """2.0.0-alfa.66: prazos do onboarding pulam feriados, etapas ganham começo e o cadastro no DP vai para a semana 1."""
    from datetime import datetime

    from .onboarding import stretch_company_model

    stretch_company_model(conn, datetime.now())


def _link_confirmacao(conn) -> None:
    """2.0.0-alfa.93: a mensagem Confirmação de reunião ganha a frase com o link, no fim; o resto do texto fica."""
    from .atividades import CONFIRM_TEXT, CONFIRM_VAR

    for template_id, body in conn.execute(text("SELECT id, text FROM v2_template WHERE key = 't3'")).all():
        if CONFIRM_VAR not in (body or ""):
            conn.execute(text("UPDATE v2_template SET text = :t WHERE id = :i"),
                         {"t": (body or "").rstrip() + CONFIRM_TEXT, "i": template_id})


def _ligacoes(conn) -> None:
    """2.0.0-alfa.82: tabelas v2_call e v2_call_user (create_all) e a tela Ligações para quem tem as sessões marcadas
    uma a uma e já via as Atividades, com o mesmo nível."""
    for user_id, raw in conn.execute(text("SELECT user_id, pages FROM v2_user_access WHERE pages IS NOT NULL")).all():
        try:
            pages = json.loads(raw or "{}")
        except ValueError:
            continue
        if not isinstance(pages, dict) or "crm.ligacoes" in pages:
            continue
        seen = [pages[k] for k in ("crm.atividades", "crm.atividades_closer", "onboarding.atividades") if k in pages]
        if seen:
            pages["crm.ligacoes"] = "editar" if "editar" in seen else "ver"
            conn.execute(text("UPDATE v2_user_access SET pages = :p WHERE user_id = :u"),
                         {"p": json.dumps(pages), "u": user_id})


def _metas_do_onboarding(conn) -> None:
    """2.0.0-alfa.219: Metas e KPI’s do Onboarding para quem tem as sessões marcadas uma a uma e já via o Painel de
    implantação, com o mesmo nível."""
    for user_id, raw in conn.execute(text("SELECT user_id, pages FROM v2_user_access WHERE pages IS NOT NULL")).all():
        try:
            pages = json.loads(raw or "{}")
        except ValueError:
            continue
        if not isinstance(pages, dict) or "onboarding.metas" in pages or "onboarding.implantacao" not in pages:
            continue
        pages["onboarding.metas"] = pages["onboarding.implantacao"]
        conn.execute(text("UPDATE v2_user_access SET pages = :p WHERE user_id = :u"), {"p": json.dumps(pages), "u": user_id})


def _atividades_com_responsavel(conn) -> None:
    """2.0.0-alfa.147: atividade aberta sem responsável passa para quem cuida do lead (a da prospecção, para o SDR)."""
    conn.execute(text(
        "UPDATE v2_activity SET owner_id = (SELECT CASE"
        " WHEN v2_activity.kind IN ('t1', 't2', 'confirm', 'wa_send', 'wa_wait') THEN COALESCE(l.sdr_id, l.closer_id, l.impl_id)"
        " WHEN l.onb_stage IS NOT NULL THEN COALESCE(l.impl_id, l.closer_id, l.sdr_id)"
        " WHEN l.sales_stage IS NOT NULL THEN COALESCE(l.closer_id, l.sdr_id)"
        " ELSE COALESCE(l.sdr_id, l.closer_id) END FROM v2_lead l WHERE l.id = v2_activity.lead_id)"
        " WHERE owner_id IS NULL AND done = :no AND cancelled = :no"), {"no": False})


def _variacoes_whatsapp(conn) -> None:
    """2.0.0-alfa.164: cria as mensagens das atividades que ainda não tinham (t7 a t12), põe o link da sala em Informações
    da reunião (só se o texto for o original, que anuncia o link), faz as variações de todas e solta Confirmar presença e
    Enviar WhatsApp da mensagem fixa, para valer a escolhida em Mensagens."""
    from datetime import datetime

    from .atividades import TEMPLATES_SEED
    from .variacoes import generate

    now = datetime.now()
    for key, title, body in TEMPLATES_SEED:
        if key in ("t7", "t8", "t9", "t10", "t11", "t12") and \
                conn.execute(text("SELECT 1 FROM v2_template WHERE key = :k"), {"k": key}).first() is None:
            conn.execute(text("INSERT INTO v2_template (key, title, text, updated_at) VALUES (:k, :t, :x, :u)"),
                         {"k": key, "t": title, "x": body, "u": now})
    for key, _title, body in TEMPLATES_SEED:
        if key == "t6":
            conn.execute(text("UPDATE v2_template SET text = :n WHERE key = 't6' AND text = :o"),
                         {"n": body, "o": body.replace("\n\n{{link_reuniao}}", "")})
    for template_id, body in conn.execute(text("SELECT id, text FROM v2_template")).all():
        conn.execute(text("UPDATE v2_template SET variations_json = :v WHERE id = :i"),
                     {"v": json.dumps(generate(body), ensure_ascii=False), "i": template_id})
    for kind, key in (("wa_send", "t1"), ("confirm", "t3")):
        conn.execute(text("UPDATE v2_activity SET template_id = NULL WHERE kind = :k AND done = :f AND template_id IN "
                          "(SELECT id FROM v2_template WHERE key = :t)"), {"k": kind, "t": key, "f": False})


def _power_hour(conn) -> None:
    """2.0.0-alfa.165: tabela v2_power_hour (criada pelo create_all)."""


def _notificacoes(conn) -> None:
    """2.0.0-alfa.167: tabela v2_notice (criada pelo create_all)."""


def _metas_por_area(conn) -> None:
    """2.0.0-alfa.169: metas do time (documentos do simulador) copiadas para v2_kpi e v2_kpi_goal; os documentos ficam
    como estavam. O colaborador, que era só um nome, vira o usuário com esse nome (sem usuário, o nome é mantido). Quem
    tinha a sessão Metas e KPI’s da operação passa a ter a tela única."""
    plain = lambda s: " ".join(unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().split())  # noqa: E731
    measured = {"sdr": {"calls": ("Ligações realizadas",), "conv": ("Ligações conectadas",),
                        "uTry": ("Contatos únicos com tentativa de ligação", "Contatos únicos com tentativa"),
                        "uConv": ("Contatos únicos com conversa",), "meet": ("Reuniões agendadas",),
                        "resch": ("Reuniões reagendadas",), "show": ("Reuniões realizadas",),
                        "rate": ("Comparecimento (Show)",)},
                "closer": {"c_meet": ("Reuniões marcadas para o dia", "Reuniões do dia"),
                           "c_show": ("Reuniões realizadas",), "c_rate": ("Comparecimento (Show)",),
                           "c_cof": ("COFs enviadas",), "c_won": ("Contratos assinados",)}}
    rows = []
    for collection, doc_id, data in conn.execute(text(
            "SELECT collection, doc_id, data FROM v2_document WHERE space = 'simulador' AND collection IN "
            "('metas', 'equipes')")).all():
        try:
            value = json.loads(data or "{}")
        except ValueError:
            continue
        if isinstance(value, dict):
            rows.append((collection, doc_id, value))
    users = [(i, {plain(name or email or username), plain(name), plain(username)} - {""}, plain(name or email or username))
             for i, name, email, username in conn.execute(text(
                 'SELECT id, name, email, username FROM "user" ORDER BY active DESC, id')).all()]

    def owner(raw: str) -> str:
        name = plain(raw)
        exact = [i for i, names, _ in users if name in names]
        first = [i for i, _, shown in users if name and shown.split()[:1] == name.split()[:1]]
        found = exact[:1] or (first if len(first) == 1 else [])
        return f"u{found[0]}" if found else f"n:{' '.join((raw or 'Sem nome').split())[:80]}"

    for area, metrics in measured.items():
        label = next((str(v.get("indicador") or "") for c, i, v in rows if c == "equipes" and i == area), "").strip()
        goals = {}
        for collection, _doc_id, value in sorted(rows, key=lambda r: (r[2].get("ordem") or 0, r[1])):
            if collection != "metas" or value.get("equipe") != area or value.get("tipo") not in ("time", "colab"):
                continue
            try:
                year = int(value.get("ano"))
            except (TypeError, ValueError):
                continue
            person = "" if value["tipo"] == "time" else owner(str(value.get("nome") or ""))
            if any(k[:2] == (person, year) for k in goals):  # dois nomes da mesma pessoa: o segundo segue pelo nome
                person = f"n:{' '.join(str(value.get('nome') or 'Sem nome').split())[:80]}"
            for month, amount in enumerate(list(value.get("m") or [])[:12], 1):
                try:
                    if amount not in (None, ""):
                        goals[(person, year, month)] = float(amount)
                except (TypeError, ValueError):
                    continue
        if not goals:
            continue
        metric = next((k for k, names in metrics.items() if plain(label) in {plain(n) for n in names}), "")
        name = metrics[metric][0] if metric else (label[:120] or "Meta do time")
        conn.execute(text("INSERT INTO v2_kpi (area, name, metric, unit, lower, position, active, created_at) VALUES "
                          "(:a, :n, :m, :u, :f, 1, :t, CURRENT_TIMESTAMP)"),
                     {"a": area, "n": name, "m": metric, "u": "pct" if metric in ("rate", "c_rate") else "", "f": False,
                      "t": True})
        kpi_id = conn.execute(text("SELECT MAX(id) FROM v2_kpi")).scalar()
        for (person, year, month), amount in goals.items():
            conn.execute(text("INSERT INTO v2_kpi_goal (kpi_id, person, year, month, target, updated_at) VALUES "
                              "(:k, :p, :y, :m, :t, CURRENT_TIMESTAMP)"),
                         {"k": kpi_id, "p": person, "y": year, "m": month, "t": amount})
    for user_id, pages in conn.execute(text("SELECT user_id, pages FROM v2_user_access WHERE pages IS NOT NULL")).all():
        try:
            marked = json.loads(pages or "{}")
        except ValueError:
            continue
        if isinstance(marked, dict) and marked.pop("crm.metas_operacao", None):
            marked.setdefault("gestao.metas", "ver")  # era só de olhar: não ganha a edição das metas
            conn.execute(text("UPDATE v2_user_access SET pages = :p WHERE user_id = :u"),
                         {"p": json.dumps(marked), "u": user_id})


def _cof_mandada(conn) -> None:
    """2.0.0-alfa.183: antes não se registrava quando o link era mandado; as COFs que já existem contam como mandadas no
    dia em que foram geradas."""
    conn.execute(text("UPDATE v2_cof_envio SET mandado_em = enviado_em WHERE mandado_em IS NULL"))


def _cof_conta_do_envio(conn) -> None:
    """2.0.0-alfa.201: os 10 dias contam do envio, não mais da confirmação de recebimento. Quem confirmou, abriu. COF cujo
    link foi copiado (sem o clique em Enviar) e aberta conta da abertura; a do link de cadastro, de quando foi gerada, que é
    quando o candidato a recebeu. As mensagens gravadas perdem o pedido de confirmar."""
    conn.execute(text("UPDATE v2_cof_envio SET aberto_em = confirmado_em WHERE aberto_em IS NULL AND confirmado_em IS NOT NULL"))
    conn.execute(text("UPDATE v2_cof_envio SET mandado_em = CASE WHEN origem = 'link_cadastro' THEN enviado_em ELSE aberto_em END "
                      "WHERE mandado_em IS NULL AND (origem = 'link_cadastro' OR aberto_em IS NOT NULL)"))
    for what in ("visualizar", "liberar"):
        conn.execute(text("UPDATE v2_cof_mensagem SET texto = REPLACE(texto, :old, '') WHERE texto LIKE :like"),
                     {"old": f"Ao abrir, confirme o recebimento para {what} o documento. ",
                      "like": f"%confirme o recebimento para {what} o documento. %"})


# Como o contrato os reconhece (cof_contratos_core.OPCOES_ESTADO_CIVIL): (trecho que identifica a opção, texto)
ESTADOS_CIVIS = [("solteir", "Solteiro(a)"), ("casad", "Casado(a)"), ("uniao estavel", "Em união estável"),
                 ("separad", "Separado(a) judicialmente"), ("divorciad", "Divorciado(a)"), ("viuv", "Viúvo(a)")]


NATIONALITIES = ["Brasileiro", "Brasileira", "Outros"]


def _listas_do_formulario(conn) -> None:
    """2.0.0-alfa.213: no formulário de qualificação, Estado civil vira lista suspensa e ganha união estável e separação, e
    Nacionalidade vira lista com Outros, que abre a pergunta para escrever (nacionalidade_outra, lida pelo contrato). Número
    de dependentes e Tempo que reside na cidade viram lista, com as mesmas opções. O curso de graduação só aparece para quem
    tem formação superior, obrigatório e sem o ano. Publica uma versão nova: as respostas já enviadas seguem ligadas à versão em que foram dadas. As opções que já existiam
    ficam com o mesmo texto, porque outras perguntas podem depender delas."""
    def plain(value) -> str:
        return "".join(c for c in unicodedata.normalize("NFD", str(value or "").lower()) if not unicodedata.combining(c)).strip()

    row = conn.execute(text("SELECT id, estrutura FROM v2_cof_formulario WHERE atual = :on ORDER BY versao DESC LIMIT 1"),
                       {"on": True}).first()
    if row is None:
        return
    form, changed = json.loads(row[1]), False
    ids = {q.get("id") for s in form.get("secoes") or [] for q in s.get("perguntas") or []}
    for section in form.get("secoes") or []:
        for question in list(section.get("perguntas") or []):
            is_it = lambda key, title: question.get("id") == key or plain(question.get("titulo")) == title  # noqa: B023, E731
            if question.get("tipo") == "texto_curto" and is_it("nacionalidade", "nacionalidade") and "nacionalidade_outra" not in ids:
                question["tipo"], question["opcoes"] = "lista_suspensa", NATIONALITIES
                section["perguntas"].insert(section["perguntas"].index(question) + 1, {
                    "id": "nacionalidade_outra", "titulo": "Qual é a sua nacionalidade?", "tipo": "texto_curto",
                    "obrigatoria": bool(question.get("obrigatoria")),
                    "condicao": {"perguntaId": question["id"], "opcao": NATIONALITIES[-1]}})
                changed = True
            if question.get("tipo") == "escolha_unica" and is_it("numero_dependentes", "numero de dependentes"):
                question["tipo"], question["titulo"] = "lista_suspensa", "Número de dependentes/filhos"
                changed = True
            if question.get("tipo") == "escolha_unica" and is_it("tempo_residencia", "tempo que reside na cidade"):
                question["tipo"] = "lista_suspensa"
                changed = True
            if plain(question.get("titulo")).startswith("se sim, qual curso e ano"):
                # a pergunta logo acima é "Tem formação superior?": com Sim, o curso aparece e é obrigatório
                above = section["perguntas"][section["perguntas"].index(question) - 1]
                yes = next((o for o in above.get("opcoes") or [] if plain(o) == "sim"), None)
                if yes and "formacao superior" in plain(above.get("titulo")):
                    question.update(titulo="Se sim, qual curso de graduação?", obrigatoria=True,
                                    condicao={"perguntaId": above["id"], "opcao": yes})
                    changed = True
            if question.get("tipo") not in ("escolha_unica", "lista_suspensa") or not is_it("estado_civil", "estado civil"):
                continue
            old = question.get("opcoes") or []
            new = [next((o for o in old if part in plain(o)), label) for part, label in ESTADOS_CIVIS]
            question["tipo"], question["opcoes"] = "lista_suspensa", new + [o for o in old if o not in new]
            changed = True
    if not changed:
        return
    top = conn.execute(text("SELECT MAX(versao) FROM v2_cof_formulario")).scalar() or 0
    conn.execute(text("UPDATE v2_cof_formulario SET atual = :off WHERE atual = :on"), {"off": False, "on": True})
    conn.execute(text("INSERT INTO v2_cof_formulario (id, versao, estrutura, atual, criado_em) "
                      "VALUES (:i, :v, :e, :on, CURRENT_TIMESTAMP)"),
                 {"i": str(uuid.uuid4()), "v": top + 1, "e": json.dumps(form, ensure_ascii=False), "on": True})


def _aguardando_cof(conn) -> None:
    """2.0.0-alfa.185: etapa Aguardando COF no Pipeline Closer. Quem estava em Reunião agendada com a última reunião já
    realizada vai para ela, com o registro na ficha, contando o tempo desde o resultado da reunião."""
    rows = conn.execute(text(
        "SELECT l.id, m.result_at, l.sales_stage_at, l.updated_at FROM v2_lead l JOIN v2_meeting m ON m.lead_id = l.id "
        "WHERE l.sales_stage = 'reuniao' AND l.onb_stage IS NULL AND m.status = 'compareceu' "
        "AND m.id = (SELECT MAX(x.id) FROM v2_meeting x WHERE x.lead_id = l.id)")).all()
    for lead_id, result_at, stage_at, updated_at in rows:
        # vindos do banco como estão (texto no SQLite, data no Postgres): os dois lados têm o mesmo formato
        at = max([d for d in (result_at, stage_at) if d] or [updated_at])
        conn.execute(text("UPDATE v2_lead SET sales_stage = 'aguarda_cof', sales_stage_at = :at WHERE id = :i"),
                     {"at": at, "i": lead_id})
        conn.execute(text("INSERT INTO v2_lead_event (lead_id, at, kind, funnel, from_stage, to_stage, text) VALUES "
                          "(:i, :at, 'etapa', 'vendas', 'reuniao', 'aguarda_cof', 'Reunião realizada')"),
                     {"at": at, "i": lead_id})


def _assunto_com_nome(conn) -> None:
    """2.0.0-alfa.222: o assunto padrão do e-mail da COF passa a ter o nome do candidato, também em quem o salvou sem mudar."""
    conn.execute(text("UPDATE v2_cof_mensagem SET assunto = :novo WHERE chave = 'email_cof' AND assunto = :antigo"),
                 {"novo": "Sua Circular de Oferta de Franquia (COF) | {nome_completo} | Best Franquias",
                  "antigo": "Sua Circular de Oferta de Franquia (COF) | Best Franquias"})


def _cliques_em_ligar(conn) -> None:
    """2.0.0-alfa.223: tabela v2_dial (criada pelo create_all)."""


def _mensagens_enviadas(conn) -> None:
    """2.0.0-alfa.226: tabela v2_message (criada pelo create_all), com as mensagens já registradas nos leads: as das
    atividades (registro do lead) e as do ícone ao lado do telefone (atividade concluída)."""
    conn.execute(text(
        "INSERT INTO v2_message (user_id, lead_id, at, again) "
        "SELECT user_id, lead_id, at, text LIKE 'WhatsApp reenviado: %' FROM v2_lead_event WHERE kind = 'whatsapp' "
        "AND user_id IS NOT NULL AND (text LIKE 'WhatsApp enviado: %' OR text LIKE 'WhatsApp reenviado: %')"))
    conn.execute(text(
        "INSERT INTO v2_message (user_id, lead_id, at, again) SELECT done_by, lead_id, done_at, :off FROM v2_activity "
        "WHERE kind = 'contato' AND type = 'whatsapp' AND done_by IS NOT NULL AND done_at IS NOT NULL"), {"off": False})


def _reunioes_antecipadas(conn) -> None:
    """Reunião remarcada para uma data anterior estava como no-show de quem pediu. A antiga e a nova têm o mesmo instante
    gravado (fim de uma, criação da outra). Os registros do lead ficam como foram escritos."""
    rows = conn.execute(text(
        "SELECT DISTINCT o.id FROM v2_meeting o JOIN v2_meeting n ON n.lead_id = o.lead_id AND n.created_at = o.result_at "
        "AND n.id > o.id WHERE o.status IN ('noshow_lead', 'noshow_closer') AND n.starts_at < o.starts_at")).fetchall()
    for (meeting_id,) in rows:
        conn.execute(text("UPDATE v2_meeting SET status = 'antecipada' WHERE id = :i"), {"i": meeting_id})
        conn.execute(text("UPDATE v2_activity SET result_label = 'Reunião antecipada' WHERE meeting_id = :i "
                          "AND kind = 'meeting' AND cancelled"), {"i": meeting_id})


def _cadencia_por_atividade(conn) -> None:
    """2.0.0-alfa.268: tabela v2_cadence_task (criada pelo create_all). As cadências anteriores continuam em v2_cadence."""


MIGRATIONS = [
    (1, "2.0.0-alfa.1 · documentos compartilhados das páginas da nova versão", _initial),
    (2, "2.0.0-alfa.3 · perfis de acesso de cada pessoa na nova versão (V0)", _user_access),
    (3, "2.0.0-alfa.4 · perfil inicial de cada pessoa do time (SDR, closer, gestor, usuário)", _team_profiles),
    (4, "2.0.0-alfa.6 · CRM próprio (leads, funis, reuniões) e menu novo", _crm),
    (5, "2.0.0-alfa.7 · bases da prospecção ativa dentro do CRM, alimentado pelo Pipedrive", _bases_no_crm),
    (6, "2.0.0-alfa.8 · Leads e Bases numa área só; Lead novo só para o SDR direcionado", _leads_sao_bases),
    (7, "2.0.0-alfa.11 · carga dos funis do Pipedrive de novo, com o funil de cada SDR", _refazer_carga),
    (8, "2.0.0-alfa.14 · bases do sistema atual de volta em Dados do Pipedrive; Bases de leads da 2.0", _bases_de_volta),
    (9, "2.0.0-alfa.15 · atividades, cadências e mensagens de WhatsApp no CRM", _atividades),
    (10, "2.0.0-alfa.16 · a 2.0 começa do zero: saem os leads da carga antiga do Pipedrive", _apagar_carga_antiga),
    (11, "2.0.0-alfa.17 · menu por área: COF no Time comercial e Comissões no Ongoing", _menu_por_area),
    (12, "2.0.0-alfa.18 · cargo de cada pessoa sem depender do vínculo com o Pipedrive", _cargo_sem_pipedrive),
    (13, "2.0.0-alfa.19 · tabelas do envio de COF, trazido do sistema envio-cof", _cof),
    (14, "2.0.0-alfa.21 · áreas numa lista no topo, na ordem Marketing, Comercial, Onboarding, Ongoing e Gestão",
     _areas_no_topo),
    (15, "2.0.0-alfa.28 · foto de perfil de cada pessoa", _fotos),
    (16, "2.0.0-alfa.44 · bases do sistema atual trazidas para as Bases de leads", _bases_trazidas),
    (17, "2.0.0-alfa.56 · tabelas do sistema de comissões", _comissoes),
    (18, "2.0.0-alfa.61 · implantação do franqueado: painel por semana, cronograma e modelos", _implantacao),
    (19, "2.0.0-alfa.63 · modelo de onboarding da Best Franquias, com dias úteis e subtarefas", _modelo_onboarding),
    (20, "2.0.0-alfa.66 · onboarding: feriados fora do prazo, etapas em barra e cadastro no DP na semana 1",
     _onboarding_dias_uteis),
    (21, "2.0.0-alfa.71 · comissões: senha e sessão do franqueado", _comissoes_franqueado),
    (22, "2.0.0-alfa.72 · telefone de cada pessoa (Usuários)", _perfil_usuario),
    (23, "2.0.0-alfa.74 · funil de prospecção: etapa Reunião realizada (ganho do SDR)", _reuniao_realizada),
    (24, "2.0.0-alfa.82 · ligações pela API4COM", _ligacoes),
    (25, "2.0.0-alfa.93 · mensagem Confirmação de reunião com o link de confirmação", _link_confirmacao),
    (26, "2.0.0-alfa.147 · toda atividade em aberto com responsável", _atividades_com_responsavel),
    (27, "2.0.0-alfa.164 · mensagem padrão de cada atividade e as 50 variações", _variacoes_whatsapp),
    (28, "2.0.0-alfa.165 · Power Hour com as ligações da API4COM", _power_hour),
    (29, "2.0.0-alfa.167 · notificações de cada pessoa no sino", _notificacoes),
    (30, "2.0.0-alfa.169 · metas e KPI’s por área e por colaborador", _metas_por_area),
    (31, "2.0.0-alfa.183 · COF: quando o link foi mandado ao candidato", _cof_mandada),
    (32, "2.0.0-alfa.185 · Pipeline Closer: etapa Aguardando COF", _aguardando_cof),
    (33, "2.0.0-alfa.201 · COF: os 10 dias contam do envio", _cof_conta_do_envio),
    (34, "2.0.0-alfa.213 · formulário de qualificação: listas e curso de graduação obrigatório", _listas_do_formulario),
    (35, "2.0.0-alfa.219 · Metas e KPI’s no menu do Onboarding", _metas_do_onboarding),
    (36, "2.0.0-alfa.222 · assunto do e-mail da COF com o nome do candidato", _assunto_com_nome),
    (37, "2.0.0-alfa.223 · cliques em Ligar de quem liga pelo aparelho", _cliques_em_ligar),
    (38, "2.0.0-alfa.226 · mensagens de WhatsApp enviadas", _mensagens_enviadas),
    (39, "2.0.0-alfa.264 · reunião remarcada para antes é Reunião antecipada, não no-show", _reunioes_antecipadas),
    (40, "2.0.0-alfa.268 · cadência por atividade, em cada pipeline", _cadencia_por_atividade),
]


def migration_ids() -> list[int]:
    return [number for number, _name, _fn in MIGRATIONS]


def run_migrations(conn) -> list[int]:
    """Aplica, em ordem, as migrações que ainda não rodaram neste banco. Devolve as aplicadas agora."""
    applied = {row[0] for row in conn.execute(text("SELECT version FROM v2_schema_migration"))}
    done = []
    for number, name, step in sorted(MIGRATIONS, key=lambda m: m[0]):
        if number in applied:
            continue
        step(conn)
        conn.execute(text("INSERT INTO v2_schema_migration (version, name, applied_at) "
                          "VALUES (:v, :n, CURRENT_TIMESTAMP)"), {"v": number, "n": name})
        done.append(number)
    return done

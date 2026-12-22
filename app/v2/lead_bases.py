"""Bases de leads da 2.0 (2.0.0-alfa.14): as mesmas funções das bases do sistema atual (criar a base com uma
planilha, adicionar mais planilhas, nome e descrição, prioridade, canais, foco do gestor, planilhas originais,
exportar e excluir), só que cada contato da planilha entra direto como lead do CRM (v2_lead.lead_base_id), em Lead
novo e sem SDR, até o time direcionar.

As bases do sistema atual (tabelas base e contact) só são lidas: desde a 2.0.0-alfa.44 o time traz cada uma para cá
(legacy_import), e os contatos viram leads como numa planilha importada. Um telefone que já é de algum lead do CRM não
entra de novo (o lead fica onde está).
"""

import re
from dataclasses import dataclass, field

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import exists, func

from ..goals import now_br
from ..models import Base, Contact, db
from ..priority import BASE_PRIORITIES
from ..normalize import first_name_of, normalize_email, normalize_name
from ..spreadsheet import (EMAIL_ALIASES, EMAIL_KEYWORDS, FIRST_NAME_ALIASES, FULL_NAME_ALIASES, LAST_NAME_ALIASES,
                           PHONE_ALIASES, PHONE_KEYWORDS, Sheet, SpreadsheetError)
from . import crm
from .models import V2Lead, V2LeadBase, V2LeadBaseFile, V2LeadEvent, V2Meeting

MAX_NAME = 200
MAX_DESCRIPTION = 2000
MAX_ERRORS_SHOWN = 20


@dataclass
class ImportReport:
    total_rows: int = 0
    imported: int = 0
    duplicates_in_file: int = 0
    already_in_crm: int = 0  # telefone que já é de um lead do CRM (de qualquer base ou cadastrado à mão)
    errors: list[tuple[int, str]] = field(default_factory=list)
    error_count: int = 0

    def add_error(self, row_number: int, message: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS_SHOWN:
            self.errors.append((row_number, message))

    def text(self) -> str:
        parts = [f"{self.imported} lead(s) novo(s) de {self.total_rows} linha(s)"]
        if self.already_in_crm:
            parts.append(f"{self.already_in_crm} já estavam no CRM")
        if self.duplicates_in_file:
            parts.append(f"{self.duplicates_in_file} repetido(s) na planilha")
        if self.error_count:
            shown = "; ".join(f"linha {n}: {msg}" for n, msg in self.errors[:5])
            parts.append(f"{self.error_count} com erro ({shown}{'…' if self.error_count > 5 else ''})")
        return ", ".join(parts) + "."


def _describe(value) -> str:
    return "vazio" if value is None or str(value).strip() == "" else f"'{value}'"


def _clean_name(value) -> str:
    name = " ".join(str(value or "").split())
    if not name:
        raise crm.Refused("Informe o nome da base.")
    if len(name) > MAX_NAME:
        raise crm.Refused(f"O nome da base pode ter no máximo {MAX_NAME} caracteres.")
    return name


def _clean_description(value) -> str | None:
    text = str(value or "").strip()
    if len(text) > MAX_DESCRIPTION:
        raise crm.Refused(f"A descrição pode ter no máximo {MAX_DESCRIPTION} caracteres.")
    return text or None


def _name_taken(name: str, except_id: int | None = None) -> bool:
    query = V2LeadBase.query.filter(func.lower(V2LeadBase.name) == name.lower())
    if except_id:
        query = query.filter(V2LeadBase.id != except_id)
    return query.first() is not None


def _apply_form(base: V2LeadBase, form) -> None:
    """Nome, descrição, origem, categoria e canais (criar e editar)."""
    name = _clean_name(form.get("nome"))
    if _name_taken(name, base.id):
        raise crm.Refused(f"Já existe uma base de leads chamada '{name}'.")
    category = form.get("categoria") or base.category or "outbound"
    if category not in crm.CATEGORIES:
        raise crm.Refused("Escolha a categoria dos leads (inbound ou outbound).")
    base.name = name
    base.description = _clean_description(form.get("descricao"))
    base.origin = " ".join(str(form.get("origem") or "").split())[:120] or None
    base.category = category
    if "canais" in form or form.get("canais_enviados"):
        base.set_channels(form.getlist("canais"))


# ------------------------------------------------------------------ importar

# O que aparece no formulário e na planilha modelo. Os nomes aceitos vêm de spreadsheet.py (*_ALIASES).
SHEET_COLUMNS = (
    {"title": "Nome completo", "required": True, "examples": ("Maria da Silva", "João Souza"),
     "also": "Nome, Cliente, Contato ou Primeiro nome + Sobrenome"},
    {"title": "Telefone", "required": True, "examples": ("(11) 98765-4321", "21987654321"),
     "also": "Celular, WhatsApp ou Fone"},
    {"title": "E-mail", "required": False, "examples": ("maria@exemplo.com", ""), "also": "Mail"},
)


def model_workbook() -> Workbook:
    """Planilha modelo: a primeira aba só com o cabeçalho (é a única que a importação lê) e o exemplo na segunda,
    para os nomes de exemplo não virarem leads."""
    wb = Workbook()
    fill_in, example = wb.active, wb.create_sheet("Exemplo")
    fill_in.title = "Leads"
    for ws in (fill_in, example):
        ws.append([c["title"] for c in SHEET_COLUMNS])
        for cell in ws[1]:
            cell.font = Font(bold=True)
            ws.column_dimensions[cell.column_letter].width = 28
    fill_in.column_dimensions["B"].number_format = "@"  # telefone como texto: o Excel não corta zero nem vira notação científica
    for i in range(2):
        example.append([c["examples"][i] or None for c in SHEET_COLUMNS])
    return wb


def import_leads(base: V2LeadBase, sheet: Sheet, user_id: int | None) -> ImportReport:
    """Cada linha válida da planilha vira um lead da base, em Lead novo e sem SDR. Não faz commit."""
    phone_col = sheet.find_column(PHONE_ALIASES, PHONE_KEYWORDS)
    full_col = sheet.find_column(FULL_NAME_ALIASES)
    first_col = sheet.find_column(FIRST_NAME_ALIASES)
    last_col = sheet.find_column(LAST_NAME_ALIASES)
    email_col = sheet.find_column(EMAIL_ALIASES, EMAIL_KEYWORDS)
    missing = [label for label, ok in (("telefone", phone_col), ("nome completo", full_col or first_col)) if not ok]
    if missing:
        raise SpreadsheetError("Coluna(s) obrigatória(s) não encontrada(s): " + ", ".join(missing)
                               + ". Cabeçalhos lidos: " + ", ".join(h for h in sheet.headers if h))

    report = ImportReport(total_rows=len(sheet.rows))
    rows: dict[str, tuple[str, str | None]] = {}
    for row_number, row in sheet.rows:
        raw_phone = row.get(phone_col)
        phone = crm.clean_phone(raw_phone)
        if not phone:
            report.add_error(row_number, f"telefone inválido ({_describe(raw_phone)})")
            continue
        if full_col:
            name = normalize_name(row.get(full_col))
        else:
            name = normalize_name(f"{row.get(first_col) or ''} {row.get(last_col) or '' if last_col else ''}")
        if not name or not first_name_of(name):
            report.add_error(row_number, "nome vazio")
            continue
        if phone in rows:
            report.duplicates_in_file += 1
            continue
        rows[phone] = (name[:255], normalize_email(row.get(email_col)) if email_col else None)

    taken = set()
    phones = list(rows)
    for start in range(0, len(phones), 500):  # o IN do banco tem limite de parâmetros
        chunk = phones[start:start + 500]
        taken.update(p for (p,) in db.session.query(V2Lead.phone).filter(V2Lead.phone.in_(chunk)))
    report.already_in_crm = len(taken)

    now = now_br()
    created = []
    for phone, (name, email) in rows.items():
        if phone in taken:
            continue
        lead = V2Lead(name=name, phone=phone, email=email, category=base.category or "outbound",
                      origin=base.lead_origin[:120], lead_base_id=base.id, sdr_id=None, sdr_stage="novo",
                      sdr_stage_at=now, created_at=now, created_by=user_id, updated_at=now)
        created.append(lead)
    db.session.add_all(created)
    db.session.flush()
    db.session.add_all([V2LeadEvent(lead_id=lead.id, at=now, user_id=user_id, kind="criado", funnel="sdr",
                                    to_stage="novo", text=f"Importado na base de leads {base.name}")
                        for lead in created])
    report.imported = len(created)
    db.session.add(V2LeadBaseFile(base_id=base.id, filename=(sheet.filename or "planilha")[:255], content=sheet.data,
                                  size=len(sheet.data), total_rows=report.total_rows, imported=report.imported,
                                  uploaded_at=now, uploaded_by=user_id))
    return report


def create(form, sheet: Sheet, user_id: int) -> tuple[V2LeadBase, ImportReport]:
    base = V2LeadBase(created_at=now_br(), created_by=user_id, priority="B", is_focus=False)
    _apply_form(base, form)
    if not base.channels:
        base.set_channels(form.getlist("canais"))
    db.session.add(base)
    db.session.flush()
    report = import_leads(base, sheet, user_id)
    if report.imported == 0:
        db.session.rollback()
        why = " Todos os telefones já são de leads do CRM." if report.already_in_crm else ""
        raise crm.Refused("Nenhum lead novo na planilha: a base não foi criada." + why)
    db.session.commit()
    return base, report


def add_sheet(base: V2LeadBase, sheet: Sheet, user_id: int) -> ImportReport:
    report = import_leads(base, sheet, user_id)
    db.session.commit()
    return report


def edit(base: V2LeadBase, form) -> None:
    _apply_form(base, form)
    db.session.commit()


def set_priority(base: V2LeadBase, value: str) -> None:
    if value not in BASE_PRIORITIES:
        raise crm.Refused("Escolha a prioridade A, B ou C.")
    base.priority = value
    db.session.commit()


def set_focus(base: V2LeadBase, on: bool, note: str, user_id: int) -> None:
    if not on:
        base.is_focus, base.focus_note, base.focus_by, base.focus_at = False, None, None, None
    else:
        note = " ".join((note or "").split())
        if len(note) > 200:
            raise crm.Refused("O recado pode ter até 200 caracteres.")
        base.is_focus, base.focus_note, base.focus_by, base.focus_at = True, note or None, user_id, now_br()
    db.session.commit()


def delete(base: V2LeadBase, confirm_name: str) -> tuple[int, int]:
    """Exclui a base e as planilhas dela. Leads que ninguém trabalhou ainda (Lead novo, sem SDR, sem reunião) saem
    junto; os outros continuam no CRM, só sem base. Devolve (apagados, mantidos)."""
    if (confirm_name or "").strip() != base.name:
        raise crm.Refused("Digite o nome exato da base para confirmar a exclusão.")
    leads = V2Lead.query.filter_by(lead_base_id=base.id).all()
    with_meeting = {lid for (lid,) in db.session.query(V2Meeting.lead_id).filter(
        V2Meeting.lead_id.in_([l.id for l in leads] or [0])).distinct()}
    worked = {e.lead_id for e in V2LeadEvent.query.filter(
        V2LeadEvent.lead_id.in_([l.id for l in leads] or [0]), V2LeadEvent.kind != "criado")}
    removed, kept = 0, 0
    for lead in leads:
        if lead.sdr_stage == "novo" and lead.sdr_id is None and lead.id not in with_meeting and lead.id not in worked:
            V2LeadEvent.query.filter_by(lead_id=lead.id).delete()
            db.session.delete(lead)
            removed += 1
        else:
            lead.lead_base_id = None
            kept += 1
    V2LeadBaseFile.query.filter_by(base_id=base.id).delete()
    db.session.delete(base)
    db.session.commit()
    return removed, kept


# ------------------------------------------------------------------ resumo e direcionar

def all_bases() -> list[V2LeadBase]:
    """Bases de leads, as do foco do gestor primeiro, depois por prioridade e nome."""
    order = {"A": 0, "B": 1, "C": 2}
    return sorted(V2LeadBase.query.all(), key=lambda b: (not b.is_focus, order.get(b.priority, 1), b.name.lower()))


def files(base: V2LeadBase) -> list[V2LeadBaseFile]:
    return V2LeadBaseFile.query.filter_by(base_id=base.id).order_by(V2LeadBaseFile.uploaded_at.desc(),
                                                                     V2LeadBaseFile.id.desc()).all()


def direct(base: V2LeadBase, quotas: dict[int, int], user_id: int) -> dict[int | None, int]:
    """Reparte os leads da base que estão em Lead novo sem SDR (quantos para cada SDR), um para cada por vez, na
    ordem em que entraram na base."""
    users = {u.id for u in crm.sdr_choices()}
    left = {uid: n for uid, n in quotas.items() if uid in users and n > 0}
    if not left:
        raise crm.Refused("Diga quantos leads cada SDR recebe.")
    if sum(left.values()) > crm.MAX_DIRECT:
        raise crm.Refused(f"No máximo {crm.MAX_DIRECT} leads de uma vez.")
    leads = crm.undirected(base.id).order_by(V2Lead.id).all()
    if not leads:
        raise crm.Refused("Essa base não tem leads para direcionar: todos já são de algum SDR.")
    owners, owner_of, chosen, turn = list(left), {}, [], 0
    for lead in leads:
        if not owners:
            break
        owner = owners[turn % len(owners)]
        owner_of[lead.id] = owner
        chosen.append(lead)
        left[owner] -= 1
        if left[owner] == 0:
            owners.remove(owner)
        else:
            turn += 1
    return crm.direct_some(chosen, owner_of, user_id, f"base {base.name}")


def safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', " ", name).strip() or "base"


# ------------------------------------------------------------------ trazer do sistema atual (2.0.0-alfa.44)

LEGACY_CHUNK = 3000  # contatos por vez: cabe no tempo de uma requisição na Vercel; o resto vai no clique seguinte


def _pending(query):
    """Contatos que ainda não viraram lead: nem o contato nem o telefone estão no CRM."""
    return query.filter(~exists().where(V2Lead.contact_id == Contact.id),
                        ~exists().where(V2Lead.phone == Contact.phone))


def legacy_overview() -> list[dict]:
    """Bases do sistema atual: quantos contatos, a base de leads para onde foram trazidas e quantos faltam."""
    bases = Base.query.order_by(Base.name).all()
    totals = dict(db.session.query(Contact.base_id, func.count(Contact.id)).group_by(Contact.base_id))
    pending = dict(_pending(db.session.query(Contact.base_id, func.count(Contact.id))).group_by(Contact.base_id))
    targets = {b.legacy_base_id: b for b in V2LeadBase.query.filter(V2LeadBase.legacy_base_id.isnot(None))}
    leads = dict(db.session.query(V2Lead.lead_base_id, func.count(V2Lead.id)).filter(
        V2Lead.lead_base_id.in_([b.id for b in targets.values()] or [0])).group_by(V2Lead.lead_base_id))
    return [{"base": b, "contacts": totals.get(b.id, 0), "pending": pending.get(b.id, 0), "target": targets.get(b.id),
             "leads": leads.get(targets[b.id].id, 0) if b.id in targets else 0} for b in bases]


def _target(legacy: Base, user_id: int) -> V2LeadBase:
    """A base de leads da base do sistema atual (criada na primeira vez, com o mesmo nome, prioridade, canais e foco)."""
    base = V2LeadBase.query.filter_by(legacy_base_id=legacy.id).first()
    if base is not None:
        return base
    name, n = legacy.name[:MAX_NAME], 1
    while _name_taken(name):
        n += 1
        suffix = " (sistema atual)" if n == 2 else f" (sistema atual {n - 1})"
        name = legacy.name[:MAX_NAME - len(suffix)] + suffix
    base = V2LeadBase(name=name, description=legacy.description, origin=legacy.name[:120], category="outbound",
                      priority=legacy.priority or "B", channels=legacy.channels, is_focus=bool(legacy.is_focus),
                      focus_note=legacy.focus_note, focus_by=legacy.focus_by_id, focus_at=legacy.focus_at,
                      created_at=now_br(), created_by=user_id, legacy_base_id=legacy.id)
    db.session.add(base)
    db.session.flush()
    return base


def legacy_import(legacy_id: int, user_id: int, limit: int = LEGACY_CHUNK) -> tuple[V2LeadBase, int, int]:
    """Traz até `limit` contatos da base do sistema atual para a base de leads dela, como leads em Lead novo e sem SDR
    (como numa planilha importada). Pode ser chamado de novo: só entra o que ainda falta. Devolve (base de leads,
    trazidos agora, que ainda faltam)."""
    legacy = db.session.get(Base, legacy_id)
    if legacy is None:
        raise crm.Refused("Base do sistema atual não encontrada.")
    base = _target(legacy, user_id)
    contacts = _pending(Contact.query.filter_by(base_id=legacy.id)).order_by(Contact.id).limit(limit).all()
    now = now_br()
    created = [V2Lead(name=(c.full_name or c.first_name)[:255], phone=c.phone, email=c.email, category="outbound",
                      origin=base.lead_origin[:120], base_id=legacy.id, contact_id=c.id, lead_base_id=base.id,
                      sdr_id=None, sdr_stage="novo", sdr_stage_at=now, created_at=now, created_by=user_id,
                      updated_at=now) for c in contacts]
    db.session.add_all(created)
    db.session.flush()
    db.session.add_all([V2LeadEvent(lead_id=lead.id, at=now, user_id=user_id, kind="criado", funnel="sdr",
                                    to_stage="novo", text=f"Trazido da base {legacy.name} do sistema atual")
                        for lead in created])
    db.session.commit()
    left = _pending(Contact.query.filter_by(base_id=legacy.id)).count()
    return base, len(created), left

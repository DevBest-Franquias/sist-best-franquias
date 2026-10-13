"""Importação de bases de contatos e de planilhas de atividades."""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select

from .metrics import match_condition
from .models import Activity, ActivityUpload, Base, BaseFile, Contact, db
from .normalize import (
    format_datetime_br,
    first_name_of,
    normalize_email,
    normalize_name,
    normalize_phone,
    parse_date,
)
from .spreadsheet import (
    DATE_ALIASES,
    DATE_KEYWORDS,
    EMAIL_ALIASES,
    EMAIL_KEYWORDS,
    FIRST_NAME_ALIASES,
    FULL_NAME_ALIASES,
    LAST_NAME_ALIASES,
    PHONE_ALIASES,
    PHONE_KEYWORDS,
    Sheet,
    SpreadsheetError,
)

MAX_ERRORS_SHOWN = 50


@dataclass
class ImportReport:
    total_rows: int = 0
    imported: int = 0
    duplicates_in_file: int = 0
    already_in_base: int = 0
    emails_filled: int = 0
    errors: list[tuple[int, str]] = field(default_factory=list)
    error_count: int = 0

    def add_error(self, row_number: int, message: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS_SHOWN:
            self.errors.append((row_number, message))


@dataclass
class ActivityReport(ImportReport):
    upload_id: int | None = None
    unmatched: int = 0
    bases: list[tuple[str, int]] = field(default_factory=list)  # (nome da base, contatos atingidos)


def _describe(value) -> str:
    return "vazio" if value is None or str(value).strip() == "" else f"'{value}'"


# --------------------------------------------------------------------------- bases


def import_contacts(base: Base, sheet: Sheet, user=None) -> ImportReport:
    """Adiciona os contatos da planilha à base, aplicando tratamento e deduplicação.

    Não faz commit: quem chama decide (permite desfazer tudo se algo falhar).
    """
    phone_col = sheet.find_column(PHONE_ALIASES, PHONE_KEYWORDS)
    full_col = sheet.find_column(FULL_NAME_ALIASES)
    first_col = sheet.find_column(FIRST_NAME_ALIASES)
    last_col = sheet.find_column(LAST_NAME_ALIASES)
    email_col = sheet.find_column(EMAIL_ALIASES, EMAIL_KEYWORDS)

    missing = []
    if not phone_col:
        missing.append("telefone")
    if not full_col and not first_col:
        missing.append("nome completo")
    if missing:
        raise SpreadsheetError(
            "Coluna(s) obrigatória(s) não encontrada(s): " + ", ".join(missing)
            + ". Cabeçalhos lidos: " + ", ".join(h for h in sheet.headers if h)
        )

    report = ImportReport(total_rows=len(sheet.rows))

    existing = {}
    if base.id is not None:
        existing = {c.phone: c for c in Contact.query.filter_by(base_id=base.id)}
    new_contacts: dict[str, Contact] = {}

    for row_number, row in sheet.rows:
        raw_phone = row.get(phone_col)
        phone = normalize_phone(raw_phone)
        if not phone:
            report.add_error(row_number, f"telefone inválido ({_describe(raw_phone)})")
            continue

        if full_col:
            full_name = normalize_name(row.get(full_col))
        else:
            last_name = row.get(last_col) if last_col else None
            full_name = normalize_name(f"{row.get(first_col) or ''} {last_name or ''}")
        if not full_name:
            report.add_error(row_number, "nome vazio")
            continue
        # O primeiro nome é sempre gerado a partir do nome completo (não vem da planilha)
        first_name = first_name_of(full_name)
        email = normalize_email(row.get(email_col)) if email_col else None

        # Deduplicação por telefone dentro da mesma base
        duplicate = new_contacts.get(phone) or existing.get(phone)
        if duplicate is not None:
            if phone in new_contacts:
                report.duplicates_in_file += 1
            else:
                report.already_in_base += 1
            if email and not duplicate.email:
                duplicate.email = email
                report.emails_filled += 1
            continue

        # Limites das colunas (o Postgres recusa textos maiores; o SQLite aceitava)
        contact = Contact(full_name=full_name[:255], first_name=first_name[:120], phone=phone, email=email)
        new_contacts[phone] = contact

    for contact in new_contacts.values():
        contact.base_id = base.id
        db.session.add(contact)
    report.imported = len(new_contacts)
    # Guarda a planilha original junto da base (vai no mesmo commit da importação)
    db.session.add(BaseFile(
        base_id=base.id, filename=sheet.filename[:255], content=sheet.data, size=len(sheet.data),
        total_rows=report.total_rows, imported=report.imported, uploaded_by=user,
    ))
    return report


MAX_DESCRIPTION_LENGTH = 2000


def clean_description(text) -> str | None:
    """Descrição da base: remove espaços nas pontas; vazia vira None."""
    text = (text or "").strip()
    if len(text) > MAX_DESCRIPTION_LENGTH:
        raise SpreadsheetError(f"A descrição pode ter no máximo {MAX_DESCRIPTION_LENGTH} caracteres.")
    return text or None


def create_base(name: str, sheet: Sheet, user=None, description: str | None = None) -> tuple[Base, ImportReport]:
    name = " ".join((name or "").split())
    if not name:
        raise SpreadsheetError("Informe o nome da base.")
    if len(name) > 200:
        raise SpreadsheetError("O nome da base pode ter no máximo 200 caracteres.")
    if Base.query.filter(func.lower(Base.name) == name.lower()).first():
        raise SpreadsheetError(f"Já existe uma base chamada '{name}'.")

    base = Base(name=name, description=clean_description(description), created_by=user)
    db.session.add(base)
    db.session.flush()  # gera base.id
    report = import_contacts(base, sheet, user=user)
    if report.imported == 0:
        db.session.rollback()
        raise SpreadsheetError("Nenhum contato válido encontrado na planilha. A base não foi criada.")
    db.session.commit()
    return base, report


# ---------------------------------------------------------------------- atividades


def import_activities(channel: str, sheet: Sheet, default_date: date | None, user=None) -> ActivityReport:
    previous = ActivityUpload.query.filter_by(file_hash=sheet.file_hash, channel=channel).first()
    if previous:
        raise SpreadsheetError(
            f"Este arquivo já foi enviado para este canal em "
            f"{format_datetime_br(previous.uploaded_at)} ('{previous.filename}'). "
            "Exclua o envio anterior em 'Envios de atividade' se quiser reenviar."
        )

    phone_col = sheet.find_column(PHONE_ALIASES, PHONE_KEYWORDS)
    email_col = sheet.find_column(EMAIL_ALIASES, EMAIL_KEYWORDS)
    date_col = sheet.find_column(DATE_ALIASES, DATE_KEYWORDS)

    if not phone_col and not email_col:
        raise SpreadsheetError(
            "A planilha precisa de uma coluna de telefone (ou de e-mail). Cabeçalhos lidos: "
            + ", ".join(h for h in sheet.headers if h)
        )
    if not date_col and not default_date:
        raise SpreadsheetError(
            "Não encontrei a coluna de data na planilha. Informe a data do contato no formulário."
        )

    report = ActivityReport(total_rows=len(sheet.rows))
    upload = ActivityUpload(channel=channel, filename=sheet.filename[:255], file_hash=sheet.file_hash,
                            total_rows=report.total_rows, uploaded_by=user)
    db.session.add(upload)
    db.session.flush()

    activities = []
    for row_number, row in sheet.rows:
        phone = normalize_phone(row.get(phone_col)) if phone_col else None
        email = normalize_email(row.get(email_col)) if email_col else None
        if not phone and not email:
            raw = row.get(phone_col) if phone_col else row.get(email_col)
            report.add_error(row_number, f"telefone/e-mail inválido ({_describe(raw)})")
            continue

        contact_date = None
        if date_col:
            raw_date = row.get(date_col)
            contact_date = parse_date(raw_date)
            if contact_date is None and raw_date not in (None, ""):
                report.add_error(row_number, f"data inválida ({_describe(raw_date)})")
                continue
        contact_date = contact_date or default_date
        if contact_date is None:
            report.add_error(row_number, "data do contato vazia")
            continue

        activities.append({
            "upload_id": upload.id,
            "channel": channel,
            "phone": phone,
            "email": email,
            "contact_date": contact_date,
        })

    if not activities:
        db.session.rollback()
        raise SpreadsheetError("Nenhuma linha válida encontrada na planilha. Nada foi importado.")

    db.session.execute(Activity.__table__.insert(), activities)
    upload.valid_rows = len(activities)
    report.imported = len(activities)
    db.session.commit()
    report.upload_id = upload.id

    # Quantos contatos de cada base foram atingidos por este envio
    rows = db.session.execute(
        select(Base.name, func.count(func.distinct(Contact.id)))
        .select_from(Activity)
        .join(Contact, match_condition())
        .join(Base, Base.id == Contact.base_id)
        .where(Activity.upload_id == upload.id)
        .group_by(Base.id)
        .order_by(Base.name)
    ).all()
    report.bases = [(name, count) for name, count in rows]

    matched = db.session.scalar(
        select(func.count(func.distinct(Activity.id)))
        .select_from(Activity)
        .join(Contact, match_condition())
        .where(Activity.upload_id == upload.id)
    )
    report.unmatched = report.imported - (matched or 0)
    return report

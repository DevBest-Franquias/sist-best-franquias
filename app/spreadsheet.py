"""Leitura de planilhas (.xlsx e .csv) e detecção das colunas pelo cabeçalho."""

import csv
import hashlib
import io
from dataclasses import dataclass, field

from openpyxl import load_workbook

from .normalize import normalize_header

SUPPORTED_EXTENSIONS = (".xlsx", ".xlsm", ".csv")

# Nomes aceitos para cada coluna (já normalizados: sem acento, espaço ou pontuação).
FULL_NAME_ALIASES = [
    "nomecompleto", "nome", "name", "fullname", "nomedocliente", "nomecliente",
    "nomedocontato", "nomecontato", "cliente", "contato", "lead",
]
FIRST_NAME_ALIASES = ["primeironome", "firstname", "prenome", "primeiro"]
LAST_NAME_ALIASES = ["sobrenome", "lastname", "ultimonome"]
PHONE_ALIASES = [
    "telefoneformatado", "telefone", "celular", "whatsapp", "fone", "tel", "phone",
    "mobile", "numero", "telefone1", "celular1", "telefonecelular",
]
# Se nenhum alias exato bater, procura colunas que contenham estes termos.
PHONE_KEYWORDS = ["telefone", "celular", "whatsapp", "fone", "phone"]
EMAIL_ALIASES = ["email", "emailcontato", "mail", "correioeletronico", "enderecoemail"]
EMAIL_KEYWORDS = ["email"]
DATE_ALIASES = [
    "data", "datacontato", "datadocontato", "dataatividade", "datadaatividade",
    "dia", "date", "datahora", "dataehora",
]
DATE_KEYWORDS = ["data", "date"]


class SpreadsheetError(ValueError):
    """Erro com mensagem amigável para exibir ao usuário."""


@dataclass
class Sheet:
    filename: str
    file_hash: str
    headers: list[str]  # cabeçalhos originais
    keys: list[str]  # cabeçalhos normalizados
    rows: list[tuple[int, dict]] = field(default_factory=list)  # (nº da linha no Excel, {chave: valor})
    data: bytes = field(default=b"", repr=False)  # arquivo original, para guardar junto da base

    def find_column(self, aliases, keywords=()) -> str | None:
        for alias in aliases:
            if alias in self.keys:
                return alias
        for keyword in keywords:
            for key in self.keys:
                if keyword in key:
                    return key
        return None


def read_spreadsheet(filename: str, data: bytes) -> Sheet:
    name = (filename or "").lower()
    if not name.endswith(SUPPORTED_EXTENSIONS):
        raise SpreadsheetError("Formato não suportado. Envie um arquivo .xlsx ou .csv.")
    if not data:
        raise SpreadsheetError("O arquivo está vazio.")

    raw_rows = _read_csv(data) if name.endswith(".csv") else _read_xlsx(data)

    header_index = None
    for i, row in enumerate(raw_rows):
        if any(_is_filled(v) for v in row):
            header_index = i
            break
    if header_index is None:
        raise SpreadsheetError("Nenhum dado encontrado na planilha.")

    headers = ["" if h is None else str(h).strip() for h in raw_rows[header_index]]
    keys = [normalize_header(h) for h in headers]

    sheet = Sheet(
        filename=filename,
        file_hash=hashlib.sha256(data).hexdigest(),
        headers=headers,
        keys=keys,
        data=data,
    )
    for offset, row in enumerate(raw_rows[header_index + 1:], start=header_index + 2):
        if not any(_is_filled(v) for v in row):
            continue
        record = {}
        for key, value in zip(keys, row):
            if key and key not in record:  # em colunas repetidas vale a primeira
                record[key] = value
        sheet.rows.append((offset, record))
    if not sheet.rows:
        raise SpreadsheetError("A planilha só tem cabeçalho, sem linhas de dados.")
    return sheet


def _is_filled(value) -> bool:
    return value is not None and str(value).strip() != ""


def _read_xlsx(data: bytes) -> list[list]:
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # arquivo corrompido, .xls renomeado etc.
        raise SpreadsheetError("Não foi possível ler o arquivo Excel. Salve como .xlsx e tente novamente.") from exc
    try:
        ws = wb.worksheets[0]
        return [list(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _read_csv(data: bytes) -> list[list]:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]

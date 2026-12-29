"""Regras de tratamento de dados aplicadas a toda planilha importada.

As mesmas funções são usadas na importação de bases e no upload de atividades,
garantindo que o "join" por telefone/e-mail compare valores no mesmo formato.
"""

import re
import unicodedata
from datetime import date, datetime, timedelta

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Partículas que permanecem minúsculas ao padronizar nomes ("Maria da Silva").
NAME_PARTICLES = {"da", "das", "de", "do", "dos", "e", "di", "du", "del", "van", "von"}

DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d")


def normalize_header(value) -> str:
    """'E-mail ' -> 'email', 'Nome Completo' -> 'nomecompleto', 'Telefone 1' -> 'telefone1'."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def normalize_phone(value) -> str | None:
    """Retorna o telefone no formato DDD + número (11 dígitos, só números) ou None.

    - remove qualquer caractere que não seja dígito;
    - remove zeros à esquerda (prefixo de operadora/discagem, ex.: 011...);
    - remove o código do país 55 quando presente;
    - números com 8 dígitos (10 com DDD) recebem o 9 logo após o DDD.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        if value != value or not value.is_integer():  # NaN ou decimal
            return None
        value = int(value)
    text = str(value).strip()
    # Excel/CSV às vezes trazem "11987654321.0"
    text = re.sub(r"\.0+$", "", text)
    digits = re.sub(r"\D", "", text).lstrip("0")

    if len(digits) in (12, 13) and digits.startswith("55"):
        digits = digits[2:]
    if len(digits) == 10:
        digits = digits[:2] + "9" + digits[2:]
    if len(digits) != 11:
        return None
    # DDDs válidos não terminam em 0 (11..99) e celular sempre começa com 9.
    if digits[1] == "0" or digits[2] != "9":
        return None
    return digits


# Um telefone com DDD dentro de um texto maior; depois de um número com DDD, o seguinte pode vir sem ele.
PHONE_IN_TEXT = re.compile(r"(?<!\d)(?:\+?55[\s.-]*)?(?:\(?0?(\d{2})\)?[\s.-]*)?(9?[\s.]?\d{4}[\s.-]?\d{4})(?!\d)")


def normalize_phones(value) -> list[str]:
    """Todos os telefones de um campo: "11 98765-4321 / 21 91234-5678" são dois. Um número só segue normalize_phone."""
    single = normalize_phone(value)
    if single or not isinstance(value, str):
        return [single] if single else []
    found, area = [], None
    for part in re.split(r"[/;,|\n\\]|\s+(?:e|ou)\s+", value):
        whole = normalize_phone(part)
        numbers = [whole] if whole else []
        if not whole:
            for ddd, number in PHONE_IN_TEXT.findall(part):
                phone = normalize_phone((ddd or area or "") + number)
                if phone:
                    numbers.append(phone)
                    area = phone[:2]
        for phone in numbers:
            area = phone[:2]
            if phone not in found:
                found.append(phone)
    return found


# Horário de Brasília (sem horário de verão desde 2019). As datas são gravadas em UTC.
BRASILIA_OFFSET = timedelta(hours=-3)


def format_datetime_br(value: datetime | None) -> str:
    """Data e hora em UTC exibidas no horário de Brasília: 13/10/2026 17:50."""
    if not value:
        return "—"
    return (value + BRASILIA_OFFSET).strftime("%d/%m/%Y %H:%M")


def format_phone(phone: str | None) -> str:
    """Formatação apenas para exibição: (11) 98765-4321; com 10 dígitos (fixo), (11) 3876-4321."""
    if phone and len(phone) == 10 and phone.isdigit():
        return f"({phone[:2]}) {phone[2:6]}-{phone[6:]}"
    if not phone or len(phone) != 11:
        return phone or ""
    return f"({phone[:2]}) {phone[2:7]}-{phone[7:]}"


def normalize_email(value) -> str | None:
    """E-mail em minúsculas, sem espaços. Se a célula tiver vários, usa o primeiro."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    text = re.split(r"[;,\s]+", text)[0]
    if text.startswith("mailto:"):
        text = text[len("mailto:"):]
    return text if len(text) <= 255 and EMAIL_RE.match(text) else None


def normalize_name(value) -> str:
    """Remove espaços extras. Nomes TODO EM MAIÚSCULAS/minúsculas viram 'Título'."""
    if value is None:
        return ""
    text = " ".join(str(value).split())
    if not text:
        return ""
    if text.isupper() or text.islower():
        words = text.lower().split(" ")
        text = " ".join(
            w if (i > 0 and w in NAME_PARTICLES) else w[:1].upper() + w[1:]
            for i, w in enumerate(words)
        )
    return text


def first_name_of(full_name: str) -> str:
    return full_name.split(" ")[0] if full_name else ""


def parse_date(value) -> date | None:
    """Aceita datas do Excel, número serial do Excel e textos dd/mm/aaaa ou aaaa-mm-dd."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Número serial do Excel (dias desde 1899-12-30), faixa ~1954..2119
        if 20000 <= value <= 80000:
            return date(1899, 12, 30) + timedelta(days=int(value))
        return None
    text = str(value).strip()
    if not text:
        return None
    # Descarta o horário: "09/10/2026 14:32" ou "2026-10-09T14:32:00"
    text = re.split(r"[ T]", text)[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def normalize_username(value) -> str:
    """Converte o que foi digitado num usuário de login: 'João Silva' -> 'joao.silva'.

    Minúsculas, sem acentos, espaços viram ponto e só ficam letras, números, '.', '-' e '_'.
    """
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower().strip()
    text = re.sub(r"\s+", ".", text)
    text = re.sub(r"[^a-z0-9._-]", "", text)
    text = re.sub(r"\.{2,}", ".", text)
    return text.strip("._-")[:80]

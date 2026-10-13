from datetime import date, datetime

import pytest

from app.normalize import (
    first_name_of,
    format_phone,
    normalize_email,
    normalize_header,
    normalize_name,
    normalize_phone,
    parse_date,
)


@pytest.mark.parametrize("raw, expected", [
    ("(11) 98765-4321", "11987654321"),
    ("11 98765 4321", "11987654321"),
    ("+55 (11) 98765-4321", "11987654321"),
    ("5511987654321", "11987654321"),
    ("011987654321", "11987654321"),
    ("(21) 8765-4321", "21987654321"),  # 8 dígitos: insere o 9
    ("2187654321", "21987654321"),
    ("552187654321", "21987654321"),
    (11987654321, "11987654321"),  # célula numérica do Excel
    (11987654321.0, "11987654321"),
    ("11987654321.0", "11987654321"),
    ("55987654321", "55987654321"),  # DDD 55 (RS) não é confundido com o código do país
    ("5598765432", "55998765432"),
    ("987654321", None),  # sem DDD
    ("abc", None),
    ("", None),
    (None, None),
    ("11887654321", None),  # 11 dígitos sem o 9 após o DDD
    ("10987654321", None),  # DDD inválido
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_format_datetime_br():
    from app.normalize import format_datetime_br
    assert format_datetime_br(datetime(2026, 10, 13, 20, 50)) == "13/10/2026 17:50"
    assert format_datetime_br(datetime(2026, 10, 14, 1, 5)) == "13/10/2026 22:05"
    assert format_datetime_br(None) == "—"


def test_format_phone():
    assert format_phone("11987654321") == "(11) 98765-4321"


@pytest.mark.parametrize("raw, expected", [
    ("  Maria@Exemplo.COM ", "maria@exemplo.com"),
    ("a@b.com; c@d.com", "a@b.com"),
    ("mailto:X@Y.com", "x@y.com"),
    ("sem-arroba", None),
    ("", None),
    (None, None),
])
def test_normalize_email(raw, expected):
    assert normalize_email(raw) == expected


def test_normalize_name():
    assert normalize_name("  MARIA  DA   SILVA ") == "Maria da Silva"
    assert normalize_name("joão dos santos") == "João dos Santos"
    assert normalize_name("Ana McDonald") == "Ana McDonald"  # misto: mantém
    assert first_name_of("Maria da Silva") == "Maria"


def test_normalize_header():
    assert normalize_header("Nome Completo") == "nomecompleto"
    assert normalize_header(" E-mail ") == "email"
    assert normalize_header("Ligação") == "ligacao"


@pytest.mark.parametrize("raw, expected", [
    (datetime(2026, 10, 9, 14, 30), date(2026, 10, 9)),
    (date(2026, 10, 9), date(2026, 10, 9)),
    ("09/10/2026", date(2026, 10, 9)),
    ("09/10/2026 14:32", date(2026, 10, 9)),
    ("2026-10-09", date(2026, 10, 9)),
    ("2026-10-09T14:32:00", date(2026, 10, 9)),
    (46304, date(2026, 10, 9)),  # serial do Excel
    ("ontem", None),
    (None, None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected

"""2.0.0-alfa.168: dois telefones no mesmo campo do Pipedrive."""

import pytest

from app.models import AppSetting, PipedrivePerson, db
from app.normalize import normalize_phones

A, B = "11987654321", "21912345678"


@pytest.mark.parametrize("text, expected", [
    ("11 98765-4321 / 21 91234-5678", [A, B]),
    ("(11) 98765-4321; (21) 91234-5678", [A, B]),
    ("+55 11 98765-4321 e +55 21 91234-5678", [A, B]),
    ("5511987654321, 5521912345678", [A, B]),
    ("11987654321 21912345678", [A, B]),
    ("11 98765-4321 ou 91234-5678", [A, "11912345678"]),  # sem DDD: vale o do primeiro
    ("11 98765 4321 - 21 91234 5678", [A, B]),
    ("11 98765-4321 / 11 98765-4321", [A]),
    ("11 98765-4321 (Maria) / 21 91234-5678 (João)", [A, B]),
    ("11 98765-4321", [A]), ("1187654321", [A]), (11987654321, [A]),  # um só: como sempre
    ("98765-4321 / 91234-5678", []), ("0800 123 4567", []), ("não tem", []), ("", []), (None, []),
])
def test_separa_os_numeros(text, expected):
    assert normalize_phones(text) == expected


def _pessoa(pid, *phones):
    return {"id": pid, "name": f"P{pid}", "phone": [{"value": p} for p in phones]}


def test_pessoa_nova_entra_com_os_dois(app):
    from app.pipedrive import upsert_person

    with app.app_context():
        assert upsert_person(_pessoa(1, "11 98765-4321 / 21 91234-5678", "21912345678")).phone_list == [A, B]


def test_relê_uma_vez_quem_ja_estava_copiado(app, client, monkeypatch):
    import app.pipedrive as pd

    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    with app.app_context():
        for pid, phones in ((1, ""), (2, B), (3, A)):
            db.session.add(PipedrivePerson(id=pid, name=f"P{pid}", phones=phones, emails=""))
        db.session.commit()
    pages = {0: [_pessoa(1, "11 98765-4321 / 21 91234-5678"), _pessoa(2, B)],
             500: [_pessoa(3), _pessoa(4, "11 98765-4321 / 21 91234-5678")]}
    starts = []

    def fake_get(path, params=None, timeout=15):
        assert path == "/persons"
        starts.append(params["start"])
        return {"data": pages[params["start"]], "additional_data": {"pagination": {
            "more_items_in_collection": params["start"] == 0, "next_start": 500}}}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    with app.app_context():
        assert pd.reread_phones(0) == {"phones_fixed": 0} and not starts  # sem tempo: fica para a próxima
    assert "Conferir telefones" in client.get("/integracao").get_data(as_text=True)
    page = client.post("/integracao/telefones", follow_redirects=True).get_data(as_text=True)
    assert "1 com o telefone corrigido" in page and "Conferir telefones" not in page and starts == [0, 500]
    client.post("/integracao/telefones")
    assert starts == [0, 500]  # terminou: não relê de novo
    with app.app_context():
        # o que já se sabia não some, e pessoa que não estava copiada não entra
        assert {p.id: p.phones for p in PipedrivePerson.query} == {1: f"{A},{B}", 2: B, 3: A}
        assert AppSetting.get(pd.REREAD_KEY) == "fim"

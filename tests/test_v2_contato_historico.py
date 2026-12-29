"""2.0.0-alfa.206: contatos feitos com um lead da base, corrigidos pelo Pipedrive ou à mão."""

from datetime import date, datetime

import pytest

import app.pipedrive as pd
from app.models import (Activity, ActivityUpload, Base, Contact, PipedriveActivity, PipedriveActivityType, PipedrivePerson, db)

from .conftest import login

PHONE = "51988880001"


@pytest.fixture
def contato(app):
    with app.app_context():
        base = Base(name="Sul")
        db.session.add(base)
        db.session.flush()
        contact = Contact(base_id=base.id, full_name="Gil Sul", first_name="Gil", phone=PHONE)
        db.session.add_all([contact, PipedriveActivityType(key="call", name="Ligação", channel="ligacao"),
                            PipedriveActivityType(key="meeting", name="Reunião", channel=None)])
        db.session.commit()
        return contact.id


def _counts(app):
    with app.app_context():
        return sorted((a.channel, a.contact_date.isoformat()) for a in Activity.query.filter_by(phone=PHONE))


def _mirror(pid, phones, *ids):
    db.session.add(PipedrivePerson(id=pid, name="Gil do Pipe", phones=phones, emails=""))
    for i in ids:
        db.session.add(PipedriveActivity(id=i, person_id=pid, type="call", channel="ligacao", done=True, redial=False,
                                         subject="x", occurred_at=datetime(2026, 12, 1, 15)))
    db.session.flush()


def test_segundo_telefone_conta_na_base(app, contato):
    with app.app_context():
        _mirror(1, f"11911112222,{PHONE}", 1, 2)
        pd.sync_base_activity(db.session.get(PipedriveActivity, 1))
        # copiada antes da correção: no primeiro telefone, que não está em nenhuma base
        db.session.add(Activity(upload_id=pd._pipedrive_upload("ligacao").id, channel="ligacao", phone="11911112222",
                                contact_date=date(2026, 12, 1), pd_activity_id=2))
        db.session.commit()
    assert len(_counts(app)) == 1
    with app.app_context():
        assert pd.fix_base_phones() == 1 and pd.fix_base_phones() == 0
        db.session.commit()
    assert len(_counts(app)) == 2


def test_ligacao_escrita_no_proprio_toque_conta(app, contato):
    """A API4COM escreveu a ligação dentro do T1; o T2 é só a tarefa, com a ligação registrada à parte."""
    titles = {1: "T1 - Ligação 1_Ligação para (51) 98888-0001 atendida às 19/11/2026 10:00:00 e encerrada às 19/11/2026 10:00:56",
              2: "T2 - Ligação 2"}
    with app.app_context():
        _mirror(1, PHONE)
        for i, title in titles.items():
            pd.upsert_activity({"id": i, "subject": title, "type": "call", "person_id": 1, "owner_id": 5, "done": True,
                                "add_time": "2026-11-19 17:52:00", "note": "duração: 00:00:56"})
        db.session.commit()
        assert PipedriveActivity.query.filter(PipedriveActivity.channel.isnot(None)).count() == 0  # números do time iguais
        assert _counts(app) == [("ligacao", "2026-11-19")]
        Activity.query.delete()  # copiada antes da correção
        assert pd.fix_base_touches() == 1 and pd.fix_base_touches() == 0
        db.session.commit()
    assert _counts(app) == [("ligacao", "2026-11-19")]


def test_atualizar_do_pipedrive(app, contato, monkeypatch):
    calls = []

    def get(path, params=None, timeout=15):
        calls.append((path, (params or {}).get("term")))
        if path == "/persons/search":
            return {"data": {"items": [{"item": {"id": 7}}] if params["term"] == PHONE[-8:] else []}}
        if path == "/persons/7":
            return {"data": {"id": 7, "name": "Gil do Pipe", "phone": [{"value": "(51) 98888-0001"}]}}
        assert path == "/persons/7/activities"
        base = {"done": True, "add_time": "2025-03-02 15:00:00"}
        return {"data": [{"id": 70, "type": "call", "subject": "T1", **base}, {"id": 71, "type": "meeting", **base}]}

    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "x")
    monkeypatch.setattr(pd, "_api_get", get)
    admin, url = login(app, "admin"), f"/v2/crm/contatos/{contato}/feitos"
    assert "Nenhum contato" in admin.get(url).get_data(as_text=True)
    for _ in range(2):  # repetir não duplica
        said = admin.post(url, data={"acao": "pipedrive"}, follow_redirects=True).get_data(as_text=True)
        assert "No Pipedrive como Gil do Pipe: Ligação 1" in said and "Outras 1 concluídas" in said
        assert _counts(app) == [("ligacao", "2025-03-02")]
    with app.app_context():
        assert PipedriveActivity.query.count() == 0  # as ligações do time no 1.x não mudam

    def down(*_a, **_k):
        raise pd.PipedriveAPIError("fora")

    monkeypatch.setattr(pd, "_api_get", down)
    assert "não respondeu" in admin.post(url, data={"acao": "pipedrive"}, follow_redirects=True).get_data(as_text=True)
    assert _counts(app) == [("ligacao", "2025-03-02")]


def test_quem_nao_esta_no_pipedrive(app, contato, monkeypatch):
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "x")
    outro = {"id": 8, "name": "Outra", "phone": [{"value": "11 98888-0001"}]}  # mesmo final, outro DDD
    monkeypatch.setattr(pd, "_api_get", lambda path, params=None, timeout=15:
                        {"data": {"items": [{"item": {"id": 8}}]}} if path == "/persons/search" else {"data": outro})
    said = login(app, "admin").post(f"/v2/crm/contatos/{contato}/feitos", data={"acao": "pipedrive"},
                                    follow_redirects=True).get_data(as_text=True)
    assert "Ninguém no Pipedrive" in said and _counts(app) == []


def test_registrar_e_apagar_a_mao(app, contato):
    admin, url = login(app, "admin"), f"/v2/crm/contatos/{contato}/feitos"
    for wrong in ({"canal": "x", "data": "2026-12-01"}, {"canal": "ligacao", "data": "2999-01-01"}, {"canal": "ligacao", "data": ""},
                  {"canal": "ligacao", "data": "2026-12-01", "vezes": "99"}):
        admin.post(url, data={"acao": "adicionar", **wrong})
    assert _counts(app) == []
    admin.post(url, data={"acao": "adicionar", "canal": "whatsapp", "data": "2026-12-01", "vezes": "2"})
    assert _counts(app) == [("whatsapp", "2026-12-01")] * 2
    assert "Registrados à mão" in admin.get(url).get_data(as_text=True)
    assert "Registro à mão" not in admin.get("/atividades").get_data(as_text=True)  # não é um envio de planilha
    with app.app_context():
        upload = pd._pipedrive_upload("ligacao")
        fixed = Activity(upload_id=upload.id, channel="ligacao", phone=PHONE, contact_date=date(2026, 12, 2))
        db.session.add(fixed)
        db.session.commit()
        fixed_id, mine = fixed.id, Activity.query.filter_by(channel="whatsapp").first().id
        assert ActivityUpload.query.filter(ActivityUpload.file_hash.startswith("manual:")).count() == 1
    admin.post(url, data={"acao": "apagar", "registro": fixed_id})  # o que veio do Pipedrive não sai por aqui
    admin.post(url, data={"acao": "apagar", "registro": mine})
    assert _counts(app) == [("ligacao", "2026-12-02"), ("whatsapp", "2026-12-01")]

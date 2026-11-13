import io
import json
from datetime import date, datetime, timedelta

from openpyxl import load_workbook

from app import alerts
from app.mix import channel_mix, fuel
from app.models import (
    Activity,
    ActivityUpload,
    AppSetting,
    Base,
    ContactOutcome,
    DealStageChange,
    PipedriveDeal,
    PipedrivePerson,
    PipedrivePush,
    PipedriveUser,
    db,
)
from app.pipedrive import upsert_pipeline, upsert_stage

from .conftest import login, xlsx


def make_base(client, name, rows):
    client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(xlsx([["Nome", "Telefone"], *rows])), "b.xlsx")},
                content_type="multipart/form-data")
    return Base.query.filter_by(name=name).one().id


def add_touches(phone, channel, days_ago, count=1):
    upload = ActivityUpload.query.first() or ActivityUpload(channel="ligacao", filename="x", file_hash="x")
    db.session.add(upload)
    db.session.flush()
    for _ in range(count):
        db.session.add(Activity(upload_id=upload.id, channel=channel, phone=phone,
                                contact_date=date.today() - timedelta(days=days_ago)))


def funnel():
    upsert_pipeline({"id": 1, "name": "Pré-vendas"})
    for i, name in enumerate(["Lead novo", "Reunião agendada"], start=1):
        upsert_stage({"id": i, "pipeline_id": 1, "name": name, "order_nr": i})


def test_channel_mix_meetings_and_fuel(app, client):
    with app.app_context():
        make_base(client, "Base", [["Ana", "11911110001"], ["Bia", "11911110002"], ["Caio", "11911110003"]])
        funnel()
        add_touches("11911110001", "ligacao", 3, 8)
        add_touches("11911110001", "whatsapp", 2)
        db.session.add(PipedrivePerson(id=1, name="Ana", phones="11911110001"))
        db.session.add(PipedriveDeal(id=1, pipeline_id=1, stage_id=2, person_id=1, owner_id=7, status="open"))
        db.session.add(DealStageChange(deal_id=1, to_stage_id=2, owner_id=7, changed_at=datetime.utcnow()))
        db.session.commit()
        mix = channel_mix()
        assert mix.touches["ligacao"] == 8 and mix.touches["whatsapp"] == 1
        assert mix.meetings["whatsapp"] == 1  # último toque antes da reunião
        assert mix.dominant[0] == "ligacao"
        gas = fuel()
        assert gas.fresh == 2 and gas.new_per_day > 0 and gas.days is not None
    page = client.get("/metas").get_data(as_text=True)
    assert "Mix de canais" in page and "Combustível das bases" in page and "dependendo de um canal só" in page


def test_alerts_page_settings_and_bell(app, client, user_client):
    with app.app_context():
        make_base(client, "Base", [["Ana", "11911110001"], ["Bia", "11911110002"]])
        add_touches("11911110001", "ligacao", 1, 25)
        db.session.add(ContactOutcome(phone="11911110002", outcome="sem_perfil", user_id=1))
        db.session.commit()
    page = user_client.get("/alertas").get_data(as_text=True)
    assert "Ligação com 100% dos toques" in page
    assert "descartado(s) como sem perfil com menos de 3 tentativas" in page
    assert "Salvar limites" not in page
    user_client.post("/alertas/limites", data={k: "1" for k in alerts.DEFAULTS})
    with app.app_context():
        assert alerts.settings() == alerts.DEFAULTS
    client.post("/alertas/limites", data={**{k: str(v) for k, v in alerts.DEFAULTS.items()}, "canal_pct": "100"})
    with app.app_context():
        assert alerts.settings()["canal_pct"] == 100
    assert "Ligação com 100%" not in client.get("/alertas").get_data(as_text=True)  # limites novos recalculam
    bad = client.post("/alertas/limites", data={"canal_pct": "x"}, follow_redirects=True)
    assert "números inteiros" in bad.get_data(as_text=True)
    assert 'aria-label="Notificações' in client.get("/").get_data(as_text=True)  # sino no menu


def test_bell_dropdown_unseen_then_gone(app, client, user_client):
    with app.app_context():
        make_base(client, "Base", [["Ana", "11911110001"]])
        add_touches("11911110001", "ligacao", 1, 25)
        db.session.commit()
    assert "nav-badge" not in user_client.get("/").get_data(as_text=True)  # página não calcula alertas
    data = json.loads(user_client.get("/alertas/novos.json").data)
    keys = [a["key"] for a in data["alerts"]]
    assert any("toques" in a["title"] for a in data["alerts"])
    assert "nav-badge" in user_client.get("/").get_data(as_text=True)  # agora há alertas guardados não vistos
    user_client.post("/alertas/vistos", json={"keys": keys})
    assert json.loads(user_client.get("/alertas/novos.json").data)["alerts"] == []
    assert "nav-badge" not in user_client.get("/").get_data(as_text=True)
    assert json.loads(client.get("/alertas/novos.json").data)["alerts"]  # o admin ainda não viu


def test_push_leads_to_pipedrive(app, client, monkeypatch):
    import app.push as push
    import app.views as views
    assert views.PUSH_TO_PIPEDRIVE  # ligado: distribuição pelo sistema com etiqueta da base
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    with app.app_context():
        base_id = make_base(client, "Base", [["Ana", "11911110001"], ["Bia", "11911110002"], ["Caio", "11911110003"]])
        funnel()
        db.session.add(PipedriveUser(id=7, name="Ana SDR"))
        db.session.add(PipedrivePerson(id=50, name="Caio", phones="11911110003"))  # já está no Pipedrive
        db.session.get(Base, base_id).priority = "A"
        db.session.commit()
    calls = []

    def fake_post(path, payload, timeout=15):
        calls.append((path, payload))
        new_id = 100 + len(calls)
        if path == "/persons":
            return {"data": {"id": new_id, "name": payload["name"], "phone": payload["phone"]}}
        return {"data": {"id": new_id, "title": payload["title"], "person_id": payload["person_id"],
                         "stage_id": payload["stage_id"], "pipeline_id": 1, "user_id": payload["user_id"],
                         "status": "open", "add_time": "2026-11-04 12:00:00"}}

    puts = []

    def fake_get(path, params=None, timeout=15):
        assert path == "/dealFields"
        return {"data": [{"id": 12, "key": "label", "options": [{"id": 1, "label": "Quente", "color": "red"}]}]}

    def fake_put(path, payload, timeout=15):
        puts.append((path, payload))
        return {"data": {"id": 12, "options": [*payload["options"][:-1], {"id": 9, "label": "Base", "color": "purple"}]}}

    monkeypatch.setattr(push, "_api_post", fake_post)
    monkeypatch.setattr(push, "_api_get", fake_get)
    monkeypatch.setattr(push, "_api_put", fake_put)
    page = client.get(f"/bases/{base_id}").get_data(as_text=True)
    assert "Enviar leads para o Pipedrive" in page and "1 já estão lá" in page
    form = {"prioridade": ["A"], "quantidade": "1", "dono": "7", "etapa": "1", "confirmar": "enviar"}
    client.post(f"/bases/{base_id}/pipedrive", data={**form, "confirmar": ""})
    assert calls == []
    response = client.post(f"/bases/{base_id}/pipedrive", data=form, follow_redirects=True)
    assert "1 lead(s) enviado(s)" in response.get_data(as_text=True) and 'etiqueta &#34;Base&#34;' in response.get_data(as_text=True)
    assert [c[0] for c in calls] == ["/persons", "/deals"] and calls[0][1]["phone"][0]["value"] == "+5511911110001"
    assert calls[1][1]["label"] == [9]  # negócio com a etiqueta da base
    assert puts == [("/dealFields/12", {"options": [{"id": 1, "label": "Quente", "color": "red"},
                                                    {"label": "Base", "color": "purple"}]})]
    client.post(f"/bases/{base_id}/pipedrive", data={**form, "quantidade": "10"})
    with app.app_context():
        assert PipedrivePush.query.count() == 2  # Ana e Bia; Caio já existia
        assert PipedriveDeal.query.count() == 2 and PipedriveDeal.query.first().history_at is not None
    client.post(f"/bases/{base_id}/pipedrive", data={**form, "quantidade": "10"})
    assert len(calls) == 4  # nada novo para enviar
    assert len(puts) == 1  # a etiqueta é criada uma vez só
    login(app, "comum").post(f"/bases/{base_id}/pipedrive", data=form)
    assert len(calls) == 4


def test_push_sheet_for_pipedrive_import(app, client):
    with app.app_context():
        base_id = make_base(client, "Feira SP", [["Ana", "11911110001"], ["Bia", "11911110002"]])
        funnel()
        db.session.add(PipedriveUser(id=7, name="Ana SDR"))
        db.session.get(Base, base_id).priority = "A"
        db.session.commit()
    response = client.get(f"/bases/{base_id}/pipedrive.xlsx?prioridade=A&quantidade=10&dono=7&etapa=1")
    rows = list(load_workbook(io.BytesIO(response.data)).active.values)
    assert rows[0][4] == "Negócio - Etiqueta" and len(rows) == 3
    assert rows[1][1] == "+5511911110001" and rows[1][4] == "Feira SP" and rows[1][5] == "Ana SDR"
    assert login(app, "comum").get(f"/bases/{base_id}/pipedrive.xlsx").status_code == 302  # só admin

import io
import json
from datetime import date, datetime, timedelta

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
    PipedriveUser,
    db,
)
from app.pipedrive import upsert_pipeline, upsert_stage

from .conftest import xlsx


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
    assert "Mix de canais" in page and "Combustível das bases" in page
    # o mix segue o mês selecionado: o mês dos toques mostra a dependência de um canal
    touched = date.today() - timedelta(days=3)
    page = client.get(f"/metas?mes={touched:%Y-%m}").get_data(as_text=True)
    assert "dependendo de um canal só" in page and "o mês selecionado" in page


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


def test_nada_mais_e_enviado_ao_pipedrive(app, client):
    """2.0.0-alfa.203: o envio de leads saiu; do Pipedrive o sistema só lê."""
    import app.pipedrive as pipedrive
    with app.app_context():
        base_id = make_base(client, "Base", [["Ana", "11911110001"]])
        funnel()
        db.session.add(PipedriveUser(id=7, name="Ana SDR"))
        db.session.commit()
    page = client.get(f"/bases/{base_id}")
    assert page.status_code == 200 and "Enviar leads para o Pipedrive" not in page.get_data(as_text=True)
    assert client.post(f"/bases/{base_id}/pipedrive", data={"confirmar": "ENVIAR"}).status_code == 404
    assert client.get(f"/bases/{base_id}/pipedrive.xlsx").status_code == 404
    assert not hasattr(pipedrive, "_api_send")

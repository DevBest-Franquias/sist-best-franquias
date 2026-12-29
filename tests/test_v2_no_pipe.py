"""2.0.0-alfa.175: quem está sendo trabalhado no Pipedrive não é abordado de novo pelo BestPipe."""

from datetime import datetime

import app.pipedrive as pd
from app.goals import now_br
from app.models import (Activity, ActivityUpload, Base, Contact, PipedriveActivity, PipedriveDeal, PipedrivePerson,
                        PipedriveStage, PipedriveUser, db)
from app.v2 import base_pipeline, no_pipe, power_hour
from app.v2.models import V2Lead

from .conftest import login
from .test_v2_onboarding import _cargo

P = [f"2199999000{i}" for i in range(8)]


def _seed(app) -> int:
    """0 livre · 1 ligação pelo segundo telefone · 2 só negócio aberto · 3 negócio perdido · 4 só cadastrado lá ·
    5 reconhecido pelo e-mail · 6 atividade não concluída · 7 só e-mail enviado."""
    with app.app_context():
        base = Base(name="Assessores")
        db.session.add(base)
        db.session.flush()
        for i, phone in enumerate(P):
            db.session.add(Contact(base_id=base.id, full_name=f"Pessoa {i}", first_name="Pessoa", phone=phone,
                                   email=f"P{i}@x.com".lower()))
        db.session.add_all([PipedriveUser(id=55, name="Bruno SDR"), PipedriveStage(id=3, pipeline_id=1, name="Conectados")])
        for i in range(1, 8):
            phones = {1: f"11911112222,{P[1]}", 5: ""}.get(i, P[i])
            db.session.add(PipedrivePerson(id=i, name=f"Pipe {i}", phones=phones, emails="p5@x.com" if i == 5 else ""))
        at = datetime(2026, 12, 10, 15)
        for n, (pid, channel, done) in enumerate([(1, "ligacao", True), (5, None, True), (6, "ligacao", False),
                                                  (7, "email", True)]):
            db.session.add(PipedriveActivity(id=n + 1, person_id=pid, channel=channel, done=done, redial=False,
                                             occurred_at=at))
        db.session.add_all([PipedriveDeal(id=1, person_id=2, status="open", stage_id=3, owner_id=55),
                            PipedriveDeal(id=2, person_id=3, status="lost", stage_id=3, owner_id=55),
                            PipedriveDeal(id=3, person_id=4, status="deleted", stage_id=3, owner_id=55)])
        db.session.commit()
        return base.id


def _phones(app):
    with app.app_context():
        return {l.phone for l in V2Lead.query}


def test_criar_cards_deixa_de_fora_quem_esta_no_pipedrive(app):
    base_id = _seed(app)
    with app.app_context():
        s = base_pipeline.summary(base_id)
        assert (s["fresh"], s["again"], s["deal"]) == (4, 3, 1) and s["ddds"] == [("21", 4, 3, 1)]
    admin = login(app, "admin")
    page = admin.get(f"/v2/comercial/bases/bases/{base_id}").get_data(as_text=True)
    assert "Incluir quem já foi abordado (3)" in page and "negócio aberto no Pipedrive (1)" in page
    url = f"/v2/crm/bases-de-leads/{base_id}/pipeline"
    admin.post(url, data={"quantidade": "5", "distribuir": "nao"})
    assert _phones(app) == set()
    admin.post(url, data={"quantidade": "4", "distribuir": "nao"})
    assert _phones(app) == {P[0], P[4], P[6], P[7]}
    said = admin.post(url, data={"quantidade": "1", "distribuir": "nao"}, follow_redirects=True).get_data(as_text=True)
    assert "já foram abordados ou estão no Pipedrive" in said
    admin.post(url, data={"quantidade": "1", "distribuir": "nao", "no_pipedrive": "1"})
    assert P[2] in _phones(app)
    admin.post(url, data={"quantidade": "3", "distribuir": "nao", "ja_abordados": "1"})
    assert _phones(app) == set(P)


def test_aviso_no_cadastro_na_ficha_e_na_conferencia(app):
    with app.app_context():
        db.session.add_all([PipedriveUser(id=55, name="Bruno SDR"), PipedriveStage(id=3, pipeline_id=1, name="Conectados"),
                            PipedrivePerson(id=2, name="Tereza Pipe", phones=P[2], emails=""),
                            PipedrivePerson(id=9, name="Sem Contato", phones="", emails=""),
                            PipedriveDeal(id=1, person_id=2, status="open", stage_id=3, owner_id=55),
                            PipedriveDeal(id=2, person_id=9, status="open", stage_id=3, owner_id=55),
                            PipedriveDeal(id=3, person_id=77, status="open", stage_id=3, owner_id=55)])
        db.session.commit()
    sdr_id = _cargo(app, "sergio", "sdr")
    sdr = login(app, "sergio")
    said = sdr.post("/v2/crm/leads/novo", data={"nome": "Tereza Moura", "telefone": P[2], "voltar": "/v2/crm/funil-prospeccao"},
                    follow_redirects=True).get_data(as_text=True)
    assert "também está no Pipedrive: negócio aberto em Conectados, com Bruno SDR" in said
    with app.app_context():
        lead = V2Lead.query.one()
        assert lead.sdr_id == sdr_id
        lead.sdr_stage = "tentativa"
        db.session.commit()
        lead_id = lead.id
    assert "Também está no Pipedrive" in sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    admin = login(app, "admin")
    page = admin.get("/v2/crm/bases/pipedrive").get_data(as_text=True)
    assert "Tereza Moura" in page and "com Bruno SDR" in page and "Sem Contato" in page
    with app.app_context():
        check = no_pipe.check()
        assert (len(check.both), check.open_deals, check.unknown, len(check.no_contact)) == (1, 2, 1, 1)
        V2Lead.query.one().sdr_stage = "perdido"  # card fechado não conta
        db.session.commit()
        assert no_pipe.check().both == []
    assert sdr.get("/v2/crm/bases/pipedrive").status_code in (302, 403, 404)


def test_traz_o_cadastro_de_quem_so_tem_negocio(app, monkeypatch):
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")

    def fake_get(path, params=None, timeout=15):
        if path == "/persons/8":
            raise pd.PipedriveAPIError("Pipedrive respondeu 404 em /persons/8")
        pid = int(path.rsplit("/", 1)[1])
        return {"data": {"id": pid, "name": "Nova", "phone": [{"value": P[0]}]}}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    with app.app_context():
        db.session.add_all([PipedriveDeal(id=1, person_id=8, status="open"), PipedriveDeal(id=2, person_id=9, status="open"),
                            PipedriveDeal(id=3, person_id=10, status="deleted")])
        db.session.commit()
        assert pd.missing_people().count() == 2
        assert pd.fetch_missing_persons() == {"fetched": 1, "remaining": 0}  # a excluída lá não trava a fila
        assert no_pipe.index().find(P[0]).open_deal


def test_excluir_a_pessoa_no_pipedrive_nao_apaga_a_abordagem(app):
    with app.app_context():
        upload = ActivityUpload(channel="ligacao", filename="Pipedrive", file_hash="pipedrive:ligacao")
        db.session.add_all([upload, PipedrivePerson(id=1, name="A", phones=P[0], emails=""),
                            PipedriveActivity(id=5, person_id=1, channel="ligacao", done=True, redial=False)])
        db.session.flush()
        db.session.add(Activity(upload_id=upload.id, channel="ligacao", phone=P[0], contact_date=now_br().date(),
                                pd_activity_id=5))
        db.session.commit()
        event = pd.handle_webhook(b'{"v":1,"meta":{"action":"deleted","object":"person","id":1},"current":null,'
                                  b'"previous":{"id":1}}')
        assert event.processed and db.session.get(PipedrivePerson, 1) is None
        assert Activity.query.filter_by(phone=P[0]).count() == 1


def test_golden_hour_conta_do_dia_primeiro(app, monkeypatch):
    from app.v2.models import V2Call

    sdr_id = _cargo(app, "sergio", "sdr")
    monkeypatch.setattr(power_hour, "now_br", lambda: datetime(2027, 1, 5, 12))
    with app.app_context():
        for i, at in enumerate((datetime(2026, 12, 30, 10), datetime(2027, 1, 4, 11))):
            db.session.add(V2Call(ref=f"r{i}", user_id=sdr_id, phone=P[0], source="webphone", direction="saida",
                                  status="encerrada", answered=True, duration=60, started_at=at, created_at=at))
        db.session.add(PipedriveActivity(id=1, owner_id=55, channel="ligacao", done=True, redial=False,
                                         occurred_at=datetime(2027, 1, 4, 20)))
        db.session.commit()
        assert [(h, n) for h, n, _a, _r in power_hour.golden(None).hours] == [(11, 1)]

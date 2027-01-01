"""2.0.0-alfa.165: ligação reconhecida pelas bases e pelo Pipedrive, golden hour, Power Hour e atividades com calendário."""

import secrets
from datetime import datetime, time, timedelta

from app.goals import now_br
from app.models import Base, Contact, PipedriveActivity, PipedrivePerson, User, db
from app.normalize import BRASILIA_OFFSET
from app.v2 import power_hour
from app.v2.models import V2Call, V2Lead, V2LeadEvent, V2PowerHour

from .conftest import login
from .test_v2_onboarding import _cargo


def _call(user_id, phone, at=None, answered=False):
    at = at or now_br() - timedelta(hours=1)
    db.session.add(V2Call(ref=secrets.token_hex(16), user_id=user_id, phone=phone, source="webphone", direction="saida",
                          status="encerrada", answered=answered, duration=60 if answered else 0, started_at=at,
                          created_at=at))


def _contact(name, phone, base="Varejo"):
    found = Base.query.filter_by(name=base).first() or Base(name=base)
    db.session.add(found)
    db.session.flush()
    db.session.add(Contact(base_id=found.id, full_name=name, first_name=name.split()[0], phone=phone))


def test_ligacao_mostra_de_quem_e_e_cria_o_card(app):
    sdr_id, outro_id = _cargo(app, "sergio", "sdr"), _cargo(app, "sonia", "sdr")
    with app.app_context():
        _contact("Tereza Moura", "21988000001")
        _contact("Helio Prado", "21988000002")
        db.session.add(PipedrivePerson(id=9, name="Nadia Pipe", phones="21977770001,21977770002"))
        for phone in ("21988000001", "2188000001", "21988000002", "21977770002", "21966660000"):
            _call(sdr_id, phone)
        _call(outro_id, "21988000002")
        db.session.commit()
        call_id = V2Call.query.filter_by(phone="21988000001").one().id
    sdr = login(app, "sergio")
    page = sdr.get("/v2/crm/ligacoes?periodo=7dias").get_data(as_text=True)
    assert page.count("Tereza Moura") == 2 and "base Varejo" in page and "Nadia Pipe" in page  # com e sem o 9
    loose = page.split('id="sem-lead"')[1]
    assert "(21) 96666-0000" in loose and "Tereza" not in loose and "Nadia" not in loose
    # ligação de outra pessoa não cria card
    assert login(app, "sonia").post(f"/v2/crm/ligacoes/{call_id}/card").status_code == 404
    sdr.post(f"/v2/crm/ligacoes/{call_id}/card")
    sdr.post(f"/v2/crm/ligacoes/{call_id}/card")  # clicar de novo não duplica
    with app.app_context():
        lead = V2Lead.query.one()
        assert (lead.name, lead.origin, lead.sdr_id, lead.sdr_stage) == ("Tereza Moura", "Varejo", sdr_id, "novo")
        assert V2Call.query.filter_by(lead_id=lead.id).count() == 2
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, kind="ligacao").count() == 2


def test_telefone_corrigido_na_ficha_continua_do_lead(app):
    sdr_id = _cargo(app, "sergio", "sdr")
    with app.app_context():
        _contact("Tereza Moura", "21988000001")
        now = now_br()
        contact = Contact.query.one()
        db.session.add(V2Lead(name="Tereza Moura", phone="11955554444", contact_id=contact.id, sdr_id=sdr_id,
                              sdr_stage="tentativa", sdr_stage_at=now, created_at=now, updated_at=now))
        _call(sdr_id, "21988000001")
        db.session.commit()
    login(app, "sergio").get("/v2/crm/ligacoes")
    with app.app_context():
        assert V2Call.query.one().lead_id == V2Lead.query.one().id


def test_golden_hour_junta_o_historico_sem_contar_duas_vezes(app, monkeypatch):
    monkeypatch.setattr(power_hour, "METRICS_START", now_br() + timedelta(days=1))  # antes da virada das métricas
    sdr_id = _cargo(app, "sergio", "sdr")
    with app.app_context():
        db.session.get(User, sdr_id).pd_user_id = 55
        from app.models import PipedriveUser

        db.session.add(PipedriveUser(id=55, name="Sergio"))
        day = datetime.combine(now_br().date() - timedelta(days=3), time())
        for i in range(6):  # hoje em dia: API4COM, às 10h
            _call(sdr_id, "21966660000", day + timedelta(hours=10, minutes=i), answered=i < 3)
        for n, at in enumerate([day - timedelta(days=2) + timedelta(hours=22, minutes=5)] * 5  # antes: só no Pipedrive
                               + [day + timedelta(hours=10, minutes=30)]):  # a mesma ligação, espelhada: não conta
            db.session.add(PipedriveActivity(id=100 + n, owner_id=55, channel="ligacao", done=True, redial=False,
                                             result="atendida" if n == 0 else "nao_atendida",
                                             occurred_at=at - BRASILIA_OFFSET))
        db.session.commit()
        for who in (sdr_id, None):
            golden = power_hour.golden(who)
            assert [(h, n, a) for h, n, a, _r in golden.hours] == [(10, 6, 3), (22, 5, 1)]
            assert golden.best[0] == 10
        assert power_hour.golden(sdr_id + 99).hours == []
        # depois da virada: só as ligações daqui, a partir dela
        monkeypatch.setattr(power_hour, "METRICS_START", day + timedelta(hours=10, minutes=2))
        assert [(h, n, a) for h, n, a, _r in power_hour.golden(sdr_id).hours] == [(10, 4, 1)]


def test_power_hour_do_comeco_ao_fim(app):
    sdr_id = _cargo(app, "sergio", "sdr")
    sdr = login(app, "sergio")
    assert "Começar bloco" in sdr.get("/v2/crm/atividades").get_data(as_text=True)
    sdr.post("/v2/crm/ligacoes/power-hour")
    sdr.post("/v2/crm/ligacoes/power-hour")  # já rodando: não abre outro
    with app.app_context():
        block = V2PowerHour.query.one()
        block.started_at -= timedelta(minutes=20)
        _call(sdr_id, "21966660000", now_br() - timedelta(minutes=10), answered=True)
        _call(sdr_id, "21966660000", now_br() - timedelta(minutes=5))
        _call(sdr_id, "21966660000", now_br() - timedelta(minutes=30))  # antes do bloco
        db.session.commit()
    now = sdr.get("/v2/crm/ligacoes/power-hour").get_json()
    assert (now["calls"], now["answered"]) == (2, 1) and 2300 < now["left"] <= 2400
    page = sdr.post("/v2/crm/ligacoes/power-hour", data={"acao": "encerrar"}, follow_redirects=True).get_data(as_text=True)
    assert "2 ligações e 1 conversa." in page and "1 bloco, média de 2 ligações e 1,0 conversas" in page
    assert sdr.get("/v2/crm/ligacoes/power-hour").get_json() == {}
    # quem não tem as Ligações no perfil não usa
    _cargo(app, "carla", "consultor")
    assert login(app, "carla").post("/v2/crm/ligacoes/power-hour").status_code in (302, 403, 404)
    with app.app_context():
        assert V2PowerHour.query.count() == 1


def test_atividades_com_calendario_na_mesma_tela(app, client):
    page = client.get("/v2/crm/atividades?funcao=closer&mes=2027-01&dia=2027-01-09").get_data(as_text=True)
    assert "Próximos 7 dias" in page and "Janeiro 2027" in page and "Sábado, 09/01/2027" in page
    assert "Ver atividades como" not in page and "Começar bloco" not in page

"""2.0.0-alfa.105: a duração da reunião online é obrigatória; "Dei mole, não gravei" também na ficha."""

import pytest

from app.models import db
from app.v2.models import V2LeadEvent, V2Meeting
from tests.test_v2_ajustes_alfa101 import OUTRO, _scene, dur


def _state(app, lead_id):
    with app.app_context():
        m = V2Meeting.query.filter_by(lead_id=lead_id).one()
        return m.status, m.record_link, m.record_seconds, bool(m.no_record)


def _section(admin, lead_id):
    page = admin.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    return page.split('id="agendamento"')[1].split("</details>")[0]


@pytest.mark.parametrize("status,route", [("agendada", "resultado"), ("compareceu", "gravacao")])
def test_sem_duracao_nao_salva(app, monkeypatch, status, route):
    monkeypatch.setattr(dur, "seconds", lambda url: None)
    admin, lead_id, url = _scene(app, status=status)
    for minutes in ("", "0", "x"):
        answer = admin.post(f"{url}/{route}", data={"resultado": "compareceu", "gravacao": OUTRO, "gravacao_seg": "0",
                                                    "gravacao_min": minutes}, follow_redirects=True)
        assert "Informe quantos minutos a reunião durou." in answer.get_data(as_text=True)
        assert _state(app, lead_id) == (status, None, None, False)
    admin.post(f"{url}/{route}", data={"resultado": "compareceu", "gravacao": OUTRO, "gravacao_seg": "0", "gravacao_min": "45"})
    assert _state(app, lead_id) == ("compareceu", OUTRO, 2700, False)
    assert "sem_gravacao" not in _section(admin, lead_id)  # com o link salvo, a caixa sai


def test_link_antigo_sem_duracao_pede_os_minutos(app):
    admin, lead_id, _url = _scene(app, record_link=OUTRO)
    assert "falta informar" in _section(admin, lead_id)  # 2.0.0-alfa.194: os minutos ficam na janela do lápis
    page = admin.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    field = page.split('id="gravacao-', 1)[1].split("data-rec-min")[1].split("</label>")[0]
    assert not field.startswith(" hidden") and " required" in field and "disabled" not in field


@pytest.mark.parametrize("mode,route", [("online", "gravacao"), ("presencial", "granola")])
def test_dei_mole_na_ficha(app, mode, route):
    admin, lead_id, url = _scene(app, mode=mode)
    assert "Dei mole, não gravei" in _section(admin, lead_id)
    for _ in range(2):
        answer = admin.post(f"{url}/{route}", data={"sem_gravacao": "1"}, follow_redirects=True)
        assert "a reunião não foi gravada" in answer.get_data(as_text=True)
    assert _state(app, lead_id) == ("compareceu", None, None, True)
    assert "Reunião não gravada" in _section(admin, lead_id)
    with app.app_context():
        assert V2LeadEvent.query.filter(V2LeadEvent.text.like("Reunião de%: não gravada")).count() == 1


def test_com_link_salvo_a_caixa_nao_apaga(app):
    admin, lead_id, url = _scene(app, record_link=OUTRO, record_seconds=600)
    admin.post(f"{url}/gravacao", data={"sem_gravacao": "1"})
    assert _state(app, lead_id) == ("compareceu", OUTRO, 600, False)

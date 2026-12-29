"""2.0.0-alfa.104: "Dei mole, não gravei" registra Compareceu sem o link, na reunião online e na presencial."""

import pytest

from app.models import db
from app.v2.models import V2LeadEvent, V2Meeting
from tests.test_v2_ajustes_alfa98 import _setup


@pytest.mark.parametrize("mode,field,route", [("online", "gravacao", "gravacao"), ("presencial", "granola", "granola")])
def test_nao_gravou_dispensa_o_link(app, monkeypatch, mode, field, route):
    from app.v2 import duracao_reuniao, resumo_reuniao
    monkeypatch.setattr(duracao_reuniao, "seconds", lambda url: None)
    monkeypatch.setattr(resumo_reuniao, "fetch", lambda url: "")
    admin, lead, meeting_id = _setup(app)
    with app.app_context():
        db.session.get(V2Meeting, meeting_id).mode = mode
        db.session.commit()

    def page():
        return admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)

    def saved():
        with app.app_context():
            m = db.session.get(V2Meeting, meeting_id)
            return m.status, bool(m.no_record), m.record_link or m.granola_link

    window = page().split(f'id="resultado-{meeting_id}"')[1].split("</dialog>")[0]
    assert 'name="sem_gravacao"' in window and "Dei mole, não gravei" in window
    url = f"/v2/crm/reunioes/{meeting_id}"
    admin.post(f"{url}/resultado", data={"resultado": "compareceu"})
    assert saved() == ("agendada", False, None)  # sem marcar, o link continua obrigatório
    admin.post(f"{url}/resultado", data={"resultado": "compareceu", "sem_gravacao": "1"})
    assert saved() == ("compareceu", True, None)
    with app.app_context():
        assert V2LeadEvent.query.filter(V2LeadEvent.text.like("%Compareceu%não gravada%")).count() == 1
    html = page()
    assert "Reunião não gravada" in html and 'class="bp-meet-link" hidden' in html
    assert "data-hide-link>Cancelar</button>" in html  # 2.0.0-alfa.181: dá para desistir de informar o link
    # depois do registro, o link troca a situação
    admin.post(f"{url}/{route}", data={"sem_gravacao": "1"})
    assert saved() == ("compareceu", True, None)
    link = "https://notes.granola.ai/d/abc" if mode == "presencial" else "https://gravacao.example.com/1"
    admin.post(f"{url}/{route}", data={field: link, "gravacao_min": "45"})
    assert saved() == ("compareceu", False, link) and "Reunião não gravada" not in page()
    assert "data-hide-link" not in page()


def test_no_show_nao_marca_como_nao_gravada(app):
    admin, _lead, meeting_id = _setup(app)
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "noshow_lead", "sem_gravacao": "1"})
    with app.app_context():
        assert not db.session.get(V2Meeting, meeting_id).no_record

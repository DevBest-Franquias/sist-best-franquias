"""2.0.0-alfa.98: campo do link da reunião gravada na ficha, também para a reunião online registrada sem ele."""

from app.models import db
from app.v2.models import V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup

LINK = "https://gravacao.example.com/r"


def _set(app, meeting_id, **values):
    with app.app_context():
        meeting = db.session.get(V2Meeting, meeting_id)
        for key, value in values.items():
            setattr(meeting, key, value)
        db.session.commit()


def _record(app, meeting_id):
    with app.app_context():
        return db.session.get(V2Meeting, meeting_id).record_link


def test_link_da_gravacao_na_ficha(app):
    admin, lead, meeting_id = _setup(app)
    url, page_url = f"/v2/crm/reunioes/{meeting_id}/gravacao", f"/v2/crm/leads/{lead.id}?funil=vendas"
    section = lambda client: client.get(page_url).get_data(as_text=True).split('id="agendamento"')[1].split('id="cof"')[0]  # noqa: E731
    assert admin.post(url, data={"gravacao": LINK}).status_code == 404  # ainda agendada
    _set(app, meeting_id, status="compareceu")  # registrada antes de o link existir
    sec = section(admin)
    assert url in sec and "Link da reunião gravada" in sec
    for bad in ("", "gravacao", "http://sem-seguranca.example.com", "javascript:alert(1)"):
        admin.post(url, data={"gravacao": bad})
        assert _record(app, meeting_id) is None
    login(app, "carla").post(url, data={"gravacao": LINK, "gravacao_min": "45"})  # a closer da reunião
    assert _record(app, meeting_id) == LINK
    sec = section(admin)
    # 2.0.0-alfa.194: com o link salvo, o campo vai para a janela aberta pelo lápis
    box, dialog = sec.split("</details>")[0], f'id="gravacao-{meeting_id}"'
    assert f'href="{LINK}"' in box and 'name="gravacao"' not in box and f'data-dialog-open="gravacao-{meeting_id}"' in box
    assert "Duração da reunião: <b>45min00</b>" in box
    window = admin.get(page_url).get_data(as_text=True).split(dialog)[1].split("</dialog>")[0]
    assert url in window and f'value="{LINK}"' in window and "Salvar link" in window
    sdr_page = login(app, "sergio").get(page_url).get_data(as_text=True)  # o SDR vê a gravação, sem o lápis
    assert f'href="{LINK}"' in sdr_page and dialog not in sdr_page and "Trocar o link" not in sdr_page
    assert login(app, "sergio").post(url, data={"gravacao": LINK + "2"}).status_code in (302, 403)  # o SDR não registra
    assert _record(app, meeting_id) == LINK


def test_presencial_continua_com_o_granola(app):
    admin, lead, meeting_id = _setup(app)
    _set(app, meeting_id, status="compareceu", mode="presencial", link=None, place="Escritório Best")
    sec = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True).split('id="agendamento"')[1]
    assert f"/v2/crm/reunioes/{meeting_id}/granola" in sec and "Link do granola" in sec
    assert f"/v2/crm/reunioes/{meeting_id}/gravacao" not in sec
    assert admin.post(f"/v2/crm/reunioes/{meeting_id}/gravacao", data={"gravacao": LINK}).status_code == 404

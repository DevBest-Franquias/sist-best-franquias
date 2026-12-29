"""2.0.0-alfa.93: confirmação de presença pelo link da reunião."""

import re
from urllib.parse import unquote

from datetime import timedelta

from app.goals import now_br
from app.models import db
from app.v2 import atividades
from app.v2.migrations import _link_confirmacao
from app.v2.models import V2Activity, V2LeadEvent, V2Meeting, V2Template

from .test_v2_ajustes_alfa85 import _setup
from .test_v2_ajustes_alfa91 import _form


def _message(client, app, lead):
    with app.app_context():
        act = V2Activity.query.filter_by(lead_id=lead.id, kind="confirm", done=False, cancelled=False).one().id
        due = db.session.get(V2Activity, act).due_at
    sent = client.post(f"/v2/crm/leads/{lead.id}/whatsapp", data={"atividade": act})
    with app.app_context():  # volta a atividade ao que era, para dar para enviar de novo
        row = db.session.get(V2Activity, act)
        row.wait_from, row.due_at = None, due
        db.session.commit()
    return unquote(sent.location.split("?text=")[1])


def _path(text):
    return "/" + re.search(r"https?://[^/]+/(reuniao/[\w-]{22})", text).group(1)


def _chip(client, lead):
    page = client.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    found = re.search(r'bp-confirm is-(\w+)', page)
    return found and found.group(1)


def _box_chip(client, lead):
    """2.0.0-alfa.180: o mesmo status na seção Agendamento de reunião."""
    page = client.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    found = re.search(r'bp-confirm is-(\w+)', page.split('id="agendamento"')[1].split("</details>")[0])
    return found and found.group(1)


def test_cliente_confirma_pelo_link(app):
    admin, lead, meeting_id = _setup(app)
    text = _message(admin, app, lead)
    assert "link ao lado para confirmar e " in text and "com Carla" in text and "{{" not in text
    path = _path(text)
    assert _path(_message(admin, app, lead)) == path  # o mesmo link a cada abertura
    assert _chip(admin, lead) == _box_chip(admin, lead) == "aguardando"
    guest = app.test_client()
    page = guest.get(path)
    assert page.headers["X-Robots-Tag"] == "noindex, nofollow" and "Confirmando sua reunião" in page.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).confirmed_at is None  # abrir sem navegador (prévia) não confirma
    assert admin.post(f"{path}/confirmar").get_json()["ok"] is False  # nem o time abrindo para conferir
    assert "Você está no BestPipe" in admin.get(path).get_data(as_text=True)
    assert guest.post(f"{path}/confirmar").get_json() == {"ok": True}
    assert guest.post(f"{path}/confirmar").get_json() == {"ok": True}  # recarregar não duplica
    page = guest.get(path).get_data(as_text=True)
    assert "Reunião confirmada!" in page and "Carla" in page and "https://meet.example.com/x" in page
    assert "Sergio" not in page and lead.phone not in page
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).confirmed_at is not None
        act = V2Activity.query.filter_by(meeting_id=meeting_id, kind="confirm").one()
        assert act.done and act.result_label == "Confirmada via link"
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id,
                                        V2LeadEvent.text.like("Presença confirmada pelo potencial%")).count() == 1
    assert _chip(admin, lead) == _box_chip(admin, lead) == "confirmada"
    assert "bp-confirm is-confirmada" in admin.get("/v2/crm/atividades?funcao=closer").get_data(as_text=True)


def test_confirmacao_e_de_cada_reuniao(app):
    admin, lead, meeting_id = _setup(app)
    path = _path(_message(admin, app, lead))
    guest = app.test_client()
    guest.post(f"{path}/confirmar")
    admin.post(f"/v2/crm/reunioes/{meeting_id}/remarcar", data=_form(app))
    assert _chip(admin, lead) == "aguardando"
    assert "Esta reunião foi remarcada" in guest.get(path).get_data(as_text=True)
    assert guest.post(f"{path}/confirmar").get_json() == {"ok": False}
    assert _path(_message(admin, app, lead)) != path
    assert guest.get("/reuniao/" + "x" * 22).status_code == 404
    assert guest.post("/reuniao/" + "x" * 22 + "/confirmar").status_code == 404


def test_so_o_link_confirma(app):
    """2.0.0-alfa.162: Confirmada via link não se marca à mão; Não confirmada mantém a reunião e o link ainda vale."""
    admin, lead, meeting_id = _setup(app)
    path = _path(_message(admin, app, lead))
    with app.app_context():
        act = V2Activity.query.filter_by(lead_id=lead.id, kind="confirm").one().id
    url = f"/v2/crm/atividades/{act}/concluir"
    page = admin.get(url).get_data(as_text=True)
    options = re.findall(r'<label class="bp-ropt.*?</label>', page, re.S)
    assert [re.search("<b>(.*?)</b>", o).group(1) for o in options] == [
        "Confirmada via link", "Potencial franqueado pediu para reagendar (antes da reunião)", "Não confirmada"]
    assert [" disabled" in o for o in options] == [True, False, False] and "bp-facts" not in page
    refused = admin.post(url, data={"resultado": "confirmou"}, follow_redirects=True).get_data(as_text=True)
    assert atividades.ONLY_LINK in refused and _chip(admin, lead) == "aguardando"
    admin.post(url, data={"resultado": "nao_confirmou"})
    assert _chip(admin, lead) == "nao"
    board = admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "bp-confirm is-nao" in board
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "agendada"
    assert app.test_client().post(f"{path}/confirmar").get_json() == {"ok": True}
    assert _chip(admin, lead) == "confirmada"
    admin.post(url, data={"resultado": "nao_confirmou"})  # confirmada pelo link, não muda mais
    assert _chip(admin, lead) == "confirmada"
    with app.app_context():
        done = db.session.get(V2Activity, act)
        assert (done.result, done.result_label, done.done_by) == ("confirmou", "Confirmada via link", None)


def test_link_vai_mesmo_com_o_modelo_sem_a_variavel(app):
    admin, lead, _meeting_id = _setup(app)
    with app.app_context():
        template = V2Template.query.filter_by(key="t3").one()
        assert template.text.count(atividades.CONFIRM_VAR) == 1
        template.text = "Texto da equipe."
        template.updated_at = now_br()
        db.session.commit()
    assert _path(_message(admin, app, lead))
    with app.app_context():
        for _ in range(2):
            _link_confirmacao(db.session.connection())
        db.session.commit()
        db.session.expire_all()
        assert V2Template.query.filter_by(key="t3").one().text == "Texto da equipe." + atividades.CONFIRM_TEXT


def test_confirmacao_no_card_do_funil(app):
    """2.0.0-alfa.161: em Reunião agendada, o card dos dois funis mostra a situação da presença."""
    admin, lead, meeting_id = _setup(app)

    def cards():
        pages = [admin.get(f"/v2/crm/funil-{board}").get_data(as_text=True) for board in ("prospeccao", "vendas")]
        return [re.search(rf'data-lead="{lead.id}".*?</a>', page, re.S).group(0) for page in pages]

    def change(**values):
        with app.app_context():
            for key, value in values.items():
                setattr(db.session.get(V2Meeting, meeting_id), key, value)
            db.session.commit()

    assert all("Aguardando confirmação" in card for card in cards())
    with app.app_context():
        at = db.session.get(V2Meeting, meeting_id).starts_at
    assert all(f"{atividades.WEEKDAYS_LONG[at.weekday()]}, {at:%d/%m %H:%M}" in card for card in cards())
    change(confirmed_at=now_br())
    assert all(">Confirmada<" in card.replace("</svg>", ">") for card in cards())
    change(confirmed_at=None, starts_at=now_br() - timedelta(hours=1))
    assert all("Não confirmada" in card and "Aguardando" not in card for card in cards())

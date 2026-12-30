"""2.0.0-alfa.242: a mensagem mandada por quem não é SDR conta em Mensagens enviadas, no nome de quem mandou; e atividade não se agenda
para dia e hora que já passaram."""
from datetime import timedelta

from app.models import User, db
from app.v2 import atividades as at
from app.v2 import crm
from app.v2 import painel as pn
from app.v2.models import V2Activity, V2Lead, V2Message

from .conftest import login
from .test_v2 import add_user
from .test_v2_arrastar_funis import _new
from .test_v2_atividades import _business, _fmt


def test_mensagem_do_admin_conta_e_a_do_closer_nao(app):
    ana, caio = add_user(app, "ana", pd_role="sdr"), add_user(app, "caio", pd_role="closer")
    admin = login(app, "admin")
    lead_id = _new(app, sdr_id=ana, sdr_stage="retorno", closer_id=caio)  # em Tentativa o WhatsApp é travado
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        act = V2Activity(lead_id=lead_id, owner_id=ana, type="whatsapp", title="Mandar mensagem", due_at=crm.now_br(), created_at=crm.now_br())
        db.session.add_all([act, V2Message(user_id=caio, lead_id=lead_id, at=crm.now_br())])  # o closer, no lead dele
        db.session.commit()
        act_id, me, today = act.id, User.query.filter_by(username="admin").one().id, crm.now_br().date()
        assert lead.closer_id == caio
    answer = admin.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id}, headers={"X-Modal-Form": "1"}).get_json()
    assert answer["whatsapp"].startswith("https://wa.me/")
    with app.app_context():
        assert pn.compute({ana}, today, today).total.sent == 0  # só a SDR
        team = pn.compute({ana}, today, today, others=True)
        assert team.total.sent == 1 and set(team.by_sdr) == {me} and team.by_sdr[me].sent == 1

    def table(page):
        return page.split("<h3>Por SDR")[1].split("</table>")[0]

    page = admin.get("/v2/crm/?parte=mensagens").get_data(as_text=True)
    assert "<b>1</b> mensagem" in page and table(page).count("<tr><th scope=\"row\">") >= 3 and "sdr=" + str(me) not in table(page)
    assert table(admin.get("/v2/crm/?parte=ligacoes").get_data(as_text=True)).count("pn-who") == 1  # nas outras análises, só os SDRs
    assert "<b>0</b> mensagens" in admin.get(f"/v2/crm/?parte=mensagens&sdr={ana}").get_data(as_text=True)
    assert "<b>0</b> mensagens" in login(app, "ana").get("/v2/crm/?parte=mensagens").get_data(as_text=True)


def test_atividade_nao_se_agenda_para_tras(app):
    ana = add_user(app, "ana", pd_role="sdr")
    sdr = login(app, "ana")
    lead_id = _new(app, sdr_id=ana, sdr_stage="tentativa")
    form = {"lead": lead_id, "tipo": "ligacao", "titulo": "Ligar", "voltar": f"/v2/crm/leads/{lead_id}"}

    def acts():
        with app.app_context():
            return [(a.id, a.title, a.due_at) for a in V2Activity.query.filter_by(lead_id=lead_id)]

    past = crm.now_br().replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=1)
    page = sdr.post("/v2/crm/atividades/nova", data={**form, "quando": _fmt(past)}, follow_redirects=True).get_data(as_text=True)
    assert at.PAST in page and acts() == []
    assert 'name="quando" required min="' in page  # o calendário da ficha bloqueia
    assert 'value="" min="' in sdr.get(f"/v2/crm/atividades/nova?dia={past:%Y-%m-%d}").get_data(as_text=True)
    sdr.post("/v2/crm/atividades/nova", data={**form, "quando": _fmt(_business(1))})
    [(act_id, _t, due)] = acts()
    edit = f"/v2/crm/atividades/{act_id}/editar"
    assert at.PAST in sdr.post(edit, data={**form, "quando": _fmt(past)}, follow_redirects=True).get_data(as_text=True)
    assert acts() == [(act_id, "Ligar", due)]
    # a atrasada: corrige o texto sem trocar a data
    late = due - timedelta(days=14)
    with app.app_context():
        db.session.get(V2Activity, act_id).due_at = late
        db.session.commit()
    assert "data-from=" in sdr.get(edit).get_data(as_text=True)
    sdr.post(edit, data={**form, "titulo": "Ligar de novo", "quando": _fmt(late)})
    assert acts() == [(act_id, "Ligar de novo", late)]

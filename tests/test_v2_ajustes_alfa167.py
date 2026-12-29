"""2.0.0-alfa.167: Confirmar presença só pelo link e notificação de reunião confirmada para o SDR e o closer."""

from datetime import timedelta

from app.goals import now_br
from app.models import User, db
from app.v2 import atividades as at
from app.v2 import avisos
from app.v2.confirmacao import confirm_by_link
from app.v2.models import V2Activity, V2Lead, V2Meeting, V2Notice

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_ajustes_alfa93 import _message, _path
from .test_v2_atividades import add_user


def _confirm_id(app, lead_id):
    with app.app_context():
        return V2Activity.query.filter_by(lead_id=lead_id, kind="confirm").one().id


def test_confirmar_presenca_sem_lista_de_status(app):
    admin, lead, meeting_id = _setup(app)
    act_id = _confirm_id(app, lead.id)
    status = f"/v2/crm/atividades/{act_id}/resposta"
    assert "Enviar mensagem</button>" in admin.get(f"/v2/crm/leads/{lead.id}?funil=sdr").get_data(as_text=True)
    admin.post(f"/v2/crm/leads/{lead.id}/whatsapp", data={"atividade": act_id})
    for where in (f"/v2/crm/leads/{lead.id}?funil=sdr", "/v2/crm/atividades"):
        page = admin.get(where).get_data(as_text=True)
        assert status not in page and "Reenviar mensagem" in page and "Aguardando confirmação" in page
        assert "Enviar mensagem</button>" not in page
    admin.post(status, data={"status": "respondido"})
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        assert act.replied_at is None and at.reply_status(act) == "aguardando"
        when = db.session.get(V2Meeting, meeting_id).starts_at - timedelta(minutes=30)
        sent = act.wait_from
    # reagendar o lembrete não esquece que a mensagem já saiu
    admin.post(f"/v2/crm/atividades/{act_id}/editar", data={"tipo": "whatsapp", "titulo": "Confirmar presença na reunião",
                                                            "quando": when.strftime("%Y-%m-%dT%H:%M")})
    with app.app_context():
        assert db.session.get(V2Activity, act_id).wait_from == sent


def test_confirmou_pelo_link_avisa_sdr_e_closer(app):
    admin, lead, meeting_id = _setup(app)
    add_user(app, "sonia", pd_role="sdr")
    path = _path(_message(admin, app, lead))
    guest = app.test_client()
    for _ in range(2):  # recarregar a página não avisa de novo
        assert guest.post(f"{path}/confirmar").get_json() == {"ok": True}
    with app.app_context():
        meeting, row = db.session.get(V2Meeting, meeting_id), db.session.get(V2Lead, lead.id)
        day = meeting.starts_at
        title = (f"Reunião confirmada com {row.name} - {day:%d/%m/%Y}, {at.WEEKDAYS_LONG[day.weekday()].lower()} às "
                 f"{day:%H:%M}")
        assert {(n.user_id, n.title) for n in V2Notice.query} == {(row.sdr_id, title), (meeting.closer_id, title)}
        assert V2Notice.query.count() == 2
        act = V2Activity.query.filter_by(meeting_id=meeting_id, kind="confirm").one()
        assert act.done and act.result_label == "Confirmada via link"
        assert confirm_by_link(meeting) and V2Notice.query.count() == 2
        names = [db.session.get(User, i).username for i in (row.sdr_id, meeting.closer_id)]
    for name, funnel in zip(names, ("sdr", "vendas")):
        client = login(app, name)
        page = client.get("/v2/crm/atividades").get_data(as_text=True)
        assert "data-bell" in page and "data-bell-count>1<" in page and "confirmada com" in page
        [item] = client.get("/v2/notificacoes.json").get_json()["alerts"][:1]
        assert item["title"] == title and item["link"] == f"/v2/crm/leads/{lead.id}?funil={funnel}" and not item["read"]
        assert client.get("/v2/notificacoes/novas.json").get_json()["count"] >= 1
        client.post("/v2/notificacoes/vistas", json={"keys": [item["key"]]})
        assert client.get("/v2/notificacoes/novas.json").get_json()["items"] == []
        assert client.get("/v2/notificacoes.json").get_json()["alerts"][0]["read"]
    other = login(app, "sonia")
    assert "Reunião confirmada com" not in str(other.get("/v2/notificacoes.json").get_json())


def test_so_a_pessoa_marca_como_vista(app):
    admin, _lead, _meeting = _setup(app)
    with app.app_context():
        ids = {u.username: u.id for u in User.query}
        avisos.send("reuniao_confirmada", [ids["sergio"], ids["sergio"], None], "Teste", "/v2/")
        db.session.commit()
        assert V2Notice.query.count() == 1
        key = f"aviso:{V2Notice.query.one().id}"
    admin.post("/v2/notificacoes/vistas", json={"keys": [key]})
    login(app, "sergio")
    with app.app_context():
        assert V2Notice.query.one().seen_at is None and V2Notice.query.one().created_at <= now_br()
    assert app.test_client().get("/v2/notificacoes.json").status_code in (302, 401)

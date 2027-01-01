"""2.0.0-alfa.167: Confirmar presença só pelo link e as notificações do sino (2.0.0-alfa.271: a lista já vem com a tela)."""

import json
from datetime import timedelta
from html import unescape

import pytest

from app.goals import now_br
from app.models import User, db
from app.v2 import atividades as at
from app.v2 import avisos
from app.v2.confirmacao import confirm_by_link
from app.v2.models import V2Activity, V2Meeting, V2Notice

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


@pytest.fixture
def aviso(monkeypatch):
    """Uma notificação na lista (desde a 2.0.0-alfa.271 ela começa vazia)."""
    monkeypatch.setitem(avisos.KINDS, "teste", avisos.Kind("Aviso de teste", "Quando o teste roda.", "Quem testa", "Exemplo do teste"))


def _bell(page):
    return json.loads(unescape(page.split('data-notices="')[1].split('"')[0]))


def test_confirmou_pelo_link_sem_notificacao(app):
    """2.0.0-alfa.271: a confirmação continua valendo, mas não avisa mais no sino."""
    admin, lead, meeting_id = _setup(app)
    path = _path(_message(admin, app, lead))
    guest = app.test_client()
    for _ in range(2):
        assert guest.post(f"{path}/confirmar").get_json() == {"ok": True}
    with app.app_context():
        act = V2Activity.query.filter_by(meeting_id=meeting_id, kind="confirm").one()
        assert act.done and act.result_label == "Confirmada via link"
        assert confirm_by_link(db.session.get(V2Meeting, meeting_id)) and V2Notice.query.count() == 0


def test_sino_ja_vem_com_a_lista(app, aviso):
    admin, _lead, _meeting = _setup(app)
    add_user(app, "sonia", pd_role="sdr")
    with app.app_context():
        ids = {u.username: u.id for u in User.query}
        avisos.send("teste", [ids["sergio"]], "Primeira <b>", "/v2/")
        db.session.add(V2Notice(user_id=ids["sergio"], title="Reunião confirmada com alguém", created_at=now_br()))  # de antes
        db.session.add(V2Notice(user_id=ids["sergio"], kind="teste", title="Velha", created_at=now_br() - timedelta(days=31)))
        db.session.commit()
    client = login(app, "sergio")
    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    [item] = _bell(page)
    assert "data-bell-count>1<" in page and "Carregando" not in page.split("data-bell-body")[1][:200]
    assert item["title"] == "Primeira <b>" and item["link"] == "/v2/" and not item["read"] and item["detail"].startswith("Hoje")
    assert client.get("/v2/notificacoes/novas.json").get_json()["count"] == 1
    client.post("/v2/notificacoes/vistas", json={"keys": [item["key"]]})
    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    assert "data-bell-count" not in page and _bell(page)[0]["read"]
    assert _bell(login(app, "sonia").get("/v2/crm/atividades").get_data(as_text=True)) == []


def test_sino_nao_calcula_alertas(app, client, monkeypatch):
    """O que deixava o sino lento: recalcular os alertas da prospecção ao abrir."""
    from app import alerts
    from app.models import StoredAlert

    with app.app_context():
        db.session.add(StoredAlert(key="x", level="warn", title="Cobertura baixa", detail=""))
        db.session.commit()
    monkeypatch.setattr(alerts, "compute", lambda: pytest.fail("recalculou os alertas"))
    page = client.get("/v2/crm/atividades").get_data(as_text=True)
    assert _bell(page) == [] and "data-bell-count" not in page and "Ver alertas" not in page
    assert client.get("/v2/notificacoes/novas.json").get_json() == {"count": 0, "items": []}


def test_so_a_pessoa_marca_como_vista(app, aviso):
    admin, _lead, _meeting = _setup(app)
    with app.app_context():
        ids = {u.username: u.id for u in User.query}
        avisos.send("teste", [ids["sergio"], ids["sergio"], None], "Teste", "/v2/")
        db.session.commit()
        assert V2Notice.query.count() == 1
        key = f"aviso:{V2Notice.query.one().id}"
    admin.post("/v2/notificacoes/vistas", json={"keys": [key]})
    login(app, "sergio")
    with app.app_context():
        assert V2Notice.query.one().seen_at is None and V2Notice.query.one().created_at <= now_br()
    assert app.test_client().get("/v2/notificacoes/novas.json").status_code in (302, 401)

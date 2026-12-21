import io
import json
from datetime import date, datetime, timedelta

import pytest

import app.fila as fila_module
import app.goals as goals
from app import cadence
from app.fila import build_queue
from app.models import Activity, ActivityUpload, Base, ContactOutcome, PipedriveActivity, PipedriveUser, User, db

from .conftest import login, xlsx

TODAY = date(2026, 11, 18)


@pytest.fixture
def frozen(monkeypatch):
    now = datetime(2026, 11, 18, 18, 0)
    monkeypatch.setattr(goals, "utcnow", lambda: now)
    monkeypatch.setattr(fila_module, "today_br", lambda: TODAY)


def make_base(client, name, rows):
    client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(xlsx([["Nome", "Telefone"], *rows])), "b.xlsx")},
                content_type="multipart/form-data")
    return Base.query.filter_by(name=name).one()


def touch(phone, day, channel="ligacao"):
    upload = ActivityUpload.query.first() or ActivityUpload(channel="ligacao", filename="x", file_hash="x")
    db.session.add(upload)
    db.session.flush()
    db.session.add(Activity(upload_id=upload.id, channel=channel, phone=phone, contact_date=day))


@pytest.fixture
def bases(app, client, frozen):
    with app.app_context():
        cold = make_base(client, "Fria", [["Zeca", "11900000001"], ["Yara", "11900000002"], ["Comum", "11900000009"]])
        hot = make_base(client, "Feira", [["Ana", "11900000003"], ["Comum Feira", "11900000009"],
                                          ["Bia", "11900000004"], ["Caio", "11900000005"]])
        hot.is_focus = True
        cold.priority = "C"
        touch("11900000004", TODAY)  # Bia: tocada hoje -> sai da fila de hoje
        touch("11900000005", TODAY - timedelta(days=1))  # Caio: 1 toque ontem; 2º toque (WhatsApp) sem espera
        for i in range(2):  # Yara: 2 toques, o 3º espera 2 dias depois do último
            touch("11900000002", TODAY - timedelta(days=1))
        db.session.commit()
        return cold.id, hot.id


def test_queue_order_dedupe_and_cadence(app, bases):
    with app.app_context():
        queue = build_queue()
        names = [i.name for i in queue.items]
        # foco primeiro, nunca trabalhados antes; telefone repetido aparece uma vez só (com as duas bases)
        assert names == ["Ana", "Comum Feira", "Caio", "Zeca"]
        comum = queue.items[1]
        assert sorted(b[1] for b in comum.bases) == ["Feira", "Fria"] and comum.tier.key == "A"
        assert queue.items[2].touch.channel == "whatsapp" and queue.items[2].touch.number == 2
        assert queue.skipped_today == 1 and queue.waiting == 1  # Bia (hoje) e Yara (cadência)


def test_outcomes_callbacks_and_discard(app, client, bases):
    client.post("/fila/registrar", data={"phone": "11900000001", "outcome": "retornar", "data": "2026-11-18"})
    client.post("/fila/registrar", data={"phone": "11900000003", "outcome": "numero_invalido"})
    client.post("/fila/registrar", data={"phone": "11900000005", "outcome": "reuniao"})
    bad = client.post("/fila/registrar", data={"phone": "11900000009", "outcome": "retornar"}, follow_redirects=True)
    assert "Informe a data do retorno" in bad.get_data(as_text=True)
    with app.app_context():
        queue = build_queue()
        assert [i.name for i in queue.items] == ["Zeca", "Comum Feira"]  # retorno de hoje vai para o topo
        assert queue.items[0].callback == TODAY and queue.items[0].tier.key == "A"
        from app.priority import contact_tiers
        tiers = {t.key for t in contact_tiers(db.session.get(Base, bases[1])).values()}
        assert {"descartado", "convertido"} <= tiers
    page = client.get("/fila").get_data(as_text=True)
    assert "Retorno agendado para 18/11/2026" in page and "Fila do dia" in page and "Power Hour" in page


def test_manual_touch_counts_in_bases(app, client, bases):
    client.post("/fila/toque", data={"phone": "11900000003", "canal": "whatsapp"})
    with app.app_context():
        activity = Activity.query.filter_by(phone="11900000003").one()
        assert activity.channel == "whatsapp" and activity.contact_date == TODAY
        assert ActivityUpload.query.filter(ActivityUpload.file_hash.like("manual:%")).one().valid_rows == 1
        assert "Ana" not in [i.name for i in build_queue().items]  # tocada hoje
    assert client.post("/fila/toque", data={"phone": "000", "canal": "whatsapp"}).status_code == 400


def test_cadence_admin_only(app, client, user_client):
    user_client.post("/fila/cadencia", data={"canal": ["email"], "espera": ["0"]})
    with app.app_context():
        assert cadence.steps() == cadence.DEFAULT_STEPS
    client.post("/fila/cadencia", data={"canal": ["ligacao", "", "whatsapp"], "espera": ["0", "5", "4"]})
    with app.app_context():
        assert cadence.steps() == [("ligacao", 0), ("whatsapp", 4)] and cadence.max_attempts() == 2
    bad = client.post("/fila/cadencia", data={"canal": [""], "espera": ["0"]}, follow_redirects=True)
    assert "pelo menos um toque" in bad.get_data(as_text=True)


def test_pd_link_progress_and_login_redirect(app, client):
    with app.app_context():
        db.session.add(PipedriveUser(id=7, name="Ana SDR", email="comum@x.com"))
        user = User.query.filter_by(username="comum").one()
        user.email = "comum@x.com"
        db.session.add(PipedriveActivity(id=1, subject="x", type="call", owner_id=7, done=True, channel="ligacao",
                                         result="atendida", occurred_at=datetime.utcnow()))
        db.session.add(PipedriveActivity(id=2, subject="x", type="call", owner_id=8, done=True, channel="ligacao",
                                         result="atendida", occurred_at=datetime.utcnow()))
        db.session.commit()
        user_id = user.id
        from app.v2 import secoes

        secoes.save_access(user, "sdr", [], None)  # cargo dado em Usuários (não vem mais do vínculo com o Pipedrive)
    sdr = app.test_client()
    response = sdr.post("/login", data={"username": "comum@x.com", "password": "senha123"})
    assert response.headers["Location"].endswith("/v2/")  # o login cai na nova versão
    landing = sdr.get("/v2/")
    assert landing.headers["Location"].endswith("/v2/crm/atividades")  # SDR começa pelas atividades dele
    assert sdr.get("/v2/comercial/fila").headers["Location"].endswith("/v2/crm/atividades")  # fila: fora do perfil
    assert sdr.get("/fila").headers["Location"].endswith("/metas")
    with app.app_context():  # admin ligado ao Pipedrive usa a fila com os próprios números
        db.session.get(User, user_id).is_admin = True
        db.session.commit()
    sdr = login(app, "comum@x.com")
    since = (datetime.utcnow() - timedelta(minutes=5)).isoformat() + "Z"
    data = json.loads(sdr.get(f"/fila/progresso.json?desde={since}").data)
    assert data["calls_today"] == 1 and data["calls_in_block"] == 1  # só as dele
    assert "Pelo e-mail: Ana SDR" in client.get("/usuarios").get_data(as_text=True)
    client.post(f"/usuarios/{user_id}/pipedrive", data={"pd_user_id": "7"})
    with app.app_context():
        assert db.session.get(User, user_id).pd_user_id == 7
    login(app, "admin").get("/fila")  # admin sem vínculo vê a fila do time

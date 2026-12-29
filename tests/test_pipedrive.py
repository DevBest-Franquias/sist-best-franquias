import io
import json
from datetime import date, datetime

import pytest

from app.call_metrics import call_stats
from app.models import (
    Activity,
    ActivityUpload,
    Base,
    CallTitleRule,
    PipedriveActivity,
    PipedriveActivityType,
    PipedriveEvent,
    PipedrivePerson,
    db,
)
from app.pipedrive import classify_title, parse_duration, parse_event

from .conftest import login, xlsx

SECRET = "segredo-de-teste"


@pytest.fixture(autouse=True)
def webhook_env(monkeypatch):
    monkeypatch.setenv("PIPEDRIVE_WEBHOOK_SECRET", SECRET)
    monkeypatch.delenv("PIPEDRIVE_API_TOKEN", raising=False)


def v1_activity(activity_id=101, subject="Ligação não atendida - Ocupado", action="added", **extra):
    current = {
        "id": activity_id, "subject": subject, "type": "call", "user_id": 7, "owner_name": "Ana SDR",
        "person_id": 555, "deal_id": 9, "org_id": None, "done": True,
        "due_date": "2026-11-03", "due_time": "13:15", "duration": "00:00",
        "add_time": "2026-11-03 13:17:02", "update_time": "2026-11-03 13:17:02",
        **extra,
    }
    return {"v": 1, "event": f"{action}.activity",
            "meta": {"action": action, "object": "activity", "id": activity_id, "v": 1},
            "current": None if action == "deleted" else current,
            "previous": current if action == "deleted" else None}


def v2_activity(activity_id=202, subject="Chamada atendida", action="create", event_id="evt-1", **extra):
    data = {
        "id": activity_id, "subject": subject, "type": "call", "owner_id": "8", "person_id": "556",
        "done": True, "due_date": "2026-11-03", "due_time": {"value": "14:05", "timezone_id": None},
        "duration": {"value": "00:10:30"}, "add_time": "2026-11-03T14:16:00Z", **extra,
    }
    return {"meta": {"action": action, "entity": "activity", "entity_id": str(activity_id), "id": event_id,
                     "version": "2.0", "timestamp": "2026-11-03T14:16:01Z"},
            "data": None if action == "delete" else data, "previous": data if action == "delete" else None}


def v1_person(person_id=555, phones=("(11) 98765-4321",), name="Lead Teste"):
    current = {"id": person_id, "name": name, "phone": [{"value": p, "primary": i == 0} for i, p in enumerate(phones)],
               "email": [{"value": "Lead@Exemplo.com", "primary": True}]}
    return {"v": 1, "meta": {"action": "updated", "object": "person", "id": person_id}, "current": current,
            "previous": None}


def basic(user, password):
    import base64
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def post(client, payload, token=SECRET):
    return client.post("/webhooks/pipedrive", data=json.dumps(payload), content_type="application/json",
                       headers=basic("pipedrive", token))


# ---------------------------------------------------------------- unidade

def test_parse_helpers():
    assert parse_duration("00:02") == 120
    assert parse_duration("00:10:30") == 630
    assert parse_duration("PT1M30S") == 90
    assert parse_duration({"value": "01:00"}) == 3600
    assert parse_duration(None) is None
    event = parse_event(v1_activity(), b"x")
    assert (event.version, event.action, event.entity, event.entity_id) == ("v1", "create", "activity", 101)
    event = parse_event(v2_activity(), b"x")
    assert (event.version, event.action, event.entity, event.entity_id, event.uid) == ("v2", "create", "activity", 202, "v2:evt-1")


def test_classify_title():
    rules = [CallTitleRule(contains="não atendida", result="nao_atendida", priority=10),
             CallTitleRule(contains="atendida", result="atendida", priority=50)]
    assert classify_title("Ligação NAO atendida - Ocupado", rules) == ("nao_atendida", "Ocupado")
    assert classify_title("Ligação não atendida: caixa postal", rules) == ("nao_atendida", "Caixa postal")
    assert classify_title("Ligação não atendida", rules) == ("nao_atendida", None)
    assert classify_title("Chamada atendida (2min)", rules) == ("atendida", None)
    assert classify_title("Reunião de alinhamento", rules) == (None, None)


# ---------------------------------------------------------------- webhook

def test_webhook_requires_secret(app, monkeypatch):
    client = app.test_client()
    assert post(client, v1_activity(), token="errado").status_code == 401
    assert client.post("/webhooks/pipedrive", data="{}", content_type="application/json").status_code == 401
    # o segredo no endereço não vale (ficaria em logs e históricos)
    assert client.post(f"/webhooks/pipedrive?token={SECRET}", data=json.dumps(v1_activity()),
                       content_type="application/json").status_code == 401
    # nem como nome de usuário: só como senha
    assert client.post("/webhooks/pipedrive", data=json.dumps(v1_activity()), content_type="application/json",
                       headers=basic(SECRET, "x")).status_code == 401
    assert post(client, v1_activity()).status_code == 200
    monkeypatch.delenv("PIPEDRIVE_WEBHOOK_SECRET")
    assert post(client, v1_activity()).status_code == 503


def test_webhook_mirrors_v1_and_v2_activities(app):
    client = app.test_client()
    assert post(client, v1_activity(duration="00:02", subject="Ligação atendida")).get_json() == {"ok": True, "processed": True}
    assert post(client, v2_activity()).get_json()["processed"]
    with app.app_context():
        a1 = db.session.get(PipedriveActivity, 101)
        assert (a1.channel, a1.result, a1.reason, a1.owner_id, a1.person_id) == ("ligacao", "atendida", None, 7, 555)
        assert a1.occurred_at == datetime(2026, 11, 3, 13, 15) and a1.duration_seconds == 120
        a2 = db.session.get(PipedriveActivity, 202)
        assert (a2.result, a2.owner_id, a2.duration_seconds) == ("atendida", 8, 630)
        assert a2.occurred_at == datetime(2026, 11, 3, 14, 5)
        assert PipedriveEvent.query.count() == 2


def test_webhook_is_idempotent_updates_and_deletes(app):
    client = app.test_client()
    post(client, v2_activity())
    post(client, v2_activity())  # mesma mensagem reenviada
    post(client, v1_activity())
    post(client, v1_activity())  # mesmo corpo v1 reenviado
    with app.app_context():
        assert PipedriveEvent.query.count() == 2 and PipedriveActivity.query.count() == 2
    post(client, v1_activity(subject="Ligação atendida", action="updated"))
    with app.app_context():
        assert db.session.get(PipedriveActivity, 101).result == "atendida"
    post(client, v1_activity(action="deleted"))
    post(client, v2_activity(action="delete", event_id="evt-2"))
    with app.app_context():
        assert PipedriveActivity.query.count() == 0


def test_bad_payload_is_logged_not_failed(app):
    client = app.test_client()
    response = client.post("/webhooks/pipedrive", data="não é json", content_type="application/json",
                           headers=basic("pipedrive", SECRET))
    assert response.status_code == 200
    with app.app_context():
        event = PipedriveEvent.query.one()
        assert not event.processed and "inválida" in event.error


def test_pipedrive_calls_count_in_bases_by_phone(app, client):
    client.post("/bases/nova", data={"name": "Base A", "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Lead Teste", "11987654321"], ["Outro", "11911112222"]])), "b.xlsx")},
        content_type="multipart/form-data")
    hook = app.test_client()
    post(hook, v1_activity())  # pessoa ainda desconhecida: não liga à base
    with app.app_context():
        assert Activity.query.filter(Activity.pd_activity_id.isnot(None)).count() == 0
    post(hook, v1_person())  # chega o telefone: a atividade entra na base
    with app.app_context():
        row = Activity.query.filter_by(pd_activity_id=101).one()
        assert (row.phone, row.channel, row.contact_date) == ("11987654321", "ligacao", date(2026, 11, 3))
        from app.metrics import base_summary
        assert base_summary(Base.query.one().id).worked["ligacao"] == 1
    # "envio" automático do Pipedrive não aparece em Envios nem pode ser desfeito
    with app.app_context():
        upload_id = ActivityUpload.query.filter(ActivityUpload.file_hash.like("pipedrive:%")).one().id
    assert "Pipedrive (automático)" not in client.get("/atividades").get_data(as_text=True)
    client.post(f"/atividades/{upload_id}/excluir")
    with app.app_context():
        assert Activity.query.filter_by(pd_activity_id=101).count() == 1
    # atividade não concluída (agendada) não conta
    post(hook, v1_activity(action="updated", done=False))
    with app.app_context():
        assert Activity.query.filter_by(pd_activity_id=101).count() == 0


# ------------------------------------------------------------- telas

def test_calls_page_and_metrics(app, client):
    hook = app.test_client()
    post(hook, v1_activity(101))
    post(hook, v1_activity(102, subject="Ligação atendida", due_time="13:40", duration="00:05"))
    post(hook, v1_activity(103, subject="Ligação não atendida - Caixa postal", due_time="17:00"))
    post(hook, v1_activity(104, subject="Reunião marcada", type="meeting"))  # não é ligação
    with app.app_context():
        stats = call_stats(date(2026, 11, 3), date(2026, 11, 3))
        assert (stats.total, stats.answered, stats.not_answered, stats.talk_seconds) == (3, 1, 2, 300)
        assert dict(stats.reasons) == {"Ocupado": 1, "Caixa postal": 1}
        assert [(h, t, a) for h, t, a, _ in stats.by_hour] == [(10, 2, 1), (14, 1, 0)]  # horário de Brasília
        assert stats.by_sdr[0].name == "Ana SDR"
    page = client.get("/ligacoes?periodo=custom&de=2026-11-03&ate=2026-11-03").get_data(as_text=True)
    assert "Ligações por dia" in page and "Ana SDR" in page and "Caixa postal" in page
    csv_body = client.get("/ligacoes/exportar.csv?periodo=custom&de=2026-11-03&ate=2026-11-03").get_data(as_text=True)
    assert csv_body.count("\n") == 4 and "Não atendida;Ocupado" in csv_body
    assert login(app, "comum").get("/ligacoes").status_code == 200


def test_integration_page_rules_and_types(app, client):
    hook = app.test_client()
    post(hook, v1_activity(101, subject="Ligação sem sucesso - Fora de área", type="ligacao_api4com"))
    page = client.get("/integracao").get_data(as_text=True)
    assert "Ligação sem sucesso - Fora de área" in page and "/webhooks/pipedrive" in page
    assert SECRET not in page  # o segredo nunca aparece na tela
    with app.app_context():
        activity = db.session.get(PipedriveActivity, 101)
        assert (activity.channel, activity.result) == ("ligacao", "sem_classificacao")  # tipo com "ligacao" = ligação
    client.post("/integracao/regras", data={"contains": "sem sucesso", "result": "nao_atendida", "priority": "5"})
    with app.app_context():
        activity = db.session.get(PipedriveActivity, 101)
        assert (activity.result, activity.reason) == ("nao_atendida", "Fora de área")
    client.post("/integracao/tipos", data={"channel_ligacao_api4com": ""})  # ignorar o tipo
    with app.app_context():
        assert db.session.get(PipedriveActivityType, "ligacao_api4com").channel is None
        # título não bate mais em regra de ligação? bate ("sem sucesso"), então continua ligação
        assert db.session.get(PipedriveActivity, 101).channel == "ligacao"
    assert login(app, "comum").get("/integracao").status_code == 302  # só admin


def test_cron_requires_secret(app, monkeypatch):
    client = app.test_client()
    assert client.get("/tarefas/pipedrive").status_code == 401
    monkeypatch.setenv("CRON_SECRET", "cron-123")
    assert client.get("/tarefas/pipedrive", headers={"Authorization": "Bearer errado"}).status_code == 401
    response = client.get("/tarefas/pipedrive", headers={"Authorization": "Bearer cron-123"})
    assert response.status_code == 502 and "PIPEDRIVE_API_TOKEN" in response.get_json()["error"]


def test_import_history_and_phones_via_api(app, client, monkeypatch):
    import app.pipedrive as pd
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    pages = {
        0: {"data": [v1_activity(301)["current"], v1_activity(302, subject="Ligação atendida", due_time="15:00")["current"]],
            "additional_data": {"pagination": {"more_items_in_collection": True, "next_start": 2}}},
        2: {"data": [v1_activity(303, person_id=777)["current"]],
            "additional_data": {"pagination": {"more_items_in_collection": False}}},
    }
    calls = []

    def fake_get(path, params=None, timeout=15):
        calls.append(path)
        if path == "/users":
            return {"data": [{"id": 7, "name": "Ana SDR", "email": "ana@x.com"}]}
        if path == "/activityTypes":
            return {"data": [{"key_string": "call", "name": "Ligação"}, {"key_string": "meeting", "name": "Reunião"}]}
        if path == "/activities":
            return pages[params["start"]]
        if path == "/persons":
            return {"data": []}
        if path.startswith("/persons/"):
            pid = int(path.rsplit("/", 1)[1])
            return {"data": {"id": pid, "name": f"P{pid}", "phone": [{"value": f"1198765{pid:04d}"}]}}
        raise AssertionError(path)

    monkeypatch.setattr(pd, "_api_get", fake_get)
    response = client.post("/integracao/importar", data={"days": "30"}, follow_redirects=True)
    assert "3 atividade(s)" in response.get_data(as_text=True)
    with app.app_context():
        assert PipedriveActivity.query.count() == 3
        assert db.session.get(PipedriveActivityType, "call").name == "Ligação"
    client.post("/integracao/importar", data={"days": "30"})  # repetir não duplica
    with app.app_context():
        assert PipedriveActivity.query.count() == 3
    client.post("/integracao/telefones")
    with app.app_context():
        assert {p.id for p in PipedrivePerson.query} == {555, 777}
        assert Activity.query.filter(Activity.pd_activity_id.isnot(None)).count() == 3


def test_webhook_url_uses_https_on_vercel(monkeypatch, tmp_path):
    from app import create_app
    from app.models import User
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'v.db'}")
    app = create_app({"WTF_CSRF_ENABLED": False, "SESSION_COOKIE_SECURE": False})
    with app.app_context():
        u = User(username="a@x.com", email="a@x.com", name="A", is_admin=True)
        u.set_password("senha123")
        db.session.add(u)
        db.session.commit()
    client = app.test_client()
    headers = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "prospeccao.vercel.app"}
    client.post("/login", data={"username": "a@x.com", "password": "senha123"}, headers=headers)
    # o endereço antigo abre a tela na nova versão (sistema atual desligado, como em produção)
    assert client.get("/integracao", headers=headers).headers["Location"] == "/v2/configuracoes/integracao"
    page = client.get("/v2/configuracoes/integracao", headers=headers).get_data(as_text=True)
    assert "https://prospeccao.vercel.app/webhooks/pipedrive" in page and SECRET not in page


def test_undo_sync_by_period_and_all(app, client):
    client.post("/bases/nova", data={"name": "Base A", "file": (io.BytesIO(xlsx([
        ["Nome", "Telefone"], ["Lead Teste", "11987654321"]])), "b.xlsx")}, content_type="multipart/form-data")
    hook = app.test_client()
    post(hook, v1_person())
    post(hook, v1_activity(101, due_date="2026-11-03"))
    post(hook, v1_activity(102, due_date="2026-10-15"))
    post(hook, v1_activity(103, due_date="2026-09-01"))
    page = client.get("/integracao").get_data(as_text=True)
    assert "Período espelhado" in page and "Desfazer sincronização" in page

    # sem confirmação, nada acontece
    client.post("/integracao/limpar", data={"mode": "periodo", "de": "2026-10-01", "ate": "2026-11-03", "confirm": ""})
    with app.app_context():
        assert PipedriveActivity.query.count() == 3

    client.post("/integracao/limpar", data={"mode": "periodo", "de": "2026-10-01", "ate": "2026-11-03", "confirm": "apagar"})
    with app.app_context():
        assert [a.id for a in PipedriveActivity.query] == [103]
        assert Activity.query.filter(Activity.pd_activity_id.isnot(None)).count() == 1
        assert PipedrivePerson.query.count() == 1  # pessoas ficam ao apagar um período

    client.post("/integracao/regras", data={"contains": "sem sucesso", "result": "nao_atendida"})
    client.post("/integracao/limpar", data={"mode": "tudo", "confirm": "APAGAR", "clear_log": "1"})
    with app.app_context():
        assert PipedriveActivity.query.count() == 0 and PipedrivePerson.query.count() == 0
        assert PipedriveEvent.query.count() == 0
        assert Activity.query.filter(Activity.pd_activity_id.isnot(None)).count() == 0
        assert ActivityUpload.query.filter(ActivityUpload.file_hash.like("pipedrive:%")).count() == 0
        assert CallTitleRule.query.filter_by(contains="sem sucesso").count() == 1  # configuração fica
        from app.metrics import base_summary
        assert base_summary(Base.query.one().id).worked["ligacao"] == 0

    # o webhook continua funcionando depois de apagar
    post(hook, v1_activity(104))
    with app.app_context():
        assert PipedriveActivity.query.count() == 1
    # usuário comum não pode
    login(app, "comum").post("/integracao/limpar", data={"mode": "tudo", "confirm": "APAGAR"})
    with app.app_context():
        assert PipedriveActivity.query.count() == 1

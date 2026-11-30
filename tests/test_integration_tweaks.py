from datetime import timedelta

from app.models import AppSetting, CallTitleRule, PipedriveActivity, PipedriveEvent, db, utcnow
from app.pipedrive import DEFAULT_TITLE_RULES, classify_title

from .test_pipedrive import post, v1_activity, webhook_env  # noqa: F401 (fixture com o segredo do webhook)


class Rule:
    def __init__(self, contains, result, priority):
        self.contains, self.result, self.priority = contains, result, priority


RULES = [Rule(*r) for r in DEFAULT_TITLE_RULES]


def test_titles_with_negation_and_punctuation():
    assert classify_title("NÃO ATENDIDA", RULES) == ("nao_atendida", None)
    assert classify_title("Chamada não-atendida - Ocupado", RULES) == ("nao_atendida", "Ocupado")
    assert classify_title("Não  atendida", RULES)[0] == "nao_atendida"
    assert classify_title("Chamada NÃO foi atendida (caixa postal)", RULES) == ("nao_atendida", "Caixa postal")
    assert classify_title("Ligação atendida", RULES) == ("atendida", None)


def test_fix_title_reading(app, client):
    hook = app.test_client()
    post(hook, v1_activity(101, subject="Ligação concluída com sucesso"))
    post(hook, v1_activity(102, subject="Ligação concluída com sucesso", due_time="14:00"))
    with app.app_context():
        assert {a.result for a in PipedriveActivity.query} == {"sem_classificacao"}
    page = client.get("/integracao").get_data(as_text=True)
    assert "Lido como" in page and "Como configurar" in page

    response = client.post("/integracao/titulos/corrigir", data={"subject": "Ligação concluída com sucesso",
                                                                 "result": "atendida"}, follow_redirects=True)
    assert "agora é lido como Atendida" in response.get_data(as_text=True)
    client.post("/integracao/titulos/corrigir", data={"subject": "Ligação concluída com sucesso",
                                                      "result": "nao_atendida"})
    with app.app_context():
        assert CallTitleRule.query.filter_by(contains="Ligação concluída com sucesso").count() == 1
        assert {a.result for a in PipedriveActivity.query} == {"nao_atendida"}
    client.post("/integracao/titulos/corrigir", data={"subject": "x", "result": "talvez"})
    with app.app_context():
        assert CallTitleRule.query.filter_by(contains="x").count() == 0


def test_import_history_modes(app, client, monkeypatch):
    import app.pipedrive as pd
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    seen = []

    def fake_get(path, params=None, timeout=15):
        if path == "/activities":
            seen.append((params["start_date"], params["end_date"]))
        return {"data": []}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    client.post("/integracao/importar", data={"modo": "periodo", "de": "2026-10-20", "ate": "2026-10-01"})
    assert seen[-1] == ("2026-10-01", "2026-10-21")  # no Pipedrive a data final não entra
    response = client.post("/integracao/importar", data={"modo": "tudo"}, follow_redirects=True)
    assert seen[-1][0] == "2000-01-01" and "todo o histórico" in response.get_data(as_text=True)
    client.post("/integracao/importar", data={"modo": "dias", "days": "7"})
    assert len(seen) == 3
    bad = client.post("/integracao/importar", data={"modo": "periodo", "de": ""}, follow_redirects=True)
    assert "Informe as datas" in bad.get_data(as_text=True) and len(seen) == 3


def test_sync_status_badge(app, client):
    assert "Pipedrive: nenhuma mensagem ainda" in client.get("/ligacoes").get_data(as_text=True)
    post(app.test_client(), v1_activity(101))
    for page in ("/", "/ligacoes", "/metas", "/pipeline", "/integracao"):
        html = client.get(page).get_data(as_text=True)
        assert "Pipedrive: última mensagem" in html and "is-fresh" in html, page
    with app.app_context():
        event = PipedriveEvent.query.one()
        event.received_at = utcnow() - timedelta(hours=30)
        AppSetting.put("pipedrive.ultima_conferencia", utcnow().isoformat(timespec="seconds"))
        db.session.commit()
    html = client.get("/ligacoes").get_data(as_text=True)
    assert "há 30 h" in html and "is-stale" in html and "conferência diária" in html


def test_no_badge_without_integration(app, client, monkeypatch):
    monkeypatch.delenv("PIPEDRIVE_WEBHOOK_SECRET")
    assert "sync-status" not in client.get("/").get_data(as_text=True)

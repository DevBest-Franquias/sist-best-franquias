from datetime import datetime, timedelta

from app import create_app
from app.models import AppSetting, PipedriveActivity, PipedriveActivityType, PipedrivePerson, PipedriveUser, db
from app.pipedrive import raw_duration, read_duration
from app.touches import touch_stats

from .test_pipedrive import post, v1_activity, webhook_env  # noqa: F401 (fixture com o segredo do webhook)

DAY = datetime(2026, 11, 3)


def test_duration_formats_and_note(app, client):
    assert read_duration(raw_duration({"duration": "02:35"}), "hhmm") == 9300
    assert read_duration(raw_duration({"duration": "02:35"}), "mmss") == 155
    assert read_duration(raw_duration({"duration": "00:30", "note": "<p>Duração: 00:01:23</p>"}), "hhmm") == 83
    hook = app.test_client()
    post(hook, v1_activity(101, subject="Ligação atendida", duration="02:35"))
    with app.app_context():
        assert db.session.get(PipedriveActivity, 101).duration_seconds == 9300
    page = client.get("/integracao").get_data(as_text=True)
    assert "Duração das ligações" in page and "02:35" in page
    client.post("/integracao/duracao", data={"formato": "mmss"})
    with app.app_context():
        assert db.session.get(PipedriveActivity, 101).duration_seconds == 155
        activity = db.session.get(PipedriveActivity, 101)
        activity.duration_raw = None  # ligação antiga, de antes de guardar o valor original
        activity.duration_seconds = 9300
        db.session.commit()
    client.post("/integracao/duracao", data={"formato": "mmss"})
    with app.app_context():
        assert db.session.get(PipedriveActivity, 101).duration_seconds == 155


def test_touches_are_markers_and_get_results(app, client):
    hook = app.test_client()
    # pessoa 555: T1 -> ligação não atendida -> T2 -> ligação atendida
    post(hook, v1_activity(1, subject="T1", due_date="2026-11-03", due_time="12:00"))
    post(hook, v1_activity(2, subject="Ligação não atendida - Ocupado", due_date="2026-11-03", due_time="12:05"))
    post(hook, v1_activity(3, subject="T2 - retorno", due_date="2026-11-04", due_time="12:00"))
    post(hook, v1_activity(4, subject="Ligação atendida", due_date="2026-11-04", due_time="12:10"))
    # outra pessoa: T1 sem ligação
    post(hook, v1_activity(5, subject="T1", person_id=777, due_date="2026-11-03", due_time="13:00"))
    with app.app_context():
        t1 = db.session.get(PipedriveActivity, 1)
        assert t1.touch_number == 1 and t1.channel is None and t1.result is None  # não é ligação
        stats = touch_stats(DAY.date(), DAY.date() + timedelta(days=2))
        rows = {r.number: r for r in stats.rows}
        assert (rows[1].total, rows[1].with_call, rows[1].answered, rows[1].advanced) == (2, 1, 0, 1)
        assert (rows[2].total, rows[2].with_call, rows[2].answered) == (1, 1, 1)
    page = client.get("/ligacoes?periodo=custom&de=2026-11-03&ate=2026-11-05").get_data(as_text=True)
    assert "Toques da cadência" in page and "<td class=\"num\">2</td>" in page.replace("\n", "") or "T1" in page
    client.post("/integracao/toques", data={"prefixo": ""})  # desliga
    with app.app_context():
        assert db.session.get(PipedriveActivity, 1).touch_number is None
        assert db.session.get(PipedriveActivity, 1).channel == "ligacao"


def test_meeting_activity_type(app, client):
    hook = app.test_client()
    post(hook, v1_activity(9, subject="Reunião de apresentação", type="meeting"))
    client.post("/integracao/tipos", data={"channel_meeting": "reuniao", "channel_call": "ligacao"})
    with app.app_context():
        assert db.session.get(PipedriveActivityType, "meeting").channel == "reuniao"
        activity = db.session.get(PipedriveActivity, 9)
        assert activity.channel == "reuniao" and activity.result is None
        from app.priority import _deal_signals
        assert _deal_signals()[555].converted
    assert "Reunião</option>" in client.get("/integracao").get_data(as_text=True)


def test_sdr_today_and_check(app, client, monkeypatch):
    import app.integrations as integrations
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    now = datetime.utcnow()
    with app.app_context():
        db.session.add(PipedriveUser(id=9, name="Mikael"))
        db.session.commit()
    page = client.get("/integracao").get_data(as_text=True)
    assert "Hoje por SDR" in page and "Mikael" in page

    def fake_get(path, params=None, timeout=15):
        assert params["user_id"] == 9
        return {"data": [{**v1_activity(70, user_id=9)["current"], "due_date": now.strftime("%Y-%m-%d"),
                          "due_time": now.strftime("%H:%M")}]}

    monkeypatch.setattr(integrations, "_api_get", fake_get)
    response = client.post("/integracao/sdr/9/conferir", follow_redirects=True).get_data(as_text=True)
    assert "1 não tinham chegado pelo webhook" in response
    with app.app_context():
        assert db.session.get(PipedriveActivity, 70).owner_id == 9


def test_init_db_skips_schema_check_when_unchanged(tmp_path, monkeypatch):
    from sqlalchemy import event
    url = f"sqlite:///{tmp_path / 'a.db'}"
    create_app({"SQLALCHEMY_DATABASE_URI": url, "TESTING": True})  # primeira vez: cria tudo
    statements = []
    original = __import__("sqlalchemy").engine.Engine
    app = None

    def count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(original, "before_cursor_execute", count)
    try:
        app = create_app({"SQLALCHEMY_DATABASE_URI": url, "TESTING": True})
    finally:
        event.remove(original, "before_cursor_execute", count)
    assert not any(s.lstrip().upper().startswith(("CREATE", "PRAGMA", "ALTER")) for s in statements)
    assert len(statements) <= 4  # versão do esquema + garantir admin
    with app.app_context():
        assert AppSetting.get("schema.versao")


def test_rule_not_a_call(app, client):
    hook = app.test_client()
    post(hook, v1_activity(31, subject="Enviar mensagem"))
    post(hook, v1_activity(32, subject="Ligação atendida"))
    with app.app_context():
        assert db.session.get(PipedriveActivity, 31).channel == "ligacao"  # tipo call: contava como ligação
    response = client.post("/integracao/regras", data={"contains": "enviar mensagem", "result": "ignorar"},
                           follow_redirects=True)
    assert "Não é ligação" in response.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(PipedriveActivity, 31).channel is None
        assert db.session.get(PipedriveActivity, 32).result == "atendida"


def test_seconds_from_note(app, client):
    hook = app.test_client()
    post(hook, v1_activity(41, subject="Ligação atendida", duration="00:02",
                           note="<p>Chamada atendida. Duração da chamada: 2m 35s</p>"))
    post(hook, v1_activity(42, subject="Ligação atendida", duration="00:02", note="Gravação: link"))
    with app.app_context():
        assert db.session.get(PipedriveActivity, 41).duration_seconds == 155
        assert db.session.get(PipedriveActivity, 42).duration_seconds == 120  # sem segundos no Pipedrive
    page = client.get("/integracao").get_data(as_text=True)
    assert "1 ligação(ões) com duração lida da nota" in page and "Duração da chamada: 2m 35s" in page


def test_webhook_without_note_keeps_seconds_and_fetches_note(app, monkeypatch):
    import app.pipedrive as pd
    hook = app.test_client()
    post(hook, v1_activity(51, subject="Ligação atendida", duration="00:02", note="Duração: 00:02:35"))
    # alteração vinda sem nota (como no webhook v2): não pode zerar os segundos
    payload = v1_activity(51, subject="Ligação atendida", duration="00:02", action="updated")
    payload["current"].pop("note", None)
    payload["meta"]["timestamp"] = "outra"
    post(hook, payload)
    with app.app_context():
        assert db.session.get(PipedriveActivity, 51).duration_seconds == 155

    # ligação atendida chegando sem nota: busca a atividade completa pela API
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    fetched = []

    def fake_get(path, params=None, timeout=15):
        fetched.append(path)
        if path.startswith("/activities/"):
            return {"data": {**v1_activity(52, subject="Ligação atendida", duration="00:01")["current"],
                             "note": "Duração da chamada: 1m 07s"}}
        return {"data": None}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    payload = v1_activity(52, subject="Ligação atendida", duration="00:01")
    payload["current"].pop("note", None)
    post(hook, payload)
    with app.app_context():
        assert "/activities/52" in fetched
        assert db.session.get(PipedriveActivity, 52).duration_seconds == 67


def test_bulk_titles_only_touch_those_titles(app, client):
    hook = app.test_client()
    post(hook, v1_activity(61, subject="Chamada"))
    post(hook, v1_activity(62, subject="Chamada efetuada"))
    post(hook, v1_activity(63, subject="CAIXA POSTAL"))
    page = client.get("/integracao").get_data(as_text=True)
    assert "Salvar títulos" in page and "Seguir as regras" in page
    form = {"titulo_1": "Chamada", "atual_1": "", "leitura_1": "ignorar",
            "titulo_2": "CAIXA POSTAL", "atual_2": "", "leitura_2": "nao_atendida",
            "titulo_3": "Chamada efetuada", "atual_3": "", "leitura_3": ""}
    response = client.post("/integracao/titulos/massa", data=form, follow_redirects=True).get_data(as_text=True)
    assert "2 título(s) salvos" in response
    with app.app_context():
        assert db.session.get(PipedriveActivity, 61).channel is None  # "Chamada" exato: não é ligação
        assert db.session.get(PipedriveActivity, 62).channel == "ligacao"  # só contém "Chamada": não muda
        assert db.session.get(PipedriveActivity, 63).result == "nao_atendida"
    # desfazer a correção volta a seguir as regras
    client.post("/integracao/titulos/massa", data={"titulo_1": "Chamada", "atual_1": "ignorar", "leitura_1": ""})
    with app.app_context():
        assert db.session.get(PipedriveActivity, 61).result == "sem_classificacao"


def test_purge_old_events(app, client):
    from app.models import PipedriveEvent
    from app.pipedrive import purge_old_events
    from app.models import utcnow
    hook = app.test_client()
    post(hook, v1_activity(71))
    post(hook, v1_activity(72))
    with app.app_context():
        old = PipedriveEvent.query.order_by(PipedriveEvent.id).first()
        old.received_at = utcnow() - timedelta(days=90)
        db.session.add(PipedriveEvent(uid="erro-velho", payload="{}", processed=False, error="x",
                                      received_at=utcnow() - timedelta(days=90)))
        db.session.commit()
        assert purge_old_events() == 1  # só a processada e antiga
        assert PipedriveEvent.query.count() == 2
        assert PipedriveActivity.query.count() == 2  # o espelho não muda
    client.post("/integracao/log", data={"dias": "0"})
    with app.app_context():
        assert purge_old_events() == 0


def test_unclassified_breakdown_and_tabs(app, client):
    from app.integrations import unclassified_breakdown
    with app.app_context():
        db.session.add(PipedriveUser(id=7, name="Ana"))
        for i in range(5):
            db.session.add(PipedriveActivity(id=500 + i, subject="Ligar", type="call", owner_id=7, done=True,
                                             channel="ligacao", result="sem_classificacao", occurred_at=DAY))
        for i in range(2):
            db.session.add(PipedriveActivity(id=600 + i, subject="Chamada encerrada", type="call", owner_id=7,
                                             done=True, channel="ligacao", result="sem_classificacao",
                                             duration_seconds=40, occurred_at=DAY))
        db.session.add(PipedriveActivity(id=700, subject="Ligação atendida", type="call", owner_id=7, done=True,
                                         channel="ligacao", result="atendida", occurred_at=DAY))
        db.session.commit()
        data = unclassified_breakdown()
        assert (data["total"], data["calls"], data["manual"], data["phone"]) == (7, 8, 5, 2)
        assert [(r["subject"], r["count"], r["cause"]) for r in data["rows"]] == [
            ("Ligar", 5, "manual"), ("Chamada encerrada", 2, "telefonia")]
        assert data["owners"] == [{"id": 7, "name": "Ana", "count": 7}]
    page = client.get("/integracao").get_data(as_text=True)
    assert 'data-tab="ligacoes"' in page and 'id="sem-classificacao"' in page and "Criada à mão" in page
    response = client.post("/integracao/titulos/massa", data={
        "voltar": "sem-classificacao", "titulo_1": "Ligar", "atual_1": "", "leitura_1": "ignorar"})
    assert response.headers["Location"].endswith("#sem-classificacao")
    with app.app_context():
        assert unclassified_breakdown()["total"] == 2
        assert db.session.get(PipedriveActivity, 500).channel is None  # saiu das ligações


def test_answered_by_duration(app, client):
    hook = app.test_client()
    # motivo explícito no título vale mais que a duração (caixa postal longa não é conversa)
    post(hook, v1_activity(801, subject="Ligação não atendida - Ocupado", duration="00:01"))
    post(hook, v1_activity(802, subject="Ligação não atendida - Caixa postal", note="Duração: 00:01:15"))
    # sem motivo no título: a duração com segundos decide
    post(hook, v1_activity(803, subject="Ligação não atendida", note="Duração: 00:01:30"))
    # campo do Pipedrive em minutos inteiros: "00:01" pode ser poucos segundos arredondados, não promove
    post(hook, v1_activity(804, subject="Ligação não atendida", duration="00:01"))
    post(hook, v1_activity(805, subject="Ligação não atendida", duration="00:03"))
    with app.app_context():
        get = lambda i: db.session.get(PipedriveActivity, i)  # noqa: E731
        assert (get(801).result, get(801).reason) == ("nao_atendida", "Ocupado")
        assert (get(802).result, get(802).reason) == ("nao_atendida", "Caixa postal")
        assert get(803).result == "atendida"
        assert get(804).result == "nao_atendida"
        assert get(805).result == "atendida"
    client.post("/integracao/atendida", data={"segundos": "0"})  # desligado: vale só o título
    with app.app_context():
        assert db.session.get(PipedriveActivity, 803).result == "nao_atendida"
    client.post("/integracao/atendida", data={"segundos": "60"})
    with app.app_context():
        assert db.session.get(PipedriveActivity, 803).result == "atendida"
    assert "Conta como atendida a partir de" in client.get("/integracao").get_data(as_text=True)


def test_short_answered_call_is_not_answered(app, client):
    hook = app.test_client()
    post(hook, v1_activity(811, subject="Ligação atendida", duration="00:00", note="<p>Duração: 00:00:05</p>"))
    post(hook, v1_activity(812, subject="Ligação atendida", duration="00:02"))  # 2 min
    post(hook, v1_activity(813, subject="Ligação atendida", duration=""))  # sem duração: vale o título
    with app.app_context():
        short = db.session.get(PipedriveActivity, 811)
        assert (short.duration_seconds, short.result) == (5, "nao_atendida")
        assert short.reason == "Atendida por menos de 1 min"  # sem os segundos: um motivo só no relatório
        assert db.session.get(PipedriveActivity, 812).result == "atendida"
        assert db.session.get(PipedriveActivity, 813).result == "atendida"
    client.post("/integracao/atendida", data={"segundos": "0"})  # desligado: vale só o título
    with app.app_context():
        assert db.session.get(PipedriveActivity, 811).result == "atendida"


def test_title_models(app, client):
    from app.integrations import title_table, unclassified_breakdown
    from app.pipedrive import model_label, title_model
    assert title_model("Ligar para Ana Souza 2", "Ana Souza") == "ligar para {pessoa} {n}"
    assert title_model("Ligar para João - 12/11", "João da Silva") == "ligar para {pessoa} {n}"
    assert model_label("ligar para {pessoa} {n}") == "ligar para [pessoa] #"
    with app.app_context():
        for pid, name in [(1, "Ana Souza"), (2, "João da Silva")]:
            db.session.add(PipedrivePerson(id=pid, name=name))
        for i, (subject, pid) in enumerate([("Ligar para Ana Souza", 1), ("Ligar para João", 2),
                                            ("Ligar para João", 2)]):
            db.session.add(PipedriveActivity(id=900 + i, subject=subject, type="call", owner_id=7, person_id=pid,
                                             done=True, channel="ligacao", result="sem_classificacao",
                                             occurred_at=datetime.utcnow()))
        db.session.commit()
        rows = unclassified_breakdown()["rows"]
        assert [(r["label"], r["count"], r["variations"], r["key"]) for r in rows] == [
            ("ligar para [pessoa]", 3, 2, "ligar para {pessoa}")]
        assert title_table()[0]["label"] == "ligar para [pessoa]"
    client.post("/integracao/titulos/massa", data={"titulo_1": "ligar para {pessoa}", "atual_1": "",
                                                   "leitura_1": "ignorar"})
    with app.app_context():
        assert {a.channel for a in PipedriveActivity.query.filter(PipedriveActivity.id >= 900)} == {None}
        assert unclassified_breakdown()["total"] == 0


def test_last_message_by_entity(app, client):
    from app.integrations import last_by_entity
    hook = app.test_client()
    post(hook, v1_activity(901))
    with app.app_context():
        rows = {r["key"]: r for r in last_by_entity()}
        assert rows["activity"]["today"] == 1 and not rows["activity"]["stale"]
        assert rows["deal"]["last"] is None and rows["deal"]["stale"]  # nenhum negócio chegou
    page = client.get("/integracao").get_data(as_text=True)
    assert "Webhooks do Pipedrive" in page and "Parado?" in page


def test_webhook_refused_is_shown(app, client, webhook_env):
    import base64
    import json as _json
    hook = app.test_client()
    body = _json.dumps(v1_activity(950))

    def send(user, password):
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        return hook.post("/webhooks/pipedrive", data=body, content_type="application/json",
                         headers={"Authorization": f"Basic {token}"})

    assert send("pipedrive", "errada").status_code == 401
    page = client.get("/integracao").get_data(as_text=True)
    assert "request-failed (401)" in page and "senha HTTP diferente" in page
    assert "chegou uma senha de 6 caractere(s)" in page and "errada" not in page
    from .test_pipedrive import SECRET
    assert send("qualquer", f"{SECRET} ").status_code == 200  # espaço sobrando na senha não derruba


def test_bad_duration_does_not_break_page(app, client):
    from app.pipedrive import read_duration
    assert read_duration("nota:x") is None and read_duration("nota:5") is None
    assert read_duration("nota:01:23") == 83


def test_short_call_reasons_grouped():
    from app.call_metrics import NO_REASON, reason_label
    assert reason_label("Atendida por menos de 1 min (5s)") == "Atendida por menos de 1 min"
    assert reason_label("Atendida por menos de 1 min (17s)") == "Atendida por menos de 1 min"
    assert reason_label("Pelo seguinte motivo: Cancelada") == "Cancelada"
    assert reason_label(None) == NO_REASON


def test_reason_prefix_removed(app):
    from app.call_metrics import reason_label
    from app.pipedrive import classify_title, clean_reason
    from app.models import CallTitleRule
    assert clean_reason("Pelo seguinte motivo: Cancelada") == "Cancelada"
    assert clean_reason("pelo seguinte motivo - número inválido") == "Número inválido"
    assert clean_reason("Ocupado") == "Ocupado"
    assert reason_label("Pelo seguinte motivo: Cancelada") == "Cancelada"
    rules = [CallTitleRule(contains="não atendida", result="nao_atendida", priority=10)]
    assert classify_title("Ligação não atendida. Pelo seguinte motivo: Cancelada", rules) == ("nao_atendida", "Cancelada")


def test_calls_screen_shows_only_sdrs_by_default(app, client):
    hook = app.test_client()
    post(hook, v1_activity(960, subject="Ligação atendida", user_id=7))
    post(hook, v1_activity(961, subject="Ligação atendida", user_id=99))
    with app.app_context():
        db.session.merge(PipedriveUser(id=7, name="Ana SDR"))
        db.session.merge(PipedriveUser(id=99, name="Carla Closer", role="closer"))
        db.session.commit()
    period = "periodo=custom&de=2026-11-01&ate=2026-11-05"
    page = client.get(f"/ligacoes?{period}").get_data(as_text=True)
    assert "Ana SDR" in page and "Carla Closer" not in page and "Incluir closers e outros" in page
    everyone = client.get(f"/ligacoes?{period}&todos=1").get_data(as_text=True)
    assert "Carla Closer" in everyone
    csv = client.get(f"/ligacoes/exportar.csv?{period}").get_data(as_text=True)
    assert "Carla Closer" not in csv

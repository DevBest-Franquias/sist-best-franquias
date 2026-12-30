"""Ligações pela API4COM: conexão de cada pessoa, botão Ligar, aviso de fim, ligações do Webphone, números e quem vê o
quê. A API4COM é simulada: nenhum teste sai para a rede."""

import json
from datetime import timedelta

import pytest

from app.goals import now_br
from app.models import User, db
from app.v2 import migrations, secoes
from app.v2 import telefonia as tel
from app.v2.models import V2Activity, V2Call, V2CallUser, V2Lead, V2LeadEvent, V2UserAccess

from .conftest import login
from .test_v2 import add_user
from .test_v2_onboarding import _cargo

TOKEN = "Tok" + "a1B2" * 14
AUDIO = "https://listener.api4com.com/files/listen/abc.mp3"


class Fake:
    """API4COM de mentira: guarda o que foi pedido e devolve o que o teste mandar."""

    def __init__(self):
        self.asked, self.errors, self.rows, self.ramal = [], {}, [], "1012"

    def __call__(self, method, path, token, *, params=None, payload=None, timeout=15):
        self.asked.append((method, path, token, params, payload))
        if (method, path) in self.errors:
            raise tel.ApiError(self.errors[method, path])
        if path == "/users/me":
            return {"email": "sdr@empresa.com", "name": "Sdr"}
        if (method, path) == ("GET", "/integrations"):
            if params["filter[where][gateway]"] == "sippulse":
                return [{"id": 1, "gateway": "sippulse", "metadata": {"username": self.ramal, "domain": "e.api4com.com",
                                                                     "password": "SENHA-SIP"}}] if self.ramal else []
            return []
        if (method, path) == ("PATCH", "/integrations"):
            return {"id": 77}
        if (method, path) == ("POST", "/calls"):
            return {"status": "200", "id": f"api-{len(self.asked)}"}
        if path == "/calls":
            return {"data": self.rows, "meta": {"currentPage": 1}}
        return {}

    def sent(self, method, path):
        return [a for a in self.asked if a[:2] == (method, path)]


@pytest.fixture
def api(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(tel, "request_api", fake)
    return fake


def _lead(app, name, phone, sdr_id):
    with app.app_context():
        now = now_br()
        lead = V2Lead(name=name, phone=phone, category="outbound", sdr_stage="tentativa", sdr_stage_at=now,
                      sdr_id=sdr_id, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.flush()
        act = V2Activity(lead_id=lead.id, owner_id=sdr_id, type="ligacao", title="T1", due_at=now, created_at=now)
        db.session.add(act)
        db.session.commit()
        return lead.id, act.id


@pytest.fixture
def cena(app, api):
    ids = {n: _cargo(app, n, "sdr") for n in ("sdr1", "sdr2")}
    lead, act = _lead(app, "Paula Lima", "21987654321", ids["sdr1"])
    sdr = login(app, "sdr1")
    answer = sdr.post("/v2/crm/ligacoes/conectar", data={"token": TOKEN}, follow_redirects=True)
    assert "ramal 1012" in answer.get_data(as_text=True)
    hook = api.sent("PATCH", "/integrations")[0][4]["metadata"]["webhookUrl"]
    return {**ids, "lead": lead, "act": act, "sdr": sdr, "outro": login(app, "sdr2"),
            "hook": "/webhooks/" + hook.split("/webhooks/")[1], "hook_url": hook}


def _dial(cena):
    return cena["sdr"].post(f"/v2/crm/leads/{cena['lead']}/ligar", data={"atividade": cena["act"]})


def _ref(api):
    return api.sent("POST", "/calls")[-1][4]["metadata"]["callRef"]


def _notice(ref, event="channel-hangup", **more):
    return {"eventType": event, "id": "uuid-1", "duration": 269, "hangupCause": "NORMAL_CLEARING", "recordUrl": AUDIO,
            "metadata": {"gateway": "bestpipe", "callRef": ref}, **more}


def _row(id_, to="+5521987654321", minutes=30, **more):
    at = now_br() + timedelta(hours=3) - timedelta(minutes=minutes)  # a lista vem em UTC
    return {"id": id_, "from": "1012", "to": to, "duration": 65, "hangup_cause": "NORMAL_CLEARING",
            "started_at": at.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "ended_at": (at + timedelta(seconds=70)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "record_url": AUDIO,
            "metadata": {}, **more}


def test_connect_keeps_the_token_secret(app, api, cena):
    with app.app_context():
        link = db.session.get(V2CallUser, cena["sdr1"])
        assert link.extension == "1012" and link.integration_id == "77"
        assert TOKEN not in link.token_enc and tel._token(link) == TOKEN
        assert cena["hook"].rsplit("/", 1)[1] not in link.hook_hash  # só o hash da chave fica no banco
    assert cena["hook_url"].startswith("https://")
    page = cena["sdr"].get("/v2/crm/ligacoes").get_data(as_text=True)
    assert TOKEN not in page and "SENHA-SIP" not in page
    # o mesmo ramal não serve para duas pessoas
    cena["outro"].post("/v2/crm/ligacoes/conectar", data={"token": TOKEN})
    api.errors["GET", "/users/me"] = 401
    bad = cena["outro"].post("/v2/crm/ligacoes/conectar", data={"token": TOKEN}, follow_redirects=True)
    assert "não aceitou esse token" in bad.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2CallUser, cena["sdr2"]) is None


def test_call_is_registered_by_itself(app, api, cena, client):
    answer = _dial(cena).get_json()
    assert answer["status"] == "chamando" and not answer["ended"] and answer["lead"] == "Paula Lima"
    sent = api.sent("POST", "/calls")[0][4]
    assert (sent["extension"], sent["caller"], sent["called"]) == ("1012", "1012", "+5521987654321")
    assert set(sent["metadata"]) == {"gateway", "callRef"}  # nada do lead sai daqui
    hook = client.application.test_client()
    assert hook.post(cena["hook"], json=_notice(_ref(api), "channel-answer")).status_code == 200
    assert cena["sdr"].get(answer["url"]).get_json()["status"] == "falando"
    for _ in range(2):  # aviso repetido não conta duas vezes
        assert hook.post(cena["hook"], json=_notice(_ref(api))).status_code == 200
    hook.post(cena["hook"], json=_notice(_ref(api), "channel-answer"))  # fora de ordem: não reabre
    state = cena["sdr"].get(answer["url"]).get_json()
    assert (state["ended"], state["label"], state["clock"]) == (True, "Atendida", "4min29")
    assert f"/atividades/{cena['act']}/" in state["finish"]
    with app.app_context():
        events = V2LeadEvent.query.filter_by(lead_id=cena["lead"], kind="ligacao").all()
        assert [e.text for e in events] == ["Ligação · Atendida · 4min29"]
        assert not db.session.get(V2Activity, cena["act"]).done  # quem diz o resultado da conversa é o SDR
    page = cena["sdr"].get("/v2/crm/ligacoes").get_data(as_text=True)  # 2.0.0-alfa.95: a seção saiu da ficha do lead
    assert "Ouvir gravação" in page and "listener.api4com.com" not in page
    audio = cena["sdr"].get(f"/v2/crm/ligacoes/{answer['id']}/gravacao")
    assert audio.headers["Location"] == AUDIO and audio.headers["Cache-Control"] == "no-store"
    assert cena["outro"].get(f"/v2/crm/ligacoes/{answer['id']}/gravacao").status_code == 404
    assert cena["outro"].get(answer["url"]).status_code == 404
    assert client.get(f"/v2/crm/ligacoes/{answer['id']}/gravacao").status_code == 302


def test_webhook_only_accepts_the_owner_of_the_address(app, api, cena):
    call = _dial(cena).get_json()
    hook = app.test_client()
    assert hook.post("/webhooks/api4com/chave-errada", json=_notice(_ref(api))).status_code == 404
    for body in (_notice("outro-ref"), {"metadata": None}, [], "texto", {"metadata": {"callRef": {"a": 1}}}):
        assert hook.post(cena["hook"], json=body).status_code == 200
    assert cena["sdr"].get(call["url"]).get_json()["status"] == "chamando"
    hook.post(cena["hook"], json=_notice(_ref(api), recordUrl="https://api4com.com.golpe.com/a.mp3", duration="x"))
    with app.app_context():
        done = V2Call.query.one()
        assert (done.record_url, done.duration, done.answered, done.cause) == (None, 0, False, "NO_ANSWER")


@pytest.mark.parametrize("code, text", [(424, "O Webphone não atendeu"), (401, "não vale mais"), (429, "último minuto"),
                                        (503, "fora do ar"), (422, "telefone do lead")])
def test_refused_calls_say_what_to_do(app, api, cena, code, text):
    api.errors["POST", "/calls"] = code
    answer = _dial(cena)
    assert answer.status_code == 409 and text in answer.get_json()["error"]
    with app.app_context():
        assert V2Call.query.one().status == "falhou" and not tel.of_lead(db.session.get(V2Lead, cena["lead"]))
        assert db.session.get(V2CallUser, cena["sdr1"]).active is (code != 401)


def test_no_answer_from_the_api_is_not_a_failure(app, api, cena):
    api.errors["POST", "/calls"] = 0  # pode ter ligado: fica à espera do aviso
    assert _dial(cena).status_code == 200
    assert _dial(cena).status_code == 409  # e um segundo clique não liga de novo
    assert len(api.sent("POST", "/calls")) == 1


def test_who_can_call(app, api, cena):
    assert cena["outro"].post(f"/v2/crm/leads/{cena['lead']}/ligar").status_code == 404
    lead2, _act = _lead(app, "Outro Lead", "21911112222", cena["sdr2"])
    refused = cena["outro"].post(f"/v2/crm/leads/{lead2}/ligar")
    assert refused.status_code == 409 and "Conecte" in refused.get_json()["error"]
    # sem conexão o botão continua abrindo o discador do aparelho
    assert "data-dial=" not in cena["outro"].get(f"/v2/crm/leads/{lead2}").get_data(as_text=True)
    assert "data-dial=" in cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)


def test_sdr_calls_own_lead_even_if_the_activity_is_from_someone_else(app, api, cena):
    lead, act = _lead(app, "Rita Souza", "21933334444", cena["sdr1"])
    with app.app_context():
        db.session.get(V2Activity, act).owner_id = cena["sdr2"]
        db.session.commit()
    page = cena["sdr"].get(f"/v2/crm/leads/{lead}").get_data(as_text=True)
    # 2.0.0-alfa.147: a atividade de outra pessoa não aparece na ficha; se ele já ligou por ela, volta até o resultado
    assert f'data-dial-act="{act}"' not in page and "Você não tem atividade aberta neste lead" in page
    assert "Registrar resultado" not in page
    done = {"resultado": "nao_con:caixa"}
    cena["sdr"].post(f"/v2/crm/atividades/{act}/concluir", data=done)  # ainda não ligou: recusado
    with app.app_context():
        assert not db.session.get(V2Activity, act).done
    call = cena["sdr"].post(f"/v2/crm/leads/{lead}/ligar", data={"atividade": act})
    assert call.status_code == 200
    cena["sdr"].post(cena["hook"], json=_notice(_ref(api)))
    state = cena["sdr"].get(call.get_json()["url"]).get_json()
    assert state["ended"] and f"/v2/crm/atividades/{act}/concluir" in state["finish"]  # quem ligou registra (alfa.123)
    assert "Registrar resultado" in cena["sdr"].get(f"/v2/crm/leads/{lead}").get_data(as_text=True)
    cena["sdr"].post(f"/v2/crm/atividades/{act}/concluir", data=done)
    with app.app_context():
        saved = db.session.get(V2Activity, act)
        assert saved.done and saved.result == "nao_con" and saved.result_label == "Não conectada · caixa postal"
    assert cena["outro"].get(f"/v2/crm/leads/{lead}").status_code == 404


def _card(cena):
    """O card da atividade concluída e a linha da ligação, nos registros da ficha."""
    page = cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)
    assert "listener.api4com.com" not in page
    items = page.split('id="registros"')[1].split("<li ")
    return next(i for i in items if "bp-tcard" in i), next((i for i in items if "Ligação · Atendida" in i), "")


def _finish_act(app, cena):
    with app.app_context():
        act = db.session.get(V2Activity, cena["act"])
        act.done, act.done_at, act.done_by, act.result_label = True, now_br(), cena["sdr1"], "Conectada"
        db.session.commit()


def test_done_activity_shows_the_call(app, api, cena):
    answer = _dial(cena).get_json()
    cena["sdr"].post(cena["hook"], json=_notice(_ref(api), recordUrl=None))  # a gravação ainda não está pronta
    _finish_act(app, cena)
    card, line = _card(cena)
    assert "Atendida · <b>4min29</b>" in card and "Ouvir gravação" not in card + line
    assert "Gravação carregando" in card and "Gravação carregando" in line
    with app.app_context():
        call_ref = db.session.get(V2Call, answer["id"]).ref
    api.rows = [_row("uuid-1", minutes=1, metadata={"callRef": call_ref})]  # a busca seguinte traz
    cena["sdr"].post("/v2/crm/ligacoes/sincronizar", data={"agora": "1"})
    card, line = _card(cena)
    link = f'href="/v2/crm/ligacoes/{answer["id"]}/gravacao" target="_blank"'
    assert link in card and link in line and "4min29" in card


def test_webphone_call_enters_the_activity_done_after_it(app, api, cena):
    _finish_act(app, cena)  # concluída antes de a ligação chegar da lista
    api.rows = [_row("w1", minutes=0.05)]
    with app.app_context():
        act = db.session.get(V2Activity, cena["act"])
        act.done_at = act.done_at + timedelta(seconds=30)
        db.session.commit()
        same_day = act.done_at.date() == (now_br() - timedelta(seconds=3)).date()
    cena["sdr"].post("/v2/crm/ligacoes/sincronizar", data={"agora": "1"})
    assert ("1min05" in _card(cena)[0]) == same_day
    with app.app_context():  # a de outra pessoa não entra na atividade dela
        V2Call.query.update({"user_id": cena["sdr2"]})
        db.session.commit()
    assert "1min05" not in _card(cena)[0]


def test_webphone_calls_come_from_the_list(app, api, cena):
    answer = _dial(cena).get_json()
    api.rows = [_row("w1"), _row("w2", to="+552133334444", duration=0, hangup_cause="USER_BUSY"),
                _row("w3", minutes=5, ended_at=None),  # ainda em andamento
                _row("w4", **{"from": "9999"}),  # outro ramal
                _row("w5", to="1013"),  # entre ramais
                {"id": "w6"}, "lixo",
                _row("w7", **{"from": "21987654321", "to": "1012"}),  # recebida
                _row("w8", metadata={"callRef": _ref(api)})]  # a do botão, cujo aviso não chegou
    assert cena["sdr"].post("/v2/crm/ligacoes/sincronizar").get_json() == {"new": 3}
    assert cena["sdr"].post("/v2/crm/ligacoes/sincronizar").get_json() == {"new": 0}
    assert len(api.sent("GET", "/calls")) == 1  # no máximo uma busca a cada 5 minutos
    assert cena["sdr"].post("/v2/crm/ligacoes/sincronizar", data={"agora": "1"}).get_json() == {"new": 0}
    assert cena["sdr"].get(answer["url"]).get_json()["label"] == "Atendida"
    with app.app_context():
        calls = {c.api_id: c for c in V2Call.query.all()}
        assert calls["w1"].lead_id == cena["lead"] and calls["w1"].source == "webphone"
        assert abs(calls["w1"].started_at - (now_br() - timedelta(minutes=30))) < timedelta(minutes=2)  # Brasília
        assert calls["w2"].phone == "2133334444"  # fixo não ganha o 9
        assert calls["w2"].lead_id is None and calls["w7"].direction == "entrada" and len(calls) == 4
        row = tel.numbers(now_br().date() - timedelta(days=1), now_br().date(), None)[0]
        assert (row.made, row.answered, row.talk, row.received, row.leads) == (3, 2, 130, 1, 1)


def test_loose_calls_find_their_lead(app, api, cena, client):
    api.rows = [_row("w1", to="+5521922223333"), _row("w2", to="+5521944445555"), _row("w3", to="+5521966667777")]
    cena["sdr"].post("/v2/crm/ligacoes/sincronizar")
    page = cena["sdr"].get("/v2/crm/ligacoes?periodo=30dias").get_data(as_text=True)
    assert "Números sem cadastro" in page and "(21) 92222-3333" in page
    lead, _act = _lead(app, "Chegou Depois", "21922223333", cena["sdr1"])
    cena["sdr"].get("/v2/crm/ligacoes")  # o lead foi cadastrado: a ligação entra nele
    with app.app_context():
        calls = {c.api_id: c.id for c in V2Call.query.all()}
        assert db.session.get(V2Call, calls["w1"]).lead_id == lead
        assert V2LeadEvent.query.filter_by(lead_id=lead, kind="ligacao").count() == 1
    assert cena["outro"].post(f"/v2/crm/ligacoes/{calls['w2']}/vincular", data={"lead": "Paula"}).status_code == 404
    cena["sdr"].post(f"/v2/crm/ligacoes/{calls['w2']}/vincular", data={"lead": "paula lima"})
    cena["sdr"].post(f"/v2/crm/ligacoes/{calls['w3']}/ignorar")
    assert "Números sem cadastro" not in cena["sdr"].get("/v2/crm/ligacoes").get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2Call, calls["w2"]).lead_id == cena["lead"]
    # o SDR vê só as dele; o time vê todas
    assert "Paula Lima" not in cena["outro"].get("/v2/crm/ligacoes?periodo=30dias").get_data(as_text=True)
    assert "Por pessoa" in client.get("/v2/crm/ligacoes?periodo=30dias").get_data(as_text=True)


def test_disconnect_and_cron(app, api, cena, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "segredo")
    anyone = app.test_client()
    assert anyone.get("/tarefas/ligacoes").status_code == 401
    api.rows = [_row("w1")]
    done = anyone.get("/tarefas/ligacoes", headers={"Authorization": "Bearer segredo"}).get_json()
    assert done == {"ok": True, "pessoas": 1, "novas": 1, "falhas": 0}
    cena["sdr"].post("/v2/crm/ligacoes/desconectar")
    assert api.sent("DELETE", "/integrations/77")
    assert anyone.post(cena["hook"], json={}).status_code == 404
    with app.app_context():
        assert V2CallUser.query.count() == 0 and V2Call.query.count() == 1


def test_new_secret_key_asks_to_connect_again(app, api, cena):
    app.config["SECRET_KEY"] = "outra"
    with app.app_context():
        with pytest.raises(tel.Refused, match="token novo"):
            tel.sync(cena["sdr1"], force=True)
        assert not db.session.get(V2CallUser, cena["sdr1"]).active


def test_migration_gives_the_page_to_who_had_activities(app):
    user_id, other = add_user(app, "marcado"), add_user(app, "sem")
    with app.app_context():
        secoes.save_access(db.session.get(User, user_id), "sdr", [], None, pages={"crm.atividades": "ver"})
        secoes.save_access(db.session.get(User, other), "sdr", [], None, pages={"crm.sdr": "editar"})
        with db.engine.begin() as conn:
            migrations._ligacoes(conn)
        db.session.expire_all()
        assert json.loads(db.session.get(V2UserAccess, user_id).pages)["crm.ligacoes"] == "ver"
        assert "crm.ligacoes" not in json.loads(db.session.get(V2UserAccess, other).pages)


def test_lead_is_found_with_or_without_the_nine(app, api, cena):
    exact, _a = _lead(app, "Fixo Certo", "2133334444", cena["sdr2"])
    _lead(app, "Celular Parecido", "21933334444", cena["sdr1"])
    with app.app_context():
        assert tel.lead_by_phone(tel.dialed_phone("+552133334444"), cena["sdr1"]).id == exact
        assert tel.lead_by_phone(tel.dialed_phone("02187654321"), cena["sdr1"]).id == cena["lead"]
        assert tel.dialed_phone("1013") is None and tel.lead_by_phone(None, 1) is None


def _made(app, *people):
    from app.v2 import resultados

    with app.app_context():
        rows = resultados.compute("sdr", set(people), now_br().date().replace(day=1))
        return {d.day: (r["calls"], r["conv"]) for d, r in rows.items() if r["calls"]}


def test_click_opens_the_result_and_already_counts(app, api, cena):
    page = cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)
    url = f"/v2/crm/atividades/{cena['act']}/concluir"
    assert f'data-dial-result="{url}?ligacao=1"' in page and "Ligação feita" not in page
    modal = cena["sdr"].get(f"{url}?ligacao=1").get_data(as_text=True)
    assert "Resultado da ligação" in modal and "data-call-live" in modal
    assert "data-locked" in modal and "Registrar depois" not in modal and "data-dialog-close" not in modal.split("data-modal-body")[1]
    assert "Preencher qualificação" not in modal and "data-report" in modal  # o relatório já aberto (2.0.0-alfa.256)
    for key in ("nao", "caixa", "ocupado", "fora"):
        assert f'value="nao_con:{key}"' in modal
    assert "Reunião agendada com o closer" in modal and "Conectada · " not in modal
    assert "data-call-live" not in cena["sdr"].get(url).get_data(as_text=True)
    assert _made(app, cena["sdr1"]) == {}
    call = _dial(cena).get_json()
    today = now_br().day
    assert "ligacao=1" in call["finish"] and call["reason"] is None  # dá para registrar durante a ligação
    assert _made(app, cena["sdr1"]) == {today: (1, 0)} and _made(app, cena["sdr2"]) == {}
    for path in (f"/v2/crm/leads/{cena['lead']}", "/v2/crm/atividades"):
        page = cena["sdr"].get(path).get_data(as_text=True)
        assert "Ligação feita" in page and "Registrar resultado" in page
        assert f'data-dial-act="{cena["act"]}"' not in page  # uma ligação por atividade (2.0.0-alfa.256)
    assert "data-locked" in cena["sdr"].get(url).get_data(as_text=True)
    again = _dial(cena)
    assert again.status_code == 409 and "já foi feita" in again.get_json()["error"] and len(api.sent("POST", "/calls")) == 1
    cena["sdr"].post(cena["hook"], json=_notice(_ref(api), hangupCause="NUMBER_CHANGED"))
    assert cena["sdr"].get(call["url"]).get_json()["reason"] == "caixa"
    with app.app_context():  # segunda ligação da mesma atividade também conta (2.0.0-alfa.225)
        db.session.add(V2Call(ref="b2", user_id=cena["sdr1"], lead_id=cena["lead"], activity_id=cena["act"], status="encerrada",
                              phone="21987654321", source="bestpipe", started_at=now_br(), created_at=now_br()))
        db.session.commit()
    when = (now_br() + timedelta(days=3)).replace(hour=10, minute=0)
    while when.weekday() > 4:
        when += timedelta(days=1)
    cena["sdr"].post(url, data={"resultado": "ligar_depois", "prox_quando": when.strftime("%Y-%m-%dT%H:%M")})
    assert _made(app, cena["sdr1"]) == {today: (2, 1)}
    assert "atividade nova" in _dial(cena).get_json()["error"]
    assert "data-locked" not in cena["sdr"].get(url, follow_redirects=True).get_data(as_text=True)  # não reabre (alfa.257)
    assert "Ligação feita" not in cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)


def test_result_saved_later_counts_on_the_day_of_the_call(app, cena):
    first = now_br().replace(day=1, hour=9)
    with app.app_context():
        db.session.add(V2Call(ref="c1", user_id=cena["sdr1"], lead_id=cena["lead"], activity_id=cena["act"], status="encerrada",
                              phone="21987654321", source="bestpipe", started_at=first, created_at=first))
        act = db.session.get(V2Activity, cena["act"])
        act.done, act.done_at, act.done_by, act.result = True, first + timedelta(days=5), cena["sdr2"], "nao_con"
        db.session.commit()
    assert _made(app, cena["sdr1"], cena["sdr2"]) == {1: (1, 0)} and _made(app, cena["sdr2"]) == {}


def test_refused_call_does_not_count(app, api, cena):
    api.errors["POST", "/calls"] = 424
    _dial(cena)
    assert _made(app, cena["sdr1"]) == {}
    assert "Ligação feita" not in cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)


def test_closer_marks_not_answered_and_gets_a_new_try(app, cena):
    with app.app_context():
        lead = db.session.get(V2Lead, cena["lead"])
        lead.sales_stage, lead.sales_stage_at, lead.closer_id, lead.sdr_stage = "cof", now_br(), cena["sdr2"], "realizada"
        db.session.get(V2Activity, cena["act"]).owner_id = cena["sdr2"]
        db.session.commit()
    admin = login(app, "admin")
    url = f"/v2/crm/atividades/{cena['act']}/concluir"
    assert 'value="nao_atendeu:ocupado"' in admin.get(url).get_data(as_text=True)
    admin.post(url, data={"resultado": "nao_atendeu:ocupado"})
    with app.app_context():
        assert db.session.get(V2Activity, cena["act"]).result_label == "Não conectada · ocupado"
        new = V2Activity.query.filter_by(lead_id=cena["lead"], done=False, cancelled=False).one()
        assert (new.title, new.owner_id, db.session.get(V2Lead, cena["lead"]).sales_stage) == (
            "Nova tentativa de contato", cena["sdr2"], "cof")


def test_result_waits_for_the_end_of_the_call(app, api, cena):
    """2.0.0-alfa.260: com a ligação em andamento, o resultado não é salvo; o aviso de fim libera."""
    url, done = f"/v2/crm/atividades/{cena['act']}/concluir", {"resultado": "nao_con:nao"}

    def finished():
        with app.app_context():
            return db.session.get(V2Activity, cena["act"]).done

    call = _dial(cena).get_json()
    page = cena["sdr"].get(url).get_data(as_text=True)
    assert 'data-call-state="on"' in page and f'data-call-url="{call["url"]}"' in page
    cena["sdr"].post(cena["hook"], json=_notice(_ref(api), "channel-answer"))
    answer = cena["sdr"].post(url, data=done, headers={"X-Modal-Form": "1"}).get_json()
    assert "ainda está em andamento" in answer["errors"][0] and not finished()
    assert not api.sent("GET", "/calls")  # no primeiro minuto, só espera o aviso
    cena["sdr"].post(cena["hook"], json=_notice(_ref(api)))
    assert 'data-call-state="fim"' in cena["sdr"].get(url).get_data(as_text=True)
    cena["sdr"].post(url, data=done)
    assert finished()


def test_lost_end_notice_is_found_in_the_list(app, api, cena):
    """Sem o aviso de fim, a lista da API4COM diz que a ligação terminou, conferida no máximo uma vez por minuto."""
    call = _dial(cena).get_json()
    ref = _ref(api)
    cena["sdr"].post(cena["hook"], json=_notice(ref, "channel-answer"))
    with app.app_context():
        saved = db.session.get(V2Call, call["id"])
        saved.started_at -= timedelta(minutes=3)
        db.session.get(V2CallUser, cena["sdr1"]).synced_at = now_br() - timedelta(minutes=2)
        db.session.commit()
    before = len(api.sent("GET", "/calls"))
    for _ in range(3):  # ainda falando
        assert not cena["sdr"].get(call["url"]).get_json()["ended"]
    assert len(api.sent("GET", "/calls")) == before + 1
    api.rows = [_row("uuid-9", minutes=3, metadata={"gateway": "bestpipe", "callRef": ref})]
    with app.app_context():
        db.session.get(V2CallUser, cena["sdr1"]).synced_at = now_br() - timedelta(minutes=2)
        db.session.commit()
    state = cena["sdr"].get(call["url"]).get_json()
    assert state["ended"] and state["clock"] == "1min05"
    cena["sdr"].post(f"/v2/crm/atividades/{cena['act']}/concluir", data={"resultado": "desligou"})
    with app.app_context():
        assert db.session.get(V2Activity, cena["act"]).done


def test_call_that_never_rings_does_not_hold_the_window(app, api, cena):
    api.errors["POST", "/calls"] = 0  # a API4COM não respondeu
    call = _dial(cena).get_json()
    with app.app_context():
        db.session.get(V2Call, call["id"]).started_at -= timedelta(minutes=4)
        db.session.commit()
    state = cena["sdr"].get(call["url"]).get_json()
    assert state["ended"] and state["label"] == "Sem retorno da API4COM"

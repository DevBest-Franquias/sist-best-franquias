"""Sprint 4: negócio que passa do pré-vendas para o funil dos closers."""

from datetime import date, datetime

import pytest

import app.goals as goals
import app.pipeline as pipeline_module
from app.goals import build_panel
from app.models import AppSetting, DealStageChange, DealStatusChange, PipedriveDeal, PipedrivePipeline, PipedriveUser, db
from app.pipedrive import fetch_deal_histories, upsert_pipeline, upsert_stage
from app.pipeline import closer_pipeline, handoff_stats, pipeline_stats

from .test_pipedrive import post, webhook_env  # noqa: F401 (fixture com o segredo do webhook)

NOW_UTC = datetime(2026, 11, 18, 18, 0)  # quarta 18/11/2026, 15h em Brasília
PRESALES = ["Lead novo", "Conectado", "Reunião agendada"]  # ids 1, 2, 3
CLOSERS = ["Reunião realizada", "Proposta"]  # ids 11, 12


@pytest.fixture
def funnels(app, monkeypatch):
    monkeypatch.setattr(pipeline_module, "utcnow", lambda: NOW_UTC)
    monkeypatch.setattr(goals, "utcnow", lambda: NOW_UTC)
    with app.app_context():
        upsert_pipeline({"id": 1, "name": "Pré-vendas"})
        upsert_pipeline({"id": 2, "name": "Novas franquias"})
        for i, name in enumerate(PRESALES, start=1):
            upsert_stage({"id": i, "pipeline_id": 1, "name": name, "order_nr": i})
        for i, name in enumerate(CLOSERS, start=1):
            upsert_stage({"id": 10 + i, "pipeline_id": 2, "name": name, "order_nr": i})
        db.session.add_all([PipedriveUser(id=7, name="Ana SDR"), PipedriveUser(id=50, name="Carlos Closer")])
        db.session.commit()


def deal_event(action, event_id, previous=None, **data):
    base = {"id": 900, "title": "Franquia Centro", "pipeline_id": 1, "stage_id": 1, "owner_id": 7,
            "person_id": 555, "status": "open", "add_time": "2026-11-02T13:00:00Z",
            "update_time": "2026-11-02T13:00:00Z", "value": 0}
    base.update(data)
    return {"meta": {"action": action, "entity": "deal", "entity_id": str(base["id"]), "id": event_id,
                     "version": "2.0"}, "data": base, "previous": previous}


def test_webhook_flow_presales_won_then_moved_to_closers(app, funnels):
    hook = app.test_client()
    post(hook, deal_event("create", "e1"))
    post(hook, deal_event("change", "e2", {"stage_id": 1}, stage_id=2, update_time="2026-11-04T14:00:00Z",
                          stage_change_time="2026-11-04T14:00:00Z"))
    # SDR marca reunião: ganho no pré-vendas
    post(hook, deal_event("change", "e3", {"status": "open"}, stage_id=2, status="won",
                          won_time="2026-11-10T15:00:00Z", update_time="2026-11-10T15:00:00Z"))
    # automação leva para Novas franquias, reabre e passa para o closer
    post(hook, deal_event("change", "e4", {"pipeline_id": 1, "stage_id": 2, "status": "won", "owner_id": 7},
                          pipeline_id=2, stage_id=11, status="open", owner_id=50, value=90000,
                          update_time="2026-11-10T15:01:00Z", stage_change_time="2026-11-10T15:01:00Z"))
    with app.app_context():
        deal = db.session.get(PipedriveDeal, 900)
        assert deal.history_at is not None  # criado com o webhook ligado: histórico completo
        statuses = [(c.status, c.pipeline_id, c.owner_id) for c in DealStatusChange.query.order_by(DealStatusChange.id)]
        assert statuses == [("won", 1, 7), ("open", 1, 7)]
        assert [(c.from_stage_id, c.to_stage_id) for c in DealStageChange.query.order_by(DealStageChange.changed_at)] \
            == [(None, 1), (1, 2), (2, 11)]

        presales = pipeline_stats(db.session.get(PipedrivePipeline, 1))
        closers = pipeline_stats(db.session.get(PipedrivePipeline, 2))
        week = [w for w in presales.weeks if w.start == date(2026, 11, 9)][0]
        assert (week.entered, week.won) == (0, 1)  # o ganho conta no pré-vendas
        assert presales.won_90 == 1 and presales.open_count == 0
        cweek = [w for w in closers.weeks if w.start == date(2026, 11, 9)][0]
        assert (cweek.entered, cweek.won) == (1, 0)  # entrou nos closers pela mudança de funil
        assert closers.open_count == 1 and closers.open_value == 90000

        # a reunião continua contando para a SDR nas metas, mesmo com o negócio em outro funil
        panel = build_panel(date(2026, 11, 1))
        assert {s.owner_id: s.done for s in panel.sdrs}.get(7) == 1

        assert closer_pipeline().id == 2  # reconhecido pelo nome "franquias"
        handoff = handoff_stats(db.session.get(PipedrivePipeline, 2))
        ana = handoff.rows[0]
        assert (ana.name, ana.meetings, ana.arrived, ana.open) == ("Ana SDR", 1, 1, 1)


def test_handoff_links_new_deal_by_person_and_counts_results(app, funnels):
    with app.app_context():
        # automação que cria negócio novo para a mesma pessoa
        db.session.add_all([
            PipedriveDeal(id=1, pipeline_id=1, stage_id=3, owner_id=7, person_id=10, status="won"),
            DealStageChange(deal_id=1, to_stage_id=3, owner_id=7, changed_at=datetime(2026, 11, 3, 15)),
            DealStatusChange(deal_id=1, status="won", pipeline_id=1, stage_id=3, owner_id=7,
                             changed_at=datetime(2026, 11, 3, 16)),
            PipedriveDeal(id=2, pipeline_id=2, stage_id=12, owner_id=50, person_id=10, status="won", value=120000,
                          won_time=datetime(2026, 11, 12, 15)),
            DealStageChange(deal_id=2, to_stage_id=11, owner_id=50, changed_at=datetime(2026, 11, 3, 16, 1)),
            DealStatusChange(deal_id=2, status="won", pipeline_id=2, stage_id=12, owner_id=50,
                             changed_at=datetime(2026, 11, 12, 15)),
            # sem ligação com o pré-vendas
            PipedriveDeal(id=3, pipeline_id=2, stage_id=11, owner_id=50, person_id=99, status="lost"),
            DealStageChange(deal_id=3, to_stage_id=11, owner_id=50, changed_at=datetime(2026, 11, 5, 15)),
        ])
        db.session.commit()
        handoff = handoff_stats(db.session.get(PipedrivePipeline, 2))
        rows = {r.name: r for r in handoff.rows}
        assert (rows["Ana SDR"].arrived, rows["Ana SDR"].won, rows["Ana SDR"].won_value) == (1, 1, 120000)
        assert rows["Ana SDR"].win_rate == 100
        assert (rows["Sem origem"].arrived, rows["Sem origem"].lost) == (1, 1)
        assert handoff.total.arrived == 2 and handoff.total.meetings == 1
        # escolha manual do funil dos closers ("0" = nenhum)
        AppSetting.put("funil.closer", 0)
        db.session.commit()
        assert closer_pipeline() is None


def test_fetch_history_rebuilds_from_flow(app, client, funnels, monkeypatch):
    import app.pipedrive as pd
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    with app.app_context():
        # importado: só a aproximação (etapa atual na última mudança)
        db.session.add(PipedriveDeal(id=700, pipeline_id=2, stage_id=12, owner_id=50, person_id=1, status="open",
                                     add_time=datetime(2026, 10, 1, 12), stage_change_time=datetime(2026, 11, 15, 12)))
        db.session.add(DealStageChange(deal_id=700, to_stage_id=12, owner_id=50, changed_at=datetime(2026, 11, 15, 12)))
        db.session.commit()

    def change(field, old, new, when):
        return {"object": "dealChange", "data": {"field_key": field, "old_value": old, "new_value": new,
                                                 "log_time": when}}

    def fake_get(path, params=None, timeout=15):
        assert path == "/deals/700/flow" and "items" not in params
        if params["start"] == 0:  # o Pipedrive manda do mais novo para o mais antigo
            return {"data": [change("stage_id", "11", "12", "2026-11-15 12:00:00"),
                             change("user_id", "7", "50", "2026-11-06 12:00:00"),
                             change("stage_id", "3", "11", "2026-11-06 12:00:00"),
                             change("pipeline_id", "1", "2", "2026-11-06 12:00:00"),
                             change("status", "won", "open", "2026-11-06 12:00:00")],
                    "additional_data": {"pagination": {"more_items_in_collection": True, "next_start": 5}}}
        return {"data": [change("status", "open", "won", "2026-11-05 18:00:00"),
                         change("stage_id", "1", "3", "2026-11-04 12:00:00"),
                         {"object": "activity", "data": {}},
                         change("title", "a", "b", "2026-11-04 12:00:00")]}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    page = client.post("/integracao/negocios/historico", follow_redirects=True).get_data(as_text=True)
    assert "Histórico exato de 1 negócio(s)" in page
    with app.app_context():
        assert db.session.get(PipedriveDeal, 700).history_at is not None
        stages = [(c.from_stage_id, c.to_stage_id, c.owner_id, c.changed_at.day)
                  for c in DealStageChange.query.filter_by(deal_id=700).order_by(DealStageChange.changed_at)]
        assert stages == [(None, 1, 7, 1), (1, 3, 7, 4), (3, 11, 7, 6), (11, 12, 50, 15)]
        statuses = [(c.status, c.pipeline_id, c.owner_id)
                    for c in DealStatusChange.query.filter_by(deal_id=700).order_by(DealStatusChange.changed_at)]
        # o "open" do mesmo instante da mudança de funil ainda conta no pré-vendas
        assert statuses == [("won", 1, 7), ("open", 1, 7)]
        assert fetch_deal_histories()["histories"] == 0  # nada pendente
        handoff = handoff_stats(db.session.get(PipedrivePipeline, 2))
        assert handoff.rows[0].name == "Ana SDR" and handoff.rows[0].arrived == 1


def test_pipeline_page_shows_handoff(app, client, funnels):
    with app.app_context():
        db.session.add(PipedriveDeal(id=5, pipeline_id=2, stage_id=11, owner_id=50, status="open"))
        db.session.add(DealStageChange(deal_id=5, from_stage_id=3, to_stage_id=11, owner_id=7,
                                       changed_at=datetime(2026, 11, 10, 15)))
        db.session.commit()
    page = client.get("/pipeline?funil=2").get_data(as_text=True)
    assert "Passagem SDR → closer" in page
    assert "Passagem SDR" not in client.get("/pipeline?funil=1").get_data(as_text=True)
    client.post("/integracao/funil", data={"decisor": "2", "reuniao": "3", "closer": "1"})
    with app.app_context():
        assert AppSetting.get("funil.closer") == "1"
    integration = client.get("/integracao").get_data(as_text=True)
    assert "Funil dos closers" in integration and "Buscar histórico dos negócios" in integration


def test_empty_flow_never_erases_meetings_and_repair(app, funnels, monkeypatch):
    import app.pipedrive as pd
    from app.pipedrive import rebuild_deal_history, repair_flattened_histories
    with app.app_context():
        # negócio criado em outubro, chegou na reunião em 10/11 e foi ganho no pré-vendas
        deal = PipedriveDeal(id=800, pipeline_id=1, stage_id=3, owner_id=7, status="won",
                             add_time=datetime(2026, 10, 1, 12), stage_change_time=datetime(2026, 11, 10, 15),
                             won_time=datetime(2026, 11, 10, 15, 5))
        db.session.add(deal)
        db.session.add(DealStageChange(deal_id=800, to_stage_id=3, owner_id=7, changed_at=datetime(2026, 11, 10, 15)))
        db.session.commit()
        before = goals.milestone_dates(goals.milestone_stage("reuniao"))[800][0]
        rebuild_deal_history(deal, [])  # Pipedrive devolveu a lista vazia: nada muda
        db.session.commit()
        assert DealStageChange.query.filter_by(deal_id=800).one().changed_at == before

        # histórico só com a mudança de dono: ainda termina na etapa e no ganho com as datas certas
        rebuild_deal_history(deal, [{"field_key": "user_id", "old_value": "7", "new_value": "7",
                                     "log_time": "2026-10-02 10:00:00"}])
        db.session.commit()
        assert [c.changed_at for c in DealStageChange.query.filter_by(deal_id=800)] == [datetime(2026, 11, 10, 15)]
        assert DealStatusChange.query.filter_by(deal_id=800, status="won").one().changed_at == datetime(2026, 11, 10, 15, 5)

        # negócio "achatado" pela versão antiga: única mudança na data de criação e sem ganho
        DealStageChange.query.filter_by(deal_id=800).delete()
        DealStatusChange.query.filter_by(deal_id=800).delete()
        db.session.add(DealStageChange(deal_id=800, to_stage_id=3, owner_id=7, changed_at=deal.add_time))
        AppSetting.put(pd.REPAIR_KEY, None)  # o conserto já rodou ao iniciar (banco vazio); simula um banco antigo
        db.session.commit()
        assert repair_flattened_histories() == 1
        assert DealStageChange.query.filter_by(deal_id=800).one().changed_at == datetime(2026, 11, 10, 15)
        assert DealStatusChange.query.filter_by(deal_id=800).count() == 1
        assert db.session.get(PipedriveDeal, 800).history_at is None  # vai buscar de novo
        assert repair_flattened_histories() == 0  # roda uma vez só

import json
import math
from datetime import date, datetime, timedelta

import pytest

import app.goals as goals
from app.goals import build_panel, save_holidays, today_br, workdays
from app.models import (
    AppSetting,
    DealStageChange,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePerson,
    PipedriveStage,
    PipedriveUser,
    SalesGoal,
    db,
)
from app.pipedrive import milestone_stage, upsert_deal, upsert_pipeline, upsert_stage

from .conftest import login
from .test_pipedrive import post, webhook_env  # noqa: F401 (fixture com o segredo do webhook)

# Quarta, 18/11/2026, 15h30 em Brasília (18h30 UTC)
NOW_UTC = datetime(2026, 11, 18, 18, 30)
STAGES = ["Lead novo", "Sem resposta", "Respondido", "Conectado", "Reunião agendada", "Reagendar"]


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setattr(goals, "utcnow", lambda: NOW_UTC)


@pytest.fixture
def funnel(app):
    with app.app_context():
        upsert_pipeline({"id": 1, "name": "Pré-vendas"})
        upsert_pipeline({"id": 2, "name": "Vendas"})
        for i, name in enumerate(STAGES, start=1):
            upsert_stage({"id": i, "pipeline_id": 1, "name": name, "order_nr": i})
        upsert_stage({"id": 20, "pipeline_id": 2, "name": "Reunião agendada (closer)", "order_nr": 1})
        db.session.add_all([PipedriveUser(id=7, name="Ana SDR"), PipedriveUser(id=8, name="Bruno SDR")])
        # Nestes testes a reunião realizada é a própria etapa de agendada (comparecimento de 100%);
        # test_goal_is_held_meetings cobre realizadas diferentes das agendadas
        AppSetting.put("funil.realizada", "5")
        AppSetting.put("funil.noshow", "0")  # no-show: test_noshow
        db.session.commit()


def v1_deal(deal_id, stage_id, previous_stage=None, owner=7, when="2026-11-03 13:00:00", action="updated", **extra):
    current = {"id": deal_id, "title": f"Negócio {deal_id}", "pipeline_id": 1, "stage_id": stage_id,
               "user_id": owner, "person_id": 555, "status": "open", "add_time": "2026-09-01 12:00:00",
               "update_time": when, "stage_change_time": when, **extra}
    previous = dict(current, stage_id=previous_stage) if previous_stage else None
    return {"v": 1, "meta": {"action": action, "object": "deal", "id": deal_id},
            "current": current, "previous": previous}


def calls(owner, count, day, answered=0, start_id=1000):
    """count ligações do dono no dia (Brasília 10h), as primeiras `answered` atendidas."""
    for i in range(count):
        db.session.add(PipedriveActivity(
            id=start_id + i, subject="Ligação", type="call", owner_id=owner, done=True, channel="ligacao",
            result="atendida" if i < answered else "nao_atendida",
            occurred_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=13, minutes=i % 50)))


def reach(deal_id, stage, day, owner=7):
    db.session.add(PipedriveDeal(id=deal_id, pipeline_id=1, stage_id=stage, owner_id=owner, status="open"))
    db.session.add(DealStageChange(deal_id=deal_id, from_stage_id=None, to_stage_id=stage, owner_id=owner,
                                   changed_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=15)))


# ---------------------------------------------------------------- unidade

def test_workdays_and_holidays(app):
    with app.app_context():
        assert workdays(date(2026, 11, 1), date(2026, 11, 30), set()) == 21
        saved = save_holidays("20/11/2026; 25/12\n2026-12-24")
        db.session.commit()
        assert saved == [date(2026, 11, 20), date(2026, 12, 24), date(today_br().year, 12, 25)]  # sem ano: o corrente
        assert workdays(date(2026, 11, 1), date(2026, 11, 30)) == 20
        with pytest.raises(ValueError):
            save_holidays("31/02/2026")


def test_milestone_stage_detected_by_name_or_chosen(app, funnel):
    with app.app_context():
        assert milestone_stage("reuniao").id == 5
        assert milestone_stage("decisor").id == 4
        AppSetting.put("funil.reuniao", 20)
        AppSetting.put("funil.decisor", 0)  # escolheu não contar
        db.session.commit()
        assert milestone_stage("reuniao").id == 20
        assert milestone_stage("decisor") is None


# --------------------------------------------------------------- webhook

def test_deal_webhook_records_stage_changes(app, funnel):
    hook = app.test_client()
    post(hook, v1_deal(50, 1, action="added", when="2026-11-02 12:00:00"))
    post(hook, v1_deal(50, 4, previous_stage=1, when="2026-11-03 13:00:00"))
    post(hook, v1_deal(50, 4, previous_stage=1, when="2026-11-03 13:00:00"))  # reenvio não duplica
    post(hook, v1_deal(50, 4, when="2026-11-03 14:00:00", title="Novo título"))  # sem mudança de etapa
    # v2: só manda em "previous" o que mudou
    post(hook, {"meta": {"action": "change", "entity": "deal", "entity_id": "50", "id": "evt-d1", "version": "2.0"},
                "data": {"id": 50, "title": "Novo título", "pipeline_id": 1, "stage_id": 5, "owner_id": 7,
                         "status": "open", "update_time": "2026-11-04T15:00:00Z",
                         "stage_change_time": "2026-11-04T15:00:00Z"},
                "previous": {"stage_id": 4}})
    with app.app_context():
        changes = DealStageChange.query.order_by(DealStageChange.changed_at).all()
        assert [(c.from_stage_id, c.to_stage_id) for c in changes] == [(None, 1), (1, 4), (4, 5)]
        assert changes[-1].changed_at == datetime(2026, 11, 4, 15, 0)
        deal = db.session.get(PipedriveDeal, 50)
        assert deal.stage_id == 5 and deal.title == "Novo título" and deal.owner_id == 7
    post(hook, {"v": 1, "meta": {"action": "deleted", "object": "deal", "id": 50}, "current": None,
                "previous": {"id": 50}})
    with app.app_context():
        assert PipedriveDeal.query.count() == 0 and DealStageChange.query.count() == 0


def test_import_deals_and_funnel_settings(app, client, monkeypatch):
    import app.pipedrive as pd
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")

    def fake_get(path, params=None, timeout=15):
        if path == "/users":
            return {"data": [{"id": 7, "name": "Ana SDR"}]}
        if path == "/activityTypes":
            return {"data": []}
        if path == "/pipelines":
            return {"data": [{"id": 1, "name": "Pré-vendas"}]}
        if path == "/stages":
            return {"data": [{"id": i, "pipeline_id": 1, "name": n, "order_nr": i} for i, n in enumerate(STAGES, 1)]}
        if path == "/deals":
            page = [v1_deal(60 + i, 5 if i % 2 else 2)["current"] for i in range(4)]
            if params["start"] == 0:
                return {"data": page[:2], "additional_data": {"pagination": {"more_items_in_collection": True,
                                                                            "next_start": 2}}}
            return {"data": page[2:], "additional_data": {"pagination": {"more_items_in_collection": False}}}
        raise AssertionError(path)

    monkeypatch.setattr(pd, "_api_get", fake_get)
    page = client.post("/integracao/negocios/importar", follow_redirects=True).get_data(as_text=True)
    assert "4 negócio(s)" in page and "Reunião agendada" in page
    client.post("/integracao/negocios/importar")  # repetir não duplica
    with app.app_context():
        assert PipedriveDeal.query.count() == 4
        assert DealStageChange.query.count() == 4
    client.post("/integracao/funil", data={"decisor": "3", "reuniao": "5"})
    with app.app_context():
        assert milestone_stage("decisor").name == "Respondido"
    # usuário comum não configura
    login(app, "comum").post("/integracao/funil", data={"decisor": "", "reuniao": ""})
    with app.app_context():
        assert milestone_stage("reuniao").id == 5


# ---------------------------------------------------------------- painel

@pytest.fixture
def scenario(app, funnel, frozen):
    with app.app_context():
        save_holidays("20/11/2026")
        # Ana: 120 ligações nos últimos 90 dias e 4 reuniões (2 neste mês) -> 30 ligações por reunião
        calls(7, 60, date(2026, 10, 1), answered=20, start_id=1000)
        calls(7, 60, date(2026, 11, 5), answered=20, start_id=2000)
        calls(7, 10, date(2026, 11, 18), start_id=3000)  # hoje
        for deal_id, stage, day in [(1, 4, date(2026, 9, 20)), (2, 6, date(2026, 10, 2)),
                                    (3, 5, date(2026, 11, 6)), (4, 5, date(2026, 11, 10)),
                                    (5, 5, date(2026, 10, 2))]:
            reach(deal_id, stage, day)
        # um negócio ganho também passou pela reunião; outro funil não conta
        db.session.add(PipedriveDeal(id=9, pipeline_id=1, stage_id=6, owner_id=8, status="won",
                                     won_time=datetime(2026, 7, 1, 12)))
        reach(10, 20, date(2026, 11, 10), owner=8)
        db.session.get(PipedriveDeal, 10).pipeline_id = 2
        # Bruno: poucas ligações, sem reunião -> usa a taxa do time
        calls(8, 20, date(2026, 11, 9), answered=5, start_id=4000)
        db.session.add_all([SalesGoal(owner_id=7, month=date(2026, 11, 1), meetings=10),
                            SalesGoal(owner_id=8, month=date(2026, 11, 1), meetings=3)])
        db.session.commit()


def test_reverse_goal_math(app, scenario):
    with app.app_context():
        panel = build_panel(date(2026, 11, 1))
        assert panel.is_current and panel.workdays_total == 20 and panel.workdays_left == 8
        ana, bruno = panel.sdrs
        assert ana.name == "Ana SDR" and ana.done == 2 and ana.remaining == 8
        assert ana.funnel.calls == 120 and ana.funnel.answered == 40
        # negócio 2 está em "Reagendar": passou pela reunião e conta
        assert ana.funnel.decisor == 5 and ana.funnel.meetings == 4
        # 4 reuniões em 120 ligações = 30 por reunião; 8 reuniões em 8 dias úteis = 1 por dia
        # taxa misturada: (4 + 300 × 4/140) ÷ (120 + 300) ≈ 1 reunião a cada 33,4 ligações
        assert ana.calls_per_meeting == 33 and ana.meetings_per_day == 1 and ana.calls_per_day == 34
        assert ana.team_rate_used and round(ana.own_weight, 2) == 0.29  # só 120 ligações: o time pesa mais
        assert ana.today_calls == 10 and ana.expected_now == round(34 * 6.5 / 9) and ana.pace == "atras"
        # Bruno usa a taxa do time (140 ligações / 4 reuniões; o ganho de julho e o outro funil não contam)
        assert bruno.team_rate_used and bruno.done == 0 and bruno.remaining == 3
        assert panel.team.meetings == 4
        assert bruno.calls_per_day == 14  # 3/8 reuniões por dia × 35 ligações = 13,1 -> 14
        assert panel.goal_total == 13 and panel.done_total == 2


def test_past_and_future_months(app, scenario):
    with app.app_context():
        october = build_panel(date(2026, 10, 1))
        assert not october.is_current and october.workdays_left == 0
        ana = next(s for s in october.sdrs if s.owner_id == 7)
        assert ana.done == 2 and ana.goal is None and ana.calls_per_day is None
        december = build_panel(date(2026, 12, 1))
        assert december.is_future and december.workdays_left == december.workdays_total == 23


def test_goals_page_view_and_admin_edit(app, client, user_client, scenario):
    page = user_client.get("/metas").get_data(as_text=True)
    assert "Metas de reuniões" in page and "Ana SDR" in page and "Editar metas" not in page
    user_client.post("/metas/salvar", data={"mes": "2026-11", "meta_7": "50"})  # 403 vira aviso
    with app.app_context():
        assert db.session.get(SalesGoal, 1).meetings == 10

    page = client.get("/metas?mes=2026-11&editar=1").get_data(as_text=True)
    assert 'name="meta_7"' in page and "20/11/2026" in page
    response = client.post("/metas/salvar", data={"mes": "2026-11", "meta_7": "12", "meta_8": "",
                                                  "feriados": "20/11/2026, 24/12/2026"}, follow_redirects=True)
    assert "Metas de novembro de 2026 salvas" in response.get_data(as_text=True)
    with app.app_context():
        assert {g.owner_id: g.meetings for g in SalesGoal.query} == {7: 12}
        assert goals.holidays() == {date(2026, 11, 20), date(2026, 12, 24)}
    bad = client.post("/metas/salvar", data={"mes": "2026-11", "meta_7": "dez"}, follow_redirects=True)
    assert "Meta inválida" in bad.get_data(as_text=True)
    for month in ("2026-10", "2026-12", "lixo"):
        assert client.get(f"/metas?mes={month}").status_code == 200


def test_goals_page_without_funnel(app, user_client):
    page = user_client.get("/metas").get_data(as_text=True)
    assert "Falta ligar o funil" in page


def test_clear_all_keeps_goals_and_stages(app, client, scenario):
    client.post("/integracao/limpar", data={"mode": "tudo", "confirm": "APAGAR"})
    with app.app_context():
        assert PipedriveDeal.query.count() == 0 and DealStageChange.query.count() == 0
        assert SalesGoal.query.count() == 2 and PipedriveStage.query.count() == 7
        assert PipedriveUser.query.count() == 2


def test_daily_sync_includes_deals(app, monkeypatch):
    import app.pipedrive as pd
    monkeypatch.setenv("PIPEDRIVE_API_TOKEN", "token-falso")
    monkeypatch.setenv("CRON_SECRET", "cron")
    seen = []

    def fake_get(path, params=None, timeout=15):
        seen.append(path)
        if path == "/deals":
            old = v1_deal(70, 2, when="2020-01-01 00:00:00")["current"]
            return {"data": [v1_deal(71, 5, when=f"{date.today():%Y-%m-%d} 00:00:00")["current"], old],
                    "additional_data": {"pagination": {"more_items_in_collection": True, "next_start": 2}}}
        return {"data": []}

    monkeypatch.setattr(pd, "_api_get", fake_get)
    response = app.test_client().get("/tarefas/pipedrive", headers={"Authorization": "Bearer cron"})
    assert response.status_code == 200 and json.loads(response.data)["deals"] == 1
    assert seen.count("/deals") == 1  # parou ao chegar nos negócios antigos


def test_daily_view(app, client, scenario):
    from app.goals import daily_view
    with app.app_context():
        days = {d.day: d for d in daily_view(build_panel(date(2026, 11, 1)))}
        assert date(2026, 11, 7) not in days and date(2026, 11, 18) in days  # só dias úteis, até hoje
        ana = {d: next(s for s in row.sdrs if s.owner_id == 7) for d, row in days.items()}
        assert (ana[date(2026, 11, 5)].remaining, ana[date(2026, 11, 5)].target) == (10, 20)  # 10 em 17 dias úteis
        assert ana[date(2026, 11, 5)].calls == 60 and ana[date(2026, 11, 5)].hit
        assert (ana[date(2026, 11, 18)].remaining, ana[date(2026, 11, 18)].target) == (8, 34)
        assert ana[date(2026, 11, 18)].calls == 10 and ana[date(2026, 11, 18)].hit is False
    with app.app_context():
        days = {d.day: d for d in daily_view(build_panel(date(2026, 11, 1)))}
        ana6 = next(s for s in days[date(2026, 11, 6)].sdrs if s.owner_id == 7)
        assert round(ana6.meeting_target, 3) == 0.625 and ana6.meetings == 1 and ana6.meeting_hit  # 10 em 16 dias
    page = client.get("/metas?visao=dia&dia=2026-11-06").get_data(as_text=True)
    assert "Metas do dia" in page and 'value="2026-11-06"' in page and "Acima da meta" in page
    assert "Meta de reuniões do dia" in page and "0,6" in page
    assert "Ana SDR" in page and "Por SDR · 06/11/2026" in page
    month = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Dia a dia" in month and "visao=dia&amp;dia=2026-11-05" in month
    weekend = client.get("/metas?visao=dia&dia=2026-11-07").get_data(as_text=True)
    assert "não é dia útil" in weekend


def test_meeting_credited_to_last_caller_when_owner_is_not_sdr(app, funnel, frozen):
    with app.app_context():
        db.session.add(PipedriveUser(id=50, name="Carlos Closer", role="closer"))
        db.session.add(PipedriveDeal(id=90, pipeline_id=1, stage_id=5, owner_id=50, person_id=555, status="open"))
        db.session.add(DealStageChange(deal_id=90, to_stage_id=5, owner_id=50, changed_at=datetime(2026, 11, 10, 15)))
        db.session.add(PipedriveActivity(id=900, subject="Ligação atendida", type="call", owner_id=8, person_id=555,
                                         done=True, channel="ligacao", result="atendida",
                                         occurred_at=datetime(2026, 11, 10, 14)))
        db.session.add(SalesGoal(owner_id=8, month=date(2026, 11, 1), meetings=5))
        db.session.commit()
        panel = build_panel(date(2026, 11, 1))
        bruno = next(s for s in panel.sdrs if s.owner_id == 8)
        assert bruno.done == 1  # a reunião do negócio do closer vai para quem ligou antes
        assert not panel.others


def test_day_card_partial(app, client, scenario):
    html = client.get("/metas/dia?visao=dia&dia=2026-11-05").get_data(as_text=True)
    assert 'data-day-card' in html and "<html" not in html
    assert 'data-day="2026-11-05"' in html


def test_recalculate_removes_deleted_and_orphan_deals(app, client, user_client, scenario):
    with app.app_context():
        assert build_panel(date(2026, 11, 1)).sdrs[0].done == 2
        db.session.get(PipedriveDeal, 4).status = "deleted"  # excluído no Pipedrive: não conta mais
        db.session.add(DealStageChange(deal_id=999, to_stage_id=5, owner_id=7, changed_at=datetime(2026, 11, 9, 15)))
        db.session.commit()
        assert build_panel(date(2026, 11, 1)).sdrs[0].done == 1  # nem o excluído nem o sem negócio
    user_client.post("/metas/recalcular", data={"mes": "2026-11"})  # só admin
    with app.app_context():
        assert DealStageChange.query.filter_by(deal_id=999).count() == 1
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Recalcular" in page
    done = client.post("/metas/recalcular", data={"mes": "2026-11"}, follow_redirects=True).get_data(as_text=True)
    assert "Recalculado:" in done and "1 mudança(s) de etapa sem negócio apagadas" in done
    with app.app_context():
        assert DealStageChange.query.filter_by(deal_id=999).count() == 0


def test_funnel_period(app, client, scenario):
    with app.app_context():
        panel = build_panel(date(2026, 11, 1))
        table = goals.funnel_table(panel, 30)
        ana = dict(table.rows)["Ana SDR"]
        # últimos 30 dias até ontem (19/10 a 17/11): 60 ligações de 05/11 e as reuniões de 06 e 10/11
        assert (table.start, table.end) == (date(2026, 10, 19), date(2026, 11, 17))
        assert (ana.calls, ana.meetings) == (60, 2)
        ninety = goals.funnel_table(panel).rows[0][1]
        assert (ninety.calls, ninety.meetings, ninety.scheduled) == (panel.sdrs[0].funnel.calls,
                                                                     panel.sdrs[0].funnel.meetings,
                                                                     panel.sdrs[0].funnel.scheduled)
    page = client.get("/metas?mes=2026-11&funil_dias=30").get_data(as_text=True)
    assert "Funil do time · últimos 30 dias" in page and "Reuniões realizadas" in page


def test_daily_activity_table(app, client, scenario):
    from app.call_metrics import daily_activity
    with app.app_context():
        rows = daily_activity(date(2026, 11, 5), date(2026, 11, 10))
        by = {(r.day, r.name): r for r in rows}
        assert rows[0].day == date(2026, 11, 10)  # mais recente primeiro
        assert (by[(date(2026, 11, 5), "Ana SDR")].calls, by[(date(2026, 11, 5), "Ana SDR")].answered) == (60, 20)
        assert by[(date(2026, 11, 6), "Ana SDR")].meetings == 1
        assert by[(date(2026, 11, 9), "Bruno SDR")].calls == 20
        assert all(r.name == "Bruno SDR" for r in daily_activity(date(2026, 11, 5), date(2026, 11, 10), [8]))
    page = client.get("/ligacoes/por-dia?periodo=custom&de=2026-11-05&ate=2026-11-10").get_data(as_text=True)
    assert "Atividade por dia" in page and "Ana SDR" in page and "05/11/2026" in page
    csv = client.get("/ligacoes/por-dia/exportar.csv?periodo=custom&de=2026-11-05&ate=2026-11-10").get_data(as_text=True)
    assert "Reuniões agendadas" in csv and "05/11/2026;Ana SDR;60;20" in csv


def test_conformity(app, client, scenario):
    with app.app_context():
        panel = build_panel(date(2026, 11, 1))
        ana = panel.sdrs[0]
        assert ana.expected_done == pytest.approx(10 * panel.workdays_passed / 20)
        assert ana.conformity == pytest.approx(100 * 2 / ana.expected_done)
        assert ana.conformity_level == "fora" and panel.conformity_level == "fora"
        assert panel.behind_total == math.ceil(panel.expected_done_total - 2)
        assert goals.conformity_level(100) == "ok" and goals.conformity_level(85) == "atencao"
        past = build_panel(date(2026, 10, 1))
        assert all(s.conformity is None for s in past.sdrs)  # sem meta em outubro
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Conformidade até agora" in page and "Meta reversa por SDR" in page and "Indicadores do dia a dia" in page


def test_sdr_sees_only_goals_calls_and_own_numbers(app, scenario):
    from app.models import User
    with app.app_context():
        user = User.query.filter_by(username="comum").one()
        user.pd_user_id = 8  # Bruno
        db.session.commit()
    sdr = login(app, "comum")
    for path in ("/", "/pipeline", "/fila", "/integracao", "/alertas"):
        response = sdr.get(path)
        assert response.status_code == 302 and response.headers["Location"].endswith("/metas"), path
    page = sdr.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Bruno SDR" in page and "Ana SDR" not in page and "Minhas metas" in page
    assert "Subir atividade" not in page and "Mix de canais" not in page
    calls = sdr.get("/ligacoes?periodo=custom&de=2026-11-01&ate=2026-11-18&sdr=7").get_data(as_text=True)
    assert "Bruno SDR" in calls and "Ana SDR" not in calls  # filtro de outro SDR é ignorado
    day = sdr.get("/ligacoes/por-dia?periodo=custom&de=2026-11-01&ate=2026-11-18").get_data(as_text=True)
    assert "Ana SDR" not in day
    # usuário comum sem Pipedrive (gestor) continua vendo tudo
    with app.app_context():
        User.query.filter_by(username="comum").one().pd_user_id = None
        db.session.commit()
    assert login(app, "comum").get("/pipeline").status_code == 200


def test_funnel_steps_and_meetings_held(app, client, scenario):
    funnel = goals.Funnel(calls=2000, answered=900, decisor=90, meetings=30, scheduled=45, noshow=10, lost=5,
                          messages=1000)
    steps = goals.funnel_steps(funnel)
    assert [s.value for s in steps] == [3000, 90, 45, 30]
    assert steps[1].rate == 3 and steps[2].rate == 50 and round(steps[3].rate, 1) == 66.7  # 30 ÷ (30+10+5)
    assert steps[0].width == 100 and all(a.width > b.width for a, b in zip(steps, steps[1:]))
    assert goals.funnel_steps(goals.Funnel())[1].rate is None
    page = client.get("/metas?mes=2026-11&funil_dias=30").get_data(as_text=True)
    assert "Toques (ligações + WhatsApp)" in page and "Reuniões agendadas" in page and "das conversas" in page


def test_goal_is_held_meetings(app, client, scenario):
    """A meta é de reuniões realizadas pelos closers, creditadas ao SDR que agendou; a meta do dia é de
    agendadas (realizadas que faltam ÷ dias ÷ comparecimento)."""
    with app.app_context():
        db.session.add(PipedriveUser(id=99, name="Carla Closer", role="closer"))
        db.session.get(PipedriveDeal, 3).person_id = 777  # Ana agendou com a pessoa 777 em 06/11
        db.session.get(PipedriveDeal, 4).person_id = 778  # e com a 778 em 10/11
        # 1) sem etapa de realizada: valem as atividades do tipo Reunião concluídas (do closer)
        AppSetting.put("funil.realizada", "0")
        for i, (person, day) in enumerate([(777, 9), (778, 12)]):
            db.session.add(PipedriveActivity(id=9100 + i, subject="Reunião", type="meeting", owner_id=99,
                                             person_id=person, done=True, channel="reuniao",
                                             occurred_at=datetime(2026, 11, day, 15)))
        db.session.commit()
        panel = build_panel(date(2026, 11, 1))
        ana = panel.sdrs[0]
        assert ana.done == 2 and ana.month_scheduled == 2  # 2 realizadas (creditadas a ela), 2 agendadas no mês
        # 90 dias: 3 agendadas (o negócio 2 foi direto para "Reagendar", sem entrar em "Reunião agendada"), 2 realizadas
        assert (ana.funnel.scheduled, ana.funnel.meetings) == (3, 2)
        assert panel.team_show == pytest.approx(2 / 3)
        assert ana.show_rate == pytest.approx((2 + 20 * 2 / 3) / (3 + 20))
        assert ana.scheduled_per_day == pytest.approx(ana.meetings_per_day / ana.show_rate)
        day = next(d for d in goals.daily_view(panel) if d.day == date(2026, 11, 12))
        item = next(s for s in day.sdrs if s.owner_id == 7)
        assert item.held == 1 and item.remaining == 9  # 1 realizada antes do dia 12
        left = workdays(date(2026, 11, 12), date(2026, 11, 30), goals.holidays())
        assert item.meeting_target == pytest.approx(9 / left / ana.show_rate)  # agendadas do dia
        # 2) com a etapa "Reunião realizada" no funil dos closers: vale a etapa
        upsert_stage({"id": 21, "pipeline_id": 2, "name": "Reunião realizada", "order_nr": 2})
        db.session.add(PipedriveDeal(id=60, pipeline_id=2, stage_id=21, owner_id=99, person_id=777, status="open"))
        db.session.add(DealStageChange(deal_id=60, to_stage_id=21, owner_id=99, changed_at=datetime(2026, 11, 11, 15)))
        AppSetting.put("funil.realizada", None)
        db.session.commit()
        assert milestone_stage("realizada").id == 21  # reconhecida pelo nome
        panel = build_panel(date(2026, 11, 1))
        assert panel.sdrs[0].done == 1 and goals.held_source() == 'etapa "Reunião realizada"'
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "reuniões realizadas" in page and "Agendadas/dia" in page and "Comparecimento" in page
    day_page = client.get("/metas?visao=dia&dia=2026-11-12").get_data(as_text=True)
    assert "Meta de agendadas do dia" in day_page and "Realizadas que faltavam" in day_page


def test_day_deals_list(app, client, user_client, scenario):
    with app.app_context():
        db.session.add(PipedrivePerson(id=555, name="Fulano Cliente"))
        deal = db.session.get(PipedriveDeal, 4)  # agendada da Ana em 10/11
        deal.title, deal.person_id, deal.history_at = "Franquia Fulano", 555, datetime(2026, 11, 11)
        # negócio movido para depois da agendada em 10/11, mas registrado (aproximado) em outra data
        db.session.add(PipedriveDeal(id=70, title="Escapou", pipeline_id=1, stage_id=6, owner_id=8, status="open",
                                     stage_change_time=datetime(2026, 11, 10, 18)))
        db.session.add(DealStageChange(deal_id=70, to_stage_id=6, owner_id=8, changed_at=datetime(2026, 11, 12, 15)))
        db.session.commit()
        panel = build_panel(date(2026, 11, 1))
        deals = goals.day_deals(panel, date(2026, 11, 10))
        kinds = [(d.kind, d.title) for d in deals]
        assert ("agendada", "Franquia Fulano") in kinds and ("fora", "Escapou") in kinds
        ana = next(d for d in deals if d.title == "Franquia Fulano")
        assert ana.person == "Fulano Cliente" and ana.credited == "Ana SDR" and ana.hour == "12:00"
        assert ana.url == "https://app.pipedrive.com/deal/4" and ana.exact
        out = next(d for d in deals if d.title == "Escapou")
        # foi para "Reagendar" sem entrar em "Reunião agendada": não é agendamento (regra do Pipedrive)
        assert out.note.startswith("Não passou pela etapa") and "histórico aproximado" in out.note and not out.exact
        assert ana.attribution == "Dono do negócio"
        assert all(d.credited_id == 8 for d in goals.day_deals(panel, date(2026, 11, 10), only_owner=8))
    page = client.get("/metas?visao=dia&dia=2026-11-10").get_data(as_text=True)
    assert "Negócios do dia" in page and "Franquia Fulano" in page and "Não contou no dia" in page
    assert 'data-deal-filter="7"' in page


def test_noshow(app, client, scenario):
    """Cair em "Reagendar" conta como no-show para o SDR que agendou e entra no comparecimento."""
    with app.app_context():
        AppSetting.put("funil.noshow", None)  # reconhece "Reagendar" pelo nome
        db.session.add(PipedriveUser(id=99, name="Carla Closer", role="closer"))
        db.session.get(PipedriveDeal, 4).title = "Franquia que faltou"
        # negócio 4 (agendado pela Ana em 10/11) voltou para Reagendar em 12/11, já com o closer de dono
        db.session.add(DealStageChange(deal_id=4, from_stage_id=5, to_stage_id=6, owner_id=99,
                                       changed_at=datetime(2026, 11, 12, 18)))
        db.session.commit()
        assert milestone_stage("noshow").name == "Reagendar"
        nos = goals.noshow_dates()
        assert nos[4][1] == 7 and nos[2][1] == 7  # Ana agendou os dois
        panel = build_panel(date(2026, 11, 1))
        ana = panel.sdrs[0]
        assert ana.funnel.noshow == 2
        # comparecimento = realizadas ÷ (realizadas + no-shows); aqui realizada = etapa de agendada
        assert panel.team_show == pytest.approx(goals.show_rate_of(panel.team, True))
        assert panel.team_show == pytest.approx(panel.team.meetings / (panel.team.meetings + 2))
        rows = goals.period_deals(date(2026, 11, 1), date(2026, 11, 17))
        assert [r.title for r in rows] == ["Franquia que faltou"] and rows[0].credited == "Ana SDR"
        day = goals.day_deals(panel, date(2026, 11, 12))
        assert any(d.kind == "noshow" and d.deal_id == 4 for d in day)
    page = client.get("/metas?mes=2026-11&funil_dias=30").get_data(as_text=True)
    assert "Comparecimento, no-show e perdidos" in page and "Franquia que faltou" in page
    assert "No-show" in client.get("/metas?visao=dia&dia=2026-11-12").get_data(as_text=True)


def test_lost_after_scheduling_counts_in_presence(app, client, scenario):
    from app.models import DealStatusChange
    with app.app_context():
        AppSetting.put("funil.noshow", None)  # "Reagendar" = no-show
        AppSetting.put("funil.realizada", "0")  # realizadas pelas atividades de reunião (nenhuma aqui)
        deal = db.session.get(PipedriveDeal, 3)  # agendado pela Ana em 06/11
        deal.status, deal.title, deal.lost_reason = "lost", "Desistiu antes", "Sem orçamento"
        db.session.add(DealStatusChange(deal_id=3, status="lost", pipeline_id=1, stage_id=5, owner_id=7,
                                        changed_at=datetime(2026, 11, 9, 14)))
        # perdido sem nunca ter agendado não conta
        db.session.add(PipedriveDeal(id=71, pipeline_id=1, stage_id=1, owner_id=7, status="lost"))
        db.session.add(DealStatusChange(deal_id=71, status="lost", pipeline_id=1, stage_id=1, owner_id=7,
                                        changed_at=datetime(2026, 11, 9, 15)))
        db.session.commit()
        lost = goals.lost_dates()
        assert set(lost) == {3} and lost[3][1] == 7
        panel = build_panel(date(2026, 11, 1))
        ana = panel.sdrs[0]
        assert ana.funnel.lost == 1 and ana.funnel.noshow == 1  # negócio 2 está em Reagendar
        assert (panel.team.noshow, panel.team.lost) == (1, 1)
        assert panel.team_show == pytest.approx(goals.show_rate_of(panel.team, True))
        rows = goals.period_deals(date(2026, 10, 1), date(2026, 11, 17), "ausencias")
        assert {(r.kind, r.title) for r in rows} >= {("perdido", "Desistiu antes")}
        assert next(r for r in rows if r.kind == "perdido").note == "Sem orçamento"
        assert any(d.kind == "perdido" for d in goals.day_deals(panel, date(2026, 11, 9)))
    page = client.get("/metas?mes=2026-11&funil_dias=30").get_data(as_text=True)
    assert "Perdidos" in page and "Desistiu antes" in page and "Motivo da perda: Sem orçamento" in page


def test_closers_goals_and_team_switch(app, client, user_client, scenario):
    from app.closers import build_closers_panel
    from app.models import DealStatusChange
    with app.app_context():
        AppSetting.put("funil.closer", "2")
        upsert_stage({"id": 21, "pipeline_id": 2, "name": "Reunião realizada", "order_nr": 2})
        AppSetting.put("funil.realizada", None)  # etapa reconhecida pelo nome
        db.session.add(PipedriveUser(id=99, name="Carla Closer", role="closer"))
        db.session.add(SalesGoal(owner_id=99, month=date(2026, 11, 1), meetings=4))
        for i, (won_day, value) in enumerate([(9, 30000), (16, None)]):
            deal_id = 90 + i
            db.session.add(PipedriveDeal(id=deal_id, title=f"Venda {i}", pipeline_id=2, stage_id=21, owner_id=99,
                                         status="won", value=value))
            db.session.add(DealStageChange(deal_id=deal_id, to_stage_id=21, owner_id=99,
                                           changed_at=datetime(2026, 11, won_day - 2, 15)))
            db.session.add(DealStatusChange(deal_id=deal_id, status="won", pipeline_id=2, stage_id=21, owner_id=99,
                                            changed_at=datetime(2026, 11, won_day, 15)))
        db.session.commit()
        panel = build_closers_panel(date(2026, 11, 1))
        carla = panel.rows[0]
        assert (carla.name, carla.goal, carla.won, carla.held) == ("Carla Closer", 4, 2, 2)
        assert carla.won_value == 30000 + 19000  # sem valor: o valor padrão do Pipeline
        assert carla.remaining == 2 and carla.conversion == pytest.approx(1.0)
        assert carla.won_per_day == pytest.approx(2 / panel.workdays_left)
        # a meta da closer não entra no painel dos SDRs
        assert all(s.owner_id != 99 for s in build_panel(date(2026, 11, 1)).sdrs)
    page = client.get("/metas?mes=2026-11&equipe=closers").get_data(as_text=True)
    assert "Metas de vendas" in page and "Carla Closer" in page and "team-switch" in page
    client.post("/metas/salvar", data={"mes": "2026-11", "equipe": "closers", "meta_99": "6"})
    with app.app_context():
        assert SalesGoal.query.filter_by(owner_id=99).one().meetings == 6
    assert "team-switch" in client.get("/metas?mes=2026-11").get_data(as_text=True)
    pipeline = client.get("/pipeline?funil=2").get_data(as_text=True)
    assert "team-switch" in pipeline and 'href="/pipeline?funil=1' in pipeline
    # SDR restrito não vê o switch nem a tela dos closers
    with app.app_context():
        from app.models import User
        User.query.filter_by(username="comum").one().pd_user_id = 8
        db.session.commit()
    sdr = login(app, "comum").get("/metas?mes=2026-11&equipe=closers").get_data(as_text=True)
    assert "Metas de vendas" not in sdr and "team-switch" not in sdr


def test_funnel_matches_goal_by_default(app, client, scenario):
    """No período padrão (mês da meta), o funil bate com a meta: realizadas, agendadas e ligações."""
    with app.app_context():
        AppSetting.put("funil.realizada", "0")  # realizadas pelas atividades de reunião
        db.session.get(PipedriveDeal, 3).person_id = 777
        db.session.get(PipedriveDeal, 1).person_id = 776  # agendada em setembro, realizada em 2/11
        for i, (person, day) in enumerate([(777, datetime(2026, 11, 9, 15)), (776, datetime(2026, 11, 2, 15)),
                                           (777, datetime(2026, 10, 25, 15))]):  # a de outubro não é do mês
            db.session.add(PipedriveActivity(id=9300 + i, subject="Reunião", type="meeting", owner_id=7,
                                             person_id=person, done=True, channel="reuniao", occurred_at=day))
        db.session.commit()
        panel = build_panel(date(2026, 11, 1))
        month = goals.funnel_table(panel, goals.DEFAULT_FUNNEL_DAYS)
        assert (month.start, month.end) == (date(2026, 11, 1), date(2026, 11, 18))
        assert month.team.meetings == panel.done_total == 2
        assert month.team.scheduled == panel.month_scheduled_total
        assert month.team.calls == sum(s.month_calls for s in panel.sdrs)
        assert goals.funnel_table(panel, 30).team.meetings == 3  # janela móvel pega o fim de outubro
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Funil do time · no mês da meta" in page and "Período diferente do mês da meta" not in page
    assert "Período diferente do mês da meta" in client.get("/metas?mes=2026-11&funil_dias=30").get_data(as_text=True)


def test_new_month_suggests_last_month_goals(app, client):
    """Na virada do mês as metas não passam sozinhas: o formulário vem com as do mês anterior."""
    from app.goals import month_start, suggested_goals, today_br
    from app.models import PipedriveUser, SalesGoal
    this_month = month_start(today_br())
    last_month = month_start(this_month - timedelta(days=1))
    with app.app_context():
        db.session.add(PipedriveUser(id=7, name="Ana SDR"))
        db.session.add(SalesGoal(owner_id=7, month=last_month, meetings=12))
        db.session.commit()
        assert suggested_goals(this_month, [7]) == ({7: 12}, last_month)
    page = client.get("/metas").get_data(as_text=True)
    assert "Ainda não há metas de" in page
    edit = client.get(f"/metas?mes={this_month:%Y-%m}&editar=1").get_data(as_text=True)
    assert 'name="meta_7"' in edit and 'value="12"' in edit and "Valores sugeridos" in edit
    with app.app_context():
        assert SalesGoal.query.filter_by(month=this_month).count() == 0  # nada gravado sem salvar
        db.session.add(SalesGoal(owner_id=7, month=this_month, meetings=15))
        db.session.commit()
        assert suggested_goals(this_month, [7]) == ({}, None)


def test_out_of_reach_goal_uses_usual_pace(app, scenario, client):
    """Meta que pede mais que o dobro da média do SDR (fim de mês) vira aviso; o ritmo do dia é a média dele."""
    with app.app_context():
        SalesGoal.query.filter_by(owner_id=7).one().meetings = 40  # faltam 38 em 8 dias úteis
        db.session.commit()
        ana = build_panel(date(2026, 11, 1)).sdrs[0]
        # média dela: 130 ligações em 3 dias = 43,3; a conta pediria ~159 por dia
        assert ana.out_of_reach and ana.needed_calls > 2 * ana.usual_calls
        assert ana.meetings_per_day < 2 and ana.scheduled_per_day < 3
        assert ana.calls_per_day == 44 and ana.expected_now == round(44 * goals.day_fraction(goals.now_br()))
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "fora de alcance" in page

"""Calibração do painel de Metas com o Insights do Pipedrive (novembro de 2026): agendadas únicas, reagendamentos,
atribuição, desfecho final de no-show e perdidos, comparecimento, funil sem etapa acima de 100%, conferência."""

from datetime import date, datetime, timedelta

import pytest

from app import goals
from app.lost_reasons import group_of, grouped, out_of_standard
from app.models import (AppSetting, DealStageChange, DealStatusChange, PipedriveActivity, PipedriveDeal,
                        PipedrivePerson, PipedriveUser, db)
from app.pipedrive import upsert_pipeline, upsert_stage

MIKAEL, PAULO, CLOSER, ADMIN = 1, 2, 3, 4
PRE, SALES = 2, 1  # funis como no Pipedrive da Best: Pré-Vendas e Novas Franquias
LEAD, NO_ANSWER, ANSWERED, CONNECTED, SCHEDULED, RESCHEDULE = 11, 12, 16, 13, 14, 15
HELD, COF = 5, 7
NOW_UTC = datetime(2026, 12, 1, 15)


@pytest.fixture
def setup(app, monkeypatch):
    monkeypatch.setattr(goals, "utcnow", lambda: NOW_UTC)
    with app.app_context():
        upsert_pipeline({"id": SALES, "name": "Novas Franquias"})
        upsert_pipeline({"id": PRE, "name": "Pré-Vendas"})
        for stage_id, pipeline, order, name in [
                (4, SALES, 0, "Reunião Agendada"), (HELD, SALES, 1, "Entrevista Realizada"), (COF, SALES, 3, "COF Recebida"),
                (LEAD, PRE, 1, "Lead Novo"), (NO_ANSWER, PRE, 2, "Sem resposta"), (ANSWERED, PRE, 3, "Respondido"),
                (CONNECTED, PRE, 4, "Conectado"), (SCHEDULED, PRE, 5, "Reunião Agendada"), (RESCHEDULE, PRE, 6, "Reagendar")]:
            upsert_stage({"id": stage_id, "pipeline_id": pipeline, "order_nr": order, "name": name})
        for key, value in {"funil.decisor": CONNECTED, "funil.reuniao": SCHEDULED, "funil.realizada": HELD,
                           "funil.noshow": RESCHEDULE}.items():
            AppSetting.put(key, value)
        db.session.add_all([PipedriveUser(id=MIKAEL, name="Mikael"), PipedriveUser(id=PAULO, name="Paulo Victor"),
                            PipedriveUser(id=CLOSER, name="Ramon Closer", role="closer"),
                            PipedriveUser(id=ADMIN, name="Leina", role="outro")])
        db.session.commit()
    yield


def at(day, hour=15):
    return datetime(2026, 11, day, hour) if day > 0 else datetime(2026, 10, -day, hour)


def deal(deal_id, person, owner, pipeline, stage, status="open", origin=None, **extra):
    if not db.session.get(PipedrivePerson, person):
        db.session.add(PipedrivePerson(id=person, name=f"Pessoa {person}"))
    db.session.add(PipedriveDeal(id=deal_id, title=f"Negócio {deal_id}", person_id=person, owner_id=owner,
                                 pipeline_id=pipeline, stage_id=stage, status=status, origin=origin,
                                 add_time=extra.pop("add_time", at(-1)), **extra))


def move(deal_id, from_stage, to_stage, when, owner, mover=None):
    db.session.add(DealStageChange(deal_id=deal_id, from_stage_id=from_stage, to_stage_id=to_stage, changed_at=when,
                                   owner_id=owner, moved_by=mover))


def status(deal_id, value, when, pipeline=PRE, stage=SCHEDULED, owner=None):
    db.session.add(DealStatusChange(deal_id=deal_id, status=value, changed_at=when, pipeline_id=pipeline,
                                    stage_id=stage, owner_id=owner))


def paulo_gilberto():
    """Mikael agendou em 01/11, no-show em 04/11, reagendou, ganhou no pré-vendas e a automação criou a cópia no
    funil de vendas, que nasceu em "Reunião Agendada" e foi para "Entrevista Realizada"."""
    deal(423, 900, MIKAEL, PRE, RESCHEDULE, status="won")
    move(423, CONNECTED, SCHEDULED, at(1), MIKAEL, MIKAEL)
    move(423, SCHEDULED, RESCHEDULE, at(4), MIKAEL, MIKAEL)
    status(423, "won", at(10), stage=RESCHEDULE, owner=MIKAEL)
    deal(1383, 900, CLOSER, SALES, HELD, status="lost", origin="Automation", add_time=at(10))
    move(1383, None, SCHEDULED, at(10), CLOSER)  # a cópia nasce na etapa de agendada (não é agendamento)
    move(1383, SCHEDULED, HELD, at(10) + timedelta(seconds=2), CLOSER, CLOSER)
    status(1383, "lost", at(20), pipeline=SALES, stage=HELD, owner=CLOSER)


def paulo_rogerio():
    """Paulo agendou em 16/11, caiu em "Reagendar" em 27/11 e voltou para "Reunião Agendada" em 30/11 (ganho)."""
    deal(832, 901, PAULO, PRE, SCHEDULED, status="won")
    move(832, CONNECTED, SCHEDULED, at(16), PAULO, PAULO)
    move(832, SCHEDULED, RESCHEDULE, at(27), PAULO, PAULO)
    move(832, RESCHEDULE, SCHEDULED, at(30), PAULO, PAULO)
    status(832, "won", at(30, 16), owner=PAULO)


def test_final_outcome_and_no_double_count(app, setup):
    with app.app_context():
        paulo_gilberto()
        paulo_rogerio()
        db.session.commit()
        held = goals.held_dates()
        noshow = goals.noshow_dates(date(2026, 11, 30))
        lost = goals.lost_dates(date(2026, 11, 30))
        assert 1383 in held and held[1383][1] == MIKAEL  # realizada creditada a quem agendou
        assert 423 not in noshow and 423 not in lost  # Paulo Gilberto: está em realizada
        assert 832 not in noshow  # Paulo Rogério: voltou para agendada e foi ganho
        # no fim de 27/11 ele ainda estava em "Reagendar": no-show naquele corte
        assert 832 in goals.noshow_dates(date(2026, 11, 27))
        people = {db.session.get(PipedriveDeal, k).person_id for k in held}
        assert not people & {db.session.get(PipedriveDeal, k).person_id for k in list(noshow) + list(lost)}


def test_unique_scheduled_reschedules_and_automation_copy(app, setup):
    with app.app_context():
        paulo_gilberto()
        paulo_rogerio()
        db.session.commit()
        unique = goals.scheduled_in(date(2026, 11, 1), date(2026, 11, 30))
        assert set(unique) == {423, 832}  # a cópia da automação (1383) não é agendamento
        all_in = goals.bookings_in(date(2026, 11, 1), date(2026, 11, 30))
        assert sum(b.reschedule for b in all_in) == 1  # a volta de "Reagendar" do Paulo Rogério
        assert len([b for b in all_in if not b.reschedule]) == 2
        # um negócio que só voltou de "Reagendar" no mês não é agendada única (como no Insights)
        assert goals.scheduled_in(date(2026, 11, 28), date(2026, 11, 30)) == {}


def test_attribution_reason(app, setup):
    with app.app_context():
        deal(10, 910, PAULO, PRE, SCHEDULED)
        move(10, CONNECTED, SCHEDULED, at(5), PAULO, PAULO)  # o SDR moveu
        deal(11, 911, MIKAEL, PRE, SCHEDULED)
        move(11, CONNECTED, SCHEDULED, at(5), MIKAEL, ADMIN)  # a gestora moveu: vale o dono
        deal(12, 912, CLOSER, PRE, SCHEDULED)
        move(12, CONNECTED, SCHEDULED, at(6), CLOSER, CLOSER)  # nem quem moveu nem o dono são SDR
        db.session.add(PipedriveActivity(id=500, subject="Ligação", type="call", owner_id=PAULO, person_id=912,
                                         done=True, channel="ligacao", result="atendida", occurred_at=at(6, 14)))
        db.session.commit()
        unique = goals.scheduled_in(date(2026, 11, 1), date(2026, 11, 30))
        assert [(unique[k].sdr, unique[k].reason) for k in (10, 11, 12)] == [
            (PAULO, "moveu"), (MIKAEL, "dono"), (PAULO, "ligacao")]


def test_month_show_rate_and_funnel_never_over_100(app, setup, client):
    with app.app_context():
        paulo_gilberto()
        paulo_rogerio()
        deal(20, 920, PAULO, PRE, RESCHEDULE)  # no-show em aberto
        move(20, CONNECTED, SCHEDULED, at(3), PAULO, PAULO)
        move(20, SCHEDULED, RESCHEDULE, at(6), PAULO, PAULO)
        deal(21, 921, MIKAEL, PRE, SCHEDULED, status="lost")  # perdido depois de agendar
        move(21, CONNECTED, SCHEDULED, at(3), MIKAEL, MIKAEL)
        status(21, "lost", at(8), owner=MIKAEL)
        # Paulo conversou por WhatsApp com quem não atendeu ligação: antes, "conversaram" passava de 100%
        for i in range(3):  # Paulo também ligou no mês (entra na lista de SDRs do painel)
            db.session.add(PipedriveActivity(id=700 + i, subject="Ligação para (11) 9", type="call", owner_id=PAULO,
                                             person_id=930 + i, done=True, channel="ligacao",
                                             result="nao_atendida", occurred_at=at(9, 13)))
        for i in range(5):
            deal(30 + i, 930 + i, PAULO, PRE, CONNECTED)
            move(30 + i, ANSWERED, CONNECTED, at(9), PAULO, PAULO)
            db.session.add(PipedriveActivity(id=800 + i, subject="W1 - outbound", type="enviar_mensagem",
                                             owner_id=PAULO, person_id=930 + i, done=True, channel="whatsapp",
                                             occurred_at=at(8)))
        for i in range(6):  # as ligações para quem agendou
            db.session.add(PipedriveActivity(id=900 + i, subject="Ligação para (11) 8", type="call", owner_id=MIKAEL,
                                             person_id=900 + i % 2, done=True, channel="ligacao",
                                             result="nao_atendida", occurred_at=at(1 + i, 12)))
        db.session.commit()
        panel = goals.build_panel(date(2026, 11, 1))
        table = goals.funnel_table(panel, "mes")
        team = table.team
        assert (team.meetings, team.noshow, team.lost) == (1, 1, 1)
        assert team.answered == 0 and team.decisor > team.answered  # o funil antigo passava de 100% aqui
        assert team.show_rate == pytest.approx(1 / 3)
        assert panel.month_show == pytest.approx(1 / 3)
        for step in goals.funnel_steps(team)[1:]:
            assert step.rate is None or step.rate <= 100
        for _name, f in table.rows:
            assert f.scheduled <= f.decisor
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Toques (ligações + WhatsApp)" in page and "Reagendamentos" in page and "Total de agendamentos" in page
    assert "Pela última ligação" in page and "Comparecimento" in page
    current = client.get("/metas").get_data(as_text=True)  # a meta reversa (com WhatsApp/dia) é do mês corrente
    assert "WhatsApp/dia" in current or "Nenhum SDR com meta" in current


def test_conference_page(app, setup, client):
    with app.app_context():
        paulo_gilberto()
        paulo_rogerio()
        deal(40, 940, CLOSER, SALES, HELD, add_time=at(2))  # indicação: realizada sem negócio no pré-vendas
        move(40, None, HELD, at(2), CLOSER, CLOSER)
        db.session.add(PipedriveActivity(id=600, subject="Ligação para (11) 91111-1111", type="call", owner_id=PAULO,
                                         person_id=940, done=True, channel="ligacao", result="atendida",
                                         occurred_at=at(1)))
        deal(50, 950, ADMIN, PRE, NO_ANSWER)  # lead sem SDR
        db.session.commit()
        from app.reconcile import conference
        conf = conference(date(2026, 11, 1), date(2026, 11, 30))
        held = next(c for c in conf.checks if c.indicator == "Reuniões realizadas")
        # realizadas: Gilberto e a indicação; ganhos no pré-vendas: Gilberto e Rogério (sem realizada ainda)
        assert (held.system, held.pipedrive) == (2, 2)
        assert [line.deal_id for line in conf.held_without_win] == [40]
        assert [line.deal_id for line in conf.win_without_held] == [832]
        assert held.diff == len(conf.held_without_win) - len(conf.win_without_held)
        assert [d.deal_id for d in conf.leads_without_sdr] == [50]
    page = client.get("/metas/conferencia?mes=2026-11").get_data(as_text=True)
    assert "Conferência com o Pipedrive" in page and "Motivo da diferença" in page and "sem SDR responsável" in page


def test_lost_reasons_grouped():
    variants = ["Sem interesse", "sem interesse", "SEM INTERESSE", "Sem interesse no momento.", "Não tem interesse"]
    assert {group_of(v) for v in variants} == {"Sem interesse"}
    assert group_of("Já estiveram em contato com Thiago") == group_of("Ja estiveram em contato com Thiago")
    assert group_of(".") == group_of("") == "Sem motivo"
    assert grouped(variants + ["Engajamento: Sem retorno"]) == {"Sem interesse": 5, "Engajamento: sem retorno": 1}
    flagged = {raw for raw, _count, _group in out_of_standard(variants + ["Engajamento: sem retorno", "."])}
    assert "Sem interesse" not in flagged and "SEM INTERESSE" in flagged and "." in flagged
    assert "Engajamento: sem retorno" not in flagged


def test_whatsapp_daily_goal_uses_the_same_math(app, setup, client):
    from app.models import SalesGoal
    with app.app_context():
        paulo_gilberto()  # 1 realizada do Mikael nos 90 dias
        for i in range(30):
            db.session.add(PipedriveActivity(id=1000 + i, subject="Ligação para (11) 7", type="call", owner_id=MIKAEL,
                                             person_id=900, done=True, channel="ligacao", result="nao_atendida",
                                             occurred_at=at(2 + i % 20, 12)))
            db.session.add(PipedriveActivity(id=2000 + i, subject="W1 - outbound", type="enviar_mensagem",
                                             owner_id=MIKAEL, person_id=900, done=True, channel="whatsapp",
                                             occurred_at=at(2 + i % 20, 13)))
        db.session.add(SalesGoal(owner_id=MIKAEL, month=date(2026, 12, 1), meetings=10))
        db.session.commit()
        plan = next(s for s in goals.build_panel(date(2026, 12, 1)).sdrs if s.owner_id == MIKAEL)
        assert plan.message_rate and plan.messages_per_day == -(-plan.meetings_per_day // plan.message_rate)
    assert "WhatsApp/dia" in client.get("/metas?mes=2026-12").get_data(as_text=True)


def test_stage_progression_never_over_100(app, setup, client):
    from app.models import PipedrivePipeline
    from app.pipeline import stage_progression
    with app.app_context():
        paulo_gilberto()
        paulo_rogerio()
        deal(60, 960, PAULO, PRE, NO_ANSWER)
        move(60, LEAD, NO_ANSWER, at(5), PAULO, PAULO)
        db.session.commit()
        steps = stage_progression(db.session.get(PipedrivePipeline, PRE), date(2026, 11, 1), date(2026, 11, 30))
        labels = [s.label for s in steps]
        assert labels[0] == "Lead Novo" and labels[-1] == "Ganho"
        values = [s.value for s in steps]
        assert values == sorted(values, reverse=True)  # cada etapa ≤ a anterior
        assert all(s.rate is None or s.rate <= 100 for s in steps)
        assert values[labels.index("Reunião Agendada")] == 2 and values[-1] == 2  # os dois ganhos


def test_golden_hours_and_top_performer(app, setup, client):
    from app.call_metrics import call_stats
    with app.app_context():
        for i in range(10):  # Mikael: 10 ligações, 5 atendidas; Paulo: 10 ligações, 1 atendida
            for owner, answered in ((MIKAEL, i < 5), (PAULO, i < 1)):
                db.session.add(PipedriveActivity(id=3000 + i + owner * 100, subject="Ligação para (11) 9", type="call",
                                                 owner_id=owner, person_id=990 + i, done=True, channel="ligacao",
                                                 result="atendida" if answered else "nao_atendida",
                                                 occurred_at=datetime(2026, 11, 25, 13 + i % 2)))
        db.session.commit()
        stats = call_stats(date(2026, 11, 25), date(2026, 11, 25))
        best = max(stats.by_sdr, key=lambda s: s.performance)
        assert best.owner_id == MIKAEL and best.performance == 5
    page = client.get("/ligacoes?periodo=custom&de=2026-11-25&ate=2026-11-25&todos=1").get_data(as_text=True)
    assert "hour-chart is-golden" in page and "gold-badge" in page and "Desempenho" in page
    assert "hour-chart is-golden" in client.get("/fila").get_data(as_text=True)

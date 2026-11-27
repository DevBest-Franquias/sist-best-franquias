from datetime import date, datetime, timedelta

import pytest

import app.pipeline as pipeline_module
from app.models import AppSetting, PipedriveDeal, PipedrivePipeline, db
from app.pipedrive import upsert_deal, upsert_pipeline, upsert_stage
from app.pipeline import pipeline_stats, revenue_goal
from app.pipeline_views import _number

from .test_goals import v1_deal
from .test_pipedrive import post, webhook_env  # noqa: F401 (fixture com o segredo do webhook)

# Quarta, 18/11/2026, 15h em Brasília. Semana atual começa na segunda 16/11.
NOW_UTC = datetime(2026, 11, 18, 18, 0)
TODAY = date(2026, 11, 18)


def at(day: date, hour=12):
    """Meio-dia em Brasília daquele dia, em UTC."""
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=hour + 3)


@pytest.fixture
def sales(app, monkeypatch):
    monkeypatch.setattr(pipeline_module, "utcnow", lambda: NOW_UTC)
    with app.app_context():
        upsert_pipeline({"id": 2, "name": "Vendas"})
        upsert_pipeline({"id": 1, "name": "Pré-vendas"})
        for i, name in enumerate(["Reunião realizada", "Proposta"], start=1):
            upsert_stage({"id": 20 + i, "pipeline_id": 2, "name": name, "order_nr": i})
        upsert_stage({"id": 1, "pipeline_id": 1, "name": "Lead novo", "order_nr": 1})
        deals = [
            # abertos: valor 100 mil + 50 mil; um parado há 30 dias
            dict(id=1, stage_id=21, status="open", value=100000, add_time=at(date(2026, 10, 1)),
                 stage_change_time=at(date(2026, 10, 19))),
            dict(id=2, stage_id=22, status="open", value=50000, add_time=at(date(2026, 11, 10)),
                 stage_change_time=at(date(2026, 11, 12))),
            # semana de 09/11: 1 entrou (o 2), 2 saíram -> saldo -1
            dict(id=3, stage_id=22, status="won", value=80000, add_time=at(date(2026, 9, 1)),
                 won_time=at(date(2026, 11, 11))),
            dict(id=4, stage_id=21, status="lost", lost_reason="Sem orçamento", add_time=at(date(2026, 9, 2)),
                 lost_time=at(date(2026, 11, 13))),
            # semana de 02/11: nada entrou, 1 saiu -> saldo -1
            dict(id=5, stage_id=21, status="lost", lost_reason=None, add_time=at(date(2026, 9, 3)),
                 lost_time=at(date(2026, 11, 3))),
            # semana atual (em andamento): 1 entrou
            dict(id=6, stage_id=21, status="open", value=None, add_time=at(date(2026, 11, 17)),
                 stage_change_time=at(date(2026, 11, 17))),
            # fora do funil e excluído não contam
            dict(id=7, stage_id=1, status="open", value=999, add_time=at(date(2026, 11, 17)), pipeline_id=1),
            dict(id=8, stage_id=21, status="deleted", add_time=at(date(2026, 11, 17))),
        ]
        for data in deals:
            data.setdefault("pipeline_id", 2)
            db.session.add(PipedriveDeal(owner_id=7, **data))
        db.session.commit()


def test_number_parsing():
    assert _number("150.000") == 150000
    assert _number("150.000,50") == 150000.5
    assert _number("R$ 150 mil") == 150000
    assert _number("1,5 mi") == 1500000
    assert _number("") is None
    with pytest.raises(ValueError):
        _number("muito")


def test_pipeline_stats(app, sales):
    with app.app_context():
        stats = pipeline_stats(db.session.get(PipedrivePipeline, 2))
        assert stats.open_count == 3 and stats.open_value == 169000 and stats.estimated == 1  # sem valor: R$ 19 mil
        assert [(r.stage.name, r.count, r.stale) for r in stats.stages] == [
            ("Reunião realizada", 2, 1), ("Proposta", 1, 0)]
        assert [(s.deal.id, s.days) for s in stats.stale] == [(1, 30)]
        assert len(stats.weeks) == 12 and stats.weeks[-1].start == date(2026, 11, 16)
        current = stats.weeks[-1]
        assert current.partial and current.entered == 1 and current.balance == 1
        last, before = stats.weeks[-2], stats.weeks[-3]
        assert (last.entered, last.won, last.lost) == (1, 1, 1) and last.balance == -1
        assert (before.entered, before.left) == (0, 1)
        assert stats.negative_streak == 2
        assert stats.won_90 == 1 and stats.lost_90 == 2 and round(stats.win_rate) == 33
        assert stats.avg_ticket == 80000
        assert dict(stats.reasons) == {"Sem orçamento": 1, "Sem motivo informado": 1}
        assert stats.coverage is None  # sem meta de receita


def test_page_settings_and_export(app, client, user_client, sales):
    page = user_client.get("/pipeline").get_data(as_text=True)
    # abre o funil com mais negócios abertos
    assert "Vendas · 3" in page and "Reunião realizada" in page and "Meta e limites" not in page
    assert "negativo há 2 semanas" in page and "parado(s) há mais de 14 dias" in page
    user_client.post("/pipeline/salvar", data={"funil": "2", "meta": "1"})  # 403 vira aviso
    with app.app_context():
        assert revenue_goal(2, date(2026, 11, 1)) is None

    client.post("/pipeline/salvar", data={"funil": "2", "meta": "100 mil", "cobertura": "2,5", "dias": "40",
                                          "padrao": "1"})
    with app.app_context():
        assert revenue_goal(2, date(2026, 11, 1)) == 100000
        assert AppSetting.get("pipeline.padrao") == "2"
        stats = pipeline_stats(db.session.get(PipedrivePipeline, 2))
        assert stats.coverage == 1.69 and stats.coverage_ok is False and stats.stale_total == 0
    page = client.get("/pipeline").get_data(as_text=True)
    assert "1,7x" in page and "abaixo do mínimo de 2,5x" in page and "R$ 100.000" in page
    bad = client.post("/pipeline/salvar", data={"funil": "2", "meta": "muito"}, follow_redirects=True)
    assert "Confira os números" in bad.get_data(as_text=True)

    csv = client.get("/pipeline/exportar.csv?funil=2").get_data(as_text=True)
    lines = csv.strip().splitlines()
    assert lines[0].lstrip("﻿").startswith("ID negócio;Título;Etapa") and len(lines) == 4
    assert "100000,00" in csv
    assert client.get("/pipeline?funil=1").status_code == 200


def test_page_without_deals(app, user_client):
    assert "Nenhum funil espelhado" in user_client.get("/pipeline").get_data(as_text=True)


def test_deal_value_from_webhook(app):
    hook = app.test_client()
    post(hook, v1_deal(80, 1, action="added", value=45000.5, currency="BRL"))
    post(hook, {"meta": {"action": "change", "entity": "deal", "entity_id": "80", "id": "evt-v", "version": "2.0"},
                "data": {"id": 80, "pipeline_id": 1, "stage_id": 1, "owner_id": 7, "status": "open",
                         "value": {"value": "60000"}, "currency": "BRL"}, "previous": {"value": 45000.5}})
    with app.app_context():
        deal = db.session.get(PipedriveDeal, 80)
        assert deal.value == 60000 and deal.currency == "BRL"
        assert upsert_deal({"id": 81, "stage_id": 1, "value": "abc"}).value is None


def test_goal_by_volume(app, client, sales):
    with app.app_context():
        assert pipeline_module.goal_kind(2) == "valor"  # sem etapa de reunião configurada: valor
        upsert_stage({"id": 30, "pipeline_id": 2, "name": "Reunião agendada", "order_nr": 3})
        db.session.commit()
        assert pipeline_module.goal_kind(2) == "volume"  # funil de pré-vendas: volume por padrão
    client.post("/pipeline/salvar", data={"funil": "2", "tipo_meta": "volume", "meta": "2", "cobertura": "3",
                                          "dias": "14"})
    with app.app_context():
        stats = pipeline_stats(db.session.get(PipedrivePipeline, 2))
        assert stats.goal_kind == "volume" and stats.goal == 2
        assert stats.coverage == 1.5 and stats.coverage_gap == 3  # 3 abertos de 6 necessários
    page = client.get("/pipeline?funil=2").get_data(as_text=True)
    assert "cobertura da meta de 2 negócios" in page and "faltam 3 negócio(s) abertos" in page
    client.post("/pipeline/salvar", data={"funil": "2", "tipo_meta": "valor", "meta": "100 mil", "cobertura": "3",
                                          "dias": "14"})
    with app.app_context():
        assert pipeline_stats(db.session.get(PipedrivePipeline, 2)).coverage == 1.69  # 169 mil / 100 mil


def test_default_deal_value(app, client, sales):
    client.post("/pipeline/salvar", data={"funil": "2", "tipo_meta": "valor", "meta": "", "cobertura": "3",
                                          "dias": "14", "valor_padrao": "25 mil"})
    with app.app_context():
        stats = pipeline_stats(db.session.get(PipedrivePipeline, 2))
        assert stats.default_value == 25000 and stats.open_value == 175000
    page = client.get("/pipeline?funil=2").get_data(as_text=True)
    assert "1 com valor estimado" in page
    csv = client.get("/pipeline/exportar.csv?funil=2").get_data(as_text=True)
    assert "Valor considerado" in csv and "25000,00" in csv


def test_period_filter(app, client, sales):
    with app.app_context():
        assert pipeline_stats(db.session.get(PipedrivePipeline, 2), days=30).rate_days == 30
    page = client.get("/pipeline?funil=2&dias=30").get_data(as_text=True)
    assert "taxa de ganho (nos últimos 30 dias)" in page and "nos últimos 30 dias" in page
    assert "Conversão do funil de prospecção" in page and "Reuniões realizadas" in page
    default = client.get("/pipeline?funil=2&dias=7").get_data(as_text=True)  # inválido: padrão = mês da meta
    assert "taxa de ganho (no mês)" in default and "no mês da meta" in default

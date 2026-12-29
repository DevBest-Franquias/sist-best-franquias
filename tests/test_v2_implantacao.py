"""Implantação do franqueado: o ganho do closer cria o cronograma pelo modelo, o painel por semana, as etapas com
dependências, os dados e anotações à vista do closer, e quem pode mexer em quê."""

from datetime import date, datetime, timedelta

import pytest

from app.goals import now_br
from app.v2 import crm, migrations, onb_modelo, secoes
from app.v2 import onboarding as onb
from app.v2.models import V2Lead, V2LeadEvent, V2OnbPlan, V2OnbStep

from app.models import User, db

from .conftest import login
from .test_v2 import add_user
from .test_v2_onboarding import _cargo, _signing_lead


@pytest.fixture
def cena(app):
    """Contrato ganho pelo closer: lead em implantação com a implantadora."""
    ids = {n: _cargo(app, n, c) for n, c in (("sdr1", "sdr"), ("closer1", "closer"), ("impl1", "implantador"),
                                             ("impl2", "implantador"))}
    lead_id = _signing_lead(app, ids["sdr1"], ids["closer1"])
    closer = login(app, "closer1")
    closer.post(f"/v2/crm/leads/{lead_id}/vendas", data={"etapa": "ganho", "implantador": ids["impl1"]})
    return {"lead": lead_id, "closer": closer, "impl": login(app, "impl1"), "outra": login(app, "impl2"), **ids}


def _step(lead_id, title) -> V2OnbStep:
    plan = V2OnbPlan.query.filter_by(lead_id=lead_id).one()
    return V2OnbStep.query.filter_by(plan_id=plan.id, title=title).one()


def _form(plan, step, **changes):
    data = {"titulo": step.title, "semana": step.week, "inicio": onb.day_date(plan, step.start_day).isoformat(),
            "prazo": onb.day_date(plan, step.end_day).isoformat(), "depende": step.dep_ids,
            "descricao": step.description or ""}
    return {**data, **changes}


def test_won_contract_creates_the_schedule(app, cena):
    with app.app_context():
        model = onb.default_model()
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        assert (plan.week, plan.days, plan.starts_on) == (1, 30, now_br().date())
        assert len(onb.steps(plan)) == len(onb.steps(model)) == len(onb_modelo.STEPS)
        cnpj = _step(cena["lead"], "Abertura de CNPJ / Acréscimo de CNAE")
        own = {s.id for s in onb.steps(plan)}
        assert "74.90-1-04" in cnpj.description and cnpj.dep_ids and set(cnpj.dep_ids) <= own
    page = cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    assert "Paula Lima" in page and "Em dia · dia 1 de 30" in page
    profile = cena["impl"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)
    assert "Cronograma de implantação" in profile and "Unidade do franqueado" in profile
    assert "Paula Lima" not in cena["outra"].get("/v2/onboarding/implantacao").get_data(as_text=True)


def test_board_moves_and_starts_the_funnel(app, cena):
    url = f"/v2/onboarding/implantacao/{cena['lead']}/semana"
    answer = cena["impl"].post(url, data={"semana": "3"}, headers={"X-Requested-With": "fetch"})
    assert answer.get_json() == {"week": 3}
    assert cena["impl"].post(url, data={"semana": "9"}, headers={"X-Requested-With": "fetch"}).status_code == 400
    cena["closer"].post(url, data={"semana": "4"})
    cena["outra"].post(url, data={"semana": "4"})
    with app.app_context():
        assert V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one().week == 3  # closer e outra implantadora não mexem
        assert db.session.get(V2Lead, cena["lead"]).onb_stage == "implantacao"


def test_step_done_late_and_notes_reach_the_closer(app, cena):
    lead_id = cena["lead"]
    with app.app_context():
        V2OnbPlan.query.filter_by(lead_id=lead_id).one().starts_on = now_br().date() - timedelta(days=9)
        db.session.commit()
        step_id = _step(lead_id, "Enviar mensagem de boas vindas").id
        plan = V2OnbPlan.query.filter_by(lead_id=lead_id).one()
        late = sum(1 for s in onb.steps(plan) if s.end_day < 10)
        assert late > 2
    assert f"{late} etapas atrasadas" in cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    cena["closer"].post(f"/v2/onboarding/etapas/{step_id}/concluir", data={"feita": "1"})
    with app.app_context():
        assert db.session.get(V2OnbStep, step_id).done_at is None
    cena["impl"].post(f"/v2/onboarding/etapas/{step_id}/concluir", data={"feita": "1"})
    answer = cena["impl"].post(f"/v2/onboarding/etapas/{step_id}/nota", data={"texto": "Reunião feita por vídeo"})
    assert answer.headers["Location"].endswith(f"#etapa-{step_id}")
    assert f"{late - 1} etapas atrasadas" in cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    profile = cena["closer"].get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "Reunião feita por vídeo" in profile and "Etapa concluída: Enviar mensagem" in profile
    plan = cena["closer"].get(f"/v2/crm/leads/{lead_id}/cronograma").get_data(as_text=True)
    assert "modo leitura" in plan and "Dia 10 de 30" in plan and "Nova etapa" not in plan
    window = cena["closer"].get(f"/v2/onboarding/etapas/{step_id}").get_data(as_text=True)
    assert "Reunião feita por vídeo" in window and "Salvar anotação" not in window
    assert cena["outra"].get(f"/v2/crm/leads/{lead_id}/cronograma").status_code == 404
    assert cena["outra"].get(f"/v2/onboarding/etapas/{step_id}").status_code == 404
    cena["impl"].post(f"/v2/onboarding/etapas/{step_id}/concluir", data={"feita": "0"})
    with app.app_context():
        assert db.session.get(V2OnbStep, step_id).done_at is None


def test_deadline_pushes_dependents_and_refuses_cycles(app, cena):
    lead_id, impl = cena["lead"], cena["impl"]
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=lead_id).one()
        first, free = _step(lead_id, "Acesso ao SmartAcademy"), _step(lead_id, "Atualizar COF")
        after = [_step(lead_id, "Treinamentos da SmartAcademy"), _step(lead_id, "Enviar ao franqueado acesso ao Sistema Best")]
        off = onb.days_off()  # o app também pula feriados: sem isso o teste falha quando um cai no meio (Natal, Ano-Novo)
        number = lambda s: onb.work_number(plan.starts_on, s.end_day, off)  # noqa: E731
        ids, before, still = [s.id for s in after], [number(s) for s in after], free.end_day
        first_id, free_id = first.id, free.id
        later = onb.day_date(plan, onb.work_day(plan.starts_on, number(first) + 3, off)).isoformat()
        push = _form(plan, first, prazo=later, empurrar="1")
        cycle = _form(plan, first, depende=[ids[1]])
        backwards = _form(plan, after[0], inicio=onb.day_date(plan, after[0].end_day + 1).isoformat())
    impl.post(f"/v2/onboarding/etapas/{first_id}", data=push)
    with app.app_context():
        moved = [db.session.get(V2OnbStep, i) for i in ids]
        assert [onb.work_number(plan.starts_on, s.end_day, onb.days_off()) for s in moved] == [n + 3 for n in before]
        assert all(onb.day_date(plan, s.end_day).weekday() < 5 for s in moved)
        assert db.session.get(V2OnbStep, free_id).end_day == still
        assert V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead_id,
                                        V2LeadEvent.text.like("Prazo da etapa%")).count() == 1
    assert "fecha um ciclo" in impl.post(f"/v2/onboarding/etapas/{first_id}", data=cycle,
                                         follow_redirects=True).get_data(as_text=True)
    assert "antes do início" in impl.post(f"/v2/onboarding/etapas/{ids[0]}", data=backwards,
                                          follow_redirects=True).get_data(as_text=True)
    impl.post(f"/v2/onboarding/etapas/{first_id}", data={"excluir": "1"})
    with app.app_context():
        assert db.session.get(V2OnbStep, first_id) is None
        assert all(first_id not in db.session.get(V2OnbStep, i).dep_ids for i in ids)


def test_plan_start_and_model_swap(app, cena):
    lead_id, impl = cena["lead"], cena["impl"]
    url = f"/v2/crm/leads/{lead_id}/cronograma"
    impl.post(url, data={"inicio": "2027-01-04", "dias": "45"})
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=lead_id).one()
        assert (plan.starts_on.isoformat(), plan.days) == ("2027-01-04", 45)
        assert onb.day_date(plan, _step(lead_id, "Acesso ao Bittrix").end_day) == date(2027, 1, 12)  # 6 dias úteis
        db.session.delete(onb.steps(plan)[0])
        db.session.commit()
        assert len(onb.steps(plan)) == len(onb_modelo.STEPS) - 1
    impl.post(url, data={"acao": "modelo"})
    with app.app_context():
        assert len(onb.steps(V2OnbPlan.query.filter_by(lead_id=lead_id).one())) == len(onb_modelo.STEPS)
    with app.app_context():
        step_id = onb.steps(V2OnbPlan.query.filter_by(lead_id=lead_id).one())[0].id
    impl.post(f"/v2/onboarding/etapas/{step_id}/concluir", data={"feita": "1"})
    page = impl.post(url, data={"acao": "modelo"}, follow_redirects=True).get_data(as_text=True)
    assert "já tem etapa concluída" in page


def test_standard_plan_is_edited_without_touching_running_plans(app, cena):
    """2.0.0-alfa.192: um cronograma padrão só, aberto pelo Ajustar do cronograma."""
    impl, plan_url = cena["impl"], f"/v2/crm/leads/{cena['lead']}/cronograma"
    page = impl.get(plan_url).get_data(as_text=True)
    assert 'href="/v2/onboarding/modelos"' in page and "Editar o padrão" in page and "Trocar pelo modelo" not in page
    page = impl.get("/v2/onboarding/modelos", follow_redirects=True).get_data(as_text=True)
    assert "<h1>Cronograma padrão</h1>" in page and "Modelo de onboarding para franqueados" in page
    with app.app_context():
        model_id, total = onb.default_model().id, len(onb_modelo.STEPS)
    impl.post(f"/v2/onboarding/planos/{model_id}/etapas/nova",
              data={"titulo": "Inauguração", "semana": "4", "inicio": "29", "prazo": "30", "responsavel": cena["impl2"]})
    impl.post(f"/v2/onboarding/modelos/{model_id}", data={"nome": "", "dias": "50"})  # sem nome não salva
    impl.post(f"/v2/onboarding/modelos/{model_id}", data={"nome": "Padrão da Best", "dias": "40"})
    page = impl.get(f"/v2/onboarding/modelos/{model_id}").get_data(as_text=True)
    assert "Inauguração" in page and "+29 a +30" in page and "Padrão da Best" in page
    impl.post(f"/v2/onboarding/modelos/{model_id}", data={"nome": "Padrão da Best", "dias": "40", "excluir": "1"})
    cena["closer"].post(f"/v2/onboarding/modelos/{model_id}", data={"nome": "Do closer", "dias": "40"})
    assert impl.post("/v2/onboarding/modelos", data={"nome": "Outro"}).status_code == 405
    with app.app_context():
        [model] = onb.models()  # não se cria nem se exclui
        assert (model.id, model.name, model.days, len(onb.steps(model))) == (model_id, "Padrão da Best", 40, total + 1)
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        assert plan.days == 30 and len(onb.steps(plan)) == total


def test_ficha_tem_as_semanas_do_painel(app, cena):
    lead_id, impl = cena["lead"], cena["impl"]
    url = f"/v2/crm/leads/{lead_id}"
    bar = impl.get(url).get_data(as_text=True).split('class="bp-steps"')[1].split("bp-win")[0]
    assert [f"Semana {w}" in bar for w in (1, 2, 3, 4)] == [True] * 4 and "Em implantação" not in bar
    answer = impl.post(f"/v2/onboarding/implantacao/{lead_id}/semana", data={"semana": "3", "ficha": "1"})
    assert answer.headers["Location"].endswith(url)
    with app.app_context():
        assert V2OnbPlan.query.filter_by(lead_id=lead_id).one().week == 3
        assert db.session.get(V2Lead, lead_id).onb_stage == "implantacao"
    bar = impl.get(url).get_data(as_text=True).split('class="bp-steps"')[1].split("bp-win")[0]
    assert bar.split("aria-current=step>")[1].startswith("Semana 3")
    # o closer vê as etapas do funil dele, sem mover a semana
    cena["closer"].post(f"/v2/onboarding/implantacao/{lead_id}/semana", data={"semana": "4", "ficha": "1"})
    with app.app_context():
        assert V2OnbPlan.query.filter_by(lead_id=lead_id).one().week == 3


def test_menu_do_onboarding_enxuto(app, cena):
    page = cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    nav = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert "Painel de implantação" in nav and "Atividades" in nav
    assert not any(name in nav for name in ("Funil de onboarding", "Modelos de cronograma", "Cronograma padrão", "Painel do Pipedrive"))
    assert "Concluídos e perdidos" in page and cena["impl"].get("/v2/onboarding/funil").status_code == 200


def test_unit_data_is_shared_with_the_closer(app, cena):
    lead_id, url = cena["lead"], f"/v2/crm/leads/{cena['lead']}/unidade"
    form = {"onb_unidade": "0002", "onb_cnpj": "11222333000181", "onb_custo_cnpj": "R$ 1.500,50",
            "onb_custo_total": "1.200"}
    cena["impl"].post(url, data=form)
    page = cena["closer"].get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert "11.222.333/0001-81" in page and "R$ 1.500,50" in page and "R$ 1.200,00" in page
    assert "Paula Lima • Unidade\xa00002" in cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    cena["closer"].post(url, data={"onb_unidade": "9999"})
    refused = cena["impl"].post(url, data={"onb_cnpj": "123"}, follow_redirects=True).get_data(as_text=True)
    assert "CNPJ inválido" in refused
    # o implantador também corrige os dados do franqueado
    cena["impl"].post(f"/v2/crm/leads/{lead_id}/dados", data={"nome": "Paula Lima Souza", "telefone": "21987650000",
                                                             "email": "paula@exemplo.com", "categoria": "inbound",
                                                             "confirmado": "1"})
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        assert lead.field("onb_unidade") == "0002" and lead.name == "Paula Lima Souza"


def test_old_onboarding_leads_get_a_plan_and_finished_ones_leave(app, cena, client):
    with app.app_context():
        now = now_br()
        db.session.add(V2Lead(name="Antigo Franqueado", phone="21911112222", category="inbound", sdr_stage="reuniao",
                              sdr_stage_at=now, sales_stage="ganho", sales_stage_at=now, onb_stage="implantacao",
                              onb_stage_at=now - timedelta(days=70), created_at=now, updated_at=now))
        db.session.commit()
    page = client.get("/v2/onboarding/implantacao").get_data(as_text=True)
    assert "Antigo Franqueado" in page and "41 dias de atraso" in page
    client.get("/v2/onboarding/implantacao")
    with app.app_context():
        lead = V2Lead.query.filter_by(name="Antigo Franqueado").one()
        assert V2OnbPlan.query.filter_by(lead_id=lead.id).count() == 1
        lead.onb_stage = "ganho"
        db.session.commit()
        lead_id = lead.id
    assert "Antigo Franqueado" not in client.get("/v2/onboarding/implantacao").get_data(as_text=True)
    assert client.get(f"/v2/crm/leads/{lead_id}/cronograma").status_code == 200


def test_viewer_only_reads_models(app, cena):
    user_id = add_user(app, "olheiro")
    with app.app_context():
        secoes.save_access(db.session.get(User, user_id), "implantador", [], None,
                           pages={"onboarding.implantacao": "editar", "onboarding.modelos": "ver"})
        step_id = onb.steps(onb.default_model())[0].id
    viewer = login(app, "olheiro")
    with app.app_context():
        model_id, name = onb.default_model().id, onb.default_model().name
    page = viewer.get("/v2/onboarding/modelos", follow_redirects=True).get_data(as_text=True)
    assert "<h1>Cronograma padrão</h1>" in page and 'data-dialog-open="ajustar"' not in page
    viewer.post(f"/v2/onboarding/modelos/{model_id}", data={"nome": "Não pode", "dias": "40"})
    viewer.post(f"/v2/onboarding/etapas/{step_id}", data={"excluir": "1"})
    with app.app_context():
        assert [m.name for m in onb.models()] == [name] and db.session.get(V2OnbStep, step_id) is not None


def test_migration_gives_the_new_pages_to_who_had_the_funnel(app):
    import json

    from app.v2.models import V2UserAccess

    user_id = add_user(app, "sob_medida")
    with app.app_context():
        secoes.save_access(db.session.get(User, user_id), "implantador", [], None, pages={"onboarding.funil": "ver"})
        with db.engine.begin() as conn:
            migrations._implantacao(conn)  # de novo: não cria outro modelo
        db.session.expire_all()
        assert json.loads(db.session.get(V2UserAccess, user_id).pages) == {
            "onboarding.funil": "ver", "onboarding.implantacao": "ver", "onboarding.modelos": "ver"}
        assert len(onb.models()) == 1
    assert crm.ONB_OPEN == ("inicio", "implantacao")


def test_workdays_skip_weekends():
    friday, saturday = date(2026, 12, 18), date(2026, 12, 19)
    assert [onb.work_day(friday, n) for n in (1, 2, 6, 7)] == [1, 4, 8, 11]
    assert onb.work_day(saturday, 1) == 3 and onb.work_number(saturday, 3) == 1
    assert all(onb.work_number(friday, onb.work_day(friday, n)) == n for n in range(1, 30))


def test_holidays_do_not_count():
    off = onb.DaysOff()
    # 24/12 (quinta) → Natal e fim de semana → 28/12; 31/12 → 1º de janeiro → 04/01
    assert [onb.work_day(date(2026, 12, 24), n, off) for n in (1, 2, 5, 6)] == [1, 5, 8, 12]
    assert date(2027, 2, 9) in off and date(2027, 2, 9) not in onb.DaysOff("2027-04-21")  # Carnaval fora da lista
    assert date(2027, 1, 20) in onb.DaysOff("2027-01-20") and date(2027, 4, 21) in onb.DaysOff("2027-01-20")
    start = date(2026, 12, 14)
    assert start + timedelta(days=onb.work_day(start, 30, off) - 1) == date(2027, 1, 26)  # Natal e Ano Novo no meio


def test_plan_deadline_skips_holidays_and_follows_the_list(app, cena):
    from app.models import AppSetting

    url = f"/v2/crm/leads/{cena['lead']}/cronograma"
    cena["impl"].post(url, data={"inicio": "2026-12-14", "dias": "30", "contagem": "uteis"})
    title = "Criação e configuração do Instagram"  # +9 dias úteis
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        assert plan.starts_on == date(2026, 12, 14)
        assert onb.summary(plan, onb.steps(plan), date(2026, 12, 22)).ends_on == date(2027, 1, 12)  # 30 corridos
        assert onb.day_date(plan, _step(cena["lead"], title).end_day) == date(2026, 12, 28)
        AppSetting.put("metas.feriados", "2026-12-24")  # emenda cadastrada em Metas
        db.session.commit()
    page = cena["impl"].get(url).get_data(as_text=True)
    assert "24/12 (Sem expediente)" in page and "25/12 (Natal)" in page
    cena["impl"].get("/v2/onboarding/implantacao")
    for expected in (date(2026, 12, 29), date(2026, 12, 29)):  # recalcula uma vez só
        with app.app_context():
            plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
            assert onb.day_date(plan, _step(cena["lead"], title).end_day) == expected
        cena["impl"].get("/v2/onboarding/implantacao")


def test_step_without_start_gets_one(app, cena):
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        step = _step(cena["lead"], "Acesso ao Bittrix")
        step_id, before, form = step.id, step.start_day, _form(plan, step, inicio="")
        assert before < step.end_day
    cena["impl"].post(f"/v2/onboarding/etapas/{step_id}", data=form)
    with app.app_context():
        assert db.session.get(V2OnbStep, step_id).start_day == before


def test_migration_keeps_a_dp_step_somebody_changed(app, cena):
    with app.app_context():
        step = _step(cena["lead"], onb.DP_STEP)
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        plan.starts_on = date(2026, 12, 14)
        other = _step(cena["lead"], "Contratar escritório de contabilidade")
        step.week, step.start_day, step.end_day = 2, 12, 12  # sexta 25/12, 10º dia útil sem feriados
        other.start_day = other.end_day = 5
        db.session.commit()
        with db.engine.begin() as conn:
            onb.stretch_company_model(conn, now_br())
        db.session.expire_all()
        step, other = _step(cena["lead"], onb.DP_STEP), _step(cena["lead"], "Contratar escritório de contabilidade")
        assert (step.week, onb.day_date(plan, step.end_day)) == (2, date(2026, 12, 28))
        assert other.start_day < other.end_day == 5


def test_company_model_matches_pipedrive(app):
    with app.app_context():
        model = onb.default_model()
        items = {s.title: s for s in onb.steps(model)}
        assert (model.name, model.workdays, len(items)) == (onb_modelo.NAME, True, 29)
        assert [sum(1 for s in items.values() if s.week == w) for w in onb.WEEKS] == [9, 7, 5, 8]
        assert sum(len(s.dep_ids) for s in items.values()) == 27  # 28 do Pipedrive menos DP → CNPJ
        titles = {s.id: t for t, s in items.items()}
        best = items["Enviar ao franqueado acesso ao Sistema Best"]
        assert best.end_day == 15 and {titles[d] for d in best.dep_ids} == {
            "Acesso ao Split C e Smart C", "Acesso ao Bittrix", "Acesso ao SmartAcademy", "Acesso ao HubSmart"}
        assert len(items["Planejamento e execução do evento inaugural"].subtasks) == 11
        dp, form = items[onb.DP_STEP], items["Preenchimento do formulário inicial"]
        assert (dp.week, dp.start_day, dp.end_day - form.end_day) == (1, form.end_day + 1, 3)  # até 3 dias úteis
        assert form.id in dp.dep_ids and "Abertura de CNPJ / Acréscimo de CNAE" not in {titles[d] for d in dp.dep_ids}
        for name in ("Acesso ao Bittrix", "Acesso ao HubSmart", "Acesso ao Split C e Smart C"):
            assert items[name].start_day == dp.end_day + 1
        cnpj = items["Abertura de CNPJ / Acréscimo de CNAE"]
        assert cnpj.end_day - cnpj.start_day >= 5  # a etapa vira barra


def test_subtasks_and_links(app, cena):
    impl, title = cena["impl"], "Planejamento e execução do evento inaugural"
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        step = _step(cena["lead"], title)
        step_id, form = step.id, _form(plan, step, subtarefas="Local reservado\nBuffet\n\nBuffet")
        academy = _step(cena["lead"], "Acesso ao HubSmart").id
    url = f"/v2/onboarding/etapas/{step_id}"
    cena["closer"].post(url + "/subtarefa", data={"texto": "Local reservado", "feita": "1"})
    assert "0/11 subtarefas" in impl.get(f"/v2/crm/leads/{cena['lead']}/cronograma").get_data(as_text=True)
    impl.post(url + "/subtarefa", data={"texto": "Local reservado", "feita": "1"})
    impl.post(url + "/subtarefa", data={"texto": "Não existe", "feita": "1"})
    assert "1/11" in cena["closer"].get(url).get_data(as_text=True)
    impl.post(url, data=form)  # editar a lista mantém a que já foi feita
    with app.app_context():
        assert [(i["text"], bool(i.get("at"))) for i in db.session.get(V2OnbStep, step_id).subtasks] == [
            ("Local reservado", True), ("Buffet", False)]
    page = impl.get(f"/v2/onboarding/etapas/{academy}").get_data(as_text=True)
    assert 'href="https://crm.hub-bnk.com/marketplace/app/733/"' in page and 'target="_blank"' in page


def _old_plan(name, lead_id=None, default=False, edited=False):
    at = datetime(2026, 12, 21, 9, 0)
    plan = V2OnbPlan(name=name, lead_id=lead_id, is_default=default, days=30, week=3, created_at=at,
                     starts_on=date(2026, 12, 18) if lead_id else None, updated_at=at)
    db.session.add(plan)
    db.session.flush()
    for week, title, start, end, _deps, text in onb.MODEL_SEED:
        db.session.add(V2OnbStep(plan_id=plan.id, week=week, title=title, start_day=start, end_day=end,
                                 description=text, created_at=at, updated_at=at))
    db.session.flush()
    if edited:
        onb.steps(plan)[0].done_at = at
    return plan


def test_company_model_replaces_only_what_nobody_touched(app):
    with app.app_context():
        V2OnbStep.query.delete()
        V2OnbPlan.query.delete()
        leads = [V2Lead(name=n, phone="2199999000" + str(i), category="inbound", sdr_stage="novo",
                        sdr_stage_at=now_br(), created_at=now_br(), updated_at=now_br()) for i, n in enumerate("AB")]
        db.session.add_all(leads)
        db.session.flush()
        _old_plan(onb.MODEL_NAME, default=True)
        clean, used = (_old_plan(onb.MODEL_NAME, l.id, edited=e).id for l, e in zip(leads, (False, True)))
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._modelo_onboarding(conn)
        db.session.expire_all()
        assert [(m.name, m.is_default) for m in onb.models()] == [(onb_modelo.NAME, True)]
        clean, used = db.session.get(V2OnbPlan, clean), db.session.get(V2OnbPlan, used)
        assert (clean.name, clean.week, clean.workdays, len(onb.steps(clean))) == (onb_modelo.NAME, 3, True, 29)
        assert all(onb.day_date(clean, s.end_day).weekday() < 5 for s in onb.steps(clean))
        assert (used.name, len(onb.steps(used))) == (onb.MODEL_NAME, 18)


def test_project_title_gets_the_unit(app, cena):
    lead_id = cena["lead"]
    with app.app_context():
        assert onb.project_name(db.session.get(V2Lead, lead_id)) == "Paula Lima"
    for typed in ("0042", "Unidade 0042", "unidade nº 0042"):
        cena["impl"].post(f"/v2/crm/leads/{lead_id}/unidade", data={"onb_unidade": typed})
        with app.app_context():
            assert onb.project_name(db.session.get(V2Lead, lead_id)) == "Paula Lima • Unidade\xa00042"
    for page in (f"/v2/crm/leads/{lead_id}", f"/v2/crm/leads/{lead_id}/cronograma", "/v2/onboarding/funil"):
        assert "Paula Lima • Unidade\xa00042" in cena["impl"].get(page).get_data(as_text=True)


def test_funnel_card_shows_week_and_step_without_the_closer(app, cena):
    cena["impl"].post(f"/v2/onboarding/implantacao/{cena['lead']}/semana", data={"semana": "2"})
    page = cena["impl"].get("/v2/onboarding/funil").get_data(as_text=True)
    assert "Semana 2" in page and "Enviar mensagem de boas vindas" in page and "Closer:" not in page
    assert "Closer:" not in cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    with app.app_context():
        step_id = _step(cena["lead"], "Enviar mensagem de boas vindas").id
    cena["impl"].post(f"/v2/onboarding/etapas/{step_id}/concluir", data={"feita": "1"})
    cena["impl"].get("/v2/onboarding/funil")  # a primeira visita ainda mostra o aviso "Etapa ... concluída"
    assert "Enviar mensagem de boas vindas" not in cena["impl"].get("/v2/onboarding/funil").get_data(as_text=True)


def test_step_window_speaks_for_the_implantador(app, cena):
    with app.app_context():
        step = _step(cena["lead"], "Enviar mensagem de boas vindas")
        step.description = step.description.replace("[Implantador]", "Matheus Sant'Ana")  # cronogramas já criados
        db.session.commit()
        step_id, name = step.id, db.session.get(User, cena["impl1"]).display_name
    page = cena["impl"].get(f"/v2/onboarding/etapas/{step_id}").get_data(as_text=True)
    assert "Olá, Paula!" in page and f"Meu nome é {name} e" in page
    assert "Matheus Sant" not in page.split('class="onb-edit"')[0]  # só no texto cru, dentro de Editar etapa


def test_now_line_follows_the_hour(app, cena, monkeypatch):
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        items, start = onb.steps(plan), datetime.combine(plan.starts_on, datetime.min.time())
        places = []
        for hours in (6, 18, 30):  # 6h e 18h do primeiro dia, 6h do segundo
            monkeypatch.setattr(onb, "now_br", lambda h=hours: start + timedelta(hours=h))
            chart = onb.gantt(plan, items)
            places.append(round(chart["today_left"] * chart["total"] / 100, 2))
        assert places == [0.25, 0.75, 1.25]


def test_note_marks_the_step(app, cena):
    with app.app_context():
        step_id = _step(cena["lead"], "Preenchimento do formulário inicial").id
    url = f"/v2/crm/leads/{cena['lead']}/cronograma"
    assert "has-notes" not in cena["impl"].get(url).get_data(as_text=True)
    cena["impl"].post(f"/v2/onboarding/etapas/{step_id}/nota", data={"texto": "Pediu mais prazo"})
    page = cena["impl"].get(url).get_data(as_text=True)
    assert "has-notes" in page and "1 anotação" in page


def test_board_overview_counts_the_projects(app, cena):
    page = cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)
    assert "em implantação" in page and "<b>1</b> em dia" in page and "0 de " in page
    with app.app_context():
        plan = V2OnbPlan.query.filter_by(lead_id=cena["lead"]).one()
        plan.starts_on -= timedelta(days=40)
        db.session.commit()
        cards = list(onb.cards([db.session.get(V2Lead, cena["lead"])]).values())
        view = onb.overview(cards, onb.now_br().date())
        assert view["parts"] == [("late", "Com atraso", 1)] and view["late_steps"] == view["steps"] and view["ending"] == 0
    assert "<b>1</b> com atraso" in cena["impl"].get("/v2/onboarding/implantacao").get_data(as_text=True)


def test_integrations_page_opens_with_the_cards(app, cena):
    with app.app_context():
        boss = User.query.filter_by(username="admin").first()
        if boss is None:
            boss = User(username="admin")
            db.session.add(boss)
        boss.is_admin = boss.is_superadmin = True
        boss.must_change_password = False
        boss.set_password("senha12345")
        db.session.commit()
    client = app.test_client()
    client.post("/login", data={"username": "admin", "password": "senha12345"})
    page = client.get("/v2/configuracoes/dados").get_data(as_text=True)
    for name in ("API4COM", "WhatsApp", "Envio de COF", "Pipedrive"):
        assert f"<h3>{name}</h3>" in page
    assert page.index('class="v2-apps"') < page.index("Dados do BestPipe")

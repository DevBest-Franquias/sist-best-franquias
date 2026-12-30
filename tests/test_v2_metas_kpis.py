"""2.0.0-alfa.169: Metas e KPI’s numa tela só (Liderança): metas de cada área e de cada colaborador, acompanhar e definir."""

import json
from datetime import date, timedelta

from sqlalchemy import text

from app.goals import now_br
from app.models import db
from app.v2 import kpis
from app.v2.migrations import _metas_por_area
from app.v2.models import V2Document, V2Kpi, V2KpiGoal, V2Lead, V2LeadEvent, V2UserAccess

from .conftest import login
from .test_v2_atividades import add_user

URL = "/v2/gestao/metas"


def _month():
    return now_br().date().replace(day=1)


def _new(client, area, indicator, value="", people=None, start=None, end=None, **extra):
    start = start or _month()
    data = {"area": area, "indicador": indicator, "de": start.strftime("%Y-%m"), "ate": (end or start).strftime("%Y-%m"),
            "meta_area": value, **{f"meta_u{k}": v for k, v in (people or {}).items()}, **extra}
    return client.post(f"{URL}/nova", data=data, follow_redirects=True).get_data(as_text=True)


def _goals(app, **where):
    with app.app_context():
        return {(g.person, g.year, g.month): (g.target, g.actual) for g in V2KpiGoal.query.filter_by(**where)}


def test_uma_tela_so_no_menu(app, client):
    page = client.get(URL).get_data(as_text=True)
    nav = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert "<h1>Metas e KPI’s</h1>" in page and nav.count(">Metas e KPI’s<") == 1 and ">Metas do time<" not in nav
    for tab in (">Acompanhar<", ">Definir metas<", ">Simulador de produtividade<"):
        assert tab in page
    old = client.get("/v2/crm/metas?funcao=operacao&mes=2026-12")
    assert old.headers["Location"].endswith("/v2/gestao/metas?mes=2026-12")
    sim = client.get("/v2/gestao/simulador").get_data(as_text=True)
    assert 'aria-selected="true" href="/v2/gestao/simulador"' in sim
    assert 'is-active" href="/v2/gestao/metas"' in sim.split('class="v2-nav"')[1].split("</nav>")[0]
    add_user(app, "sdr", pd_role="sdr")
    sdr = login(app, "sdr")  # quem não é da liderança segue só com as próprias
    assert "Metas e KPI’s · Sdr" in sdr.get("/v2/crm/metas?funcao=operacao").get_data(as_text=True)
    assert sdr.post(f"{URL}/nova", data={"area": "sdr"}).status_code in (302, 403, 404)
    with app.app_context():
        assert V2Kpi.query.count() == 0


def test_meta_da_area_e_de_cada_colaborador(app, client):
    ana, bia = add_user(app, "ana", pd_role="sdr"), add_user(app, "bia", pd_role="sdr")
    month = _month()
    form = client.get(f"{URL}/nova?area=sdr").get_data(as_text=True)
    assert "Reuniões agendadas" in form and f'name="meta_u{ana}"' in form and 'data-goal-part="marketing" hidden disabled' in form
    page = _new(client, "sdr", "m:meet", "40", {ana: "25", bia: ""})
    assert "Meta de Reuniões agendadas salva em SDR" in page and 'value="40"' in page
    _new(client, "sdr", "m:calls", "", {ana: "100", bia: "50,5"})
    with app.app_context():
        assert V2Kpi.query.count() == 2
    page = client.get(URL).get_data(as_text=True)
    assert "de 40</span>" in page and "de 150,5</span>" in page  # sem a da área, vale a soma dos colaboradores
    assert "/ 25</small>" in page and "sem meta</small>" in page and "Áreas sem meta em" in page
    who = client.get(f"{URL}?por=colaborador").get_data(as_text=True)
    assert "kp-person" in who and "Reuniões agendadas" in who
    one = client.get(f"{URL}?pessoa=u{ana}").get_data(as_text=True)
    assert "<h2>Ana</h2>" in one and "de 25</span>" in one and "de 100</span>" in one and "de 40</span>" not in one
    assert client.get(f"{URL}?pessoa=u99999").status_code == 404
    # a tela do SDR mostra as mesmas metas, e a pessoa vê só as dela
    assert "de 40</span>" in client.get("/v2/crm/metas?funcao=sdr").get_data(as_text=True)
    mine = login(app, "ana").get("/v2/crm/metas").get_data(as_text=True)
    assert "de 25</span>" in mine and "de 40</span>" not in mine and "Por colaborador" not in mine
    # o mesmo indicador de novo atualiza; não cria outro
    _new(client, "sdr", "m:meet", "44", end=(month + timedelta(days=62)).replace(day=1))
    with app.app_context():
        meet = V2Kpi.query.filter_by(metric="meet").one().id
    saved = _goals(app, kpi_id=meet)
    assert saved[("", month.year, month.month)][0] == 44 and saved[(f"u{ana}", month.year, month.month)][0] == 25
    assert len([k for k in saved if k[0] == ""]) == 3


def test_recusas_nao_gravam_nada(app, client):
    add_user(app, "ana", pd_role="sdr")
    later = (_month() + timedelta(days=40)).replace(day=1)
    assert "Preencha o indicador da área" in _new(client, "sdr", "m:meet")
    assert "Use números" in _new(client, "sdr", "m:meet", "abc")
    assert "Escolha o objetivo" in _new(client, "sdr", "m:c_won", "3")
    assert "vem antes do primeiro" in _new(client, "sdr", "m:meet", "3", start=later, end=_month())
    assert "Informe o nome" in _new(client, "marketing", "novo", "3", nome=" ")
    assert "já tem reunioes agendadas" in _new(client, "sdr", "novo", "3", nome="reunioes agendadas")
    assert "Escolha quem é a outra pessoa" in _new(client, "sdr", "m:meet", "", meta_outra="5")
    assert client.post(f"{URL}/nova", data={"area": "x"}).status_code == 400
    with app.app_context():
        assert V2Kpi.query.count() == 0 and V2KpiGoal.query.count() == 0


def test_indicador_lancado_a_mao(app, client):
    cadu = add_user(app, "cadu", pd_role="closer")  # Marketing não tem função: a pessoa entra por Outra pessoa
    month = _month()
    page = _new(client, "marketing", "novo", "200", nome="Leads gerados", outra=cadu, meta_outra="80")
    assert "Leads gerados" in page and "Resultado lançado à mão" in page and "Cadu" in page
    with app.app_context():
        kpi = V2Kpi.query.one().id
    url = f"{URL}/{kpi}/resultado?mes={month:%Y-%m}"
    assert "Ainda não lançado" in client.get(URL).get_data(as_text=True)
    modal = client.get(url).get_data(as_text=True)
    assert "Área inteira" in modal and "meta 80" in modal
    client.post(url, data={"mes": f"{month:%Y-%m}", "r_area": "", f"r_u{cadu}": "60"})
    page = client.get(f"{URL}?area=marketing").get_data(as_text=True)
    assert "<b>60</b><span>de 200</span><em>30%</em>" in page and "Em andamento" in page  # soma dos colaboradores
    client.post(url, data={"mes": f"{month:%Y-%m}", "r_area": "210", f"r_u{cadu}": "60"})
    assert "Meta batida" in client.get(f"{URL}?area=marketing").get_data(as_text=True)
    assert _goals(app)[("", month.year, month.month)] == (200, 210)
    # editar e excluir (as metas ficam guardadas)
    client.post(f"{URL}/{kpi}/editar", data={"nome": "Custo por lead", "unidade": "brl", "sentido": "menor"})
    page = client.get(f"{URL}?area=marketing").get_data(as_text=True)
    assert "Custo por lead" in page and "R$ 210" in page and "Acima da meta" in page
    client.post(f"{URL}/{kpi}/excluir", follow_redirects=True)
    assert "Custo por lead" not in client.get(f"{URL}?area=marketing").get_data(as_text=True)
    assert client.get(url).status_code == 404 and len(_goals(app)) == 2


def test_grade_do_ano(app, client):
    ana, bia = add_user(app, "ana", pd_role="sdr"), add_user(app, "bia", pd_role="closer")
    _new(client, "sdr", "m:meet", "20", {ana: "10"}, start=date(2027, 1, 1), end=date(2027, 12, 1))
    with app.app_context():
        kpi = V2Kpi.query.one().id
    page = client.get(f"{URL}?ver=definir&area=sdr&ano=2027").get_data(as_text=True)
    assert 'aria-label="Ana, Jan"' in page and page.count('value="20"') == 12 and ">240<" in page
    form = {"kpi": kpi, "ano": 2027, "m:area:0": "1.000", f"m:u{ana}:0": "12,5", f"m:u{ana}:1": "", f"m:u{bia}:0": "9"}
    page = client.post(f"{URL}/salvar", data=form, follow_redirects=True).get_data(as_text=True)
    assert "salvas" in page and 'value="12,5"' in page and 'value="1.000"' in page
    saved = _goals(app)
    assert saved[("", 2027, 1)][0] == 1000 and saved[(f"u{ana}", 2027, 1)][0] == 12.5
    assert (f"u{ana}", 2027, 2) not in saved and (f"u{bia}", 2027, 1) not in saved  # vazio sai; quem não é da área, ignorado
    assert "não são números" in client.post(f"{URL}/salvar", data={**form, "m:area:0": "abc", f"m:u{ana}:0": "1"},
                                              follow_redirects=True).get_data(as_text=True)
    assert _goals(app)[(f"u{ana}", 2027, 1)][0] == 12.5
    assert client.post(f"{URL}/salvar", data={"kpi": kpi, "ano": 2027, "m:x:12": "1"}).status_code == 400
    assert client.post(f"{URL}/salvar", data={"kpi": kpi, "ano": 1}).status_code == 400
    assert client.post(f"{URL}/salvar", data={"kpi": 999, "ano": 2027}).status_code == 404
    assert client.get(f"{URL}?ver=definir&ano=99999").status_code == 404


def test_franqueados_implantados_sao_medidos(app, client):
    ivo = add_user(app, "ivo", pd_role=None)
    with app.app_context():
        db.session.add(V2UserAccess(user_id=ivo, profile="implantador"))
        lead = V2Lead(name="Rita", phone="21999990000", impl_id=ivo, onb_stage="ganho", sdr_stage="novo",
                      sdr_stage_at=now_br(), created_at=now_br(), updated_at=now_br())
        db.session.add(lead)
        db.session.flush()
        db.session.add(V2LeadEvent(lead_id=lead.id, kind="etapa", funnel="onboarding", from_stage="implantacao",
                                   to_stage="ganho", at=now_br()))
        db.session.commit()
    _new(client, "onboarding", "m:o_done", "2", {ivo: "1"})
    page = client.get(f"{URL}?area=onboarding").get_data(as_text=True)
    assert "<b>1</b><span>de 2</span><em>50%</em>" in page
    assert "<b>1</b><span>de 1</span><em>100%</em>" in client.get(f"{URL}?pessoa=u{ivo}").get_data(as_text=True)


def test_metas_antigas_sao_trazidas(app):
    ana = add_user(app, "ana", pd_role="sdr")
    with app.app_context():
        for collection, doc_id, data in [
            ("equipes", "sdr", {"indicador": "reuniões agendadas"}),
            ("metas", "2026-sdr-time", {"ano": 2026, "equipe": "sdr", "tipo": "time", "m": [40] * 12}),
            ("metas", "c1", {"ano": 2026, "equipe": "sdr", "tipo": "colab", "nome": "Aná", "ordem": 1, "m": [25, None, 0]}),
            ("metas", "c2", {"ano": 2026, "equipe": "sdr", "tipo": "colab", "nome": "Bruno Lá", "ordem": 2, "m": [3]}),
            ("metas", "c3", {"ano": 2026, "equipe": "closer", "tipo": "colab", "nome": "Zeca", "ordem": 1, "m": []})]:
            db.session.add(V2Document(space="simulador", collection=collection, doc_id=doc_id, data=json.dumps(data)))
        db.session.get(V2UserAccess, ana).pages = json.dumps({"crm.metas_operacao": "editar"})
        db.session.commit()
        with db.engine.begin() as conn:
            _metas_por_area(conn)
        kpi = V2Kpi.query.one()  # closer sem nenhum valor: nada criado
        assert (kpi.area, kpi.name, kpi.metric) == ("sdr", "Reuniões agendadas", "meet")
        view = kpis.load(2026)["sdr"][0]
        assert view.months("") == [40] * 12 and view.months(f"u{ana}")[:3] == [25, None, 0]
        assert view.target("n:Bruno Lá", 1) == 3
        assert json.loads(db.session.execute(text("SELECT pages FROM v2_user_access WHERE pages IS NOT NULL")).scalar()) == {"gestao.metas": "ver"}
        assert V2Document.query.filter_by(space="simulador").count() == 5  # o antigo continua guardado
    page = login(app, "admin").get(f"{URL}?ver=definir&area=sdr&ano=2026").get_data(as_text=True)
    assert "Bruno Lá" in page and "sem usuário" in page


def test_objetivo_descricao_e_unidade(app, client):
    """2.0.0-alfa.177: Objetivo, Descrição da meta e Indicador em número, % ou R$."""
    ana = add_user(app, "ana", pd_role="sdr")
    form = client.get(f"{URL}/nova?area=sdr").get_data(as_text=True).split("data-new-goal")[1].split("</form>")[0]
    order = [form.index(x) for x in ("<span>Objetivo</span>", "<span>Descrição da meta</span>", "<span>De</span>", ">Indicador</label>")]
    assert order == sorted(order) and "Meta da área por mês" not in form and "Porcentagem (%)" in form
    _new(client, "sdr", "novo", "100", {ana: "100"}, nome="SLA de atendimento", unidade="pct", descricao="Responder  em 1 hora")
    page = client.get(f"{URL}?area=sdr").get_data(as_text=True)
    assert "de 100%</span>" in page and "Responder em 1 hora" in page
    # objetivo medido: a unidade é a dele, e a descrição se edita depois
    _new(client, "sdr", "m:meet", "40", unidade="pct", descricao="Leads do varejo")
    with app.app_context():
        meet = V2Kpi.query.filter_by(metric="meet").one()
        assert (meet.unit, meet.note, meet.tracked) == ("", "Leads do varejo", False)
        meet = meet.id
    assert 'data-note="Leads do varejo"' in client.get(f"{URL}/nova?area=sdr").get_data(as_text=True)
    modal = client.get(f"{URL}/{meet}/editar").get_data(as_text=True)
    assert 'name="descricao"' in modal and 'name="nome"' not in modal
    client.post(f"{URL}/{meet}/editar", data={"nome": "Outro", "unidade": "brl", "descricao": "Leads de clínicas"})
    with app.app_context():
        kpi = db.session.get(V2Kpi, meet)
        assert (kpi.name, kpi.unit, kpi.note) == ("Reuniões agendadas", "", "Leads de clínicas")


def test_novo_kpi(app, client):
    """2.0.0-alfa.177: o KPI aparece todo mês, mesmo sem meta, e também pode ser o objetivo de uma meta."""
    ana, month = add_user(app, "ana", pd_role="sdr"), _month()
    assert "/v2/gestao/metas/kpi" in client.get(f"{URL}?ver=definir").get_data(as_text=True)
    assert 'name="nome"' in client.get(f"{URL}/kpi?area=sdr").get_data(as_text=True)
    data = {"area": "sdr", "nome": "SLA de resposta", "descricao": "Em até 1 hora", "unidade": "pct", "sentido": "maior"}
    assert "Preencha o indicador da área" in client.post(f"{URL}/kpi", data=data, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert V2Kpi.query.count() == 0  # 2.0.0-alfa.267: sem número, não cria
    ahead = f"{month + timedelta(days=32):%Y-%m}"  # a meta começa no mês que vem: neste mês o KPI aparece sem meta
    data |= {"de": ahead, "ate": ahead, "meta_area": "90"}
    page = client.post(f"{URL}/kpi", data=data, follow_redirects=True).get_data(as_text=True)
    assert "KPI SLA de resposta criado em SDR" in page and '<span class="bp-bd brand">KPI</span>' in page and "Em até 1 hora" in page
    assert "já tem SLA de resposta" in client.post(f"{URL}/kpi", data=data, follow_redirects=True).get_data(as_text=True)
    assert "Informe o nome do KPI" in client.post(f"{URL}/kpi", data=data | {"nome": ""}, follow_redirects=True).get_data(as_text=True)
    assert client.post(f"{URL}/kpi", data={"area": "x", "nome": "A"}).status_code == 400
    with app.app_context():
        kpi = V2Kpi.query.one().id
    card = client.get(f"{URL}?area=sdr").get_data(as_text=True).split('class="kp-cards"')[1].split("</article>")[0]
    assert "SLA de resposta" in card and "Sem meta" in card and "Ainda não lançado" in card and "Lançar resultado" in card
    assert "SLA de resposta" not in client.get(f"{URL}?pessoa=u{ana}").get_data(as_text=True)
    client.post(f"{URL}/{kpi}/resultado", data={"mes": f"{month:%Y-%m}", "r_area": "92,5", f"r_u{ana}": "90"})
    assert "<b>92,5%</b>" in client.get(f"{URL}?area=sdr").get_data(as_text=True)
    assert "<b>90%</b>" in client.get(f"{URL}?pessoa=u{ana}").get_data(as_text=True)
    _new(client, "sdr", f"k:{kpi}", "95")
    assert "de 95%</span>" in client.get(f"{URL}?area=sdr").get_data(as_text=True)
    with app.app_context():
        assert V2Kpi.query.count() == 1
    assert login(app, "ana").post(f"{URL}/kpi", data=dict(data, nome="Outro")).status_code in (302, 403, 404)
    with app.app_context():
        assert V2Kpi.query.count() == 1


def test_novo_kpi_com_indicadores(app, client):
    """2.0.0-alfa.266: Novo KPI tem o período e os indicadores do time e de cada colaborador, como Nova meta."""
    ana, bia = add_user(app, "ana", pd_role="sdr"), add_user(app, "bia", pd_role="closer")
    page = client.get(f"{URL}/kpi?area=sdr").get_data(as_text=True)
    for name in ("de", "ate", "meta_area", f"meta_u{ana}", "unidade", "sentido", "outra", "meta_outra"):
        assert page.count(f'name="{name}"') == 1, name
    assert "v2-metas.js" in page and "data-new-goal" in page
    data = {"area": "sdr", "nome": "Show", "unidade": "pct", "sentido": "maior", "de": "2027-01", "ate": "2027-03", "meta_area": "80",
            f"meta_u{ana}": "70", "outra": bia, "meta_outra": "60,5"}
    for wrong, text in (({"meta_area": "abc"}, "Use números"), ({"ate": "2026-12"}, "antes do primeiro"), ({"de": ""}, "Escolha o período"),
                        ({"outra": ""}, "outra pessoa")):
        assert text in client.post(f"{URL}/kpi", data=data | wrong, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert V2Kpi.query.count() == 0  # um erro não deixa o KPI criado
    assert "ano=2027" in client.post(f"{URL}/kpi", data=data).headers["Location"]
    with app.app_context():
        kpi = V2Kpi.query.one()
        assert (kpi.name, kpi.unit, kpi.tracked) == ("Show", "pct", True)
        goals = {(g.person, g.month): g.target for g in V2KpiGoal.query.filter_by(kpi_id=kpi.id, year=2027)}
    assert goals == {(p, m): v for p, v in (("", 80), (f"u{ana}", 70), (f"u{bia}", 60.5)) for m in (1, 2, 3)}

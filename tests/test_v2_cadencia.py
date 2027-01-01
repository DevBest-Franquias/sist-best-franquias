"""2.0.0-alfa.268: atividades padronizadas da cadência, por pipeline, com gatilho, responsável, D+N e horário."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.models import User, db
from app.v2 import atividades as at
from app.v2 import cadencia
from app.v2.models import V2Activity, V2CadenceTask, V2Lead, V2Template

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _new_lead, add_user

URL = "/v2/crm/cadencias"
BASE = {"pipeline": "sdr", "tipo": "ligacao", "titulo": "Ligação A", "responsavel": "sdr", "gatilho": "etapa", "etapa_sdr": "retorno",
        "dias": "0", "contagem": "corridos", "horario": "mesmo", "situacao": "ativa"}


def _task(app, client, **data):
    client.post(f"{URL}/atividade", data=BASE | data)
    with app.app_context():
        return V2CadenceTask.query.order_by(V2CadenceTask.id.desc()).first().id


def _cad(lead_id):
    """(título, em aberto, etapa) do que a cadência criou no lead."""
    return [(a.title, a.is_open, a.cadence_stage) for a in V2Activity.query.filter(
        V2Activity.lead_id == lead_id, V2Activity.cadence_task_id.isnot(None)).order_by(V2Activity.id)]


@pytest.fixture
def cena(app, client):
    """Lead do SDR em Tentativa de contato."""
    sdr = add_user(app, "sergio", pd_role="sdr")
    lead_id = _new_lead(app, client).id
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        lead.sdr_id, lead.sdr_stage = sdr, "tentativa"
        db.session.commit()
    return SimpleNamespace(admin=client, sdr=sdr, lead=lead_id, move=lambda who, to: who.post(
        f"/v2/crm/leads/{lead_id}/etapa", data={"etapa": to, "motivo": "Sem interesse no momento"}))


def test_cadastro_e_tela(app, client):
    page = client.get(URL).get_data(as_text=True)
    for text in ("Tentativa de contato", "Reunião realizada", "T1 - Primeira tentativa de ligação", "Do sistema", "Nova atividade", "Cadências anteriores", "Horário de operação"):
        assert text in page
    assert "Lead novo</h3>" not in page and "Aguardando COF" in client.get(f"{URL}?pipeline=vendas").get_data(as_text=True)
    form = client.get(f"{URL}/atividade?pipeline=sdr&etapa=retorno").get_data(as_text=True)
    assert "D +" in form and '<option value="retorno" selected>' in form and '<option value="teste" selected>' in form
    first = _task(app, client, dias="1", horario="fixo", hora="10:30")
    second = _task(app, client, titulo="Mensagem B", tipo="whatsapp", mensagem=_template(app), gatilho="atividade", depois_sdr=first,
                   horario="depois", minutos="45", situacao="teste")
    page = client.get(URL).get_data(as_text=True)
    assert "D+1 dia corrido · às 10:30 · SDR do lead" in page and "D+0 · 45 min depois" in page and "--n:1" in page
    assert "Mensagem B" in client.get(f"{URL}/atividade?id={second}").get_data(as_text=True)
    # quem não é do time vê só as ativas e não cadastra
    add_user(app, "sergio", pd_role="sdr")
    sdr = login(app, "sergio")
    page = sdr.get(URL).get_data(as_text=True)
    assert "Ligação A" in page and "Mensagem B" not in page and "Nova atividade" not in page
    assert sdr.get(f"{URL}/atividade").status_code in (302, 403)
    for path in ("", f"/{first}/situacao", f"/{first}/excluir"):
        assert sdr.post(f"{URL}/atividade{path}", data=BASE | {"situacao": "pausada"}).status_code in (302, 403)
    with app.app_context():
        assert V2CadenceTask.query.count() == 2 and db.session.get(V2CadenceTask, first).status == "ativa"
    # a de baixo depende da de cima
    assert "criada depois desta" in client.post(f"{URL}/atividade/{first}/excluir", follow_redirects=True).get_data(as_text=True)
    client.post(f"{URL}/atividade/{second}/situacao", data={"situacao": "pausada"})
    with app.app_context():
        assert db.session.get(V2CadenceTask, second).status == "pausada"
    client.post(f"{URL}/atividade/{second}/excluir")
    client.post(f"{URL}/atividade/{first}/excluir")
    with app.app_context():
        assert V2CadenceTask.query.count() == 0


def _template(app):
    with app.app_context():
        return V2Template.query.filter_by(key="t4").one().id


@pytest.mark.parametrize("wrong, text", (
    ({"titulo": " "}, "o que fazer"), ({"tipo": "x"}, "tipo da atividade"), ({"tipo": "whatsapp"}, "mensagem de WhatsApp"),
    ({"responsavel": "pessoa"}, "usuário responsável"), ({"etapa_sdr": "novo"}, "etapa do Kanban"), ({"etapa_sdr": "cof"}, "etapa do Kanban"),
    ({"gatilho": "atividade"}, "depois de qual"), ({"dias": "-1"}, "D +"), ({"dias": "x"}, "D +"), ({"contagem": ""}, "dias úteis ou corridos"), ({"horario": "fixo", "hora": ""}, "horário certo"),
    ({"horario": "depois", "minutos": "9999"}, "Minutos depois")))
def test_cadastro_recusa(app, client, wrong, text):
    assert text in client.post(f"{URL}/atividade", data=BASE | wrong, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert V2CadenceTask.query.count() == 0


def test_nao_depende_de_si_mesma(app, client):
    first = _task(app, client)
    second = _task(app, client, titulo="B", gatilho="atividade", depois_sdr=first)
    for target in (first, second):
        page = client.post(f"{URL}/atividade", data=BASE | {"id": first, "gatilho": "atividade", "depois_sdr": target}, follow_redirects=True)
        assert "já vem depois desta" in page.get_data(as_text=True)
    page = client.post(f"{URL}/atividade", data=BASE | {"id": first, "pipeline": "vendas", "etapa_vendas": "cof"}, follow_redirects=True)
    assert "antes de trocar o pipeline" in page.get_data(as_text=True)


def test_entrar_na_etapa_encerrar_e_sair(app, cena):
    first = _task(app, cena.admin)
    _task(app, cena.admin, titulo="Ligação D3", dias="3")
    _task(app, cena.admin, titulo="Ligação B", gatilho="atividade", depois_sdr=first, dias="1", horario="fixo", hora="10:00")
    cena.move(login(app, "sergio"), "retorno")
    with app.app_context():
        assert _cad(cena.lead) == [("Ligação A", True, "sdr:retorno"), ("Ligação D3", True, "sdr:retorno")]
        act = V2Activity.query.filter_by(cadence_task_id=first).one()
        assert act.owner_id == cena.sdr and at.in_op(act.due_at, cena.sdr)
        act_id = act.id
    page = cena.admin.get(f"/v2/crm/atividades/{act_id}/concluir").get_data(as_text=True)
    assert "Criada automaticamente pela cadência" in page and "Ligação B" in page
    login(app, "sergio").post(f"/v2/crm/atividades/{act_id}/concluir", data={"resultado": "nao_con:caixa"})
    with app.app_context():
        assert db.session.get(V2Activity, act_id).done
        assert [t for t, is_open, _s in _cad(cena.lead) if is_open] == ["Ligação D3", "Ligação B"]
        # a cadência ocupa o lugar da nova tentativa automática
        assert not V2Activity.query.filter(V2Activity.lead_id == cena.lead, V2Activity.title.like("Nova tentativa%")).count()
        assert V2Activity.query.filter_by(title="Ligação B").one().due_at.strftime("%H:%M") == "10:00"
    cena.move(cena.admin, "perdido")
    with app.app_context():
        assert not [t for t, is_open, _s in _cad(cena.lead) if is_open]


def test_mudar_de_etapa_para_a_sequencia(app, cena):
    first = _task(app, cena.admin)
    _task(app, cena.admin, titulo="Ligação B", gatilho="atividade", depois_sdr=first)
    cena.move(cena.admin, "retorno")
    with app.app_context():
        act_id = V2Activity.query.filter_by(cadence_task_id=first).one().id
    cena.admin.post(f"/v2/crm/atividades/{act_id}/concluir", data={"resultado": "invalido"})  # vai para Perdido
    with app.app_context():
        assert [t for t, _o, _s in _cad(cena.lead)] == ["Ligação A"] and db.session.get(V2Activity, act_id).done


def test_em_teste_so_com_admin_e_pausada_nunca(app, cena):
    _task(app, cena.admin, titulo="Teste", situacao="teste")
    _task(app, cena.admin, titulo="Pausada", situacao="pausada")
    cena.move(login(app, "sergio"), "retorno")
    with app.app_context():
        assert _cad(cena.lead) == []
        db.session.get(V2Lead, cena.lead).sdr_stage = "tentativa"
        db.session.commit()
    cena.move(cena.admin, "retorno")
    with app.app_context():
        assert [t for t, _o, _s in _cad(cena.lead)] == ["Teste"]


def test_responsavel(app, cena):
    bia = add_user(app, "bia", pd_role="closer")
    for rule, extra in (("quem", {}), ("closer", {}), ("pessoa", {"pessoa": bia})):
        _task(app, cena.admin, titulo=rule, responsavel=rule, **extra)
    cena.move(cena.admin, "retorno")
    with app.app_context():
        admin = User.query.filter_by(username="admin").one().id
        owners = {a.title: a.owner_id for a in V2Activity.query.filter(V2Activity.cadence_task_id.isnot(None))}
        assert owners == {"quem": admin, "closer": cena.sdr, "pessoa": bia}  # lead sem closer: fica com quem cuida dele


def test_reuniao_agendada_e_pipeline_closer(app, client):
    """A da nova etapa continua aberta depois do agendamento; a da etapa antiga, marcada para frente, sai."""
    _task(app, client, titulo="Antiga", etapa_sdr="tentativa", dias="5")
    _task(app, client, titulo="Preparar", etapa_sdr="reuniao")
    _task(app, client, titulo="Estudar o lead", pipeline="vendas", etapa_vendas="reuniao", responsavel="closer")
    _admin, lead, _meeting = _setup(app)
    with app.app_context():
        found = {t: (is_open, s) for t, is_open, s in _cad(lead.id)}
        assert found == {"Antiga": (False, "sdr:tentativa"), "Preparar": (True, "sdr:reuniao"), "Estudar o lead": (True, "vendas:reuniao")}
        act = V2Activity.query.filter_by(title="Estudar o lead").one()
        row = db.session.get(V2Lead, lead.id)
        assert act.owner_id == row.closer_id and at.funnel_of(act, row) == "vendas" and not at.before_meeting(act, row)


def test_whatsapp_sem_resposta_segue_a_cadencia(app, cena):
    first = _task(app, cena.admin, titulo="Mensagem", tipo="whatsapp", mensagem=_template(app), etapa_sdr="retorno")
    _task(app, cena.admin, titulo="Ligar depois", gatilho="atividade", depois_sdr=first)
    cena.move(cena.admin, "retorno")
    with app.app_context():
        lead, act = db.session.get(V2Lead, cena.lead), V2Activity.query.filter_by(cadence_task_id=first).one()
        assert not at.wa_locked(lead, act) and "a cadência segue" in at.reply_tip(act, lead)
        assert "feita" in [r.id for r in at.results_for(act, lead)]
        act.wait_from, act.due_at = datetime(2026, 1, 5, 9), datetime(2026, 1, 7, 18)
        db.session.commit()
        assert at.expire_whatsapp() == 1
        assert lead.sdr_stage == "retorno" and act.done and [t for t, o, _s in _cad(cena.lead) if o] == ["Ligar depois"]


SEG = datetime(2026, 11, 9, 10, 20)  # segunda-feira


@pytest.mark.parametrize("days, rule, value, now, expected", (
    (0, "mesmo", "", SEG, "09/11 10:35"), (1, "mesmo", "", SEG, "10/11 10:20"), (0, "depois", "120", SEG, "09/11 12:20"),
    (0, "fixo", "15:00", SEG, "09/11 15:00"), (0, "fixo", "09:30", SEG, "10/11 09:30"), (5, "fixo", "15:00", SEG, "16/11 15:00"),
    (2, "inicio", "", SEG, "11/11 09:00"), (0, "inicio", "", SEG, "10/11 09:00"), (0, "turno", "", SEG, "09/11 14:00"),
    (1, "turno", "", SEG + timedelta(hours=5), "10/11 09:00"), (0, "turno", "", SEG + timedelta(hours=5), "10/11 09:00"),
    (0, "depois", "600", SEG, "10/11 09:00")))
def test_prazo(app, days, rule, value, now, expected):
    with app.app_context():
        task = V2CadenceTask(days=days, business_days=False, time_rule=rule, time_value=value)
        assert cadencia.due(task, None, now).strftime("%d/%m %H:%M") == expected


def test_lista_mostra_tipo_e_mensagem(app, client):
    """2.0.0-alfa.269: tipo de cada atividade e, nas de WhatsApp, a mensagem vinculada, que pode ser trocada ali."""
    t4 = _template(app)
    task = _task(app, client, titulo="Mandar novidade", tipo="whatsapp", mensagem=t4)
    _task(app, client, titulo="Ligar já")
    page = client.get(URL).get_data(as_text=True)

    def row(title, page=page):
        return page.split(f"<b>{title}</b>")[1].split('<div class="cad-row')[0]

    assert ">Ligação</span>" in row("Ligar já") and "cad-msg" not in row("Ligar já")
    assert ">WhatsApp</span>" in row("Mandar novidade") and f'value="{t4}" selected' in row("Mandar novidade")
    assert ">Ligação</span>" in row("T1 - Primeira tentativa de ligação")
    assert 'name="msg_wa_send"' in row("Enviar WhatsApp") and "Ligação + WhatsApp" in row("Reagendar reunião")
    closer = client.get(f"{URL}?pipeline=vendas").get_data(as_text=True)
    assert "WhatsApp da COF" in row("Enviar COF", closer) and ">Videoconferência</span>" in row("Reunião com o potencial franqueado", closer)
    assert 'name="msg_onb_inicio"' in client.get(f"{URL}?pipeline=onboarding").get_data(as_text=True)
    # a mensagem em uso não some; depois de trocada, pode
    assert "vinculada à atividade Mandar novidade" in client.post(f"/v2/crm/mensagens/{t4}/excluir", follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        t5 = V2Template.query.filter_by(key="t5").one().id
    resp = client.post("/v2/crm/mensagens/atividades", data={f"msg_task_{task}": t5, "voltar": f"{URL}?pipeline=sdr"})
    assert resp.headers["Location"].endswith(f"{URL}?pipeline=sdr")
    client.post(f"/v2/crm/mensagens/{t4}/excluir")
    with app.app_context():
        assert db.session.get(V2CadenceTask, task).template_id == t5 and db.session.get(V2Template, t4) is None


SEX = datetime(2026, 11, 13, 10, 20)  # sexta-feira; 20/11 (sexta seguinte) é feriado nacional


@pytest.mark.parametrize("days, business, rule, value, now, expected", (
    (1, True, "fixo", "15:00", SEX, "16/11 15:00"), (1, False, "fixo", "15:00", SEX, "16/11 15:00"),
    (3, True, "fixo", "15:00", SEX, "18/11 15:00"), (3, False, "fixo", "15:00", SEX, "16/11 15:00"),
    (5, True, "mesmo", "", SEX, "23/11 10:20"), (7, False, "mesmo", "", SEX, "23/11 10:20"),
    (0, True, "fixo", "15:00", SEX, "13/11 15:00"), (0, True, "fixo", "09:30", SEX, "16/11 09:30"),
    (0, True, "mesmo", "", SEX + timedelta(days=1), "16/11 10:35"), (1, True, "inicio", "", SEX + timedelta(days=1), "16/11 09:00")))
def test_prazo_em_dias_uteis_ou_corridos(app, days, business, rule, value, now, expected):
    """2.0.0-alfa.270: cada atividade escolhe como o D+N conta; feriado e fim de semana não recebem atividade."""
    with app.app_context():
        task = V2CadenceTask(days=days, business_days=business, time_rule=rule, time_value=value)
        assert cadencia.due(task, None, now).strftime("%d/%m %H:%M") == expected


def test_prazo_com_dias_de_operacao_e_recesso(app, client):
    """Dia útil segue o horário de operação da pessoa e a lista de feriados das Metas."""
    from app.goals import HOLIDAYS_KEY
    from app.models import AppSetting

    bia = add_user(app, "bia", pd_role="closer")
    with app.app_context():
        at.set_op(bia, [0, 2, 5], "08:00", "12:00", bia)  # segunda, quarta e sábado
        AppSetting.put(HOLIDAYS_KEY, "2026-11-16")
        db.session.commit()
        task = V2CadenceTask(days=2, business_days=True, time_rule="inicio", time_value="")
        assert cadencia.due(task, bia, SEX).strftime("%d/%m %H:%M") == "18/11 08:00"  # sáb 14, (seg 16 recesso), qua 18
        task.days = 365
        assert cadencia.due(task, bia, SEX).year >= 2028


def test_escolha_da_contagem_na_janela(app, client):
    assert '<option value="uteis" selected>' in client.get(f"{URL}/atividade").get_data(as_text=True)  # nova: já vem em úteis
    first = _task(app, client, dias="2")
    assert '<option value="corridos" selected>' in client.get(f"{URL}/atividade?id={first}").get_data(as_text=True)
    assert "D+2 dias corridos" in client.get(URL).get_data(as_text=True)
    client.post(f"{URL}/atividade", data=BASE | {"id": first, "dias": "2", "contagem": "uteis"})
    assert "D+2 dias úteis" in client.get(URL).get_data(as_text=True)


def test_editar_mensagem_e_tentativa_na_cadencia(app, client):
    """2.0.0-alfa.272: o texto da mensagem e as T1 e T2 se editam na própria tela."""
    t4 = _template(app)
    _task(app, client, titulo="Mandar novidade", tipo="whatsapp", mensagem=t4)
    page = client.get(URL).get_data(as_text=True)
    assert f"{URL}/mensagem/{t4}?pipeline=sdr" in page and f"{URL}/tentativa/0" in page and f"{URL}/tentativa/1" in page
    form = client.get(f"{URL}/mensagem/{t4}?pipeline=sdr").get_data(as_text=True)
    assert "data-tpl-text" in form and "Mandar novidade" in form
    bad = client.post(f"{URL}/mensagem/{t4}", data={"titulo": "Nova", "texto": "Oi {{nada}}"}, follow_redirects=True)
    assert "Variável que não existe" in bad.get_data(as_text=True)
    resp = client.post(f"{URL}/mensagem/{t4}", data={"titulo": "Novidade", "texto": "Oi, {{primeiro_nome}}!", "pipeline": "vendas"})
    assert resp.headers["Location"].endswith("pipeline=vendas")
    with app.app_context():
        assert (db.session.get(V2Template, t4).title, db.session.get(V2Template, t4).text) == ("Novidade", "Oi, {{primeiro_nome}}!")
        rest = at.default_cadence().steps[1:]
    # T1: tipo, nome e mensagem; WhatsApp sem mensagem não salva
    one = f"{URL}/tentativa/0"
    assert "O que fazer" in client.get(one).get_data(as_text=True) and client.get(f"{URL}/tentativa/2").status_code == 404
    page = client.post(one, data={"tipo": "ligacao_whatsapp", "titulo": "T1 nova"}, follow_redirects=True).get_data(as_text=True)
    assert "Escolha a mensagem de WhatsApp" in page
    client.post(one, data={"tipo": "ligacao_whatsapp", "titulo": "T1 nova", "mensagem": t4})
    with app.app_context():
        step, *others = at.default_cadence().steps
        assert (step["type"], step["title"], step["template"]) == ("ligacao_whatsapp", "T1 nova", t4) and others == rest
    lead = _new_lead(app, client, name="Nova Pessoa", phone="(21) 98765-3333")
    client.post(f"/v2/crm/leads/{lead.id}/play")
    with app.app_context():
        assert V2Activity.query.filter_by(lead_id=lead.id, title="T1 nova", type="ligacao_whatsapp").count() == 1
    add_user(app, "sergio", pd_role="sdr")
    sdr = login(app, "sergio")
    assert f"{URL}/tentativa/0" not in sdr.get(URL).get_data(as_text=True)
    sdr.post(one, data={"tipo": "ligacao", "titulo": "Trocada"})
    sdr.post(f"{URL}/mensagem/{t4}", data={"titulo": "Trocada", "texto": "x"})
    with app.app_context():
        assert at.default_cadence().steps[0]["title"] == "T1 nova" and db.session.get(V2Template, t4).title == "Novidade"

"""2.0.0-alfa.223: Painel do Comercial com a produção do SDR (ligações, reuniões e no show)."""
from datetime import date, datetime, timedelta

import pytest

from app.models import User, db
from app.v2 import painel as pn
from app.v2.models import V2Activity, V2Call, V2Dial, V2Lead, V2Meeting

from .conftest import login
from .test_v2 import add_user

DIA = date(2026, 3, 10)  # terça


def _h(hour, minute=0, day=DIA):
    return datetime(day.year, day.month, day.day, hour, minute)


def _lead(name, sdr, stage="tentativa", at=None):
    lead = V2Lead(name=name, phone="21987654321", sdr_id=sdr, sdr_stage=stage, sdr_stage_at=at or _h(8), created_at=_h(8),
                  updated_at=_h(8))
    db.session.add(lead)
    db.session.flush()
    return lead.id


def _act(lead, type_="ligacao", result=None, by=None, at=None, kind=None):
    act = V2Activity(lead_id=lead, owner_id=by, type=type_, title="T1", due_at=_h(9), created_at=_h(8), kind=kind,
                     done=result is not None, done_at=at, done_by=by if result else None, result=result)
    db.session.add(act)
    db.session.flush()
    return act.id


def _call(act, lead, user, at, status="encerrada"):
    db.session.add(V2Call(ref=f"{act}-{at:%d%H%M%S}-{status}", user_id=user, lead_id=lead, activity_id=act, phone="21987654321",
                          source="bestpipe", status=status, started_at=at, created_at=at))


def _meet(lead, sdr, status, starts, created=None, again=False):
    db.session.add(V2Meeting(lead_id=lead, sdr_id=sdr, closer_id=1, starts_at=starts, status=status, rescheduled=again,
                             created_at=created or _h(9)))


@pytest.fixture
def time_sdr(app):
    ids = add_user(app, "ana", pd_role="sdr"), add_user(app, "bia", pd_role="sdr")
    add_user(app, "caio", pd_role="closer")
    return ids


def test_ligacoes_por_clique_contato_e_hora(app, time_sdr):
    ana, bia = time_sdr
    with app.app_context():
        um, dois = _lead("Um", ana), _lead("Dois", ana)
        a1 = _act(um, "ligacao", "desligou", ana, _h(11, 2))  # clicou às 10h58 e registrou às 11h02
        _call(a1, um, ana, _h(10, 30))
        _call(a1, um, ana, _h(10, 58))
        a2 = _act(dois, "ligacao_whatsapp", "nao_con", ana, _h(14, 5))
        db.session.add(V2Dial(user_id=ana, lead_id=dois, activity_id=a2, at=_h(14)))
        _call(a2, dois, ana, _h(14, 3), status="falhou")  # não saiu: não é tentativa
        w = _act(dois, "whatsapp", "agendou", ana, _h(15))  # mensagem não é ligação
        _call(w, dois, ana, _h(15))
        b = _act(_lead("Três", bia), "ligacao", "mantida", bia, _h(9, 30))  # conectada sem clique em Ligar
        db.session.commit()
        p = pn.compute({ana, bia}, DIA, DIA)
        assert (p.total.tries, p.total.people, p.total.answered) == (3, 2, 2)
        r = p.by_sdr[ana]
        assert (r.tries, r.people, r.answered, r.answer_rate) == (3, 2, 1, 33)
        assert (p.by_hour[10].tries, p.by_hour[10].answered) == (2, 1) and 11 not in p.by_hour  # na hora do clique
        assert (p.by_hour_sdr[(14, ana)].tries, p.by_hour_sdr[(14, ana)].answered) == (1, 0)
        assert (p.by_sdr[bia].tries, p.by_sdr[bia].answered, p.by_sdr[bia].answer_rate) == (0, 1, None)
        assert p.by_hour_sdr[(9, bia)].answered == 1 and b
        assert pn.compute({bia}, DIA, DIA).total.tries == 0
        # no período, o mesmo contato conta uma vez; em cada dia, uma vez por dia
        c = _act(um, "ligacao")
        _call(c, um, ana, _h(10, day=DIA + timedelta(days=1)))
        db.session.commit()
        p = pn.compute({ana}, DIA, DIA + timedelta(days=1))
        assert p.total.people == 2 and p.by_slot[DIA].people == 2 and p.by_slot[DIA + timedelta(days=1)].people == 1


def test_reunioes_e_no_show(app, time_sdr):
    ana, bia = time_sdr
    with app.app_context():
        veio = _lead("Veio", ana, "realizada")
        _meet(veio, ana, "noshow_lead", _h(10))
        _meet(veio, ana, "compareceu", _h(15), again=True)  # faltou na primeira e compareceu na segunda
        perdido = _lead("Perdido", ana, "perdido", _h(18, day=date(2026, 4, 2)))
        _meet(perdido, ana, "noshow_lead", _h(11))
        aberto = _lead("Aberto", ana, "reagendar")  # faltou, mas ainda não foi dado como perdido
        _meet(aberto, ana, "noshow_closer", _h(12))
        _meet(_lead("Sem resultado", bia, "reuniao"), bia, "agendada", _h(13))
        _meet(_lead("Futura", bia, "reuniao"), bia, "agendada", datetime(2099, 1, 5, 10))
        _lead("Nunca teve reunião", ana, "perdido")
        db.session.commit()
        p = pn.compute({ana, bia}, DIA, DIA)
        t = p.total
        assert (t.first, t.again, t.booked) == (5, 1, 6) and t.held == 1
        assert (t.past, t.missed, t.noshow, t.show) == (4, 3, 75, 25)
        assert t.pending == 1 and len(p.waiting) == 1
        assert t.ahead == 0 and pn.cell("noshow", p.by_sdr[ana]) == ("75%", "3 de 4")
        assert pn.cell("realizadas", p.by_sdr[ana]) == ("1", "de 4") and pn.cell("realizadas", p.by_sdr[bia]) is None
        assert pn.cell("agendadas", p.by_sdr[ana]) == ("4", "3 novas · 1 reag.") and pn.cell("ligacoes", p.by_sdr[ana]) is None
        abril = pn.compute({ana, bia}, date(2026, 4, 1), date(2026, 4, 30)).total  # ir para Perdido não conta: é só por reunião
        assert (abril.past, abril.noshow) == (0, None)


def test_periodos_e_escala():
    key, a, b = pn.period("datas", "2026-03-12", "2026-03-10")
    assert (key, a, b) == ("datas", date(2026, 3, 10), date(2026, 3, 12))
    assert pn.period("datas", "x", "")[0] == "hoje" and pn.period(None)[0] == "hoje"
    _k, a, b = pn.period("mes_passado")
    assert a.day == 1 and (b + timedelta(days=1)).day == 1
    p = pn.Panel(date(2026, 1, 1), date(2026, 6, 30))
    assert p.monthly and len(p.slots("ligacoes")) == 6 and p.label(p.slots("ligacoes")[1]) == "fev/26"
    assert len(pn.Panel(date(2026, 3, 9), date(2026, 3, 15)).slots("noshow")) == 5  # sem o fim de semana parado
    assert [pn.top([v]) for v in (0, 1, 7, 23, 61, 4000)] == [2, 2, 8, 30, 80, 4000]


def test_tela_por_perfil(app, time_sdr):
    ana, bia = time_sdr
    with app.app_context():
        db.session.get(User, ana).name, db.session.get(User, bia).name = "Ana Souza", "Bia Lima"
        lead = _lead("Um", bia)
        _call(_act(lead, "ligacao"), lead, bia, _h(10))
        _meet(_lead("Esquecida", bia, "reuniao"), bia, "agendada", _h(13))
        db.session.commit()
    admin, datas = login(app, "admin"), "periodo=datas&de=2026-03-09&ate=2026-03-13"
    for parte in pn.SECTIONS:
        for q in (datas, "periodo=datas&de=2026-03-10&ate=2026-03-10", "periodo=ano", f"{datas}&sdr={bia}"):
            page = admin.get(f"/v2/crm/?parte={parte}&{q}")
            assert page.status_code == 200 and "Por SDR" in page.get_data(as_text=True)
    page = admin.get(f"/v2/crm/?{datas}").get_data(as_text=True)
    assert "Hora a hora" in page and "Dia a dia" in page and "Ana Souza" in page and "Bia Lima" in page
    assert "10h às 11h|Ana Souza: 0 · atendidas: 0 (0%)|Bia Lima: 1 · atendidas: 0 (0%)|Time: 1" in page
    assert "meta" not in page.split('class="pn-tiles"')[1].split("</main>")[0].lower()
    assert "Esquecida" in admin.get(f"/v2/crm/?parte=noshow&{datas}").get_data(as_text=True)
    # 2.0.0-alfa.229: as datas ficam na opção Personalizado, que mostra o período escolhido e segue ao trocar de SDR
    assert "<b>09/03/26 a 13/03/26</b>" in page
    # 2.0.0-alfa.254: período e SDR lado a lado, no mesmo botão, com o escolhido nele e a lista embaixo
    for q, first in (("", "Hoje"), ("?periodo=mes", "Este mês"), (f"?{datas}", "09/03/26 a 13/03/26")):
        bar = admin.get(f"/v2/crm/{q}").get_data(as_text=True).split('class="pn-filters"')[1].split('class="pn-tiles"')[0]
        when, who = bar.split('class="pn-drop"')[1:]
        assert f"<b>{first}</b>" in when and when.count("<a ") == len(pn.PERIODS) and "Personalizado" in when
        assert "<b>Todos os SDRs</b>" in who and who.count("<a ") == 3 and f"sdr={bia}" in who
        assert q != f"?{datas}" or "de=2026-03-09" in who  # trocar de SDR mantém o período
    bar = admin.get(f"/v2/crm/?{datas}&sdr={bia}").get_data(as_text=True).split('class="pn-filters"')[1]
    assert "<b>Bia Lima</b>" in bar and f'name="sdr" value="{bia}"' in bar  # e trocar o período mantém o SDR
    # o SDR só vê os próprios números, mesmo pedindo os de outro
    page = login(app, "ana").get(f"/v2/crm/?{datas}&sdr={bia}").get_data(as_text=True)
    assert "A sua produção" in page and "Bia Lima" not in page and "Tentativas: 1" not in page
    assert "só os números dos SDRs" in login(app, "caio").get("/v2/crm/").get_data(as_text=True)


def test_clique_em_ligar_pelo_aparelho(app, time_sdr):
    ana, bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        call, message = _act(lead, "ligacao", by=ana), _act(lead, "whatsapp", by=ana)
        db.session.commit()
    url, client = f"/v2/crm/leads/{lead}/ligar/clique", login(app, "ana")
    page = client.get(f"/v2/crm/leads/{lead}").get_data(as_text=True)
    assert f'data-dial-click="{url}" data-dial-act="{call}"' in page
    assert client.post(url, data={"atividade": call}).get_json() == {"ok": True}
    client.post(url, data={"atividade": call})  # clique duplo
    assert client.post(url, data={"atividade": message}).status_code == 404
    assert login(app, "bia").post(url, data={"atividade": call}).status_code == 404
    client.post(f"/v2/crm/leads/{lead}/ligar/contato")  # o ícone ao lado do telefone também é uma ligação
    with app.app_context():
        assert [(d.user_id, d.lead_id) for d in V2Dial.query] == [(ana, lead)] * 2
        today = pn.now_br().date()
        total = pn.compute({ana}, today, today).total
        assert (total.tries, total.people, total.answered) == (2, 1, 0)

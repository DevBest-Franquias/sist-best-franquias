"""2.0.0-alfa.99: o lead só chega em COF enviada (ou depois) com a COF dele gerada; Compareceu cria Enviar COF;
reunião que já passou não se remarca nem cancela."""

from datetime import timedelta

import pytest

from app.models import db
from app.v2 import cof_publico, crm
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_ajustes_alfa91 import _form
from .test_v2_cof_envio import DADOS, r2  # noqa: F401 (fixture)
from .test_v2_cof_envio import _seed as seed_cof


def _scene(app, stage="reuniao", on=True):
    """Lead do closer com a reunião feita e uma atividade aberta, sem COF."""
    lead_id = seed_cof(app)
    with app.app_context():
        cof_publico.ligar(on)
        lead, now = db.session.get(V2Lead, lead_id), crm.now_br()
        lead.sales_stage, lead.sdr_stage = stage, "realizada"
        db.session.add(V2Meeting(lead_id=lead_id, closer_id=lead.closer_id, starts_at=now, status="compareceu",
                                 mode="online", created_at=now))
        act = V2Activity(lead_id=lead_id, owner_id=lead.closer_id, type="ligacao", title="Follow-up", due_at=now,
                         created_at=now)
        db.session.add(act)
        db.session.commit()
        return login(app, "closer"), lead_id, act.id


def _stage(app, lead_id):
    with app.app_context():
        return db.session.get(V2Lead, lead_id).sales_stage


def _move(client, lead_id, stage):
    return client.post(f"/v2/crm/leads/{lead_id}/vendas", data={"etapa": stage},
                       follow_redirects=True).get_data(as_text=True)


def _gerar(client, lead_id):
    return client.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id))


def test_etapa_so_com_a_cof_gerada(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    for stage in ("cof", "apto_cfe", "alinhamentos", "assinatura"):  # nem pulando a etapa
        page = _move(closer, lead_id, stage)
        assert crm.COF_FIRST in page and _stage(app, lead_id) == "reuniao"
    assert '<details class="bp-sec" open id="cof">' in page  # a seção já vem aberta, com o Gerar COF
    assert _gerar(closer, lead_id).status_code == 302
    _move(closer, lead_id, "cof")
    assert _stage(app, lead_id) == "cof"


def test_cof_excluida_nao_conta(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _gerar(closer, lead_id)
    with app.app_context():
        V2CofEnvio.query.one().excluido_em = crm.now_br()
        db.session.commit()
    _move(closer, lead_id, "cof")
    assert _stage(app, lead_id) == "reuniao"


def test_concluir_atividade_tambem_pede_a_cof(app, r2):  # noqa: F811
    closer, lead_id, act_id = _scene(app)
    url = f"/v2/crm/atividades/{act_id}/concluir"
    form = closer.get(url).get_data(as_text=True)
    assert crm.COF_FIRST in form and "bp-ropt is-yes  is-off" in form
    data = {"resultado": "realizada", "prox_titulo": "Prazo da COF"}
    assert crm.COF_FIRST in closer.post(url, data=data, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert not db.session.get(V2Activity, act_id).done
    assert _stage(app, lead_id) == "reuniao"
    _gerar(closer, lead_id)
    assert crm.COF_FIRST not in closer.get(url).get_data(as_text=True)
    closer.post(url, data=data)
    assert _stage(app, lead_id) == "cof"


def test_perda_nao_pede_cof(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    closer.post(f"/v2/crm/leads/{lead_id}/vendas", data={"etapa": "perda", "motivo": crm.SALES_LOST[0]})
    assert _stage(app, lead_id) == "perda"
    _move(closer, lead_id, "apto_cfe")  # reabrir direto para depois da COF também pede a COF
    assert _stage(app, lead_id) == "perda"
    _move(closer, lead_id, "reuniao")
    assert _stage(app, lead_id) == "reuniao"


@pytest.mark.parametrize("stage, on, to", [("apto_cfe", True, "alinhamentos"), ("reuniao", False, "cof")])
def test_quem_nao_e_afetado(app, r2, stage, on, to):  # noqa: F811
    """Quem já passou da etapa antes da regra segue; com o envio de COF desligado não há como gerar."""
    closer, lead_id, _act = _scene(app, stage, on)
    _move(closer, lead_id, to)
    assert _stage(app, lead_id) == to


def _registrar(app, client, lead_id, status="compareceu"):
    """Reunião ainda agendada, com o resultado registrado agora. Devolve as atividades Enviar COF."""
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead_id).one()
        meeting.status = "agendada"
        db.session.commit()
        url = f"/v2/crm/reunioes/{meeting.id}/resultado"
    client.post(url, data={"resultado": status, "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    with app.app_context():
        return [(a.id, a.owner_id, a.type, a.due_at - a.created_at) for a in V2Activity.query.filter_by(kind="cof")]


def test_compareceu_cria_enviar_cof(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    [(act_id, owner_id, type_, prazo)] = _registrar(app, closer, lead_id)
    with app.app_context():
        assert owner_id == db.session.get(V2Lead, lead_id).closer_id  # do closer
    assert type_ == "whatsapp" and timedelta(minutes=9) <= prazo <= timedelta(minutes=10)  # a qualquer hora do dia
    ficha = f"/v2/crm/leads/{lead_id}?funil=vendas"
    for url in (ficha, "/v2/crm/atividades"):
        page = closer.get(url).get_data(as_text=True)
        assert "Enviar COF" in page and f'btn-primary" href="/v2/cof/nova?lead={lead_id}&amp;modal=1" data-modal' in page
    _gerar(closer, lead_id)
    with app.app_context():
        envio_id = V2CofEnvio.query.one().id
    assert f'btn-primary" href="/v2/cof/envios/{envio_id}/gerada" data-modal' in closer.get(ficha).get_data(as_text=True)
    closer.post(f"/v2/crm/atividades/{act_id}/concluir", data={"resultado": "realizada"})
    assert _stage(app, lead_id) == "cof"


def test_enviar_cof_so_quando_falta(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _gerar(closer, lead_id)
    with app.app_context():
        V2CofEnvio.query.one().mandado_em = crm.now_br()  # 2.0.0-alfa.185: gerada e não enviada também pede Enviar COF
        db.session.commit()
    assert _registrar(app, closer, lead_id) == []


def test_no_show_nao_cria_enviar_cof(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    assert _registrar(app, closer, lead_id, "noshow_lead") == []


def test_reuniao_que_ja_passou_nao_remarca_nem_cancela(app):
    admin, lead, meeting_id = _setup(app)
    ficha, url = f"/v2/crm/leads/{lead.id}?funil=vendas", f"/v2/crm/reunioes/{meeting_id}"
    page = admin.get(ficha).get_data(as_text=True)
    assert f"{url}/remarcar" in page and f"{url}/cancelar" in page
    with app.app_context():
        db.session.get(V2Meeting, meeting_id).starts_at = crm.now_br() - timedelta(minutes=1)
        db.session.commit()
    page = admin.get(ficha).get_data(as_text=True)
    assert f"{url}/remarcar" not in page and f"{url}/cancelar" not in page
    assert 'data-dialog-open="remarcar"' not in page and 'data-dialog-open="cancelar-reuniao"' not in page
    assert f'data-dialog-open="resultado-{meeting_id}"' in page  # Status da reunião continua
    # ficha aberta antes do horário: a API também recusa
    for path, data in (("remarcar", _form(app)), ("cancelar", {})):
        answer = admin.post(f"{url}/{path}", data=data, follow_redirects=True).get_data(as_text=True)
        assert "O horário da reunião já passou" in answer
    with app.app_context():
        assert [m.status for m in V2Meeting.query.filter_by(lead_id=lead.id)] == ["agendada"]


def test_fotos_do_sdr_e_do_closer_nos_dados(app):
    admin, lead, _meeting_id = _setup(app)
    view = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    view = view.split("data-sec-view>")[1].split("</dl>")[0]
    assert view.count("bp-who-av") == 2 and view.index("bp-who-av") < view.index("<dt>Closer</dt>")

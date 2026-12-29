"""2.0.0-alfa.200: 10 dias depois do recebimento da COF o card vai sozinho para Apto para CFE, com aviso no sino, e a tela
Avisos do sino, só para administradores."""

from datetime import timedelta

import pytest

from app.goals import now_br
from app.models import db, utcnow
from app.v2 import atividades as at
from app.v2 import avisos
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Notice

from .conftest import login
from .test_v2_ajustes_alfa195 import _aberta, _enviar
from .test_v2_ajustes_alfa99 import _stage
from .test_v2_atividades import add_user
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


def _na_cof(app, received_days=None, stage_days=12):
    """Lead em COF; received_days: há quantos dias a pessoa confirmou o recebimento (None: não confirmou)."""
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        lead, cof = db.session.get(V2Lead, lead_id), db.session.get(V2CofEnvio, envio_id)
        lead.sales_stage_at = now_br() - timedelta(days=stage_days)
        cof.confirmado_em = utcnow() - timedelta(days=received_days) if received_days is not None else None
        db.session.commit()
    return closer, lead_id, envio_id


def test_prazo_cumprido_move_e_avisa_o_closer_uma_vez(app, r2):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, received_days=10)
    bell = closer.get("/v2/notificacoes/novas.json").get_json()  # basta uma tela aberta: o sino consulta sozinho
    assert _stage(app, lead_id) == "apto_cfe"
    assert bell["count"] >= 1 and "já está apto para CFE" in bell["items"][0]["title"]
    assert bell["items"][0]["link"] == f"/v2/crm/leads/{lead_id}?funil=vendas"
    closer.get("/v2/crm/funil-vendas")
    with app.app_context():
        assert at.release_cofs() == 0
        [notice] = V2Notice.query.all()
        assert notice.user_id == db.session.get(V2Lead, lead_id).closer_id
        [event] = V2LeadEvent.query.filter_by(lead_id=lead_id, to_stage="apto_cfe").all()
        assert event.user_id is None and "Automático: 10 dias" in event.text
        # a conversa sobre o prazo continua na lista do closer, e agora marca o próximo passo
        act = V2Activity.query.filter_by(lead_id=lead_id, title=at.COF_NEXT["title"], done=False, cancelled=False).one()
        results = {r.id: r for r in at.results_for(act, db.session.get(V2Lead, lead_id))}
        assert results["cfe"].to is None and results["cfe"].next["title"] == "Reunião de alinhamentos finais"


@pytest.mark.parametrize("received", [9, None])
def test_antes_do_prazo_ou_sem_recebimento_nao_move(app, r2, received):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, received_days=received)
    page = closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert _stage(app, lead_id) == "cof"
    assert ("10 dias após o recebimento" in page) == (received is None)
    with app.app_context():
        assert V2Notice.query.count() == 0


def test_cof_cancelada_ou_volta_a_mao_nao_move(app, r2):  # noqa: F811
    _closer, lead_id, envio_id = _na_cof(app, received_days=15, stage_days=1)  # voltou para COF depois do prazo
    with app.test_request_context():
        assert at.release_cofs() == 0
        db.session.get(V2Lead, lead_id).sales_stage_at = now_br() - timedelta(days=20)
        db.session.get(V2CofEnvio, envio_id).cancelada_em = utcnow()
        db.session.commit()
        assert at.release_cofs() == 0
        db.session.get(V2CofEnvio, envio_id).cancelada_em = None
        db.session.commit()
        assert at.release_cofs() == 1


def test_quadro_ja_abre_com_o_card_na_etapa_nova(app, r2):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, received_days=11)
    page = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert _stage(app, lead_id) == "apto_cfe" and "apto para CFE: o prazo" in page


def test_agendador_diario_tambem_move(app, r2, monkeypatch):  # noqa: F811
    _closer, lead_id, _envio = _na_cof(app, received_days=11)
    monkeypatch.setenv("CRON_SECRET", "segredo")
    done = app.test_client().get("/tarefas/ligacoes", headers={"Authorization": "Bearer segredo"})
    assert done.status_code == 200 and _stage(app, lead_id) == "apto_cfe"


def test_tela_dos_avisos_so_para_admin(app, client):
    admin = login(app, "admin")
    page = admin.get("/v2/configuracoes/avisos").get_data(as_text=True)
    for title, when, who, _example in avisos.KINDS.values():
        assert title in page and when in page and who in page
    for alert in ("SDR abaixo do ritmo de hoje", "Leads sem SDR responsável", "Mudar limites"):
        assert alert in page
    assert "/v2/configuracoes/avisos" in admin.get("/v2/crm/atividades").get_data(as_text=True)  # no menu
    for name, role in (("sonia", "sdr"), ("carla", "closer")):
        add_user(app, name, pd_role=role)
        other = login(app, name)
        assert other.get("/v2/configuracoes/avisos").status_code in (302, 403)
        assert "/v2/configuracoes/avisos" not in other.get("/v2/crm/atividades").get_data(as_text=True)


def test_aviso_novo_precisa_estar_na_lista(app):
    with app.app_context(), pytest.raises(ValueError):
        avisos.send("outro", [1], "Teste")

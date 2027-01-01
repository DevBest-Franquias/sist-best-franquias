"""2.0.0-alfa.200: 10 dias depois do envio da COF (alfa.201; antes, do recebimento) o card vai sozinho para Apto para CFE, e a tela
Notificações, só para administradores (2.0.0-alfa.271: sem aviso no sino)."""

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


def _na_cof(app, sent_days=None, stage_days=12):
    """Lead em COF; sent_days: há quantos dias a COF foi enviada (None: gerada e não enviada)."""
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        lead, cof = db.session.get(V2Lead, lead_id), db.session.get(V2CofEnvio, envio_id)
        lead.sales_stage_at = now_br() - timedelta(days=stage_days)
        cof.mandado_em = utcnow() - timedelta(days=sent_days) if sent_days is not None else None
        db.session.commit()
    return closer, lead_id, envio_id


def test_prazo_cumprido_move_uma_vez(app, r2):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, sent_days=10)
    closer.get("/v2/notificacoes/novas.json")  # basta uma tela aberta: o sino consulta sozinho
    assert _stage(app, lead_id) == "apto_cfe"
    closer.get("/v2/crm/funil-vendas")
    with app.app_context():
        assert at.release_cofs() == 0 and V2Notice.query.count() == 0
        [event] = V2LeadEvent.query.filter_by(lead_id=lead_id, to_stage="apto_cfe").all()
        assert event.user_id is None and "Automático: 10 dias" in event.text
        # a conversa sobre o prazo continua na lista do closer, e agora marca o próximo passo
        act = V2Activity.query.filter_by(lead_id=lead_id, title=at.COF_NEXT["title"], done=False, cancelled=False).one()
        results = {r.id: r for r in at.results_for(act, db.session.get(V2Lead, lead_id))}
        assert results["cfe"].to is None and results["cfe"].next["title"] == "Reunião de alinhamentos finais"


@pytest.mark.parametrize("sent", [9, None])
def test_antes_do_prazo_ou_sem_envio_nao_move(app, r2, sent):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, sent_days=sent)
    page = closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert _stage(app, lead_id) == "cof"
    assert ("10 dias após o envio" in page) == (sent is None)
    with app.app_context():
        assert V2Notice.query.count() == 0


def test_cof_cancelada_nao_move(app, r2):  # noqa: F811
    _closer, lead_id, envio_id = _na_cof(app, sent_days=15)
    with app.test_request_context():
        db.session.get(V2CofEnvio, envio_id).cancelada_em = utcnow()
        db.session.commit()
        assert at.release_cofs() == 0
        db.session.get(V2CofEnvio, envio_id).cancelada_em = None
        db.session.commit()
        assert at.release_cofs() == 1


def test_quadro_ja_abre_com_o_card_na_etapa_nova(app, r2):  # noqa: F811
    closer, lead_id, _envio = _na_cof(app, sent_days=11)
    page = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert _stage(app, lead_id) == "apto_cfe" and f"/v2/crm/leads/{lead_id}" in page


def test_agendador_diario_tambem_move(app, r2, monkeypatch):  # noqa: F811
    _closer, lead_id, _envio = _na_cof(app, sent_days=11)
    monkeypatch.setenv("CRON_SECRET", "segredo")
    done = app.test_client().get("/tarefas/ligacoes", headers={"Authorization": "Bearer segredo"})
    assert done.status_code == 200 and _stage(app, lead_id) == "apto_cfe"


def test_tela_das_notificacoes_so_para_admin(app, client, monkeypatch):
    admin = login(app, "admin")
    assert avisos.KINDS == {} and "Nenhuma notificação ativa" in admin.get("/v2/configuracoes/avisos").get_data(as_text=True)
    monkeypatch.setitem(avisos.KINDS, "teste", avisos.Kind("Aviso de teste", "Quando o teste roda.", "Quem testa", "Exemplo do teste"))
    page = admin.get("/v2/configuracoes/avisos").get_data(as_text=True)
    for text in avisos.KINDS["teste"]:
        assert text in page
    assert "Nenhuma notificação ativa" not in page and "Mudar limites" not in page
    assert "<form" not in page.split('<div class="v2-head">')[1].split("</section>")[0]  # só para consulta
    assert "/v2/configuracoes/avisos" in admin.get("/v2/crm/atividades").get_data(as_text=True)  # no menu
    for name, role in (("sonia", "sdr"), ("carla", "closer")):
        add_user(app, name, pd_role=role)
        other = login(app, name)
        assert other.get("/v2/configuracoes/avisos").status_code in (302, 403)
        assert "/v2/configuracoes/avisos" not in other.get("/v2/crm/atividades").get_data(as_text=True)


def test_aviso_novo_precisa_estar_na_lista(app):
    with app.app_context(), pytest.raises(ValueError):
        avisos.send("outro", [1], "Teste")

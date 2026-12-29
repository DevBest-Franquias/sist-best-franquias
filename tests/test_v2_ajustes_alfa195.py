"""2.0.0-alfa.195: Enviar pelo WhatsApp conclui a atividade Enviar COF, e a janela dela só tem as duas opções da COF."""

from app.models import db
from app.v2 import crm
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Activity, V2Lead

from .test_v2_ajustes_alfa99 import _gerar, _registrar, _scene, _stage
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


def _aberta(app):
    """Reunião realizada e COF gerada: a atividade Enviar COF está em aberto."""
    closer, lead_id, _act = _scene(app)
    [(act_id, _owner, _type, _prazo)] = _registrar(app, closer, lead_id)
    _gerar(closer, lead_id)
    with app.app_context():
        return closer, lead_id, act_id, V2CofEnvio.query.one().id


def _enviar(client, envio_id, lead_id):
    return client.post(f"/v2/cof/envios/{envio_id}/whatsapp", data={"lead": lead_id}, headers={"X-Modal-Form": "1"})


def _prazos(lead_id):
    return V2Activity.query.filter(V2Activity.lead_id == lead_id, V2Activity.title.like("Prazo da COF%"),
                                   V2Activity.done.is_(False), V2Activity.cancelled.is_(False)).count()


def test_whatsapp_conclui_a_atividade(app, r2):  # noqa: F811
    closer, lead_id, act_id, envio_id = _aberta(app)
    answer = _enviar(closer, envio_id, lead_id).get_json()
    assert answer["whatsapp"].startswith("https://wa.me/") and _stage(app, lead_id) == "cof"
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        assert (act.done, act.cancelled, act.result, act.result_label) == (True, False, "realizada", "COF enviada")
        assert _prazos(lead_id) == 1
    page = closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert "Atividade concluída · lead movido para COF" in page
    _enviar(closer, envio_id, lead_id)  # de novo: nada muda
    with app.app_context():
        assert _prazos(lead_id) == 1


def test_reenvio_depois_da_etapa_nao_volta_o_lead(app, r2):  # noqa: F811
    closer, lead_id, act_id, envio_id = _aberta(app)
    with app.app_context():
        db.session.get(V2Lead, lead_id).sales_stage = "apto_cfe"
        db.session.commit()
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        assert db.session.get(V2Activity, act_id).done
    assert _stage(app, lead_id) == "apto_cfe"


def test_janela_so_com_as_opcoes_da_cof(app, r2):  # noqa: F811
    closer, lead_id, act_id, _envio = _aberta(app)
    url = f"/v2/crm/atividades/{act_id}/concluir"
    page = closer.get(url).get_data(as_text=True)
    assert "COF enviada" in page and "Envio não necessário: cliente não seguiu" in page
    for gone in ("Conversa feita", "sem fit", "bp-facts", "<legend>Resultado"):
        assert gone not in page
    closer.post(url, data={"resultado": "seguir"})
    with app.app_context():
        assert db.session.get(V2Activity, act_id).is_open
    closer.post(url, data={"resultado": "desistiu"})
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        assert (lead.sales_stage, lead.sales_lost_reason) == ("perda", "Desistiu do negócio")


def test_sem_a_cof_gerada_so_a_segunda_opcao(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    [(act_id, *_rest)] = _registrar(app, closer, lead_id)
    assert crm.COF_FIRST in closer.get(f"/v2/crm/atividades/{act_id}/concluir").get_data(as_text=True)

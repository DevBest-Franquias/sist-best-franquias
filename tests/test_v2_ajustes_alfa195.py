"""2.0.0-alfa.195: Enviar pelo WhatsApp conclui a atividade Enviar COF, e a janela dela só tem as duas opções da COF."""

from datetime import datetime, timedelta

import pytest

from app.models import AppSetting, db
from app.v2 import atividades as at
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
        prazo = V2Activity.query.filter(V2Activity.title == at.COF_NEXT["title"]).one()
        assert prazo.owner_id == db.session.get(V2Lead, lead_id).closer_id and abs(prazo.due_at - at.cof_due(prazo.owner_id)) <= timedelta(minutes=1)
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


@pytest.mark.parametrize("sent,due", [
    ("2026-12-29", "2027-01-08T16:30"),  # sexta comum: na hora em que o prazo termina (2.0.0-alfa.208)
    ("2026-12-30", "2027-01-11"),  # sábado: segunda
    ("2026-12-15", "2026-12-28"),  # Natal, numa sexta: segunda
    ("2027-04-11", "2027-04-22"),  # Tiradentes, numa quarta: quinta
    ("2027-01-04", "2027-01-15"),  # recesso da lista de feriados das Metas
])
def test_vencimento_no_proximo_dia_util(app, sent, due):  # 2.0.0-alfa.197
    with app.app_context():
        AppSetting.put("metas.feriados", "2027-01-14")
        assert at.cof_due(None, datetime.fromisoformat(sent + "T16:30")) == datetime.fromisoformat(due if "T" in due else due + "T10:00")


def test_cof_enviada_nao_pergunta_a_proxima_atividade(app, r2):  # noqa: F811
    closer, lead_id, act_id, _envio = _aberta(app)
    url = f"/v2/crm/atividades/{act_id}/concluir"
    page = closer.get(url).get_data(as_text=True)
    assert 'data-next-for="realizada"' not in page and "prox_quando" not in page
    closer.post(url, data={"resultado": "realizada", "prox_quando": "2030-01-01T03:00"})  # tela antiga aberta: ignora
    with app.app_context():
        assert _prazos(lead_id) == 1

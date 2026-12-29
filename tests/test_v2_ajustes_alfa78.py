"""2.0.0-alfa.78: confirmação de presença sem "número inválido", e pedir para reagendar ou sem interesse levam o lead de
volta para o SDR em Reagendar; na lista de Atividades, a data vem antes do título."""

from app.models import db
from app.v2.models import V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled
from .test_v2_atividades import _open

BACK = "Move automaticamente para &#34;Reagendar&#34; e volta para o SDR"


def _confirm(app, lead_id):
    found = _open(app, lead_id, kind="confirm")
    return found[0] if found else None


def test_confirmacao_sem_numero_invalido_e_reagendar_volta_para_o_sdr(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    confirm = _confirm(app, lead.id)
    assert confirm is not None
    page = admin.get(f"/v2/crm/atividades/{confirm.id}/concluir").get_data(as_text=True)
    assert "Número inválido" not in page and page.count(BACK) == 1  # Sem interesse saiu (2.0.0-alfa.162)
    assert "Move para Perdido" not in page
    admin.post(f"/v2/crm/atividades/{confirm.id}/concluir", data={"resultado": "reagendar", "prox_titulo": "Reagendar reunião"})
    with app.app_context():
        fresh = db.session.get(V2Lead, lead.id)
        assert fresh.sdr_stage == "reagendar" and fresh.sales_stage is None and fresh.lost_reason is None
        assert V2Meeting.query.filter_by(lead_id=lead.id).one().status == "cancelada"
    titles = [a.title for a in _open(app, lead.id)]
    assert "Reagendar reunião" in titles


def test_lista_de_atividades_com_a_data_antes_do_titulo(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    page = admin.get("/v2/crm/atividades?funcao=sdr").get_data(as_text=True)
    row = page.split('class="bp-at-line"')[1].split("</a>")[0]
    assert row.index('class="bp-when"') < row.index("<b>")


def test_confirmacao_sem_o_aviso_de_sem_proximo_passo(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    confirm = _confirm(app, lead.id)
    page = admin.get(f"/v2/crm/atividades/{confirm.id}/concluir").get_data(as_text=True)
    assert "a reunião cria as atividades do closer" not in page


def test_whatsapp_escolhe_app_do_computador_ou_web(app):
    """2.0.0-alfa.79: o envio pelo WhatsApp tem o seletor "Abrir no" (app do computador ou WhatsApp Web)."""
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    page = admin.get(f"/v2/crm/leads/{lead.id}/whatsapp").get_data(as_text=True)
    assert "data-wa-where" in page and 'value="app"' in page and 'value="web"' in page
    js = admin.get("/static/v2.js").get_data(as_text=True)
    assert "whatsapp://send?" in js and "web.whatsapp.com/send?" in js

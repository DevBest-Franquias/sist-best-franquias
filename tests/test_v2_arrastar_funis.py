"""2.0.0-alfa.153: arrastar o card nos funis. O quadro diz para onde cada card pode ir e usa os mesmos envios da ficha."""

import re

from app.models import db
from app.v2 import crm
from app.v2.models import V2Lead

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa72 import _scheduled

BOARD = {"sdr": "/v2/crm/funil-prospeccao", "vendas": "/v2/crm/funil-vendas"}


def _card(client, funnel, lead_id):
    """Atributos de arrastar do card (None: só para ver)."""
    page = client.get(BOARD[funnel]).get_data(as_text=True)
    tag = re.search(rf'<\w+ class="v2-deal[^>]*data-lead="{lead_id}"[^>]*>', page)[0]
    return dict(re.findall(r'data-(go|move|ficha|hold)="([^"]*)"', tag)) if "data-drag" in tag else None


def _set(app, lead_id, **values):
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        for key, value in values.items():
            setattr(lead, key, value)
        db.session.commit()


def _new(app, **values):
    with app.app_context():
        now = crm.now_br()
        lead = V2Lead(name="Card Teste", phone="21977001122", created_at=now, updated_at=now, sdr_stage_at=now, **values)
        db.session.add(lead)
        db.session.commit()
        return lead.id


def test_sdr_arrasta_com_as_regras_da_ficha(app):
    admin = login(app, "admin")
    sdr_id = add_user(app, "sergio", pd_role="sdr")
    lead_id = _new(app, sdr_id=sdr_id, sdr_stage="novo")
    sdr = login(app, "sergio")
    card = _card(sdr, "sdr", lead_id)
    assert card["go"] == "tentativa" and card["move"].endswith(f"/leads/{lead_id}/play")
    token = {"X-Modal-Form": "1"}
    assert "location" in sdr.post(card["move"], data={"etapa": "tentativa"}, headers=token).get_json()
    card = _card(sdr, "sdr", lead_id)
    # Perdido pede o motivo e Reunião agendada pede data e closer: abrem a janela da ficha
    assert card["go"].split() == ["retorno", "perdido:perdido", "reuniao:agendar"]  # Reagendar: só depois de ter reunião (alfa.240)
    page = sdr.get(card["ficha"].replace("&amp;", "&")).get_data(as_text=True)
    assert 'data-dialog-open="perdido"' in page and 'data-dialog-open="agendar"' in page
    assert "location" in sdr.post(card["move"], data={"etapa": "retorno"}, headers=token).get_json()
    card = _card(sdr, "sdr", lead_id)  # o quadro atualiza e mostra o aviso do envio anterior
    # o que a regra não deixa continua barrado no servidor, com o motivo
    assert sdr.post(card["move"], data={"etapa": "novo"}, headers=token).get_json()["errors"]
    with app.app_context():
        assert db.session.get(V2Lead, lead_id).sdr_stage == "retorno"
    assert _card(admin, "sdr", lead_id)["go"]


def test_closer_so_arrasta_depois_da_reuniao(app):
    admin = login(app, "admin")
    lead, closer_id = _scheduled(app, admin)
    card = _card(admin, "sdr", lead.id)
    assert card["go"] == "" and "só muda pela reunião" in card["hold"]
    with app.app_context():
        found = db.session.get(V2Lead, lead.id)
        meeting = crm.open_meeting(found)
        meeting.status = "compareceu"
        found.sdr_stage = "realizada"
        db.session.commit()
    closer = login(app, "carla")
    card = _card(closer, "vendas", lead.id)
    assert card["go"].split() == ["aguarda_cof", "cof", "apto_cfe", "alinhamentos", "assinatura", "perda:perdido"] and "hold" not in card
    _set(app, lead.id, sales_stage="assinatura")
    assert "ganho:ganho" in _card(closer, "vendas", lead.id)["go"].split()
    _set(app, lead.id, onb_stage="inicio", sales_stage="ganho")
    card = _card(closer, "vendas", lead.id)
    assert card["go"] == "" and "onboarding" in card["hold"]

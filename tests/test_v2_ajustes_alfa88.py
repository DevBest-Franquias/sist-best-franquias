"""2.0.0-alfa.88: card do Pipeline Closer com a foto do SDR e do closer e o tipo da reunião."""

from app.models import db
from app.v2.models import V2Meeting

from .test_v2_ajustes_alfa85 import _setup


def _card(client, board):
    page = client.get(f"/v2/crm/{board}").get_data(as_text=True)
    return page.split('id="etapa-reuniao"')[1].split("</section>")[0]


def test_card_com_fotos_e_tipo_da_reuniao(app):
    admin, lead, meeting_id = _setup(app)
    card = _card(admin, "funil-vendas")
    assert card.count("v2-deal-av") == 2 and "SDR: Sergio" in card and "Closer: Carla" in card
    assert "</svg>Online</span>" in card and "</svg>Online</span>" in _card(admin, "funil-prospeccao")
    with app.app_context():
        db.session.get(V2Meeting, meeting_id).mode = "presencial"
        db.session.commit()
    assert "</svg>Presencial</span>" in _card(admin, "funil-vendas")
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu",
                                                                 "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    assert "</svg>Presencial</span>" in _card(admin, "funil-vendas")  # segue dizendo depois do comparecimento

"""2.0.0-alfa.97: ícone de alerta no card sem atividade agendada e dados do lead só para leitura até clicar no lápis."""

from app.models import db
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .test_v2_ajustes_alfa85 import _setup


def _card(client, lead_id):
    page = client.get("/v2/crm/funil-vendas").get_data(as_text=True)
    return page.split(f'href="/v2/crm/leads/{lead_id}?funil=vendas"')[1].split("</a>")[0]


def test_alerta_no_card_sem_atividade_agendada(app):
    admin, lead, meeting_id = _setup(app)
    assert "v2-deal-alert" not in _card(admin, lead.id)  # reunião marcada: tem próximo passo
    with app.app_context():
        V2Activity.query.filter_by(lead_id=lead.id).delete()
        db.session.get(V2Meeting, meeting_id).status = "compareceu"
        db.session.get(V2Lead, lead.id).sales_stage = "cof"
        db.session.commit()
    card = _card(admin, lead.id)
    assert "v2-deal-alert" in card and "Sem atividade agendada" in card and "Sem próximo passo" not in card


def test_dados_do_lead_abrem_para_leitura(app):
    admin, lead, _ = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    sec = page.split("<span>Dados do potencial franqueado</span>")[1].split("</details>")[0]
    assert "data-sec-edit" in sec.split("</summary>")[0]
    assert "<dl" in sec and "data-sec-view" in sec and "data-sec-form hidden" in sec and "data-sec-cancel" in sec
    admin.post(f"/v2/crm/leads/{lead.id}/dados", data={"nome": "Nome Novo", "telefone": "21987650000", "categoria": "inbound",
                                                                "confirmado": "1"})
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    assert "<dd>Nome Novo</dd>" in page.split("data-sec-view")[1].split("</dl>")[0]

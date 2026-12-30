"""2.0.0-alfa.256: a Qualificação SDR se preenche na própria janela do resultado da ligação."""

from app.models import db
from app.v2 import crm
from app.v2.models import V2Activity, V2Lead, V2LeadEvent
from .test_v2_ajustes_alfa135 import _ready, _t1
from .test_v2_crm import QUAL


def _state(app, lead_id, act_id):
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        return db.session.get(V2Activity, act_id).done, lead.sdr_stage, crm.qual_count(lead)


def _clear(app, lead_id):
    """Sem a qualificação: preenchida, ela não aparece mais na janela (2.0.0-alfa.261)."""
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        lead.set_fields({k: v for k, v in lead.fields().items() if k not in QUAL})
        db.session.commit()


def test_janela_traz_a_qualificacao_aberta_e_a_nova_ordem(app):
    admin, lead_id, _url, _form = _ready(app)
    _clear(app, lead_id)
    url = f"/v2/crm/atividades/{_t1(app, lead_id)}/concluir"
    for page in (admin.get(f"{url}?ligacao=1"), admin.get(url)):
        body = page.get_data(as_text=True).split("data-modal-body")[1]
        order = ["data-report", 'name="q_vendas"', 'name="s2_info"', "data-meet-fields", 'name="closer"', "Classificação da ligação",
                 "Reunião agendada com o closer", "ouviu a proposta", "Pediu para retornar", "desligou logo", "Número errado",
                 "form-actions"]  # a classificação por último desde a 2.0.0-alfa.260
        spots = [body.index(text) for text in order]
        assert spots == sorted(spots) and body.count(" data-qual ") == 2


def test_obrigatoria_em_reuniao_agendada_e_em_nao_desejou_seguir(app):
    admin, lead_id, _url, form = _ready(app)
    act = _t1(app, lead_id)
    _clear(app, lead_id)
    url, some = f"/v2/crm/atividades/{act}/concluir", {"q_vendas": "Sim", "q_atual": "Banco"}
    for data in ({**form, "resultado": "agendou"}, {"resultado": "sem_interesse"}):
        page = admin.post(url, data={**data, **some}, follow_redirects=True).get_data(as_text=True)
        assert "faltam 3 respostas" in page
        assert _state(app, lead_id, act) == (False, "tentativa", 0)  # recusado: nada foi gravado
    admin.post(url, data={**QUAL, "resultado": "sem_interesse"})
    assert _state(app, lead_id, act) == (True, "perdido", 5)
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead_id, activity_id=act).filter(
            V2LeadEvent.text.like("Qualificação do SDR: 5 de 5%")).count() == 1


def test_opcional_nos_outros_resultados(app):
    admin, lead_id, _url, _form = _ready(app)
    act = _t1(app, lead_id)
    _clear(app, lead_id)
    admin.post(f"/v2/crm/atividades/{act}/concluir", data={"resultado": "desligou", "q_atual": "Outro banco"})
    with app.app_context():
        assert db.session.get(V2Activity, act).done and db.session.get(V2Lead, lead_id).fields()["q_atual"] == "Outro banco"

"""2.0.0-alfa.255: líder e admin abrem o card em Lead novo para trocar o SDR."""

from app.models import User, db
from app.v2 import crm, secoes
from app.v2.models import V2LeadEvent

from .conftest import login
from .test_v2 import add_user
from .test_v2_play import _board, _get, _lead


def test_lider_e_admin_abrem_e_trocam_o_sdr(app):
    sergio, sonia = add_user(app, "sergio", pd_role="sdr"), add_user(app, "sonia", pd_role="sdr")
    lider = add_user(app, "lia")
    with app.app_context():
        secoes.save_access(db.session.get(User, lider), "gestor", [], None)
        assert crm.is_team(db.session.get(User, lider))
    lead = _lead(app, sdr=sergio)
    url = f"/v2/crm/leads/{lead}"
    for who, new in (("admin", sonia), ("lia", sergio)):
        client = login(app, who)
        assert f'<a class="v2-deal-open" href="{url}?funil=sdr">Ana Prado</a>' in _board(client)
        page = client.get(f"{url}?funil=sdr").get_data(as_text=True)
        assert "Trocar SDR" in page and "Iniciar contato</button>" in page and 'action="/v2/crm/leads/%d/dados"' % lead in page
        # ligar, atividade, qualificação e reunião só depois do play; a etapa também não muda pela barra
        for gone in ('id="qualificacao-sdr"', 'id="agendamento"', 'data-tab="atividade"', f"{url}/ligar/contato", 'title="Mover para',
                     "Etapa sem atividade"):
            assert gone not in page, gone
        answer = client.post(f"{url}/responsavel", data={"papel": "sdr", "pessoa": new})
        assert answer.headers["Location"] == url and _get(app, lead).sdr_id == new and _get(app, lead).sdr_stage == "novo"
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead, kind="responsavel").count() == 2
    # iniciar pela ficha: o mesmo do play, e a ficha segue aberta, completa
    admin = login(app, "admin")
    assert admin.post(f"{url}/play", data={"voltar": url}).headers["Location"] == url
    assert _get(app, lead).sdr_stage == "tentativa" and _get(app, lead).sdr_id == sergio
    page = admin.get(url).get_data(as_text=True)
    assert "Trocar SDR" not in page and 'id="qualificacao-sdr"' in page and 'data-tab="atividade"' in page


def test_sdr_segue_sem_abrir_nem_trocar(app):
    sergio, sonia = add_user(app, "sergio", pd_role="sdr"), add_user(app, "sonia", pd_role="sdr")
    lead = _lead(app, sdr=sergio)
    client = login(app, "sergio")
    assert "v2-deal-open" not in _board(client)
    assert client.get(f"/v2/crm/leads/{lead}").status_code == 302
    client.post(f"/v2/crm/leads/{lead}/responsavel", data={"papel": "sdr", "pessoa": sonia})
    assert _get(app, lead).sdr_id == sergio

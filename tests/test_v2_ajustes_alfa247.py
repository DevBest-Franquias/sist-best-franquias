"""2.0.0-alfa.247: no WhatsApp já respondido, a bolinha encerra a atividade direto."""

from app.models import db
from app.v2.models import V2Activity

from .conftest import login
from .test_v2_ajustes_alfa87 import _act, _stage, _waiting
from .test_v2_atividades import add_user


def test_bolinha_encerra_o_whatsapp_respondido(app):
    sdr, lead_id, act_id = _waiting(app)
    act = f"/v2/crm/atividades/{act_id}"
    pages = (f"/v2/crm/leads/{lead_id}", "/v2/crm/atividades")
    sdr.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id})
    for page in pages:  # aguardando: a bolinha abre a janela do resultado
        html = sdr.get(page).get_data(as_text=True)
        assert f"{act}/concluir" in html and f"{act}/encerrar" not in html
    assert "não está mais em Respondido" in sdr.post(f"{act}/encerrar", follow_redirects=True).get_data(as_text=True)
    assert _act(app, act_id)[3]
    sdr.post(f"{act}/resposta", data={"status": "respondido"})
    for page in pages:
        html = sdr.get(page).get_data(as_text=True)
        assert f'action="{act}/encerrar"' in html and f"{act}/concluir" not in html
    add_user(app, "sonia", pd_role="sdr")
    login(app, "sonia").post(f"{act}/encerrar")
    assert _act(app, act_id)[3]  # outra pessoa não encerra
    html = sdr.post(f"{act}/encerrar", data={"voltar": pages[0]}, follow_redirects=True).get_data(as_text=True)
    assert "O lead ficou sem próximo passo" in html
    with app.app_context():
        done = db.session.get(V2Activity, act_id)
        assert done.done and not done.cancelled and done.result_label == "Respondido"
    assert _stage(app, lead_id)[0] == "retorno"


def test_com_ligacao_junto_continua_pedindo_o_resultado(app):
    sdr, lead_id, act_id = _waiting(app)
    sdr.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id})
    sdr.post(f"/v2/crm/atividades/{act_id}/resposta", data={"status": "respondido"})
    with app.app_context():
        db.session.get(V2Activity, act_id).type = "ligacao_whatsapp"
        db.session.commit()
    html = sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert f"/v2/crm/atividades/{act_id}/concluir" in html and f"{act_id}/encerrar" not in html

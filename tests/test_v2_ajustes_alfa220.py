"""2.0.0-alfa.220: Atividades do SDR sem a faixa Intensidade do WhatsApp (T2)."""
from tests.conftest import login
from tests.test_v2_atividades import add_user


def test_atividades_sem_a_faixa_de_intensidade(app):
    add_user(app, "sdr", pd_role="sdr")
    page = login(app, "sdr").get("/v2/crm/atividades?funcao=sdr").get_data(as_text=True)
    assert "Power Hour" in page and ">Para hoje<" in page and "Intensidade do WhatsApp" not in page

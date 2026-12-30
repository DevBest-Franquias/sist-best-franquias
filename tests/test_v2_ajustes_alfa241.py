"""2.0.0-alfa.241: a anotação mostra a foto de quem anotou, antes do nome."""
from .conftest import login
from .test_v2_arrastar_funis import _new


def test_anotacao_com_a_foto_de_quem_anotou(app):
    admin = login(app, "admin")
    url = f"/v2/crm/leads/{_new(app, sdr_id=1, sdr_stage='tentativa')}"
    admin.post(f"{url}/nota", data={"texto": "Vou ligar amanhã"})
    page = admin.get(url).get_data(as_text=True)
    heads = [part.split("</div>")[0] for part in page.split('<div class="nh">')[1:]]
    assert len(heads) == 2 and all("bp-fav" in h.split("<b>")[0] for h in heads)  # em Anotações e nos Registros

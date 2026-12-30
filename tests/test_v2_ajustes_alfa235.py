"""2.0.0-alfa.235: responsável obrigatório ao criar uma atividade; botões do Foco junto do texto."""
from app.models import db
from app.v2.models import V2Activity

from .conftest import login
from .test_v2_ajustes_alfa223 import _lead, time_sdr  # noqa: F401

WHEN = "2099-01-05T10:00"  # segunda-feira


def _select(html):
    return html.split('name="responsavel"')[1].split("</select>")[0]


def test_responsavel_obrigatorio(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        lead, alone = _lead("Um", ana), _lead("Sem SDR", None)
        db.session.commit()
    admin = login(app, "admin")
    for url in ("/v2/crm/leads/{}?funil=sdr", "/v2/crm/atividades/nova?lead={}"):
        box = _select(admin.get(url.format(lead)).get_data(as_text=True))
        assert box.startswith(" required>") and f'value="{ana}" selected' in box  # já vem quem cuida do lead
        box = _select(admin.get(url.format(alone)).get_data(as_text=True))
        assert "Escolha o responsável" in box and "selected" not in box
    data = {"lead": lead, "tipo": "ligacao", "titulo": "Ligar de novo", "quando": WHEN}
    for wrong in ("", "99999"):
        page = admin.post("/v2/crm/atividades/nova", data=dict(data, responsavel=wrong), follow_redirects=True).get_data(as_text=True)
        assert "Escolha o responsável pela atividade." in page
    admin.post("/v2/crm/atividades/nova", data=dict(data, responsavel=bia))
    login(app, "ana").post("/v2/crm/atividades/nova", data=dict(data, titulo="Da Ana"))  # o SDR agenda para si, sem o campo
    with app.app_context():
        assert {(a.title, a.owner_id) for a in V2Activity.query} == {("Ligar de novo", bia), ("Da Ana", ana)}

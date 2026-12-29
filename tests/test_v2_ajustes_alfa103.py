"""2.0.0-alfa.103: na reunião presencial, o link do Granola é obrigatório para registrar Compareceu."""

from app.models import db
from app.v2.models import V2Meeting
from tests.test_v2_ajustes_alfa98 import _setup


def test_presencial_exige_o_link_do_granola(app):
    admin, lead, meeting_id = _setup(app)
    with app.app_context():
        db.session.get(V2Meeting, meeting_id).mode = "presencial"
        db.session.commit()
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    window = page.split(f'id="resultado-{meeting_id}"')[1].split("</dialog>")[0]
    field = window.split('name="granola"')[1].split(">")[0]
    assert "required" in field and "disabled" in field  # escondido até escolher Compareceu
    url = f"/v2/crm/reunioes/{meeting_id}/resultado"

    def status():
        with app.app_context():
            return db.session.get(V2Meeting, meeting_id).status

    for link in ({}, {"granola": "  "}):
        answer = admin.post(url, data={"resultado": "compareceu", **link}, follow_redirects=True)
        assert "Informe o link do Granola." in answer.get_data(as_text=True) and status() == "agendada"
    admin.post(url, data={"resultado": "noshow_lead"})  # no-show não pede o link
    assert status() == "noshow_lead"


def test_titulos_das_secoes_sem_contador(app):
    admin, lead, _meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    head = lambda title: page.split(f"<span>{title}</span>")[1].split("</summary>")[0]  # noqa: E731
    assert "bp-bd" not in head("Dados do potencial franqueado")
    for title in ("Qualificação SDR", "Agendamento de reunião"):  # 2.0.0-alfa.209: o status, sem número
        assert not any(c.isdigit() for c in head(title).split('<span class="bp-bd')[1].split("</span>")[0].split(">")[1])

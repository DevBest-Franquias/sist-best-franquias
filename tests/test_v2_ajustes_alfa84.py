"""2.0.0-alfa.84: na atividade do Foco, editar fica fora do grupo de ações (canto do card); reunião no Escritório Best
avisa para agendar a sala."""

from .conftest import login
from .test_v2_atividades import _business, _fmt, _new_lead, _open


def test_editar_ao_lado_dos_botoes_e_aviso_da_sala(app):
    admin = login(app, "admin")
    lead = _new_lead(app, admin)
    admin.post(f"/v2/crm/leads/{lead.id}/etapa", data={"etapa": "tentativa"})
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    item = page.split('<div class="bp-fitem')[1]
    actions = item.split('<div class="bp-fa">')[1].split("</div>")[0]
    assert "Iniciar qualificação" in actions and "/editar" in actions  # ao lado dos botões (2.0.0-alfa.135)
    assert 'class="icon-btn bp-fedit"' in item
    note = page.split('id="agendar"')[1].split("bp-room-note")[1].split("</div>")[0]
    assert 'data-place-for="best"' in note
    assert 'agendar a sala de reunião <a href="https://smartroom.best3.com.br/" target="_blank"' in note  # alfa.131

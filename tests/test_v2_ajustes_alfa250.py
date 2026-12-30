"""2.0.0-alfa.250: a pessoa continua no pipeline em que estava, ao excluir o lead e com várias abas."""

import re
from datetime import timedelta

import pytest

from app.models import db
from app.v2.crm import now_br
from app.v2.models import V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_arrastar_funis import _new


@pytest.mark.parametrize("funnel, board", [("sdr", "funil-prospeccao"), ("vendas", "funil-vendas")])
def test_excluir_volta_para_o_pipeline_da_ficha(app, funnel, board):
    admin, lead, _meeting_id = _setup(app)  # reunião agendada: o lead está nos dois pipelines
    url = f"/v2/crm/leads/{lead.id}"
    box = admin.get(f"{url}?funil={funnel}").get_data(as_text=True).split('id="excluir-lead"')[1].split("</dialog>")[0]
    data = dict(re.findall(r'<input type="hidden" name="(funil)" value="(\w+)"', box))
    action = re.search(r'action="([^"]+)"', box)[1]
    assert data == {"funil": funnel}
    assert admin.post(action, data={**data, "confirmo": "1"}).location.endswith(f"/v2/crm/{board}")


def test_cada_aba_continua_no_pipeline_dela(app):
    admin, lead, _meeting_id = _setup(app)
    other = _new(app, sdr_stage="tentativa")
    url = f"/v2/crm/leads/{lead.id}"
    admin.get(f"{url}?funil=sdr")
    admin.get(f"/v2/crm/leads/{other}?funil=sdr")  # outra aba
    page = admin.get(url, headers={"Referer": f"http://localhost{url}"}).get_data(as_text=True)
    assert 'name="funil" value="sdr"' in page
    assert 'name="funil" value="vendas"' in login(app, "admin").get(url).get_data(as_text=True)  # sem ter escolhido, o da etapa


def test_presenca_continua_aparecendo_depois_do_horario(app):
    admin, lead, meeting_id = _setup(app)

    def chips():
        page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
        return [page.split(f'id="{part}"')[1].split(end)[0] for part, end in (("agendamento", "</details>"), ("foco", "</section>"))]

    def change(**values):
        with app.app_context():
            for key, value in values.items():
                setattr(db.session.get(V2Meeting, meeting_id), key, value)
            db.session.commit()

    assert all("Aguardando confirmação" in part for part in chips())
    change(starts_at=now_br() - timedelta(minutes=5))
    box, focus = chips()
    assert "Não confirmada" in box and "Não confirmada" in focus and "bp-meet-copy" not in box  # o link já não vale
    change(confirmed_at=now_br() - timedelta(hours=1))
    assert all(">Confirmada" in part.replace("</svg>", ">") for part in chips())

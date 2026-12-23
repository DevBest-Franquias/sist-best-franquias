"""2.0.0-alfa.107: toda mensagem do topo some sozinha (theme.js), não só a de sucesso."""

import re
from pathlib import Path

from tests.test_v2_ajustes_alfa98 import _setup

STATIC = Path(__file__).resolve().parent.parent / "public" / "static"


def test_mensagem_de_erro_tambem_some(app):
    admin, lead, meeting_id = _setup(app)
    page = admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu"},
                      follow_redirects=True).get_data(as_text=True)
    assert re.search(r'<div class="flash flash-error" data-flash role="alert">', page)
    assert 'querySelectorAll(".container > [data-flash]")' in (STATIC / "theme.js").read_text(encoding="utf-8")

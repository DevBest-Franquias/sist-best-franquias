"""2.0.0-alfa.253: a tabela Por SDR do Painel com todos os números, na ordem pedida."""

import re

from app.models import db
from app.v2.models import V2Message

from .conftest import login
from .test_v2_ajustes_alfa223 import DIA, _act, _call, _h, _lead, _meet, time_sdr  # noqa: F401


def _table(page):
    table = page.split('pn-all">')[1].split("</table>")[0]
    heads = re.findall(r'<th scope="col" class="num[^>]*>([^<]+)</th>', table)
    rows = {re.sub(r"<[^>]+>", "", r.split("</th>")[0].split("</span><")[-1] if "pn-who" in r else r.split("</th>")[0]).strip():
            re.findall(r'<td class="num[^>]*>([^<]*)</td>', r) for r in table.split("<tr>")[3:]}
    return heads, rows, re.findall(r'<th scope="col" class="num[^"]*is-on[^>]*>([^<]+)</th>', table)


def test_por_sdr_com_todos_os_numeros(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        um, dois = _lead("Um", ana), _lead("Dois", ana)
        _call(_act(um, "ligacao", "desligou", ana, _h(9, 5)), um, ana, _h(9))
        for hour in (10, 11):
            _call(_act(um), um, ana, _h(hour))
        _call(_act(dois), dois, ana, _h(12))
        db.session.add(V2Message(lead_id=um, user_id=ana, at=_h(13), again=False))
        _meet(um, ana, "noshow_lead", _h(14))
        _meet(um, ana, "compareceu", _h(16), again=True)
        _meet(dois, ana, "cancelada", _h(17))  # não é "para o dia"
        db.session.commit()
    admin = login(app, "admin")
    heads, rows, on = _table(admin.get(f"/v2/crm/?periodo=datas&de={DIA}&ate={DIA}").get_data(as_text=True))
    assert heads == ["Tentativas", "Contatos únicos", "Contatos novos", "Atendidas", "Enviadas", "Novas agendadas", "Reagendadas",
                     "Total agendadas", "Para o dia", "Realizadas", "% de no show"]
    line = ["4", "2", "2 (50%)", "1 (25%)", "1", "2", "1", "3", "2", "1", "67%"]
    assert line in rows.values() and rows["Time"] == line
    assert ["0", "0", "0 (0%)", "0 (0%)", "0", "0", "0", "0", "0", "0", "—"] in rows.values()  # a Bia
    assert on == heads[:4]
    # a tabela é a mesma em qualquer análise; só o destaque muda. Em vários dias, "Para o período"
    page = admin.get(f"/v2/crm/?parte=agendadas&periodo=datas&de={DIA}&ate=2026-03-11").get_data(as_text=True)
    more, rows, on = _table(page)
    assert more[8] == "Para o período" and rows["Time"] == line and on == heads[5:8]
    assert "Novas agendadas<b>2</b>" in page and "Reagendadas<b>1</b>" in page

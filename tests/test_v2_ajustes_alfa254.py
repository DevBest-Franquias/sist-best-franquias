"""2.0.0-alfa.254: Hora a hora do Painel com uma barra para cada SDR."""

from app.models import User, db
from app.v2 import painel as pn

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa223 import DIA, _act, _call, _h, _lead, time_sdr  # noqa: F401


def test_uma_barra_por_sdr_em_cada_hora(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        db.session.get(User, ana).name, db.session.get(User, bia).name = "Ana Souza", "Bia Lima"
        um, dois = _lead("Um", ana), _lead("Dois", bia)
        _call(_act(um, "ligacao", "desligou", ana, _h(9, 30)), um, ana, _h(9))
        for minute in (10, 20, 30):
            _call(_act(dois), dois, bia, _h(9, minute))
        db.session.commit()
    url = f"/v2/crm/?periodo=datas&de={DIA}&ate={DIA}"
    admin = login(app, "admin")
    page = admin.get(url).get_data(as_text=True)
    box = page.split("<h3>Hora a hora</h3>")[1].split('data-pn-pane="tabela"')[0]
    assert '<i class="is-s1"></i>Ana Souza' in box and '<i class="is-s2"></i>Bia Lima' in box and "<figure>" not in box
    # quem mais ligou vem primeiro na tabela, mas a cor e a ordem das barras são sempre as mesmas
    assert "09h às 10h|Ana Souza: 1 · atendidas: 1 (100%)|Bia Lima: 3 · atendidas: 0 (0%)|Time: 4 · atendidas: 1 (25%)" in box
    assert '<i class="is-s1" style="height: 25.0%"><b>1</b></i><i class="is-s2" style="height: 75.0%"><b>3</b></i>' in box
    alone = admin.get(f"{url}&sdr={bia}").get_data(as_text=True)  # um SDR só: tentativas e atendidas
    assert "09h às 10h|Tentativas: 3|Atendidas: 0 (0%)" in alone and "is-people" not in alone


def test_do_setimo_sdr_em_diante_cinza(app):
    ids = [add_user(app, f"sdr{n}", pd_role="sdr") for n in "abcdefg"]
    with app.app_context():
        people = [db.session.get(User, i) for i in ids]
        chart = pn.hour_chart(pn.Panel(DIA, DIA), people[::-1], people)
        assert [c for _u, c in chart.people] == ["s1", "s2", "s3", "s4", "s5", "s6", "s0"]

"""2.0.0-alfa.230: Dashboard TV no menu da Liderança. As páginas são da 2.0.0-alfa.236."""
from .conftest import login
from .test_v2_ajustes_alfa223 import time_sdr  # noqa: F401


def test_dashboard_tv(app, time_sdr):  # noqa: F811
    page = login(app, "admin").get("/v2/gestao/tv")
    html = page.get_data(as_text=True)
    assert page.status_code == 200 and "<h1>Dashboard TV</h1>" in html
    menu = html.split('id="v2-menu"')[1].split("</aside>")[0]
    assert menu.index("Metas e KPI") < menu.index("Dashboard TV")
    assert login(app, "ana").get("/v2/gestao/tv").status_code in (302, 403, 404)  # o SDR não tem Liderança

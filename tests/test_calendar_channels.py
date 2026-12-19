import io
from datetime import date

from app.goals import easter, holidays, national_holidays, workdays
from app.models import Base, db

from .conftest import xlsx


def test_national_holidays_and_card(app, client, user_client):
    assert easter(2026) == date(2026, 4, 5)
    assert date(2026, 6, 4) in national_holidays(2026)  # Corpus Christi
    client.post("/metas/feriados", data={"acao": "nacionais", "ano": "2026", "mes": "2026-11"})
    with app.app_context():
        assert {date(2026, 11, 2), date(2026, 11, 20), date(2026, 12, 25)} <= holidays()
        assert workdays(date(2026, 11, 1), date(2026, 11, 30)) == 19  # 21 dias de semana menos 02/11 e 20/11 (15/11 é domingo)
    page = client.get("/metas?mes=2026-11").get_data(as_text=True)
    assert "Dias úteis e feriados" in page and "Consciência Negra" in page and "19 dia(s) útil(eis)" in page
    client.post("/metas/feriados", data={"feriados": "25/12/2026", "mes": "2026-11"})
    with app.app_context():
        assert holidays() == {date(2026, 12, 25)}
    user_client.post("/metas/feriados", data={"acao": "nacionais", "ano": "2027"})
    with app.app_context():
        assert holidays() == {date(2026, 12, 25)}
    assert "Salvar feriados" not in user_client.get("/metas").get_data(as_text=True)


def test_base_channels(app, client):
    rows = [["Nome", "Telefone", "E-mail"], ["Ana", "11911110001", "ana@x.com"]]
    client.post("/bases/nova", data={"name": "Com LinkedIn", "canais": ["ligacao", "linkedin"],
                                     "file": (io.BytesIO(xlsx(rows)), "b.xlsx")}, content_type="multipart/form-data")
    client.post("/bases/nova", data={"name": "Padrão", "file": (io.BytesIO(xlsx(rows)), "b.xlsx")},
                content_type="multipart/form-data")
    with app.app_context():
        linked = Base.query.filter_by(name="Com LinkedIn").one()
        assert linked.channel_list == ["ligacao", "linkedin"]
        assert Base.query.filter_by(name="Padrão").one().channel_list == ["ligacao", "whatsapp"]  # e-mail é opcional
        base_id = linked.id
    page = client.get(f"/bases/{base_id}").get_data(as_text=True)
    table_head = page.split("<thead>")[1].split("</thead>")[0]
    assert "LinkedIn" in table_head and "WhatsApp" not in table_head
    form = client.get("/bases/nova").get_data(as_text=True)
    assert 'value="linkedin" >' in form or 'value="linkedin"  >' in form or "(opcional)" in form
    fila = client.get("/fila").get_data(as_text=True)
    assert "LinkedIn feito" in fila  # a pessoa está numa base com LinkedIn
    client.post(f"/bases/{base_id}/renomear", data={"name": "Com LinkedIn", "canais_enviados": "1",
                                                     "canais": ["whatsapp"]})
    with app.app_context():
        assert db.session.get(Base, base_id).channel_list == ["whatsapp"]

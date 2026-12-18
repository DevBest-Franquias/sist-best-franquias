import io
from datetime import date

from app.metrics import base_summary, compute_coverage
from app.models import Activity, Base, Contact, db

from .conftest import xlsx


def upload_base(client, name, rows, filename="base.xlsx"):
    data = rows if isinstance(rows, bytes) else xlsx(rows)
    return client.post("/bases/nova", data={"name": name, "file": (io.BytesIO(data), filename)},
                       content_type="multipart/form-data")


def upload_activity(client, channel, rows, default_date="", filename="ativ.xlsx"):
    data = rows if isinstance(rows, bytes) else xlsx(rows)
    return client.post("/atividades/subir",
                       data={"channel": channel, "default_date": default_date, "file": (io.BytesIO(data), filename)},
                       content_type="multipart/form-data")


def test_requires_login(app):
    client = app.test_client()
    for url in ["/", "/atividades", "/atividades/subir", "/bases/nova"]:
        response = client.get(url)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_login_rejects_wrong_password(app):
    response = app.test_client().post("/login", data={"username": "admin", "password": "errada"})
    assert "E-mail ou senha inválidos" in response.get_data(as_text=True)


def test_import_base_with_treatment_and_dedup(app, client):
    response = upload_base(client, "Feira 2026", [
        ["Nome Completo", "Telefone", "E-mail"],
        ["MARIA DA SILVA", "(11) 98765-4321", "Maria@Exemplo.com"],
        ["Maria Duplicada", "+55 11 98765-4321", ""],  # mesmo telefone -> descartado
        ["João Souza", "21 8765-4321", None],  # 8 dígitos -> recebe o 9
        ["Sem Telefone", "", "x@y.com"],
    ])
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Base criada" in body

    with app.app_context():
        base = Base.query.filter_by(name="Feira 2026").one()
        contacts = {c.phone: c for c in Contact.query.filter_by(base_id=base.id)}
        assert set(contacts) == {"11987654321", "21987654321"}
        maria = contacts["11987654321"]
        assert maria.full_name == "Maria da Silva"
        assert maria.first_name == "Maria"
        assert maria.email == "maria@exemplo.com"
        assert contacts["21987654321"].email is None


def test_same_phone_allowed_in_different_bases_and_duplicate_name_rejected(app, client):
    rows = [["Nome", "Celular"], ["Ana", "11999990000"]]
    upload_base(client, "Base A", rows)
    upload_base(client, "Base B", rows)
    response = upload_base(client, "base a", rows)
    assert response.status_code == 400
    with app.app_context():
        assert Contact.query.filter_by(phone="11999990000").count() == 2


def test_missing_required_columns(client):
    response = upload_base(client, "Ruim", [["Nome", "Cidade"], ["Ana", "SP"]])
    assert response.status_code == 400
    assert "telefone" in response.get_data(as_text=True)


def test_csv_with_semicolon(app, client):
    csv_data = "Nome completo;Primeiro nome;Telefone;Email\nCarlos Lima;Carlão;(31) 99876-5432;C@X.COM\n"
    response = upload_base(client, "CSV", csv_data.encode("cp1252"), filename="base.csv")
    assert response.status_code == 200
    with app.app_context():
        c = Contact.query.one()
        assert (c.first_name, c.phone, c.email) == ("Carlos", "31998765432", "c@x.com")


def test_activity_counts_for_every_base_with_the_phone(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "11999990001"]])
    upload_base(client, "Base B", [["Nome", "Telefone"], ["Ana", "(11) 99999-0000"], ["Caio", "11999990002"]])

    response = upload_activity(client, "ligacao", [
        ["Telefone", "Data"],
        ["+55 11 99999-0000", "01/10/2026"],
        ["11999990000", "02/10/2026"],
        ["11 9999-0001", "02/10/2026"],  # 8 dígitos: vira 11999990001
        ["11988887777", "02/10/2026"],  # não está em nenhuma base
        ["xx", "02/10/2026"],
    ])
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Base A" in body and "Base B" in body

    with app.app_context():
        assert Activity.query.count() == 4
        a = base_summary(Base.query.filter_by(name="Base A").one().id)
        b = base_summary(Base.query.filter_by(name="Base B").one().id)
        assert a.worked["ligacao"] == 2 and a.activities["ligacao"] == 3
        assert a.percent("ligacao") == 100.0
        assert b.worked["ligacao"] == 1 and b.percent("ligacao") == 50.0
        assert b.worked["whatsapp"] == 0
        assert a.coverage.status == "concluida"
        assert a.coverage.days == 2


def test_same_file_cannot_be_uploaded_twice(client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"]])
    # mesmo arquivo (bytes idênticos): o .xlsx guarda a hora em que foi gerado
    rows = xlsx([["Telefone", "Data"], ["11999990000", "01/10/2026"]])
    assert upload_activity(client, "whatsapp", rows).status_code == 200
    response = upload_activity(client, "whatsapp", rows)
    assert response.status_code == 400
    assert "já foi enviado" in response.get_data(as_text=True)
    assert upload_activity(client, "ligacao", rows).status_code == 200  # outro canal pode


def test_default_date_and_email_matching(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone", "Email"], ["Ana", "11999990000", "ana@x.com"]])
    response = upload_activity(client, "email", [["E-mail"], ["ANA@X.COM"]], default_date="2026-10-05")
    assert response.status_code == 200
    with app.app_context():
        activity = Activity.query.one()
        assert activity.contact_date == date(2026, 10, 5)
        assert base_summary(Base.query.one().id).worked["email"] == 1


def test_activity_without_date_column_requires_default_date(client):
    response = upload_activity(client, "ligacao", [["Telefone"], ["11999990000"]])
    assert response.status_code == 400


def test_base_page_history_and_export(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"]])
    upload_activity(client, "whatsapp", [["Telefone", "Data"], ["11999990000", "03/10/2026"], ["11999990000", "03/10/2026"]])
    with app.app_context():
        base = Base.query.one()
        contact = Contact.query.one()

    page = client.get(f"/bases/{base.id}").get_data(as_text=True)
    assert "(11) 99999-0000" in page and "03/10/2026" in page

    history = client.get(f"/contatos/{contact.id}/historico").get_json()
    whatsapp = next(c for c in history["channels"] if c["key"] == "whatsapp")
    assert whatsapp["total"] == 2
    assert whatsapp["entries"] == [{"date": "03/10/2026", "count": 2}]

    export = client.get(f"/bases/{base.id}/exportar.xlsx")
    assert export.status_code == 200
    assert export.data[:2] == b"PK"

    assert client.get(f"/bases/{base.id}?status=nao_contatados").status_code == 200
    assert client.get("/").status_code == 200


def test_delete_upload_removes_activities(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"]])
    upload_activity(client, "ligacao", [["Telefone", "Data"], ["11999990000", "03/10/2026"]])
    with app.app_context():
        from app.models import ActivityUpload
        upload_id = ActivityUpload.query.one().id
    client.post(f"/atividades/{upload_id}/excluir")
    with app.app_context():
        assert Activity.query.count() == 0


def test_compute_coverage_in_progress():
    today = date(2026, 10, 10)
    cov = compute_coverage([date(2026, 10, 1)] * 10, total=40, today=today)
    assert cov.status == "em_andamento"
    assert cov.days == 10
    assert cov.pace == 1.0
    assert cov.remaining_days == 30


def test_add_contacts_to_existing_base_ignores_repeated(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "11999990001"]])
    with app.app_context():
        base_id = Base.query.one().id
    data = xlsx([["Nome completo", "Telefone"], ["Ana Repetida", "(11) 99999-0000"],
                 ["Caio Novo", "11999990002"], ["Duda Nova", "11999990003"]])
    response = client.post("/bases/nova", data={"mode": "existente", "base_id": str(base_id),
                                                "file": (io.BytesIO(data), "mais.xlsx")},
                           content_type="multipart/form-data")
    assert response.status_code == 200
    assert "Contatos adicionados" in response.get_data(as_text=True)
    with app.app_context():
        assert Base.query.count() == 1
        names = {c.phone: c.full_name for c in Contact.query.filter_by(base_id=base_id)}
        assert len(names) == 4
        assert names["11999990000"] == "Ana"  # o repetido não sobrescreve
        assert Contact.query.filter_by(phone="11999990002").one().first_name == "Caio"

    # base existente precisa ser escolhida
    response = client.post("/bases/nova", data={"mode": "existente", "file": (io.BytesIO(data), "mais.xlsx")},
                           content_type="multipart/form-data")
    assert response.status_code == 400


def test_percent_format_and_dashboard_worked_contacts(app, client):
    from app import format_percent
    assert [format_percent(v) for v in (0, 0.4, 12.5, 54.2, 99.6, 100)] == ["0%", "<1%", "12%", "54%", "99%", "100%"]
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "11999990001"]])
    upload_activity(client, "ligacao", [["Telefone", "Data"], ["11999990000", "01/10/2026"]])
    page = client.get("/").get_data(as_text=True)
    assert "Contatos já trabalhados" in page and "50% dos 2 contatos" in page
    assert "Base trabalhada" in page and "Adicionar" in page


def test_original_files_are_kept_and_downloadable(app, client):
    first = xlsx([["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "11999990001"]])
    upload_base(client, "Base A", first, filename="lista original.xlsx")
    with app.app_context():
        base_id = Base.query.one().id
    second = xlsx([["Nome", "Telefone"], ["Ana", "11999990000"], ["Caio", "11999990002"]])
    client.post("/bases/nova", data={"mode": "existente", "base_id": str(base_id),
                                     "file": (io.BytesIO(second), "complemento.xlsx")},
                content_type="multipart/form-data")

    assert "Arquivos" in client.get("/").get_data(as_text=True)
    files = client.get(f"/bases/{base_id}/arquivos").get_json()["files"]
    assert [f["name"] for f in files] == ["complemento.xlsx", "lista original.xlsx"] or \
           sorted(f["name"] for f in files) == ["complemento.xlsx", "lista original.xlsx"]
    by_name = {f["name"]: f for f in files}
    assert by_name["lista original.xlsx"]["imported"] == 2
    assert by_name["complemento.xlsx"]["imported"] == 1 and by_name["complemento.xlsx"]["total_rows"] == 2
    assert by_name["lista original.xlsx"]["by"] == "Admin"

    download = client.get(by_name["lista original.xlsx"]["url"])
    assert download.status_code == 200 and download.data == first
    assert "lista original.xlsx" in download.headers["Content-Disposition"] or "lista%20original.xlsx" in download.headers["Content-Disposition"]

    # usuário comum também baixa
    from .conftest import login
    assert login(app, "comum").get(by_name["complemento.xlsx"]["url"]).data == second

    client.post(f"/bases/{base_id}/excluir", data={"confirm_name": "Base A"})
    with app.app_context():
        from app.models import BaseFile
        assert BaseFile.query.count() == 0


def test_failed_import_does_not_keep_file(app, client):
    upload_base(client, "Ruim", [["Nome", "Telefone"], ["Ana", "abc"]])
    with app.app_context():
        from app.models import BaseFile
        assert BaseFile.query.count() == 0 and Base.query.count() == 0


def test_base_description(app, client):
    data = xlsx([["Nome", "Telefone"], ["Ana", "11999990000"]])
    client.post("/bases/nova", data={"mode": "nova", "name": "Feira", "description": "  Leads do estande.\nPrioridade alta.  ",
                                     "file": (io.BytesIO(data), "b.xlsx")}, content_type="multipart/form-data")
    with app.app_context():
        base = Base.query.one()
        assert base.description == "Leads do estande.\nPrioridade alta."
        base_id = base.id
    assert "Leads do estande." in client.get("/").get_data(as_text=True)
    assert "Leads do estande." in client.get(f"/bases/{base_id}").get_data(as_text=True)

    client.post(f"/bases/{base_id}/renomear", data={"name": "Feira 2026", "description": "Nova descrição"})
    with app.app_context():
        base = db.session.get(Base, base_id)
        assert (base.name, base.description) == ("Feira 2026", "Nova descrição")
    client.post(f"/bases/{base_id}/renomear", data={"name": "Feira 2026", "description": "   "})
    with app.app_context():
        assert db.session.get(Base, base_id).description is None
    client.post(f"/bases/{base_id}/renomear", data={"name": "Feira 2026", "description": "x" * 2001})
    with app.app_context():
        assert db.session.get(Base, base_id).description is None  # longa demais: nada muda


def test_contact_filters_combine_and_export_what_is_filtered(app, client):
    from openpyxl import load_workbook
    # Nomes só com letras ("Pessoa CC" … "Pessoa AA", em ordem inversa): a ordem de símbolos depende da
    # collation do banco (o Postgres com locale en_US põe ":" e "@" antes de "$" e dos números).
    letters = [chr(65 + k // 26) + chr(65 + k % 26) for k in range(55)]
    rows = [["Nome", "Telefone"]] + [[f"Pessoa {letters[54 - i]}", f"119999900{i:02d}"] for i in range(55)]
    upload_base(client, "Base A", rows)
    upload_activity(client, "whatsapp", [["Telefone", "Data"], ["11999990000", "01/10/2026"], ["11999990001", "01/10/2026"]])
    upload_activity(client, "ligacao", [["Telefone", "Data"], ["11999990001", "01/10/2026"]])
    with app.app_context():
        base_id = Base.query.one().id

    page = client.get(f"/bases/{base_id}").get_data(as_text=True)
    assert "Filtrar</button>" not in page and "Ordenar" not in page and "Tempo de abordagem" not in page
    assert "55 contato(s)" in page and "Exportar" in page

    # "Sem Ligação" + "Já contatados": quem recebeu atividade, mas nenhuma ligação
    page = client.get(f"/bases/{base_id}?status=sem&status=ligacao&status=contatados").get_data(as_text=True)
    assert "1 contato(s) filtrado(s) de 55" in page
    assert "status=ligacao&amp;status=contatados" in page or "status=contatados&amp;status=ligacao" in page

    export = client.get(f"/bases/{base_id}/exportar.xlsx?status=ligacao&status=contatados")
    ws = load_workbook(io.BytesIO(export.data)).active
    data = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(data) == 1 and data[0][2] == "11" and data[0][3] == "11999990000"
    assert "filtrado" in export.headers["Content-Disposition"]

    # sem filtro exporta tudo, em ordem alfabética
    ws = load_workbook(io.BytesIO(client.get(f"/bases/{base_id}/exportar.xlsx").data)).active
    names = [r[0] for r in ws.iter_rows(min_row=2, values_only=True)]
    assert len(names) == 55 and names == sorted(names, key=str.lower)

    # paginação mantém os filtros escolhidos
    page = client.get(f"/bases/{base_id}?status=nao_contatados").get_data(as_text=True)
    assert "pagina=2" in page and "status=nao_contatados" in page.split("pagina=2")[0].rsplit("href=", 1)[-1]


def test_ddd_column_and_filter(app, client):
    upload_base(client, "Base A", [["Nome", "Telefone"], ["Ana", "11999990000"], ["Bia", "21999990001"],
                                   ["Caio", "(21) 99999-0002"], ["Duda", "31999990003"]])
    with app.app_context():
        base_id = Base.query.one().id
    page = client.get(f"/bases/{base_id}").get_data(as_text=True)
    assert ">DDD</th>" in page and 'value="21"' in page
    page = client.get(f"/bases/{base_id}?ddd=21&ddd=31").get_data(as_text=True)
    assert "3 contato(s) filtrado(s) de 4" in page and "Ana" not in page.split("<tbody>")[1]
    page = client.get(f"/bases/{base_id}?ddd=21&status=contatados").get_data(as_text=True)
    assert "0 contato(s) filtrado(s)" in page
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(client.get(f"/bases/{base_id}/exportar.xlsx?ddd=11").data)).active
    assert [r[2] for r in ws.iter_rows(min_row=2, values_only=True)] == ["11"]


def test_edit_contact(app, client):
    from .conftest import login
    upload_base(client, "Base A", [["Nome", "Telefone", "E-mail"], ["Ana", "11999990000", "ana@x.com"],
                                   ["Bia", "11999990001", ""]])
    with app.app_context():
        base_id = Base.query.one().id
        ana = Contact.query.filter_by(phone="11999990000").one().id
    assert f"/contatos/{ana}/editar" in client.get(f"/bases/{base_id}").get_data(as_text=True)

    # usuário comum também edita; volta para a página/filtro de onde veio
    comum = login(app, "comum")
    response = comum.post(f"/contatos/{ana}/editar?next=/bases/{base_id}?q=ana",
                          data={"full_name": "  ANA  MARIA SOUZA ", "phone": "(21) 8765-4321", "email": "Ana.Maria@X.com"})
    assert response.headers["Location"].endswith(f"/bases/{base_id}?q=ana")
    with app.app_context():
        c = db.session.get(Contact, ana)
        assert (c.full_name, c.first_name, c.phone, c.email) == ("Ana Maria Souza", "Ana", "21987654321", "ana.maria@x.com")

    # validações: telefone inválido, repetido na base, e-mail inválido
    for data in [{"full_name": "Ana", "phone": "123", "email": ""},
                 {"full_name": "Ana", "phone": "11999990001", "email": ""},
                 {"full_name": "Ana", "phone": "21987654321", "email": "invalido"},
                 {"full_name": " ", "phone": "21987654321", "email": ""}]:
        client.post(f"/contatos/{ana}/editar", data=data)
    with app.app_context():
        c = db.session.get(Contact, ana)
        assert (c.full_name, c.phone, c.email) == ("Ana Maria Souza", "21987654321", "ana.maria@x.com")

    # e-mail pode ser apagado
    client.post(f"/contatos/{ana}/editar", data={"full_name": "Ana Maria Souza", "phone": "21987654321", "email": ""})
    with app.app_context():
        assert db.session.get(Contact, ana).email is None

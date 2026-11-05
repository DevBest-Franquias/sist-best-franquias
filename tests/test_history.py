import csv
import io

from app.models import PipedriveUser, db

from .test_pipedrive import post, v1_activity, v1_person, webhook_env  # noqa: F401


def seed(app):
    hook = app.test_client()
    post(hook, v1_person(555, phones=("(11) 98765-4321",), name="Lead Teste"))
    post(hook, v1_activity(1, subject="Ligação atendida", due_date="2026-11-03", due_time="13:00"))
    post(hook, v1_activity(2, subject="Ligação não atendida - Ocupado", due_date="2026-11-02", due_time="13:00"))
    post(hook, v1_activity(3, subject="Ligação atendida", user_id=8, person_id=556, due_date="2026-11-03",
                           due_time="15:00"))
    with app.app_context():
        db.session.get(PipedriveUser, 8).name = "Bruno SDR"
        db.session.commit()


def test_one_day_filter(app, client):
    seed(app)
    page = client.get("/ligacoes?periodo=dia&dia=2026-11-02").get_data(as_text=True)
    assert "02/11/2026 ·" in page
    assert 'href="/ligacoes/historico?periodo=dia&amp;dia=2026-11-02&amp;sdr=7"' in page
    future = client.get("/ligacoes?periodo=dia&dia=2099-01-01").get_data(as_text=True)
    assert "01/01/2099" not in future  # dia futuro vira hoje


def test_history_by_sdr_with_person_and_phone(app, client):
    seed(app)
    page = client.get("/ligacoes/historico?periodo=custom&de=2026-11-01&ate=2026-11-04&sdr=7").get_data(as_text=True)
    assert "Lead Teste" in page and "(11) 98765-4321" in page and "Ana SDR" in page
    assert "2 ligação(ões)" in page and "Bruno SDR" not in page.split("<tbody>")[1]
    only_missed = client.get("/ligacoes/historico?periodo=custom&de=2026-11-01&ate=2026-11-04&resultado=nao_atendida")
    assert "1 ligação(ões)" in only_missed.get_data(as_text=True)
    by_phone = client.get("/ligacoes/historico?periodo=custom&de=2026-11-01&ate=2026-11-04&q=98765")
    assert "2 ligação(ões)" in by_phone.get_data(as_text=True)
    rows = list(csv.reader(io.StringIO(client.get(
        "/ligacoes/exportar.csv?periodo=custom&de=2026-11-01&ate=2026-11-04&sdr=7").get_data(as_text=True).lstrip("﻿")),
        delimiter=";"))
    assert rows[0][3:5] == ["Pessoa", "Telefone"] and rows[1][3:5] == ["Lead Teste", "(11) 98765-4321"]


def test_integration_sdr_day(app, client):
    seed(app)
    page = client.get("/integracao?dia=2026-11-03").get_data(as_text=True)
    assert "03/11/2026 por SDR" in page and "periodo=dia&amp;dia=2026-11-03&amp;sdr=8" in page


def test_daily_average_is_overall(app, client):
    seed(app)  # Ana (7): 1 ligação em 02/11 e 1 em 03/11; Bruno (8): 1 em 03/11
    hook = app.test_client()
    post(hook, v1_activity(4, subject="Ligação atendida", due_date="2026-11-03", due_time="16:00"))
    post(hook, v1_activity(5, subject="Ligação atendida", due_date="2026-11-03", due_time="17:00"))
    from app.call_metrics import overall_daily_average
    with app.app_context():
        assert overall_daily_average([7, 8]) == {7: 2.0, 8: 1.0}  # Ana: 4 ligações em 2 dias
    page = client.get("/ligacoes?periodo=dia&dia=2026-11-02").get_data(as_text=True)
    row = page.split("Ana SDR</a></td>")[1].split("</tr>")[0]
    assert '<td class="num">1</td>' in row and '<td class="num">2</td>' in row  # 1 no dia, média geral 2

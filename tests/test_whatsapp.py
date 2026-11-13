import csv
import io
from datetime import date

import app.goals as goals
from app.message_metrics import message_stats
from app.models import PipedriveUser, SalesGoal, User, db

from .conftest import login, xlsx
from .test_pipedrive import post, v1_activity, webhook_env  # noqa: F401


def seed(app, client):
    hook = app.test_client()
    post(hook, v1_activity(1, subject="Mensagem", type="whatsapp", due_date="2026-11-03", due_time="13:00"))
    post(hook, v1_activity(2, subject="Mensagem", type="whatsapp", due_date="2026-11-03", due_time="14:10",
                           person_id=556))
    post(hook, v1_activity(3, subject="Mensagem", type="whatsapp", due_date="2026-11-04", due_time="13:30"))
    post(hook, v1_activity(4, subject="Ligação atendida", due_date="2026-11-03", due_time="15:00"))  # ligação: não conta
    with app.app_context():
        db.session.get(PipedriveUser, 7).name = "Ana SDR"
        user = User.query.filter_by(username="comum").one()
        user.pd_user_id = 7
        user.is_admin = True  # a fila (congelada) só abre para quem não é SDR restrito
        db.session.commit()
    # "WhatsApp feito" registrado na Fila pela Ana (usuário ligado ao Pipedrive 7)
    client.post("/bases/nova", data={"name": "Base", "file": (io.BytesIO(xlsx([["Nome", "Telefone"],
                                                                              ["Lead", "11911110001"]])), "b.xlsx")},
                content_type="multipart/form-data")
    login(app, "comum").post("/fila/toque", data={"phone": "11911110001", "canal": "whatsapp"})


def test_message_stats(app, client):
    seed(app, client)
    today = date.today()
    with app.app_context():
        stats = message_stats(date(2026, 11, 1), max(today, date(2026, 11, 30)))
        assert stats.total == 4 and stats.manual == 1 and stats.people == 3
        ana = stats.by_sdr[0]
        assert (ana.name, ana.total) == ("Ana SDR", 4)
        assert dict(stats.by_hour) == {10: 2, 11: 1}  # 13h, 13h30 e 14h10 UTC = 10h, 10h e 11h; manual sem hora
    page = client.get(f"/ligacoes/whatsapp?periodo=custom&de=2026-11-01&ate={max(today, date(2026, 11, 30))}")
    html = page.get_data(as_text=True)
    assert "WhatsApp" in html and "pessoas alcançadas" in html and "Ana SDR" in html
    rows = list(csv.reader(io.StringIO(client.get("/ligacoes/whatsapp/exportar.csv?periodo=custom&de=2026-11-01"
                                                  "&ate=2026-11-04").get_data(as_text=True).lstrip("﻿")),
                           delimiter=";"))
    assert len(rows) == 4 and rows[1][4] == "Pipedrive"
    assert "WhatsApp</a>" in client.get("/ligacoes").get_data(as_text=True)  # aba


def test_messages_in_goals(app, client, monkeypatch):
    from datetime import datetime
    seed(app, client)
    monkeypatch.setattr(goals, "utcnow", lambda: datetime(2026, 11, 5, 18, 0))
    with app.app_context():
        db.session.add(SalesGoal(owner_id=7, month=date(2026, 11, 1), meetings=5))
        db.session.commit()
        panel = goals.build_panel(date(2026, 11, 1))
        ana = next(s for s in panel.sdrs if s.owner_id == 7)
        assert ana.month_messages == 3  # o manual é de hoje (fora do mês fixado no teste)
        day = next(d for d in goals.daily_view(panel) if d.day == date(2026, 11, 3))
        assert day.messages == 2
    page = client.get("/metas?visao=dia&dia=2026-11-03").get_data(as_text=True)
    assert "mensagens de WhatsApp" in page

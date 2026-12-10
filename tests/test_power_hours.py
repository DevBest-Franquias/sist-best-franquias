"""Power Hours guardados: início e fim no servidor e o desempenho de cada bloco pela faixa de horário."""

import json
from datetime import datetime, timedelta

from app import power_hours
from app.models import PipedriveActivity, PipedriveUser, PowerHour, User, db


def link_admin(app):
    with app.app_context():
        db.session.add(PipedriveUser(id=7, name="Ana SDR"))
        user = User.query.filter_by(username="admin").one()
        user.pd_user_id = 7
        db.session.commit()
        return user.id


def test_start_and_stop_block(app, client):
    user_id = link_admin(app)
    first = json.loads(client.post("/fila/power-hour/iniciar").data)
    again = json.loads(client.post("/fila/power-hour/iniciar").data)
    assert first["id"] == again["id"]  # um bloco por vez
    page = client.get("/fila").get_data(as_text=True)
    assert 'data-running="' + first["started_at"] in page  # o cronômetro continua em outro aparelho
    client.post("/fila/power-hour/encerrar")
    with app.app_context():
        block = PowerHour.query.one()
        assert (block.user_id, block.owner_id) == (user_id, 7) and block.ended_at is not None


def test_block_performance_by_start_hour(app, client):
    user_id = link_admin(app)
    now = datetime.utcnow().replace(second=0, microsecond=0)
    with app.app_context():
        blocks = [now - timedelta(days=2, hours=1), now - timedelta(days=1, hours=1)]  # mesma hora, dois dias
        for i, started in enumerate(blocks):
            db.session.add(PowerHour(user_id=user_id, owner_id=7, started_at=started + timedelta(seconds=40)))
            for j in range(10):  # 10 ligações por bloco, 2 e 4 atendidas; a do minuto do início conta
                db.session.add(PipedriveActivity(
                    id=100 * i + j, subject="Ligação para (11) 9", type="call", owner_id=7, person_id=j, done=True,
                    channel="ligacao", result="atendida" if j < 2 + 2 * i else "nao_atendida",
                    occurred_at=started + timedelta(minutes=5 * j)))
            db.session.add(PipedriveActivity(id=900 + i, subject="Ligação para (11) 9", type="call", owner_id=7,
                                             done=True, channel="ligacao", result="atendida",
                                             occurred_at=started + timedelta(minutes=70)))  # fora do bloco
        db.session.commit()
        summary = power_hours.summary([7])
        assert len(summary.done) == 2 and [b.calls for b in summary.done] == [10, 10]
        assert summary.calls_per_block == 10 and summary.answered_per_block == 3 and summary.rate == 30
        assert len(summary.slots) == 1 and summary.best.answered_per_block == 3
    page = client.get("/fila").get_data(as_text=True)
    assert "Golden hour dos seus Power Hours" in page and "2 bloco(s)" in page and "is-best" in page

"""Correções da auditoria das métricas (30/11/2026): rediscagem, canceladas, data da conclusão e duração."""

import json
from datetime import date

from app.call_metrics import call_stats
from app.models import Activity, PipedriveActivity, PipedrivePerson, db
from app.pipedrive import _occurred_at, delete_activity, ensure_defaults, reclassify_all, to_brasilia, upsert_activity

CANCELED = "Ligação para (85) 98171-3040 não foi atendida pelo seguinte motivo: Cancelada"
ANSWERED = "Ligação para (85) 98171-3040 atendida às 03/11/2026 10:16:05 e encerrada às 03/11/2026 10:18:10"


def call(activity_id, subject=CANCELED, time="13:15", person=555, owner=7, **extra):
    return {"id": activity_id, "subject": subject, "type": "call", "user_id": owner, "person_id": person,
            "done": True, "due_date": "2026-11-03", "due_time": time, **extra}


def seed(app, *items):
    with app.app_context():
        ensure_defaults()
        db.session.add(PipedrivePerson(id=555, name="Enzo", phones="85981713040"))
        db.session.add(PipedrivePerson(id=556, name="Marlucia", phones="85989657072"))
        for item in items:
            upsert_activity(item)
        db.session.commit()


def flags(app):
    with app.app_context():
        return {a.id: a.redial for a in PipedriveActivity.query.order_by(PipedriveActivity.id)}


def test_quick_redial_counts_once(app):
    seed(app,
         call(1, time="13:15"), call(2, time="13:16"),  # cancelou e ligou de novo em 1 min: uma tentativa
         call(3, time="13:30", subject=ANSWERED, note="Duração: 00:02:05"),
         call(4, time="13:31"),  # atendida seguida de outra ligação: a atendida conta
         call(5, time="13:40", person=556), call(6, time="13:41", owner=8, person=556))  # outro SDR: conta
    assert flags(app) == {1: True, 2: False, 3: False, 4: False, 5: False, 6: False}
    with app.app_context():
        stats = call_stats(date(2026, 11, 3), date(2026, 11, 3))
        assert (stats.total, stats.redials, stats.answered) == (5, 1, 1)
        # a rediscagem também não entra nas bases (a ligação seguinte já conta o toque do dia)
        assert Activity.query.filter_by(pd_activity_id=1).count() == 0
        assert Activity.query.filter_by(pd_activity_id=2).count() == 1


def test_redial_out_of_order_and_delete(app):
    seed(app, call(2, time="13:16"), call(1, time="13:15"))  # a seguinte chegou antes
    assert flags(app) == {1: True, 2: False}
    with app.app_context():
        delete_activity(2)
        db.session.commit()
        assert db.session.get(PipedriveActivity, 1).redial is False  # sem a seguinte, volta a contar
        assert Activity.query.filter_by(pd_activity_id=1).count() == 1


def test_reclassify_marks_redials(app):
    seed(app, call(1, time="13:15"), call(2, time="13:17"), call(3, time="13:25"))
    with app.app_context():
        PipedriveActivity.query.update({"redial": False})
        db.session.commit()
        reclassify_all()
    assert flags(app) == {1: True, 2: False, 3: False}


def test_canceled_and_people_per_day(app, client):
    seed(app, call(1, time="13:15"), call(2, time="13:30", person=556),
         call(3, time="14:00", subject=ANSWERED, note="Duração: 00:02:05"))
    with app.app_context():
        stats = call_stats(date(2026, 11, 3), date(2026, 11, 3))
        sdr = stats.by_sdr[0]
        assert (stats.canceled, sdr.canceled, sdr.people_per_day) == (2, 2, 2)
    page = client.get("/ligacoes?periodo=custom&de=2026-11-03&ate=2026-11-03&todos=1").get_data(as_text=True)
    assert "Pessoas por dia" in page and "canceladas pelo próprio SDR" in page


def test_done_on_another_day_counts_on_that_day():
    late = {"done": True, "due_date": "2026-10-01", "due_time": "12:00", "marked_as_done_time": "2026-11-25 18:00:00"}
    assert to_brasilia(_occurred_at(late)).date() == date(2026, 11, 25)
    same_day = {**late, "marked_as_done_time": "2026-10-01 18:00:00"}
    assert to_brasilia(_occurred_at(same_day)).isoformat() == "2026-10-01T09:00:00"  # mesmo dia: vale o horário
    open_task = {**late, "done": False}
    assert to_brasilia(_occurred_at(open_task)).date() == date(2026, 10, 1)


def test_webhook_payload_with_redial(app):
    """Pelo webhook (formato v1), a rediscagem é marcada quando a ligação seguinte chega."""
    hook = app.test_client()
    app.config["WTF_CSRF_ENABLED"] = False
    import os
    os.environ["PIPEDRIVE_WEBHOOK_SECRET"] = "segredo"
    try:
        for activity_id, time in ((10, "13:15"), (11, "13:16")):
            body = {"v": 1, "event": "added.activity", "meta": {"action": "added", "object": "activity", "id": activity_id},
                    "current": call(activity_id, time=time)}
            hook.post("/webhooks/pipedrive", data=json.dumps(body), content_type="application/json",
                      headers={"Authorization": "Basic dTpzZWdyZWRv"})  # u:segredo
    finally:
        os.environ.pop("PIPEDRIVE_WEBHOOK_SECRET", None)
    assert flags(app) == {10: True, 11: False}


def test_specific_rule_is_the_reason(app):
    """Regra criada para um título ("caixa postal") vira o motivo, em vez de "Sem motivo no título"."""
    from app.models import CallTitleRule
    with app.app_context():
        ensure_defaults()
        db.session.add(CallTitleRule(contains="caixa postal", result="nao_atendida", priority=20))
        db.session.commit()
    seed(app, call(1, subject="Ligação para (85) 98171-3040 não foi atendida pelo seguinte motivo: Caixa postal"),
         call(2, subject="CAIXA POSTAL", time="15:00"))
    with app.app_context():
        assert [(a.result, a.reason) for a in PipedriveActivity.query.order_by(PipedriveActivity.id)] == [
            ("nao_atendida", "Caixa postal"), ("nao_atendida", "Caixa postal")]


def test_title_correction_keeps_the_reason(app):
    """Correção de título feita à mão define o resultado, mas o motivo escrito no título continua valendo."""
    from app.models import CallTitleRule
    from app.pipedrive import title_model, title_reason
    subject = "Ligação para (21) 97969-1225 não foi atendida pelo seguinte motivo: Cancelada"
    assert title_reason(subject) == "Cancelada"
    assert title_reason("Ligação não atendida") is None
    with app.app_context():
        ensure_defaults()
        db.session.add(CallTitleRule(contains=title_model(subject), result="nao_atendida", priority=1, exact=True))
        db.session.add(CallTitleRule(contains="foi atendida", result="nao_atendida", priority=5))
        db.session.commit()
    seed(app, call(1, subject=subject), call(2, subject=subject.replace("21) 97969", "85) 98171"), time="15:00"))
    with app.app_context():
        assert [a.reason for a in PipedriveActivity.query.order_by(PipedriveActivity.id)] == ["Cancelada", "Cancelada"]

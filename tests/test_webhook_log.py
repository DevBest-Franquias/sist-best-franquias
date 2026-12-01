"""Log do webhook enxuto: guarda só os campos usados e descarta alterações sem efeito (edição em massa)."""

import json

from app.integrations import last_by_entity
from app.models import PipedriveActivity, PipedriveDeal, PipedriveEvent, db

from .test_pipedrive import post, v1_activity, webhook_env  # noqa: F401


def v2_deal(deal_id, data, previous, event_id):
    return {"meta": {"action": "change", "entity": "deal", "entity_id": str(deal_id), "id": event_id,
                     "version": "2.0", "user_id": 7},
            "data": {"id": deal_id, "title": "Negócio", "pipeline_id": 2, "stage_id": 14, "owner_id": 7,
                     "person_id": 555, "status": "open", "custom_fields": {"abc": "x" * 3000}, **data},
            "previous": previous}


def test_log_keeps_only_used_fields(app):
    hook = app.test_client()
    big = v1_activity(301, note="<p>Duração: 00:01:30</p>" + "x" * 10000, custom="y" * 5000)
    post(hook, big)
    with app.app_context():
        event = PipedriveEvent.query.one()
        stored = json.loads(event.payload)
        assert "custom" not in stored["current"] and len(stored["current"]["note"]) == 2000
        assert len(event.payload) < 3000 < len(json.dumps(big))
        assert db.session.get(PipedriveActivity, 301).duration_seconds == 90
        # o resumo continua reprocessável
        from app.pipedrive import process_event
        event.processed = False
        db.session.commit()
        assert process_event(event).processed


def test_change_without_effect_is_not_stored(app):
    hook = app.test_client()
    post(hook, v2_deal(40, {}, None, "evt-1") | {"meta": {"action": "create", "entity": "deal", "entity_id": "40",
                                                          "id": "evt-1", "version": "2.0"}})
    # edição em massa de um campo personalizado: nada a aplicar, nada a guardar
    for i in range(5):
        post(hook, v2_deal(40, {"custom_fields": {"abc": f"novo {i}"}}, {"custom_fields": {"abc": "velho"}}, f"evt-m{i}"))
    # mudança de etapa: grava e aplica
    post(hook, v2_deal(40, {"stage_id": 15}, {"stage_id": 14}, "evt-2"))
    with app.app_context():
        assert PipedriveEvent.query.count() == 2
        assert db.session.get(PipedriveDeal, 40).stage_id == 15
        deal_row = next(r for r in last_by_entity() if r["key"] == "deal")
        assert deal_row["last"] is not None and not deal_row["stale"]

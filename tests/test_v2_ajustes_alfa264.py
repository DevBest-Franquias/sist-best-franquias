"""2.0.0-alfa.264: remarcar para antes é Reunião antecipada, e não no-show."""
from datetime import timedelta

import pytest

from app.models import db
from app.v2 import migrations, painel, resultados
from app.v2.models import V2Activity, V2LeadEvent, V2Meeting

from .test_v2_ajustes_alfa85 import _setup
from .test_v2_ajustes_alfa91 import _form
from .test_v2_ajustes_alfa223 import DIA, _h, _lead, _meet, time_sdr  # noqa: F401


@pytest.mark.parametrize("hours, status, label", ((5, "antecipada", "Reunião antecipada"), (0, "noshow_closer", "No-show do closer"),
                                                 (-5, "noshow_closer", "No-show do closer")))
def test_remarcar_para_antes(app, hours, status, label):
    admin, lead, old_id = _setup(app)
    form = _form(app, quem="closer")
    with app.app_context():  # a reunião marcada fica 5 horas depois, no mesmo horário ou 5 horas antes da nova
        old = db.session.get(V2Meeting, old_id)
        old.starts_at = old.starts_at.strptime(form["quando"], "%Y-%m-%dT%H:%M") + timedelta(hours=hours)
        db.session.commit()
    admin.post(f"/v2/crm/reunioes/{old_id}/remarcar", data=form)
    with app.app_context():
        old, new = V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id).all()
        assert (old.status, new.status) == (status, "agendada")
        assert V2Activity.query.filter_by(meeting_id=old_id, kind="meeting").one().result_label == label
        texts = [e.text for e in V2LeadEvent.query.filter_by(lead_id=lead.id, kind="resultado")]
        assert any(("antecipada · pedido do closer" if hours > 0 else "No-show do closer · remarcada") in t for t in texts)
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert f">{label}</span>" in page
    if hours > 0:  # a migração corrige as que ficaram como no-show, e só elas
        with app.app_context():
            old = db.session.get(V2Meeting, old_id)
            old.status = "noshow_closer"
            db.session.commit()
            with db.engine.begin() as conn:
                migrations._reunioes_antecipadas(conn)
            db.session.expire_all()
            assert [m.status for m in V2Meeting.query.order_by(V2Meeting.id)] == ["antecipada", "agendada"]


def test_antecipada_fora_dos_numeros(app, time_sdr):  # noqa: F811
    ana, _bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        _meet(lead, ana, "compareceu", _h(10))
        before = painel.compute({ana}, DIA, DIA).total
        row = resultados.compute("sdr", {ana}, DIA.replace(day=1))[DIA]
        rate = (before.past, before.missed, before.due, row["show"], row["rate"])
        _meet(lead, ana, "antecipada", _h(15), again=True)
        db.session.commit()
        after = painel.compute({ana}, DIA, DIA).total
        row = resultados.compute("sdr", {ana}, DIA.replace(day=1))[DIA]
        assert (after.past, after.missed, after.due, row["show"], row["rate"]) == rate

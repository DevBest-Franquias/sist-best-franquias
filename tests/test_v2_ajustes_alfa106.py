"""2.0.0-alfa.106: a atividade do SDR aberta depois da reunião realizada tem o que marcar e conclui."""

from datetime import timedelta

import pytest

from app.models import db
from app.v2 import atividades as at
from app.v2 import crm
from app.v2.models import V2Activity, V2Lead
from tests.conftest import login
from tests.test_v2_ajustes_alfa98 import _setup


def _task(app, lead_id, **lead_values):
    """Atividade de WhatsApp criada à mão para o SDR, de ontem."""
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        for key, value in lead_values.items():
            setattr(lead, key, value)
        task = at.create(lead, "whatsapp", "Testar envio", crm.now_br() - timedelta(days=1), lead.sdr_id, lead.sdr_id,
                         fit=False)
        db.session.commit()
        return task.id


def test_atividade_do_sdr_depois_da_reuniao(app):
    admin, lead, _meeting_id = _setup(app)
    task = _task(app, lead.id, sdr_stage="realizada")
    url = f"/v2/crm/atividades/{task}/concluir"
    page = admin.get(url).get_data(as_text=True)
    assert "Atividade feita" in page and page.count('name="resultado"') == 1 and "checked" in page
    with app.app_context():
        before = (db.session.get(V2Lead, lead.id).sdr_stage, db.session.get(V2Lead, lead.id).sales_stage,
                  V2Activity.query.count())
    answer = login(app, "sergio").post(url, data={"resultado": "feita"}, follow_redirects=True)  # o próprio SDR
    assert "Atividade concluída." in answer.get_data(as_text=True)
    with app.app_context():
        done, now = db.session.get(V2Activity, task), db.session.get(V2Lead, lead.id)
        assert done.done and done.result_label == "Atividade feita"
        assert (now.sdr_stage, now.sales_stage, V2Activity.query.count()) == before  # a etapa não muda


@pytest.mark.parametrize("stage", list(crm.FUNNEL_LABELS["sdr"]))
def test_nenhuma_etapa_fica_sem_opcao(app, stage):
    admin, lead, _meeting_id = _setup(app)
    task = _task(app, lead.id, sdr_stage=stage)
    assert 'name="resultado"' in admin.get(f"/v2/crm/atividades/{task}/concluir").get_data(as_text=True)

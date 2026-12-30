"""2.0.0-alfa.242: atividade não se agenda para dia e hora que já passaram; e, no Painel, mensagem só de quem é SDR."""
from datetime import timedelta

from app.models import db
from app.v2 import atividades as at
from app.v2 import crm
from app.v2.models import V2Activity, V2Message

from .conftest import login
from .test_v2 import add_user
from .test_v2_arrastar_funis import _new
from .test_v2_atividades import _business, _fmt


def test_mensagem_conta_so_a_de_quem_e_sdr(app):
    """2.0.0-alfa.243: a do admin fica registrada no lead, mas não entra no Painel."""
    ana = add_user(app, "ana", pd_role="sdr")
    lead_id = _new(app, sdr_id=ana, sdr_stage="retorno")
    with app.app_context():
        for title in ("Um", "Dois"):
            db.session.add(V2Activity(lead_id=lead_id, owner_id=ana, type="whatsapp", title=title, due_at=crm.now_br(), created_at=crm.now_br()))
        db.session.commit()
        first, second = [a.id for a in V2Activity.query.filter_by(lead_id=lead_id).order_by(V2Activity.id)]
    admin, sdr = login(app, "admin"), login(app, "ana")
    for client, act, seen in ((admin, first, "<b>0</b> mensagens"), (sdr, second, "<b>1</b> mensagem")):
        answer = client.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act}, headers={"X-Modal-Form": "1"}).get_json()
        assert answer["whatsapp"].startswith("https://wa.me/")
        assert seen in admin.get("/v2/crm/?parte=mensagens").get_data(as_text=True)
    with app.app_context():
        assert V2Message.query.filter_by(lead_id=lead_id).count() == 2


def test_atividade_nao_se_agenda_para_tras(app):
    ana = add_user(app, "ana", pd_role="sdr")
    sdr = login(app, "ana")
    lead_id = _new(app, sdr_id=ana, sdr_stage="tentativa")
    form = {"lead": lead_id, "tipo": "ligacao", "titulo": "Ligar", "voltar": f"/v2/crm/leads/{lead_id}"}

    def acts():
        with app.app_context():
            return [(a.id, a.title, a.due_at) for a in V2Activity.query.filter_by(lead_id=lead_id)]

    past = crm.now_br().replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=1)
    page = sdr.post("/v2/crm/atividades/nova", data={**form, "quando": _fmt(past)}, follow_redirects=True).get_data(as_text=True)
    assert at.PAST in page and acts() == []
    assert 'name="quando" required min="' in page  # o calendário da ficha bloqueia
    assert 'value="" min="' in sdr.get(f"/v2/crm/atividades/nova?dia={past:%Y-%m-%d}").get_data(as_text=True)
    sdr.post("/v2/crm/atividades/nova", data={**form, "quando": _fmt(_business(1))})
    [(act_id, _t, due)] = acts()
    edit = f"/v2/crm/atividades/{act_id}/editar"
    assert at.PAST in sdr.post(edit, data={**form, "quando": _fmt(past)}, follow_redirects=True).get_data(as_text=True)
    assert acts() == [(act_id, "Ligar", due)]
    # a atrasada: corrige o texto sem trocar a data
    late = due - timedelta(days=14)
    with app.app_context():
        db.session.get(V2Activity, act_id).due_at = late
        db.session.commit()
    assert "data-from=" in sdr.get(edit).get_data(as_text=True)
    sdr.post(edit, data={**form, "titulo": "Ligar de novo", "quando": _fmt(late)})
    assert acts() == [(act_id, "Ligar de novo", late)]

"""2.0.0-alfa.260: a atividade concluída abre com o que foi feito e salvo nela."""
from datetime import timedelta

from app.goals import now_br
from app.models import db
from app.v2.models import V2Activity, V2Call, V2Lead

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa94 import _ready
from .test_v2_ajustes_alfa135 import _t1
from .test_v2_ajustes_alfa256 import _clear
from .test_v2_crm import QUAL


def _details(client, act_id):
    return client.get(f"/v2/crm/atividades/{act_id}/detalhes").get_data(as_text=True)


def test_detalhes_com_ligacao_reuniao_e_respostas(app):
    admin, lead_id, _url, form = _ready(app)
    act_id = _t1(app, lead_id)
    _clear(app, lead_id)
    assert admin.get(f"/v2/crm/atividades/{act_id}/detalhes").status_code == 302  # aberta: não há o que mostrar
    with app.app_context():
        owner, at = db.session.get(V2Activity, act_id).owner_id, now_br() - timedelta(minutes=20)
        db.session.add(V2Call(ref="d1", user_id=owner, lead_id=lead_id, activity_id=act_id, status="encerrada", answered=True,
                              duration=737, phone="21987654321", source="bestpipe", started_at=at, created_at=at))
        db.session.commit()
    admin.post(f"/v2/crm/atividades/{act_id}/concluir", data={**QUAL, **form, "resultado": "agendou"})
    lead_page = admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert lead_page.count(f"/v2/crm/atividades/{act_id}/detalhes") == 2  # concluídas e registros
    page = _details(admin, act_id)
    for text in ("reunião agendada com o closer", "12min17", "Reunião agendada", "Lead movido para", "Qualificação SDR"):
        assert text in page
    assert "Respostas atuais do lead" not in page and "<form" not in page.split("data-modal-body")[1].split("</main>")[0]
    # a cópia fica como foi salva, mesmo que a resposta do lead mude depois
    key = next(k for k, v in QUAL.items() if v not in ("Sim", "Não"))
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        lead.set_fields({**lead.fields(), key: "Mudou depois"})
        db.session.commit()
    page = _details(admin, act_id)
    assert QUAL[key] in page and "Mudou depois" not in page
    with app.app_context():  # atividade de antes da cópia: mostra as atuais e avisa
        db.session.get(V2Activity, act_id).saved_json = None
        db.session.commit()
    page = _details(admin, act_id)
    assert "Mudou depois" in page and "Respostas atuais do lead" in page and "Data e hora" in page


def test_detalhes_do_retorno_com_observacao_e_proximo_passo(app):
    admin, lead_id, _url, _form = _ready(app)
    act_id = _t1(app, lead_id)
    when = (now_br() + timedelta(days=3)).replace(hour=10, minute=0)
    while when.weekday() > 4:
        when += timedelta(days=1)
    admin.post(f"/v2/crm/atividades/{act_id}/concluir", data={"resultado": "ligar_depois", "obs": "Pediu para ligar cedo",
                                                              "prox_quando": when.strftime("%Y-%m-%dT%H:%M")})
    page = _details(admin, act_id)
    assert "Pediu para ligar cedo" in page and "Próxima atividade" in page and when.strftime("%d/%m/%Y") in page
    assert "Qualificação SDR</h3>" not in page


def test_detalhes_so_para_quem_ve_o_lead(app):
    admin, lead_id, _url, _form = _ready(app)
    act_id = _t1(app, lead_id)
    add_user(app, "outro", pd_role="sdr")
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        act.done, act.done_at, act.result, act.result_label = True, now_br(), "nao_con", "Não conectada"
        db.session.commit()
    url = f"/v2/crm/atividades/{act_id}/detalhes"
    assert admin.get(url).status_code == 200
    assert login(app, "outro").get(url).status_code == 404
    assert app.test_client().get(url).status_code == 302  # sem login

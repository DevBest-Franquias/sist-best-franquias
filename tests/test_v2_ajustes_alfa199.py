"""2.0.0-alfa.199: mensagens de automação e manuais, e a escolha da mensagem ao agendar atividade de WhatsApp."""

from app.models import db
from app.v2 import atividades as at
from app.v2.models import V2Activity, V2Cadence, V2Template

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _business, _fmt

URL = "/v2/crm/mensagens"


def _id(key):
    return V2Template.query.filter_by(key=key).one().id


def _groups(page):
    auto = page.split("Usadas em automação", 1)[1]
    return auto.split("Usadas manualmente", 1)


def test_lista_mostra_atividade_titulo_e_texto(app):
    admin = login(app, "admin")
    page = admin.get(URL).get_data(as_text=True)
    links = page.split('class="bp-links"')[1].split("</section>")[0]
    for name in ("Enviar WhatsApp", "Confirmar presença na reunião", "Reagendar reunião", "Enviar COF", "Prazo da COF", "Follow-up",
                 "Boas-vindas ao franqueado", "Ao agendar a reunião", "Passando para saber se você conseguiu ver a COF"):
        assert name in links, name
    auto, manual = _groups(page)
    assert "<h3>Confirmação de reunião</h3>" in auto and "<h3>Encerramento da cadência</h3>" in manual
    assert "<h3>Encerramento da cadência</h3>" not in auto and "<h3>Confirmação de reunião</h3>" not in manual


def test_trocar_a_mensagem_muda_de_grupo(app):
    admin = login(app, "admin")
    with app.app_context():
        t4, t8, t3 = _id("t4"), _id("t8"), _id("t3")
        assert {t.key for t in at.manual_templates()} == {"t4", "t5", "t6"}
    admin.post(URL + "/atividades", data={"msg_cof": t4})
    with app.app_context():
        chosen = at.slot_templates()
        assert chosen["cof"].id == t4 and chosen["confirm"].id == t3  # as outras ficam como estavam
        assert at.auto_uses()[t4] == ["Prazo da COF"] and t8 in {t.id for t in at.manual_templates()}


def test_passo_de_whatsapp_da_cadencia_entra_na_lista(app):
    admin = login(app, "admin")
    with app.app_context():
        t5 = _id("t5")
    admin.post("/v2/crm/cadencias/salvar", data={"nome": "Retomada", "passo_dia": ["0", "3"], "passo_tipo": ["ligacao", "whatsapp"],
                                                 "passo_titulo": ["Ligar", "Mandar novidade"], "passo_msg": ["", ""]})
    with app.app_context():
        cadence_id = V2Cadence.query.filter_by(name="Retomada").one().id
    page = admin.get(URL).get_data(as_text=True)
    assert "Mandar novidade" in page and "Cadência Retomada, dia 3" in page
    admin.post(URL + "/atividades", data={f"msg_cad_{cadence_id}_1": t5, f"msg_cad_{cadence_id}_0": t5})
    with app.app_context():
        steps = db.session.get(V2Cadence, cadence_id).steps
        assert steps[1]["template"] == t5 and "template" not in steps[0]  # ligação não tem mensagem
        assert at.auto_uses()[t5] == ["Mandar novidade"]


def test_agendar_whatsapp_pede_uma_mensagem_manual(app):
    admin, lead, _meeting = _setup(app)
    form = admin.get(f"/v2/crm/atividades/nova?lead={lead.id}").get_data(as_text=True)
    field = form.split('name="mensagem"')[1].split("</select>")[0]
    # desde a 2.0.0-alfa.258, a primeira opção é Texto livre
    assert field.split("<option")[1].startswith(' value="livre">Texto livre<') and "Encerramento da cadência" in field
    assert "Confirmação de reunião" not in field
    data = {"lead": lead.id, "responsavel": lead.sdr_id or 1, "tipo": "whatsapp", "titulo": "Mandar material", "quando": _fmt(_business(2))}
    answer = admin.post("/v2/crm/atividades/nova", data=data, headers={"X-Modal-Form": "1"}).get_json()
    assert "Escolha a mensagem de WhatsApp" in answer["errors"][0]
    with app.app_context():
        t4 = _id("t4")
    admin.post("/v2/crm/atividades/nova", data=dict(data, mensagem=t4))
    admin.post("/v2/crm/atividades/nova", data=dict(data, tipo="ligacao", titulo="Só ligar"))  # sem WhatsApp não pede
    with app.app_context():
        made = V2Activity.query.filter_by(title="Mandar material").one()
        assert made.template_id == t4 and V2Activity.query.filter_by(title="Só ligar").count() == 1
        made_id, auto_id = made.id, V2Activity.query.filter_by(lead_id=lead.id, kind="confirm").one().id
    # editar: a escolhida continua marcada; na criada pelo sistema, segue a padrão da atividade
    assert f'value="{t4}" selected' in admin.get(f"/v2/crm/atividades/{made_id}/editar").get_data(as_text=True)
    assert "Padrão da atividade (Confirmação de reunião)" in admin.get(f"/v2/crm/atividades/{auto_id}/editar").get_data(as_text=True)

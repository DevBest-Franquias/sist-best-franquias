"""2.0.0-alfa.258: atividade agendada à mão, com Texto livre no WhatsApp e, na ligação, sem os botões do SDR."""

from app.models import db
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Message, V2Template

from .test_v2_ajustes_alfa85 import _focus
from .test_v2_ajustes_alfa94 import _ready
from .test_v2_atividades import _business, _fmt, _open

HEAD = {"X-Modal-Form": "1"}


def _new(app, admin, lead_id, tipo, titulo, **extra):
    with app.app_context():
        sdr = db.session.get(V2Lead, lead_id).sdr_id
    admin.post("/v2/crm/atividades/nova", data={"lead": lead_id, "responsavel": sdr or 1, "tipo": tipo, "titulo": titulo,
                                                "quando": _fmt(_business(2)), **extra})
    with app.app_context():
        return V2Activity.query.filter_by(title=titulo).one()


def _item(focus, title):
    return focus.split(f"<b>{title}</b>")[1].split('class="bp-fitem')[0]


def test_texto_livre_abre_a_conversa_sem_mensagem(app):
    """Em Tentativa de contato: a agendada à mão não espera a T2 (2.0.0-alfa.259)."""
    admin, lead_id, url, _form = _ready(app)
    page, _ = _focus(admin, lead_id, "sdr")
    form = page.split('data-panel="atividade" hidden')[1].split("</form>")[0]
    field = form.split("Template da mensagem")[1].split("</select>")[0]
    assert field.split("<option")[1].startswith(' value="livre">Texto livre<') and "Padrão da atividade" not in field
    assert "WhatsApp bloqueado nesta etapa" in page  # o ícone ao lado do telefone segue a regra da T2
    for tipo, titulo in (("whatsapp", "Mandar oi"), ("ligacao_whatsapp", "Ligar e mandar oi")):
        act = _new(app, admin, lead_id, tipo, titulo, mensagem="livre")
        assert act.manual and act.free_text and act.template_id is None
        item = _item(_focus(admin, lead_id, "sdr")[1], titulo)
        assert "data-wa-go" in item and "disabled" not in item
        answer = admin.post(f"{url}/whatsapp", data={"atividade": act.id}, headers=HEAD).get_json()
        assert answer["whatsapp"].startswith("https://wa.me/55") and "?" not in answer["whatsapp"]
        with app.app_context():
            assert db.session.get(V2Activity, act.id).wait_from is not None  # conta como as outras: aguardando resposta
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead_id, text="WhatsApp enviado: Texto livre").count() == 2
        assert V2Message.query.filter_by(lead_id=lead_id).count() == 2


def test_troca_entre_texto_livre_e_template(app):
    admin, lead_id, url, _form = _ready(app)
    [auto] = [a for a in _open(app, lead_id) if a.kind == "t1"]  # a criada pelo sistema não ganha Texto livre
    assert "Texto livre" not in admin.get(f"/v2/crm/atividades/{auto.id}/editar").get_data(as_text=True)
    act = _new(app, admin, lead_id, "whatsapp", "Mandar material", mensagem="livre")
    assert "Texto livre" in admin.get(f"/v2/crm/atividades/{act.id}/editar").get_data(as_text=True)
    with app.app_context():
        template = V2Template.query.filter_by(key="t4").one().id
    edit = f"/v2/crm/atividades/{act.id}/editar"
    data = {"tipo": "whatsapp", "titulo": "Mandar material", "quando": _fmt(_business(3))}
    admin.post(edit, data={**data, "mensagem": template})
    with app.app_context():
        saved = db.session.get(V2Activity, act.id)
        assert (saved.free_text, saved.template_id) == (False, template)
    assert "?text=" in admin.post(f"{url}/whatsapp", data={"atividade": act.id}, headers=HEAD).get_json()["whatsapp"]


def test_ligacao_agendada_a_mao_sem_qualificacao_nem_agendamento(app):
    admin, lead_id, _url, _form = _ready(app)
    with app.app_context():  # sem a qualificação, para o botão Iniciar aparecer
        lead = db.session.get(V2Lead, lead_id)
        lead.set_fields({k: v for k, v in lead.fields().items() if not k.startswith(("q_", "qual_"))})
        db.session.commit()
    _new(app, admin, lead_id, "ligacao", "Ligar com calma")
    _new(app, admin, lead_id, "ligacao_whatsapp", "Ligar e escrever", mensagem="livre")
    page, focus = _focus(admin, lead_id, "sdr")
    for title in ("Ligar com calma", "Ligar e escrever"):
        item = _item(focus, title)
        assert "data-dialog-open" not in item and "Ligar</a>" in item
    [auto] = [a for a in _open(app, lead_id) if a.kind == "t1"]
    item = _item(focus, auto.title)
    assert "Iniciar qualificação" in item and "Agendar reunião" in item  # a da cadência continua com eles
    side = page.split('id="qualificacao-sdr"')[1].split('id="foco"')[0]
    assert "Iniciar qualificação" in side and "Agendar reunião" in side

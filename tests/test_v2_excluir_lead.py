"""2.0.0-alfa.186: administrador exclui o lead em qualquer etapa; COF, ligações e contato ficam."""

from app.goals import now_br
from app.models import Base, Contact, db
from app.v2.cof_models import V2CofEnvio, V2CofModelo
from app.v2.models import V2Activity, V2Call, V2Lead, V2LeadEvent, V2LeadFile, V2Meeting, V2OnbPlan, V2OnbStep

from .conftest import login
from .test_v2_onboarding import _cargo

PHONE = "21987654321"


def _seed(app, closer_id):
    now = now_br()
    with app.app_context():
        base = Base(name="Assessores")
        db.session.add(base)
        db.session.flush()
        contact = Contact(base_id=base.id, full_name="Teste Fluxo", first_name="Teste", phone=PHONE)
        db.session.add(contact)
        db.session.flush()
        ids = []
        for name in ("Teste Fluxo", "Outro Lead"):
            lead = V2Lead(name=name, phone=PHONE, category="outbound", origin="x", sdr_stage="realizada", closer_id=closer_id,
                          contact_id=contact.id if not ids else None, sales_stage="reuniao", onb_stage="inicio",
                          sdr_stage_at=now, created_at=now, updated_at=now)
            db.session.add(lead)
            db.session.flush()
            ids.append(lead.id)
            plan = V2OnbPlan(lead_id=lead.id, name="Padrão", starts_on=now.date(), created_at=now, updated_at=now)
            db.session.add(plan)
            db.session.flush()
            db.session.add_all([
                V2OnbStep(plan_id=plan.id, title="Etapa", start_day=1, end_day=2, created_at=now, updated_at=now),
                V2LeadEvent(lead_id=lead.id, at=now, kind="nota", text="oi"),
                V2LeadFile(lead_id=lead.id, filename="a.pdf", content=b"x", size=1, uploaded_at=now),
                V2Meeting(lead_id=lead.id, closer_id=closer_id, starts_at=now, mode="online", status="agendada", created_at=now),
                V2Activity(lead_id=lead.id, type="ligacao", title="Ligar", due_at=now, owner_id=closer_id, created_at=now),
                V2Call(ref=name, user_id=closer_id, lead_id=lead.id, phone=PHONE, source="webphone", direction="saida",
                       status="encerrada", answered=True, duration=60, started_at=now, created_at=now)])
        db.session.add(V2CofModelo(id="m", tipo="home_office", versao=1, r2_key="m.pdf", atual=True))
        db.session.flush()
        db.session.add(V2CofEnvio(token="t" * 43, nome_completo="Teste Fluxo", cpf="52998224725", id_cof="ABCD2345EFGH",
                                  email="p@ex.com", telefone=PHONE, modelo_cof_id="m", pdf_r2_key="envios/x.pdf",
                                  pdf_sha256="0" * 64, enviado_por="p", enviado_em=now, lead_id=ids[0]))
        db.session.commit()
        return ids


def test_admin_exclui_em_qualquer_etapa_e_so_aquele_lead(app):
    first, other = _seed(app, _cargo(app, "clara", "closer"))
    admin = login(app, "admin")
    page = admin.get(f"/v2/crm/leads/{first}").get_data(as_text=True)
    assert 'id="excluir-lead"' in page and "1 atividade, 1 reunião, 1 arquivo" in page
    url = f"/v2/crm/leads/{first}/excluir-de-vez"
    admin.post(url)  # sem confirmar, nada sai
    with app.app_context():
        assert V2Lead.query.count() == 2
    said = admin.post(url, data={"confirmo": "1"}, follow_redirects=True)
    assert said.status_code == 200 and "Lead Teste Fluxo excluído." in said.get_data(as_text=True)
    with app.app_context():
        assert [l.id for l in V2Lead.query] == [other]
        for model in (V2LeadEvent, V2LeadFile, V2Meeting, V2Activity, V2OnbPlan):
            assert [r.lead_id for r in model.query.filter(model.lead_id.isnot(None))] == [other], model
        assert V2OnbStep.query.filter_by(title="Etapa").count() == 1
        assert V2CofEnvio.query.one().lead_id is None and Contact.query.count() == 1
        gone = V2Call.query.filter_by(ref="Teste Fluxo").one()
        assert gone.lead_id is None and gone.hidden  # conta como ligação, sem voltar para a lista de números sem lead
    assert admin.post(url, data={"confirmo": "1"}).status_code == 404


def test_quem_nao_e_admin_nao_exclui(app):
    first, _other = _seed(app, _cargo(app, "clara", "closer"))
    closer = login(app, "clara")
    assert "excluir-lead" not in closer.get(f"/v2/crm/leads/{first}").get_data(as_text=True)
    answer = closer.post(f"/v2/crm/leads/{first}/excluir-de-vez", data={"confirmo": "1"})
    assert answer.status_code == 302 and "/crm/funil" not in answer.location  # sem permissão: aviso e tela inicial
    with app.app_context():
        assert V2Lead.query.count() == 2

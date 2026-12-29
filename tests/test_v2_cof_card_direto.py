"""2.0.0-alfa.77: Gerar COF "Sem vincular a um lead" cria o card direto em COF enviada no Pipeline do Closer (em
Inseridos individualmente no sistema, sem SDR), e o closer já trabalha o card sem precisar de reunião."""

from datetime import timedelta

from app.models import User, db, utcnow
from app.v2 import cof_publico, crm
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Activity, V2Lead, V2LeadEvent

from .conftest import login
from .test_v2_cof_envio import DADOS, r2  # noqa: F401 (fixture)
from .test_v2_cof_envio import _seed as seed_cof

NOVO = dict(DADOS, nome_completo="Marcos Vieira", telefone="(21) 91234-5678", email="marcos@exemplo.com",
            cpf="111.444.777-35")


def _direct(app):
    with app.app_context():
        lead = V2Lead.query.filter_by(entrada=crm.ENTRY_COF).one_or_none()
        if lead is not None:
            db.session.expunge(lead)
        return lead


def test_cof_sem_lead_cria_card_em_cof_enviada(app, r2):  # noqa: F811
    seed_cof(app)
    with app.app_context():
        cof_publico.ligar(True)
        closer_id = User.query.filter_by(username="closer").one().id
    closer = login(app, "closer")
    form = closer.get("/v2/cof/nova?sem_lead=1").get_data(as_text=True)
    assert "Vai virar card no Pipeline do Closer" in form
    resp = closer.post("/v2/cof/nova", data=dict(NOVO, sem_lead="1"))
    assert resp.status_code == 302
    lead = _direct(app)
    assert lead is not None and lead.name == "Marcos Vieira" and lead.phone == "21912345678"
    assert lead.sales_stage == "cof" and lead.closer_id == closer_id and lead.sdr_id is None
    assert lead.base_id is None and lead.lead_base_id is None and lead.origin == crm.COF_ORIGIN
    with app.app_context():
        envio = V2CofEnvio.query.filter_by(nome_completo="Marcos Vieira").one()
        assert envio.lead_id == lead.id
        acts = V2Activity.query.filter_by(lead_id=lead.id).all()
        assert [(a.owner_id, a.title) for a in acts] == [(closer_id, "Prazo da COF: falar sobre o vencimento dos 10 dias")]
        kinds = [(e.kind, e.funnel, e.to_stage) for e in V2LeadEvent.query.filter_by(lead_id=lead.id)]
        assert ("etapa", "sdr", "realizada") not in kinds  # não conta como ganho de SDR
        assert ("etapa", "vendas", "cof") in kinds
    # no Pipeline do Closer, em COF enviada; fora do Pipeline SDR
    board = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert "Marcos Vieira" in board.split('id="etapa-cof"')[1].split("</section>")[0]
    admin = login(app, "admin")
    assert "Marcos Vieira" not in admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    # em Inseridos individualmente no sistema
    assert "Marcos Vieira" in admin.get("/v2/crm/bases/inseridos").get_data(as_text=True)
    # o closer já move o card, sem registrar reunião, depois dos 10 dias do envio da COF (2.0.0-alfa.201)
    closer.post(f"/v2/crm/leads/{lead.id}/vendas", data={"etapa": "apto_cfe"})
    with app.app_context():
        assert db.session.get(V2Lead, lead.id).sales_stage == "cof"
        V2CofEnvio.query.filter_by(lead_id=lead.id).one().mandado_em = utcnow() - timedelta(days=10)
        db.session.commit()
    closer.post(f"/v2/crm/leads/{lead.id}/vendas", data={"etapa": "apto_cfe"})
    with app.app_context():
        assert db.session.get(V2Lead, lead.id).sales_stage == "apto_cfe"


def test_telefone_que_ja_e_de_um_lead_vincula_a_cof(app, r2):  # noqa: F811
    lead_id = seed_cof(app)
    with app.app_context():
        cof_publico.ligar(True)
        before = V2Lead.query.count()
    closer = login(app, "closer")
    closer.post("/v2/cof/nova", data=dict(DADOS, sem_lead="1"))  # mesmo telefone do lead do seed
    with app.app_context():
        assert V2Lead.query.count() == before
        assert V2CofEnvio.query.one().lead_id == lead_id
    assert _direct(app) is None


def test_previa_e_cof_vinculada_nao_criam_card(app, r2):  # noqa: F811
    lead_id = seed_cof(app)
    closer = login(app, "closer")
    with app.app_context():
        before = V2Lead.query.count()
    # antes da virada só gera a prévia: nada é gravado
    assert closer.post("/v2/cof/nova", data=dict(NOVO, sem_lead="1")).status_code == 200
    with app.app_context():
        cof_publico.ligar(True)
    closer.post("/v2/cof/nova", data=dict(NOVO, lead=str(lead_id)))
    with app.app_context():
        assert V2Lead.query.count() == before
    assert _direct(app) is None

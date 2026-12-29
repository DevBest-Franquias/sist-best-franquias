"""2.0.0-alfa.219: COF de um tipo ainda sem contrato em PDF: Gerar contrato avisa e não gera, nem do outro tipo; Metas e KPI’s
no menu do Onboarding."""
import json

from app.goals import now_br
from app.models import User, db
from app.v2 import secoes
from app.v2.cof_models import V2CofContrato, V2CofModelo, V2CofModeloContrato
from app.v2.migrations import _metas_do_onboarding
from app.v2.models import V2Lead, V2LeadEvent, V2UserAccess
from tests.conftest import login
from tests.test_v2_atividades import add_user
from tests.test_v2_cof_contratos import ENVIO_ID, _post, _seed, r2  # noqa: F401
from tests.test_v2_metas_kpis import _new
from tests.test_v2_onboarding import _cargo

URL = f"/v2/cof/contratos/novo?envio={ENVIO_ID}"


def test_cof_de_sala_sem_pdf_avisa_e_nao_gera(app, r2):  # noqa: F811
    _seed(app)
    with app.app_context():
        V2CofModelo.query.update({"tipo": "sala_comercial"})
        db.session.commit()
    closer = login(app, "closer")
    for url in (URL, URL + "&tipo=home_office", URL + "&tipo=sala_comercial"):
        page = closer.get(url).get_data(as_text=True)
        assert "ainda não há contrato em PDF desse tipo" in page and 'id="contrato-form"' not in page
        assert "A COF deste cliente é de Sala comercial/Loja física." in page and page.count("is-off") == 2
    answer = _post(closer)  # tela aberta antes, ou pedido direto
    assert answer.status_code == 400 and "ainda não há contrato em PDF desse tipo" in answer.get_data(as_text=True)
    with app.app_context():
        assert V2CofContrato.query.count() == 0
        base = V2CofModeloContrato.query.one()  # chegou o PDF: libera sozinho
        db.session.add(V2CofModeloContrato(id="00000000-0000-0000-0000-0000000000b9", tipo="sala_comercial", versao=1, r2_key=base.r2_key,
                                           campos=json.dumps(json.loads(base.campos)), atual=True))
        db.session.commit()
    page = closer.get(URL).get_data(as_text=True)
    assert 'id="contrato-form"' in page and 'name="tipo" value="sala_comercial"' in page and "is-off" not in page


# ------------------------------------------------------------------ Onboarding → Metas e KPI’s

ONB = "/v2/onboarding/metas"


def _implantado(app, impl_id):
    with app.app_context():
        lead = V2Lead(name="Rita", phone="21999990000", impl_id=impl_id, onb_stage="ganho", sdr_stage="novo",
                      sdr_stage_at=now_br(), created_at=now_br(), updated_at=now_br())
        db.session.add(lead)
        db.session.flush()
        db.session.add(V2LeadEvent(lead_id=lead.id, kind="etapa", funnel="onboarding", from_stage="implantacao",
                                   to_stage="ganho", at=now_br()))
        db.session.commit()


def test_metas_do_onboarding_no_menu(app, client):
    ivo, lia = _cargo(app, "ivo", "implantador"), _cargo(app, "lia", "implantador")
    _implantado(app, ivo)
    page = client.get(ONB).get_data(as_text=True)
    nav = page.split('class="v2-nav"')[1].split("</nav>")[0]
    assert "Metas e KPI’s · Onboarding" in page and f'is-active" href="{ONB}"' in nav
    assert "Nenhuma meta de" in page and "Franqueados implantados" in page and "Sem meta" in page  # medido, mesmo sem meta
    _new(client, "onboarding", "m:o_done", "4", {ivo: "2"})
    page = client.get(ONB).get_data(as_text=True)
    assert "<b>1</b><span>de 4</span><em>25%</em>" in page and "Por colaborador" in page and "Nenhuma meta de" not in page
    assert "<b>1</b><span>de 2</span><em>50%</em>" in client.get(f"{ONB}?pessoa={ivo}").get_data(as_text=True)
    # cada implantador vê só os próprios números, mesmo pedindo os de outra pessoa
    page = login(app, "ivo").get(f"{ONB}?pessoa={lia}").get_data(as_text=True)
    assert "<b>1</b><span>de 2</span>" in page and "de 4" not in page and "Por colaborador" not in page and ">Lia<" not in page
    page = login(app, "lia").get(ONB).get_data(as_text=True)
    assert "para você" in page and "<b>0</b>" in page


def test_metas_do_onboarding_so_para_quem_tem_a_area(app, client):
    _cargo(app, "sara", "sdr")
    sdr = login(app, "sara")
    assert "Metas e KPI’s · Onboarding" not in sdr.get(ONB, follow_redirects=True).get_data(as_text=True)
    feito, outro = add_user(app, "sob_medida"), add_user(app, "sem_painel")
    with app.app_context():
        secoes.save_access(db.session.get(User, feito), "implantador", [], None, pages={"onboarding.implantacao": "ver"})
        secoes.save_access(db.session.get(User, outro), "implantador", [], None, pages={"onboarding.atividades": "editar"})
        with db.engine.begin() as conn:
            _metas_do_onboarding(conn)
        db.session.expire_all()
        assert json.loads(db.session.get(V2UserAccess, feito).pages) == {"onboarding.implantacao": "ver", "onboarding.metas": "ver"}
        assert json.loads(db.session.get(V2UserAccess, outro).pages) == {"onboarding.atividades": "editar"}

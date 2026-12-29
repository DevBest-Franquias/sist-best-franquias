"""2.0.0-alfa.185: etapa Aguardando COF no Pipeline Closer, com a atividade Enviar COF, depois da reunião realizada."""

from datetime import timedelta

from app.models import db
from app.v2 import cof_publico, crm
from app.v2.cof_models import V2CofEnvio
from app.v2.migrations import _aguardando_cof
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Meeting

from .test_v2_ajustes_alfa99 import _gerar, _move, _registrar, _scene, _stage
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


def _coluna(page, key):
    return page.split(f'id="etapa-{key}"')[1].split("</section>")[0]


def test_reuniao_realizada_vai_para_aguardando_cof(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    [(act_id, _owner, _type, _prazo)] = _registrar(app, closer, lead_id)
    assert _stage(app, lead_id) == "aguarda_cof"
    keys = [k for k, _ in crm.SALES_STAGES]
    assert keys[:3] == ["reuniao", "aguarda_cof", "cof"]
    page = closer.get("/v2/crm/funil-vendas").get_data(as_text=True)
    assert f'data-lead="{lead_id}"' in _coluna(page, "aguarda_cof")
    assert f'data-lead="{lead_id}"' not in _coluna(page, "reuniao")
    with app.app_context():
        event = V2LeadEvent.query.filter_by(lead_id=lead_id, to_stage="aguarda_cof").one()
        assert (event.funnel, event.from_stage) == ("vendas", "reuniao")
    # sem a COF, não avança; com ela, concluir a atividade leva para COF
    assert crm.COF_FIRST in _move(closer, lead_id, "cof") and _stage(app, lead_id) == "aguarda_cof"
    url = f"/v2/crm/atividades/{act_id}/concluir"
    assert crm.COF_FIRST in closer.get(url).get_data(as_text=True)
    _gerar(closer, lead_id)
    form = closer.get(url).get_data(as_text=True)
    assert "COF enviada" in form and "Reunião realizada · COF enviada" not in form
    closer.post(url, data={"resultado": "realizada"})
    assert _stage(app, lead_id) == "cof"


def test_no_show_nao_passa_por_aguardando_cof(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _registrar(app, closer, lead_id, "noshow_lead")
    assert _stage(app, lead_id) is None


def test_cof_gerada_e_nao_enviada_tambem_cria_a_atividade(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _gerar(closer, lead_id)
    assert len(_registrar(app, closer, lead_id)) == 1 and _stage(app, lead_id) == "aguarda_cof"


def test_cof_ja_enviada_nao_pede_de_novo(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    _gerar(closer, lead_id)
    with app.app_context():
        V2CofEnvio.query.one().mandado_em = crm.now_br()
        db.session.commit()
    assert _registrar(app, closer, lead_id) == [] and _stage(app, lead_id) == "aguarda_cof"


def test_migracao_leva_quem_ja_fez_a_reuniao(app, r2):  # noqa: F811
    _closer, lead_id, _act = _scene(app)
    with app.app_context():
        now = crm.now_br().replace(microsecond=0)
        base, meeting = db.session.get(V2Lead, lead_id), V2Meeting.query.one()
        base.sales_stage_at, meeting.result_at = now - timedelta(days=3), now - timedelta(days=1)
        outro = V2Lead(name="Remarcada", phone="21987650000", category="inbound", closer_id=base.closer_id,
                       sdr_stage="reuniao", sdr_stage_at=now, sales_stage="reuniao", sales_stage_at=now, created_at=now,
                       updated_at=now)
        db.session.add(outro)
        db.session.flush()
        for status in ("compareceu", "agendada"):  # a última ainda vai acontecer: fica em Reunião agendada
            db.session.add(V2Meeting(lead_id=outro.id, closer_id=base.closer_id, starts_at=now, status=status, mode="online",
                                     created_at=now))
            db.session.flush()
        db.session.commit()
        outro_id = outro.id
        _aguardando_cof(db.session.connection())
        db.session.commit()
        db.session.expire_all()
        lead = db.session.get(V2Lead, lead_id)
        assert (lead.sales_stage, lead.sales_stage_at) == ("aguarda_cof", now - timedelta(days=1))
        assert V2LeadEvent.query.filter_by(lead_id=lead_id, to_stage="aguarda_cof").one().at == now - timedelta(days=1)
        assert db.session.get(V2Lead, outro_id).sales_stage == "reuniao"
        assert V2Activity.query.filter_by(kind="cof").count() == 0 and cof_publico.ligado()

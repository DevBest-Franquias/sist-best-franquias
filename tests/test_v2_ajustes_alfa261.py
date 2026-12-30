"""2.0.0-alfa.261: toda ligação da prospecção tem as mesmas classificações; a criada à mão não traz qualificação nem agenda."""
import re
from datetime import timedelta

import pytest

from app.goals import now_br
from app.models import db
from app.v2 import atividades as at
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .test_v2_ajustes_alfa94 import _ready
from .test_v2_ajustes_alfa135 import CALL_RESULTS, _t1
from .test_v2_ajustes_alfa256 import _clear
from .test_v2_ajustes_alfa258 import _new
from .test_v2_atividades import _business, _fmt, _open


def _window(admin, act_id):
    return admin.get(f"/v2/crm/atividades/{act_id}/concluir").get_data(as_text=True).split("data-modal-body")[1]


def _names(page):
    return re.findall(r"<span><b>([^<]+)</b>", page.split('class="bp-res"')[1].split("</fieldset>")[0])


@pytest.mark.parametrize("booked", (False, True))
def test_mesmas_opcoes_na_criada_a_mao(app, booked):
    admin, lead_id, url, form = _ready(app)
    _clear(app, lead_id)
    first = _names(_window(admin, _t1(app, lead_id)))
    assert len(first) == 9  # 4 motivos de Não conectada e 5 de Conectada
    if booked:
        admin.post(f"{url}/reuniao", data=form)
    for tipo in ("ligacao", "ligacao_whatsapp"):
        page = _window(admin, _new(app, admin, lead_id, tipo, f"A mão {tipo}", mensagem="livre").id)
        assert _names(page) == first
        assert "data-report" not in page and "data-meet-fixed" not in page and " data-qual " not in page
        assert ("data-meet-fields" in page) is not booked  # sem reunião: os campos só ao escolher Reunião agendada


@pytest.mark.parametrize("stage", ("novo", "tentativa", "retorno", "reagendar", "reuniao", "realizada", "perdido"))
def test_mesmos_nomes_em_qualquer_etapa(app, stage):
    _admin, lead_id, _url, _form = _ready(app)
    with app.app_context():
        lead, act = db.session.get(V2Lead, lead_id), V2Activity.query.filter_by(lead_id=lead_id, kind="t1").one()
        first = [(r.id, r.label) for r in at.results_for(act, lead)]
        assert [i for i, _ in first] == CALL_RESULTS
        lead.sdr_stage = stage
        for act.kind in ("t1", "t2", None):
            for act.manual in (False, True):
                assert [(r.id, r.label) for r in at.results_for(act, lead)] == first
        db.session.rollback()


def test_reuniao_marcada_continua(app):
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/reuniao", data=form)
    when = _fmt(_business(3))
    for n, (result, more) in enumerate((("agendou", {}), ("desligou", {}), ("invalido", {}), ("nao_con:caixa", {}),
                                        ("ligar_depois", {"prox_quando": when}))):
        act = _new(app, admin, lead_id, "ligacao", f"Ligar {n}")
        admin.post(f"/v2/crm/atividades/{act.id}/concluir", data={"resultado": result, **more})
        with app.app_context():
            assert db.session.get(V2Activity, act.id).result == result.split(":")[0]
            assert db.session.get(V2Lead, lead_id).sdr_stage == "reuniao"
            assert V2Meeting.query.filter_by(lead_id=lead_id).one().status == "agendada"
    assert any(a.title.startswith("Retorno de contato") for a in _open(app, lead_id))
    act = _new(app, admin, lead_id, "ligacao", "Desistiu")
    admin.post(f"/v2/crm/atividades/{act.id}/concluir", data={"resultado": "sem_interesse"})
    with app.app_context():
        assert db.session.get(V2Lead, lead_id).sdr_stage == "reagendar"


def test_criada_a_mao_nao_cobra_a_qualificacao(app):
    admin, lead_id, _url, form = _ready(app)
    _clear(app, lead_id)
    act = _new(app, admin, lead_id, "ligacao", "Ligar de novo")
    admin.post(f"/v2/crm/atividades/{act.id}/concluir", data={**form, "resultado": "agendou"})
    with app.app_context():
        assert db.session.get(V2Lead, lead_id).sdr_stage == "reuniao" and V2Meeting.query.filter_by(lead_id=lead_id).count() == 1


def test_some_o_que_ja_foi_feito(app):
    admin, lead_id, _url, _form = _ready(app)  # qualificação já preenchida
    t1 = _t1(app, lead_id)
    page = _window(admin, t1)
    assert "data-report " not in page and "data-meet-fixed" in page
    _clear(app, lead_id)
    _new(app, admin, lead_id, "video", "Conversa por vídeo")
    page = _window(admin, t1)
    assert "data-report " in page and "data-meet-fixed" not in page


def test_reuniao_que_ja_comecou_so_registra(app):
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/reuniao", data=form)
    act = _new(app, admin, lead_id, "ligacao", "Ligar na hora")
    with app.app_context():
        V2Meeting.query.filter_by(lead_id=lead_id).one().starts_at = now_br() - timedelta(minutes=5)
        db.session.commit()
    admin.post(f"/v2/crm/atividades/{act.id}/concluir", data={"resultado": "sem_interesse"})
    with app.app_context():
        assert db.session.get(V2Activity, act.id).done and db.session.get(V2Lead, lead_id).sdr_stage == "reuniao"

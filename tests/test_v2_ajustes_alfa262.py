"""2.0.0-alfa.262: atendida é a ligação que o SDR classificou como Conectada, não o que a API4COM diz da chamada."""
import pytest

from app.models import db
from app.v2 import painel, resultados
from app.v2.models import V2Call

from .test_v2_ajustes_alfa223 import DIA, _act, _call, _h, _lead, time_sdr  # noqa: F401
from .test_v2_ajustes_alfa135 import CALL_RESULTS


@pytest.mark.parametrize("result", [*CALL_RESULTS, "nao_atendeu", "feita", "wa_nao", "wa_env", None])
@pytest.mark.parametrize("api", (True, False))
def test_vale_a_classificacao_do_sdr(app, time_sdr, result, api):  # noqa: F811
    ana, _bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        _call(_act(lead, "ligacao_whatsapp", result, ana, _h(11)), lead, ana, _h(10))
        V2Call.query.update({"answered": api, "duration": 60 if api else 0})
        db.session.commit()
        connected = result in CALL_RESULTS[1:]
        total = painel.compute({ana}, DIA, DIA).total
        assert (total.tries, total.answered) == (1, int(connected))
        assert resultados.compute("sdr", {ana}, DIA.replace(day=1))[DIA]["conv"] == int(connected)

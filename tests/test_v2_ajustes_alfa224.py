"""2.0.0-alfa.224: a meta de Reuniões agendadas soma as reagendadas, como o Painel."""
from app.models import db
from app.v2 import painel, resultados

from .test_v2_ajustes_alfa223 import DIA, _h, _lead, _meet, time_sdr  # noqa: F401


def test_meta_de_agendadas_soma_as_reagendadas(app, time_sdr):  # noqa: F811
    ana, _bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        _meet(lead, ana, "noshow_lead", _h(10))
        _meet(lead, ana, "agendada", _h(15), again=True)
        _meet(_lead("Dois", ana), ana, "agendada", _h(16))
        db.session.commit()
        row = resultados.compute("sdr", {ana}, DIA.replace(day=1))[DIA]
        assert (row["meet"], row["resch"]) == (3, 1)
        assert row["meet"] == painel.compute({ana}, DIA, DIA).total.booked

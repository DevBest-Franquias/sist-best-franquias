"""2.0.0-alfa.224 e 225: Metas e KPI's conta reuniões agendadas e ligações como o Painel."""
from app.models import db
from app.v2 import painel, resultados
from app.v2.models import V2Dial

from .test_v2_ajustes_alfa223 import DIA, _act, _call, _h, _lead, _meet, time_sdr  # noqa: F401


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


def test_metas_de_ligacoes_iguais_ao_painel(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        um, dois = _lead("Um", ana), _lead("Dois", ana)
        a1 = _act(um, "ligacao", "mantida", ana, _h(11))  # dois cliques, atendida com a reunião mantida
        _call(a1, um, ana, _h(10))
        _call(a1, um, ana, _h(10, 40))
        a2 = _act(dois, "ligacao_whatsapp", "nao_con", ana, _h(14, 5))
        db.session.add(V2Dial(user_id=ana, lead_id=dois, activity_id=a2, at=_h(14)))  # pelo aparelho
        _act(dois, "ligacao", "desligou", ana, _h(16))  # concluída sem clicar em Ligar
        _call(_act(dois, "ligacao"), dois, bia, _h(17))
        db.session.commit()
        row = resultados.compute("sdr", {ana}, DIA.replace(day=1))[DIA]
        assert (row["calls"], row["conv"], row["uTry"], row["uConv"]) == (3, 2, 2, 2)
        total = painel.compute({ana}, DIA, DIA).total
        assert (total.tries, total.answered, total.people) == (row["calls"], row["conv"], row["uTry"])
        assert resultados.compute("sdr", {ana, bia}, DIA.replace(day=1))[DIA]["calls"] == 4

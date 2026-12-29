"""2.0.0-alfa.228: Contatos novos em Mensagens enviadas, no Painel."""
from datetime import timedelta

from app.models import db
from app.v2 import painel as pn
from app.v2.models import V2Message

from .conftest import login
from .test_v2_ajustes_alfa223 import DIA, _call, _act, _h, _lead, time_sdr  # noqa: F401


def test_contato_novo_e_quem_recebeu_a_primeira_mensagem(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    antes, depois = DIA - timedelta(days=1), DIA + timedelta(days=1)
    with app.app_context():
        novo, velho, dela = _lead("Novo", ana), _lead("Velho", ana), _lead("Dela", ana)
        _call(_act(novo), novo, ana, _h(9, day=antes))  # ligação de antes não tira o contato novo das mensagens
        for lead, who, when in ((novo, ana, _h(10)), (novo, ana, _h(11)), (novo, ana, _h(9, day=depois)),
                                (velho, ana, _h(9, day=antes)), (velho, ana, _h(12)), (dela, bia, _h(8)), (dela, ana, _h(13))):
            db.session.add(V2Message(user_id=who, lead_id=lead, at=when, again=False))
        db.session.commit()
        p = pn.compute({ana, bia}, DIA, DIA)
        r = p.by_sdr[ana]
        assert (r.sent, r.text_people, r.text_new, r.text_new_rate) == (4, 3, 1, 33)
        assert (p.by_sdr[bia].text_new, p.total.text_people, p.total.text_new) == (1, 3, 2)
        assert pn.compute({ana}, DIA, DIA).total.text_new == 1
        p = pn.compute({ana}, antes, depois)
        assert p.total.text_new == 2 and p.by_slot[antes].text_new == 1 and p.by_slot[depois].text_new == 0
    page = login(app, "admin").get("/v2/crm/?parte=mensagens&periodo=datas&de=2026-03-09&ate=2026-03-13").get_data(as_text=True)
    assert "Contatos novos<b>3 (100%)</b>" in page and "10/03 (ter)|Contatos diferentes: 3|Contatos novos: 2 (67%)" in page

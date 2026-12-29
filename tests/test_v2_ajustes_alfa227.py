"""2.0.0-alfa.227: Contatos novos e % de atendidas nas Ligações do Painel."""
from datetime import timedelta

from app.models import db
from app.v2 import painel as pn
from app.v2.models import V2Dial

from .conftest import login
from .test_v2_ajustes_alfa223 import DIA, _act, _call, _h, _lead, time_sdr  # noqa: F401


def test_contato_novo_e_a_primeira_tentativa_do_lead(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    antes, depois = DIA - timedelta(days=1), DIA + timedelta(days=1)
    with app.app_context():
        novo, velho, dela, fone = _lead("Novo", ana), _lead("Velho", ana), _lead("Dela", ana), _lead("Fone", ana)
        a1 = _act(novo, "ligacao", "desligou", ana, _h(10, 5))
        _call(a1, novo, ana, _h(9))
        _call(a1, novo, ana, _h(10))  # de novo no mesmo dia: segue um contato novo só
        _call(_act(novo), novo, ana, _h(9, day=depois))
        _call(_act(velho), velho, ana, _h(9, day=antes))
        _call(_act(velho), velho, ana, _h(11))
        db.session.add(V2Dial(user_id=bia, lead_id=dela, activity_id=_act(dela), at=_h(8)))  # a Bia ligou primeiro
        _call(_act(dela), dela, ana, _h(12))
        _act(fone, "ligacao", "nao_con", ana, _h(9, day=antes))  # ligou pelo aparelho quando o clique não ficava gravado
        _call(_act(fone), fone, ana, _h(13))
        db.session.commit()
        p = pn.compute({ana, bia}, DIA, DIA)
        r = p.by_sdr[ana]
        assert (r.tries, r.people, r.new, r.new_rate, r.answered, r.answer_rate) == (5, 4, 1, 25, 1, 20)
        assert (p.by_sdr[bia].people, p.by_sdr[bia].new) == (1, 1)
        assert (p.total.people, p.total.new, p.total.new_rate) == (4, 2, 50)
        assert pn.cell("ligacoes", r) == ("5", "4 contatos", "novos: 1 (25%)", "atend.: 1 (20%)")
        p = pn.compute({ana}, antes, depois)
        assert p.total.new == 2 and p.by_slot[antes].new == 1 and p.by_slot[depois].new == 0
        assert (pn.with_rate(pn.Num(), "answered"), pn.with_rate(pn.Num(answered=2, tries=1), "answered")) == ("0 (0%)", "2")
        assert pn.with_rate(pn.Num(answered=1200, tries=4800), "answered") == "1.200 (25%)"
    page = login(app, "admin").get("/v2/crm/?periodo=datas&de=2026-03-09&ate=2026-03-13").get_data(as_text=True)
    assert "Contatos novos<b>3 (75%)</b>" in page and "Atendidas<b>1 (12%)</b>" in page
    assert "10/03 (ter)|Contatos diferentes: 4|Contatos novos: 2 (50%)" in page and "% de atendidas" in page


def test_discagem_pelo_icone_do_telefone_e_contato_novo(app, time_sdr):  # noqa: F811
    ana, _bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        db.session.commit()
    login(app, "ana").post(f"/v2/crm/leads/{lead}/ligar/contato")
    with app.app_context():
        today = pn.now_br().date()
        assert (pn.compute({ana}, today, today).total.tries, pn.compute({ana}, today, today).total.new) == (1, 1)

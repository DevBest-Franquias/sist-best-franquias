"""2.0.0-alfa.226: Mensagens enviadas no Painel (cliques nos botões que abrem o WhatsApp)."""
from datetime import timedelta

from app.models import db
from app.v2 import painel as pn
from app.v2.migrations import _mensagens_enviadas
from app.v2.models import V2LeadEvent, V2Message, V2Template

from .conftest import login
from .test_v2_ajustes_alfa223 import DIA, _act, _h, _lead, time_sdr  # noqa: F401


def _hoje(ids):
    today = pn.now_br().date()
    return pn.compute(ids, today, today)


def test_cada_clique_que_abre_o_whatsapp_conta(app, time_sdr):  # noqa: F811
    ana, bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana, "retorno")  # na tentativa, a mensagem só é liberada pela cadência
        act = _act(lead, "whatsapp", by=ana)
        call = _act(lead, "ligacao_whatsapp", by=ana)
        db.session.commit()
        message = V2Template.query.first().id
    client, url = login(app, "ana"), f"/v2/crm/leads/{lead}/whatsapp"
    modal = {"X-Modal-Form": "1"}
    assert client.post(url, data={"atividade": act}, headers=modal).get_json()["whatsapp"].startswith("https://wa.me/")
    client.post(url, data={"atividade": act}, headers=modal)  # já enviada: o sistema recusa e não abre o WhatsApp
    client.post(url, data={"atividade": act, "reenviar": "1"}, headers=modal)
    client.post(url, data={"atividade": call}, headers=modal)
    assert "whatsapp" in client.post(f"/v2/crm/leads/{lead}/mensagem", data={"mensagem": message}, headers=modal).get_json()
    client.post(f"/v2/crm/leads/{lead}/ligar/contato")  # ligação não é mensagem
    with app.app_context():
        total = _hoje({ana, bia}).total
        assert (total.sent, total.resent, total.text_people) == (4, 1, 1)
        assert _hoje({bia}).total.sent == 0


def test_mensagens_de_antes_entram_pela_migracao(app, time_sdr):  # noqa: F811
    ana, _bia = time_sdr
    with app.app_context():
        lead = _lead("Um", ana)
        for text, who in (("WhatsApp enviado: Primeiro contato", ana), ("WhatsApp reenviado: Primeiro contato", ana),
                          ("T1: respondeu", ana), ("Prazo de resposta do WhatsApp: 12/03", None)):
            db.session.add(V2LeadEvent(lead_id=lead, at=_h(10), user_id=who, kind="whatsapp", text=text))
        _act(lead, "whatsapp", "contato", ana, _h(11), kind="contato")
        _act(lead, "ligacao", "contato", ana, _h(12), kind="contato")
        db.session.commit()
        V2Message.query.delete()
        _mensagens_enviadas(db.session.connection())
        db.session.commit()
        p = pn.compute({ana}, DIA, DIA + timedelta(days=1))
        assert (p.total.sent, p.total.resent, p.total.text_people) == (3, 1, 1)
        assert pn.cell("mensagens", p.by_slot[DIA]) == ("3", "1 contato", "novos: 1 (100%)")
    page = login(app, "admin").get("/v2/crm/?parte=mensagens&periodo=datas&de=2026-03-09&ate=2026-03-13").get_data(as_text=True)
    assert "Mensagens enviadas" in page and "10/03 (ter)|Enviadas: 3" in page and "Hora a hora" not in page

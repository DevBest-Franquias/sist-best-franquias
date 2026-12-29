"""2.0.0-alfa.222: nome do potencial franqueado no assunto do e-mail da COF."""
from app.models import db
from app.v2 import cof_mensagens as m
from app.v2.cof_models import V2CofMensagem
from app.v2.migrations import _assunto_com_nome


def test_assunto_salvo_igual_ao_padrao_ganha_o_nome(app):
    with app.app_context():
        for i, assunto in enumerate(("Sua Circular de Oferta de Franquia (COF) | Best Franquias", "Meu assunto")):
            db.session.query(V2CofMensagem).delete()
            db.session.add(V2CofMensagem(chave="email_cof", assunto=assunto, texto="{link}", criado_por="p"))
            db.session.commit()
            _assunto_com_nome(db.session.connection())
            db.session.commit()
            assert m.email_cof("Ana  Souza", "https://l/cof/x", None, None)["assunto"] == (
                "Sua Circular de Oferta de Franquia (COF) | Ana Souza | Best Franquias", "Meu assunto")[i]


def test_previa_do_assunto(app):
    with app.app_context():
        assert m.previa("email_cof", "{link}", "Olá, {primeiro_nome}", [])["assunto"] == "Olá, Maria"
        assert m.previa("email_cof", "{link}", " ", [])["assunto"] == ""

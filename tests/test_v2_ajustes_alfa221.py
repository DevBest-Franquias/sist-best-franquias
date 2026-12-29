"""2.0.0-alfa.221: COF por e-mail (assunto e corpo para copiar) e link do formulário em toda mensagem da COF."""
import html
import re
from urllib.parse import unquote

from app.models import db
from app.v2 import cof_mensagens as m
from app.v2.cof_models import V2CofEnvio, V2CofMensagem
from app.v2.models import V2Lead
from tests.conftest import login
from tests.test_v2_ajustes_alfa183 import _scene, _secao
from tests.test_v2_cof_envio import r2  # noqa: F401
from tests.test_v2_onboarding import _cargo

HEAD = {"X-Modal-Form": "1"}


def _links(app, envio_id):
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        return f"/cof/{envio.token}", f"/qualificacao/{envio.token_qualificacao}"


def _copias(page):
    body = page.split('class="v2-mail"')[1]
    return [html.unescape(x) for x in re.findall(r'data-copy="([^"]*)"', body)], html.unescape(
        re.search(r'data-copy-html="([^"]*)"', body).group(1)), body


def test_janela_enviar_por_email(app, r2):  # noqa: F811
    closer, lead_id, envio_id = _scene(app)
    sec, url = _secao(closer, lead_id), f"/v2/cof/envios/{envio_id}/email/copiar"
    assert "Enviar por e-mail</a>" in sec and f'href="{url}?lead={lead_id}" data-modal' in sec
    cof, form = _links(app, envio_id)
    (assunto, texto), rico, body = _copias(closer.get(url).get_data(as_text=True))
    assert assunto == "Sua Circular de Oferta de Franquia (COF) | Paula Lima Souza | Best Franquias"
    assert f"<p>{html.escape(assunto)}</p>" in body and body.count("Copiar</button>") == 2
    assert cof in texto and form in texto and "Olá, Paula!" in texto
    assert f'{cof}"' in rico and f'{form}"' in rico and rico in body  # o que aparece é o que se copia
    with app.app_context():
        assert db.session.get(V2CofEnvio, envio_id).mandado_em is None  # não marca a data de envio
    wa = closer.post(f"/v2/cof/envios/{envio_id}/whatsapp", data={"lead": lead_id}, headers=HEAD).get_json()["whatsapp"]
    sec = _secao(closer, lead_id)
    assert "Copiar texto</button>" in sec and "Enviar por e-mail</a>" in sec  # segue ali depois do envio
    copiado = html.unescape(re.search(r'data-copy="([^"]*)"', sec).group(1))
    assert copiado == unquote(wa.split("?text=")[1]) and cof in copiado and form in copiado  # o mesmo texto do WhatsApp


def test_texto_salvo_sem_o_formulario_ganha_o_link(app, r2):  # noqa: F811
    closer, lead_id, envio_id = _scene(app)
    with app.app_context():
        db.session.add(V2CofMensagem(chave="whatsapp_cof", texto="Oi {primeiro_nome}\n\nSua COF: {link}\n\nAbraço", criado_por="p"))
        db.session.add(V2CofMensagem(chave="email_cof", assunto="COF", texto="Oi\n\n{link}\n\nAtenciosamente,", criado_por="p"))
        db.session.commit()
    cof, form = _links(app, envio_id)
    (_assunto, texto), _rico, _body = _copias(closer.get(f"/v2/cof/envios/{envio_id}/email/copiar").get_data(as_text=True))
    assert texto.index(cof) < texto.index(form) < texto.index("Atenciosamente,")
    wa = unquote(closer.post(f"/v2/cof/envios/{envio_id}/whatsapp", data={"lead": lead_id}, headers=HEAD).get_json()["whatsapp"])
    assert wa.index(cof) < wa.index(form) < wa.index("Abraço") and wa.count("/qualificacao/") == 1


def test_formulario_ja_preenchido_nao_e_pedido_de_novo(app, r2):  # noqa: F811
    from app.models import utcnow

    closer, lead_id, envio_id = _scene(app)
    with app.app_context():
        db.session.get(V2CofEnvio, envio_id).qualificacao_preenchida_em = utcnow()
        db.session.commit()
    (_assunto, texto), rico, _body = _copias(closer.get(f"/v2/cof/envios/{envio_id}/email/copiar").get_data(as_text=True))
    assert "/qualificacao/" not in texto + rico and "/cof/" in texto


def test_so_quem_ve_o_lead_abre_a_janela(app, r2):  # noqa: F811
    _closer, _lead_id, envio_id = _scene(app)
    _cargo(app, "outro", "closer")
    assert login(app, "outro").get(f"/v2/cof/envios/{envio_id}/email/copiar").status_code == 404


def test_cof_que_aparece_so_pelo_email_tambem_leva_o_formulario(app, r2):  # noqa: F811
    closer, lead_id, envio_id = _scene(app)
    with app.app_context():
        db.session.get(V2CofEnvio, envio_id).lead_id = None  # como as que vieram do envio-cof
        db.session.commit()
    _cof, form = _links(app, envio_id)
    page = closer.get(f"/v2/cof/envios/{envio_id}/email/copiar?lead={lead_id}").get_data(as_text=True)
    assert form in _copias(page)[0][1]
    wa = closer.post(f"/v2/cof/envios/{envio_id}/whatsapp", data={"lead": lead_id}, headers=HEAD).get_json()["whatsapp"]
    assert form in unquote(wa) and form in _secao(closer, lead_id)
    with app.app_context():  # fora do pipeline do closer, o formulário não é pedido
        lead = db.session.get(V2Lead, lead_id)
        lead.sales_stage = "perda"
        db.session.commit()
    page = closer.get(f"/v2/cof/envios/{envio_id}/email/copiar?lead={lead_id}").get_data(as_text=True)
    assert form not in page


def test_com_formulario():
    assert m.com_formulario("{link}\n\n{link_formulario}") == "{link}\n\n{link_formulario}"
    assert m.com_formulario("Oi") == "Oi"
    assert all("{link_formulario}" in m.com_formulario(m.ORIGINAIS[k]["texto"]) for k in ("whatsapp_cof", "email_cof"))

"""2.0.0-alfa.218: Enviar mensagem (ícone ao lado do telefone) com a lista de um lado e o texto inteiro, editável, do outro."""
import html
import json
import re
from datetime import datetime
from urllib.parse import unquote

from app.models import db
from app.v2.models import V2Lead, V2Template
from tests.test_v2_ajustes_alfa208 import _cena, _contatos
from tests.test_v2_cof_envio import r2  # noqa: F401

HEAD = {"X-Modal-Form": "1"}


def _janela(app):
    closer, lead_id, _envio, _act = _cena(app)
    with app.app_context():
        for title, text, more in (("Oi", "Oi, {{primeiro_nome}}!", ["Oi, {{primeiro_nome}}!", "Olá, {{primeiro_nome}}!"]),
                                  ("Sala", "Entre em {{link_reuniao}}", [])):
            db.session.add(V2Template(key=title, title=title, text=text, variations_json=json.dumps(more), updated_at=datetime.now()))
        db.session.commit()
        ids = {t.title: t.id for t in V2Template.query}
        first = db.session.get(V2Lead, lead_id).name.split()[0]
    return closer, lead_id, ids, first, f"/v2/crm/leads/{lead_id}/mensagem"


def test_janela_traz_variacoes_e_variaveis_com_os_dados_do_lead(app, r2):  # noqa: F811
    closer, _lead, ids, first, url = _janela(app)
    page = closer.get(url).get_data(as_text=True)
    [radio] = re.findall(rf'<input type="radio" name="mensagem" value="{ids["Oi"]}:\d"[^>]*>', page)
    options = json.loads(html.unescape(re.search(r'data-wa-options="([^"]*)"', radio).group(1)))
    assert sorted(options) == [f"Oi, {first}!", f"Olá, {first}!"] and 'data-wa-vars="primeiro_nome"' in radio
    assert re.search(rf'data-wa-var="primeiro_nome" data-value="{first}"[^>]*>Primeiro nome<', page)
    assert re.search(r'data-wa-var="link_reuniao" data-value=""[^>]* disabled>Link da reunião online<', page)
    assert re.search(rf'value="{ids["Sala"]}:0" disabled', page) and "Falta o link da reunião online" in page


def test_vai_o_texto_editado(app, r2):  # noqa: F811
    closer, lead_id, ids, first, url = _janela(app)
    sent = closer.post(url, headers=HEAD, data={"mensagem": f"{ids['Oi']}:0", "texto": "Oi!\r\nTudo certo, {{primeiro_nome}}?"}).get_json()
    assert unquote(sent["whatsapp"]).endswith(f"?text=Oi!\nTudo certo, {first}?")
    # escrito do zero, sem escolher mensagem
    assert "whatsapp" in closer.post(url, headers=HEAD, data={"texto": "Bom dia"}).get_json()
    with app.app_context():
        assert sorted(a.title for a in _contatos(lead_id)) == ["WhatsApp para o potencial franqueado", "WhatsApp: Oi"]


def test_erro_mantem_a_janela_e_nao_registra(app, r2):  # noqa: F811
    closer, lead_id, ids, _first, url = _janela(app)
    for text, why in ((" ", "Escolha uma mensagem ou escreva o texto."), ("Entre em {{ link_reuniao }}", "o link da reunião online"),
                      ("a" * 4001, "4.000")):
        answer = closer.post(url, headers=HEAD, data={"mensagem": f"{ids['Oi']}:0", "texto": text}).get_json()
        assert why in answer["errors"][0] and "whatsapp" not in answer
    with app.app_context():
        assert _contatos(lead_id) == []

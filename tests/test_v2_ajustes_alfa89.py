"""2.0.0-alfa.89: formulário de janela recusado volta com o aviso para a janela; aceito, com o endereço da próxima tela."""

import io
from pathlib import Path

from app.v2.models import V2Lead

from .conftest import login

MODAL = {"X-Modal-Form": "1"}
NEW = {"nome": "Ana Prado", "telefone": "123", "categoria": "outbound", "origem": "Cadastro manual"}


def _count(app):
    with app.app_context():
        return V2Lead.query.count()


def _new_url(client):
    page = client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    form = page.split('id="novo-lead"')[1].split("</dialog>")[0]
    return form.split('action="')[1].split('"')[0]


def test_recusado_avisa_na_janela_e_nao_na_tela(app):
    client = login(app, "admin")
    url = _new_url(client)
    answer = client.post(url, data=NEW, headers=MODAL)
    assert answer.status_code == 200 and "Telefone inválido" in answer.get_json()["errors"][0]
    assert "Location" not in answer.headers and _count(app) == 0
    assert "Telefone inválido" not in client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    # sem o cabeçalho (sem JavaScript), segue como antes: volta para a tela com o aviso
    assert client.post(url, data=NEW).status_code == 302
    assert "Telefone inválido" in client.get("/v2/crm/funil-prospeccao").get_data(as_text=True)


def test_aceito_manda_a_proxima_tela_com_o_aviso(app):
    client = login(app, "admin")
    answer = client.post(_new_url(client), data=dict(NEW, telefone="(21) 98765-4321"), headers=MODAL).get_json()
    assert answer["location"] and _count(app) == 1
    assert "flash-success" in client.get(answer["location"]).get_data(as_text=True)


def test_tela_pronta_com_erro_tambem_vira_aviso(app):
    """Importar base responde com a própria tela, sem redirecionar."""
    client = login(app, "admin")
    data = {"base_id": "nova", "name": "Base X", "file": (io.BytesIO(b"nada"), "x.pdf")}
    answer = client.post("/v2/comercial/bases/bases/nova", data=data, headers=MODAL)
    assert answer.status_code == 200 and answer.get_json()["errors"]


def test_clicar_fora_nao_fecha():
    static = Path(__file__).parent.parent / "public" / "static"
    for name in ("v2.js", "app.js", "files.js"):
        text = (static / name).read_text(encoding="utf-8")
        assert 'tagName === "DIALOG"' not in text and "event.target === dialog" not in text

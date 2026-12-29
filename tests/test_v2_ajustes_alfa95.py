"""2.0.0-alfa.95: link da reunião gravada (online) e resumo em PDF lido do Granola (presencial)."""

import io
import json

import pytest
from pypdf import PdfReader

from app.models import db
from app.v2 import cof_publico
from app.v2 import resumo_reuniao as resumo
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_cof_envio import DADOS, r2  # noqa: F401 (fixture)
from .test_v2_cof_envio import _seed as seed_cof

LINK = "https://notes.granola.ai/d/abc"
DOC = {"type": "doc", "content": [
    {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Perfil do candidato"}]},
    {"type": "bulletList", "content": [{"type": "listItem", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "Trabalha com seguros há seis anos & quer crescer"}]},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "Tem carteira própria de clientes na região"}]}]}]}]}]},
    {"type": "paragraph", "content": [{"type": "text", "text": "Próximo passo: enviar a COF ainda nesta semana."}]}]}
FLIGHT = "7:" + json.dumps({"panel": {"content": DOC}}, ensure_ascii=False)
PAGE = ('<html><head><title>Conversa com Carla | Granola</title></head><body><nav><p>Entrar no Granola</p></nav>'
        f'<script>self.__next_f.push([1,{json.dumps(FLIGHT)}])</script></body></html>')
HTML = """<html><head><meta property="og:title" content="Conversa com Carla"></head><body><header><p>Baixe o app</p></header>
<main><h1>Conversa com Carla</h1><h3>Perfil</h3><ul><li><p>Trabalha com seguros há seis anos</p><ul><li>Tem carteira própria de
clientes</li></ul></li></ul><p>Próximo passo: enviar a COF ainda nesta semana.</p><button>Copiar</button></main></body></html>"""


def _presencial(app, meeting_id):
    with app.app_context():
        meeting = db.session.get(V2Meeting, meeting_id)
        meeting.mode, meeting.link, meeting.place = "presencial", None, "Escritório Best · 30º andar · sala 4"
        db.session.commit()


def _meeting(app, meeting_id):
    with app.app_context():
        m = db.session.get(V2Meeting, meeting_id)
        return m.status, m.record_link, m.granola_link, m.summary


def test_online_exige_a_gravacao(app):
    admin, lead, meeting_id = _setup(app)
    url = f"/v2/crm/reunioes/{meeting_id}/resultado"
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    assert "Link da reunião gravada" in page and "Link do granola" not in page
    assert 'id="ligacoes"' not in page
    for link in ("", "gravacao", "http://sem-seguranca.example.com"):
        admin.post(url, data={"resultado": "compareceu", "gravacao": link})
        assert _meeting(app, meeting_id)[:2] == ("agendada", None)
    admin.post(url, data={"resultado": "compareceu", "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    assert _meeting(app, meeting_id)[:2] == ("compareceu", "https://gravacao.example.com/r")
    assert 'href="https://gravacao.example.com/r"' in admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)


def test_no_show_nao_pede_link(app):
    admin, _lead, meeting_id = _setup(app)
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "noshow_lead"})
    assert _meeting(app, meeting_id)[0] == "noshow_lead"


@pytest.mark.parametrize("page", [PAGE, HTML])
def test_le_as_anotacoes(page):
    data = resumo.parse(page)
    assert data["title"] == "Conversa com Carla"
    kinds = [(b["t"], b["l"]) for b in data["blocks"]]
    assert kinds == [("h", 0), ("li", 0), ("li", 1), ("p", 0)]
    text = " ".join(b["x"] for b in data["blocks"])
    assert "seis anos" in text and "Entrar" not in text and "Baixe" not in text and "Copiar" not in text


def test_presencial_cria_o_resumo(app, monkeypatch):
    admin, lead, meeting_id = _setup(app)
    _presencial(app, meeting_id)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    assert "Link do granola" in page and "Link da reunião gravada" not in page
    monkeypatch.setattr(resumo, "fetch", lambda url: PAGE)
    admin.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu", "granola": LINK})
    assert _meeting(app, meeting_id)[2] == LINK
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=vendas").get_data(as_text=True)
    assert f"/v2/crm/reunioes/{meeting_id}/resumo.pdf" in page and "criado com as anotações do Granola" in page
    answer = admin.get(f"/v2/crm/reunioes/{meeting_id}/resumo.pdf")
    assert answer.mimetype == "application/pdf"
    text = " ".join(PdfReader(io.BytesIO(answer.data)).pages[0].extract_text().split())
    with app.app_context():
        name = db.session.get(V2Lead, lead.id).name
    for part in ("Resumo da reunião", name, "Carla", "sala 4", "seis anos & quer crescer", "enviar a COF"):
        assert part in text
    assert app.test_client().get(f"/v2/crm/reunioes/{meeting_id}/resumo.pdf").status_code == 302


def test_granola_fora_do_ar_nao_perde_o_resultado(app, monkeypatch):
    admin, _lead, meeting_id = _setup(app)
    _presencial(app, meeting_id)

    def offline(url):
        raise resumo.SummaryError("O Granola não respondeu agora.")

    monkeypatch.setattr(resumo, "fetch", offline)
    url = f"/v2/crm/reunioes/{meeting_id}"
    admin.post(f"{url}/resultado", data={"resultado": "compareceu", "granola": "https://outro.example.com/x"})
    assert _meeting(app, meeting_id)[0] == "agendada"
    answer = admin.post(f"{url}/resultado", data={"resultado": "compareceu", "granola": LINK}, follow_redirects=True)
    assert "O resumo da reunião não foi criado." in answer.get_data(as_text=True)
    assert _meeting(app, meeting_id) == ("compareceu", None, LINK, None)
    assert admin.get(f"{url}/resumo.pdf").status_code == 404
    monkeypatch.setattr(resumo, "fetch", lambda url: HTML)
    admin.post(f"{url}/granola", data={"granola": LINK})
    assert _meeting(app, meeting_id)[3]


def test_so_acessa_o_granola():
    for bad in ("http://notes.granola.ai/d/1", "https://notes.granola.ai.example.com/d/1", "https://granola.ai@example.com/d",
                "https://127.0.0.1/d", "https://notes.granola.ai:8443/d/1", "https://notes.granola.ai/", ""):
        assert not resumo.is_granola(bad)
        with pytest.raises(resumo.SummaryError):
            resumo.fetch(bad)
    assert resumo.is_granola(LINK)
    with pytest.raises(resumo.SummaryError):
        resumo._OnlyGranola().redirect_request(None, None, 302, "", {}, "https://example.com/login")
    with pytest.raises(resumo.SummaryError):
        resumo.parse("<html><body><main><h1>Entrar</h1><p>Faça login</p></main></body></html>")


def test_gerar_cof_na_janela(app, r2):  # noqa: F811
    lead_id = seed_cof(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    page = closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    link = f"/v2/cof/nova?lead={lead_id}&amp;modal=1"
    assert f'href="{link}" data-modal' in page and "Gerar COF" in page and "Nova COF" not in page
    form = closer.get(link.replace("&amp;", "&")).get_data(as_text=True)
    assert "data-modal-body" in form and 'value="Paula Lima Souza"' in form
    head = {"X-Modal-Form": "1"}
    wrong = closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id, cpf="123"), headers=head)
    assert wrong.status_code == 200 and wrong.get_json() == {"errors": ["CPF inválido. Confira os números."]}
    answer = closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id), headers=head).get_json()
    done = closer.get(answer["modal"]).get_data(as_text=True)
    with app.app_context():
        envio = V2CofEnvio.query.one()
        assert envio.lead_id == lead_id and "data-copy" not in done  # 2.0.0-alfa.201: só pelo WhatsApp
    assert "data-reload-on-close" in done and f'action="/v2/cof/envios/{answer["modal"].split("/")[-2]}/whatsapp"' in done


def test_nota_fechada_nao_vira_resumo():
    gate = json.dumps('4b:["$","$L72",null,{"needsAccess":true,"documentId":"x"}]')
    for page in (f"<script>self.__next_f.push([1,{gate}])</script>" + HTML,
                 "<main><h1>Unfortunately, the page you are looking for does not exist.</h1><p>" + "x" * 90 + "</p></main>"):
        with pytest.raises(resumo.SummaryError, match="não está aberta"):
            resumo.parse(page)

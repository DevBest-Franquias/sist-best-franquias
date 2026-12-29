"""2.0.0-alfa.170: na ficha do closer, COF (3), Formulário de qualificação (4) e Contrato e aditivos (5)."""

from urllib.parse import unquote

from app.goals import now_br
from app.models import User, db
from app.v2 import cof_publico
from app.v2.cof_models import V2CofContrato, V2CofEnvio
from app.v2.models import V2Lead

from .conftest import login
from .test_v2_atividades import add_user
from .test_v2_cof_contratos import ENVIO_ID, MODELO_ID, _seed, r2  # noqa: F401


def _ficha(app, respostas):
    _seed(app, respostas=respostas)
    with app.app_context():
        cof_publico.ligar(True)
        now = now_br()
        lead = V2Lead(name="Paula Lima Souza", phone="21987654321", email="paula@exemplo.com.br", category="inbound",
                      closer_id=User.query.filter_by(username="closer").one().id, sdr_stage="reuniao", sdr_stage_at=now,
                      sales_stage="cof", sales_stage_at=now, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.flush()
        envio = db.session.get(V2CofEnvio, ENVIO_ID)
        envio.lead_id, envio.token_qualificacao, envio.mandado_em = lead.id, "q" * 43, now
        db.session.commit()
        return f"/v2/crm/leads/{lead.id}", lead.id


def _secoes(client, url):
    page = client.get(url).get_data(as_text=True)
    assert page.index('id="cof"') < page.index('id="formulario"') < page.index('id="contratos"')
    form = page.split('id="formulario"')[1].split("</details>")[0]
    return page.split('id="cof"')[1].split('id="formulario"')[0], form, page.split('id="contratos"')[1].split("</details>")[0]


def test_formulario_pendente(app, r2):  # noqa: F811
    url, lead_id = _ficha(app, respostas=False)
    client = login(app, "closer")
    cof, form, contrato = _secoes(client, url)
    assert '<span class="num">3</span><span>COF</span>' in cof and 'amber">Aguardando 10 dias</span>' in cof
    assert ">Ver</a>" in cof and "Abrir COF" not in cof and "Enviada em" in cof and ">Pendente</span>" in cof  # 2.0.0-alfa.179
    assert '<span class="num">4</span><span>Formulário de qualificação</span>' in form and ">Pendente</span>" in form
    assert "/qualificacao/" + "q" * 43 in form and "Enviar</button>" in form and "Ver respostas" not in form
    assert '<span class="num">5</span><span>Contrato e aditivos</span>' in contrato
    assert "contratos/novo" not in contrato and "aditivos/novo" not in contrato and "disabled" in contrato

    send = f"/v2/cof/envios/{ENVIO_ID}/formulario/whatsapp"
    answer = client.post(send, data={"lead": lead_id}, headers={"X-Modal-Form": "1"}).get_json()
    assert answer["whatsapp"].startswith("https://wa.me/5521987654321") and "q" * 43 in unquote(answer["whatsapp"])
    assert answer["location"] == url + "#formulario"
    form = _secoes(client, url)[1]
    assert 'amber">Enviado</span>' in form and "Enviar</button>" in form
    with app.app_context():
        envio = db.session.get(V2CofEnvio, ENVIO_ID)
        assert envio.status_qualificacao == "enviada" and envio.qualificacao_enviada_em
        envio.qualificacao_aberta_em = now_br()
        other = V2Lead(name="Outro", phone="11911112222", category="inbound", sdr_stage="novo", sdr_stage_at=now_br(),
                       closer_id=User.query.filter_by(username="closer").one().id, sales_stage="reuniao",
                       sales_stage_at=now_br(), created_at=now_br(), updated_at=now_br())
        db.session.add(other)
        db.session.commit()
        other_id = other.id
    assert 'amber">Aberto</span>' in _secoes(client, url)[1]
    assert client.post(send, data={"lead": other_id}).status_code == 404  # a COF é de outro lead
    cof, form, _ = _secoes(client, f"/v2/crm/leads/{other_id}")
    assert 'red">Envio pendente</span>' in cof  # sem COF gerada (2.0.0-alfa.174)
    assert ">Pendente</span>" in form and "Gere a COF na seção 3" in form

    add_user(app, "bia", pd_role="closer")
    assert login(app, "bia").post(send, data={"lead": lead_id}).status_code in (403, 404)


def test_contrato_na_ficha(app, r2):  # noqa: F811
    url, lead_id = _ficha(app, respostas=True)
    client = login(app, "closer")
    _, form, contrato = _secoes(client, url)
    assert "Preenchido" in form and "Ver respostas" in form and "Enviar</button>" not in form
    new = f"/v2/cof/contratos/novo?envio={ENVIO_ID}&amp;lead={lead_id}"
    assert new in contrato and "disabled" not in contrato
    page = client.get(new.replace("&amp;", "&")).get_data(as_text=True)
    assert f'href="{url}#contratos"' in page and "Trocar candidato" not in page
    assert page.count("data-opcional>") == 1  # só o complemento é opcional (2.0.0-alfa.172)
    assert "data-opcional" in page.split('data-campo="complemento"')[1].split(">")[0]
    resp = client.post("/v2/cof/contratos/novo", data={"envio": ENVIO_ID, "lead": lead_id, "tipo": "home_office",
                                                       "modelo_id": MODELO_ID, "v__taxa_franquia": "R$ 50.000,00"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith(url + "#contratos")
    with app.app_context():
        doc_id = V2CofContrato.query.one().id
    contrato = _secoes(client, url)[2]
    assert ">Em andamento</span>" in contrato and doc_id in contrato

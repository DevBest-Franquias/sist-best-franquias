"""Envio de COF no BestPipe, fase 4: criar a COF (tela COF e ficha do lead), mandar o link, mudar negociação e status
e excluir. Antes da virada, "Nova COF" só gera a prévia do PDF e nada é gravado."""

import hashlib
import io
import re
from urllib.parse import unquote

import pytest
from pypdf import PdfReader

from app.models import User, db
from app.goals import now_br
from app.v2 import cof_arquivos, cof_envio, cof_mensagens, cof_publico
from app.v2.cof_models import V2CofEnvio, V2CofEvento, V2CofModelo, V2CofPessoa
from app.v2.models import V2Lead

from .conftest import login
from .test_v2 import add_user, make_master
from .test_v2_cof_pdf import modelo as modelo_pdf

DADOS = {"nome_completo": "  Paula   Lima Souza ", "cpf": "529.982.247-25", "email": "Paula@Exemplo.com.br",
         "telefone": "(21) 98765-4321", "modelo": "home_office"}


@pytest.fixture
def r2(monkeypatch):
    """R2 de mentira: o modelo de teste em modelos/ho.pdf e o que for salvo fica num dicionário."""
    arquivos = {"modelos/ho.pdf": modelo_pdf()}
    monkeypatch.setattr(cof_arquivos, "configured", lambda *_: True)
    monkeypatch.setattr(cof_arquivos, "read", lambda key: arquivos[key])
    monkeypatch.setattr(cof_arquivos, "save", lambda key, body, content_type="application/pdf":
                        arquivos.__setitem__(key, body))
    return arquivos


def _seed(app):
    add_user(app, "closer", pd_role="closer")
    with app.app_context():
        db.session.add(V2CofModelo(id="00000000-0000-0000-0000-0000000000a1", tipo="home_office", versao=2,
                                   r2_key="modelos/ho.pdf", atual=True))
        now = now_br()
        closer = User.query.filter_by(username="closer").one()
        lead = V2Lead(name="Paula Lima Souza", phone="21987654321", email="paula@exemplo.com.br", category="inbound",
                      closer_id=closer.id, sdr_stage="reuniao", sdr_stage_at=now, sales_stage="cof",
                      sales_stage_at=now, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.commit()
        return lead.id


def test_validar():
    dados, erros = cof_envio.validar(DADOS)
    assert erros == {}
    assert dados == {"nome_completo": "Paula Lima Souza", "cpf": "52998224725", "email": "paula@exemplo.com.br",
                     "telefone": "21987654321", "modelo": "home_office"}
    _, erros = cof_envio.validar({"nome_completo": "Paula", "cpf": "111.111.111-11", "email": "x@y",
                                  "telefone": "(20) 98765-4321", "modelo": "outro"})
    assert set(erros) == {"nome_completo", "cpf", "email", "telefone", "modelo"}
    assert cof_envio.validar(dict(DADOS, nome_completo="Paula L1ma"))[1]["nome_completo"] == "Use apenas letras no nome."
    assert cof_envio.telefone_valido("2132345678")  # fixo com 10 dígitos
    assert not cof_envio.telefone_valido("21887654321")  # celular sem o 9
    assert not cof_envio.telefone_valido("21999999999")  # número repetido
    assert cof_envio.validar(dict(DADOS, cpf=""))[1]["cpf"] == "Informe o CPF."


def test_mensagens():
    texto = cof_mensagens.ORIGINAIS["whatsapp_cof"]["texto"]
    msg = cof_mensagens.aplicar(texto, "Paula Lima", "https://x/cof/T", "Home Office", "https://x/qualificacao/F")
    assert msg.startswith("Olá, Paula! Tudo bem?") and "https://x/cof/T" in msg and "https://x/qualificacao/F" in msg
    sem_form = cof_mensagens.aplicar(texto, "Paula Lima", "https://x/cof/T")
    assert "Formulário de Qualificação" not in sem_form and "{link_formulario}" not in sem_form
    email = cof_mensagens.ORIGINAIS["email_cof"]["texto"]
    assert ", modelo" not in cof_mensagens.aplicar(email, "Paula", "L", canal="whatsapp").split("\n")[2]
    assert "https://www.instagram.com/samyr_castro/" in cof_mensagens.aplicar(email, "Paula", "L")  # link puro
    assert "[@samyr_castro](https://www.instagram.com/samyr_castro/)" in cof_mensagens.aplicar(email, "Paula", "L",
                                                                                                canal="email")
    assert cof_mensagens.aplicar("{x} {link}", "P", "L") == "{x} L"  # variável desconhecida fica
    assert cof_mensagens.link_whatsapp("(21) 98765-4321", "a b") == "https://wa.me/5521987654321?text=a%20b"
    assert cof_mensagens.link_whatsapp("", "oi") == "https://wa.me/?text=oi"


def test_previa_antes_da_virada(app, r2):
    """Desligado: o botão gera o PDF com os dados do candidato e um ID de exemplo; nada é gravado."""
    lead_id = _seed(app)
    closer = login(app, "closer")
    page = closer.get(f"/v2/cof/nova?lead={lead_id}").get_data(as_text=True)
    assert "Só prévia por enquanto" in page and 'value="Paula Lima Souza"' in page and "(21) 98765-4321" in page
    assert "Gerar prévia do PDF" in page
    lead = closer.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert f"/v2/cof/nova?lead={lead_id}" in lead and "Prévia de COF" in lead

    resp = closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id))
    assert resp.status_code == 200 and resp.mimetype == "application/pdf"
    texto = PdfReader(io.BytesIO(resp.data)).pages[0].extract_text()
    assert "Paula Lima Souza" in texto and "529.982.247-25" in texto and "paula@exemplo.com.br" in texto
    assert re.search(r"ID da COF: [2-9A-Z]{12}", texto)
    with app.app_context():
        assert V2CofEnvio.query.count() == 0 and V2CofEvento.query.count() == 0 and V2CofPessoa.query.count() == 0
    assert list(r2) == ["modelos/ho.pdf"]

    erro = closer.post("/v2/cof/nova", data=dict(DADOS, cpf="123", lead=lead_id))
    assert erro.status_code == 400 and "CPF inválido" in erro.get_data(as_text=True)
    sem_modelo = closer.post("/v2/cof/nova", data=dict(DADOS, modelo="sala_comercial", lead=lead_id)).get_data(as_text=True)
    assert "Não há modelo de COF cadastrado para esse tipo" in sem_modelo

    assert closer.post("/v2/cof/envios/x/situacao").status_code == 404


def test_criar_mandar_e_acompanhar(app, r2):
    lead_id = _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    lista = closer.get("/v2/cof/").get_data(as_text=True)
    # 2.0.0-alfa.53: Modelos é um botão, com Gerar COF ao lado, que começa escolhendo um lead do pipeline
    acoes = lista.split('class="v2-cof-head-actions"')[1].split("</span>")[0]
    assert 'class="btn btn-sm" href="/v2/cof/modelos"' in acoes and 'href="/v2/cof/nova"' in acoes and "Gerar COF" in acoes
    escolha = closer.get("/v2/cof/nova").get_data(as_text=True)
    assert "1. Escolha o lead" in escolha and f'href="/v2/cof/nova?lead={lead_id}"' in escolha
    assert closer.post("/v2/cof/nova", data=DADOS).status_code == 400  # sem lead, nada é gerado
    resp = closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id))
    assert resp.status_code == 302 and resp.headers["Location"] == f"/v2/crm/leads/{lead_id}?funil=vendas#cof"

    with app.app_context():
        envio = V2CofEnvio.query.one()
        pessoa = db.session.get(V2CofPessoa, envio.enviado_por)
        assert pessoa.user_id == User.query.filter_by(username="closer").one().id and pessoa.papel == "admin"
        assert (envio.nome_completo, envio.cpf, envio.email, envio.telefone) == (
            "Paula Lima Souza", "52998224725", "paula@exemplo.com.br", "21987654321")
        assert envio.lead_id == lead_id and envio.origem == "painel" and envio.status == "enviado"
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", envio.token) and re.fullmatch(r"[0-9a-f]{64}",
                                                                                 envio.token_qualificacao)
        assert envio.pdf_r2_key == f"envios/{envio.id}.pdf"
        pdf = r2[envio.pdf_r2_key]
        assert hashlib.sha256(pdf).hexdigest() == envio.pdf_sha256
        assert f"ID da COF: {envio.id_cof}" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
        ev = V2CofEvento.query.filter_by(envio_id=envio.id).one()
        assert ev.tipo == "enviado" and ev.admin_id == pessoa.id and "envio manual" in ev.detalhe
        envio_id, token, token_form = envio.id, envio.token, envio.token_qualificacao

    page = closer.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Copiar link da COF" not in page and f"/cof/{token}" not in page  # 2.0.0-alfa.201: só pelo WhatsApp
    assert f'action="/v2/cof/envios/{envio_id}/whatsapp"' in page
    wa = unquote(closer.post(f"/v2/cof/envios/{envio_id}/whatsapp").headers["Location"])
    assert wa.startswith("https://wa.me/5521987654321?text=") and f"/cof/{token}" in wa and f"/qualificacao/{token_form}" in wa and "Olá, Paula!" in wa
    assert f"/v2/cof/envios/{envio_id}" in closer.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert app.test_client().get(f"/cof/{token}").status_code == 200  # o link já funciona para o candidato

    # negociação e status da qualificação, com histórico
    closer.post(f"/v2/cof/envios/{envio_id}/situacao", data={"campo": "negociacao", "valor": "convertida"})
    closer.post(f"/v2/cof/envios/{envio_id}/situacao", data={"campo": "status_qualificacao", "valor": "enviada"})
    with app.app_context():
        e = db.session.get(V2CofEnvio, envio_id)
        assert e.negociacao == "convertida" and e.status_qualificacao == "enviada" and e.qualificacao_enviada_em
        detalhes = {v.tipo: v.detalhe for v in V2CofEvento.query.filter_by(envio_id=envio_id)}
        assert detalhes["negociacao_alterada"] == 'De "Em andamento" para "Convertida".'
        assert detalhes["status_qualificacao_alterado"] == 'De "Não enviada" para "Enviada".'
    closer.post(f"/v2/cof/envios/{envio_id}/situacao", data={"campo": "status_qualificacao", "valor": "nao_enviada"})
    bad = closer.post(f"/v2/cof/envios/{envio_id}/situacao", data={"campo": "negociacao", "valor": "x"},
                      follow_redirects=True)
    assert "Opção inválida" in bad.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(V2CofEnvio, envio_id).qualificacao_enviada_em is None

    # excluir: só o master; o registro fica, o link para
    assert closer.post(f"/v2/cof/envios/{envio_id}/excluir").status_code in (302, 403)
    with app.app_context():
        assert db.session.get(V2CofEnvio, envio_id).excluido_em is None
    make_master(app)
    admin = login(app, "admin")
    # 2.0.0-alfa.199: Excluir solicitação no fim de cada linha da lista, só para o master
    assert "Excluir solicitação" in admin.get("/v2/cof/").get_data(as_text=True)
    assert "Excluir solicitação" not in closer.get("/v2/cof/").get_data(as_text=True)
    back = admin.post(f"/v2/cof/envios/{envio_id}/excluir", data={"voltar": "/v2/cof/?rec=pendente"})
    assert back.headers["Location"] == "/v2/cof/?rec=pendente"
    with app.app_context():
        e = db.session.get(V2CofEnvio, envio_id)
        assert e.excluido_em is not None and V2CofEvento.query.filter_by(tipo="excluido").count() == 1
    assert f"/v2/cof/envios/{envio_id}" not in admin.get("/v2/cof/").get_data(as_text=True)
    assert admin.get(f"/v2/cof/envios/{envio_id}").status_code == 404
    assert app.test_client().get(f"/cof/{token}").status_code == 404


def _dono_do_link(app):
    with app.app_context():
        db.session.add(V2CofPessoa(id="00000000-0000-0000-0000-0000000000b1", email="ana@best.com", nome="Ana Closer",
                                   codigo_link="AbCdEf234567"))
        db.session.commit()


CADASTRO = {k: v for k, v in DADOS.items() if k != "modelo"} | {"aceite": "1", "site": ""}
IP = {"X-Forwarded-For": "200.1.2.3"}


def test_link_de_cadastro(app, r2):
    _seed(app)
    _dono_do_link(app)
    anon = app.test_client()
    assert anon.get("/c/AbCdEf234567").status_code == 404  # desligado: não existe para o candidato

    closer = login(app, "closer")  # prévia para o time: confere, mas não gera
    page = closer.get("/c/AbCdEf234567?m=home_office").get_data(as_text=True)
    assert "Prévia para o time" in page and "Seu consultor: Ana Closer" in page and "modelo Home Office" in page
    previa = closer.post("/c/AbCdEf234567?m=home_office", data=CADASTRO, headers=IP, follow_redirects=True)
    assert "a COF não foi gerada" in previa.get_data(as_text=True)
    with app.app_context():
        assert V2CofEnvio.query.count() == 0
        cof_publico.ligar(True)

    assert anon.get("/c/NaoExiste123").status_code == 404
    sem_aceite = anon.post("/c/AbCdEf234567?m=home_office", data=dict(CADASTRO, aceite=""), headers=IP)
    assert sem_aceite.status_code == 400 and "aceite o uso dos seus dados" in sem_aceite.get_data(as_text=True)
    robo = anon.post("/c/AbCdEf234567?m=home_office", data=dict(CADASTRO, site="spam"), headers=IP)
    assert "Não foi possível concluir o cadastro" in robo.get_data(as_text=True)
    errado = anon.post("/c/AbCdEf234567", data=dict(CADASTRO, telefone="123"), headers=IP).get_data(as_text=True)
    assert "Telefone inválido" in errado and "Escolha o modelo" in errado

    ok = anon.post("/c/AbCdEf234567?m=home_office", data=CADASTRO, headers=IP)
    with app.app_context():
        envio = V2CofEnvio.query.one()
        assert ok.status_code == 302 and ok.headers["Location"].endswith(f"/cof/{envio.token}")
        assert envio.origem == "link_cadastro" and envio.enviado_por == "00000000-0000-0000-0000-0000000000b1"
        ev = V2CofEvento.query.one()
        assert ev.admin_id is None and ev.ip == "200.1.2.3"
        assert ev.detalhe == "Dados preenchidos pelo próprio candidato no link de cadastro de Ana Closer."
    # 5 tentativas por IP a cada hora (as com erro e a da prévia também contam, como no envio-cof): já foram 5
    limite = anon.post("/c/AbCdEf234567?m=home_office", data=CADASTRO, headers=IP)
    assert "Muitos cadastros em pouco tempo" in limite.get_data(as_text=True)
    outro_ip = anon.post("/c/AbCdEf234567?m=home_office", data=CADASTRO, headers={"X-Forwarded-For": "200.9.9.9"})
    assert outro_ip.status_code == 302
    with app.app_context():
        assert V2CofEnvio.query.count() == 2


def test_modelos(app, r2, monkeypatch):
    _seed(app)
    make_master(app)
    admin, closer = login(app, "admin"), login(app, "closer")
    page = admin.get("/v2/cof/modelos").get_data(as_text=True)
    assert "Versão 2 em uso" in page and "Só consulta por enquanto" in page and "Subir nova versão" not in page
    assert admin.post("/v2/cof/modelos/upload", json={"tipo": "home_office", "tamanho": 10}).status_code == 409
    with app.app_context():
        cof_publico.ligar(True)
    assert "Subir nova versão" in admin.get("/v2/cof/modelos").get_data(as_text=True)
    assert closer.post("/v2/cof/modelos/upload", json={"tipo": "home_office", "tamanho": 10}).status_code == 403
    monkeypatch.setattr(cof_arquivos, "url", lambda key, seconds=300, method="GET", **kw: f"https://r2/{key}?{method}")
    monkeypatch.setattr(cof_arquivos, "delete", lambda key: r2.pop(key, None))

    assert admin.post("/v2/cof/modelos/upload", json={"tipo": "home_office", "tamanho": 30 * 1024 * 1024}
                      ).get_json()["erro"] == "O arquivo passa de 25 MB."
    passo = admin.post("/v2/cof/modelos/upload", json={"tipo": "home_office", "tamanho": 1000}).get_json()
    assert re.fullmatch(r"modelos/home_office/[0-9a-f-]{36}\.pdf", passo["key"]) and passo["url"].endswith("?PUT")

    r2[passo["key"]] = b"%PDF-1.7 sem campos"  # PDF inválido: recusado e apagado do bucket
    ruim = admin.post("/v2/cof/modelos/concluir", json={"tipo": "home_office", "key": passo["key"], "nome": "x.pdf"})
    assert ruim.status_code == 400 and passo["key"] not in r2
    assert admin.post("/v2/cof/modelos/concluir", json={"tipo": "home_office", "key": "../x.pdf"}).status_code == 400

    r2[passo["key"]] = modelo_pdf()
    feito = admin.post("/v2/cof/modelos/concluir", json={"tipo": "home_office", "key": passo["key"],
                                                         "nome": "COF 2027.pdf"})
    assert feito.get_json() == {"ok": True, "versao": 3}
    with app.app_context():
        atuais = V2CofModelo.query.filter_by(tipo="home_office", atual=True).all()
        assert [(m.versao, m.nome_arquivo) for m in atuais] == [(3, "COF 2027.pdf")]
        assert V2CofModelo.query.count() == 2  # a versão antiga fica
    assert "Versão 3 em uso" in admin.get("/v2/cof/modelos").get_data(as_text=True)


def test_cof_e_formulario_so_para_lead_no_pipeline(app, r2):
    """2.0.0-alfa.53: a COF só é gerada, e o formulário de qualificação só é enviado, para lead no pipeline do closer
    (no funil de vendas, sem perda)."""
    lead_id = _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    resp = closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id))
    envio_page = resp.headers["Location"]
    with app.app_context():
        token_form = V2CofEnvio.query.one().token_qualificacao
    assert f"/qualificacao/{token_form}" in closer.get(envio_page).get_data(as_text=True)
    with app.app_context():  # o lead sai do pipeline (perda)
        lead = db.session.get(V2Lead, lead_id)
        lead.sales_stage = "perda"
        db.session.commit()
    page = closer.get(envio_page).get_data(as_text=True)
    assert f"/qualificacao/{token_form}" not in page
    assert "Preencha pelo link" not in unquote(page)  # o parágrafo do formulário sai da mensagem
    # e nem COF nova: a ficha não mostra o botão, e o endereço direto volta para a escolha do lead
    ficha = closer.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert f"/v2/cof/nova?lead={lead_id}" not in ficha  # 2.0.0-alfa.63: sem o aviso, a seção mostra só a COF que já há
    fora = closer.get(f"/v2/cof/nova?lead={lead_id}").get_data(as_text=True)
    assert "não está no pipeline do closer" in fora and f'href="/v2/cof/nova?lead={lead_id}"' not in fora
    assert closer.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id)).status_code == 400
    with app.app_context():
        assert V2CofEnvio.query.count() == 1

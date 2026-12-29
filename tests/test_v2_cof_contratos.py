"""Contratos no BestPipe (fase 4b do envio de COF): variáveis com os dados da plataforma, parágrafo de qualificação,
PDF, lista, exclusão e modelos. Antes da virada, "Gerar contrato" só devolve a prévia do PDF e nada é gravado."""

import hashlib
import io
import json
import re

import pytest
from pypdf import PdfReader
from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.models import db
from app.goals import now_br
from app.v2 import cof_arquivos, cof_contratos, cof_pdf, cof_publico
from app.v2 import cof_contratos_core as core
from app.v2.cof_models import (V2CofContrato, V2CofEnvio, V2CofFormulario, V2CofModelo, V2CofModeloContrato,
                               V2CofResposta)

from .conftest import login
from .test_v2 import add_user, make_master

MODELO_ID = "00000000-0000-0000-0000-0000000000c1"
ENVIO_ID = "00000000-0000-0000-0000-0000000000e1"
RESPOSTAS = {"nome_completo": "Paula Lima Souza", "rg": "12.345.678-9", "nacionalidade": "Brasileira",
             "estado_civil": "Casado(a)", "profissao": "Engenheira", "data_nascimento": "1990-05-04",
             "endereco": {"logradouro": "Rua Dom Henrique", "numero": "45", "complemento": "apto 101",
                          "bairro": "Centro", "cidade": "Niterói", "uf": "RJ", "cep": "24020000"}}


def modelo_contrato() -> bytes:
    """O parágrafo de qualificação (com rótulo e moldura), um campo livre, uma lista suspensa e as assinaturas."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    f = c.acroForm
    c.setFont("Helvetica", 10)
    c.drawString(60, h - 95, "1.1 FRANQUEADORA: BEST FRANQUIAS LTDA.")
    f.textfield(name="qualificacao_franqueado", x=60, y=h - 200, width=475, height=90, fontName="Helvetica",
                fontSize=10, borderWidth=1, borderColor=Color(.5, 0, .8), fillColor=Color(.95, .9, 1),
                value="1.2 FRANQUEADO (A)", fieldFlags="multiline")
    f.textfield(name="taxa_franquia", x=130, y=h - 236, width=200, height=16, fontName="Helvetica", fontSize=10,
                borderWidth=1, borderColor=black, fillColor=Color(.9, .9, 1))
    f.choice(name="estado_civil_contrato", x=130, y=h - 266, width=200, height=16, fontName="Helvetica", fontSize=10,
             options=["solteiro", "solteira", "casado", "casada"], value="solteiro", borderWidth=0, fillColor=None)
    f.textfield(name="nome_contrato", x=60, y=h - 360, width=200, height=16, fontName="Helvetica-Bold", fontSize=10,
                borderWidth=0, fillColor=None)
    f.textfield(name="cpf_contrato", x=300, y=h - 360, width=150, height=16, fontName="Helvetica", fontSize=10,
                borderWidth=0, fillColor=None)
    f.textfield(name="data_contrato", x=300, y=h - 400, width=200, height=16, fontName="Helvetica", fontSize=0,
                borderWidth=0, fillColor=None)
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture
def r2(monkeypatch):
    arquivos = {"modelos-contrato/ho.pdf": modelo_contrato()}
    monkeypatch.setattr(cof_arquivos, "configured", lambda *_: True)
    monkeypatch.setattr(cof_arquivos, "read", lambda key: arquivos[key])
    monkeypatch.setattr(cof_arquivos, "save", lambda key, body, content_type="application/pdf":
                        arquivos.__setitem__(key, body))
    return arquivos


def _seed(app, respostas=True):
    add_user(app, "closer", pd_role="closer")
    with app.app_context():
        _, lista = cof_pdf.validar_modelo_contrato(modelo_contrato())
        db.session.add(V2CofModelo(id="00000000-0000-0000-0000-0000000000a1", tipo="home_office", versao=1,
                                   r2_key="modelos/ho.pdf", atual=True))
        db.session.add(V2CofModeloContrato(id=MODELO_ID, tipo="home_office", versao=4,
                                           r2_key="modelos-contrato/ho.pdf", campos=json.dumps(lista), atual=True))
        db.session.flush()
        db.session.add(V2CofEnvio(id=ENVIO_ID, token="t" * 43, nome_completo="Paula Lima Souza", cpf="52998224725",
                                  id_cof="ABCD2345EFGH", email="paula@exemplo.com.br", telefone="21987654321",
                                  modelo_cof_id="00000000-0000-0000-0000-0000000000a1", pdf_r2_key="envios/x.pdf",
                                  pdf_sha256="0" * 64, enviado_por="p", enviado_em=now_br(),
                                  qualificacao_preenchida_em=now_br() if respostas else None))
        if respostas:
            db.session.add(V2CofFormulario(id="00000000-0000-0000-0000-0000000000f1", versao=1, estrutura="{}"))
            db.session.flush()
            db.session.add(V2CofResposta(envio_id=ENVIO_ID, formulario_id="00000000-0000-0000-0000-0000000000f1",
                                         respostas=json.dumps(RESPOSTAS)))
        db.session.commit()


# --- regras ----------------------------------------------------------------------------------------------------

def test_variaveis_e_opcoes():
    assert core.variavel_conhecida("cpf") == "cpf_contrato" and core.variavel_conhecida("valor_taxa") is None
    assert core.rotulo_do_campo({"chave": "valor_taxa", "nome": "valor_taxa"}) == "Valor taxa"
    campo = {"chave": "estado_civil_contrato", "opcoes": core.OPCOES_ESTADO_CIVIL, "livre": False}
    assert core.valor_nas_opcoes("Casado(a)", campo, feminino=True) == "casada"
    assert core.valor_nas_opcoes("Casado(a)", campo, feminino=None) == ""
    assert core.valor_nas_opcoes("VIÚVO", campo) == "viúvo"
    assert core.valor_nas_opcoes("noivo", dict(campo, livre=True)) == "noivo"
    assert core.valor_nas_opcoes("noivo", campo) == ""
    assert core.formatar_valor("cpf", "52998224725") == "529.982.247-25"
    assert core.formatar_valor("cep_contrato", "24020000") == "24020-000"
    with pytest.raises(ValueError, match="Escolha uma das opções"):
        core.limpar_valores([campo], {"estado_civil_contrato": "noivo"})
    with pytest.raises(ValueError, match="passa de 1000"):
        core.limpar_valores([{"chave": "x"}], {"x": "a" * 1001})
    assert core.limpar_valores([{"chave": "cpf"}, {"chave": "y"}], {"cpf": " 52998224725 ", "z": "fora"}) == {
        "cpf": "529.982.247-25", "y": ""}


def test_qualificacao():
    campos = [{"chave": "taxa"}, {"chave": core.CAMPO_QUALIFICACAO}, {"chave": "cpf_contrato"}]
    chaves = [c["chave"] for c in core.variaveis_do_modelo(campos)]
    assert chaves[0] == "taxa" and "nome_completo" in chaves and chaves.count("cpf_contrato") == 1
    assert core.CAMPO_QUALIFICACAO not in chaves

    valores = {"nome_completo": "Paula Lima", "nacionalidade": "brasileira", "profissao": "engenheira",
               "estado_civil": "casada", "rg": "123", "cpf_contrato": "52998224725", "logradouro": "Rua A",
               "numero": "45", "cep": "24020000", "email": "p@x.com"}
    seg = core.montar_qualificacao(core.por_variavel(valores), "1.2 FRANQUEADO (A)")
    assert seg[0] == {"texto": "1.2 FRANQUEADO (A)", "negrito": True} and seg[2] == {"texto": "PAULA LIMA",
                                                                                    "negrito": True}
    texto = "".join(s["texto"] for s in seg)
    assert texto == ("1.2 FRANQUEADO (A): PAULA LIMA, brasileira, engenheira, casada, portadora da cédula de "
                     "identidade nº 123 e inscrita no CPF sob o nº 529.982.247-25, residente e domiciliada à Rua A, "
                     "nº 45, CEP 24020-000, com endereço eletrônico: p@x.com.")
    neutro = "".join(s["texto"] for s in core.montar_qualificacao(core.por_variavel({"cpf": "1"})))
    assert neutro == "FRANQUEADO (A): inscrito(a) no CPF sob o nº 1."


def test_valores_iniciais(app):
    _seed(app)
    with app.app_context():
        modelo = db.session.get(V2CofModeloContrato, MODELO_ID)
        envio = db.session.get(V2CofEnvio, ENVIO_ID)
        campos = {c["chave"]: c for c in cof_contratos.campos_com_valores(modelo, "home_office", envio)}
        assert campos["nome_contrato"]["valor"] == "Paula Lima Souza" and campos["nome_contrato"]["origem"] == "cof"
        assert campos["cpf_contrato"]["valor"] == "529.982.247-25"
        assert campos["estado_civil_contrato"]["valor"] == "casada"  # "Casado(a)" pela nacionalidade
        assert campos["rg"]["origem_rotulo"] == "Do formulário de qualificação"
        assert campos["cep"]["valor"] == "24020-000" and campos["nacionalidade"]["valor"] == "brasileira"
        assert campos["taxa_franquia"]["valor"] == "" and campos["taxa_franquia"]["origem"] is None
        assert campos["data_contrato"]["origem"] == "automatico"
        assert core.CAMPO_QUALIFICACAO not in campos
        # contrato anterior: preenche o que a plataforma não tem
        db.session.add(V2CofContrato(envio_id=ENVIO_ID, modelo_contrato_id=MODELO_ID, nome_franqueado="Paula",
                                     valores=json.dumps({"taxa_franquia": "R$ 50.000,00"}), pdf_r2_key="c/x.pdf",
                                     pdf_sha256="0" * 64, gerado_por="p"))
        db.session.commit()
        campos = {c["chave"]: c for c in cof_contratos.campos_com_valores(modelo, "home_office", envio)}
        assert campos["taxa_franquia"]["valor"] == "R$ 50.000,00" and campos["taxa_franquia"]["origem"] == "anterior"


def test_pdf_do_contrato(app, r2):
    valores = {"taxa_franquia": "R$ 50.000,00", "estado_civil_contrato": "casada", "nome_contrato": "Paula Lima",
               "cpf_contrato": "529.982.247-25", "data_contrato": "21 de dezembro de 2026",
               "nacionalidade": "brasileira", "rg": "123"}
    pdf = cof_contratos.pdf_do_modelo("modelos-contrato/ho.pdf", valores)
    leitor = PdfReader(io.BytesIO(pdf))
    assert not leitor.get_fields()  # formulário achatado
    texto = re.sub(r"\s+", " ", leitor.pages[0].extract_text())
    assert "R$ 50.000,00" in texto and "casada" in texto and "529.982.247-25" in texto
    assert "1.2 FRANQUEADO (A): PAULA LIMA, brasileira, casada, portadora" in texto
    assert "solteiro" not in texto  # o valor de exemplo da lista no modelo não aparece


# --- telas -----------------------------------------------------------------------------------------------------

def _post(cliente, **extra):
    dados = {"tipo": "home_office", "modelo_id": MODELO_ID, "envio": ENVIO_ID, "v__nome_contrato": "Paula Lima Souza",
             "v__taxa_franquia": "R$ 50.000,00", "v__estado_civil_contrato": "casada", "v__cpf_contrato": "52998224725"}
    dados.update(extra)
    return cliente.post("/v2/cof/contratos/novo", data=dados)


def test_previa_antes_da_virada(app, r2):
    _seed(app)
    closer = login(app, "closer")
    lista = closer.get("/v2/cof/contratos").get_data(as_text=True)
    assert "Só consulta e prévia por enquanto" in lista and 'href="/v2/cof/contratos/modelos"' in lista
    modelos = closer.get("/v2/cof/contratos/modelos").get_data(as_text=True)
    assert "Subir nova versão" not in modelos and "Versão 4 em uso" in modelos
    passo1 = closer.get("/v2/cof/contratos/novo?q=paula").get_data(as_text=True)
    assert "Escolha o candidato" in passo1 and f"envio={ENVIO_ID}" in passo1
    assert "Paula Lima Souza" not in closer.get("/v2/cof/contratos/novo?q=ninguem").get_data(as_text=True)
    assert "Paula Lima Souza" in closer.get("/v2/cof/contratos/novo?q=52998").get_data(as_text=True)
    form = closer.get(f"/v2/cof/contratos/novo?envio={ENVIO_ID}").get_data(as_text=True)
    assert "1. Tipo de contrato" in form and "2. Confira as variáveis" in form and "Gerar prévia do PDF" in form
    assert 'name="v__taxa_franquia"' in form and 'data-paragrafo="1.2 FRANQUEADO (A)"' in form
    assert '<option value="casada" selected>' in form

    resp = _post(closer)
    assert resp.status_code == 200 and resp.mimetype == "application/pdf"
    assert "PAULA LIMA SOUZA" in PdfReader(io.BytesIO(resp.data)).pages[0].extract_text()
    with app.app_context():
        assert V2CofContrato.query.count() == 0
    assert list(r2) == ["modelos-contrato/ho.pdf"]

    erro = _post(closer, **{"v__estado_civil_contrato": "noivo"})
    assert erro.status_code == 400 and "Escolha uma das opções da lista" in erro.get_data(as_text=True)
    assert 'value="R$ 50.000,00"' in erro.get_data(as_text=True)  # volta com o que foi digitado
    velho = _post(closer, modelo_id="00000000-0000-0000-0000-000000000000")
    assert "foi atualizado enquanto você preenchia" in velho.get_data(as_text=True)
    sem_modelo = closer.get(f"/v2/cof/contratos/novo?envio={ENVIO_ID}&tipo=sala_comercial").get_data(as_text=True)
    assert "Ainda não há modelo de contrato Sala comercial" in sem_modelo
    # 2.0.0-alfa.218: o tipo sem PDF não é clicável e diz o motivo
    page = closer.get(f"/v2/cof/contratos/novo?envio={ENVIO_ID}").get_data(as_text=True)
    assert "tipo=sala_comercial" not in page and "tipo=home_office" in page
    assert "Ainda não há contrato em PDF para Sala comercial/Loja física." in page and page.count("is-off") == 1
    # só a pendência aparece embaixo do campo
    assert "Nada pendente" not in page and "Do envio da COF" not in page and 'hidden>Falta preencher<' in page
    assert closer.post("/v2/cof/contratos/x/excluir").status_code in (302, 403)


def test_gerar_listar_e_excluir(app, r2):
    _seed(app, respostas=False)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    # 2.0.0-alfa.53: contrato só para quem preencheu o formulário de qualificação (e nada de "sem candidato")
    recusa = _post(closer)
    # 2.0.0-alfa.173: a tela mostra só que o formulário está pendente, sem as variáveis
    assert recusa.status_code == 400 and "formulário de qualificação está pendente" in recusa.get_data(as_text=True)
    aberta = closer.get(f"/v2/cof/contratos/novo?envio={ENVIO_ID}").get_data(as_text=True)
    assert "1. Tipo de contrato" in aberta and "formulário de qualificação está pendente" in aberta
    assert "Confira as variáveis" not in aberta and 'id="contrato-form"' not in aberta
    escolha = closer.get("/v2/cof/contratos/novo").get_data(as_text=True)
    assert "Paula Lima Souza" not in escolha and "Gerar sem candidato" not in escolha
    assert closer.post("/v2/cof/contratos/novo", data={"sem": "1", "tipo": "home_office"}).status_code == 400
    with app.app_context():
        envio = db.session.get(V2CofEnvio, ENVIO_ID)
        envio.qualificacao_preenchida_em = envio.enviado_em
        db.session.commit()
    assert "Paula Lima Souza" in closer.get("/v2/cof/contratos/novo").get_data(as_text=True)
    resp = _post(closer)
    assert resp.status_code == 302 and "gerado=" in resp.headers["Location"]
    with app.app_context():
        c = V2CofContrato.query.one()
        assert c.envio_id == ENVIO_ID and c.modelo_contrato_id == MODELO_ID and c.nome_franqueado == "Paula Lima Souza"
        assert c.pdf_r2_key == f"contratos/{c.id}.pdf" and hashlib.sha256(r2[c.pdf_r2_key]).hexdigest() == c.pdf_sha256
        valores = json.loads(c.valores)
        assert valores["cpf_contrato"] == "529.982.247-25" and valores["nacionalidade"] == ""
        contrato_id = c.id
    page = closer.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Contrato gerado" in page and f"de={contrato_id}" in page and "Paula Lima Souza" in page
    assert "Excluir o contrato" not in page  # só o master
    editar = closer.get(f"/v2/cof/contratos/novo?envio={ENVIO_ID}&de={contrato_id}").get_data(as_text=True)
    assert 'value="R$ 50.000,00"' in editar
    # sem candidato não gera mais contrato (2.0.0-alfa.53); a busca da lista continua filtrando
    sem = closer.post("/v2/cof/contratos/novo", data={"tipo": "home_office", "modelo_id": MODELO_ID, "sem": "1",
                                                     "v__nome_contrato": "Carlos Dias"})
    assert sem.status_code == 400
    assert "Paula Lima Souza</a>" not in closer.get("/v2/cof/contratos?q=carl").get_data(as_text=True)
    assert "Paula Lima Souza</a>" in closer.get("/v2/cof/contratos?q=paula").get_data(as_text=True)

    assert closer.post(f"/v2/cof/contratos/{contrato_id}/excluir").status_code in (302, 403)
    make_master(app)
    admin = login(app, "admin")
    assert "Excluir o contrato de Paula Lima Souza" in admin.get("/v2/cof/contratos").get_data(as_text=True)
    admin.post(f"/v2/cof/contratos/{contrato_id}/excluir")
    with app.app_context():
        c = db.session.get(V2CofContrato, contrato_id)
        assert c.excluido_em is not None and c.excluido_por
    assert "Paula Lima Souza</a>" not in admin.get("/v2/cof/contratos").get_data(as_text=True)
    assert admin.get(f"/v2/cof/contratos/{contrato_id}/pdf").status_code == 404
    assert c.pdf_r2_key in r2  # o arquivo fica guardado


def test_modelos_de_contrato(app, r2, monkeypatch):
    _seed(app)
    make_master(app)
    admin, closer = login(app, "admin"), login(app, "closer")
    assert admin.post("/v2/cof/contratos/modelos/upload", json={"tipo": "home_office", "tamanho": 10}
                      ).status_code == 409
    with app.app_context():
        cof_publico.ligar(True)
    # 2.0.0-alfa.50: os arquivos base ficam em Modelos (página própria), não mais no fim da lista
    lista = admin.get("/v2/cof/contratos").get_data(as_text=True)
    assert "Subir nova versão" not in lista and 'href="/v2/cof/contratos/modelos"' in lista
    assert "O contrato de franquia em PDF" not in lista and "Contratos gerados</h3>" not in lista
    # 2.0.0-alfa.53: Modelos é um botão, com Gerar contrato ao lado
    acoes = lista.split('class="v2-cof-head-actions"')[1].split("</span>")[0]
    assert 'class="btn btn-sm" href="/v2/cof/contratos/modelos"' in acoes and "Gerar contrato" in acoes
    modelos = admin.get("/v2/cof/contratos/modelos").get_data(as_text=True)
    assert "<h1>Modelos de contrato</h1>" in modelos and "Subir nova versão" in modelos
    assert 'is-active" href="/v2/cof/contratos"' in modelos  # o menu segue em Contratos e aditivos
    assert closer.post("/v2/cof/contratos/modelos/upload", json={"tipo": "home_office", "tamanho": 10}
                       ).status_code == 403
    monkeypatch.setattr(cof_arquivos, "url", lambda key, seconds=300, method="GET", **kw: f"https://r2/{key}?{method}")
    monkeypatch.setattr(cof_arquivos, "delete", lambda key: r2.pop(key, None))
    passo = admin.post("/v2/cof/contratos/modelos/upload", json={"tipo": "home_office", "tamanho": 1000}).get_json()
    assert re.fullmatch(r"modelos-contrato/home_office/[0-9a-f-]{36}\.pdf", passo["key"])

    r2[passo["key"]] = cof_pdf_sem_campos()
    ruim = admin.post("/v2/cof/contratos/modelos/concluir", json={"tipo": "home_office", "key": passo["key"]})
    assert ruim.status_code == 400 and "nenhum campo" in ruim.get_json()["erro"] and passo["key"] not in r2
    assert admin.post("/v2/cof/contratos/modelos/concluir",
                      json={"tipo": "home_office", "key": "modelos/home_office/x.pdf"}).status_code == 400

    r2[passo["key"]] = modelo_contrato()
    feito = admin.post("/v2/cof/contratos/modelos/concluir", json={"tipo": "home_office", "key": passo["key"],
                                                                   "nome": "Contrato 2027.pdf"})
    assert feito.get_json() == {"ok": True, "versao": 5}
    with app.app_context():
        atual = cof_contratos.modelo_atual("home_office")
        assert (atual.versao, atual.nome_arquivo) == (5, "Contrato 2027.pdf")
        assert [c["chave"] for c in cof_contratos.campos(atual)][0] == core.CAMPO_QUALIFICACAO
        assert V2CofModeloContrato.query.count() == 2
    # quem estava com a versão 4 aberta recebe o aviso
    assert "foi atualizado enquanto você preenchia" in _post(closer).get_data(as_text=True)


def cof_pdf_sem_campos() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(60, 700, "Sem campos")
    c.showPage()
    c.save()
    return buf.getvalue()


# --- aditivos --------------------------------------------------------------------------------------------------

ADITIVO_ID = "00000000-0000-0000-0000-0000000000d1"
MODELO_ADITIVO_ID = "00000000-0000-0000-0000-0000000000d2"


def _seed_aditivo(app):
    from app.v2.cof_models import V2CofAditivo, V2CofModeloAditivo

    _seed(app)
    with app.app_context():
        _, lista = cof_pdf.validar_modelo_contrato(modelo_contrato())
        db.session.add(V2CofAditivo(id=ADITIVO_ID, nome="Prorrogação de prazo"))
        db.session.flush()
        db.session.add(V2CofModeloAditivo(id=MODELO_ADITIVO_ID, aditivo_id=ADITIVO_ID, versao=1,
                                          r2_key="modelos-contrato/ho.pdf", campos=json.dumps(lista), atual=True))
        db.session.commit()


def _post_aditivo(cliente, **extra):
    dados = {"aditivo": ADITIVO_ID, "modelo_id": MODELO_ADITIVO_ID, "envio": ENVIO_ID,
             "v__nome_contrato": "Paula Lima Souza", "v__taxa_franquia": "R$ 10,00"}
    dados.update(extra)
    return cliente.post("/v2/cof/aditivos/novo", data=dados)


def test_aditivos_previa_e_gerar(app, r2):
    from app.v2.cof_models import V2CofAditivoGerado

    _seed_aditivo(app)
    closer = login(app, "closer")
    lista = closer.get("/v2/cof/aditivos").get_data(as_text=True)
    assert "Prévia de aditivo" in lista and "Prorrogação de prazo" in lista and "Novo aditivo" not in lista
    form = closer.get(f"/v2/cof/aditivos/novo?envio={ENVIO_ID}").get_data(as_text=True)
    assert "1. Aditivo" in form and f'name="aditivo" value="{ADITIVO_ID}"' in form  # o único já vem escolhido
    assert "Prévia do parágrafo no aditivo" in form and 'value="Engenheira"' in form
    resp = _post_aditivo(closer)
    assert resp.mimetype == "application/pdf" and "aditivo-prorrogacao-de-prazo-paula-lima-souza.pdf" in resp.headers[
        "Content-Disposition"]
    with app.app_context():
        assert V2CofAditivoGerado.query.count() == 0
    assert "foi atualizado enquanto você preenchia" in _post_aditivo(
        closer, modelo_id="00000000-0000-0000-0000-000000000000").get_data(as_text=True)

    with app.app_context():
        cof_publico.ligar(True)
    resp = _post_aditivo(closer)
    assert resp.status_code == 302
    with app.app_context():
        doc = V2CofAditivoGerado.query.one()
        assert doc.pdf_r2_key == f"aditivos/{doc.id}.pdf" and doc.pdf_r2_key in r2 and doc.envio_id == ENVIO_ID
        doc_id = doc.id
    page = closer.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Aditivo gerado" in page and f"de={doc_id}" in page
    assert 'value="R$ 10,00"' in closer.get(
        f"/v2/cof/aditivos/novo?envio={ENVIO_ID}&aditivo={ADITIVO_ID}&de={doc_id}").get_data(as_text=True)
    assert "Prorrogação de prazo" in closer.get("/v2/cof/aditivos").get_data(as_text=True)

    make_master(app)
    admin = login(app, "admin")
    admin.post(f"/v2/cof/aditivos/{doc_id}/excluir")
    with app.app_context():
        assert db.session.get(V2CofAditivoGerado, doc_id).excluido_em is not None
    assert admin.get(f"/v2/cof/aditivos/{doc_id}/pdf").status_code == 404


def test_aditivos_modelos(app, r2, monkeypatch):
    from app.v2.cof_models import V2CofAditivo, V2CofModeloAditivo

    _seed_aditivo(app)
    make_master(app)
    admin, closer = login(app, "admin"), login(app, "closer")
    assert admin.post("/v2/cof/aditivos/modelos/upload", json={"tamanho": 10}).status_code == 409
    with app.app_context():
        cof_publico.ligar(True)
    assert closer.post("/v2/cof/aditivos/modelos/upload", json={"tamanho": 10}).status_code == 403
    assert "Novo aditivo" in admin.get("/v2/cof/aditivos").get_data(as_text=True)
    monkeypatch.setattr(cof_arquivos, "url", lambda key, seconds=300, method="GET", **kw: f"https://r2/{key}?{method}")
    monkeypatch.setattr(cof_arquivos, "delete", lambda key: r2.pop(key, None))

    def subir(**corpo):
        passo = admin.post("/v2/cof/aditivos/modelos/upload", json={"tamanho": 1000}).get_json()
        assert re.fullmatch(r"modelos-aditivo/[0-9a-f-]{36}\.pdf", passo["key"])
        r2[passo["key"]] = modelo_contrato()
        return passo["key"], admin.post("/v2/cof/aditivos/modelos/concluir", json=dict(corpo, key=passo["key"],
                                                                                        nome="a.pdf"))

    chave, r = subir(nome_aditivo="  prorrogação DE prazo ")
    assert r.status_code == 400 and "Já existe um aditivo com esse nome" in r.get_json()["erro"] and chave not in r2
    assert subir(nome_aditivo=" ")[1].get_json()["erro"] == "Dê um nome para o aditivo."
    _, r = subir(nome_aditivo="Cessão de direitos")
    novo_id = r.get_json()["aditivo_id"]
    assert r.get_json()["versao"] == 1
    _, r = subir(aditivo_id=ADITIVO_ID)
    assert r.get_json()["versao"] == 2
    with app.app_context():
        assert V2CofModeloAditivo.query.filter_by(aditivo_id=ADITIVO_ID).count() == 2
        assert V2CofModeloAditivo.query.filter_by(aditivo_id=ADITIVO_ID, atual=True).one().versao == 2
    page = admin.get("/v2/cof/aditivos").get_data(as_text=True)
    assert page.index("Cessão de direitos") < page.index("Prorrogação de prazo")  # ordem alfabética

    admin.post(f"/v2/cof/aditivos/modelos/{novo_id}/excluir")
    with app.app_context():
        assert db.session.get(V2CofAditivo, novo_id).excluido_em is not None
    assert f"/v2/cof/aditivos/modelos/{novo_id}/excluir" not in admin.get("/v2/cof/aditivos").get_data(as_text=True)
    assert subir(aditivo_id=novo_id)[1].get_json()["erro"] == "Aditivo não encontrado."

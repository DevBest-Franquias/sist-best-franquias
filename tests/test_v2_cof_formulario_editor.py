"""Editor do formulário de qualificação: conferência da estrutura (mesmas regras do envio-cof), prévia da página do
candidato e publicação de versão nova (só o admin master, e só depois da virada)."""

import copy
import json

import pytest

from app.models import db
from app.v2 import cof_formulario_editor as ed
from app.v2 import cof_publico
from app.v2.cof_models import V2CofFormulario

from .conftest import login
from .test_v2 import add_user, make_master

BASE = {
    "titulo": "Qualificação", "descricao": "Olá! **Leia**", "mensagemFinal": "Obrigado.",
    "secoes": [{"id": "s1", "titulo": "Sobre você", "perguntas": [
        {"id": "p1", "titulo": "Já empreendeu?", "tipo": "escolha_unica", "obrigatoria": True,
         "opcoes": ["Sim", "Não"]},
        {"id": "p2", "titulo": "Qual negócio?", "tipo": "texto_curto", "obrigatoria": False,
         "condicao": {"perguntaId": "p1", "opcao": "Sim"}},
    ]}],
}


def _com(**mudancas):
    e = copy.deepcopy(BASE)
    for caminho, valor in mudancas.items():
        alvo = e
        partes = caminho.split("__")
        for p in partes[:-1]:
            alvo = alvo[int(p)] if p.isdigit() else alvo[p]
        ultimo = partes[-1]
        alvo[int(ultimo) if ultimo.isdigit() else ultimo] = valor
    return e


def test_validar_estrutura_normaliza():
    e = _com(titulo="  Qualificação  ", secoes__0__perguntas__0__opcoes=[" Sim ", "Não"],
             secoes__0__perguntas__1__descricao="  ")
    r = ed.validar_estrutura(e)
    assert r["titulo"] == "Qualificação" and r["secoes"][0]["perguntas"][0]["opcoes"] == ["Sim", "Não"]
    assert "descricao" not in r["secoes"][0]["perguntas"][1] and "descricao" not in r["secoes"][0]
    assert r["secoes"][0]["perguntas"][1]["condicao"] == {"perguntaId": "p1", "opcao": "Sim"}
    sem_cond = ed.validar_estrutura(_com(secoes__0__perguntas__1__condicao=None))
    assert "condicao" not in sem_cond["secoes"][0]["perguntas"][1]


@pytest.mark.parametrize("mudancas, erro", [
    ({"titulo": " "}, "Informe o título do formulário."),
    ({"secoes": []}, "O formulário precisa de pelo menos uma seção."),
    ({"secoes__0__perguntas": []}, "O formulário precisa de pelo menos uma pergunta."),
    ({"secoes__0__perguntas__1__titulo": ""}, 'Seção "Sobre você", pergunta 2: A pergunta está sem texto.'),
    ({"secoes__0__perguntas__1__id": "p1"}, 'Seção "Sobre você", pergunta 2: identificador repetido.'),
    ({"secoes__0__perguntas__1__id": "a b"}, 'Seção "Sobre você", pergunta 2: Identificador inválido.'),
    ({"secoes__0__perguntas__0__tipo": "foto"}, 'Seção "Sobre você", pergunta 1: Tipo de pergunta inválido.'),
    ({"secoes__0__perguntas__0__opcoes": []}, 'Seção "Sobre você", pergunta 1: inclua pelo menos uma opção.'),
    ({"secoes__0__perguntas__0__opcoes": ["Sim", " "]}, 'Seção "Sobre você", pergunta 1: há uma opção sem texto.'),
    ({"secoes__0__perguntas__0__opcoes": ["Sim", "sim"]}, 'Seção "Sobre você", pergunta 1: há opções repetidas.'),
    ({"secoes__0__perguntas__1__condicao": {"perguntaId": "p9", "opcao": "Sim"}},
     'Seção "Sobre você", pergunta 2: a condição precisa apontar para uma pergunta de escolha que venha antes dela.'),
    ({"secoes__0__perguntas__1__condicao": {"perguntaId": "p1", "opcao": "Talvez"}},
     'Seção "Sobre você", pergunta 2: a opção escolhida na condição não existe mais na pergunta "Já empreendeu?".'),
    ({"secoes__0__titulo": "", "secoes__0__perguntas__0__titulo": "x" * 301},
     "Seção 1, pergunta 1: Pergunta muito longa."),
])
def test_validar_estrutura_erros(mudancas, erro):
    with pytest.raises(ed.EstruturaInvalida) as e:
        ed.validar_estrutura(_com(**mudancas))
    assert str(e.value) == erro


def _seed(app):
    add_user(app, "closer", pd_role="closer")
    make_master(app)
    with app.app_context():
        db.session.add(V2CofFormulario(versao=1, estrutura=json.dumps(BASE), atual=True))
        db.session.commit()


def test_tela_e_previa(app):
    _seed(app)
    closer = login(app, "closer")
    tela = closer.get("/v2/cof/formulario").get_data(as_text=True)
    assert "Formulário de qualificação" in tela and "Só consulta e prévia por enquanto" in tela
    assert "Publicar versão" not in tela and "Versão inicial (Microsoft Forms)" in tela
    assert "J\\u00e1 empreendeu?" in tela  # a estrutura vai em JSON para o editor
    assert "/v2/cof/formulario" in closer.get("/v2/cof/").get_data(as_text=True)

    novo = _com(secoes__0__perguntas__1__titulo="Qual foi o negócio?")
    previa = closer.post("/v2/cof/formulario/previa", json={"estrutura": novo}).get_data(as_text=True)
    assert "Prévia do editor" in previa and "Qual foi o negócio?" in previa and 'data-editor="1"' in previa
    assert "COF_ABERTO" not in previa  # a prévia não registra abertura de ninguém
    ruim = closer.post("/v2/cof/formulario/previa", json={"estrutura": _com(titulo="")}).get_data(as_text=True)
    assert "Informe o título do formulário." in ruim

    assert closer.post("/v2/cof/formulario/publicar", json={"estrutura": novo, "versao": 1}).status_code in (302, 403)
    admin = login(app, "admin")  # master, mas antes da virada
    assert admin.post("/v2/cof/formulario/publicar", json={"estrutura": novo, "versao": 1}).status_code in (302, 403)
    with app.app_context():
        assert V2CofFormulario.query.count() == 1


def test_publicar(app):
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    admin = login(app, "admin")
    assert "Publicar versão 2" in admin.get("/v2/cof/formulario").get_data(as_text=True)
    assert admin.post("/v2/cof/formulario/publicar", json={"estrutura": BASE, "versao": 1}).json == {
        "ok": False, "erro": "Nenhuma alteração para publicar."}
    novo = _com(secoes__0__perguntas__1__titulo="Qual foi o negócio?")
    assert admin.post("/v2/cof/formulario/publicar", json={"estrutura": _com(titulo=""), "versao": 1}).json[
        "erro"] == "Informe o título do formulário."
    assert admin.post("/v2/cof/formulario/publicar", json={"estrutura": novo, "versao": 1}).json == {
        "ok": True, "versao": 2}
    velho = admin.post("/v2/cof/formulario/publicar", json={"estrutura": BASE, "versao": 1}).json
    assert "Outra pessoa publicou a versão 2" in velho["erro"]
    with app.app_context():
        versoes = V2CofFormulario.query.order_by(V2CofFormulario.versao).all()
        assert [(v.versao, v.atual) for v in versoes] == [(1, False), (2, True)]  # a anterior fica guardada
        assert versoes[1].estrutura_dict["secoes"][0]["perguntas"][1]["titulo"] == "Qual foi o negócio?"
        assert versoes[1].criado_por and cof_publico.formulario_atual().versao == 2
    tela = admin.get("/v2/cof/formulario").get_data(as_text=True)
    assert "Publicar versão 3" in tela and "Qual foi o neg\\u00f3cio?" in tela


def test_pdf_das_respostas(app):
    import io

    from pypdf import PdfReader

    from .test_v2_cof_contratos import ENVIO_ID
    from .test_v2_cof_contratos import _seed as seed_envio

    seed_envio(app)
    with app.app_context():
        f = V2CofFormulario.query.one()
        f.estrutura = json.dumps({"titulo": "Qualificação - Best Franquias", "descricao": "", "mensagemFinal": "",
                                  "secoes": [{"id": "s1", "titulo": "Dados", "perguntas": [
                                      {"id": "nome_completo", "titulo": "Nome completo", "tipo": "texto_curto",
                                       "obrigatoria": True},
                                      {"id": "rg", "titulo": "RG", "tipo": "texto_curto", "obrigatoria": False}]}]})
        db.session.commit()
    closer = login(app, "closer")
    assert f"/v2/cof/envios/{ENVIO_ID}/respostas/pdf" in closer.get(f"/v2/cof/envios/{ENVIO_ID}/respostas").get_data(as_text=True)
    resp = closer.get(f"/v2/cof/envios/{ENVIO_ID}/respostas/pdf")
    assert resp.status_code == 200 and resp.mimetype == "application/pdf"
    assert 'filename="Qualificacao-' in resp.headers["Content-Disposition"]
    texto = PdfReader(io.BytesIO(resp.data)).pages[0].extract_text()
    assert "Qualificação" in texto and "Best Franquias -" not in texto and "Paula Lima Souza" in texto
    assert "12.345.678-9" in texto and "Página 1 de 1" in texto and "(21) 98765-4321" in texto
    assert closer.get("/v2/cof/envios/00000000-0000-0000-0000-000000000000/respostas/pdf").status_code == 404


def test_nova_cof_com_dados_no_endereco(app):
    """Os dados no endereço preenchem a COF; desde a 2.0.0-alfa.53 ela precisa de um lead no pipeline do closer."""
    from datetime import datetime

    from app.models import User
    from app.v2.models import V2Lead

    add_user(app, "closer", pd_role="closer")
    with app.app_context():
        now = datetime(2026, 12, 1, 10)
        closer = User.query.filter_by(username="closer").one()
        lead = V2Lead(name="Ana", phone="21900000000", category="inbound", closer_id=closer.id, sdr_stage="reuniao",
                      sdr_stage_at=now, sales_stage="cof", sales_stage_at=now, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id
    cliente = login(app, "closer")
    assert "1. Escolha o lead" in cliente.get("/v2/cof/nova?nome=Ana+Paz").get_data(as_text=True)
    pagina = cliente.get(f"/v2/cof/nova?lead={lead_id}&nome=Ana+Paz&cpf=52998224725&email=ana@x.com"
                         "&telefone=21987654321&modelo=home_office").get_data(as_text=True)
    assert 'value="Ana Paz"' in pagina and 'value="529.982.247-25"' in pagina and 'value="(21) 98765-4321"' in pagina
    assert 'value="ana@x.com"' in pagina

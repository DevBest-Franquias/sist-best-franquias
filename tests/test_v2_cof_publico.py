"""Envio de COF no BestPipe, fase 3: páginas do candidato (a COF com a confirmação de recebimento e o formulário de
qualificação). Desligadas até a virada: só o time vê, em prévia, sem gravar nada."""

import json
from datetime import datetime

import pytest

from app.models import db
from app.v2 import cof_formulario, cof_publico
from app.v2.cof_models import V2CofEnvio, V2CofEvento, V2CofFormulario, V2CofModelo, V2CofPessoa, V2CofResposta

from .conftest import login
from .test_v2 import add_user, make_master
from .test_v2_cof_telas import ESTRUTURA

TOKEN = "A" * 40 + "b_-"  # 43 caracteres base64url, como os do envio-cof
TOKEN_FORM = "ab" * 32  # 64 hexadecimais
OUTRO = "Z" * 43
IP = {"X-Forwarded-For": "200.10.20.30, 10.0.0.1", "User-Agent": "Navegador de teste"}


@pytest.fixture(autouse=True)
def _sem_limite_anterior():
    cof_publico._janelas.clear()  # o limite por IP é em memória: cada teste começa do zero


def _seed(app):
    with app.app_context():
        ana = V2CofPessoa(id="00000000-0000-0000-0000-00000000000a", email="ana@best.com", nome="Ana Closer")
        modelo = V2CofModelo(id="00000000-0000-0000-0000-0000000000a1", tipo="home_office", versao=3, r2_key="m.pdf",
                             atual=True)
        db.session.add_all([ana, modelo])
        db.session.flush()
        for token, form, excluido in ((TOKEN, TOKEN_FORM, None), (OUTRO, "cd" * 32, datetime.utcnow())):
            db.session.add(V2CofEnvio(token=token, token_qualificacao=form, nome_completo="Paula Lima Souza",
                                      cpf="12345678909", id_cof=f"COF-{token[:3]}", email="paula@ex.com",
                                      telefone="21987650000", modelo_cof_id=modelo.id, pdf_r2_key="envios/p.pdf",
                                      pdf_sha256="ab" * 32, enviado_por=ana.id, excluido_em=excluido))
        db.session.add(V2CofFormulario(id="00000000-0000-0000-0000-0000000000f1", versao=2, atual=True,
                                       estrutura=json.dumps(ESTRUTURA)))
        db.session.commit()


def _envio(app):
    with app.app_context():
        e = V2CofEnvio.query.filter_by(token=TOKEN).one()
        db.session.expunge(e)
        return e


def _eventos(app, tipo):
    with app.app_context():
        return V2CofEvento.query.filter_by(tipo=tipo).count()


def test_pages_are_off_until_the_switch(app):
    """Desligadas: o link não existe para o candidato; quem tem a seção COF vê a prévia, que não grava nada."""
    _seed(app)
    anon = app.test_client()
    page = anon.get(f"/cof/{TOKEN}")
    assert page.status_code == 404 and "Link não encontrado" in page.get_data(as_text=True)
    assert anon.get(f"/qualificacao/{TOKEN_FORM}").status_code == 404
    assert anon.post(f"/cof/{TOKEN}/confirmar").status_code == 404

    add_user(app, "closer", pd_role="closer")
    closer = login(app, "closer")
    preview = closer.get(f"/cof/{TOKEN}").get_data(as_text=True)
    assert "Prévia para o time" in preview and "Olá, Paula!" in preview and "Confirmo que recebi a COF" in preview
    closer.post(f"/cof/{TOKEN}/aberto", headers=IP)
    after = closer.post(f"/cof/{TOKEN}/confirmar", headers=IP, follow_redirects=True).get_data(as_text=True)
    assert "a confirmação não foi gravada" in after
    form = closer.get(f"/qualificacao/{TOKEN_FORM}").get_data(as_text=True)
    assert "Prévia para o time" in form and "Já empreendeu?" in form
    e = _envio(app)
    assert e.confirmado_em is None and e.aberto_em is None and _eventos(app, "confirmado") == 0
    assert _eventos(app, "aberto") == 0

    detail = closer.get(f"/v2/cof/envios/{e.id}").get_data(as_text=True)  # a tela do time leva às páginas
    assert f'href="/cof/{TOKEN}"' in detail
    # 2.0.0-alfa.53: o formulário só vai para lead no pipeline; esta COF não está ligada a um lead
    assert f'href="/qualificacao/{TOKEN_FORM}"' not in detail and "só é enviado para leads que estão no pipeline" in detail

    add_user(app, "sdr", pd_role="sdr")  # sem a seção COF: nem a prévia
    assert login(app, "sdr").get(f"/cof/{TOKEN}").status_code == 404


def test_candidate_confirms_and_opens_the_pdf(app, monkeypatch):
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    c = app.test_client()
    page = c.get(f"/cof/{TOKEN}").get_data(as_text=True)
    assert "Olá, Paula!" in page and "Paula Lima Souza" in page and "Lei 13.966/2019" in page
    assert "Prévia" not in page and "Baixar PDF" not in page
    assert c.get(f"/cof/{TOKEN}").headers["X-Robots-Tag"] == "noindex, nofollow"

    # antes da confirmação o PDF não sai
    assert c.get(f"/cof/{TOKEN}/pdf").headers["Location"].endswith(f"/cof/{TOKEN}")

    assert c.post(f"/cof/{TOKEN}/aberto", headers=IP).get_json() == {"ok": True}
    e = _envio(app)
    assert e.aberto_em and e.aberto_ip == "200.10.20.30" and e.status == "aberto"

    c.post(f"/cof/{TOKEN}/confirmar", headers=IP)
    c.post(f"/cof/{TOKEN}/confirmar", headers=IP)  # dois cliques: uma confirmação só
    e = _envio(app)
    assert e.status == "confirmado" and e.confirmado_ip == "200.10.20.30"
    assert e.confirmado_user_agent == "Navegador de teste" and _eventos(app, "confirmado") == 1
    done = c.get(f"/cof/{TOKEN}").get_data(as_text=True)
    assert "Recebimento confirmado em" in done and "Baixar PDF" in done and "às" in done

    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "x")
    pdf = c.get(f"/cof/{TOKEN}/pdf", headers=IP)
    assert pdf.status_code == 302 and "/envios/p.pdf?" in pdf.headers["Location"]
    assert "inline%3B" in pdf.headers["Location"] and "X-Amz-Expires=120" in pdf.headers["Location"]
    assert "attachment%3B" in c.get(f"/cof/{TOKEN}/pdf?download=1").headers["Location"]
    assert _eventos(app, "visualizado") == 1  # o leitor de PDF pede várias vezes: um registro a cada 5 minutos
    assert _envio(app).visualizado_em is not None

    # envio excluído e token com outro formato não abrem
    assert c.get(f"/cof/{OUTRO}").status_code == 404
    assert c.get("/cof/nao-existe").status_code == 404


def test_candidate_fills_the_form(app):
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    c = app.test_client()
    page = c.get(f"/qualificacao/{TOKEN_FORM}").get_data(as_text=True)
    assert "Olá, Paula!" in page and "Sobre você" in page and "Antes de começar" in page
    c.post(f"/qualificacao/{TOKEN_FORM}/aberto", headers=IP)
    e = _envio(app)
    assert e.qualificacao_aberta_em and e.status_qualificacao == "enviada"

    base = {"formulario_id": "00000000-0000-0000-0000-0000000000f1", "q-p1": "Sim", "q-p2": "Padaria",
            "q-p3": "não deveria ficar", "q-p5": "1990-05-04", "q-p4-logradouro": "Rua A", "q-p4-numero": "10",
            "q-p4-bairro": "Centro", "q-p4-cidade": "Niterói", "q-p4-uf": "RJ", "q-p4-cep": "24000-000"}

    # obrigatória faltando: volta com o erro e com o que já foi digitado
    falta = c.post(f"/qualificacao/{TOKEN_FORM}", data={**base, "q-p4-cep": "", "aceite": "1"}).get_data(as_text=True)
    assert "Preencha o campo CEP." in falta and 'value="Padaria"' in falta and "Confira as respostas" in falta
    # sem o aceite não grava
    sem = c.post(f"/qualificacao/{TOKEN_FORM}", data=base).get_data(as_text=True)
    assert "marque a declaração" in sem
    with app.app_context():
        assert V2CofResposta.query.count() == 0

    ok = c.post(f"/qualificacao/{TOKEN_FORM}", data={**base, "aceite": "1"}, headers=IP)
    assert ok.status_code == 302
    with app.app_context():
        r = V2CofResposta.query.one()
        assert json.loads(r.respostas) == {
            "p1": "Sim", "p2": "Padaria", "p5": "1990-05-04",
            "p4": {"logradouro": "Rua A", "numero": "10", "bairro": "Centro", "cidade": "Niterói", "uf": "RJ",
                   "cep": "24000000"}}  # a pergunta oculta (p3) não entra; CEP só com os números, como no envio-cof
        assert r.ip == "200.10.20.30" and r.formulario_id == "00000000-0000-0000-0000-0000000000f1"
    assert _envio(app).qualificacao_preenchida_em is not None and _eventos(app, "qualificacao_preenchida") == 1
    done = c.get(f"/qualificacao/{TOKEN_FORM}").get_data(as_text=True)
    assert "Formulário enviado" in done and "Recebido em" in done

    # o mesmo link não aceita um segundo envio
    c.post(f"/qualificacao/{TOKEN_FORM}", data={**base, "q-p2": "Outra", "aceite": "1"})
    with app.app_context():
        assert V2CofResposta.query.count() == 1 and "Padaria" in V2CofResposta.query.one().respostas
    # e aparece na tela do time
    make_master(app)
    team = login(app, "admin").get(f"/v2/cof/envios/{_envio(app).id}/respostas").get_data(as_text=True)
    assert "Padaria" in team and "Rua A, nº 10, Centro, Niterói/RJ, CEP 24000-000" in team


def test_copy_stops_once_the_pages_are_on(app, monkeypatch):
    make_master(app)
    master = login(app, "admin")
    monkeypatch.setenv("COF_DATABASE_URL", "postgresql://origem/cof")
    with app.app_context():
        cof_publico.ligar(True)
    msg = master.post("/v2/configuracoes/dados/cof/copiar", follow_redirects=True).get_data(as_text=True)
    assert "a cópia do envio-cof não roda mais" in msg


def test_form_rules():
    assert cof_formulario.cpf_valido("529.982.247-25") and not cof_formulario.cpf_valido("111.111.111-11")
    e = {"secoes": [{"id": "s", "perguntas": [
        {"id": "a", "titulo": "CPF", "tipo": "cpf", "obrigatoria": True},
        {"id": "b", "titulo": "Fone", "tipo": "telefone", "obrigatoria": False},
        {"id": "c", "titulo": "Áreas", "tipo": "caixas_selecao", "obrigatoria": True, "opcoes": ["X", "Y", "Z"]},
        {"id": "d", "titulo": "Quando", "tipo": "data", "obrigatoria": False}]}]}
    respostas, erros = cof_formulario.validar(e, {"a": "529.982.247-25", "b": "(21) 9876", "c": ["Z", "X"],
                                                  "d": "2026-02-30"})
    assert respostas["a"] == "52998224725" and respostas["c"] == ["X", "Z"]
    assert erros == {"b": "Telefone inválido. Use DDD + número.", "d": "Data inválida."}
    assert cof_formulario.validar(e, {})[1] == {"a": "Resposta obrigatória.", "c": "Resposta obrigatória."}


def test_rate_limit(app):
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    c = app.test_client()
    codes = [c.post(f"/cof/{TOKEN}/confirmar", headers=IP).status_code for _ in range(11)]
    assert codes[:10] == [302] * 10 and codes[10] == 429
    assert c.post(f"/cof/{TOKEN}/confirmar", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 302  # outro IP


def test_candidate_pages_work_with_csrf_on_in_https(app):
    """Como em produção: HTTPS, proteção de formulários ligada e o navegador sem mandar o endereço de origem (as
    páginas pedem isso, para o link pessoal não vazar). Nos outros testes a proteção fica desligada."""
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    app.config["WTF_CSRF_ENABLED"] = True
    candidato = app.test_client()
    https = {"base_url": "https://localhost"}
    pagina = candidato.get(f"/cof/{TOKEN}", **https)
    assert pagina.headers["Referrer-Policy"] == "no-referrer"
    assert candidato.post(f"/cof/{TOKEN}/aberto", **https).status_code == 200
    confirmar = candidato.post(f"/cof/{TOKEN}/confirmar", **https)
    assert confirmar.status_code == 302 and _envio(app).confirmado_em and _envio(app).aberto_em
    assert candidato.post(f"/qualificacao/{TOKEN_FORM}/aberto", **https).status_code == 200
    # chegam na regra da página (dados faltando, link inexistente), não na recusa da proteção
    for rota in (f"/qualificacao/{TOKEN_FORM}", "/c/AAAAAAAAAAAA"):
        assert b"Bad Request" not in candidato.post(rota, data={}, **https).data
    respostas = {"formulario_id": "00000000-0000-0000-0000-0000000000f1", "q-p1": "Sim", "q-p2": "Padaria",
                 "q-p5": "1990-05-04", "q-p4-logradouro": "Rua A", "q-p4-numero": "10", "q-p4-bairro": "Centro",
                 "q-p4-cidade": "Niterói", "q-p4-uf": "RJ", "q-p4-cep": "24000-000", "aceite": "1"}
    assert candidato.post(f"/qualificacao/{TOKEN_FORM}", data=respostas, **https).status_code == 302
    assert _envio(app).qualificacao_preenchida_em
    # o resto do sistema continua protegido
    assert candidato.post("/login", data={"username": "admin", "password": "senha123"}, **https).status_code == 400

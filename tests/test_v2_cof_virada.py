"""Virada do envio de COF (fase 5): lista do que conferir, cópia final do envio-cof antes de ligar e o desfazer."""

import json

from app.models import AppSetting, db
from app.v2 import cof_arquivos, cof_copia, cof_publico, cof_views
from app.v2.cof_models import V2CofFormulario, V2CofModelo

from .conftest import login
from .test_v2 import add_user, make_master

URL = "/v2/configuracoes/dados/cof/virada"
OK = {"ok": True, "problems": [], "tables": [], "people": [], "when": "2026-12-21T18:00:00"}


def _pronto(app, monkeypatch, copia=OK, com_modelos=True, tipos=("home_office", "sala_comercial")):
    monkeypatch.setenv(cof_copia.ENV, "postgresql://envio-cof")
    monkeypatch.setattr(cof_arquivos, "configured", lambda *_: True)
    chamadas = []

    def copiar(url=None, user_id=None):
        chamadas.append(user_id)
        if com_modelos:  # os modelos e o formulário chegam com a cópia
            with app.app_context():
                for i, tipo in enumerate(tipos):
                    db.session.add(V2CofModelo(id=f"00000000-0000-0000-0000-0000000000a{i}", tipo=tipo, versao=1,
                                               r2_key=f"modelos/{tipo}.pdf", atual=True))
                db.session.add(V2CofFormulario(versao=1, estrutura=json.dumps({"secoes": []}), atual=True))
                db.session.commit()
        return copia

    monkeypatch.setattr(cof_copia, "copy", copiar)
    with app.app_context():
        cof_copia.save_report({**OK, "files": {"when": "2026-12-21T17:00:00", "checked": 10, "total": 10,
                                               "missing_count": 0, "missing": []}}, None)
    return chamadas


def test_quadro_e_regras(app, monkeypatch):
    add_user(app, "closer", pd_role="closer")
    make_master(app)
    admin = login(app, "admin")
    tela = admin.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert "Fazer a cópia final e ligar" in tela and "Banco do envio-cof configurado" in tela
    assert admin.post(URL, data={"acao": "ligar", "confirmo": "1"}, follow_redirects=True).status_code == 200
    with app.app_context():
        assert not cof_publico.ligado()  # faltam banco, R2 e arquivos conferidos

    chamadas = _pronto(app, monkeypatch)
    sem_confirmar = admin.post(URL, data={"acao": "ligar"}, follow_redirects=True).get_data(as_text=True)
    assert "Confirme que ninguém está mais enviando" in sem_confirmar and chamadas == []
    closer = login(app, "closer")
    assert closer.post(URL, data={"acao": "ligar", "confirmo": "1"}).status_code in (302, 403, 404)
    assert "Fazer a cópia final" not in closer.get("/v2/configuracoes/dados").get_data(as_text=True)
    with app.app_context():
        assert not cof_publico.ligado()


def test_copia_com_diferenca_nao_liga(app, monkeypatch):
    make_master(app)
    _pronto(app, monkeypatch, copia={**OK, "ok": False, "problems": ["Envios: 3 lá, 2 aqui"]})
    r = login(app, "admin").post(URL, data={"acao": "ligar", "confirmo": "1"}, follow_redirects=True)
    assert "achou 1 diferença(s), então nada foi ligado" in r.get_data(as_text=True)
    with app.app_context():
        assert not cof_publico.ligado()


def test_sem_modelos_depois_da_copia_nao_liga(app, monkeypatch):
    make_master(app)
    _pronto(app, monkeypatch, com_modelos=False)
    r = login(app, "admin").post(URL, data={"acao": "ligar", "confirmo": "1"}, follow_redirects=True)
    assert "ainda falta item obrigatório" in r.get_data(as_text=True)
    with app.app_context():
        assert not cof_publico.ligado()


def test_um_tipo_de_modelo_basta(app, monkeypatch):
    # o envio-cof pode estar só com Home Office: o outro tipo é recomendação, não trava a virada
    make_master(app)
    _pronto(app, monkeypatch, tipos=("home_office",))
    admin = login(app, "admin")
    r = admin.post(URL, data={"acao": "ligar", "confirmo": "1"}, follow_redirects=True).get_data(as_text=True)
    assert "Virada feita" in r
    with app.app_context():
        assert cof_publico.ligado()
        itens = {i["titulo"]: i for i in cof_views.virada()["itens"]}
        assert itens["Modelo de COF em uso"]["ok"]
        dois = itens["Modelo de COF para os dois tipos"]
        assert not dois["ok"] and not dois["obrigatorio"] and "falta" in dois["detalhe"]


def test_ligar_e_desligar(app, monkeypatch):
    make_master(app)
    chamadas = _pronto(app, monkeypatch)
    admin = login(app, "admin")
    r = admin.post(URL, data={"acao": "ligar", "confirmo": "1"}, follow_redirects=True).get_data(as_text=True)
    assert "Virada feita" in r and "Ligado no BestPipe" in r and "Desligar e voltar ao envio-cof" in r
    assert len(chamadas) == 1  # a cópia final rodou uma vez
    with app.app_context():
        assert cof_publico.ligado() and AppSetting.get("cof.virada_em") and AppSetting.get("cof.virada_por")
    # depois da virada, a cópia do envio-cof não roda mais
    copia = admin.post("/v2/configuracoes/dados/cof/copiar", follow_redirects=True).get_data(as_text=True)
    assert "a cópia do envio-cof não roda mais" in copia and len(chamadas) == 1

    admin.post(URL, data={"acao": "desligar"})
    with app.app_context():
        assert not cof_publico.ligado()


def test_enderecos_antigos_do_envio_cof(app):
    add_user(app, "closer", pd_role="closer")
    closer = login(app, "closer")
    casos = {
        "/mobile?nome=Ana&modelo=home_office": "/v2/cof/nova?nome=Ana&modelo=home_office",
        "/rapido": "/v2/cof/nova", "/envios": "/v2/cof/", "/envios/abc": "/v2/cof/envios/abc",
        "/envios/abc/qualificacao": "/v2/cof/envios/abc/respostas", "/contratos": "/v2/cof/contratos",
        "/contratos/novo?envio=abc": "/v2/cof/contratos/novo?envio=abc", "/aditivos/novo": "/v2/cof/aditivos/novo",
        "/modelos": "/v2/cof/modelos", "/mensagens": "/v2/cof/mensagens", "/formulario": "/v2/cof/formulario",
        "/minha-conta": "/v2/conta", "/api/cof/" + "t" * 43 + "/pdf": "/cof/" + "t" * 43 + "/pdf",
        "/api/envios/abc/pdf": "/v2/cof/envios/abc/pdf", "/api/envios/abc/qualificacao/pdf":
        "/v2/cof/envios/abc/respostas/pdf", "/api/contratos/x1/pdf": "/v2/cof/contratos/x1/pdf",
        "/api/aditivos/x1/pdf": "/v2/cof/aditivos/x1/pdf",
    }
    for antigo, novo in casos.items():
        r = closer.get(antigo)
        assert r.status_code == 302 and r.headers["Location"].endswith(novo), antigo
    assert closer.get("/api/outra/x1/pdf").status_code == 404


def test_endereco_dos_links(app):
    from app.v2 import cof_envio
    from app.v2.cof_models import V2CofEnvio

    make_master(app)
    admin = login(app, "admin")
    ruim = admin.post("/v2/configuracoes/dados/cof/endereco", data={"endereco": "cof.bestfranquias.com.br/x"},
                      follow_redirects=True).get_data(as_text=True)
    assert "Use só o endereço, começando com https://" in ruim
    admin.post("/v2/configuracoes/dados/cof/endereco", data={"endereco": "https://COF.bestfranquias.com.br/"})
    with app.test_request_context("/", base_url="https://sist-bestpipe.vercel.app"):
        e = V2CofEnvio(token="t" * 43, token_qualificacao="a" * 64)
        assert cof_envio.link(e) == "https://cof.bestfranquias.com.br/cof/" + "t" * 43
        assert cof_envio.link_formulario(e) == "https://cof.bestfranquias.com.br/qualificacao/" + "a" * 64
    admin.post("/v2/configuracoes/dados/cof/endereco", data={"endereco": ""})
    with app.test_request_context("/", base_url="https://sist-bestpipe.vercel.app"):
        assert cof_envio.link(V2CofEnvio(token="t" * 43)) == "https://sist-bestpipe.vercel.app/cof/" + "t" * 43
    assert 'name="endereco"' in admin.get("/v2/configuracoes/dados").get_data(as_text=True)


def test_quem_ficou_sem_login_depois_da_virada(app, monkeypatch):
    from app.models import User
    from app.v2.cof_models import V2CofPessoa

    make_master(app)
    _pronto(app, monkeypatch)
    with app.app_context():
        db.session.add_all([V2CofPessoa(id="p-bia", email="Bia@best.com", nome="Bia", papel="master"),
                            V2CofPessoa(id="p-caio", email="caio@best.com", nome="Caio"),
                            V2CofPessoa(id="p-saiu", email="saiu@best.com", nome="Saiu", ativo=False)])
        db.session.commit()
    admin = login(app, "admin")
    admin.post(URL, data={"acao": "ligar", "confirmo": "1"})
    tela = admin.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert "Sem login no BestPipe: 2" in tela and "Bia@best.com, era master no envio-cof" in tela
    assert "caio@best.com" in tela and "saiu@best.com" not in tela  # desativada no envio-cof não conta
    add_user(app, "caio")
    with app.app_context():
        User.query.filter_by(username="caio").one().email = "CAIO@best.com"
        db.session.commit()
        assert [p["email"] for p in cof_views.sem_login_agora()] == ["Bia@best.com"]

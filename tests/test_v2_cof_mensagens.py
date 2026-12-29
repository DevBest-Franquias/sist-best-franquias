"""Mensagens padrão do envio de COF: regras de edição, prévia, variáveis personalizadas e o botão Copiar e-mail.
Todos do time veem a tela; só o admin master edita, e só depois da virada."""

import re

from app.models import AppSetting, db
from app.v2 import cof_mensagens as m
from app.v2 import cof_publico, cof_views
from app.v2.cof_models import V2CofEnvio, V2CofMensagem, V2CofModelo, V2CofVariavel

from .conftest import login
from .test_v2 import add_user, make_master
from .test_v2_cof_contratos import ENVIO_ID, _seed


def test_problemas_na_mensagem():
    iniciais = [v["nome"] for v in m.VARIAVEIS_INICIAIS]
    assert m.problemas_na_mensagem("whatsapp_cof", m.ORIGINAIS["whatsapp_cof"]["texto"], None, iniciais) == []
    assert m.problemas_na_mensagem("email_cof", m.ORIGINAIS["email_cof"]["texto"],
                                   m.ORIGINAIS["email_cof"]["assunto"], iniciais) == []
    sem_link = m.problemas_na_mensagem("whatsapp_cof", "Olá {primeiro_nome}", None, [])
    assert any("{link}" in p for p in sem_link)
    estranha = m.problemas_na_mensagem("whatsapp_qualificacao", "{link} {modelo} {extra}", None, ["extra"])
    assert estranha == ["Variável não reconhecida: {modelo}."]  # {modelo} não existe na do formulário
    assunto = m.problemas_na_mensagem("email_cof", "{link}", "Oi {nome_completo}, {link}", [])
    assert assunto == ["O assunto só aceita as variáveis {primeiro_nome} e {nome_completo}."]
    assert m.problemas_na_mensagem("email_cof", "{link}", "Oi {nome_completo}", []) == []
    assert m.problemas_na_mensagem("email_cof", "{link}", " ", []) == ["O assunto do e-mail não pode ficar vazio."]
    assert m.problemas_na_mensagem("whatsapp_cof", "  ", None, []) == ["A mensagem não pode ficar vazia."]


def test_variavel_regras():
    assert m.normalizar_nome_variavel(" Instagram Loja ") == "instagram_loja"
    assert m.problemas_na_variavel({"nome": "loja", "texto": "@loja", "url": "https://x.com/loja"}) == []
    assert m.problemas_na_variavel({"nome": "link", "texto": "a"}) == [
        "{link} já é uma variável do sistema. Escolha outro nome."]
    assert m.problemas_na_variavel({"nome": "loja", "texto": "a"}, ["loja"]) == ["Já existe a variável {loja}."]
    assert len(m.problemas_na_variavel({"nome": "1x", "texto": "{a}", "url": "ftp://x"})) == 3


def test_email_montado(app):
    texto, html = m.montar_email("Olá, Ana!\n\nAcesse: https://exemplo.com/cof.\nVeja [o site](https://best.com) <b>")
    assert texto == "Olá, Ana!\n\nAcesse: exemplo.com (https://exemplo.com/cof).\nVeja o site (https://best.com) <b>"
    # o visual vai em cada linha e a linha em branco é de verdade: Outlook e Gmail não preservam o resto
    linhas = re.findall(r"<div style=\"margin:0;font-family:Arial[^\"]*\">(.*?)</div>", html)
    sem_estilo = [re.sub(r' style="[^"]*"', "", l) for l in linhas]
    assert sem_estilo == ["Olá, Ana!", "<br>",
                          'Acesse: <a href="https://exemplo.com/cof">exemplo.com</a>.',
                          'Veja <a href="https://best.com">o site</a> &lt;b&gt;']
    assert html.count("<a ") == html.count("text-decoration:underline") and "<p" not in html
    with app.app_context():
        e = m.email_cof("Paula Lima Souza", "https://l/cof/x", "Home Office", None, personalizadas=[])
    assert e["assunto"] == "Sua Circular de Oferta de Franquia (COF) | Paula Lima Souza | Best Franquias"
    assert "Olá, Paula! Tudo bem?" in e["texto"] and "modelo Home Office" in e["texto"]
    assert "Formulário de Qualificação" not in e["texto"]  # sem o link do formulário, o parágrafo sai
    assert re.search(r'<a href="https://l/cof/x"[^>]*>Acessar a minha COF</a>', e["html"]) and "—" not in e["texto"]


def test_tela_e_previa_antes_da_virada(app):
    add_user(app, "closer", pd_role="closer")
    closer = login(app, "closer")
    tela = closer.get("/v2/cof/mensagens").get_data(as_text=True)
    assert "Mensagens padrão do envio de COF" in tela and "Só consulta por enquanto" in tela
    assert "Salvar mensagem" not in tela and "Criar variável" not in tela and "{instagram_ceo}" in tela
    # 2.0.0-alfa.41: as mensagens padrão da COF são uma aba de Mensagens (no menu do Comercial), fora da tela do COF
    assert '/v2/cof/mensagens"' not in closer.get("/v2/cof/").get_data(as_text=True).split("</nav>")[1]
    assert 'aria-selected="true" href="/v2/cof/mensagens"' in tela and 'href="/v2/crm/mensagens"' in tela
    assert 'is-active" href="/v2/crm/mensagens"' in tela  # o menu acende Mensagens
    whats = closer.get("/v2/crm/mensagens").get_data(as_text=True)
    assert 'aria-selected="true" href="/v2/crm/mensagens"' in whats and 'href="/v2/cof/mensagens"' in whats

    previa = closer.post("/v2/cof/mensagens/previa", json={"chave": "whatsapp_cof", "texto": "Oi {primeiro_nome}"})
    assert previa.json["texto"] == "Oi Maria" and any("{link}" in p for p in previa.json["problemas"])
    email = closer.post("/v2/cof/mensagens/previa",
                        json={"chave": "email_cof", "texto": "{link}\n\n{instagram_ceo}", "assunto": "Oi"}).json
    assert email["problemas"] == [] and email["assunto"] == "Oi"
    assert re.search(r'<a href="https://www.instagram.com/samyr_castro/"[^>]*>@samyr_castro</a>', email["html"])
    assert closer.post("/v2/cof/mensagens/previa", json={"chave": "x"}).status_code == 400

    make_master(app)
    admin = login(app, "admin")
    assert "Salvar mensagem" not in admin.get("/v2/cof/mensagens").get_data(as_text=True)
    assert admin.post("/v2/cof/mensagens/whatsapp_cof", data={"texto": "{link}"}).status_code in (302, 403)
    assert admin.post("/v2/cof/mensagens/variaveis", data={"acao": "criar", "nome": "loja", "texto": "a"}
                      ).status_code in (302, 403)
    with app.app_context():
        assert V2CofMensagem.query.count() == 0 and V2CofVariavel.query.count() == 0


def test_editar_depois_da_virada(app):
    add_user(app, "closer", pd_role="closer")
    make_master(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    assert "Salvar mensagem" not in closer.get("/v2/cof/mensagens").get_data(as_text=True)
    assert closer.post("/v2/cof/mensagens/whatsapp_cof", data={"texto": "{link}"}).status_code in (302, 403)

    admin = login(app, "admin")
    tela = admin.get("/v2/cof/mensagens").get_data(as_text=True)
    assert "Salvar mensagem" in tela and "Criar variável" in tela and "Usando o texto original" in tela

    ruim = admin.post("/v2/cof/mensagens/whatsapp_cof", data={"texto": "Oi"}, follow_redirects=True)
    assert "precisa ter a variável {link}" in ruim.get_data(as_text=True)
    ok = admin.post("/v2/cof/mensagens/whatsapp_cof", data={"texto": "Oi {primeiro_nome}: {link} {instagram_ceo}"},
                    follow_redirects=True).get_data(as_text=True)
    assert "WhatsApp da COF salva" in ok and "Última alteração em" in ok
    admin.post("/v2/cof/mensagens/email_cof", data={"texto": "Link: {link}", "assunto": "COF nova"})
    with app.app_context():
        assert m.atual("whatsapp_cof")["texto"] == "Oi {primeiro_nome}: {link} {instagram_ceo}"
        assert m.atual("email_cof") == {"texto": "Link: {link}", "assunto": "COF nova"}
        assert m.atual("whatsapp_qualificacao") == m.ORIGINAIS["whatsapp_qualificacao"]

    # variáveis: as iniciais viram linhas na primeira edição; em uso não pode excluir
    nova = admin.post("/v2/cof/mensagens/variaveis", data={"acao": "criar", "nome": "Loja Centro", "texto": "@loja",
                                                           "url": "https://exemplo.com/loja"}, follow_redirects=True)
    assert "{loja_centro}" in nova.get_data(as_text=True)
    with app.app_context():
        assert AppSetting.get("cof.variaveis_editadas") == "sim"
        assert sorted(v["nome"] for v in m.variaveis()) == ["instagram_be_smart", "instagram_ceo",
                                                            "instagram_investsmart", "loja_centro"]
    dup = admin.post("/v2/cof/mensagens/variaveis", data={"acao": "criar", "nome": "loja_centro", "texto": "x"},
                     follow_redirects=True)
    assert "Já existe a variável {loja_centro}" in dup.get_data(as_text=True)
    admin.post("/v2/cof/mensagens/variaveis", data={"acao": "atualizar", "nome": "loja_centro", "texto": "@centro",
                                                    "url": ""})
    em_uso = admin.post("/v2/cof/mensagens/variaveis", data={"acao": "excluir", "nome": "instagram_ceo"},
                        follow_redirects=True)
    assert "está em uso em" in em_uso.get_data(as_text=True)
    admin.post("/v2/cof/mensagens/variaveis", data={"acao": "excluir", "nome": "instagram_be_smart"})
    with app.app_context():
        nomes = {v["nome"]: v for v in m.variaveis()}
        assert "instagram_be_smart" not in nomes and "instagram_ceo" in nomes
        assert nomes["loja_centro"]["texto"] == "@centro" and not nomes["loja_centro"]["url"]
    # todas excluídas não voltam as iniciais
    admin.post("/v2/cof/mensagens/whatsapp_cof", data={"texto": "{link}"})
    for nome in ("instagram_ceo", "instagram_investsmart", "loja_centro"):
        admin.post("/v2/cof/mensagens/variaveis", data={"acao": "excluir", "nome": nome})
    with app.app_context():
        assert m.variaveis() == []


def test_email_do_envio(app):
    _seed(app)  # formulário de qualificação já preenchido
    with app.app_context():
        cof_publico.ligar(True)
    with app.test_request_context():
        envio = db.session.get(V2CofEnvio, ENVIO_ID)
        html = cof_views._email(envio, db.session.get(V2CofModelo, envio.modelo_cof_id), True)["html"]
    assert "Olá, Paula! Tudo bem?" in html and "modelo Home Office" in html
    assert "Formulário de Qualificação" not in html  # já preenchido: o e-mail não pede de novo


def test_email_so_com_links_atras_de_texto(app):
    """Nenhum endereço escrito no corpo: nem no texto original, nem num texto já editado."""
    def links(html):
        assert "http" not in re.sub(r"<[^>]+>", "", html) and "{link" not in html
        return {t: u for u, t in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', html)}

    cof, form = "https://l/cof/x", "https://l/qualificacao/y"
    with app.app_context():
        original = links(m.email_cof("Paula Souza", cof, "Home Office", form)["html"])
        assert original["Acessar a minha COF"] == cof
        assert original["Formulário de Qualificação do Franqueado"] == form
        assert original["Apresentação da Best Franquias"] == m.APRESENTACAO_BEST
        assert {"www.bestfranquias.com.br", "@franquiasbest", "@be.smart.is", "@samyr_castro"} <= set(original)
        editado = {"texto": "[Abrir a COF]({link})\n[Preencher]({link_formulario})\n[Insta]({instagram_ceo})\n"
                            "www.exemplo.com.br e https://www.outro.com/a/b?c=1.", "assunto": "Oi"}
        e = links(m.email_cof("Paula Souza", cof, None, form, editado)["html"])
        assert e == {"Abrir a COF": cof, "Preencher": form, "Insta": "https://www.instagram.com/samyr_castro/",
                     "www.exemplo.com.br": "https://www.exemplo.com.br", "outro.com": "https://www.outro.com/a/b?c=1"}
        # o nome do candidato não vira link
        nome = m.email_cof("[Clique](https://mal.com) www.mal.com", cof, None, None, {"texto": "{nome_completo} {link}"})
        assert nome["html"].count("<a ") == 1
        # no WhatsApp o endereço continua escrito
        assert cof in m.aplicar(m.ORIGINAIS["whatsapp_cof"]["texto"], "Paula", cof, None, form)
        # assinatura só no envio pelo sistema, depois da despedida
        fim = m.email_cof("Paula Souza", cof, None, None, assinatura="Ana Lima")["texto"]
        assert fim.endswith("Atenciosamente,\nAna Lima\nBest Franquias")
        assert not m.email_cof("P S", cof, None, None, {"texto": "{link}\nEquipe"}, assinatura="Ana")["texto"].endswith("Franquias")

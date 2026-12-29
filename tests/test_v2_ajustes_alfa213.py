"""2.0.0-alfa.213: Estado civil do formulário de qualificação vira lista suspensa, com as opções que o contrato aceita, e
Nacionalidade vira lista com Outros para escrever. O endereço começa
pelo CEP, que preenche o resto."""

import json
import urllib.error

from app.models import db
from app.v2 import cof_contratos_core as core
from app.v2 import cep, cof_formulario, cof_publico
from app.v2.cof_formulario_editor import validar_estrutura
from app.v2.cof_models import V2CofFormulario
from app.v2.migrations import _listas_do_formulario

from .test_v2_cof_publico import TOKEN_FORM, _seed

TODAS = ["Solteiro(a)", "Casado(a)", "Em união estável", "Separado(a) judicialmente", "Divorciado(a)", "Viúvo(a)"]


def _publicar(opcoes, tipo="escolha_unica", pid="p_9", titulo="Estado civil"):
    V2CofFormulario.query.update({"atual": False})
    form = {"titulo": "Formulário", "descricao": "", "mensagemFinal": "", "secoes": [{"id": "s1", "titulo": "Você", "perguntas": [
        {"id": pid, "titulo": titulo, "tipo": tipo, "obrigatoria": True, "opcoes": opcoes},
        {"id": "p_10", "titulo": "Nome do cônjuge", "tipo": "texto_curto", "obrigatoria": True,
         "condicao": {"perguntaId": pid, "opcao": "Casado(a)"}}]}]}
    versao = (db.session.query(db.func.max(V2CofFormulario.versao)).scalar() or 0) + 1
    db.session.add(V2CofFormulario(versao=versao, atual=True, estrutura=json.dumps(form)))
    db.session.commit()
    with db.engine.begin() as conn:
        _listas_do_formulario(conn)
    db.session.expire_all()
    return versao, V2CofFormulario.query.filter_by(atual=True).one()


def test_listas_do_formulario_vira_lista_com_todas_as_opcoes(app):
    _seed(app)
    with app.app_context():
        antes, novo = _publicar(["Solteiro(a)", "Casado(a)", "Divorciado(a)", "Viúvo(a)"])
        estrutura = novo.estrutura_dict
        civil, conjuge = estrutura["secoes"][0]["perguntas"]
        assert novo.versao == antes + 1 and (civil["tipo"], civil["opcoes"]) == ("lista_suspensa", TODAS)
        assert conjuge["condicao"]["opcao"] in civil["opcoes"] and validar_estrutura(estrutura) == estrutura
        cof_publico.ligar(True)
        velho = V2CofFormulario.query.filter_by(versao=antes).one()  # as respostas dadas nela seguem ligadas a ela
        assert velho.estrutura_dict["secoes"][0]["perguntas"][0]["tipo"] == "escolha_unica"
    page = app.test_client().get(f"/qualificacao/{TOKEN_FORM}").get_data(as_text=True)
    assert '<option value="">Selecione</option><option>Solteiro(a)</option>' in page and "<option>Em união estável</option>" in page


def test_opcoes_que_ja_existiam_ficam_com_o_mesmo_texto(app):
    with app.app_context():
        _antes, novo = _publicar(["Casado (a)", "Separado(a)", "Outro"], pid="estado_civil", titulo="Qual o seu estado civil?")
        assert novo.estrutura_dict["secoes"][0]["perguntas"][0]["opcoes"] == [
            "Solteiro(a)", "Casado (a)", "Em união estável", "Separado(a)", "Divorciado(a)", "Viúvo(a)", "Outro"]
        antes, novo = _publicar(["Sim", "Não"], titulo="Tem sócio?")
        assert novo.versao == antes  # sem a pergunta, nada muda


def test_contrato_reconhece_todas(app):
    campo = {"chave": "estado_civil_contrato", "opcoes": core.OPCOES_ESTADO_CIVIL, "livre": False}
    for opcao in TODAS:
        for feminino in (True, False):
            assert core.valor_nas_opcoes(opcao, campo, feminino) in core.OPCOES_ESTADO_CIVIL


def test_nacionalidade_com_outros(app):
    with app.app_context():
        form = {"titulo": "Formulário", "descricao": "", "mensagemFinal": "", "secoes": [{"id": "s1", "titulo": "Você", "perguntas": [
            {"id": "nacionalidade", "titulo": "Nacionalidade", "tipo": "texto_curto", "obrigatoria": True},
            {"id": "rg", "titulo": "RG", "tipo": "texto_curto", "obrigatoria": False}]}]}
        db.session.add(V2CofFormulario(versao=5, atual=True, estrutura=json.dumps(form)))
        db.session.commit()
        for _again in range(2):  # a pergunta de escrever não se repete
            with db.engine.begin() as conn:
                _listas_do_formulario(conn)
        db.session.expire_all()
        novo = V2CofFormulario.query.filter_by(atual=True).one()
        e = novo.estrutura_dict
        lista, outra, rg = e["secoes"][0]["perguntas"]
        assert novo.versao == 6 and validar_estrutura(e) == e and rg["id"] == "rg"
        assert (lista["tipo"], lista["opcoes"], outra["obrigatoria"]) == ("lista_suspensa", ["Brasileiro", "Brasileira", "Outros"], True)
    validar = lambda **r: cof_formulario.validar(e, r)  # noqa: E731
    assert validar(nacionalidade="Brasileira", nacionalidade_outra="x") == ({"nacionalidade": "Brasileira"}, {})
    assert list(validar(nacionalidade="Outros")[1]) == ["nacionalidade_outra"]
    for respostas, esperado in (({"nacionalidade": "Brasileira"}, "Brasileira"), ({"nacionalidade": "Outros"}, ""),
                                ({"nacionalidade": "Outros", "nacionalidade_outra": "Portuguesa"}, "Portuguesa")):
        assert core.valor_inicial("nacionalidade_contrato", {"respostas": respostas})[0] == esperado


def test_dependentes_em_lista(app):
    opcoes = ["Nenhum", "1", "2", "3", "4", "5", "6 ou +"]
    with app.app_context():
        antes, novo = _publicar(opcoes, titulo="Número de dependentes")
        pergunta = novo.estrutura_dict["secoes"][0]["perguntas"][0]
        assert novo.versao == antes + 1 and pergunta["obrigatoria"] is True
        assert (pergunta["titulo"], pergunta["tipo"], pergunta["opcoes"]) == ("Número de dependentes/filhos", "lista_suspensa", opcoes)


def test_cep_primeiro_na_tela():
    assert [x["chave"] for x in cof_formulario.PARTES_ENDERECO][:2] == ["cep", "logradouro"]


def test_endereco_pelo_cep(app, monkeypatch):
    pedidos, respostas = [], {}

    def ler(url):
        pedidos.append(url)
        resposta = respostas["viacep" if "viacep" in url else "brasilapi"]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(cep, "_ler", ler)
    cep._guardados.clear()
    cof_publico._janelas.clear()
    client, rua = app.test_client(), {"logradouro": "Rua da Conceição", "bairro": "Centro", "cidade": "Niterói", "uf": "RJ"}
    with app.app_context():
        assert client.get("/qualificacao/cep/24020000").status_code == 404 and not pedidos  # páginas desligadas
        cof_publico.ligar(True)
    respostas["viacep"] = {"logradouro": "Rua da Conceição", "bairro": "Centro", "localidade": "Niterói", "uf": "RJ", "ibge": "1"}
    assert client.get("/qualificacao/cep/24020000").get_json() == {"endereco": rua}
    client.get("/qualificacao/cep/24020000")
    assert pedidos == ["https://viacep.com.br/ws/24020000/json/"]  # o mesmo CEP não é pedido de novo
    respostas["viacep"] = None
    assert client.get("/qualificacao/cep/99999999").status_code == 404
    respostas["viacep"] = urllib.error.URLError("fora do ar")
    respostas["brasilapi"] = {"street": "Rua da Conceição", "neighborhood": "Centro", "city": "Niterói", "state": "RJ"}
    assert client.get("/qualificacao/cep/24020001").get_json() == {"endereco": rua}
    respostas["brasilapi"] = TimeoutError()
    assert client.get("/qualificacao/cep/24020002").status_code == 503
    assert client.get("/qualificacao/cep/2402-000").status_code == 404
    while (limite := client.get("/qualificacao/cep/24020000")).status_code == 200:
        pass
    assert limite.status_code == 429


def test_tempo_na_cidade_e_curso_de_graduacao(app):
    tempos = ["Menos de 1 ano", "De 1 a 3 anos", "Nasci na cidade"]
    with app.app_context():
        form = {"titulo": "Formulário", "descricao": "", "mensagemFinal": "", "secoes": [{"id": "s1", "titulo": "Você", "perguntas": [
            {"id": "p_1", "titulo": "Tempo que reside na cidade", "tipo": "escolha_unica", "obrigatoria": True, "opcoes": tempos},
            {"id": "p_2", "titulo": "Tem formação superior?", "tipo": "escolha_unica", "obrigatoria": True, "opcoes": ["Sim", "Não"]},
            {"id": "p_3", "titulo": "Se sim, qual curso e ano de graduação?", "tipo": "texto_curto", "obrigatoria": False}]}]}
        db.session.add(V2CofFormulario(versao=5, atual=True, estrutura=json.dumps(form)))
        db.session.commit()
        with db.engine.begin() as conn:
            _listas_do_formulario(conn)
        db.session.expire_all()
        e = V2CofFormulario.query.filter_by(atual=True).one().estrutura_dict
    tempo, superior, curso = e["secoes"][0]["perguntas"]
    assert validar_estrutura(e) == e and (tempo["tipo"], tempo["opcoes"]) == ("lista_suspensa", tempos)
    assert superior["tipo"] == "escolha_unica" and curso["titulo"] == "Se sim, qual curso de graduação?"
    base = {"p_1": tempos[0]}
    assert list(cof_formulario.validar(e, {**base, "p_2": "Sim"})[1]) == ["p_3"]
    assert cof_formulario.validar(e, {**base, "p_2": "Não"})[1] == {}
    assert cof_formulario.validar(e, {**base, "p_2": "Sim", "p_3": "Direito"})[0]["p_3"] == "Direito"

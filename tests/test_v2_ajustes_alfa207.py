"""2.0.0-alfa.207: tempo de preenchimento do formulário de qualificação, por etapa, e botões Enviar e Copiar na ficha."""

import json
from datetime import timedelta

import pytest

from app.models import db, utcnow
from app.v2 import cof_publico, cof_telas
from app.v2.cof_models import V2CofEnvio, V2CofFormulario, V2CofResposta

from .conftest import login
from .test_v2_ajustes_alfa170 import _ficha, _secoes
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)
from .test_v2_cof_publico import IP, TOKEN_FORM, _envio, _seed, _sem_limite_anterior  # noqa: F401 (fixture)

BASE = {"formulario_id": "00000000-0000-0000-0000-0000000000f1", "q-p1": "Sim", "q-p2": "Padaria", "q-p5": "1990-05-04",
        "q-p4-logradouro": "Rua A", "q-p4-numero": "10", "q-p4-bairro": "Centro", "q-p4-cidade": "Niterói", "q-p4-uf": "RJ",
        "q-p4-cep": "24000-000", "aceite": "1"}


@pytest.mark.parametrize("seconds,text", [(0, "0 s"), (45, "45 s"), (60, "1 min"), (750, "12 min 30 s"), (3600, "1 h"),
                                          (3930, "1 h 5 min"), (86400, "1 dia"), (183600, "2 dias e 3 h")])
def test_texto_do_tempo(seconds, text):
    assert cof_telas.tempo(seconds) == text


def _preenche(app, raw, opened=600):
    """Candidato envia com a medição do navegador; opened: há quantos segundos abriu o link."""
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
        etapas = len(json.loads(V2CofFormulario.query.one().estrutura)["secoes"])
        if opened:
            V2CofEnvio.query.filter_by(token_qualificacao=TOKEN_FORM).one().qualificacao_aberta_em = utcnow() - timedelta(seconds=opened)
            db.session.commit()
    tempos = raw(etapas) if callable(raw) else raw
    assert app.test_client().post(f"/qualificacao/{TOKEN_FORM}", data={**BASE, "tempos": tempos}, headers=IP).status_code == 302
    with app.app_context():
        return etapas, V2CofResposta.query.one().tempos, cof_telas.tempo_formulario(_envio(app))


def test_guarda_o_tempo_de_cada_etapa(app):
    etapas, saved, view = _preenche(app, lambda n: json.dumps([10] + [120.4] * n))
    assert json.loads(saved) == [10] + [120] * etapas
    assert view["total"].startswith("10 min") and len(view["etapas"]) == etapas + 1
    assert view["etapas"][0] == {"nome": "Antes de começar", "tempo": "10 s", "parte": 8}
    assert view["etapas"][1]["nome"].startswith("1. ") and view["etapas"][1]["tempo"] == "2 min"
    assert view["fora"].startswith(cof_telas.tempo(600 - 10 - 120 * etapas).split(" min")[0])


@pytest.mark.parametrize("raw", ["", "x", "[1]", "{}", '["a"]', "null", "[-1, 2, 3]", "[true, 1, 1]"])
def test_medicao_ruim_nao_impede_o_envio(app, raw):
    _etapas, saved, view = _preenche(app, raw)
    assert saved is None and view["total"].startswith("10 min") and view["etapas"] == [] and view["fora"] is None


def test_sem_o_aviso_de_abertura_vale_o_medido(app):
    etapas, _saved, view = _preenche(app, lambda n: json.dumps([30] * (n + 1)), opened=None)
    assert view["total"] == cof_telas.tempo(30 * (etapas + 1)) and view["fora"] is None


def test_aberto_pelo_time_nao_conta(app):
    _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    login(app, "admin").post(f"/qualificacao/{TOKEN_FORM}/aberto", headers=IP)
    assert _envio(app).qualificacao_aberta_em is None
    app.test_client().post(f"/qualificacao/{TOKEN_FORM}/aberto", headers=IP)
    assert _envio(app).qualificacao_aberta_em is not None


def test_ficha_pendente_so_com_enviar_e_copiar(app, r2):  # noqa: F811
    url, _lead = _ficha(app, respostas=False)
    form = _secoes(login(app, "closer"), url)[1]
    assert "Enviar</button>" in form and "Copiar</button>" in form and "Tempo de preenchimento" in form
    assert "Link do formulário" not in form and "<span>Enviado</span>" not in form and "formulario-tempo" not in form
    assert form.count("/qualificacao/") == 1  # o endereço fica só no botão Copiar


def test_ficha_preenchida_mostra_o_tempo(app, r2):  # noqa: F811
    url, _lead = _ficha(app, respostas=True)
    with app.app_context():
        row = V2CofResposta.query.one()
        envio, form = db.session.get(V2CofEnvio, row.envio_id), db.session.get(V2CofFormulario, row.formulario_id)
        envio.qualificacao_preenchida_em = utcnow()
        envio.qualificacao_aberta_em = envio.qualificacao_preenchida_em - timedelta(minutes=25)
        form.estrutura = json.dumps({"secoes": [{"titulo": "Dados"}, {"titulo": "Investimento"}]})
        db.session.commit()
    client = login(app, "closer")
    page = client.get(url).get_data(as_text=True)
    assert "<small>25 min</small>" in page and "antes de o sistema medir" in page  # formulários de antes da medição
    with app.app_context():
        V2CofResposta.query.one().tempos = json.dumps([5, 60, 60])
        db.session.commit()
    window = client.get(url).get_data(as_text=True).split('id="formulario-tempo"')[1].split("</dialog>")[0]
    assert window.count("<b>1 min</b>") == 2 and "2. Investimento" in window and "Fora do formulário" in window and "antes de o sistema" not in window


def test_status_da_cof_segue_o_prazo():
    now = utcnow()
    assert cof_telas.situacao(None) == ("Envio pendente", "red")
    assert cof_telas.situacao(now - timedelta(days=9, hours=23)) == ("Aguardando 10 dias", "amber")
    assert cof_telas.situacao(now - timedelta(days=10)) == ("Prazo vencido", "green")

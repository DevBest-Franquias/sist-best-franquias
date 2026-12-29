"""Envio de COF no BestPipe, fase 2 (2.0.0-alfa.24): telas do time, só para consulta (lista com cards e filtros,
detalhe, respostas do formulário, PDFs pelo R2 e a COF na ficha do lead)."""

import json
from datetime import datetime, timedelta

from werkzeug.datastructures import MultiDict

from app.goals import now_br
from app.models import db
from app.v2 import cof_telas
from app.v2.cof_models import (V2CofAditivo, V2CofAditivoGerado, V2CofContrato, V2CofEnvio, V2CofEvento,
                               V2CofFormulario, V2CofModelo, V2CofModeloAditivo, V2CofModeloContrato, V2CofPessoa,
                               V2CofResposta)
from app.v2.models import V2Lead

from .conftest import login
from .test_v2 import add_user, make_master

ESTRUTURA = {"titulo": "Qualificação", "descricao": "", "mensagemFinal": "", "secoes": [
    {"id": "s1", "titulo": "Sobre você", "perguntas": [
        {"id": "p1", "titulo": "Já empreendeu?", "tipo": "escolha_unica", "obrigatoria": True, "opcoes": ["Sim", "Não"]},
        {"id": "p2", "titulo": "Qual negócio?", "tipo": "texto_curto", "obrigatoria": False,
         "condicao": {"perguntaId": "p1", "opcao": "Sim"}},
        {"id": "p3", "titulo": "Por que não?", "tipo": "texto_curto", "obrigatoria": False,
         "condicao": {"perguntaId": "p1", "opcao": "Não"}},
        {"id": "p4", "titulo": "Endereço", "tipo": "endereco", "obrigatoria": True},
        {"id": "p5", "titulo": "Nascimento", "tipo": "data", "obrigatoria": True},
    ]}]}


def _seed(app):
    utc = datetime.utcnow()
    with app.app_context():
        ana = V2CofPessoa(id="00000000-0000-0000-0000-00000000000a", email="ana@best.com", nome="Ana Closer")
        modelo = V2CofModelo(id="00000000-0000-0000-0000-0000000000a1", tipo="home_office", versao=3, r2_key="m.pdf",
                             atual=True)
        db.session.add_all([ana, modelo])
        db.session.flush()
        rows = [("Paula Lima", "paula@ex.com", "21987650000", utc - timedelta(days=15), utc - timedelta(days=12),
                 "convertida"),
                ("Bruno Souza", "bruno@ex.com", "11912345678", utc - timedelta(days=2), None, "em_andamento"),
                ("Carla Dias", "carla@ex.com", "31955554444", utc - timedelta(days=1), None, "cancelada")]
        for i, (nome, email, fone, sent, conf, neg) in enumerate(rows):
            db.session.add(V2CofEnvio(id=f"00000000-0000-0000-0000-0000000001{i:02d}", token=f"t{i}", nome_completo=nome,
                                      cpf="12345678909", id_cof=f"COF-{i}", email=email, telefone=fone,
                                      modelo_cof_id=modelo.id, pdf_r2_key=f"envios/{i}.pdf", pdf_sha256="ab" * 32,
                                      enviado_por=ana.id, enviado_em=sent, confirmado_em=conf,
                                      status="confirmado" if conf else "enviado", origem="painel",
                                      token_qualificacao=f"q{i}", negociacao=neg,
                                      qualificacao_preenchida_em=sent + timedelta(hours=1) if i == 0 else None))
        db.session.add(V2CofEnvio(id="00000000-0000-0000-0000-000000000199", token="tx", nome_completo="Excluído Zé",
                                  email="ze@ex.com", telefone="1", modelo_cof_id=modelo.id, pdf_r2_key="x",
                                  pdf_sha256="x", enviado_por=ana.id, enviado_em=utc, token_qualificacao="qx",
                                  excluido_em=utc))
        db.session.flush()
        paula = "00000000-0000-0000-0000-000000000100"
        db.session.add(V2CofEvento(envio_id=paula, tipo="confirmado", ip="200.1.1.1", criado_em=utc))
        form = V2CofFormulario(id="00000000-0000-0000-0000-0000000000f1", versao=2, estrutura=json.dumps(ESTRUTURA),
                               atual=True)
        db.session.add(form)
        db.session.flush()
        db.session.add(V2CofResposta(envio_id=paula, formulario_id=form.id, preenchido_em=utc, respostas=json.dumps(
            {"p1": "Sim", "p2": "Padaria", "p3": "não deveria aparecer", "p5": "1990-05-04",
             "p4": {"logradouro": "Rua A", "numero": "10", "bairro": "Centro", "cidade": "Niterói", "uf": "RJ",
                    "cep": "24000000"}})))
        mc = V2CofModeloContrato(id="00000000-0000-0000-0000-0000000000c1", tipo="home_office", versao=1, r2_key="mc")
        db.session.add(mc)
        db.session.flush()
        db.session.add(V2CofContrato(id="00000000-0000-0000-0000-0000000000c2", envio_id=paula, modelo_contrato_id=mc.id,
                                     nome_franqueado="Paula Lima", pdf_r2_key="contratos/c2.pdf", pdf_sha256="x",
                                     gerado_por=ana.id, gerado_em=utc))
        db.session.add(V2CofContrato(id="00000000-0000-0000-0000-0000000000c3", envio_id=paula, modelo_contrato_id=mc.id,
                                     nome_franqueado="Paula Lima", pdf_r2_key="contratos/c3.pdf", pdf_sha256="x",
                                     gerado_por=ana.id, gerado_em=utc, excluido_em=utc))
        ad = V2CofAditivo(id="00000000-0000-0000-0000-0000000000d1", nome="Aditivo de prazo")
        ma = V2CofModeloAditivo(id="00000000-0000-0000-0000-0000000000d2", aditivo_id=ad.id, versao=4, r2_key="ma")
        db.session.add(ad)
        db.session.flush()
        db.session.add(ma)
        db.session.flush()
        db.session.add(V2CofAditivoGerado(id="00000000-0000-0000-0000-0000000000d3", envio_id=paula,
                                          modelo_aditivo_id=ma.id, nome_franqueado="Paula Lima",
                                          pdf_r2_key="aditivos/d3.pdf", pdf_sha256="x", gerado_por=ana.id,
                                          gerado_em=utc))
        db.session.commit()
    return paula


def test_cof_list_detail_and_answers(app, monkeypatch):
    paula = _seed(app)
    make_master(app)
    master = login(app, "admin")
    assert "Trazer os dados" not in master.get("/v2/cof/").get_data(as_text=True)  # sem a origem configurada
    monkeypatch.setenv("COF_DATABASE_URL", "postgresql://origem/cof")
    page = master.get("/v2/cof/").get_data(as_text=True)
    assert "Só consulta por enquanto" in page and "Trazer os dados" in page
    # 2.0.0-alfa.46: sem título nem texto de explicação; busca na linha de cima e os filtros em grade, com nome
    assert "<h1>COFs enviadas</h1>" not in page and "Circular de Oferta de Franquia:" not in page
    assert 'form="cof-filtros"' in page and 'class="v2-cof-fgrid"' in page and "<span>Enviada entre</span>" in page
    assert "Paula Lima" in page and "Bruno Souza" in page and "Excluído Zé" not in page
    with app.app_context():
        r = cof_telas.resumo(cof_telas.filtros(MultiDict()))
    assert (r.enviadas, r.confirmadas, r.prazo_cumprido, r.convertidas, r.canceladas) == (3, 1, 1, 1, 1)
    # filtros
    only = master.get("/v2/cof/?rec=pendente&neg=cancelada").get_data(as_text=True)
    assert "Carla Dias" in only and "Bruno Souza" not in only and "Paula Lima" not in only
    assert "Bruno Souza" in master.get("/v2/cof/?q=912345").get_data(as_text=True)
    assert "Paula Lima" not in master.get("/v2/cof/?q=912345").get_data(as_text=True)

    # detalhe: liberado para assinar 10 dias depois da confirmação; 2.0.0-alfa.179: só o que é da COF
    detail = master.get(f"/v2/cof/envios/{paula}").get_data(as_text=True)
    assert "Liberado para assinar em" in detail and "PDF da COF enviada" in detail
    for gone in ("Histórico", "Dados do envio", "200.1.1.1", "Situação", "Negociação", "Contrato Home Office", "Ver respostas"):
        assert gone not in detail, gone
    with app.app_context():  # os documentos não excluídos seguem na ficha do lead e em Contratos e aditivos
        docs = cof_telas.documentos(db.session.get(V2CofEnvio, paula), cof_telas.pessoas())
        assert sorted(d.titulo for d in docs) == ["Aditivo de prazo", "Contrato Home Office"]
    assert master.get("/v2/cof/envios/00000000-0000-0000-0000-000000000199").status_code == 404
    assert master.get("/v2/cof/envios/nao-existe").status_code == 404

    # respostas: só as perguntas visíveis, endereço e data formatados
    answers = master.get(f"/v2/cof/envios/{paula}/respostas").get_data(as_text=True)
    assert "Padaria" in answers and "não deveria aparecer" not in answers and "04/05/1990" in answers
    assert "Rua A, nº 10, Centro, Niterói/RJ, CEP 24000-000" in answers and "versão 2" in answers

    # PDFs: link assinado do R2 (vence em 2 minutos); contrato excluído não abre
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "x")
    pdf = master.get(f"/v2/cof/envios/{paula}/pdf")
    assert pdf.status_code == 302 and "/sist-envio-cof/envios/0.pdf?" in pdf.headers["Location"]
    assert "X-Amz-Expires=120" in pdf.headers["Location"]
    doc = master.get("/v2/cof/contratos/00000000-0000-0000-0000-0000000000c2/pdf")
    assert doc.status_code == 302 and "contratos/c2.pdf" in doc.headers["Location"]
    assert master.get("/v2/cof/contratos/00000000-0000-0000-0000-0000000000c3/pdf").status_code == 404
    assert "aditivos/d3.pdf" in master.get("/v2/cof/aditivos/00000000-0000-0000-0000-0000000000d3/pdf").headers[
        "Location"]


def test_cof_access_and_lead_page(app):
    _seed(app)
    sdr_id = add_user(app, "sdr", pd_role="sdr")
    closer_id = add_user(app, "closer", pd_role="closer")
    closer, sdr = login(app, "closer"), login(app, "sdr")
    assert closer.get("/v2/cof/").status_code == 200  # o closer vê as COFs
    assert sdr.get("/v2/cof/").status_code in (302, 403, 404)  # o SDR não
    with app.app_context():
        now = now_br()
        lead = V2Lead(name="Paula Lima", phone="21987650000", category="inbound", sdr_id=sdr_id, closer_id=closer_id,
                      sdr_stage="reuniao", sdr_stage_at=now, sales_stage="cof", sales_stage_at=now, created_at=now,
                      updated_at=now)
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id
    page = closer.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    assert 'id="cof"' in page and "Abrir COF - COF-0" in page and "Pode assinar a partir de" in page
    assert 'id="cof"' not in sdr.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)



def test_contratos_aditivos_e_formulario_no_menu_do_comercial(app, client):
    """2.0.0-alfa.41: Contratos e aditivos (uma tela, com uma aba para cada) e o formulário de qualificação saem da
    tela do COF e entram no menu do Comercial; a tela do COF fica só com Modelos (Nova COF saiu na alfa.46)."""
    cof = client.get("/v2/cof/").get_data(as_text=True)
    nav, body = cof.split('class="v2-nav"')[1].split("</nav>")[0], cof.split("</nav>")[1]
    assert ">Contratos e aditivos<" in nav and ">Formulário de qualificação<" in nav
    assert nav.index(">COF<") < nav.index(">Contratos e aditivos<") < nav.index(">Formulário de qualificação<")
    for path in ("/v2/cof/contratos", "/v2/cof/aditivos", "/v2/cof/formulario", "/v2/cof/mensagens"):
        assert f'href="{path}"' not in body
    assert 'href="/v2/cof/modelos"' in body
    for path, tab in (("/v2/cof/contratos", "/v2/cof/contratos"), ("/v2/cof/aditivos", "/v2/cof/aditivos")):
        page = client.get(path).get_data(as_text=True)
        assert "<h1>Contratos e aditivos</h1>" in page and f'aria-selected="true" href="{tab}"' in page
        assert 'is-active" href="/v2/cof/contratos"' in page and "COFs enviadas</a>" not in page
    form = client.get("/v2/cof/formulario").get_data(as_text=True)
    assert 'is-active" href="/v2/cof/formulario"' in form and "COFs enviadas</a>" not in form

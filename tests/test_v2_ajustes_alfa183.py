"""2.0.0-alfa.183: Enviar COF até o clique no WhatsApp; gerar outra COF cancela a anterior e mantém o formulário."""

import json
from urllib.parse import unquote

from sqlalchemy import text

from app.models import db
from app.v2 import cof_contratos, cof_publico, cof_telas
from app.v2.cof_models import V2CofEnvio, V2CofEvento, V2CofFormulario, V2CofResposta
from app.v2.migrations import _cof_mandada
from app.v2.models import V2Lead

from .conftest import login
from .test_v2 import add_user, make_master
from .test_v2_cof_envio import DADOS, _seed, r2  # noqa: F401 (fixture)

FORM_ID = "00000000-0000-0000-0000-0000000000f1"


def _scene(app):
    lead_id = _seed(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    return closer, lead_id, _gerar(app, closer, lead_id)


def _gerar(app, client, lead_id, **dados):
    resp = client.post("/v2/cof/nova", data=dict(DADOS, lead=lead_id, **dados), headers={"X-Modal-Form": "1"})
    return resp.get_json()["modal"].split("/")[-2]


def _secao(client, lead_id):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    return page.split('id="cof"')[1].split('id="formulario"')[0]


def test_enviar_cof_ate_o_clique_no_whatsapp(app, r2):  # noqa: F811
    closer, lead_id, envio_id = _scene(app)
    sec = _secao(closer, lead_id)
    # 2.0.0-alfa.201: Enviar é só por WhatsApp, num botão verde; Ver abre o PDF em outra guia
    assert 'bp-wa" type="submit"' in sec and "Enviar</button>" in sec and "Copiar" not in sec and "data-copy" not in sec
    assert f'action="/v2/cof/envios/{envio_id}/whatsapp"' in sec and "/gerada" not in sec
    assert f'href="/v2/cof/envios/{envio_id}/pdf" target="_blank"' in sec and "Abrir COF" not in sec
    assert ">Envio pendente<" in sec and "10 dias após o envio" in sec
    window = closer.get(f"/v2/cof/envios/{envio_id}/gerada").get_data(as_text=True)
    assert f'action="/v2/cof/envios/{envio_id}/whatsapp"' in window and "data-wa-go data-wa-app" in window
    assert "<h2>COF gerada - Paula Lima Souza</h2>" in window
    assert ">Envio pendente<" in _secao(closer, lead_id)  # só abrir a janela não conta
    answer = closer.post(f"/v2/cof/envios/{envio_id}/whatsapp", data={"lead": lead_id},
                         headers={"X-Modal-Form": "1"}).get_json()
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        assert answer["whatsapp"].startswith("https://wa.me/5521987654321?text=")
        assert f"/cof/{envio.token}" in unquote(answer["whatsapp"])
        assert envio.mandado_em and V2CofEvento.query.filter_by(envio_id=envio_id, tipo="whatsapp").count() == 1
    assert answer["location"] == f"/v2/crm/leads/{lead_id}#cof"
    sec = _secao(closer, lead_id)
    assert "Enviar</button>" not in sec and ">Aguardando 10 dias<" in sec  # 2.0.0-alfa.207: depois do envio, só copia o link
    assert "Copiar link</button>" in sec and f'data-copy="http://localhost/cof/' in sec


def test_abertura_sem_o_clique_em_enviar_nao_conta_como_envio(app, r2):  # noqa: F811
    closer, lead_id, envio_id = _scene(app)
    with app.app_context():
        token = db.session.get(V2CofEnvio, envio_id).token
    app.test_client().post(f"/cof/{token}/aberto")
    sec = _secao(closer, lead_id)
    assert ">Envio pendente<" in sec and "10 dias após o envio" in sec


def test_nova_cof_cancela_a_anterior_e_mantem_o_formulario(app, r2):  # noqa: F811
    closer, lead_id, antiga_id = _scene(app)
    sec = _secao(closer, lead_id)
    assert 'class="v2-cof-again"' in sec and "Gerar nova COF</a>" in sec
    with app.app_context():
        antiga = db.session.get(V2CofEnvio, antiga_id)
        numero, token, token_form = antiga.id_cof, antiga.token, antiga.token_qualificacao
        db.session.add(V2CofFormulario(id=FORM_ID, versao=1, estrutura="{}", atual=True))
        db.session.commit()
        with app.test_request_context():
            assert cof_publico.salvar_respostas(antiga, db.session.get(V2CofFormulario, FORM_ID), {"p1": "Sim"})
    window = closer.get(f"/v2/cof/nova?lead={lead_id}&modal=1").get_data(as_text=True)
    assert f"A COF atual ({numero}) será cancelada." in window and "continua o mesmo" in window
    assert "começam de novo" not in window  # ela ainda não foi enviada
    guest = app.test_client()
    assert guest.get(f"/cof/{token}").status_code == 200
    guest.post(f"/cof/{token}/aberto")
    closer.post(f"/v2/cof/envios/{antiga_id}/whatsapp", data={"lead": lead_id})
    assert "começam de novo" in closer.get(f"/v2/cof/nova?lead={lead_id}&modal=1").get_data(as_text=True)

    nova_id = _gerar(app, closer, lead_id)
    with app.app_context():
        antiga, nova = db.session.get(V2CofEnvio, antiga_id), db.session.get(V2CofEnvio, nova_id)
        assert antiga.cancelada_em and antiga.substituida_por == nova_id and antiga.mandado_em and antiga.aberto_em  # a prova fica
        assert nova.cancelada_em is None and nova.aberto_em is None and nova.mandado_em is None
        # o mesmo link e as mesmas respostas do formulário, agora na nova
        assert nova.token_qualificacao == token_form != antiga.token_qualificacao
        assert nova.qualificacao_preenchida_em and antiga.qualificacao_preenchida_em is None
        assert json.loads(V2CofResposta.query.one().respostas) == {"p1": "Sim"}
        assert V2CofResposta.query.one().envio_id == nova_id
        assert V2CofEvento.query.filter_by(envio_id=antiga_id, tipo="cancelada").count() == 1
        # o contrato pedido pela COF antiga sai com os dados da nova
        assert cof_contratos.envio_para_contrato(antiga_id).id == nova_id
        assert [e.id for e, _tipo in cof_contratos.buscar_candidatos("paula")] == [nova_id]
        nova_token = nova.token
    old = guest.get(f"/cof/{token}")
    assert old.status_code == 410 and "Este link foi desativado" in old.get_data(as_text=True)
    assert guest.get(f"/cof/{token}/pdf").status_code == 410
    assert guest.post(f"/cof/{token}/confirmar").status_code == 410
    assert guest.post(f"/cof/{token}/aberto").status_code == 404
    assert guest.get(f"/cof/{nova_token}").status_code == 200 and guest.get(f"/qualificacao/{token_form}").status_code == 200

    sec = _secao(closer, lead_id)
    assert sec.count("v2-cof-card") == 1 and sec.count("Enviar</button>") == 1 and f"COF {numero}" in sec and "Cancelada em" in sec
    assert closer.get(f"/v2/cof/envios/{antiga_id}").headers["Location"] == f"/v2/crm/leads/{lead_id}?funil=vendas#cof"
    assert closer.post(f"/v2/cof/envios/{antiga_id}/whatsapp").status_code == 404
    assert closer.get(f"/v2/cof/envios/{antiga_id}/gerada").status_code == 404
    listed = closer.get("/v2/cof/").get_data(as_text=True)
    assert ">Cancelada</span>" in listed
    # respondido: a mensagem da nova não pede o formulário de novo
    answer = closer.post(f"/v2/cof/envios/{nova_id}/whatsapp", headers={"X-Modal-Form": "1"}).get_json()
    assert "/qualificacao/" not in unquote(answer["whatsapp"])


def test_terceira_cof_e_exclusao(app, r2):  # noqa: F811
    closer, lead_id, primeira = _scene(app)
    with app.app_context():
        token_form = db.session.get(V2CofEnvio, primeira).token_qualificacao
    segunda = _gerar(app, closer, lead_id)
    terceira = _gerar(app, closer, lead_id)
    with app.app_context():
        cofs = cof_telas.do_lead(db.session.get(V2Lead, lead_id))
        assert cof_telas.atual(cofs).id == terceira and [c.id for c in cofs if c.cancelada_em] == [segunda, primeira]
        assert db.session.get(V2CofEnvio, terceira).token_qualificacao == token_form
        assert db.session.get(V2CofEnvio, primeira).substituida_por == segunda  # cancelada uma vez só
        assert cof_contratos.envio_para_contrato(primeira).id == terceira
    # excluída a que valia, o lead fica sem COF: a cancelada não volta a valer
    make_master(app)
    login(app, "admin").post(f"/v2/cof/envios/{terceira}/excluir")
    sec = _secao(closer, lead_id)
    assert "v2-cof-card" not in sec and "Gerar COF</a>" in sec and "Gerar nova COF" not in sec


def test_cof_de_outro_lead_nao_e_cancelada(app, r2):  # noqa: F811
    closer, lead_id, outra = _scene(app)
    with app.app_context():
        base = db.session.get(V2Lead, lead_id)
        lead = V2Lead(name="Marido da Paula", phone="21987650000", email=base.email, category="inbound",
                      closer_id=base.closer_id, sdr_stage=base.sdr_stage, sdr_stage_at=base.sdr_stage_at, sales_stage="cof",
                      sales_stage_at=base.sales_stage_at, created_at=base.created_at, updated_at=base.updated_at)
        db.session.add(lead)
        db.session.commit()
        outro_id = lead.id
    _gerar(app, closer, outro_id)
    with app.app_context():
        assert db.session.get(V2CofEnvio, outra).cancelada_em is None


def test_versao_da_tela_para_atualizar_o_visual(app):
    from app.version import NEXT

    assert f'<meta name="app-build" content="{NEXT}' in login(app, "admin").get("/v2/cof/").get_data(as_text=True)


def test_as_que_ja_existiam_contam_como_enviadas(app, r2):  # noqa: F811
    _closer, _lead_id, envio_id = _scene(app)
    with app.app_context():
        db.session.execute(text("UPDATE v2_cof_envio SET mandado_em = NULL"))
        _cof_mandada(db.session.connection())
        db.session.commit()
        envio = db.session.get(V2CofEnvio, envio_id)
        assert envio.mandado_em == envio.enviado_em


def test_endereco_antigo_da_cof_leva_a_ficha(app, r2):  # noqa: F811  2.0.0-alfa.198
    closer, lead_id, envio_id = _scene(app)
    old, pdf = f"/v2/cof/envios/{envio_id}", f'href="/v2/cof/envios/{envio_id}/pdf"'
    assert closer.get(old).headers["Location"] == f"/v2/crm/leads/{lead_id}?funil=vendas#cof"
    listed = closer.get("/v2/cof/").get_data(as_text=True)
    assert f'href="{old}"' in listed and pdf not in listed
    # lead de outro closer: a lista abre a COF, e o endereço antigo volta para a lista
    add_user(app, "outro", pd_role="closer")
    other = login(app, "outro")
    listed = other.get("/v2/cof/").get_data(as_text=True)
    assert pdf in listed and f'href="{old}"' not in listed
    assert other.get(old).headers["Location"].startswith("/v2/cof/?q=")

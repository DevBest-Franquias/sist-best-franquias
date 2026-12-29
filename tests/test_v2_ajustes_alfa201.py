"""2.0.0-alfa.201: os 10 dias da COF contam do clique em Enviar por WhatsApp; a ficha mostra quando o candidato abriu."""

import io
from datetime import datetime, timedelta

import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import text

from app.models import db, utcnow
from app.v2 import atividades as at
from app.v2 import cof_arquivos, cof_envio, cof_pdf, cof_telas, crm
from app.v2.cof_mensagens import ORIGINAIS
from app.v2.cof_models import V2CofEnvio, V2CofEvento, V2CofMensagem
from app.v2.migrations import _cof_conta_do_envio
from app.v2.models import V2Activity, V2Lead

from .conftest import login
from .test_v2_ajustes_alfa195 import _aberta, _enviar
from .test_v2_ajustes_alfa99 import _stage
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)


def _secao(client, lead_id):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    return page.split('id="cof"')[1].split('id="formulario"')[0]


def _topo(data):
    return PdfReader(io.BytesIO(data)).pages[0].extract_text()


def test_ficha_com_envio_abertura_e_prazo(app, r2):  # noqa: F811
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        token, sent = envio.token, envio.mandado_em
        assert abs(utcnow() - sent) < timedelta(minutes=1)
    fmt = "%d/%m/%Y, às %H:%M"
    sec = _secao(closer, lead_id)
    assert cof_telas.br(sent, fmt) in sec and cof_telas.br(sent + timedelta(days=10), fmt) in sec
    assert "Abertura da COF" in sec and ">Pendente</span>" in sec and "Recebimento" not in sec

    closer.post(f"/cof/{token}/aberto")  # alguém do time abrindo o link não conta
    assert ">Pendente</span>" in _secao(closer, lead_id)
    app.test_client().post(f"/cof/{token}/aberto")
    with app.app_context():
        opened = db.session.get(V2CofEnvio, envio_id).aberto_em
    assert f"Sim ({cof_telas.br(opened, fmt)})" in _secao(closer, lead_id)

    _enviar(closer, envio_id, lead_id)  # de novo: a data de envio é a do primeiro clique
    with app.app_context():
        assert db.session.get(V2CofEnvio, envio_id).mandado_em == sent


def test_pdf_com_a_data_de_envio_no_topo(app, r2, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cof_arquivos, "url", lambda key, *_a, **_k: "https://r2/" + key)
    closer, lead_id, _act, envio_id = _aberta(app)
    original = f"envios/{envio_id}.pdf"
    assert closer.get(f"/v2/cof/envios/{envio_id}/pdf").headers["Location"].endswith(original)  # antes de enviar
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        token, line = envio.token, f"Enviada em {cof_telas.br(envio.mandado_em, '%d/%m/%Y, às %H:%M')}"
    for client, url in ((app.test_client(), f"/cof/{token}/pdf"), (closer, f"/v2/cof/envios/{envio_id}/pdf")):
        assert client.get(url).headers["Location"].endswith(f"envios/{envio_id}-enviada.pdf")
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        assert envio.aberto_em  # chegou ao PDF: abriu
        assert line in _topo(r2[envio.pdf_r2_key]) and line not in _topo(r2[original])
        assert f"ID da COF: {envio.id_cof}" in _topo(r2[envio.pdf_r2_key])
        assert envio.pdf_sha256 == cof_pdf.sha256(r2[envio.pdf_r2_key])
        [event] = V2CofEvento.query.filter_by(envio_id=envio_id, tipo="carimbada").all()
        assert cof_pdf.sha256(r2[original]) in event.detalhe


def test_sem_o_carimbo_o_documento_abre_mesmo_assim(app, r2, monkeypatch):  # noqa: F811
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)

    def broken(*_a):
        raise ValueError("pdf")

    monkeypatch.setattr(cof_pdf, "carimbar_envio", broken)
    with app.app_context():
        assert cof_envio.documento(db.session.get(V2CofEnvio, envio_id)) == f"envios/{envio_id}.pdf"


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_carimbo_em_pagina_girada(angle):
    writer = PdfWriter()
    writer.add_blank_page(595, 842).rotate(angle)
    buf = io.BytesIO()
    writer.write(buf)
    pdf = cof_pdf.carimbar_envio(buf.getvalue(), "Enviada em 29/12/2026, às 12:18")
    assert "Enviada em 29/12/2026, às 12:18" in _topo(pdf)


def test_migracao_das_cofs_e_das_mensagens(app, r2):  # noqa: F811
    _closer, _lead_id, _act, envio_id = _aberta(app)
    day = datetime(2026, 12, 10, 12, 0)
    with app.app_context():
        envio = db.session.get(V2CofEnvio, envio_id)
        envio.confirmado_em = day  # link copiado e recebimento confirmado, sem o clique em Enviar
        db.session.add(V2CofMensagem(chave="whatsapp_cof", texto="Oi. Ao abrir, confirme o recebimento para visualizar o "
                                                                 "documento. Leia com calma."))
        db.session.commit()
        _cof_conta_do_envio(db.session.connection())
        db.session.commit()
        db.session.expire_all()
        envio = db.session.get(V2CofEnvio, envio_id)
        assert envio.mandado_em == envio.aberto_em == envio.confirmado_em == day
        assert V2CofMensagem.query.one().texto == "Oi. Leia com calma."
        assert cof_envio.documento(envio) == f"envios/{envio_id}.pdf"  # data aproximada não vai para o PDF
        db.session.execute(text("UPDATE v2_cof_envio SET mandado_em = NULL, aberto_em = NULL, confirmado_em = NULL"))
        _cof_conta_do_envio(db.session.connection())
        db.session.commit()
        db.session.expire_all()
        assert db.session.get(V2CofEnvio, envio_id).mandado_em is None  # gerada e não enviada continua assim


def test_mensagens_originais_sem_o_pedido_de_confirmar():
    assert not any("confirme o recebimento" in (m["texto"]) for m in ORIGINAIS.values())


# ------------------------------------------------------------------ etapas travadas até o fim do prazo

def _mover(client, lead_id, stage, **data):
    return client.post(f"/v2/crm/leads/{lead_id}/vendas", data={"etapa": stage, **data}, follow_redirects=True).get_data(as_text=True)


def _go(client, lead_id):
    page = client.get("/v2/crm/funil-vendas").get_data(as_text=True)
    tag = page.split(f'data-lead="{lead_id}"')[1].split(">")[0]
    return tag.split('data-go="')[1].split('"')[0].split(), tag


def _bar(client, lead_id):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    return page.split('class="bp-steprow"')[1].split("</header>")[0]


def test_durante_o_prazo_so_vai_para_perdido(app, r2):  # noqa: F811
    closer, lead_id, _act, envio_id = _aberta(app)
    page = _mover(closer, lead_id, "apto_cfe")  # gerada e não enviada, em Aguardando COF
    assert "A COF ainda não foi enviada" in page and _stage(app, lead_id) == "aguarda_cof"
    _enviar(closer, envio_id, lead_id)
    assert _stage(app, lead_id) == "cof"
    admin = login(app, "admin")
    for client in (closer, admin):
        for stage in ("apto_cfe", "alinhamentos", "assinatura"):
            assert "O prazo de 10 dias da COF termina em" in _mover(client, lead_id, stage)
        for stage in ("reuniao", "aguarda_cof"):
            assert crm.ONLY_FORWARD in _mover(client, lead_id, stage)
        assert _stage(app, lead_id) == "cof"
    go, tag = _go(closer, lead_id)
    assert go == ["perda:perdido"] and "O prazo de 10 dias da COF" in tag
    bar = _bar(closer, lead_id)
    assert "Mover para" not in bar and bar.count("O prazo de 10 dias da COF termina em") == 3 and "Perdido" in bar
    # concluir a atividade do prazo também não adianta a etapa
    with app.app_context():
        act = V2Activity.query.filter_by(lead_id=lead_id, title=at.COF_NEXT["title"]).one().id
    closer.post(f"/v2/crm/atividades/{act}/concluir", data={"resultado": "cfe"})
    assert _stage(app, lead_id) == "cof"
    _mover(closer, lead_id, "perda", motivo=crm.SALES_LOST[0])
    assert _stage(app, lead_id) == "perda"
    assert "O prazo de 10 dias da COF" in _mover(closer, lead_id, "assinatura")  # nem reabrindo


def test_depois_do_prazo_so_avanca(app, r2):  # noqa: F811
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        db.session.get(V2CofEnvio, envio_id).mandado_em = utcnow() - timedelta(days=10)
        db.session.commit()
    go, tag = _go(closer, lead_id)  # abrir o quadro já leva para Apto para CFE
    assert _stage(app, lead_id) == "apto_cfe" and go == ["alinhamentos", "assinatura", "perda:perdido"]
    assert crm.ONLY_FORWARD in tag
    for stage in ("reuniao", "aguarda_cof", "cof"):
        assert crm.ONLY_FORWARD in _mover(closer, lead_id, stage) and _stage(app, lead_id) == "apto_cfe"
    _mover(closer, lead_id, "assinatura")
    assert _stage(app, lead_id) == "assinatura"
    _mover(closer, lead_id, "alinhamentos")  # corrige um avanço errado, sem voltar para antes do prazo
    assert _stage(app, lead_id) == "alinhamentos"
    assert _go(closer, lead_id)[0] == ["apto_cfe", "assinatura", "perda:perdido"]


def test_quadro_e_ficha_usam_a_mesma_cof(app, r2):  # noqa: F811
    _closer, lead_id, _act, envio_id = _aberta(app)
    with app.app_context():
        lead, envio = db.session.get(V2Lead, lead_id), db.session.get(V2CofEnvio, envio_id)
        for lead_ref, email, phone in ((lead_id, "x@x.com", "1"), (None, lead.email.upper(), "1"), (None, "x@x.com", lead.phone),
                                       (None, "x@x.com", "1")):
            envio.lead_id, envio.email, envio.telefone = lead_ref, email, phone
            db.session.commit()
            assert cof_telas.atuais([lead]).get(lead_id) is cof_telas.atual(cof_telas.do_lead(lead))

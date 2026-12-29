"""2.0.0-alfa.205: seção 6, Pagamento, na ficha do lead no Pipeline Closer."""

import pytest

from app.models import db
from app.v2 import pagamento
from app.v2.models import V2Lead, V2LeadEvent

from .conftest import login
from .test_v2 import add_user
from .test_v2_ajustes_alfa99 import _scene
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)

TUDO = {"pag_negociado_valor": "R$ 1.059.999,90", "pag_entrada": "Sim", "pag_entrada_valor": "R$ 12.500,00", "pag_entrada_forma": "Boleto à vista",
        "pag_restante_valor": "R$ 1.047.499,90", "pag_restante_forma": "Boleto parcelado (gradativo)", "pag_restante_parcelas": "10",
        "pag_obs": "Parcelas\r\ntodo dia 10"}


def _salvar(client, lead_id, **data):
    return client.post(f"/v2/crm/leads/{lead_id}/pagamento", data=data, follow_redirects=True).get_data(as_text=True)


def _secao(page):
    return page.split('id="pagamento"')[1].split("</details>")[0]


def _dados(app, lead_id):
    with app.app_context():
        return {k: v for k, v in db.session.get(V2Lead, lead_id).fields().items() if k.startswith("pag_") and v}


def test_salva_mostra_e_edita(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    box = _secao(closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True))
    assert "Pendente" in box and "data-sec-view" not in box and "Salvar pagamento" in box
    for option in (*pagamento.ENTRADA_FORMAS, *pagamento.RESTANTE_FORMAS):
        assert f">{option}</option>" in box
    page = _salvar(closer, lead_id, **TUDO)
    view = _secao(page).split("<form")[0]
    assert "Pagamento salvo." in page and "Preenchido" in view
    for text in ("R$ 12.500,00", "Boleto à vista", "R$ 1.047.499,90", "Boleto parcelado (gradativo)", "todo dia 10"):
        assert text in view
    entrada, restante = view.split("<h3>Entrada</h3>")[1].split("<h3>Restante da taxa de franquia</h3>")  # alfa.215: um quadro para cada
    assert "12.500,00" in entrada and "Boleto à vista" in entrada and "1.047.499,90" in restante and "gradativo" in restante
    assert _dados(app, lead_id)["pag_restante_valor"] == "1047499.90"
    assert _dados(app, lead_id)["pag_negociado_valor"] == "1059999.90" and "1.059.999,90" in view.split("<h3>")[0]
    assert "Nada mudou" in _salvar(closer, lead_id, **TUDO)
    # sem entrada, o valor e a forma dela não ficam
    view = _secao(_salvar(closer, lead_id, **dict(TUDO, pag_entrada="Não"))).split("<form")[0]
    assert "Preenchido" in view and "12.500" not in view and "Boleto à vista" not in view
    assert not set(pagamento.DA_ENTRADA) & set(_dados(app, lead_id))
    with app.app_context():
        texts = [e.text for e in V2LeadEvent.query.filter_by(lead_id=lead_id, kind="dados").order_by(V2LeadEvent.id)
                 if e.text.startswith("Pagamento")]
        assert len(texts) == 2 and "Valor da entrada" in texts[1] and not any("12.500" in t for t in texts)


def test_da_para_salvar_aos_poucos(app, r2):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    view = _secao(_salvar(closer, lead_id, pag_entrada="Sim")).split("<form")[0]
    assert "Incompleto" in view and "Sim, falta o valor" in view and "Pendente" in view
    # sem o valor negociado, continua incompleto (alfa.215)
    assert "Incompleto" in _secao(_salvar(closer, lead_id, **dict(TUDO, pag_negociado_valor=""))).split("<form")[0]


@pytest.mark.parametrize("field,value", [("pag_restante_forma", "Cheque"), ("pag_restante_valor", "muito"), ("pag_entrada", "Talvez")])
def test_recusa_o_que_nao_vale(app, r2, field, value):  # noqa: F811
    closer, lead_id, _act = _scene(app)
    assert "Pagamento salvo." not in _salvar(closer, lead_id, **dict(TUDO, **{field: value})) and not _dados(app, lead_id)


def test_so_quem_cuida_da_venda(app, r2):  # noqa: F811
    _closer, lead_id, _act = _scene(app)
    add_user(app, "outro", pd_role="closer")
    assert login(app, "outro").post(f"/v2/crm/leads/{lead_id}/pagamento", data=TUDO).status_code in (403, 404)
    admin = login(app, "admin")
    assert "Preenchido" in _secao(_salvar(admin, lead_id, **TUDO))
    assert 'id="pagamento"' not in admin.get(f"/v2/crm/leads/{lead_id}?funil=sdr").get_data(as_text=True)
    with app.app_context():
        db.session.get(V2Lead, lead_id).sales_stage = None
        db.session.commit()
    assert admin.post(f"/v2/crm/leads/{lead_id}/pagamento", data=TUDO).status_code == 404

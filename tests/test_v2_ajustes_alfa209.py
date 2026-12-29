"""2.0.0-alfa.209: as seções da ficha do lead vêm fechadas, com o status de cada uma no título."""

import re

from app.models import db
from app.v2 import crm, ficha_status
from app.v2.models import V2Lead, V2LeadEvent, V2Meeting

from .test_v2_ajustes_alfa195 import _aberta
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)

SECOES = ("qualificacao-sdr", "agendamento", "cof", "formulario", "contratos", "pagamento")


def _titulos(client, lead_id):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    out = {}
    for sec in SECOES:
        tag, summary = re.search(rf'(<details class="bp-sec"[^>]*id="{sec}">)\s*<summary>(.*?)</summary>', page, re.S).groups()
        assert " open" not in tag
        out[sec] = re.search(r'<span class="bp-bd ?(\w*)\s*">([^<]+)</span>', summary).groups()[::-1]
    return out


def test_secoes_fechadas_com_o_status(app, r2):  # noqa: F811
    closer, lead_id, _act, _envio = _aberta(app)
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        done = crm.qual_count(lead) == len(crm.QUAL_REQUIRED)
    found = _titulos(closer, lead_id)
    assert found == {"qualificacao-sdr": ("Realizada", "green") if done else ("Não realizada", ""),
                     "agendamento": ("Realizada", "green"), "cof": ("Envio pendente", "red"),
                     "formulario": ("Pendente", "red"), "contratos": ("Pendente", "red"), "pagamento": ("Pendente", "red")}


def _lead(**more):
    return V2Lead(name="Ana", phone="21999990000", **more)


def test_qualificacao(app):
    with app.app_context():
        lead = _lead(sdr_stage="tentativa")
        assert ficha_status.qualificacao(lead) == ("Pendente", "red")
        lead.sdr_stage, lead.sales_stage = "reuniao", "reuniao"  # ainda dá para preencher antes da reunião
        assert ficha_status.qualificacao(lead) == ("Pendente", "red")
        lead.sdr_stage, lead.sales_stage = "realizada", "aguarda_cof"
        assert ficha_status.qualificacao(lead) == ("Não realizada", "")
        assert ficha_status.qualificacao(_lead(sdr_stage="perdido")) == ("Não realizada", "")
        lead.set_fields({crm.QUAL_REQUIRED[0]: "Sim"})
        assert ficha_status.qualificacao(lead) == ("Pendente", "red")  # começou e não terminou
        lead.set_fields(dict.fromkeys(crm.QUAL_REQUIRED, "Sim"))
        assert ficha_status.qualificacao(lead) == ("Realizada", "green")


def test_agendamento(app):
    def status(*states, **lead):
        return ficha_status.agendamento(_lead(**lead), [V2Meeting(status=s) for s in states])

    with app.app_context():
        assert status(sdr_stage="tentativa") == ("Não agendada", "red")
        assert status("agendada", sdr_stage="reuniao", sales_stage="reuniao") == ("Agendada", "amber")
        assert status("noshow_lead", sdr_stage="reagendar") == ("Não realizada", "")
        assert status("noshow_lead", "agendada", sdr_stage="reuniao") == ("Agendada", "amber")
        assert status("cancelada", sdr_stage="reagendar") == ("Não agendada", "red")
        assert status("noshow_lead", "compareceu", sdr_stage="realizada") == ("Realizada", "green")
        assert status(entrada=crm.ENTRY_COF, sdr_stage="realizada", sales_stage="cof") == ("Não realizada", "")


def test_contrato(app):
    with app.app_context():
        assert ficha_status.contrato(_lead(sales_stage="apto_cfe"), []) == ("Pendente", "red")
        assert ficha_status.contrato(_lead(sales_stage="apto_cfe"), ["doc"]) == ("Em andamento", "amber")
        assert ficha_status.contrato(_lead(sales_stage="assinatura"), []) == ("Em andamento", "amber")
        assert ficha_status.contrato(_lead(sales_stage="ganho", onb_stage="inicio"), ["doc"]) == ("Assinado", "green")
        assert ficha_status.contrato(_lead(sales_stage="perda"), ["doc"]) == ("Recusado", "")
        now = crm.now_br()
        lead = _lead(sales_stage="perda", category="outbound", sdr_stage="realizada", sdr_stage_at=now, created_at=now, updated_at=now)
        db.session.add(lead)
        db.session.commit()
        assert ficha_status.contrato(lead, []) == ("Pendente", "")  # perdido antes de ter contrato
        db.session.add(V2LeadEvent(lead_id=lead.id, at=now, kind="etapa", funnel="vendas", to_stage="assinatura"))
        db.session.commit()
        assert ficha_status.contrato(lead, []) == ("Recusado", "")

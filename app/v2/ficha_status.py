"""Status das seções da ficha do lead, no título de cada uma (2.0.0-alfa.209): a ficha abre com elas fechadas, e a cor diz
o que falta. Vermelho: falta fazer; amarelo: em andamento; verde: feito; neutro: não aconteceu e não está mais pendente."""

from .models import V2Lead, V2LeadEvent, V2Meeting


def _past_meeting(lead: V2Lead) -> bool:
    """A fase da prospecção já passou: o lead seguiu no pipeline do closer, saiu do funil ou entrou direto depois dela."""
    from . import crm

    return (lead.entrada in crm.DIRECT_ENTRIES or lead.sdr_stage in ("realizada", "perdido")
            or bool(lead.onb_stage) or lead.sales_stage not in (None, "", "reuniao"))


def qualificacao(lead: V2Lead) -> tuple[str, str]:
    from . import crm

    count = crm.qual_count(lead)
    if count == len(crm.QUAL_REQUIRED):
        return "Realizada", "green"
    return ("Não realizada", "") if not count and _past_meeting(lead) else ("Pendente", "red")


def agendamento(lead: V2Lead, meetings: list[V2Meeting]) -> tuple[str, str]:
    from . import crm

    states = {m.status for m in meetings}
    if "agendada" in states:
        return "Agendada", "amber"
    if "compareceu" in states or lead.sdr_stage == "realizada" and lead.entrada not in crm.DIRECT_ENTRIES:
        return "Realizada", "green"
    if states & set(crm.NO_SHOW) or _past_meeting(lead):
        return "Não realizada", ""
    return "Não agendada", "red"


def contrato(lead: V2Lead, documentos: list) -> tuple[str, str]:
    """O sistema não acompanha a assinatura em si: vale a etapa do lead. Ganho é "Contrato assinado"; a perda só conta como
    recusa quando já havia contrato gerado ou enviado para assinatura."""
    if lead.sales_stage == "ganho" or lead.onb_stage:
        return "Assinado", "green"
    if lead.sales_stage == "perda":
        sent = documentos or V2LeadEvent.query.filter_by(lead_id=lead.id, kind="etapa", funnel="vendas",
                                                         to_stage="assinatura").first()
        return ("Recusado", "") if sent else ("Pendente", "")
    return ("Em andamento", "amber") if documentos or lead.sales_stage == "assinatura" else ("Pendente", "red")

"""Espelho do sistema atual na nova versão: as telas da 2.0 leem, ao vivo e só para leitura, os mesmos dados
que a prospecção ativa (1.x) usa (metas, ligações, funil do Pipedrive e bases de contatos).

Nada aqui grava em tabela do sistema atual. Cada leitura passa por `safe`: se uma conta do sistema atual falhar,
a tela da 2.0 mostra o resto e um aviso, e nunca derruba nem trava o sistema atual.
"""

import logging
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from ..models import (
    CHANNELS,
    Base,
    Contact,
    PipedriveDeal,
    PipedrivePipeline,
    PipedriveStage,
    PipedriveUser,
    db,
    utcnow,
)

log = logging.getLogger(__name__)

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]
CARDS_PER_STAGE = 30  # cartões por coluna no quadro (o resto aparece como "+N")


def safe(fn, default=None):
    """Roda uma leitura do sistema atual; se der erro, desfaz a transação e devolve o padrão."""
    try:
        return fn()
    except Exception:  # a 2.0 nunca pode derrubar a tela por causa de uma conta do sistema atual
        log.exception("nova versão: falha ao ler dados do sistema atual")
        db.session.rollback()
        return default


def n(value: int) -> str:
    """1234 -> '1.234'."""
    return f"{value:,}".replace(",", ".")


def month_label(month: date) -> str:
    return f"{MONTHS[month.month - 1]} de {month.year}"


def shift_month(month: date, delta: int) -> date:
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def month_arg(value: str | None) -> date:
    from ..goals import month_start, today_br

    try:
        return datetime.strptime(value or "", "%Y-%m").date()
    except ValueError:
        return month_start(today_br())


# ------------------------------------------------------------------ metas e ligações

def panel(month: date | None = None):
    """Painel de metas do mês (mesmas contas da tela Metas do sistema atual)."""
    from ..goals import build_panel, today_br

    return safe(lambda: build_panel(month or today_br()))


def month_funnel(the_panel):
    """Funil do mês da meta (toques, conversas, agendadas e realizadas) do time de SDRs."""
    from ..goals import funnel_steps, funnel_table

    def run():
        table = funnel_table(the_panel, "mes")
        return {"table": table, "steps": funnel_steps(table.team)}

    return safe(run) if the_panel else None


def calls(start: date, end: date):
    """Ligações do período (atendimento, tempo de conversa, melhor horário e por SDR)."""
    from ..call_metrics import call_stats

    return safe(lambda: call_stats(start, end))


def mirror_status() -> dict:
    """O espelho do Pipedrive continua recebendo? Última mensagem e volume guardado."""
    from .. import pipedrive_status
    from ..models import Activity, PipedriveActivity, PipedriveEvent

    def run():
        return {"status": pipedrive_status(), "activities": PipedriveActivity.query.count(),
                "deals": PipedriveDeal.query.count(), "events": PipedriveEvent.query.count(),
                "bases": Base.query.count(), "touches": Activity.query.count()}

    return safe(run, {})


# ------------------------------------------------------------------ bases

def bases() -> dict | None:
    """Bases de contatos com o % trabalhado por canal e o tempo para abordar a base inteira."""
    from ..metrics import base_summaries

    def run():
        summaries = sorted(base_summaries(), key=lambda s: (not s.base.is_focus, s.base.priority, s.base.name))
        contacts = sum(s.total for s in summaries)
        worked = sum(s.worked_any for s in summaries)
        return {"summaries": summaries, "channels": CHANNELS, "bases": len(summaries), "contacts": contacts,
                "worked": worked, "percent": 100.0 * worked / contacts if contacts else 0.0,
                "focus": sum(1 for s in summaries if s.base.is_focus),
                "by_priority": {p: sum(1 for s in summaries if s.base.priority == p) for p in ("A", "B", "C")}}

    return safe(run)


def bases_overview() -> dict:
    """Só contagens (leve), para o painel."""
    def run():
        return {"bases": Base.query.count(), "contacts": db.session.scalar(select(func.count(Contact.id))) or 0,
                "focus": Base.query.filter_by(is_focus=True).count()}

    return safe(run, {})


# ------------------------------------------------------------------ CRM próprio (V0)

# Etapas do funil de prospecção do CRM próprio (protótipo do BestPipe, docs/bestpipe/)
OWN_STAGES = [("novo", "Lead novo"), ("tentativa", "Tentativa de contato"), ("retorno", "Retorno de contato"),
              ("reuniao", "Reunião agendada"), ("reagendar", "Reagendar"), ("ganho", "Ganho"), ("perdido", "Perdido")]


def own_crm() -> dict | None:
    """CRM próprio, V0: o funil de prospecção alimentado pelas bases do sistema (não pelo Pipedrive).
    Lead novo = contatos da base que ainda não foram tocados; Tentativa de contato = contatos que já tiveram algum
    toque (ligação, WhatsApp ou e-mail). As outras etapas passam a ter leads quando o CRM próprio registrar os
    movimentos (fase 2)."""
    data = bases()
    if data is None:
        return None
    columns = {key: {"key": key, "label": label, "count": 0, "cards": []} for key, label in OWN_STAGES}
    for summary in data["summaries"]:
        new = max(summary.total - summary.worked_any, 0)
        for key, count in (("novo", new), ("tentativa", summary.worked_any)):
            if count:
                columns[key]["count"] += count
                columns[key]["cards"].append({"base": summary.base, "count": count, "total": summary.total})
    return {"columns": list(columns.values()), "contacts": data["contacts"], "worked": data["worked"],
            "bases": data["bases"], "percent": data["percent"]}


# ------------------------------------------------------------------ funil do Pipedrive (quadro)

@dataclass
class Card:
    deal: PipedriveDeal
    owner: str
    days: int  # dias na etapa atual
    stale: bool

    @property
    def url(self) -> str:
        return f"https://app.pipedrive.com/deal/{self.deal.id}"


@dataclass
class Column:
    stage: PipedriveStage
    cards: list = field(default_factory=list)
    count: int = 0
    value: float = 0.0
    stale: int = 0

    @property
    def hidden(self) -> int:
        return max(self.count - len(self.cards), 0)


@dataclass
class Board:
    pipeline: PipedrivePipeline
    columns: list
    open_count: int
    open_value: float
    stale: int
    stale_limit: int
    has_values: bool
    owners: list  # (nome, abertos) por dono, os com mais negócios primeiro
    won_30: int = 0
    lost_30: int = 0


def pipelines() -> list:
    """Funis do Pipedrive com a quantidade de negócios abertos (os com mais negócios primeiro)."""
    from ..pipeline import pipelines_with_deals

    return safe(pipelines_with_deals, [])


def default_pipeline_id() -> int | None:
    """Sem escolha: o funil de pré-vendas (o da etapa que conta como reunião); senão, o padrão da tela Pipeline."""
    from ..pipeline import choose_pipeline, presales_pipeline_id

    def run():
        presales = presales_pipeline_id()
        if presales is not None and db.session.get(PipedrivePipeline, presales):
            return presales
        chosen = choose_pipeline(None)
        return chosen.id if chosen else None

    return safe(run)


def find_pipeline(*words: str) -> PipedrivePipeline | None:
    """Funil cujo nome tem uma das palavras (sem acento nem maiúscula), ex.: onboarding, ongoing."""
    from ..pipedrive import _fold

    def run():
        for pipeline in PipedrivePipeline.query.order_by(PipedrivePipeline.id):
            name = _fold(pipeline.name or "")
            if any(word in name for word in words):
                return pipeline
        return None

    return safe(run)


def board(pipeline_id: int | None) -> Board | None:
    """Quadro (kanban) de um funil do Pipedrive: negócios abertos por etapa, do mais parado para o mais novo."""
    from ..goals import today_br
    from ..pipeline import stale_days
    from ..pipedrive import to_brasilia

    def run():
        pipeline = db.session.get(PipedrivePipeline, pipeline_id) if pipeline_id else None
        if pipeline is None:
            return None
        today = today_br()
        limit = stale_days()
        names = {u.id: (u.name or f"Usuário {u.id}") for u in PipedriveUser.query.all()}
        stages = (PipedriveStage.query.filter_by(pipeline_id=pipeline.id)
                  .order_by(PipedriveStage.order_nr, PipedriveStage.id).all())
        columns = {s.id: Column(s) for s in stages}
        owners: dict = {}
        open_count = stale = 0
        open_value = 0.0
        has_values = False
        deals = (PipedriveDeal.query.filter_by(pipeline_id=pipeline.id, status="open")
                 .order_by(PipedriveDeal.stage_change_time, PipedriveDeal.add_time, PipedriveDeal.id))
        for deal in deals:
            column = columns.get(deal.stage_id)
            if column is None:  # etapa ainda desconhecida (os funis são importados na Integração)
                continue
            since = deal.stage_change_time or deal.add_time
            days = max((today - to_brasilia(since).date()).days, 0) if since else 0
            is_stale = days > limit
            column.count += 1
            column.value += deal.value or 0
            column.stale += is_stale
            open_count += 1
            open_value += deal.value or 0
            stale += is_stale
            has_values = has_values or bool(deal.value)
            owner = names.get(deal.owner_id, "Sem dono")
            owners[owner] = owners.get(owner, 0) + 1
            if len(column.cards) < CARDS_PER_STAGE:
                column.cards.append(Card(deal, owner, days, is_stale))
        since = utcnow() - timedelta(days=30)
        won = PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == pipeline.id, PipedriveDeal.status == "won",
                                         PipedriveDeal.won_time >= since).count()
        lost = PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == pipeline.id, PipedriveDeal.status == "lost",
                                          PipedriveDeal.lost_time >= since).count()
        return Board(pipeline, list(columns.values()), open_count, open_value, stale, limit, has_values,
                     sorted(owners.items(), key=lambda item: (-item[1], item[0])), won, lost)

    return safe(run)


def pipelines_overview() -> list:
    """Para o painel: cada funil com negócios abertos e quantos estão parados."""
    from ..goals import today_br
    from ..pipeline import stale_days
    from ..pipedrive import to_brasilia

    def run():
        limit = stale_days()
        today = today_br()
        rows = []
        for pipeline, count in pipelines():
            if not count:
                continue
            stale = 0
            for since, added in db.session.execute(
                    select(PipedriveDeal.stage_change_time, PipedriveDeal.add_time)
                    .where(PipedriveDeal.pipeline_id == pipeline.id, PipedriveDeal.status == "open")):
                moment = since or added
                if moment and (today - to_brasilia(moment).date()).days > limit:
                    stale += 1
            rows.append({"pipeline": pipeline, "open": count, "stale": stale})
        return rows

    return safe(run, [])


# ------------------------------------------------------------------ taxas reais (para o simulador)

def real_rates(the_panel=None) -> dict:
    """Os números reais que o simulador de funil usa, medidos pelo sistema atual.

    Devolve {"values": {campo do simulador: número}, "notes": {campo: de onde veio}, "start", "end"}; campo sem
    dado suficiente fica de fora (o simulador mantém o que estava).
    """
    from ..call_metrics import overall_daily_average
    from ..goals import RATE_DAYS, funnel_table
    from ..pipeline import closer_pipeline

    the_panel = the_panel or panel()
    values: dict = {}
    notes: dict = {}
    result = {"values": values, "notes": notes, "start": None, "end": None}
    if the_panel is None:
        return result
    values["dias"] = the_panel.workdays_total
    notes["dias"] = f"dias úteis de {month_label(the_panel.month)} (calendário da tela Metas)"
    sdrs = [s for s in the_panel.sdrs if s.month_calls or s.goal]
    if sdrs:
        values["sdr"] = len(sdrs)
        notes["sdr"] = "SDRs com meta ou ligações no mês"

    table = safe(lambda: funnel_table(the_panel, RATE_DAYS))
    if table:
        result["start"], result["end"] = table.start, table.end
        team = table.team
        period = f"últimos {RATE_DAYS} dias"
        if team.calls:
            values["p-atd"] = round(100.0 * team.answered / team.calls, 1)
            notes["p-atd"] = f"{n(team.answered)} atendidas de {n(team.calls)} ligações ({period})"
        if team.answered:
            values["p-agd"] = round(min(100.0, 100.0 * team.scheduled / team.answered), 1)
            notes["p-agd"] = f"{n(team.scheduled)} reuniões agendadas para {n(team.answered)} atendidas ({period})"
        if team.show_rate is not None:
            values["p-rea"] = round(100.0 * team.show_rate, 1)
            notes["p-rea"] = (f"comparecimento: {n(team.meetings)} realizadas de "
                              f"{n(team.meetings + team.noshow + team.lost)} com desfecho ({period})")

    owner_ids = [s.owner_id for s in sdrs]
    averages = safe(lambda: overall_daily_average(owner_ids), {}) if owner_ids else {}
    if averages:
        values["cpd"] = round(sum(averages.values()) / len(averages))
        notes["cpd"] = "média de ligações por dia em que o SDR ligou (histórico de cada SDR)"

    def closing():
        closer = closer_pipeline()
        if closer is None:
            return None
        since = utcnow() - timedelta(days=RATE_DAYS)
        won = PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == closer.id, PipedriveDeal.status == "won",
                                         PipedriveDeal.won_time >= since).count()
        lost = PipedriveDeal.query.filter(PipedriveDeal.pipeline_id == closer.id, PipedriveDeal.status == "lost",
                                          PipedriveDeal.lost_time >= since).count()
        closers = PipedriveUser.query.filter_by(role="closer").count()
        return closer, won, lost, closers

    found = safe(closing)
    if found:
        closer, won, lost, closers = found
        if won + lost:
            values["p-ctr"] = round(100.0 * won / (won + lost), 1)
            notes["p-ctr"] = (f"{n(won)} ganhos de {n(won + lost)} fechados no funil do closer, {closer.name} "
                              f"(últimos {RATE_DAYS} dias)")
        if closers:
            values["clo"] = closers
            notes["clo"] = "pessoas do Pipedrive marcadas como closer"
    return result


def contracts_estimate(values: dict) -> float | None:
    """Contratos no mês pelo funil do simulador, com os números reais (para o painel)."""
    needed = ("sdr", "cpd", "dias", "p-atd", "p-agd", "p-rea", "p-ctr")
    if not all(k in values for k in needed):
        return None
    total = values["sdr"] * values["cpd"] * values["dias"]
    for key in ("p-atd", "p-agd", "p-rea", "p-ctr"):
        total *= values[key] / 100
    return total if math.isfinite(total) else None

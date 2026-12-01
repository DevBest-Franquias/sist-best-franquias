"""Alertas da prospecção: o que o gestor precisa olhar agora. Calculados dos dados brutos;
limites configuráveis pelo admin."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from flask import url_for
from sqlalchemy import select

from .models import DISCARD_OUTCOMES, Activity, AlertSeen, AppSetting, ContactOutcome, StoredAlert, db, utcnow

KEY = "alertas"
DEFAULTS = {
    "atividade_pct": 70,  # SDR abaixo de X% das ligações esperadas até agora…
    "atividade_hora": 11,  # …depois desta hora
    "tier_a_dias": 7,  # lead A sem toque há mais de N dias
    "descarte_min": 3,  # descartado com menos de N tentativas
    "canal_pct": 60,  # um canal com mais de X% dos toques
    "combustivel_dias": 10,  # menos de N dias de leads novos
}
LABELS = {
    "atividade_pct": "SDR abaixo de (% das ligações esperadas até agora)",
    "atividade_hora": "…a partir de (hora)",
    "tier_a_dias": "Lead A sem toque há mais de (dias)",
    "descarte_min": "Descartado com menos de (tentativas)",
    "canal_pct": "Um canal com mais de (% dos toques)",
    "combustivel_dias": "Bases com menos de (dias de leads novos)",
}


def settings() -> dict:
    try:
        saved = json.loads(AppSetting.get(KEY) or "{}")
    except ValueError:
        saved = {}
    return {key: int(saved.get(key, default)) for key, default in DEFAULTS.items()}


def save_settings(values: dict) -> None:
    clean = {}
    for key in DEFAULTS:
        value = int(values[key])
        if value < 0 or value > 1000:
            raise ValueError(key)
        clean[key] = value
    AppSetting.put(KEY, json.dumps(clean))
    AppSetting.put("alertas.calculado_em", None)  # recalcula com os limites novos


@dataclass
class Alert:
    level: str  # warn | info
    title: str
    detail: str
    link: str | None = None
    key: str = ""  # identifica o alerta: visto uma vez, só volta se mudar (novo dia, novo número…)


def _mk(key: str, level: str, title: str, detail: str, link: str | None = None) -> Alert:
    return Alert(level, title, detail, link, key)


def compute() -> list[Alert]:
    from .fila import build_queue
    from .goals import build_panel, month_start, now_br, today_br
    from .mix import channel_mix, fuel
    from .pipeline import pipeline_stats, pipelines_with_deals

    limits = settings()
    alerts: list[Alert] = []
    today = today_br()

    # 1. Atividade do SDR abaixo do esperado até agora
    panel = build_panel(month_start(today))
    if now_br().hour >= limits["atividade_hora"]:
        for plan in panel.sdrs:
            if plan.expected_now and plan.today_calls < plan.expected_now * limits["atividade_pct"] / 100:
                alerts.append(_mk(f"ritmo:{plan.owner_id}:{today}", "warn", f"{plan.name} abaixo do ritmo de hoje",
                                    f"{plan.today_calls} ligação(ões) de {plan.expected_now} esperadas até agora "
                                    f"(meta do dia: {plan.calls_per_day}).", url_for("goals.index")))

    # 2-4. Pipeline: saldo de reposição, cobertura e negócios parados
    for pipeline, open_count in pipelines_with_deals():
        if not open_count:
            continue
        stats = pipeline_stats(pipeline)
        link = url_for("pipeline.index", funil=pipeline.id)
        if stats.negative_streak >= 2:
            alerts.append(_mk(f"saldo:{pipeline.id}:{today.isocalendar()[1]}", "warn", f"Saldo de reposição negativo em {pipeline.name}",
                                f"Há {stats.negative_streak} semanas seguidas saem mais negócios do que entram.", link))
        if stats.coverage_ok is False:
            alerts.append(_mk(f"cobertura:{pipeline.id}:{today}", "warn", f"Cobertura baixa em {pipeline.name}",
                                f"{stats.coverage:.1f}x da meta, abaixo do mínimo de {stats.coverage_target:.1f}x."
                                .replace(".", ","), link))
        if stats.stale_total:
            alerts.append(_mk(f"parados:{pipeline.id}:{today}", "info", f"{stats.stale_total} negócio(s) parado(s) em {pipeline.name}",
                                f"Sem mudar de etapa há mais de {stats.stale_limit} dias.", link + "#parados"))

    # 5. Leads A sem toque há muito tempo
    queue = build_queue(today)
    limit_day = today - timedelta(days=limits["tier_a_dias"])
    forgotten = [i for i in queue.items if i.tier.key == "A" and i.attempts and i.last_contact
                 and i.last_contact < limit_day]
    if forgotten:
        alerts.append(_mk(f"tier_a:{today}", "warn", f"{len(forgotten)} lead(s) A sem toque há mais de {limits['tier_a_dias']} dias",
                            "Estão na fila esperando: " + ", ".join(i.name for i in forgotten[:5])
                            + ("…" if len(forgotten) > 5 else "."), url_for("fila.index")))

    # 6. Descartados cedo demais (últimos 30 dias)
    since = today - timedelta(days=30)
    discards = ContactOutcome.query.filter(ContactOutcome.outcome.in_(DISCARD_OUTCOMES),
                                           ContactOutcome.created_at >= since).all()
    phones = list({o.phone for o in discards})
    activity_days: dict[str, list] = {}
    if phones:
        for phone, day in db.session.execute(select(Activity.phone, Activity.contact_date)
                                             .where(Activity.phone.in_(phones))):
            activity_days.setdefault(phone, []).append(day)
    early = []
    for outcome in discards:
        attempts = sum(1 for day in activity_days.get(outcome.phone, []) if day <= outcome.created_at.date())
        if attempts < limits["descarte_min"] and outcome.outcome == "sem_perfil":
            early.append((outcome, attempts))
    if early:
        who = ", ".join(f"{o.user.display_name if o.user else '?'} ({a} tentativa(s))" for o, a in early[:4])
        alerts.append(_mk(f"descarte:{len(early)}:{max(o.id for o, _ in early)}", "info",
                            f"{len(early)} lead(s) descartado(s) como sem perfil com menos de "
                                  f"{limits['descarte_min']} tentativas", f"Nos últimos 30 dias: {who}.",
                            url_for("fila.index")))

    # 7. Dependência de um canal
    mix = channel_mix()
    for channel, share in ((c, mix.share(c)) for c in mix.touches):
        if mix.total_touches >= 20 and share > limits["canal_pct"]:
            from .models import CHANNELS
            alerts.append(_mk(f"canal:{channel}:{today.isocalendar()[1]}", "info", f"{CHANNELS[channel]} com {share:.0f}% dos toques",
                                "A prospecção está dependendo de um canal só (últimos 30 dias).",
                                url_for("goals.index") + "#mix"))

    # 8. Combustível das bases
    gas = fuel()
    if gas.days is not None and gas.days < limits["combustivel_dias"]:
        alerts.append(_mk(f"combustivel:{today.isocalendar()[1]}", "warn", f"Leads novos para só {gas.days:.0f} dia(s) útil(eis)",
                            f"{gas.fresh} telefone(s) nunca trabalhados no ritmo atual: importe ou envie novas bases.",
                            url_for("goals.index") + "#combustivel"))
    # 9. Leads no pré-vendas sem SDR responsável
    from .reconcile import leads_without_sdr
    orphans = leads_without_sdr()
    if orphans:
        from collections import Counter

        from .models import PipedriveUser
        owners = Counter(o.owner_id for o in orphans)
        names = {u.id: u.name for u in PipedriveUser.query.filter(PipedriveUser.id.in_([o for o in owners if o] or [0]))}
        who = ", ".join(f"{names.get(o, 'sem dono')} ({n})" for o, n in owners.most_common(4))
        alerts.append(_mk(f"sem_sdr:{len(orphans)}:{today.isoformat()}", "warn",
                          f"{len(orphans)} lead(s) no pré-vendas sem SDR responsável",
                          f"Negócios abertos cujo dono não é SDR: {who}.",
                          url_for("goals.conference_view") + "#leads"))
    return alerts


REFRESH_MINUTES = 15


def refresh(force: bool = False) -> None:
    """Recalcula e guarda os alertas, no máximo a cada 15 minutos (ou na hora, com force)."""
    last = AppSetting.get("alertas.calculado_em")
    if not force and last:
        try:
            if utcnow() - datetime.fromisoformat(last) < timedelta(minutes=REFRESH_MINUTES):
                return
        except ValueError:
            pass
    items = compute()
    StoredAlert.query.delete(synchronize_session=False)
    for alert in {a.key: a for a in items}.values():
        db.session.add(StoredAlert(key=alert.key[:160], level=alert.level, title=alert.title[:255],
                                   detail=alert.detail, link=alert.link))
    AppSetting.put("alertas.calculado_em", utcnow().isoformat(timespec="seconds"))
    db.session.commit()


def _unseen_query(user_id: int):
    seen = select(AlertSeen.key).where(AlertSeen.user_id == user_id)
    return StoredAlert.query.filter(StoredAlert.key.notin_(seen))


def unseen(user_id: int) -> list[StoredAlert]:
    return _unseen_query(user_id).order_by(StoredAlert.level.desc(), StoredAlert.title).all()


def unseen_count(user_id: int) -> int:
    """Para o sino do menu: uma consulta só, sem recalcular nada."""
    try:
        return _unseen_query(user_id).count()
    except Exception:  # o menu nunca pode quebrar por causa do sino
        db.session.rollback()
        return 0


def mark_seen(user_id: int, keys: list[str]) -> None:
    known = {k for (k,) in db.session.query(AlertSeen.key).filter(AlertSeen.user_id == user_id,
                                                                  AlertSeen.key.in_(keys or [""]))}
    for key in set(keys) - known:
        db.session.add(AlertSeen(user_id=user_id, key=key))
    db.session.commit()

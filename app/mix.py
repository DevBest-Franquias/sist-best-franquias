"""Mix de canais (prospecção balanceada): quanto de cada canal foi usado nos toques e de qual
canal veio o último toque antes de cada reunião."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select

from .goals import milestone_dates, today_br
from .models import CHANNELS, DISCARD_OUTCOMES, Activity, Contact, ContactOutcome, PipedriveDeal, PipedrivePerson, db
from .pipedrive import milestone_stage, to_brasilia

DEFAULT_DAYS = 30
CONCENTRATION_LIMIT = 60.0  # um canal acima disso = dependência de um canal só


@dataclass
class ChannelMix:
    start: date
    end: date
    touches: dict = field(default_factory=dict)
    meetings: dict = field(default_factory=dict)
    meetings_unknown: int = 0

    @property
    def total_touches(self) -> int:
        return sum(self.touches.values())

    @property
    def total_meetings(self) -> int:
        return sum(self.meetings.values())

    def share(self, channel: str, kind: str = "touches") -> float:
        values = getattr(self, kind)
        total = sum(values.values())
        return 100.0 * values.get(channel, 0) / total if total else 0.0

    @property
    def dominant(self) -> tuple[str, float] | None:
        """Canal acima do limite nos toques, se houver."""
        for channel in CHANNELS:
            share = self.share(channel)
            if share > CONCENTRATION_LIMIT:
                return channel, share
        return None


def channel_mix(days: int = DEFAULT_DAYS, start: date | None = None, end: date | None = None) -> ChannelMix:
    """Toques por canal e canal do último toque antes de cada reunião. Com start/end, o período do painel (o mês
    selecionado); sem eles, os últimos `days` dias até hoje (alertas)."""
    if start is None or end is None:
        end = today_br()
        start = end - timedelta(days=days - 1)
    mix = ChannelMix(start=start, end=end, touches={c: 0 for c in CHANNELS}, meetings={c: 0 for c in CHANNELS})
    for channel, count in db.session.execute(
            select(Activity.channel, func.count()).where(Activity.contact_date >= start, Activity.contact_date <= end)
            .group_by(Activity.channel)):
        if channel in mix.touches:
            mix.touches[channel] = count

    # Reuniões do período: canal do último toque (em qualquer base) antes da reunião
    reached = milestone_dates(milestone_stage("reuniao"))
    if not reached:
        return mix
    person_of = dict(db.session.execute(select(PipedriveDeal.id, PipedriveDeal.person_id)
                                        .where(PipedriveDeal.id.in_(list(reached)))).all())
    phones_of = {p.id: p.phone_list for p in PipedrivePerson.query.filter(
        PipedrivePerson.id.in_([p for p in person_of.values() if p] or [0]))}
    period = {deal_id: to_brasilia(when).date() for deal_id, (when, _owner) in reached.items()
              if start <= to_brasilia(when).date() <= end}
    wanted = {phone for deal_id in period for phone in phones_of.get(person_of.get(deal_id), [])}
    touches_of: dict[str, list] = {}
    if wanted:  # uma consulta só para os toques de todas as pessoas com reunião
        for phone, day, channel, activity_id in db.session.execute(
                select(Activity.phone, Activity.contact_date, Activity.channel, Activity.id)
                .where(Activity.phone.in_(wanted))):
            touches_of.setdefault(phone, []).append((day, activity_id, channel))
    for deal_id, day in period.items():
        candidates = [t for phone in phones_of.get(person_of.get(deal_id), []) for t in touches_of.get(phone, [])
                      if t[0] <= day]
        last = max(candidates)[2] if candidates else None
        if last in mix.meetings:
            mix.meetings[last] += 1
        else:
            mix.meetings_unknown += 1
    return mix


# ------------------------------------------------------------ combustível

@dataclass
class Fuel:
    fresh: int  # telefones das bases ainda nunca trabalhados (fora convertidos e descartados)
    in_cadence: int  # já começaram e ainda têm toques pela frente
    new_per_day: float  # telefones tocados pela primeira vez por dia útil (últimos 30 dias)

    @property
    def days(self) -> float | None:
        return self.fresh / self.new_per_day if self.new_per_day else None


def fuel(days: int = DEFAULT_DAYS) -> Fuel:
    """Quantos dias de leads novos as bases ainda têm, no ritmo de abordagem dos últimos 30 dias.
    Conta direto no banco (sem montar a fila): telefones das bases nunca tocados e fora dos descartados."""
    from .cadence import max_attempts
    from .goals import workdays

    touched = (select(Activity.phone, func.count().label("n")).where(Activity.phone.isnot(None))
               .group_by(Activity.phone).subquery())
    closed = select(ContactOutcome.phone).where(ContactOutcome.outcome.in_(DISCARD_OUTCOMES | {"reuniao"}))
    phones = (select(Contact.phone, touched.c.n).outerjoin(touched, touched.c.phone == Contact.phone)
              .where(Contact.phone.notin_(closed)).distinct().subquery())
    fresh = db.session.scalar(select(func.count()).select_from(phones).where(phones.c.n.is_(None))) or 0
    in_cadence = db.session.scalar(select(func.count()).select_from(phones)
                                   .where(phones.c.n > 0, phones.c.n < max_attempts())) or 0
    end = today_br()
    start = end - timedelta(days=days - 1)
    first_touch = (select(Activity.phone, func.min(Activity.contact_date).label("first"))
                   .where(Activity.phone.isnot(None)).group_by(Activity.phone).subquery())
    new = db.session.scalar(select(func.count()).select_from(first_touch)
                            .where(first_touch.c.first >= start, first_touch.c.first <= end)) or 0
    business_days = max(workdays(start, end), 1)
    return Fuel(fresh=fresh, in_cadence=in_cadence, new_per_day=new / business_days)

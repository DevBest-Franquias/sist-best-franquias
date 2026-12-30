"""Metas e KPI’s (kpis.py): a tela de Liderança (acompanhar por área ou por colaborador, e definir) e as ações dela."""

from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..goals import now_br
from ..models import db
from . import bp, crm, kpis, metas, resultados, tv
from .models import V2Kpi

YEARS = range(2000, 2101)


def _shift(month: date, step: int) -> date:
    index = month.year * 12 + month.month - 1 + step
    return date(index // 12, index % 12 + 1, 1)


def _month(raw: str | None) -> date | None:
    try:
        year, month = (raw or "").split("-")
        value = date(int(year), int(month), 1)
    except ValueError:
        return None
    return value if value.year in YEARS else None


def _kpi(kpi_id: int | None) -> V2Kpi:
    kpi = V2Kpi.query.filter_by(id=kpi_id, active=True).first() if kpi_id else None
    if kpi is None or kpi.area not in kpis.AREAS:
        abort(404)
    return kpi


def define_url(area: str, year: int | None = None, anchor: str = "") -> str:
    return url_for("v2.block_tab", block="gestao", tab="metas", ver="definir", area=area, ano=year) + anchor


def page() -> dict:
    """Contexto de /v2/gestao/metas: ver=definir (as metas do ano de uma área) ou acompanhar (o mês, por área ou por
    colaborador)."""
    today = now_br().date()
    this_month = today.replace(day=1)
    area = request.args.get("area") if request.args.get("area") in kpis.AREAS else ""
    common = {"areas": kpis.AREAS, "area": area, "slug": kpis.slug, "text_of": kpis.text_of,
              "month_names": resultados.MONTHS, "today": today, "crm_can": crm.secoes.can}
    if request.args.get("ver") == "diarias":
        return {**common, "op_tab": "diarias", "day_goals": tv.goals()}
    if request.args.get("ver") == "definir":
        year = request.args.get("ano", type=int) or today.year
        if year not in YEARS:
            abort(404)
        area = area or "sdr"
        views = kpis.load(year, area)[area]
        return {**common, "op_tab": "definir", "area": area, "year": year, "views": views, "months": metas.MONTHS,
                "people": kpis.people_of(area, views), "vis": resultados.config()["vis"].get(area),
                "ind": resultados.IND.get(area)}
    month = _month(request.args.get("mes")) or this_month
    months = [_shift(this_month, step) for step in range(2, -12, -1)]
    if month not in months:
        month = this_month
    who = request.args.get("pessoa", "")
    by = "colaborador" if who or request.args.get("por") == "colaborador" else "area"
    loaded, period = kpis.load(month.year), kpis.Period(month, today)
    parts, person = [], None
    for key, info in kpis.AREAS.items():
        if area and key != area:
            continue
        views = loaded[key]
        people = kpis.people_of(key, views, month.month)
        part = {"key": key, **info, "people": people, "n": len(people), "has": any(v.area_target(month.month) is not None for v in views)}
        if who:
            chosen = next((p for p in people if p["key"] == who), None)
            if chosen is None:
                continue
            person = chosen
            part["cards"] = period.cards(views, who)
        elif by == "area":
            part["cards"] = period.cards(views)
            # sem meta, o SDR e o closer seguem com os números do mês de cada um (como na tela antiga da operação)
            part["table"] = period.table(key, views, people) if people and (part["has"] or kpis.METRICS[key]) else None
        elif part["has"]:
            part["each"] = [(p, period.cards(views, p["key"])) for p in people]
        parts.append(part)
    if who and person is None:
        abort(404)
    return {**common, "op_tab": "acompanhar", "month": month, "months_list": months, "by": by, "who": who,
            "person": person, "parts": parts, "period": period}


# ------------------------------------------------------------------ definir

def _numbers(names: dict[str, str]) -> dict[str, float | None]:
    """Campos -> números; um texto que não é número recusa tudo."""
    out = {}
    for key, field in names.items():
        try:
            out[key] = metas.parse_number(request.form.get(field))
        except ValueError:
            raise kpis.Refused("Use números, por exemplo 12 ou 12,5.") from None
    return out


def _indicators() -> tuple[date | None, date | None, dict[str, float]]:
    """Período e indicador do time ("") e de cada colaborador, iguais em Nova meta e Novo KPI (2.0.0-alfa.266)."""
    start, end = _month(request.form.get("de")), _month(request.form.get("ate"))
    active = {u.id for u in crm.team_choices()}
    fields = {"": "meta_area"} | {f"u{i}": f"meta_u{i}" for i in active if f"meta_u{i}" in request.form}
    values = {k: v for k, v in _numbers(fields).items() if v is not None}
    other, extra = request.form.get("outra", type=int), _numbers({"valor": "meta_outra"})["valor"]
    if extra is not None:
        if other not in active:
            raise kpis.Refused("Escolha quem é a outra pessoa.")
        values[f"u{other}"] = extra
    if values and (start is None or end is None):
        raise kpis.Refused("Escolha o período.")
    if values and end < start:
        raise kpis.Refused("O último mês vem antes do primeiro.")
    return start, end, values


def _indicator_fields(parts: dict, first: date) -> dict:
    """O que os campos de _meta_valores.html usam."""
    today = now_br().date()
    return {"parts": parts, "first": first, "last": date(first.year, 12, 1), "month_names": resultados.MONTHS,
            "months": [_shift(date(min(first.year, today.year), 1, 1), i) for i in range(12 * (abs(first.year - today.year) + 2))],
            "units": kpis.UNITS, "everyone": crm.team_choices()}


def _first_month() -> date:
    """O mês do endereço (`mes`) ou o atual; com `ano` de outro ano, janeiro dele."""
    today = now_br().date()
    first, year = _month(request.args.get("mes")) or today.replace(day=1), request.args.get("ano", type=int)
    return date(year, 1, 1) if year in YEARS and year != first.year else first


@bp.route("/gestao/metas/nova", methods=["GET", "POST"])
def goal_new():
    """Nova meta: a área, o objetivo, a descrição, o período e o indicador (valor) da área e de cada colaborador."""
    area = request.values.get("area", "")
    if request.method == "POST":
        if area not in kpis.AREAS:
            abort(400)
        try:
            start, end, values = _indicators()
            if not values:
                raise kpis.Refused("Preencha o indicador da área ou de pelo menos um colaborador.")
            kpi = kpis.find_or_create(area, request.form.get("indicador", ""), request.form.get("nome", ""),
                                      request.form.get("unidade", ""), request.form.get("sentido") == "menor")
            if "descricao" in request.form:
                kpi.note = kpis.note_of(request.form["descricao"])
            kpis.set_range(kpi, start, end, values, current_user.id)
        except kpis.Refused as refused:
            kpis.db.session.rollback()
            flash(str(refused), "error")
            return redirect(url_for("v2.goal_new", area=area))
        flash(f"Meta de {kpi.name} salva em {kpis.AREAS[area]['label']}.", "success")
        return redirect(define_url(area, start.year, f"#kpi-{kpi.id}"))
    first = _first_month()
    chosen = V2Kpi.query.filter_by(id=request.args.get("kpi", type=int), active=True).first()
    if chosen and chosen.area in kpis.AREAS:
        area = chosen.area
    loaded = kpis.load(first.year)
    parts = {key: {**info, "metrics": kpis.METRICS[key], "manual": [v for v in loaded[key] if not v.measured],
                   "notes": {v.row.metric: v.row.note for v in loaded[key] if v.measured},
                   "people": kpis.members(key)} for key, info in kpis.AREAS.items()}
    return render_template("v2/meta_nova.html", area=area if area in kpis.AREAS else "sdr", **_indicator_fields(parts, first),
                           chosen=(f"m:{chosen.metric}" if chosen.metric else f"k:{chosen.id}") if chosen else "")


@bp.route("/gestao/metas/kpi", methods=["GET", "POST"])
def goal_kpi_new():
    """Novo KPI (2.0.0-alfa.177): um número da área para acompanhar todo mês, com ou sem meta. O indicador do time e o
    de cada colaborador já podem ser preenchidos aqui, como em Nova meta (2.0.0-alfa.266)."""
    area, year = request.values.get("area", ""), request.values.get("ano", type=int)
    if request.method == "POST":
        if area not in kpis.AREAS:
            abort(400)
        try:
            start, end, values = _indicators()  # antes de criar: um valor errado não deixa o KPI pela metade
            kpi = kpis.create_kpi(area, request.form.get("nome", ""), request.form.get("descricao", ""),
                                  request.form.get("unidade", ""), request.form.get("sentido") == "menor")
            if values:
                kpis.set_range(kpi, start, end, values, current_user.id)
                year = start.year
        except kpis.Refused as refused:
            kpis.db.session.rollback()
            flash(str(refused), "error")
            return redirect(url_for("v2.goal_kpi_new", area=area, ano=year))
        flash(f"KPI {kpi.name} criado em {kpis.AREAS[area]['label']}.", "success")
        return redirect(define_url(area, year if year in YEARS else None, f"#kpi-{kpi.id}"))
    area = area if area in kpis.AREAS else "sdr"
    return render_template("v2/kpi_novo.html", area=area, year=year, back=define_url(area, year),
                           **_indicator_fields({k: {**info, "people": kpis.members(k)} for k, info in kpis.AREAS.items()},
                                               _first_month()))


@bp.route("/gestao/metas/diarias", methods=["POST"])
def save_goals_day():
    """Metas diárias do time (2.0.0-alfa.238), usadas na Dashboard TV."""
    if tv.save_goals(request.form):
        db.session.commit()
        flash("Metas diárias salvas.", "success")
    else:
        flash("Informe cada meta do dia com um número inteiro, por exemplo 80.", "error")
    return redirect(url_for("v2.block_tab", block="gestao", tab="metas", ver="diarias"))


@bp.route("/gestao/metas/salvar", methods=["POST"])
def save_goals():
    """A grade de um indicador: 12 meses da área e de cada colaborador."""
    year, kpi = request.form.get("ano", type=int), _kpi(request.form.get("kpi", type=int))
    if year not in YEARS:
        abort(400)
    values: dict[str, dict] = {}
    wrong = 0
    for key, raw in request.form.items():
        if not key.startswith("m:"):
            continue
        parts = key.split(":")
        if len(parts) != 3 or not metas.DOC_ID.match(parts[1]) or not parts[2].isdigit() or int(parts[2]) > 11:
            abort(400)
        try:
            values.setdefault(parts[1], {})[int(parts[2])] = metas.parse_number(raw)
        except ValueError:
            wrong += 1
    if wrong:
        flash(f"{wrong} valor(es) não são números válidos e nada foi salvo. Use, por exemplo, 12 ou 12,5.", "error")
    else:
        changed = kpis.save_year(kpi, year, values, current_user.id)
        flash(f"Metas de {kpi.name} em {year} salvas." if changed else "Nada mudou nas metas.", "success")
    return redirect(define_url(kpi.area, year, f"#kpi-{kpi.id}"))


@bp.route("/gestao/metas/<int:kpi_id>/editar", methods=["GET", "POST"])
def goal_edit(kpi_id):
    """Descrição de qualquer objetivo; nome, unidade e sentido dos que são lançados à mão."""
    kpi = _kpi(kpi_id)
    year = request.values.get("ano", type=int)
    if request.method == "POST":
        try:
            kpis.edit(kpi, request.form.get("nome", ""), request.form.get("descricao", ""),
                      request.form.get("unidade", ""), request.form.get("sentido") == "menor")
        except kpis.Refused as refused:
            flash(str(refused), "error")
            return redirect(url_for("v2.goal_edit", kpi_id=kpi.id, ano=year))
        flash(f"{kpi.name} atualizado.", "success")
        return redirect(define_url(kpi.area, year, f"#kpi-{kpi.id}"))
    return render_template("v2/meta_editar.html", kpi=kpi, units=kpis.UNITS, year=year, back=define_url(kpi.area, year))


@bp.route("/gestao/metas/<int:kpi_id>/excluir", methods=["POST"])
def goal_delete(kpi_id):
    kpi = _kpi(kpi_id)
    kpis.remove(kpi)
    flash(f"{kpi.name} saiu das metas de {kpis.AREAS[kpi.area]['label']}.", "success")
    return redirect(define_url(kpi.area, request.form.get("ano", type=int)))


@bp.route("/gestao/metas/<int:kpi_id>/resultado", methods=["GET", "POST"])
def goal_result(kpi_id):
    """Lançar o resultado do mês de um indicador que o BestPipe não mede."""
    kpi, month = _kpi(kpi_id), _month(request.values.get("mes"))
    if kpi.metric or month is None:
        abort(404)
    view = next(v for v in kpis.load(month.year, kpi.area)[kpi.area] if v.id == kpi.id)
    people = kpis.people_of(kpi.area, [view], month.month)
    if request.method == "POST":
        try:
            values = _numbers({p: f"r_{kpis.slug(p)}" for p in ["", *(x["key"] for x in people)]
                               if f"r_{kpis.slug(p)}" in request.form})
        except kpis.Refused as refused:
            flash(str(refused), "error")
            return redirect(url_for("v2.goal_result", kpi_id=kpi.id, mes=month.strftime("%Y-%m")))
        kpis.save_results(kpi, month, values, current_user.id)
        flash(f"Resultado de {kpi.name} em {resultados.MONTHS[month.month - 1]} salvo.", "success")
        return redirect(url_for("v2.block_tab", block="gestao", tab="metas", mes=month.strftime("%Y-%m"),
                                area=request.form.get("area") or None))
    return render_template("v2/meta_resultado.html", kpi=kpi, view=view, people=people, month=month, slug=kpis.slug,
                           area=kpis.AREAS[kpi.area], area_key=request.args.get("area", ""), text_of=kpis.text_of,
                           month_names=resultados.MONTHS)


@bp.route("/gestao/metas/visibilidade", methods=["POST"])
def save_goal_vis():
    """O que o SDR e o closer veem nos próprios Metas e KPI’s (2.0.0-alfa.35; antes na aba de lá)."""
    if not crm.is_team():
        abort(403)
    resultados.save_from_form(request.form, current_user.id)
    flash("Salvo o que cada função vê.", "success")
    role = next((r for r in request.form.getlist("funcoes") if r in resultados.IND), "sdr")
    return redirect(define_url(role, request.form.get("ano", type=int), "#o-que-cada-um-ve"))

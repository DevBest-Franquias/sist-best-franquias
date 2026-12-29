"""Envio de COF no BestPipe. Fase 1: trazer os dados do envio-cof e conferir o acesso aos arquivos no R2
(Configurações → Dados e integrações). Fase 2: as telas do time (Comercial → COF; regras em cof_telas.py). Fase 4:
criar a COF, mandar o link, mudar negociação e status e excluir (regras em cof_envio.py). O que grava só funciona
depois da virada (chave das páginas do candidato); antes dela "Nova COF" só gera a prévia do PDF."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..models import db
from . import bp, cof_arquivos, cof_copia, cof_telas


def status() -> dict:
    """Para o quadro do envio de COF em Dados e integrações."""
    report = cof_copia.last_report()
    for item in (report, (report or {}).get("files")):
        if item and item.get("when"):
            item["when_br"] = _br(item["when"])
    return {"source": bool(cof_copia.source_url()), "env": cof_copia.ENV, "r2": cof_arquivos.configured(),
            "bucket": cof_arquivos.settings()["bucket"], "report": report,
            "can_copy": bool(current_user.is_authenticated and current_user.is_master)}


VIRADA_EM, VIRADA_POR = "cof.virada_em", "cof.virada_por"


def virada() -> dict:
    """Quadro da virada (fase 5) em Dados e integrações: situação da chave e o que conferir antes de ligar."""
    from ..models import AppSetting, User
    from . import cof_envio, cof_formulario_editor, cof_publico

    report = cof_copia.last_report() or {}
    files = report.get("files") or {}
    modelos = cof_envio.disponiveis()
    sem_login = [p.get("nome") or p.get("email") for p in report.get("people") or [] if not p.get("user_id")]
    itens = [
        {"ok": bool(cof_copia.source_url()), "obrigatorio": True, "titulo": "Banco do envio-cof configurado",
         "detalhe": "A cópia final lê os dados de lá na hora de ligar."},
        {"ok": cof_arquivos.configured(), "obrigatorio": True, "titulo": "Arquivos no R2 configurados",
         "detalhe": "Os PDFs da COF, dos modelos, contratos e aditivos ficam no mesmo bucket."},
        {"ok": bool(files) and not files.get("missing_count"), "obrigatorio": True,
         "titulo": "Arquivos conferidos no R2",
         "detalhe": (f"Conferidos em {files['when_br']}: faltam {files['missing_count']}." if files.get("missing_count")
                     else f"Conferidos em {files['when_br']}, todos no bucket." if files.get("when_br")
                     else "Use Conferir arquivos no R2.")},
        {"ok": any(modelos.values()), "obrigatorio": True, "depois_da_copia": True, "titulo": "Modelo de COF em uso",
         "detalhe": "Pelo menos um tipo com modelo: só ele aparece na Nova COF, como no envio-cof."},
        {"ok": all(modelos.values()), "obrigatorio": False, "titulo": "Modelo de COF para os dois tipos",
         "detalhe": ", ".join(f"{cof_telas.MODELO[k]}: {'ok' if v else 'falta (suba em Modelos de COF)'}"
                              for k, v in modelos.items())},
        {"ok": cof_formulario_editor.atual() is not None, "obrigatorio": True, "depois_da_copia": True,
         "titulo": "Formulário de qualificação publicado", "detalhe": "Os links de formulário mostram a versão atual."},
        {"ok": not sem_login, "obrigatorio": False, "titulo": "Todo mundo do envio-cof com login no BestPipe",
         "detalhe": ("Sem login: " + ", ".join(sem_login) + ". Os envios delas continuam aqui, mas elas não entram."
                     if sem_login else "Cada pessoa entra com o mesmo e-mail.")},
    ]
    quem = AppSetting.get(VIRADA_POR)
    user = db.session.get(User, int(quem)) if quem and quem.isdigit() else None
    em = AppSetting.get(VIRADA_EM)
    return {"ligado": cof_publico.ligado(), "itens": itens, "endereco": cof_publico.endereco_links(),
            "sem_login": sem_login_agora(),
            "pronto": all(i["ok"] for i in itens if i["obrigatorio"]),
            "em": _br(em) if em else None, "por": user.display_name if user else None}


def sem_login_agora() -> list[dict]:
    """Pessoas ativas do envio de COF sem login no BestPipe agora (nem ligado, nem com o mesmo e-mail).

    Ao contrário do relatório da cópia, que para de mudar depois da virada: criado o login com o mesmo e-mail, a
    pessoa sai da lista (e fica ligada a ele na primeira vez que usar a COF)."""
    from ..models import User
    from .cof_models import V2CofPessoa

    emails = {(e or "").strip().lower() for (e,) in db.session.query(User.email).all()}
    emails |= {(u or "").strip().lower() for (u,) in db.session.query(User.username).all()}
    return [{"nome": p.nome or p.email, "email": p.email, "master": p.papel == "master"}
            for p in V2CofPessoa.query.filter(V2CofPessoa.user_id.is_(None), V2CofPessoa.ativo.is_(True))
            .order_by(V2CofPessoa.nome).all()
            if p.email.strip().lower() not in emails]


@bp.route("/configuracoes/dados/cof/virada", methods=["POST"])
def data_cof_virada():
    """Liga (ou desliga) o envio de COF no BestPipe. Ligar faz a cópia final do envio-cof antes e só liga se ela
    conferir; desligar devolve o uso ao envio-cof (o que foi criado aqui depois da virada não vai para lá)."""
    from datetime import datetime, timezone

    from ..models import AppSetting
    from . import cof_publico

    if not current_user.is_master:
        abort(403)
    voltar = redirect(url_for("v2.data_integrations") + "#virada")
    if request.form.get("acao") == "desligar":
        if cof_publico.ligado():
            cof_publico.ligar(False)
            flash("Envio de COF desligado no BestPipe: as páginas do candidato voltaram a ser só prévia. O que foi "
                  "criado aqui desde a virada não existe no envio-cof.", "success")
        return voltar
    if cof_publico.ligado():
        return voltar
    if request.form.get("confirmo") != "1":
        flash("Confirme que ninguém está mais enviando COF pelo envio-cof.", "error")
        return voltar
    # modelos e formulário podem chegar com a própria cópia final: esses são conferidos depois dela
    if not all(i["ok"] for i in virada()["itens"] if i["obrigatorio"] and not i.get("depois_da_copia")):
        flash("Ainda há itens obrigatórios pendentes na lista da virada.", "error")
        return voltar
    try:  # cópia final: o que entrou no envio-cof até agora
        report = cof_copia.copy(user_id=current_user.id)
    except cof_copia.CopyError as exc:
        flash(f"A cópia final não rodou, então nada foi ligado. {exc}", "error")
        return voltar
    if not report["ok"]:
        flash(f"A cópia final achou {len(report['problems'])} diferença(s), então nada foi ligado. Veja a lista "
              "abaixo e tente de novo.", "error")
        return voltar
    if not virada()["pronto"]:  # modelos e formulário chegam com a cópia: confere de novo
        flash("Depois da cópia final ainda falta item obrigatório na lista da virada, então nada foi ligado.", "error")
        return voltar
    cof_publico.ligar(True)
    AppSetting.put(VIRADA_EM, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"))
    AppSetting.put(VIRADA_POR, str(current_user.id))
    db.session.commit()
    flash("Virada feita: cópia final conferida e o envio de COF ligado no BestPipe. Agora faça o envio-cof "
          "redirecionar para o BestPipe (passos abaixo).", "success")
    return voltar


@bp.route("/configuracoes/dados/cof/endereco", methods=["POST"])
def data_cof_endereco():
    """Domínio dos links mandados ao candidato (o do envio-cof, depois que ele passa a apontar para o BestPipe)."""
    import re

    from ..models import AppSetting
    from . import cof_publico

    if not current_user.is_master:
        abort(403)
    valor = (request.form.get("endereco") or "").strip().rstrip("/").lower()
    if valor and not re.fullmatch(r"https://[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", valor):
        flash("Use só o endereço, começando com https:// (ex.: https://cof.seudominio.com.br).", "error")
    else:
        AppSetting.put(cof_publico.ENDERECO_LINKS, valor)
        db.session.commit()
        flash(f"Os links novos para o candidato saem em {valor}." if valor else
              "Os links novos para o candidato saem no endereço do BestPipe.", "success")
    return redirect(url_for("v2.data_integrations") + "#virada")


def _br(iso: str) -> str:
    from datetime import datetime

    from ..pipedrive import to_brasilia

    try:
        return to_brasilia(datetime.fromisoformat(iso)).strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        return iso


@bp.route("/configuracoes/dados/cof/copiar", methods=["POST"])
def data_cof_copy():
    """Traz (de novo) os dados do envio-cof. Só o admin master: lê o banco antigo e grava nas tabelas v2_cof_."""
    if not current_user.is_master:
        abort(403)
    from . import cof_publico

    if cof_publico.ligado():  # depois da virada o BestPipe é que grava: a cópia de lá sobrescreveria o que veio
        flash("As páginas do candidato já estão ligadas no BestPipe: a cópia do envio-cof não roda mais.", "error")
        return redirect(url_for("v2.data_integrations") + "#cof")
    try:
        report = cof_copia.copy(user_id=current_user.id)
    except cof_copia.CopyError as exc:
        flash(str(exc), "error")
    else:
        total = sum(t["added"] for t in report["tables"])
        changed = sum(t["updated"] for t in report["tables"])
        if report["ok"]:
            flash(f"Dados do envio-cof trazidos e conferidos: {total} linha(s) nova(s), {changed} atualizada(s).",
                  "success")
        else:
            flash(f"Dados trazidos, mas a conferência achou {len(report['problems'])} diferença(s). Veja em "
                  "Configurações → Dados e integrações.", "error")
    if request.form.get("voltar") == "cof":
        return redirect(url_for("v2.cof_envios"))
    return redirect(url_for("v2.data_integrations") + "#cof")


@bp.route("/configuracoes/dados/cof/arquivos", methods=["POST"])
def data_cof_files():
    """Testa o acesso ao bucket e confere se os PDFs das tabelas existem no R2."""
    if not (current_user.is_admin or current_user.is_master):
        abort(403)
    ok, message = cof_arquivos.check()
    if not ok:
        flash(message, "error")
        return redirect(url_for("v2.data_integrations") + "#cof")
    try:
        files = cof_copia.check_files()
    except cof_arquivos.R2Error as exc:
        flash(str(exc), "error")
    else:
        if files["missing_count"]:
            flash(f"{message} Faltam {files['missing_count']} de {files['checked']} arquivo(s) conferido(s).", "error")
        else:
            flash(f"{message} Os {files['checked']} arquivo(s) conferido(s) estão no bucket.", "success")
    return redirect(url_for("v2.data_integrations") + "#cof")


# ------------------------------------------------------------------ telas do time (fase 2, só consulta)

def _envio(envio_id: str):
    item = cof_telas.envio(envio_id)
    if item is None:
        abort(404)
    return item


@bp.route("/cof/")
def cof_envios():
    from . import crm
    from .models import V2Lead

    f = cof_telas.filtros(request.args)
    rows, total = cof_telas.listar(f)
    ids = {e.lead_id for e, _m in rows if e.lead_id}
    leads = {x.id for x in V2Lead.query.filter(V2Lead.id.in_(ids)) if crm.can_see(x)} if ids else set()
    return render_template("v2/cof_envios.html", rows=rows, total=total, f=f, resumo=cof_telas.resumo(f), leads=leads,
                           people=cof_telas.pessoas(), remetentes=cof_telas.remetentes(), t=cof_telas,
                           per_page=cof_telas.POR_PAGINA, report=cof_copia.last_report(), status=status(),
                           filtered=any(v for k, v in f.items() if k != "pagina"), ligado=_ligado())


def _email(item, modelo, form_ok: bool, assinatura: str | None = None) -> dict:
    """O e-mail da COF do candidato. Sem o link do formulário quando já foi preenchido: o parágrafo dele sai."""
    from . import cof_envio, cof_mensagens

    return cof_mensagens.email_cof(
        item.nome_completo, cof_envio.link(item), cof_envio.MODELO.get(modelo.tipo) if modelo else None,
        None if item.qualificacao_preenchida_em or not form_ok else cof_envio.link_formulario(item),
        assinatura=assinatura)


def _lead_da_cof(item, lead_id):
    """O lead da ficha de onde veio o pedido, se a COF aparece nela e a pessoa vê o lead; senão, o lead ligado à COF."""
    from . import crm

    lead = _lead(lead_id)
    if lead is not None and crm.can_see(lead) and item.id in {c.id for c in cof_telas.do_lead(lead)}:
        return lead
    return _lead(item.lead_id)


def _texto_whatsapp(item, lead) -> str:
    """A mensagem do WhatsApp da COF, para copiar depois do envio (2.0.0-alfa.221)."""
    from . import cof_envio

    modelo = db.session.get(cof_telas.V2CofModelo, item.modelo_cof_id)
    return cof_envio.mensagem_whatsapp(item, modelo.tipo if modelo else None, lead)


def _whatsapp(item, modelo, lead=None) -> str:
    """Conversa do WhatsApp com a mensagem da COF. É a única forma de enviar (2.0.0-alfa.201): o clique é a data de envio."""
    from . import cof_envio, cof_mensagens

    return cof_mensagens.link_whatsapp(item.telefone, cof_envio.mensagem_whatsapp(item, modelo.tipo if modelo else None, lead))


def da_ficha(lead, cofs: list) -> dict:
    """Formulário de qualificação e contratos do lead, para as seções 4 e 5 da ficha do closer (2.0.0-alfa.170). Vale a COF
    com o formulário preenchido; sem nenhuma, a mais recente."""
    from . import cof_envio, crm, ficha_status

    item = next((c for c in cofs if c.qualificacao_preenchida_em), cof_telas.atual(cofs))
    if item is None:
        return {"envio": None, "status": "Pendente", "cor": "red", "link": None, "manda": False, "documentos": [], "textos": {},
                "contrato": ficha_status.contrato(lead, [])}
    if item.qualificacao_preenchida_em:
        status, cor = "Preenchido", "green"
    elif item.qualificacao_aberta_em:
        status, cor = "Aberto", "amber"
    elif item.qualificacao_enviada_em:
        status, cor = "Enviado", "amber"
    else:
        status, cor = "Pendente", "red"
    people = cof_telas.pessoas()
    docs = sorted((d for c in cofs for d in cof_telas.documentos(c, people)), key=lambda d: d.gerado_em, reverse=True)
    libera = _ligado() and cof_envio.no_pipeline(lead) and not item.qualificacao_preenchida_em
    return {"envio": item, "status": status, "cor": cor, "documentos": docs,
            "contrato": ficha_status.contrato(lead, docs), "manda": crm.can_work_sales(lead),
            "tempo": cof_telas.tempo_formulario(item), "textos": {c.id: _texto_whatsapp(c, lead) for c in cofs if c.mandado_em and not c.cancelada_em},
            "link": cof_envio.link_formulario(item) if libera else None}


@bp.route("/cof/envios/<envio_id>/formulario/whatsapp", methods=["POST"])
def cof_formulario_whatsapp(envio_id):
    """Enviar o formulário de qualificação por WhatsApp, da ficha do lead: marca como enviado e abre a conversa."""
    from flask import jsonify

    from . import atividades, cof_envio, cof_mensagens, crm

    item, lead = _envio(envio_id), _lead(request.form.get("lead"))
    if not _ligado() or lead is None or not crm.can_see(lead) or item.id not in {c.id for c in cof_telas.do_lead(lead)}:
        abort(404)
    if not crm.can_work_sales(lead):
        abort(403)
    back = url_for("v2.crm_lead", lead_id=lead.id, _anchor="formulario")
    phone = lead.phone or item.telefone
    if not cof_envio.no_pipeline(lead) or item.qualificacao_preenchida_em or not phone:
        flash("O formulário já foi preenchido." if item.qualificacao_preenchida_em else
              "Este lead não tem telefone." if not phone else
              "O formulário só é enviado para leads que estão no pipeline do closer.", "error")
        return redirect(back)
    url = cof_mensagens.link_whatsapp(phone, cof_envio.mensagem_formulario(item))
    atividades.message_sent(lead, current_user.id, again=item.status_qualificacao != "nao_enviada")
    db.session.commit()
    if item.status_qualificacao == "nao_enviada":
        cof_envio.alterar_situacao(item, "status_qualificacao", "enviada", cof_envio.pessoa_de(current_user))
    if request.headers.get("X-Modal-Form") == "1":
        return jsonify(whatsapp=url, location=back)
    return redirect(url)


@bp.route("/cof/envios/<envio_id>/gerada")
def cof_gerada(envio_id):
    """Janela que abre depois de Gerar COF na ficha do lead: enviar e ver, sem sair da ficha (2.0.0-alfa.95)."""
    item = _envio(envio_id)
    if not _ligado() or item.cancelada_em:
        abort(404)
    lead = _lead(item.lead_id)
    return render_template("v2/cof_gerada.html", e=item,
                           back=url_for("v2.crm_lead", lead_id=lead.id) if lead else url_for("v2.cof_envios"))


@bp.route("/cof/envios/<envio_id>/email/copiar")
def cof_email_copiar(envio_id):
    """Enviar por e-mail (2.0.0-alfa.221): janela com o assunto e o corpo do e-mail para copiar. Não marca a data de envio."""
    from . import cof_envio, crm

    item = _envio(envio_id)
    if not _ligado() or item.cancelada_em:
        abort(404)
    lead = _lead_da_cof(item, request.args.get("lead"))
    if lead is not None and not crm.can_see(lead):
        abort(404)
    modelo = db.session.get(cof_telas.V2CofModelo, item.modelo_cof_id)
    return render_template("v2/cof_email.html", e=item, email=_email(item, modelo, cof_envio.formulario_liberado(item, lead)),
                           back=_na_ficha(item))


@bp.route("/cof/envios/<envio_id>/whatsapp", methods=["POST"])
def cof_whatsapp(envio_id):
    """Enviar pelo WhatsApp (2.0.0-alfa.183): marca a COF como enviada ao candidato e abre a conversa."""
    from flask import jsonify

    from . import atividades, cof_envio, crm

    item = _envio(envio_id)
    if not _ligado() or item.cancelada_em:
        abort(404)
    modelo = db.session.get(cof_telas.V2CofModelo, item.modelo_cof_id)
    url = _whatsapp(item, modelo, _lead_da_cof(item, request.form.get("lead")))
    lead, dono = _lead(request.form.get("lead")), _lead(item.lead_id)
    if dono or lead:
        atividades.message_sent(dono or lead, current_user.id, again=item.mandado_em is not None)
    cof_envio.registrar_whatsapp(item, cof_envio.pessoa_de(current_user))
    try:  # 2.0.0-alfa.195: o envio já conclui a atividade Enviar COF
        feito = atividades.cof_enviada(dono, current_user.id) if dono else None
    except (atividades.Refused, crm.Refused) as refused:
        db.session.rollback()
        flash(f"A COF foi enviada, mas a atividade Enviar COF continua aberta: {refused}", "error")
    else:
        if feito:
            flash(feito, "success")
    back = url_for("v2.crm_lead", lead_id=lead.id, _anchor="cof") if lead else _na_ficha(item)
    if request.headers.get("X-Modal-Form") == "1":
        return jsonify(whatsapp=url, location=back)
    return redirect(url)


def _na_ficha(item) -> str:
    """Onde a COF fica (2.0.0-alfa.198): a seção COF da ficha do lead. Sem lead, ou se ele é de outra pessoa, a lista."""
    from . import crm

    lead = _lead(item.lead_id)
    if lead is not None and crm.can_see(lead):
        return url_for("v2.crm_lead", lead_id=lead.id, funil="vendas" if lead.sales_stage else None, _anchor="cof")
    return url_for("v2.cof_envios", q=item.email or item.nome_completo)


@bp.route("/cof/envios/<envio_id>")
def cof_envio(envio_id):
    """A tela da COF saiu na 2.0.0-alfa.198: enviar e ver ficam na ficha do lead. O endereço segue valendo e leva para lá."""
    return redirect(_na_ficha(_envio(envio_id)))


@bp.route("/cof/envios/<envio_id>/respostas")
def cof_respostas(envio_id):
    item = _envio(envio_id)
    return render_template("v2/cof_respostas.html", e=item, dados=cof_telas.respostas(item), t=cof_telas, volta=_na_ficha(item))


@bp.route("/cof/envios/<envio_id>/respostas/pdf")
def cof_respostas_pdf(envio_id):
    """PDF com as respostas do formulário de qualificação (gerado na hora, como no envio-cof)."""
    import re

    from flask import make_response

    from . import cof_pdf

    item = _envio(envio_id)
    dados = cof_telas.respostas(item)
    if dados is None:
        abort(404)
    titulo = re.sub(r"\s*[-–|]\s*Best Franquias\s*$", "", dados["titulo"], flags=re.I).strip() or dados["titulo"]
    pdf = cof_pdf.gerar_pdf_qualificacao(
        titulo, item.nome_completo, item.email or "", cof_telas.telefone(item.telefone) if item.telefone else "",
        cof_telas.br(dados["preenchido_em"], "%d/%m/%Y %H:%M"), dados["versao"],
        [{"titulo": s["titulo"], "descricao": s["descricao"],
          "itens": [{"pergunta": i["titulo"], "resposta": i["texto"]} for i in s["itens"]]} for s in dados["secoes"]])
    resp = make_response(pdf)
    resp.headers["Content-Type"] = "application/pdf"
    resp.headers["Content-Disposition"] = f'attachment; filename="Qualificacao-{cof_telas.arquivo(item.nome_completo)}.pdf"'
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


def _pdf(key: str, filename: str):
    if not cof_arquivos.configured():
        flash("O acesso aos arquivos da COF (R2) não está configurado.", "error")
        return redirect(request.referrer or url_for("v2.cof_envios"))
    return redirect(cof_arquivos.url(key, seconds=120, filename=filename))


@bp.route("/cof/envios/<envio_id>/pdf")
def cof_pdf(envio_id):
    """A COF enviada ao candidato (link do R2 que vence em 2 minutos). Só o time: não conta como abertura."""
    from . import cof_envio

    item = _envio(envio_id)
    return _pdf(cof_envio.documento(item) if _ligado() else item.pdf_r2_key, f"COF-{cof_telas.arquivo(item.nome_completo)}.pdf")


@bp.route("/cof/<tipo>/<doc_id>/pdf")
def cof_documento_pdf(tipo, doc_id):
    found = cof_telas.pdf_do_documento({"contratos": "contrato", "aditivos": "aditivo"}.get(tipo, ""), doc_id)
    if found is None:
        abort(404)
    return _pdf(*found)


# ------------------------------------------------------------------ criar e acompanhar (fase 4)

def _ligado() -> bool:
    from . import cof_publico

    return cof_publico.ligado()


def _lead(lead_id):
    from .models import V2Lead

    try:
        return db.session.get(V2Lead, int(lead_id)) if lead_id else None
    except (TypeError, ValueError):
        return None


@bp.route("/cof/nova", methods=["GET", "POST"])
def cof_nova():
    """Nova COF. Antes da virada, só gera a prévia do PDF (nada é gravado nem enviado)."""
    from flask import jsonify, make_response

    from . import cof_envio

    from . import crm

    ligado = _ligado()
    lead = _lead(request.values.get("lead"))
    # 2.0.0-alfa.183: gerar outra cancela a que vale hoje; o formulário avisa antes
    troca = cof_telas.atual(cof_telas.do_lead(lead)) if lead is not None and ligado else None
    # COF vinculada a um lead só para lead no pipeline (2.0.0-alfa.53): sem ele, a tela começa escolhendo o lead.
    # Sem vincular a um lead (2.0.0-alfa.72): direto para os dados do candidato.
    sem_lead = request.values.get("sem_lead") == "1"
    janela = request.headers.get("X-Modal-Form") == "1"  # enviado da janela da ficha do lead (2.0.0-alfa.95)
    if lead is not None and not (crm.can_see(lead) and cof_envio.no_pipeline(lead)):
        lead, fora, sem_lead = None, True, False
    else:
        fora = False
    if lead is None and not sem_lead:
        if request.method == "POST":
            flash("A COF só é gerada para leads que estão no pipeline do closer. Escolha o lead.", "error")
        q = request.args.get("q", "")[:100]
        return render_template("v2/cof_nova_lead.html", leads=cof_envio.leads_no_pipeline(q), q=q, fora=fora,
                               ligado=ligado, etapa=crm.SALES_LABEL), 400 if request.method == "POST" else 200
    if request.method == "GET":
        dados = {"nome_completo": lead.name if lead else "", "email": (lead.email or "") if lead else "",
                 "telefone": cof_telas.telefone(lead.phone) if lead and lead.phone else "", "cpf": "", "modelo": ""}
        # dados no endereço, como o /mobile do envio-cof: /v2/cof/nova?nome=...&cpf=...&email=...&telefone=...&modelo=
        a = request.args
        for campo, chave, limite in (("nome_completo", "nome", 200), ("email", "email", 200), ("cpf", "cpf", 20),
                                     ("telefone", "telefone", 30), ("modelo", "modelo", 30)):
            if a.get(chave):
                dados[campo] = a.get(chave, "")[:limite]
        if dados["cpf"]:
            dados["cpf"] = cof_telas.cpf(dados["cpf"])
        if a.get("telefone"):
            dados["telefone"] = cof_telas.telefone(dados["telefone"])
        modal = lead is not None and a.get("modal") == "1"
        return render_template("v2/cof_gerar.html" if modal else "v2/cof_nova.html", dados=dados, erros={}, lead=lead,
                               ligado=ligado, disponiveis=cof_envio.disponiveis(), t=cof_telas, sem_lead=sem_lead,
                               modal=modal, troca=troca)

    dados, erros = cof_envio.validar(request.form)
    if not erros:
        try:
            if not ligado:
                pdf = cof_envio.previa(dados)
                resp = make_response(pdf)
                resp.headers["Content-Type"] = "application/pdf"
                resp.headers["Content-Disposition"] = (
                    f'inline; filename="Previa-COF-{cof_telas.arquivo(dados["nome_completo"])}.pdf"')
                resp.headers["Cache-Control"] = "no-store"
                return resp
            envio = cof_envio.criar(dados, cof_envio.pessoa_de(current_user), lead=lead)
        except cof_envio.ErroEnvio as exc:
            erros["geral"] = str(exc)
        else:
            if janela and lead is not None:
                return jsonify(modal=url_for("v2.cof_gerada", envio_id=envio.id))
            card = ""
            if lead is None and sem_lead:
                # 2.0.0-alfa.77: sem vincular a um lead, o candidato vira card direto em COF enviada
                novo, criado = crm.create_from_cof(envio, current_user.id)
                card = (f" O card foi criado em {crm.SALES_LABEL['cof']}, no Pipeline do Closer." if criado else
                        f" Esse telefone já era do lead {novo.name} (#{novo.id}): a COF ficou vinculada a ele.")
                if not criado and cof_envio.cancelar_anteriores(novo, envio, cof_envio.pessoa_de(current_user)):
                    db.session.commit()
                    card += " A COF anterior dele foi cancelada."
            flash("COF gerada. Agora clique em Enviar, na seção COF." + card, "success")
            return redirect(_na_ficha(envio))
    if janela:  # a janela continua aberta, com o que foi preenchido e a lista do que corrigir (app/__init__.py)
        for texto in erros.values():
            flash(texto, "error")
        return "", 400
    shown = dict(dados, cpf=request.form.get("cpf", ""), telefone=request.form.get("telefone", ""))
    return render_template("v2/cof_nova.html", dados=shown, erros=erros, lead=lead, ligado=ligado,
                           disponiveis=cof_envio.disponiveis(), t=cof_telas, sem_lead=sem_lead, troca=troca), 400


@bp.route("/cof/envios/<envio_id>/situacao", methods=["POST"])
def cof_situacao(envio_id):
    from . import cof_envio

    item = _envio(envio_id)
    if not _ligado():
        abort(404)
    campo = request.form.get("campo", "")
    if cof_envio.alterar_situacao(item, campo, request.form.get("valor", ""), cof_envio.pessoa_de(current_user)):
        flash("Negociação atualizada." if campo == "negociacao" else "Status da qualificação atualizado.", "success")
    else:
        flash("Opção inválida.", "error")
    return redirect(_na_ficha(item))


@bp.route("/cof/envios/<envio_id>/excluir", methods=["POST"])
def cof_excluir(envio_id):
    from . import cof_envio
    from .atividades_views import _safe_back

    if not current_user.is_master:
        abort(403)
    item = _envio(envio_id)
    if not _ligado():
        abort(404)
    cof_envio.excluir(item, cof_envio.pessoa_de(current_user))
    flash(f"Solicitação de {item.nome_completo} excluída. O registro e o PDF ficam guardados como prova de entrega.",
          "success")
    return redirect(_safe_back(url_for("v2.cof_envios")))


@bp.route("/cof/envios/<envio_id>/email", methods=["POST"])
def cof_enviar_email(envio_id):
    """Manda o e-mail da COF ao candidato pela caixa da COF (só depois de ligado em Dados e integrações)."""
    from . import cof_envio, email_envio

    item = _envio(envio_id)
    if not _ligado() or not email_envio.ativo() or item.cancelada_em:
        abort(404)
    modelo = db.session.get(cof_telas.V2CofModelo, item.modelo_cof_id)
    mensagem = _email(item, modelo, cof_envio.formulario_liberado(item), assinatura=current_user.display_name)
    try:
        cof_envio.enviar_email(item, mensagem, cof_envio.pessoa_de(current_user))
        flash(f"E-mail enviado para {item.email}.", "success")
    except cof_envio.ErroEnvio as exc:
        flash(str(exc), "error")
    return redirect(_na_ficha(item))


@bp.route("/configuracoes/dados/cof/email", methods=["POST"])
def data_cof_email():
    """E-mail da COF: teste para o próprio admin master, ligar e desligar."""
    from . import cof_mensagens, email_envio

    if not current_user.is_master:
        abort(403)
    acao = request.form.get("acao")
    if acao == "testar":
        para = (current_user.email or "").strip()
        exemplo = cof_mensagens.EXEMPLO
        mensagem = cof_mensagens.email_cof(exemplo["nome"], exemplo["link"], exemplo["modelo"],
                                           exemplo["link_formulario"], assinatura=current_user.display_name)
        if not para:
            flash("Seu login não tem e-mail. Preencha em Usuários para receber o teste.", "error")
        else:
            try:
                email_envio.enviar(para, current_user.display_name, f"[Teste] {mensagem['assunto']}", mensagem["html"])
                email_envio.marcar_testado()
                db.session.commit()
                flash(f"Teste enviado para {para}. Veja se chegou (e se não caiu no spam) antes de ligar.", "success")
            except email_envio.ErroEmail as exc:
                flash(str(exc), "error")
    elif acao == "ligar":
        if email_envio.testado():
            email_envio.ligar(True)
            db.session.commit()
            flash("E-mail da COF ligado: o botão Enviar por e-mail aparece na COF de cada candidato.", "success")
        else:
            flash("Mande o e-mail de teste antes de ligar.", "error")
    elif acao == "desligar":
        email_envio.ligar(False)
        db.session.commit()
        flash("E-mail da COF desligado. O time continua com o WhatsApp e o Copiar e-mail.", "success")
    else:
        abort(400)
    return redirect(url_for("v2.data_integrations") + "#email-cof")


def email_quadro() -> dict:
    """Quadro E-mail da COF em Dados e integrações."""
    from . import email_envio

    return {"faltando": email_envio.faltando(), "testado": email_envio.testado(), "ativo": email_envio.ativo(),
            "caixa": email_envio.caixa(), "para": current_user.email}


# ------------------------------------------------------------------ modelos de COF

@bp.route("/cof/modelos")
def cof_modelos():
    from . import cof_envio

    return render_template("v2/cof_modelos.html", versoes=cof_envio.versoes(), people=cof_telas.pessoas(),
                           t=cof_telas, ligado=_ligado(), r2=cof_arquivos.configured())


@bp.route("/cof/modelos/<modelo_id>/pdf")
def cof_modelo_pdf(modelo_id):
    modelo = db.session.get(cof_telas.V2CofModelo, modelo_id) if cof_telas.UUID.match(modelo_id or "") else None
    if modelo is None:
        abort(404)
    return _pdf(modelo.r2_key, f"Modelo-COF-{modelo.tipo}-v{modelo.versao}.pdf")


def _upload_permitido():
    from flask import jsonify

    if not current_user.is_master:
        return jsonify(erro="Só o admin master sobe modelos de COF."), 403
    if not _ligado():
        return jsonify(erro="A troca de modelo abre na virada. Até lá, suba o PDF no envio-cof."), 409
    return None


@bp.route("/cof/modelos/upload", methods=["POST"])
def cof_modelo_upload():
    """1º passo: o link assinado para o navegador subir o PDF direto ao R2."""
    from flask import jsonify

    from . import cof_envio

    if (negado := _upload_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    try:
        chave, link = cof_envio.iniciar_upload(str(dados.get("tipo") or ""), int(dados.get("tamanho") or 0))
    except (TypeError, ValueError):
        return jsonify(erro="Arquivo inválido."), 400
    except cof_envio.ErroEnvio as exc:
        return jsonify(erro=str(exc)), 400
    return jsonify(key=chave, url=link)


@bp.route("/cof/modelos/concluir", methods=["POST"])
def cof_modelo_concluir():
    """2º passo: confere o PDF que chegou ao R2 e grava a versão nova."""
    from flask import jsonify
    from sqlalchemy.exc import IntegrityError

    from . import cof_envio

    if (negado := _upload_permitido()) is not None:
        return negado
    dados = request.get_json(silent=True) or {}
    tipo = str(dados.get("tipo") or "")
    try:
        modelo, paginas, campos = cof_envio.concluir_upload(tipo, str(dados.get("key") or ""),
                                                            str(dados.get("nome") or ""),
                                                            cof_envio.pessoa_de(current_user))
    except cof_envio.ErroEnvio as exc:
        db.session.rollback()
        return jsonify(erro=str(exc)), 400
    except IntegrityError:
        db.session.rollback()
        return jsonify(erro="Outra versão foi enviada ao mesmo tempo. Recarregue a página e tente de novo."), 409
    flash(f"Modelo {cof_telas.MODELO[tipo]} versão {modelo.versao} no ar: {paginas} página(s), campos "
          f"{', '.join(campos)}. As próximas COFs já saem com ele.", "success")
    return jsonify(ok=True, versao=modelo.versao)

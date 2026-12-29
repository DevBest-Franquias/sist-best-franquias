"""CRM próprio da nova versão (2.0.0-alfa.6): a base de leads, o funil de prospecção (SDR), o funil de vendas
(closer) e as reuniões, com o registro de tudo o que acontece com cada lead.

Regras (desenho inicial, combinado em 18/12/2026; o funil ainda vai ser redesenhado):
- todo lead começa em Lead novo; de lá só vai para Tentativa de contato, e nunca volta para Lead novo;
- agendar (data, hora, closer, tipo) leva o lead para Reunião agendada no funil de prospecção e, ao mesmo tempo, para
  Reunião agendada no funil de vendas do closer. Desde a 2.0.0-alfa.74 o ganho do SDR é a reunião realizada: quando o
  closer registra que o potencial franqueado compareceu, o lead vai para Reunião realizada no funil de prospecção;
- cada agendamento é uma linha própria (v2_meeting); reagendar cria outra, nada é sobrescrito. É daí que saem
  agendadas, reagendadas, realizadas e no-show;
- depois do horário da reunião, só o closer dela (ou líder/admin) registra o resultado: Compareceu (segue no funil de
  vendas), No-show do potencial franqueado ou No-show do closer (o lead volta para Reagendar e sai do funil de vendas);
- antes do horário, o SDR pode mandar para Reagendar ou Perdido (a reunião é cancelada);
- o closer só avança no funil de vendas depois de registrar que o potencial franqueado compareceu;
- toda mudança de etapa, reunião, resultado, troca de responsável e anotação vira um registro (v2_lead_event).
Nada daqui escreve no Pipedrive nem nas tabelas do sistema atual. Desde a 2.0.0-alfa.14 o CRM também não lê mais as
bases do sistema atual nem o Pipedrive: os leads entram à mão ou pelas Bases de leads da 2.0 (lead_bases.py).
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from flask_login import current_user
from sqlalchemy import and_, case, func, or_

from .. import ver_como
from ..goals import month_end, now_br
from ..models import User, db, utcnow
from ..normalize import normalize_email, normalize_name, normalize_phone
from . import secoes
from .models import V2Call, V2Lead, V2LeadEvent, V2Meeting

SDR_STAGES = [("novo", "Lead novo"), ("tentativa", "Tentativa de contato"), ("retorno", "Retorno de contato"),
              ("reagendar", "Reagendar"), ("reuniao", "Reunião agendada"), ("realizada", "Reunião realizada"),
              ("perdido", "Perdido")]
SDR_LABEL = dict(SDR_STAGES)
# ganho do SDR (2.0.0-alfa.74): a reunião realizada, que só o closer registra (antes era a reunião agendada)
SDR_WIN = "realizada"

# aguarda_cof (2.0.0-alfa.185): a reunião aconteceu e a COF ainda não foi enviada
SALES_STAGES = [("reuniao", "Reunião agendada"), ("aguarda_cof", "Aguardando COF"),
                ("cof", "COF (prazo 10 dias) + Qualificação"), ("apto_cfe", "Apto para CFE"),
                ("alinhamentos", "Alinhamentos finais + Background check"), ("assinatura", "Assinatura e pagamento"),
                ("ganho", "Ganho"), ("perda", "Perda")]
SALES_LABEL = dict(SALES_STAGES)
BEFORE_COF = ("reuniao", "aguarda_cof")  # daqui para a frente o lead precisa da COF gerada
AFTER_COF = ("apto_cfe", "alinhamentos", "assinatura", "ganho")  # só com os 10 dias da COF cumpridos (2.0.0-alfa.201)
# Onboarding (2.0.0-alfa.22): o lead entra em Início do onboarding quando o closer marca Ganho e escolhe o
# implantador; o ganho do onboarding (o implantador escolhe o consultor estratégico) leva o franqueado ao Ongoing
ONB_STAGES = [("inicio", "Início do onboarding"), ("implantacao", "Em implantação"), ("ganho", "Ganho"),
              ("perda", "Perda")]
ONB_LABEL = dict(ONB_STAGES)
ONB_OPEN = ("inicio", "implantacao")
ONB_LOST = ["Franqueado desistiu", "Rescisão do contrato", "Sem capital para a implantação", "Outro"]
ONB_WELCOME = "Boas-vindas ao franqueado: iniciar o onboarding"

MEETING_STATUS = {"agendada": "Agendada", "compareceu": "Compareceu",
                  "noshow_lead": "No-show do potencial franqueado", "noshow_closer": "No-show do closer",
                  "cancelada": "Cancelada"}
NO_SHOW = ("noshow_lead", "noshow_closer")
RESULTS = ("compareceu", "noshow_lead", "noshow_closer")
MODES = {"online": "Online", "presencial": "Presencial"}
CATEGORIES = {"outbound": "Outbound", "inbound": "Inbound"}

SDR_LOST = ["Sem interesse no momento", "Não atende / sem retorno", "Contato inválido", "Sem capital para investir",
            "Já tem negócio próprio", "Outro"]
SALES_LOST = ["Sem capital para investir", "Desistiu do negócio", "Escolheu outra franquia", "Sem fit com o perfil",
              "Sem retorno do potencial franqueado", "Outro"]

MAX_NOTE = 2000

# Qualificação do SDR (sessão 1 da ficha, como no protótipo): fica em v2_lead.data
QUAL_FIELDS = [("q_vendas", "Já trabalhou com vendas?", "yesno"),
               ("q_atual", "Trabalha com o que atualmente?", "text"),
               ("q_fin", "Tem experiência no mercado financeiro ou com produtos financeiros?", "yesno"),
               ("q_empreender", "Já pensou em empreender e ter seu próprio negócio?", "yesno"),
               ("q_desafio", "Qual seu principal desafio ou necessidade atualmente?", "textarea"),
               ("s2_info", "Informações relevantes do SDR", "textarea")]
QUAL_REQUIRED = [k for k, _l, _t in QUAL_FIELDS if k != "s2_info"]
ORIGINS = ["Indicação", "Instagram", "Facebook Ads", "Google Ads", "Site", "Evento", "Lista fria", "Outro"]


class Refused(ValueError):
    """Movimento que as regras do funil não deixam fazer (a mensagem vai para a pessoa). Com `field`, o nome do campo do
    formulário que está errado: a mensagem aparece embaixo dele, em vermelho (2.0.0-alfa.177)."""

    def __init__(self, message: str = "", field: str = ""):
        super().__init__(message)
        self.field = field


class Duplicate(Refused):
    """Novo lead com telefone que já está no sistema: `found` são os cadastros (veja registered)."""

    def __init__(self, phone: str, found: list):
        super().__init__(f"Esse telefone já é de {found[0]['name']}, em {found[0]['base']}. Não é possível cadastrar "
                         "de novo.")
        self.phone, self.found = phone, found


# ------------------------------------------------------------------ quem vê e quem mexe

def is_team(user=None) -> bool:
    """Líder (gestor), admin e admin master veem todos os leads e agem em qualquer um."""
    user = user or current_user
    return bool(user.is_admin or user.is_master or secoes.sees_team(user))


def can_open() -> bool:
    return any(secoes.can(k) for k in ("crm", "funil_sdr", "funil_vendas", "reunioes", "onboarding"))


def visible(query=None):
    """Leads que a pessoa logada vê: todos (time) ou os dela, como SDR, closer, implantador ou consultor."""
    query = query if query is not None else V2Lead.query
    if is_team():
        return query
    me = current_user.id
    return query.filter(or_(V2Lead.sdr_id == me, V2Lead.closer_id == me, V2Lead.impl_id == me,
                            V2Lead.consultor_id == me))


def can_see(lead: V2Lead) -> bool:
    return is_team() or current_user.id in (lead.sdr_id, lead.closer_id, lead.impl_id, lead.consultor_id)


def can_work_sdr(lead: V2Lead) -> bool:
    return is_team() or lead.sdr_id == current_user.id


def can_work_sales(lead: V2Lead) -> bool:
    return is_team() or lead.closer_id == current_user.id


def can_work_onb(lead: V2Lead) -> bool:
    return bool(lead.onb_stage) and (is_team() or lead.impl_id == current_user.id)


# ------------------------------------------------------------------ pessoas

def people() -> dict[int, User]:
    return {u.id: u for u in User.query.all()}


def team_choices() -> list[User]:
    return User.query.filter_by(active=True).order_by(User.name, User.username).all()


def closers_only() -> list[User]:
    """Quem pode receber reunião: só quem tem a função Closer em Usuários (2.0.0-alfa.90)."""
    return [u for u in team_choices() if "closer" in secoes.functions_of(u)]


def closer_choices() -> list[User]:
    """Closers dos filtros e das metas; sem nenhum cadastrado, qualquer pessoa ativa."""
    return closers_only() or team_choices()


def sdrs_only() -> list[User]:
    """Quem pode ser escolhido no Novo lead: só quem tem a função SDR em Usuários (2.0.0-alfa.124)."""
    return [u for u in team_choices() if "sdr" in secoes.functions_of(u)]


def sdr_choices() -> list[User]:
    """SDRs dos filtros e das metas; sem nenhum cadastrado, qualquer pessoa ativa."""
    return sdrs_only() or team_choices()


def implantador_choices() -> list[User]:
    """Implantadores (cargo Implantador); sem nenhum cadastrado, qualquer pessoa ativa."""
    users = team_choices()
    return [u for u in users if "implantador" in secoes.functions_of(u)] or users


def consultor_choices() -> list[User]:
    """Consultores estratégicos (cargo Consultor estratégico); sem nenhum cadastrado, qualquer pessoa ativa."""
    users = team_choices()
    return [u for u in users if "consultor" in secoes.functions_of(u)] or users


def _pick(value, choices: list[User], missing: str) -> User:
    chosen = _user_id(value) if value else None
    person = next((u for u in choices if u.id == chosen), None)
    if person is None:
        raise Refused(missing)
    return person


# ------------------------------------------------------------------ registro (histórico)

def _log(lead: V2Lead, kind: str, *, funnel: str | None = None, from_stage: str | None = None,
         to_stage: str | None = None, text: str | None = None, user_id: int | None = None, at: datetime | None = None,
         activity=None):
    if activity is not None:  # ação feita no card da atividade (2.0.0-alfa.65)
        text = f"{text} · na atividade {activity.title}" if text else f"Na atividade {activity.title}"
    db.session.add(V2LeadEvent(lead_id=lead.id, at=at or now_br(), user_id=user_id, kind=kind, funnel=funnel,
                               from_stage=from_stage, to_stage=to_stage, text=text,
                               activity_id=activity.id if activity is not None else None))


def qual_activities(lead: V2Lead) -> set[int]:
    """Atividades em que a qualificação do SDR foi preenchida (2.0.0-alfa.68): pelo registro (desde a 2.0.0-alfa.65);
    na qualificação salva antes disso, a atividade que estava aberta na hora (só para mostrar no card)."""
    from .models import V2Activity

    rows = V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id, V2LeadEvent.kind == "dados",
                                    V2LeadEvent.text.like("Qualificação do SDR%")).all()
    found = {e.activity_id for e in rows if e.activity_id}
    if found or not rows:
        return found
    for event in rows:
        acts = V2Activity.query.filter(V2Activity.lead_id == lead.id, V2Activity.kind.is_(None),
                                       V2Activity.created_at <= event.at, V2Activity.cancelled.is_(False)).all()
        acts = [a for a in acts if not a.done or (a.done_at and a.done_at >= event.at)]
        if acts:
            found.add(min(acts, key=lambda a: a.due_at).id)
    return found


def activity_of(lead: V2Lead, value):
    """Atividade aberta do lead em que a ação foi feita (o formulário manda o id em "atividade"); senão, None."""
    from .models import V2Activity

    try:
        activity = db.session.get(V2Activity, int(value))
    except (TypeError, ValueError):
        return None
    return activity if activity is not None and activity.lead_id == lead.id else None


def _set_sdr(lead: V2Lead, to: str, user_id: int | None, text: str | None = None, at: datetime | None = None):
    from . import atividades

    at = at or now_br()
    before = lead.sdr_stage
    _log(lead, "etapa", funnel="sdr", from_stage=lead.sdr_stage, to_stage=to, text=text, user_id=user_id, at=at)
    lead.sdr_stage, lead.sdr_stage_at, lead.updated_at = to, at, at
    atividades.on_stage(lead, "sdr", before, to, user_id)


def _set_sales(lead: V2Lead, to: str | None, user_id: int | None, text: str | None = None,
               at: datetime | None = None):
    from . import atividades

    at = at or now_br()
    before = lead.sales_stage
    _log(lead, "etapa", funnel="vendas", from_stage=lead.sales_stage, to_stage=to, text=text, user_id=user_id, at=at)
    lead.sales_stage, lead.sales_stage_at, lead.updated_at = to, (at if to else None), at
    atividades.on_stage(lead, "vendas", before, to, user_id)


def _set_onb(lead: V2Lead, to: str, user_id: int | None, text: str | None = None, at: datetime | None = None):
    from . import atividades

    at = at or now_br()
    before = lead.onb_stage
    _log(lead, "etapa", funnel="onboarding", from_stage=before, to_stage=to, text=text, user_id=user_id, at=at)
    lead.onb_stage, lead.onb_stage_at, lead.updated_at = to, at, at
    atividades.on_stage(lead, "onboarding", before, to, user_id)


# ------------------------------------------------------------------ criar e importar

def clean_phone(value) -> str | None:
    """Celular pelo padrão do sistema; telefone fixo (10 dígitos com DDD) também vale no CRM."""
    phone = normalize_phone(value)
    if phone:
        return phone
    digits = re.sub(r"\D", "", str(value or "")).lstrip("0")
    if len(digits) in (12, 13) and digits.startswith("55"):
        digits = digits[2:]
    return digits if len(digits) in (10, 11) and digits[1] != "0" else None


def typed_phone(value) -> str | None:
    """Telefone digitado na tela (Novo lead e editar lead, 2.0.0-alfa.55): DDD + 8 ou 9 dígitos, guardado como foi
    digitado. Com 10 dígitos fica com 10 (fixo): o 9 a mais da planilha (celular antigo) não entra aqui."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 10:
        return digits if digits[0] != "0" and digits[1] != "0" and digits[2] not in "01" else None
    phone = clean_phone(value)
    # depois do DDD não vem 0 nem 1; com 11 dígitos é celular, que começa com 9 (2.0.0-alfa.59)
    if phone and (phone[2] in "01" or (len(phone) == 11 and phone[2] != "9")):
        return None
    return phone


INDIVIDUAL = "Inseridos individualmente no sistema"  # a origem de quem não está em nenhuma base


def base_names(leads) -> dict[int, str]:
    """Nome da base de cada lead: a do sistema, a de leads antiga da 2.0 ou Inseridos individualmente no sistema."""
    from ..models import Base
    from .models import V2LeadBase

    names = {}
    for attr, model in (("base_id", Base), ("lead_base_id", V2LeadBase)):
        ids = {getattr(lead, attr) for lead in leads} - {None}
        names[attr] = dict(db.session.query(model.id, model.name).filter(model.id.in_(ids))) if ids else {}
    return {lead.id: names["base_id"].get(lead.base_id) or names["lead_base_id"].get(lead.lead_base_id)
            or (lead.origin or "Base excluída" if lead.base_id or lead.lead_base_id else INDIVIDUAL) for lead in leads}


def _same_phones(phone: str | None) -> list[str]:
    """O número e ele com (ou sem) o 9 depois do DDD: contam como o mesmo."""
    if not phone or len(phone) < 10:
        return [phone] if phone else []
    if len(phone) == 10:
        return [phone, phone[:2] + "9" + phone[2:]]
    return [phone, phone[:2] + phone[3:]] if phone[2] == "9" else [phone]


def registered(phone: str) -> list[dict]:
    """Onde o telefone já está (2.0.0-alfa.124): leads do CRM e contatos das bases, um item por base. A planilha põe o 9
    em todo número de 10 dígitos (normalize_phone), então o número com e sem o 9 depois do DDD conta como o mesmo."""
    from ..models import Base, Contact

    same = _same_phones(phone)
    leads = V2Lead.query.filter(V2Lead.phone.in_(same)).order_by(V2Lead.id).all()
    names, bases = base_names(leads), {lead.base_id for lead in leads}
    found = [{"lead": lead, "name": lead.name, "phone": lead.phone, "email": lead.email, "base": names[lead.id],
              "base_id": lead.base_id} for lead in leads]
    contacts = db.session.query(Contact, Base).join(Base, Base.id == Contact.base_id).filter(Contact.phone.in_(same))
    for contact, base in contacts.order_by(Contact.id):
        if base.id not in bases:
            bases.add(base.id)
            found.append({"lead": None, "name": contact.full_name, "phone": contact.phone, "email": contact.email,
                          "base": base.name, "base_id": base.id, "contact_id": contact.id})
    return found


def create(form, user_id: int) -> V2Lead:
    name = normalize_name(form.get("nome"))[:255]
    if not name:
        raise Refused("Informe o nome do potencial franqueado.")
    phone = typed_phone(form.get("telefone"))
    if not phone:
        raise Refused("Telefone inválido: use DDD + número (10 ou 11 dígitos).")
    raw_email = (form.get("email") or "").strip()
    email = normalize_email(raw_email)
    if raw_email and not email:
        raise Refused("E-mail inválido.")
    found = registered(phone)
    if found:
        raise Duplicate(phone, found)
    sdr_id = ver_como.person_id(user_id)
    if is_team() and "sdr" in form:
        sdrs = {u.id for u in sdrs_only()}
        sdr_id = _user_id(form.get("sdr"))
        if not sdrs:
            sdr_id = None
        elif form.get("sdr") and sdr_id not in sdrs:  # sem ninguém, cai na fila de Lead novo (2.0.0-alfa.187)
            raise Refused("SDR responsável: só quem tem a função SDR em Usuários.")
    base = origin_base(form, user_id)
    origin = base.name if base is not None else (form.get("origem") or "Cadastro manual")
    now = now_br()
    lead = V2Lead(name=name, phone=phone, email=email, category="outbound",  # inbound ou outbound é da base, não do lead
                  origin=" ".join(origin.split())[:120], sdr_id=sdr_id, base_id=base.id if base is not None else None,
                  sdr_stage="novo", sdr_stage_at=now, created_at=now, created_by=user_id, updated_at=now)
    db.session.add(lead)
    if base is not None:
        _add_contact(base, lead)
    db.session.flush()
    _log(lead, "criado", funnel="sdr", to_stage="novo", text=f"Criado à mão · origem {lead.origin}",
         user_id=user_id, at=now)
    db.session.commit()
    return lead


def create_from_cof(envio, user_id: int) -> tuple[V2Lead, bool]:
    """COF gerada sem vincular a um lead (2.0.0-alfa.77): o candidato vira card direto em COF enviada no Pipeline do
    Closer, com quem gerou a COF como closer, sem SDR, em Inseridos individualmente no sistema (sem base). Se o
    telefone já é de um lead, a COF fica vinculada a ele e nada mais muda. Devolve (lead, se foi criado agora)."""
    from . import atividades

    phone = clean_phone(envio.telefone)
    same = V2Lead.query.filter_by(phone=phone).first() if phone else None
    if same is not None:
        envio.lead_id = same.id
        db.session.commit()
        return same, False
    now = now_br()
    lead = V2Lead(name=normalize_name(envio.nome_completo)[:255] or envio.nome_completo[:255], phone=phone,
                  email=normalize_email(envio.email) if envio.email else None, category="outbound",
                  origin=COF_ORIGIN, sdr_id=None, closer_id=ver_como.person_id(user_id), sdr_stage=SDR_WIN, sdr_stage_at=now,
                  entrada=ENTRY_COF, created_at=now, created_by=user_id, updated_at=now)
    db.session.add(lead)
    db.session.flush()
    envio.lead_id = lead.id
    _log(lead, "criado", funnel="vendas", text=f"origem {COF_ORIGIN} · card criado ao gerar a COF {envio.id_cof} "
                                               "sem vincular a um lead", user_id=user_id, at=now)
    _set_sales(lead, "cof", user_id, f"Direto em {SALES_LABEL['cof']}: qualificado e apresentado ao vivo, sem o fluxo do SDR",
               now)
    atividades.create(lead, atividades.COF_NEXT["type"], atividades.COF_NEXT["title"], atividades.cof_due(lead.closer_id, now),
                      lead.closer_id, user_id, auto=True, fit=False)
    db.session.commit()
    return lead, True


def origin_bases():
    """Bases de leads (as do sistema atual, como na tela Bases de leads) para a Origem do Novo lead, em ordem alfabética."""
    from ..models import Base

    return sorted(Base.query.all(), key=lambda b: b.name.casefold())


def origin_options() -> list[tuple]:
    """Origem do Novo lead: as bases e "Inseridos individualmente no sistema" (já escolhida), em ordem alfabética."""
    options = [(b.id, b.name) for b in origin_bases()] + [("individual", INDIVIDUAL)]
    return sorted(options, key=lambda o: o[1].casefold())


def origin_base(form, user_id: int):
    """Base escolhida na Origem do Novo lead (2.0.0-alfa.55): uma das bases ou uma nova, criada aqui com o nome dado.
    Sem base, o lead fica em Inseridos individualmente no sistema."""
    from ..models import Base

    choice = (form.get("base") or "").strip()
    if choice in ("", "individual"):
        return None
    if choice != "nova":
        try:
            base = db.session.get(Base, int(choice))
        except (TypeError, ValueError):
            base = None
        if base is None:
            raise Refused("Essa base não existe mais. Escolha outra origem.")
        return base
    name = " ".join((form.get("base_nova") or "").split())
    if not name:
        raise Refused("Informe o nome da nova base.")
    if len(name) > 200:
        raise Refused("O nome da base pode ter no máximo 200 caracteres.")
    same = Base.query.filter(func.lower(Base.name) == name.lower()).first()
    if same is not None:
        return same  # já existe com esse nome: o lead entra nela
    base = Base(name=name, created_by_id=user_id)
    base.set_channels(None)
    db.session.add(base)
    db.session.flush()
    return base


def _contact_in(base_id: int, lead: V2Lead):
    """O contato do lead numa base: pelo telefone; se ele foi corrigido na ficha, pelo e-mail ou pelo nome (só quando
    um único contato da base bate)."""
    from ..models import Contact

    rows = Contact.query.filter(Contact.base_id == base_id)
    found = rows.filter(Contact.phone.in_(_same_phones(lead.phone))).first()
    for column, value in ((Contact.email, lead.email), (Contact.full_name, lead.name)):
        if found is None and value:
            same = rows.filter(func.lower(column) == value.lower()).limit(2).all()
            found = same[0] if len(same) == 1 else None
    return found


def origin_place(lead: V2Lead) -> dict | None:
    """Aonde leva o canal de origem do lead (2.0.0-alfa.138: em todos os leads). O contato dentro da base de onde ele
    veio; se ele não está mais nela, a base; fora de qualquer base, o lead em Inseridos individualmente no sistema.
    None: a base foi excluída e o telefone não está em nenhuma outra."""
    from ..models import Base, Contact
    from .models import V2LeadBase

    contact = db.session.get(Contact, lead.contact_id) if lead.contact_id else None
    old = db.session.get(V2LeadBase, lead.lead_base_id) if lead.lead_base_id else None
    names = {n.lower() for n in (lead.origin, old.name if old else None) if n}
    ids = [i for i in (lead.base_id, old.legacy_base_id if old else None) if i]
    if contact is None:
        by_name = [b.id for b in Base.query.filter(func.lower(Base.name).in_(names)).order_by(Base.id)] if names else []
        bases = [i for i in dict.fromkeys(ids + by_name) if db.session.get(Base, i) is not None]
        contact = next((c for c in (_contact_in(i, lead) for i in bases) if c is not None), None)
        if contact is None and bases:
            return {"base_id": bases[0], "search": None}
        if contact is None and not (lead.base_id or lead.lead_base_id):
            return {"base_id": None, "search": lead.phone or lead.name}
        if contact is None:
            contact = Contact.query.filter(Contact.phone.in_(_same_phones(lead.phone))).order_by(Contact.id).first()
    return {"base_id": contact.base_id, "search": contact.phone} if contact is not None else None


def _add_contact(base, lead: V2Lead) -> None:
    """Põe o lead como contato da base (como entraria por planilha); se o telefone já está nela, não duplica."""
    from ..models import Contact
    from ..normalize import first_name_of

    if Contact.query.filter_by(base_id=base.id, phone=lead.phone).first() is None:
        db.session.add(Contact(base_id=base.id, full_name=lead.name[:255], first_name=first_name_of(lead.name)[:120],
                               phone=lead.phone, email=lead.email))


# Registros que não contam como trabalho no lead (cadastro, troca de responsável e correção de dados)
_SETUP_EVENTS = ("criado", "responsavel", "dados", "pd_ativ", "pd_neg", "pd_nota")  # pd_*: veio do Pipedrive (alfa.202)


def delete_blocker(lead: V2Lead) -> str | None:
    """Por que o lead não pode ser excluído (None: pode). Só sai o lead que ainda não andou (2.0.0-alfa.59): parado em
    Lead novo, sem atividade, reunião, anotação, arquivo, mensagem, COF nem mudança de etapa."""
    from .cof_models import V2CofEnvio
    from .models import V2Activity, V2LeadFile

    if lead.sales_stage or lead.onb_stage or lead.sdr_stage != "novo":
        return "O lead já saiu de Lead novo."
    checks = ((V2Activity, "Já tem atividade."), (V2Meeting, "Já tem reunião."), (V2LeadFile, "Já tem arquivo."),
              (V2CofEnvio, "Já tem COF."))
    for model, reason in checks:
        if db.session.query(model.query.filter_by(lead_id=lead.id).exists()).scalar():
            return reason
    worked = V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id, V2LeadEvent.kind.notin_(_SETUP_EVENTS))
    if db.session.query(worked.exists()).scalar():
        return "Já tem registro de contato."
    return None


def deletable_ids(leads) -> set[int]:
    return {lead.id for lead in leads if delete_blocker(lead) is None}


def delete_lead(lead: V2Lead) -> None:
    """Exclui o lead que ainda não andou (veja delete_blocker) e os registros de cadastro dele. Se veio de uma base do
    sistema atual pelo Novo lead, o contato fica na base (a 2.x não apaga dados de lá)."""
    reason = delete_blocker(lead)
    if reason:
        raise Refused(f"{lead.name} não pode ser excluído: {reason[0].lower()}{reason[1:]}")
    V2LeadEvent.query.filter_by(lead_id=lead.id).delete()
    V2Call.query.filter_by(lead_id=lead.id).update({"lead_id": None}, synchronize_session=False)
    db.session.delete(lead)
    db.session.commit()


def can_delete_any() -> bool:
    """Excluir um lead que já andou (2.0.0-alfa.186): só admin e admin master, e nunca vendo como outra pessoa."""
    return bool(current_user.is_admin or current_user.is_master) and ver_como.seen() is None


def delete_summary(lead: V2Lead) -> list[str]:
    """O que sai junto com o lead, para a confirmação."""
    from .models import V2Activity, V2LeadFile

    rows = ((V2Activity, "atividade", "atividades"), (V2Meeting, "reunião", "reuniões"), (V2LeadFile, "arquivo", "arquivos"))
    counts = [(model.query.filter_by(lead_id=lead.id).count(), one, many) for model, one, many in rows]
    return [f"{n} {one if n == 1 else many}" for n, one, many in counts if n]


def delete_any(lead: V2Lead) -> None:
    """Exclui o lead em qualquer etapa (testes e cadastros errados), com registros, atividades, reuniões, arquivos e
    cronograma. Ficam: a COF e o contrato (só deixam de apontar para o lead), as ligações e o contato na base."""
    from .cof_models import V2CofEnvio
    from .models import V2Activity, V2LeadFile, V2OnbPlan, V2OnbStep

    plans = [p for (p,) in db.session.query(V2OnbPlan.id).filter_by(lead_id=lead.id)]
    if plans:
        V2OnbStep.query.filter(V2OnbStep.plan_id.in_(plans)).delete(synchronize_session=False)
        V2OnbPlan.query.filter(V2OnbPlan.id.in_(plans)).delete(synchronize_session=False)
    for model in (V2Activity, V2Meeting, V2LeadFile, V2LeadEvent):
        model.query.filter_by(lead_id=lead.id).delete(synchronize_session=False)
    V2CofEnvio.query.filter_by(lead_id=lead.id).update({"lead_id": None}, synchronize_session=False)
    V2Call.query.filter_by(lead_id=lead.id).update({"lead_id": None, "hidden": True}, synchronize_session=False)
    db.session.delete(lead)
    db.session.commit()


def _user_id(value) -> int | None:
    try:
        user = db.session.get(User, int(value))
    except (TypeError, ValueError):
        return None
    return user.id if user is not None and user.active else None


@dataclass
class BaseLeads:
    """Os leads de uma base no CRM: quantos, em que etapa e com quem."""
    total: int = 0
    undirected: int = 0  # Lead novo sem SDR
    worked: int = 0  # já tiveram contato (ligação, WhatsApp…; e-mail não conta)
    reached: int = 0  # trabalhados ou direcionados para algum SDR (a "gordurinha" à frente na barra)
    stages: dict = field(default_factory=dict)  # etapa do funil de prospecção → quantos
    by_sdr: dict = field(default_factory=dict)  # User.id → quantos (direcionados)

    def pct(self, value: int) -> float:
        return 100.0 * value / self.total if self.total else 0.0

    @property
    def in_progress(self) -> int:
        return sum(self.stages.get(k, 0) for k in ("tentativa", "retorno", "reagendar"))


def leads_by_base() -> dict[int | None, BaseLeads]:
    """Leads agrupados pela base de leads da 2.0 de onde vieram (None: sem base). Trabalhado = já saiu de Lead novo."""
    result: dict[int | None, BaseLeads] = {}
    rows = db.session.query(V2Lead.lead_base_id, V2Lead.sdr_stage, V2Lead.sdr_id, func.count(V2Lead.id)) \
        .group_by(V2Lead.lead_base_id, V2Lead.sdr_stage, V2Lead.sdr_id).all()
    for base_id, stage, sdr_id, n in rows:
        item = result.setdefault(base_id, BaseLeads())
        item.total += n
        worked = n if stage != "novo" else 0
        item.worked += worked
        item.reached += n if sdr_id is not None else worked
        item.stages[stage] = item.stages.get(stage, 0) + n
        if sdr_id is None:
            if stage == "novo":
                item.undirected += n
        else:
            item.by_sdr[sdr_id] = item.by_sdr.get(sdr_id, 0) + n
    return result


OWNER_ROLES = {"sdr": ("sdr_id", "SDR"), "closer": ("closer_id", "Closer"), "implantador": ("impl_id", "Implantador"),
               "consultor": ("consultor_id", "Consultor estratégico")}


def _activity_role(activity, lead: V2Lead) -> str:
    """De qual papel é a atividade, quando a mesma pessoa tem mais de um no lead: pelo tipo ou pela fase do lead."""
    from .atividades import T_KINDS, from_prospecting

    if activity.kind == "meeting":
        return "closer"
    if activity.kind == "confirm" or activity.kind in T_KINDS or (
            lead.sales_stage and not lead.onb_stage and from_prospecting(activity, lead)):
        return "sdr"
    return "implantador" if lead.onb_stage else ("closer" if lead.sales_stage else "sdr")


def _hand_over(lead: V2Lead, role: str, old_id: int | None, new_id: int | None, user_id: int | None = None) -> int:
    """As atividades em aberto do responsável antigo passam para o novo (2.0.0-alfa.86: também do SDR e do closer).
    Sem ninguém no lugar, ficam com quem tirou o responsável (user_id) até alguém assumir o papel: toda atividade tem
    responsável (2.0.0-alfa.147). As de outras pessoas não mudam."""
    from .atividades import open_of

    if role in ("implantador", "consultor") and not (old_id and new_id):
        return 0
    others = {getattr(lead, attr) for key, (attr, _) in OWNER_ROLES.items() if key != role}
    everyone, count = people(), 0
    for activity in open_of(lead):
        holder = everyone.get(activity.owner_id)
        # ninguém no papel até agora: as que ficaram com o líder ou admin que tirou o responsável anterior
        kept = old_id is None and holder is not None and holder.id not in others and is_team(holder)
        if activity.owner_id != old_id and not kept:
            continue
        if role in ("sdr", "closer") and (old_id is None or old_id in others) and _activity_role(activity, lead) != role:
            continue
        activity.owner_id = new_id or user_id
        count += 1
    return count


def _with_open_activities(lead_ids: list[int]) -> set[int]:
    from .models import V2Activity

    rows = db.session.query(V2Activity.lead_id).filter(V2Activity.lead_id.in_(lead_ids), V2Activity.done.is_(False),
                                                       V2Activity.cancelled.is_(False)).distinct()
    return {lead_id for lead_id, in rows}


def set_owner(lead: V2Lead, role: str, value, user_id: int) -> bool:
    """Troca um responsável (só o time). Reunião pendente acompanha o novo closer; as atividades em aberto do
    responsável antigo passam para o novo."""
    if role not in OWNER_ROLES:
        return False
    new_id = _user_id(value) if value else None
    attr, label = OWNER_ROLES[role]
    old_id = getattr(lead, attr)
    if old_id == new_id:
        return False
    names = people()
    old = names.get(old_id)
    new = names.get(new_id)
    setattr(lead, attr, new_id)
    if role == "closer" and new_id:
        for meeting in V2Meeting.query.filter_by(lead_id=lead.id, status="agendada"):
            meeting.closer_id = new_id
    moved = _hand_over(lead, role, old_id, new_id, user_id)
    text = f"{label}: {old.display_name if old else '—'} → {new.display_name if new else '—'}"
    if moved and new_id:
        text += f" · {moved} atividade{'s' if moved > 1 else ''} em aberto {'passaram' if moved > 1 else 'passou'} junto"
    _log(lead, "responsavel", text=text, user_id=user_id)
    lead.updated_at = now_br()
    db.session.commit()
    return True


def qual_count(lead: V2Lead) -> int:
    data = lead.fields()
    return sum(1 for k in QUAL_REQUIRED if str(data.get(k) or "").strip())


def qual_missing(lead: V2Lead) -> int:
    return len(QUAL_REQUIRED) - qual_count(lead)


def _recording_seconds(lead: V2Lead, link: str, measured) -> int | None:
    """Duração da gravação colada (2.0.0-alfa.96): a da ligação do BestPipe com esse link ou a lida pelo navegador."""
    if not link:
        return None
    call = V2Call.query.filter(V2Call.lead_id == lead.id, V2Call.record_url == link, V2Call.duration > 0).first()
    if call is not None:
        return call.duration
    try:
        seconds = int(measured or 0)
    except ValueError:
        return None
    return seconds if 0 < seconds <= 86400 else None


def save_qualification(lead: V2Lead, form, user_id: int, activity=None) -> int:
    """Respostas da conversa com o potencial franqueado (o closer vê em forma de resumo)."""
    data = lead.fields()
    changed = 0
    for key, _label, kind in QUAL_FIELDS:
        if key not in form:
            continue
        value = (form.get(key) or "").strip()[:MAX_NOTE]
        if kind == "yesno" and value not in ("", "Sim", "Não"):
            value = ""
        if (data.get(key) or "") != value:
            data[key] = value
            changed += 1
    recording = (form.get("s2_grav") or "").strip()[:500]
    if recording and not recording.startswith(("https://", "http://")):
        raise Refused("A gravação da ligação precisa ser um link (https://).")
    if "s2_grav" in form:
        same = (data.get("s2_grav") or "") == recording
        seconds = _recording_seconds(lead, recording, form.get("s2_grav_seg")) or (data.get("s2_grav_seg") if same else None)
        if not same:
            data["s2_grav"] = recording
            changed += 1
        if seconds != data.get("s2_grav_seg"):
            data["s2_grav_seg"] = seconds
            if not changed:  # só a duração, lida depois: não é uma nova resposta (sem linha nos registros)
                lead.set_fields(data)
                db.session.commit()
    if changed:
        if any(k in form for k in QUAL_REQUIRED):
            data["qual_at"], data["qual_by"] = now_br().strftime("%Y-%m-%dT%H:%M"), user_id
        lead.set_fields(data)
        lead.updated_at = now_br()
        _log(lead, "dados", text=f"Qualificação do SDR: {qual_count(lead)} de {len(QUAL_REQUIRED)} respostas",
             user_id=user_id, activity=activity)
        db.session.commit()
    return changed


# ------------------------------------------------------------------ direcionar leads para os SDRs
# Só cai no funil de prospecção do SDR o lead que o time direciona para ele (por base, em quantidade, ou escolhendo
# na tabela). Lead sem SDR fica em Leads, como "não direcionado".

MAX_DIRECT = 5000  # leads direcionados de uma vez


def direct_some(leads: list[V2Lead], owner_of: dict[int, int | None], user_id: int, why: str) -> dict[int | None, int]:
    names = people()
    now = now_br()
    given: dict[int | None, int] = {}
    with_open = _with_open_activities([lead.id for lead in leads])
    for lead in leads:
        new_id = owner_of[lead.id]
        if lead.sdr_id == new_id:
            continue
        old = names.get(lead.sdr_id)
        new = names.get(new_id)
        if lead.id in with_open:
            _hand_over(lead, "sdr", lead.sdr_id, new_id)
        _log(lead, "responsavel", text=f"SDR: {old.display_name if old else '—'} → "
                                       f"{new.display_name if new else 'não direcionado'} ({why})",
             user_id=user_id, at=now)
        lead.sdr_id, lead.updated_at = new_id, now
        given[new_id] = given.get(new_id, 0) + 1
    db.session.commit()
    return given


def undirected(lead_base_id: int | None = None):
    """Leads em Lead novo sem SDR (os que ainda não caíram para ninguém)."""
    query = V2Lead.query.filter(V2Lead.sdr_stage == "novo", V2Lead.sdr_id.is_(None))
    return query.filter(V2Lead.lead_base_id == lead_base_id) if lead_base_id else query


def direct_leads(ids, sdr_value, user_id: int) -> tuple[dict[int | None, int], int]:
    """Direciona os leads escolhidos na tabela para um SDR (ou tira o SDR de quem ainda está em Lead novo).
    Devolve (quantos por SDR, quantos ficaram de fora)."""
    try:
        ids = sorted({int(i) for i in ids})[:MAX_DIRECT]
    except (TypeError, ValueError):
        ids = []
    if not ids:
        raise Refused("Marque os leads na tabela.")
    new_id = None
    if sdr_value not in (None, "", "0"):
        new_id = _user_id(sdr_value)
        if new_id is None:
            raise Refused("Escolha o SDR.")
    leads = V2Lead.query.filter(V2Lead.id.in_(ids)).all()
    allowed = [l for l in leads if new_id is not None or l.sdr_stage == "novo"]
    given = direct_some(allowed, {l.id: new_id for l in allowed}, user_id, "escolhido na tabela")
    return given, len(leads) - len(allowed)


def parse_past(value: str | None) -> datetime | None:
    """Data e hora já passada de um campo datetime-local (horário de Brasília). Vazio = None; inválida ou no
    futuro = recusa."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        raise Refused("Data inválida.") from None
    if when > now_br() + timedelta(minutes=5):
        raise Refused("A data não pode ser no futuro.")
    if when.year < 2000:
        raise Refused("Data inválida.")
    return when.replace(second=0, microsecond=0, tzinfo=None)


MAX_FILES = 5
MAX_FILE_MB = 5


def add_note(lead: V2Lead, text: str, user_id: int, at: datetime | None = None, files=()) -> None:
    """Anotação, com arquivos anexados (até 5, de até 5 MB cada; ficam no banco). at: data passada (só o admin
    master, para lançar dados antigos)."""
    from .models import V2LeadFile

    text = (text or "").strip()[:MAX_NOTE]
    files = [f for f in files if f and f.filename]
    if not text and not files:
        raise Refused("Escreva a anotação.")
    if len(files) > MAX_FILES:
        raise Refused(f"Anexe no máximo {MAX_FILES} arquivos por anotação.")
    contents = []
    for upload in files:
        content = upload.read()
        if len(content) > MAX_FILE_MB * 1024 * 1024:
            raise Refused(f"O arquivo {upload.filename} passa de {MAX_FILE_MB} MB.")
        contents.append((upload.filename[-255:], content))
    event = V2LeadEvent(lead_id=lead.id, at=at or now_br(), user_id=user_id, kind="nota",
                        text=text or "Arquivo anexado")
    db.session.add(event)
    db.session.flush()
    for name, content in contents:
        db.session.add(V2LeadFile(lead_id=lead.id, event_id=event.id, filename=name, content=content,
                                  size=len(content), uploaded_at=now_br(), uploaded_by=user_id))
    lead.updated_at = now_br()
    db.session.commit()


# ------------------------------------------------------------------ funil de prospecção (SDR)

def open_meeting(lead: V2Lead) -> V2Meeting | None:
    return V2Meeting.query.filter_by(lead_id=lead.id, status="agendada").order_by(V2Meeting.id.desc()).first()


def last_meeting(lead: V2Lead) -> V2Meeting | None:
    return V2Meeting.query.filter_by(lead_id=lead.id).order_by(V2Meeting.id.desc()).first()


def sdr_targets(lead: V2Lead) -> list[tuple[str, str]]:
    """Etapas para onde o SDR pode mandar o lead agora (Reunião agendada é só pelo agendamento)."""
    stage = lead.sdr_stage
    if stage == "novo":
        return [("tentativa", SDR_LABEL["tentativa"])]
    if stage in ("reuniao", SDR_WIN):
        # 2.0.0-alfa.135: de Reunião agendada só se sai pela reunião (MEETING_HOLDS); reunião realizada é o ganho do SDR
        return []
    return [(k, v) for k, v in SDR_STAGES if k not in ("novo", "reuniao", SDR_WIN, stage)]


MEETING_HOLDS = ("Em Reunião agendada, a etapa só muda pela reunião: registre o resultado dela ou use Remarcar ou Cancelar em "
                 "Agendamento de reunião.")


def waiting(lead: V2Lead) -> bool:
    """Card em Lead novo: a ficha só abre depois do play, que leva para Tentativa de contato (2.0.0-alfa.125)."""
    return lead.sdr_stage == "novo" and not lead.sales_stage and not lead.onb_stage


def is_sdr(user) -> bool:
    return "sdr" in secoes.functions_of(user)


def play_blocker(lead: V2Lead, user) -> str | None:
    """Por que a pessoa não pode dar o play no card (None: pode). O SDR inicia os dele e os que estão sem SDR; o time,
    qualquer um, mas o lead sem SDR só com quem tem a função, porque é dessa pessoa que ele passa a ser."""
    if not is_sdr(user) and lead.sdr_id is None:
        return "Card sem SDR: só quem tem a função SDR em Usuários pode iniciar."
    if not is_team(user) and lead.sdr_id not in (None, user.id):
        return "Esse lead é de outro SDR."
    return None


def play(lead_id: int, user, by: int | None = None) -> V2Lead:
    """Botão de play do card em Lead novo: o lead passa a ser do SDR que clicou e vai para Tentativa de contato, com a
    primeira atividade. Líder ou admin sem a função SDR inicia pelo SDR que já é o responsável. by: quem clicou, quando é o
    admin master vendo como o SDR."""
    by = by or user.id
    # a linha fica travada até gravar: com dois cliques juntos, o segundo já vê o lead iniciado
    lead = V2Lead.query.filter_by(id=lead_id).with_for_update().populate_existing().first()
    if lead is None:
        raise Refused("Esse lead não existe mais.")
    if not waiting(lead):
        who = people().get(lead.sdr_id)
        raise Refused(f"{lead.name} já foi iniciado{f' por {who.display_name}' if who else ''}.")
    blocked = play_blocker(lead, user)
    if blocked:
        raise Refused(blocked)
    if is_sdr(user) and lead.sdr_id != user.id:
        old = people().get(lead.sdr_id)
        lead.sdr_id = user.id
        _log(lead, "responsavel", text=f"SDR: {old.display_name if old else '—'} → {user.display_name} · iniciou o contato",
             user_id=by)
    move_sdr(lead, "tentativa", by)
    return lead


def move_sdr(lead: V2Lead, to: str, user_id: int, reason: str = "", note: str = "", commit: bool = True,
             auto: bool = False, by_result: bool = False) -> None:
    """by_result: a mudança vem do resultado de uma atividade (a confirmação de presença, por exemplo), que é o único
    jeito de sair de Reunião agendada por aqui."""
    if to not in SDR_LABEL:
        raise Refused("Etapa desconhecida.")
    if to == "reuniao":
        raise Refused("Para ir para Reunião agendada, use Agendar reunião (data, hora e closer).")
    if to == SDR_WIN:
        raise Refused("Reunião realizada vem do closer: ele registra que a reunião aconteceu.")
    if lead.sdr_stage == SDR_WIN:
        raise Refused("A reunião já foi realizada: o lead segue com o closer.")
    if lead.sdr_stage == "reuniao":
        if not by_result or to != "reagendar":
            raise Refused(MEETING_HOLDS)
        current = open_meeting(lead)
        if current is None or meeting_passed(current):
            raise Refused("A reunião já começou ou já teve resultado: só o closer registra o que aconteceu.")
    elif to not in dict(sdr_targets(lead)):
        if lead.sdr_stage == "novo":
            raise Refused("De Lead novo o lead só vai para Tentativa de contato.")
        raise Refused("O lead não pode ir para essa etapa agora.")
    if to == "perdido":
        if reason not in SDR_LOST:
            raise Refused("Escolha o motivo da perda.")
        lead.lost_reason = reason
    text = f"Motivo: {reason}" if to == "perdido" else None
    if note.strip():
        text = f"{text} · {note.strip()[:MAX_NOTE]}" if text else note.strip()[:MAX_NOTE]
    now = now_br()
    meeting = open_meeting(lead) if lead.sdr_stage == "reuniao" else None
    if meeting is not None:
        meeting.status, meeting.result_at, meeting.result_by = "cancelada", now, user_id
        _log(lead, "resultado", funnel="vendas", text=f"Reunião de {meeting.starts_at:%d/%m %H:%M} cancelada "
                                                     f"pelo SDR ({SDR_LABEL[to]})", user_id=user_id, at=now)
        _set_sales(lead, None, user_id, "Saiu do funil de vendas (reunião cancelada)", now)
    if auto and text:
        text += " · T2 não conectada e WhatsApp não liberado pela intensidade de mensagens"
    _set_sdr(lead, to, user_id, text, now)
    if commit:
        db.session.commit()


MEETING_FLOORS = ("29", "30")  # andares do Escritório Best


def meeting_place(form) -> str:
    """Local da reunião presencial (2.0.0-alfa.68): Escritório Best (andar 29 ou 30 e a sala) ou outro lugar (nome e
    endereço)."""
    kind = form.get("local", "")
    if kind == "best":
        floor, room = (form.get("andar") or "").strip(), (form.get("sala") or "").strip()
        if floor not in MEETING_FLOORS:
            raise Refused("Reunião no Escritório Best: escolha o andar (29 ou 30).")
        if not room.isdigit() or len(room) > 6:
            raise Refused("Reunião no Escritório Best: informe o número da sala.")
        return f"Escritório Best · {floor}º andar · sala {int(room)}"
    if kind == "outro":
        name, address = (form.get("local_nome") or "").strip()[:120], (form.get("local_endereco") or "").strip()[:300]
        if not name or not address:
            raise Refused("Reunião em outro local: informe o nome e o endereço do local.")
        return f"{name} · {address}"
    raise Refused("Reunião presencial: escolha o local (Escritório Best ou Outro).")


NO_CLOSER = "Nenhum closer cadastrado: um administrador precisa marcar a função Closer da pessoa em Usuários."


def schedule(lead: V2Lead, form, user_id: int, commit: bool = True, activity=None,
             replacing: V2Meeting | None = None) -> V2Meeting:
    """Agenda a reunião. O lead vai para Reunião agendada nos dois funis. A qualificação do SDR
    não é exigida (2.0.0-alfa.152): dá para preencher antes ou depois. Com `replacing` (Remarcar reunião, 2.0.0-alfa.91), a reunião que estava
    marcada vira no-show do potencial franqueado e o lead continua em Reunião agendada, agora com a nova."""
    from . import atividades

    current = open_meeting(lead)
    if replacing is not None:
        if current is None or current.id != replacing.id:
            raise Refused("Essa reunião já tem resultado. Atualize a página.")
    elif lead.sdr_stage in ("novo", "perdido") or current is not None:
        raise Refused("Só dá para agendar a partir de Tentativa de contato, Retorno de contato ou Reagendar.")
    if lead.sales_stage and lead.sales_stage not in BEFORE_COF:
        raise Refused("O lead já está no funil de vendas.")
    when = parse_when(form.get("quando"))
    if when is None:
        raise Refused("Informe a data e a hora da reunião.")
    if when <= now_br():
        raise Refused("A reunião precisa ser no futuro.")
    closers = closers_only()
    if not closers:
        raise Refused(NO_CLOSER)
    closer = _pick(form.get("closer"), closers, "Escolha o closer da reunião.")
    closer_id = closer.id
    from . import agenda, dados_lead

    agenda.refuse(closer, when, replacing.id if replacing is not None else None)  # 2.0.0-alfa.189
    mode = form.get("tipo", "")
    if mode not in MODES:
        raise Refused("Escolha o tipo de reunião (online ou presencial).")
    link = (form.get("link") or "").strip()
    if mode == "online" and not link.startswith("https://"):
        raise Refused("Reunião online: cole o link da sala (começando com https://).")
    place = meeting_place(form) if mode == "presencial" else None
    email = normalize_email(form.get("email")) if form.get("email") else lead.email
    if not email:
        raise Refused("Para agendar, informe um e-mail válido do potencial franqueado.")
    now = now_br()
    if email != lead.email:
        _log(lead, "dados", text=f"E-mail: {lead.email or '—'} → {email}", user_id=user_id, at=now)
        dados_lead.email_in_bases(lead, email)
        lead.email = email
    again = V2Meeting.query.filter_by(lead_id=lead.id).count() > 0
    if replacing is not None:
        replacing.status, replacing.result_at, replacing.result_by = "noshow_lead", now, user_id
        atividades.on_meeting_replaced(replacing)
        _log(lead, "resultado", funnel="vendas", user_id=user_id, at=now,
             text=f"Reunião de {replacing.starts_at:%d/%m %H:%M}: {MEETING_STATUS['noshow_lead']} · remarcada")
    meeting = V2Meeting(lead_id=lead.id, sdr_id=lead.sdr_id or ver_como.person_id(user_id), closer_id=closer_id, starts_at=when,
                        mode=mode, link=link[:500] if mode == "online" else None, place=place, rescheduled=again,
                        status="agendada", created_at=now, created_by=user_id)
    db.session.add(meeting)
    if lead.sdr_id is None:
        lead.sdr_id = ver_como.person_id(user_id)
    lead.closer_id = closer_id
    closer = db.session.get(User, closer_id)
    what = "Reunião reagendada" if again else "Reunião agendada"
    _log(lead, "reuniao", funnel="sdr", text=f"{what} para {when:%d/%m/%Y %H:%M} com {closer.display_name} "
                                            f"({MODES[mode].lower()}{' · ' + place if place else ''})",
         user_id=user_id, at=now, activity=activity)
    if replacing is None:
        _set_sdr(lead, "reuniao", user_id, "Reunião agendada", now)
    if lead.sales_stage != "reuniao":
        _set_sales(lead, "reuniao", user_id, f"Entrou no funil de vendas de {closer.display_name}", now)
    atividades.on_meeting(lead, meeting, user_id, keep=activity.id if activity is not None else None)
    if commit:
        db.session.commit()
    return meeting


def parse_when(value) -> datetime | None:
    """Campo datetime-local (2026-12-20T14:30), no horário de Brasília."""
    try:
        return datetime.strptime(str(value or "")[:16], "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def can_record(meeting: V2Meeting) -> bool:
    return is_team() or meeting.closer_id == current_user.id


MEETING_PASSED = ("O horário da reunião já passou: não dá mais para remarcar nem cancelar. O closer registra o que "
                  "aconteceu em Status da reunião.")


def meeting_passed(meeting: V2Meeting) -> bool:
    """Chegou a data e a hora (2.0.0-alfa.99): Remarcar e Cancelar somem, só fica Status da reunião."""
    return meeting.starts_at <= now_br()


def cancel_meeting(meeting: V2Meeting, note: str, user_id: int) -> None:
    """Cancelar reunião (2.0.0-alfa.92): no-show do potencial franqueado sem marcar outra. A atividade da reunião é
    cancelada, o lead sai do funil de vendas e volta para o SDR, em Reagendar."""
    record_result(meeting, "noshow_lead", note, user_id, cancelled=True)


MAX_PASTED_LINK = 3000  # o do SharePoint é limpo antes de guardar, em até 500 (duracao_reuniao.clean)


def _set_duration(meeting: V2Meeting, link: str, form) -> None:
    """Guarda a gravação e quantos minutos a reunião teve (2.0.0-alfa.101). A tela já manda a duração lida ao colar o
    link (0: tentou e não conseguiu); sem ela, o servidor lê agora. Não achou, valem os minutos digitados."""
    from . import duracao_reuniao, telefonia

    measured = (form.get("gravacao_seg") or "").strip()
    found = int(measured) if measured.isdecimal() and len(measured) < 6 else 0
    if not found and measured != "0":
        found = duracao_reuniao.seconds(link) or 0
    minutes = (form.get("gravacao_min") or "").strip()
    typed = not found and minutes.isdecimal() and len(minutes) < 5
    if typed:
        found = int(minutes) * 60
    if not 0 < found <= duracao_reuniao.MAX_SECONDS:
        found = meeting.record_seconds if duracao_reuniao.clean(meeting.record_link or "") == link else None
    if not found:  # obrigatória desde a 2.0.0-alfa.105
        raise Refused("Não deu para ler a duração por esse link. Informe quantos minutos a reunião durou.")
    if found != meeting.record_seconds:
        lead = db.session.get(V2Lead, meeting.lead_id)
        _log(lead, "reuniao", funnel="vendas", user_id=current_user.id,
             text=f"Duração da reunião de {meeting.starts_at:%d/%m às %H:%M}: {telefonia.clock(found)} "
                  f"({'informada' if typed else 'lida da gravação'})")
    meeting.record_link, meeting.record_seconds = link, found


def set_held_link(meeting: V2Meeting, form) -> None:
    """Compareceu (2.0.0-alfa.95): a reunião online exige o link da gravação; a presencial, o do Granola
    (obrigatório desde a 2.0.0-alfa.103). "Dei mole, não gravei" dispensa o link: ao registrar
    (2.0.0-alfa.104) e depois, na ficha, enquanto não há link (2.0.0-alfa.105)."""
    from . import duracao_reuniao, resumo_reuniao

    if form.get("sem_gravacao") and not (meeting.record_link or meeting.granola_link):
        if meeting.status == "compareceu" and not meeting.no_record:
            _log(db.session.get(V2Lead, meeting.lead_id), "reuniao", funnel="vendas", user_id=current_user.id,
                 text=f"Reunião de {meeting.starts_at:%d/%m às %H:%M}: não gravada")
        meeting.no_record = True
        return
    link = (form.get("gravacao" if meeting.mode == "online" else "granola") or "").strip()
    if meeting.mode == "online" and len(link) <= MAX_PASTED_LINK:
        link = duracao_reuniao.clean(link)
    if len(link) > 500:
        raise Refused("O link é longo demais.")
    if meeting.mode == "online":
        if not link.startswith("https://") or len(link) < 12:
            raise Refused("Informe o link da reunião gravada (começando com https://).")
        _set_duration(meeting, link, form)
    else:
        if not link:
            raise Refused("Informe o link do Granola.")
        if not resumo_reuniao.is_granola(link):
            raise Refused("O link precisa ser do Granola (https://notes.granola.ai/…).")
        meeting.granola_link = link
    meeting.no_record = False


def record_result(meeting: V2Meeting, status: str, note: str, user_id: int, cancelled: bool = False,
                  form=None) -> None:
    """Resultado da reunião: Compareceu ou No-show (do potencial franqueado ou do closer). No-show leva o lead de volta
    para Reagendar e o tira do funil de vendas. Desde a 2.0.0-alfa.81 o closer registra também antes do horário (o
    potencial franqueado pode remarcar direto com ele)."""
    if status not in RESULTS:
        raise Refused("Escolha o resultado da reunião.")
    if meeting.status != "agendada":
        raise Refused("Essa reunião já tem resultado.")
    if status == "compareceu":
        set_held_link(meeting, form or {})
    now = now_br()
    from . import atividades

    lead = db.session.get(V2Lead, meeting.lead_id)
    if cancelled:
        atividades.on_meeting_replaced(meeting, "Encerrada: reunião cancelada")
    else:
        atividades.on_meeting_result(lead, meeting, status, user_id)
    meeting.status, meeting.result_at, meeting.result_by = status, now, user_id
    meeting.note = (note or "").strip()[:MAX_NOTE] or None
    text = f"Reunião de {meeting.starts_at:%d/%m %H:%M}: {MEETING_STATUS[status]}{' · cancelada' if cancelled else ''}"
    if meeting.no_record:
        text += " · não gravada"
    if meeting.note:
        text += f" · {meeting.note}"
    _log(lead, "resultado", funnel="vendas", text=text, user_id=user_id, at=now)
    if status == "compareceu" and lead.sdr_stage == "reuniao":
        _set_sdr(lead, SDR_WIN, user_id, "Ganho do SDR: reunião realizada", now)
    if status == "compareceu":
        if lead.sales_stage == "reuniao":
            _set_sales(lead, "aguarda_cof", user_id, "Reunião realizada", now)
        atividades.after_held(lead, meeting, user_id)
    if status in NO_SHOW:
        _set_sdr(lead, "reagendar", user_id, MEETING_STATUS[status], now)
        _set_sales(lead, None, user_id, "Saiu do funil de vendas (no-show)", now)
        atividades.after_no_show(lead, status, user_id)
    db.session.commit()


# ------------------------------------------------------------------ funil de vendas (closer)

def held(lead: V2Lead) -> bool:
    """O closer já pode trabalhar o lead no funil de vendas: o potencial franqueado compareceu à reunião ou o card
    entrou direto em COF enviada (2.0.0-alfa.77: o time já apresentou o projeto ao vivo, sem reunião no sistema)."""
    if lead.entrada in DIRECT_ENTRIES:
        return True
    meeting = last_meeting(lead)
    return meeting is not None and meeting.status == "compareceu"


def sales_targets(lead: V2Lead, ready: bool | None = None, wait: str | None = None) -> list[tuple[str, str]]:
    """ready: se a reunião já aconteceu, e wait: cof_wait(), quando quem chama já sabe (o quadro consulta todos de uma vez)."""
    if not lead.sales_stage or lead.onb_stage:
        return []  # depois do ganho com o implantador, o funil de vendas fica só para leitura
    if not (held(lead) if ready is None else ready):
        return []  # primeiro o resultado da reunião
    # o Ganho só sai de Assinatura e pagamento (2.0.0-alfa.87)
    wait = cof_wait(lead) if wait is None else wait
    return [(k, v) for k, v in SALES_STAGES if k != lead.sales_stage and (k != "ganho" or lead.sales_stage == "assinatura")
            and not (wait and k in AFTER_COF) and not _goes_back(lead, k)]


ONLY_FORWARD = "Depois que a COF é enviada, o lead não volta para etapas anteriores: só avança ou vai para Perdido."


def _goes_back(lead: V2Lead, to: str) -> bool:
    """Da etapa COF em diante o lead não volta para ela nem para as de antes (2.0.0-alfa.201). Entre as etapas depois do prazo
    dá para corrigir um avanço errado."""
    return lead.sales_stage in ("cof", *AFTER_COF) and to in (*BEFORE_COF, "cof")


def cof_wait(lead: V2Lead, cof=False) -> str:
    """Por que o lead ainda não pode ir para depois da COF; vazio, já pode (2.0.0-alfa.201): a COF precisa ter sido enviada e os
    10 dias, cumpridos. Vale para todos, inclusive administradores. cof: a que vale, quando quem chama já sabe. Quem já passou
    da etapa sem COF no sistema (antes desta regra) segue adiante."""
    from . import cof_publico, cof_telas

    if not lead.sales_stage or lead.onb_stage or not cof_publico.ligado():
        return ""
    cof = cof_telas.atual(cof_telas.do_lead(lead)) if cof is False else cof
    if cof is None:
        return "" if lead.sales_stage in AFTER_COF else COF_FIRST
    released = cof_telas.liberado(cof.mandado_em)
    if released is None:
        return "A COF ainda não foi enviada. Use o botão Enviar, em COF, na ficha do lead: o prazo de 10 dias conta do envio."
    if released > utcnow():
        return (f"O prazo de 10 dias da COF termina em {cof_telas.br(released, '%d/%m/%Y, às %H:%M')}. Até lá, o lead não avança: "
                "só pode ir para Perdido.")
    return ""


COF_FIRST = "Gere a COF deste lead antes: o botão Gerar COF fica na ficha do lead, em COF."


def cof_missing(lead: V2Lead) -> bool:
    """Falta gerar a COF do lead (2.0.0-alfa.99): sem ela, o card não chega em COF enviada nem pula para depois. Vale
    com o envio de COF ligado (desligado, o sistema só gera a prévia). Conta a COF que a ficha mostra: a ligada ao lead
    ou a do mesmo e-mail ou telefone, fora as excluídas e as canceladas."""
    from . import cof_publico, cof_telas

    return cof_publico.ligado() and cof_telas.atual(cof_telas.do_lead(lead)) is None


def move_sales(lead: V2Lead, to: str, user_id: int, reason: str = "", note: str = "", commit: bool = True,
               implantador=None) -> None:
    """Move no funil de vendas. No Ganho o closer escolhe o implantador e o lead entra no onboarding."""
    if to not in SALES_LABEL:
        raise Refused("Etapa desconhecida.")
    if not lead.sales_stage:
        raise Refused("O lead não está no funil de vendas.")
    if lead.onb_stage:
        raise Refused("O contrato já foi ganho e o lead está no onboarding.")
    if to == "ganho" and held(lead) and lead.sales_stage != "assinatura":
        raise Refused(f"O Ganho só sai da etapa {SALES_LABEL['assinatura']}.")
    if not held(lead):
        raise Refused("Registre que o potencial franqueado compareceu à reunião antes de mover no funil de vendas.")
    if to == lead.sales_stage:
        raise Refused(f"O lead já está em {SALES_LABEL[to]}.")
    if _goes_back(lead, to):
        raise Refused(ONLY_FORWARD)
    if to == "cof" and cof_missing(lead):
        raise Refused(COF_FIRST)
    if to in AFTER_COF and (wait := cof_wait(lead)):
        raise Refused(wait)
    if to == "perda":
        if reason not in SALES_LOST:
            raise Refused("Escolha o motivo da perda.")
        lead.sales_lost_reason = reason
    impl = None
    if to == "ganho" and not lead.onb_stage:
        impl = _pick(implantador, implantador_choices(), "Escolha o implantador que vai cuidar do onboarding.")
    text = f"Motivo: {reason}" if to == "perda" else None
    if note.strip():
        text = f"{text} · {note.strip()[:MAX_NOTE]}" if text else note.strip()[:MAX_NOTE]
    _set_sales(lead, to, user_id, text)
    if impl is not None:
        start_onboarding(lead, impl, user_id)
    if commit:
        db.session.commit()


# ------------------------------------------------------------------ onboarding (implantador)

def start_onboarding(lead: V2Lead, impl: User, user_id: int | None, starts_on: date | None = None) -> None:
    """Contrato ganho: o lead vai para Início do onboarding com o implantador escolhido, com todos os dados, notas e
    registros. O closer continua vendo o lead (leitura) na coluna Ganho do funil de vendas."""
    lead.impl_id = impl.id
    _log(lead, "responsavel", text=f"Implantador: {impl.display_name}", user_id=user_id)
    _set_onb(lead, "inicio", user_id)
    from . import onboarding

    db.session.flush()
    onboarding.ensure_plan(lead, user_id, starts_on)


def onb_targets(lead: V2Lead) -> list[tuple[str, str]]:
    if not lead.onb_stage:
        return []
    return [(k, v) for k, v in ONB_STAGES if k != lead.onb_stage]


def move_onb(lead: V2Lead, to: str, user_id: int, reason: str = "", note: str = "", commit: bool = True,
             consultor=None) -> None:
    """Move no funil de onboarding. Perda pede o motivo; Ganho pede o consultor estratégico (o franqueado vai para
    o Ongoing)."""
    if to not in ONB_LABEL:
        raise Refused("Etapa desconhecida.")
    if not lead.onb_stage:
        raise Refused("O lead não está no onboarding.")
    if to not in dict(onb_targets(lead)):
        raise Refused(f"O lead já está em {ONB_LABEL[to]}.")
    if to == "perda":
        if reason not in ONB_LOST:
            raise Refused("Escolha o motivo da perda.")
        lead.onb_lost_reason = reason
    person = None
    if to == "ganho":
        person = _pick(consultor, consultor_choices(), "Escolha o consultor estratégico que vai acompanhar o "
                                                       "franqueado no Ongoing.")
    text = f"Motivo: {reason}" if to == "perda" else None
    if note.strip():
        text = f"{text} · {note.strip()[:MAX_NOTE]}" if text else note.strip()[:MAX_NOTE]
    _set_onb(lead, to, user_id, text)
    if person is not None and lead.consultor_id != person.id:
        lead.consultor_id = person.id
        _log(lead, "responsavel", text=f"Consultor estratégico: {person.display_name} · segue para o Ongoing",
             user_id=user_id)
    if commit:
        db.session.commit()


# ------------------------------------------------------------------ telas

def events(lead: V2Lead) -> list[V2LeadEvent]:
    return V2LeadEvent.query.filter_by(lead_id=lead.id).order_by(V2LeadEvent.at.desc(), V2LeadEvent.id.desc()).all()


def change_event_date(lead: V2Lead, event: V2LeadEvent, when: datetime, user_id: int) -> datetime:
    """Admin master: muda a data de um acontecimento do lead (também para trás, para lançar dados antigos). As
    datas que dependem dele acompanham (entrada na etapa atual, criação do lead) e a mudança fica no registro."""
    old = event.at
    event.at = when
    db.session.flush()
    if event.kind == "criado":
        lead.created_at = when
    for funnel, attr, stage in (("sdr", "sdr_stage_at", lead.sdr_stage), ("vendas", "sales_stage_at", lead.sales_stage),
                                ("onboarding", "onb_stage_at", lead.onb_stage)):
        if not stage:
            continue
        last = (V2LeadEvent.query.filter(V2LeadEvent.lead_id == lead.id, V2LeadEvent.funnel == funnel,
                                         V2LeadEvent.kind.in_(("criado", "etapa")), V2LeadEvent.to_stage == stage)
                .order_by(V2LeadEvent.at.desc(), V2LeadEvent.id.desc()).first())
        if last is not None:
            setattr(lead, attr, last.at)
    _log(lead, "dados", user_id=user_id,
         text=f"Data de um registro alterada pelo admin master: de {old:%d/%m/%Y %H:%M} para {when:%d/%m/%Y %H:%M}")
    lead.updated_at = now_br()
    db.session.commit()
    return old


JOURNEY = {
    "prospeccao": ("Prospecção", "Enquanto era lead, com o SDR, no funil de prospecção"),
    "vendas": ("Com os closers", "Depois da reunião agendada, no funil de vendas"),
    "onboarding": ("Cliente · onboarding", "Depois do contrato ganho, com o implantador"),
    "ongoing": ("Cliente · ongoing", "Depois do onboarding concluído, com o consultor estratégico"),
}


def journey(events_desc: list[V2LeadEvent]) -> list[dict]:
    """O registro do lead em fases da jornada (prospecção → closers → onboarding → ongoing), do mais recente ao mais
    antigo. Entra em "closers" quando o lead entra no funil de vendas; volta para a prospecção se sair dele
    (no-show); o ganho do contrato abre o onboarding e o ganho do onboarding, o ongoing. Cada vez que a fase muda,
    começa um trecho novo."""
    segments, phase = [], "prospeccao"
    for event in reversed(events_desc):
        current = phase
        if event.kind == "etapa" and event.funnel == "vendas":
            current = "vendas"
            phase = "prospeccao" if not event.to_stage else ("onboarding" if event.to_stage == "ganho" else "vendas")
        elif event.kind == "etapa" and event.funnel == "onboarding":
            current = "onboarding"
            phase = "ongoing" if event.to_stage == "ganho" else "onboarding"
        if not segments or segments[-1]["phase"] != current:
            label, hint = JOURNEY[current]
            segments.append({"phase": current, "label": label, "hint": hint, "events": [], "start": event.at})
        segments[-1]["events"].append(event)
        segments[-1]["end"] = event.at
    for segment in segments:
        segment["events"].reverse()
    if segments and phase != segments[-1]["phase"]:  # a fase nova já começou (ex.: contrato ganho), ainda sem registro
        label, hint = JOURNEY[phase]
        segments.append({"phase": phase, "label": label, "hint": hint, "events": [], "start": segments[-1]["end"],
                         "end": None})
    return list(reversed(segments))


def stage_times(lead: V2Lead, funnel: str) -> list[dict]:
    """Tempo em cada etapa de um funil, pelo registro (informação do líder e do admin)."""
    rows = (V2LeadEvent.query.filter_by(lead_id=lead.id, funnel=funnel)
            .filter(V2LeadEvent.kind.in_(("criado", "etapa"))).order_by(V2LeadEvent.at, V2LeadEvent.id).all())
    labels = FUNNEL_LABELS.get(funnel, SALES_LABEL)
    out, now = [], now_br()
    for i, row in enumerate(rows):
        if not row.to_stage:
            continue
        end = rows[i + 1].at if i + 1 < len(rows) else now
        out.append({"stage": labels.get(row.to_stage, row.to_stage), "start": row.at, "days": (end - row.at).days,
                    "hours": int((end - row.at).total_seconds() // 3600), "current": i + 1 == len(rows)})
    return out


def stage_totals(lead: V2Lead, funnel: str) -> dict[str, timedelta]:
    """Tempo somado em cada etapa de um funil (a barra de etapas da ficha mostra embaixo do nome)."""
    rows = (V2LeadEvent.query.filter_by(lead_id=lead.id, funnel=funnel)
            .filter(V2LeadEvent.kind.in_(("criado", "etapa"))).order_by(V2LeadEvent.at, V2LeadEvent.id).all())
    out: dict[str, timedelta] = {}
    now = now_br()
    for i, row in enumerate(rows):
        if not row.to_stage:
            continue
        end = rows[i + 1].at if i + 1 < len(rows) else now
        out[row.to_stage] = out.get(row.to_stage, timedelta()) + max(end - row.at, timedelta())
    return out


@dataclass
class Column:
    key: str
    label: str
    leads: list = field(default_factory=list)
    count: int = 0


MAX_CARDS = 60
ENTRY_COF = "cof"  # V2Lead.entrada: card criado direto em COF enviada (Gerar COF sem vincular a um lead)
ENTRY_PIPE = "pipedrive"  # contato levado da base direto ao Pipeline do Closer: a reunião aconteceu fora daqui (alfa.202)
DIRECT_ENTRIES = (ENTRY_COF, ENTRY_PIPE)
COF_ORIGIN = "Contato direto (COF)"
NO_OWNER = -1  # filtro "Sem SDR" do Pipeline SDR (2.0.0-alfa.75)


BOARDS = {"sdr": (SDR_STAGES, "sdr_stage", "sdr_id", "sdr_stage_at"),
          "vendas": (SALES_STAGES, "sales_stage", "closer_id", "sales_stage_at"),
          "onboarding": (ONB_STAGES, "onb_stage", "impl_id", "onb_stage_at")}
FUNNEL_LABELS = {"sdr": SDR_LABEL, "vendas": SALES_LABEL, "onboarding": ONB_LABEL}


def closer_ready():
    """Condição do Pipeline Closer (2.0.0-alfa.92): em Reunião agendada só entra o lead com a atividade da reunião em
    aberto, ou com a reunião já realizada (esperando o closer mover o card). As outras etapas não mudam."""
    from .models import V2Activity

    pending = db.session.query(V2Activity.id).join(V2Meeting, V2Meeting.id == V2Activity.meeting_id).filter(
        V2Activity.lead_id == V2Lead.id, V2Activity.kind == "meeting", V2Activity.done.is_(False),
        V2Activity.cancelled.is_(False), V2Meeting.status == "agendada").exists()
    done = db.session.query(V2Meeting.id).filter(V2Meeting.lead_id == V2Lead.id,
                                                 V2Meeting.status == "compareceu").exists()
    return or_(V2Lead.sales_stage != "reuniao", pending, done)


def board(funnel: str, owner_id: int | None = None, search: str = "", full: str = "") -> list[Column]:
    """Colunas de um funil com os leads que a pessoa vê (filtro por responsável e busca por nome ou telefone).
    full: etapa que mostra todos os leads ("ver todos", desde a 2.0.0-alfa.57); as outras param em MAX_CARDS."""
    stages, attr_name, owner_name, since_name = BOARDS[funnel]
    attr, owner_col = getattr(V2Lead, attr_name), getattr(V2Lead, owner_name)
    query = visible()
    if funnel == "sdr" and not is_team() and is_sdr(current_user):
        # 2.0.0-alfa.125: o SDR também vê os cards sem SDR em Lead novo, para dar o play e ficar com o lead
        query = V2Lead.query.filter(or_(V2Lead.id.in_(query.with_entities(V2Lead.id)),
                                        and_(V2Lead.sdr_stage == "novo", V2Lead.sdr_id.is_(None))))
    query = query.filter(attr.isnot(None))
    if funnel == "sdr":
        # o que foi direcionado para algum SDR e, desde a 2.0.0-alfa.75, os cards sem SDR em Lead novo (criados a
        # partir das bases de leads, para o time direcionar). Os leads sem SDR das Bases de leads antigas da 2.0
        # (lead_base_id, fora do menu desde a alfa.45) continuam fora do quadro.
        query = query.filter(or_(V2Lead.sdr_id.isnot(None),
                                 and_(V2Lead.sdr_stage == "novo", V2Lead.lead_base_id.is_(None))))
    if funnel == "vendas":
        query = query.filter(closer_ready())
    if owner_id == NO_OWNER:
        query = query.filter(owner_col.is_(None))
    elif owner_id:
        query = query.filter(owner_col == owner_id)
    query = search_filter(query, search)
    counts = dict(query.with_entities(attr, func.count(V2Lead.id)).group_by(attr).all())
    since = getattr(V2Lead, since_name)
    columns = []
    for key, label in stages:
        rows = query.filter(attr == key).order_by(since.asc() if key == "novo" else since.desc())
        if key != full:
            rows = rows.limit(MAX_CARDS)
        columns.append(Column(key, label, rows.all(), counts.get(key, 0)))
    return columns


def search_filter(query, search: str):
    """Leads com o nome, o e-mail (2.0.0-alfa.177) ou o telefone digitado."""
    from .busca_leads import match

    search = " ".join((search or "").split())[:80]
    return query.filter(match(search, V2Lead.name, V2Lead.email, V2Lead.phone)) if search else query


CAN_SCHEDULE = ("tentativa", "retorno", "reagendar")  # etapas de onde a barra da ficha agenda a reunião


def board_moves(funnel: str, leads: list[V2Lead], user) -> dict[int, dict]:
    """Para onde cada card pode ser arrastado no quadro (2.0.0-alfa.153), com as mesmas regras da ficha. go: etapas, com a
    janela da ficha que a etapa pede ("perdido:perdido"); hold: por que o card não anda agora. Fora do dicionário, a pessoa
    só vê o card. Quem decide de verdade continua sendo o envio (play, move_sdr, move_sales e move_onb)."""
    ids = [lead.id for lead in leads]
    if not ids:
        return {}
    windows = {"perdido": "perdido", "perda": "perdido", "ganho": "ganho"}
    can = {"sdr": can_work_sdr, "vendas": can_work_sales, "onboarding": can_work_onb}[funnel]
    last = {}
    if funnel != "onboarding":
        for meeting in V2Meeting.query.filter(V2Meeting.lead_id.in_(ids)).order_by(V2Meeting.id):
            last[meeting.lead_id] = meeting
    cofs = {}
    if funnel == "vendas":
        from . import cof_telas

        cofs = cof_telas.atuais(leads)
    moves = {}
    for lead in leads:
        hold, keys = "", []
        if funnel == "sdr" and waiting(lead):
            hold = play_blocker(lead, user) or ""
            keys = [] if hold else ["tentativa"]
        elif not can(lead):
            continue
        elif funnel == "sdr":
            keys = [k for k, _label in sdr_targets(lead)]
            open_now = lead.id in last and last[lead.id].status == "agendada"
            if lead.sdr_stage in CAN_SCHEDULE and not open_now:
                keys.append("reuniao:agendar")
            hold = {"reuniao": MEETING_HOLDS, SDR_WIN: "A reunião já foi realizada: o lead segue com o closer."}.get(lead.sdr_stage, "")
        elif funnel == "vendas":
            ready = lead.entrada in DIRECT_ENTRIES or (lead.id in last and last[lead.id].status == "compareceu")
            wait = cof_wait(lead, cofs.get(lead.id))
            keys = [k for k, _label in sales_targets(lead, ready, wait)]
            hold = ("O contrato já foi ganho: o lead segue no onboarding." if lead.onb_stage else
                    "Registre antes o resultado da reunião, na ficha do lead." if not ready else
                    wait or (ONLY_FORWARD if _goes_back(lead, "cof") else ""))
        else:
            keys = [k for k, _label in onb_targets(lead)]
        moves[lead.id] = {"go": " ".join(f"{k}:{windows[k]}" if k in windows else k for k in keys), "hold": hold}
    return moves


def funnel_choices() -> list[tuple[str, list[tuple[str, str]]]]:
    """Filtro "Todos os funis": o funil inteiro ou uma etapa dele."""
    return [("Pipeline SDR", [("sdr", "Pipeline SDR: todas as etapas")]
             + [(f"sdr:{k}", f"SDR · {v}") for k, v in SDR_STAGES]),
            ("Pipeline Closer", [("vendas", "Pipeline Closer: todas as etapas")]
             + [(f"vendas:{k}", f"Vendas · {v}") for k, v in SALES_STAGES]),
            ("Onboarding", [("onboarding", "Onboarding: todas as etapas")]
             + [(f"onboarding:{k}", f"Onboarding · {v}") for k, v in ONB_STAGES])]


def origin_choices() -> list[str]:
    rows = visible(db.session.query(V2Lead.origin)).filter(V2Lead.origin.isnot(None)).distinct().all()
    return sorted({o for (o,) in rows if o}, key=str.lower)


def owner_choices() -> list[User]:
    """Filtro "Todos os responsáveis": quem tem algum lead, como SDR ou como closer."""
    ids = {i for col in (V2Lead.sdr_id, V2Lead.closer_id, V2Lead.impl_id)
           for (i,) in db.session.query(col).distinct() if i}
    return sorted([u for u in people().values() if u.id in ids], key=lambda u: u.display_name.lower())


def manual_leads() -> BaseLeads | None:
    """Quadro "Inseridos individualmente no sistema" de Bases de leads (2.0.0-alfa.45): os leads cadastrados um a um
    (Novo lead), fora de qualquer base, que a pessoa vê. Trabalhado = já saiu de Lead novo. None sem acesso ao CRM."""
    if not can_open():
        return None
    out = BaseLeads()
    rows = visible().filter(V2Lead.lead_base_id.is_(None), V2Lead.base_id.is_(None)).with_entities(
        V2Lead.sdr_stage, V2Lead.sales_stage, func.count(V2Lead.id)).group_by(V2Lead.sdr_stage, V2Lead.sales_stage)
    for sdr_stage, sales_stage, count in rows:
        out.total += count
        out.stages[sdr_stage] = out.stages.get(sdr_stage, 0) + count
        if sdr_stage != "novo" or sales_stage:
            out.worked += count
    return out


def leads_page(search: str = "", funnel: str = "", origin: str = "", owner_id: int | None = None, page: int = 1,
               per_page: int = 50, lead_base_id: int | None = None, manual: bool = False):
    """Tabela de Leads: busca por nome ou telefone, funil (ou etapa), origem e responsável. Responsável é o closer
    quando o lead está no funil de vendas; senão, o SDR."""
    query = visible()
    kind, _, stage = (funnel or "").partition(":")
    if kind == "sdr":
        query = query.filter(V2Lead.sales_stage.is_(None))
        if stage in SDR_LABEL:
            query = query.filter(V2Lead.sdr_stage == stage)
    elif kind == "vendas":
        query = query.filter(V2Lead.sales_stage.isnot(None))
        if stage in SALES_LABEL:
            query = query.filter(V2Lead.sales_stage == stage)
    elif kind == "onboarding":
        query = query.filter(V2Lead.onb_stage.isnot(None))
        if stage in ONB_LABEL:
            query = query.filter(V2Lead.onb_stage == stage)
    if origin:
        query = query.filter(V2Lead.origin == origin)
    if lead_base_id:
        query = query.filter(V2Lead.lead_base_id == lead_base_id)
    if manual:  # inseridos individualmente (Novo lead), fora das bases
        query = query.filter(V2Lead.lead_base_id.is_(None), V2Lead.base_id.is_(None))
    onb, no_onb = V2Lead.onb_stage.isnot(None), V2Lead.onb_stage.is_(None)
    if owner_id == -1:
        query = query.filter(or_(onb & V2Lead.impl_id.is_(None),
                                 no_onb & V2Lead.sales_stage.isnot(None) & V2Lead.closer_id.is_(None),
                                 V2Lead.sales_stage.is_(None) & V2Lead.sdr_id.is_(None)))
    elif owner_id:
        query = query.filter(or_(onb & (V2Lead.impl_id == owner_id),
                                 no_onb & (V2Lead.sales_stage.isnot(None)) & (V2Lead.closer_id == owner_id),
                                 (V2Lead.sales_stage.is_(None)) & (V2Lead.sdr_id == owner_id)))
    query = search_filter(query, search)
    total = query.count()
    rows = query.order_by(V2Lead.updated_at.desc(), V2Lead.id.desc()).offset((page - 1) * per_page).limit(per_page)
    return rows.all(), total


def owner_of(lead: V2Lead) -> int | None:
    if lead.onb_stage:
        return lead.impl_id
    return lead.closer_id if lead.sales_stage else lead.sdr_id


def stage_label(lead: V2Lead) -> str:
    if lead.onb_stage:
        return f"Onboarding · {ONB_LABEL.get(lead.onb_stage, lead.onb_stage)}"
    if lead.sales_stage:
        return f"Vendas · {SALES_LABEL.get(lead.sales_stage, lead.sales_stage)}"
    return f"SDR · {SDR_LABEL.get(lead.sdr_stage, lead.sdr_stage)}"


def time_in_stage(lead: V2Lead, now: datetime | None = None) -> str:
    """Há quanto tempo o lead está na etapa atual: "3d 1h", "5h 20min", "12min"."""
    since = lead.onb_stage_at if lead.onb_stage else lead.sales_stage_at if lead.sales_stage else lead.sdr_stage_at
    if since is None:
        return "—"
    minutes = max(int(((now or now_br()) - since).total_seconds() // 60), 0)
    days, rest = divmod(minutes, 24 * 60)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {mins}min"
    return f"{mins}min"


WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@dataclass
class NextStep:
    text: str
    late: bool = False
    today: bool = False
    icon: str = "calendar"


def next_step(meeting: V2Meeting | None, now: datetime | None = None) -> NextStep | None:
    """Próximo passo do lead: a reunião agendada que ainda não teve resultado (o CRM ainda não tem tarefas)."""
    if meeting is None:
        return None
    now = now or now_br()
    when = meeting.starts_at
    day = when.date()
    hour = when.strftime("%H:%M")
    if day == now.date():
        label = f"Hoje, {hour}"
    elif day == now.date() + timedelta(days=1):
        label = f"Amanhã, {hour}"
    else:
        label = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}, {hour}"
    late = when < now
    return NextStep(text=f"Atrasada · {label}" if late else f"Reunião · {label}", late=late,
                    today=day == now.date() and not late, icon="calendar")


def meetings_by_lead(lead_ids) -> dict[int, V2Meeting]:
    """Reunião em aberto de cada lead (cards de Reunião agendada)."""
    if not lead_ids:
        return {}
    rows = V2Meeting.query.filter(V2Meeting.lead_id.in_(list(lead_ids)), V2Meeting.status == "agendada").all()
    return {m.lead_id: m for m in rows}


def modes_by_lead(lead_ids) -> dict[int, str]:
    """Online ou presencial: o tipo da última reunião de cada lead (também depois de registrado o comparecimento)."""
    if not lead_ids:
        return {}
    rows = (db.session.query(V2Meeting.lead_id, V2Meeting.mode).filter(V2Meeting.lead_id.in_(list(lead_ids)))
            .order_by(V2Meeting.id))
    return {lead_id: mode for lead_id, mode in rows}


# ------------------------------------------------------------------ métricas (reuniões e no-show)

@dataclass
class Rates:
    scheduled: int = 0  # 1ª reunião criada no período (ganho do SDR)
    rescheduled: int = 0  # reuniões criadas para quem já tinha tido reunião
    booked: int = 0  # reuniões marcadas para o período (sem as canceladas)
    held: int = 0  # compareceu
    noshow_lead: int = 0
    noshow_closer: int = 0
    canceled: int = 0
    to_record: int = 0  # já passou do horário e ninguém registrou

    @property
    def noshow(self) -> int:
        return self.noshow_lead + self.noshow_closer

    @property
    def show_rate(self) -> float | None:
        done = self.held + self.noshow
        return self.held / done if done else None

    @property
    def noshow_rate(self) -> float | None:
        done = self.held + self.noshow
        return self.noshow / done if done else None


def month_bounds(month: date) -> tuple[datetime, datetime]:
    start = datetime(month.year, month.month, 1)
    return start, datetime.combine(month_end(month), datetime.min.time()) + timedelta(days=1)


def _meetings_query():
    query = V2Meeting.query
    if is_team():
        return query
    return query.filter(or_(V2Meeting.sdr_id == current_user.id, V2Meeting.closer_id == current_user.id))


def rates(month: date, attr: str | None = None) -> tuple[Rates, dict[int, Rates]]:
    """(total, por pessoa) do mês. attr = "sdr_id" ou "closer_id" para a quebra por pessoa."""
    start, end = month_bounds(month)
    now = now_br()
    total, per = Rates(), {}

    def bucket(meeting):
        key = getattr(meeting, attr) if attr else None
        return per.setdefault(key, Rates()) if attr else None

    for m in _meetings_query().filter(V2Meeting.created_at >= start, V2Meeting.created_at < end):
        for target in (total, bucket(m)):
            if target is None:
                continue
            if m.rescheduled:
                target.rescheduled += 1
            else:
                target.scheduled += 1
    for m in _meetings_query().filter(V2Meeting.starts_at >= start, V2Meeting.starts_at < end):
        for target in (total, bucket(m)):
            if target is None:
                continue
            if m.status == "cancelada":
                target.canceled += 1
                continue
            target.booked += 1
            if m.status == "compareceu":
                target.held += 1
            elif m.status == "noshow_lead":
                target.noshow_lead += 1
            elif m.status == "noshow_closer":
                target.noshow_closer += 1
            elif m.starts_at <= now:
                target.to_record += 1
    return total, per


def stage_counts(funnel: str) -> list[tuple[str, str, int]]:
    stages, attr_name, _o, _s = BOARDS[funnel]
    attr = getattr(V2Lead, attr_name)
    query = visible().filter(attr.isnot(None))
    if funnel == "sdr":
        query = query.filter(V2Lead.sdr_id.isnot(None))
    if funnel == "vendas":
        query = query.filter(closer_ready())
    counts = dict(query.with_entities(attr, func.count(V2Lead.id)).group_by(attr).all())
    return [(k, label, counts.get(k, 0)) for k, label in stages]


def won_in(month: date) -> int:
    """Contratos (Ganho no funil de vendas) no mês, pelo registro."""
    start, end = month_bounds(month)
    query = (V2LeadEvent.query.filter(V2LeadEvent.kind == "etapa", V2LeadEvent.funnel == "vendas",
                                      V2LeadEvent.to_stage == "ganho", V2LeadEvent.at >= start, V2LeadEvent.at < end))
    if not is_team():
        query = query.join(V2Lead, V2Lead.id == V2LeadEvent.lead_id).filter(V2Lead.closer_id == current_user.id)
    return query.count()


def created_in(month: date) -> int:
    start, end = month_bounds(month)
    return visible().filter(V2Lead.created_at >= start, V2Lead.created_at < end).count()


def meeting_lists() -> dict:
    """Reuniões para registrar (já começaram), as próximas e as últimas com resultado."""
    now = now_br()
    base = _meetings_query()
    return {
        "to_record": base.filter(V2Meeting.status == "agendada", V2Meeting.starts_at <= now)
        .order_by(V2Meeting.starts_at).limit(100).all(),
        "upcoming": base.filter(V2Meeting.status == "agendada", V2Meeting.starts_at > now)
        .order_by(V2Meeting.starts_at).limit(100).all(),
        "done": base.filter(V2Meeting.status != "agendada").order_by(V2Meeting.id.desc()).limit(50).all(),
    }


def leads_by_id(ids) -> dict[int, V2Lead]:
    ids = list({i for i in ids if i})
    return {lead.id: lead for lead in V2Lead.query.filter(V2Lead.id.in_(ids)).all()} if ids else {}

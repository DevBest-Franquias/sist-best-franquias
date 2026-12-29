"""Contatos feitos com um lead da base (2.0.0-alfa.206): ver, trazer do Pipedrive o que falta e registrar à mão.

É a tabela activity que diz se o contato já foi abordado. Aqui ela só ganha linhas desse telefone: o que é trazido do Pipedrive não
entra no espelho das ligações do time (os números do 1.x não mudam) e o registro à mão guarda quem fez, para poder apagar."""

import time
from datetime import date

from .. import pipedrive as pd
from ..goals import now_br
from ..models import (CHANNELS, Activity, ActivityUpload, Contact, PipedriveActivity, PipedriveActivityType, PipedrivePerson, User,
                      db, manual_hash)
from . import crm, pipe_historico

MAX_TIMES = 20
MAX_PEOPLE = 5


def manual_rows(contact: Contact) -> list[tuple[Activity, User | None]]:
    """Registros feitos à mão, do mais novo ao mais antigo, com quem registrou."""
    return (db.session.query(Activity, User).join(ActivityUpload, ActivityUpload.id == Activity.upload_id)
            .outerjoin(User, User.id == ActivityUpload.uploaded_by_id)
            .filter(Activity.phone == contact.phone, ActivityUpload.file_hash.startswith(manual_hash()))
            .order_by(Activity.contact_date.desc(), Activity.id.desc()).all())


def add(contact: Contact, channel: str, day, times, user_id: int) -> int:
    if channel not in CHANNELS:
        raise crm.Refused("Escolha o canal do contato.")
    try:
        day, times = date.fromisoformat(day or ""), int(times or 1)
    except ValueError:
        raise crm.Refused("Informe a data e a quantidade.") from None
    if day > now_br().date() or day.year < 2015:
        raise crm.Refused("A data do contato precisa ser de hoje ou antes.")
    if not 1 <= times <= MAX_TIMES:
        raise crm.Refused(f"Registre de 1 a {MAX_TIMES} contatos por vez.")
    key = manual_hash(channel, user_id)
    upload = ActivityUpload.query.filter_by(file_hash=key).first()
    if upload is None:
        upload = ActivityUpload(channel=channel, filename="Registro à mão", file_hash=key, uploaded_by_id=user_id)
        db.session.add(upload)
        db.session.flush()
    db.session.add_all([Activity(upload_id=upload.id, channel=channel, phone=contact.phone, contact_date=day) for _ in range(times)])
    db.session.commit()
    return times


def remove(contact: Contact, activity_id) -> None:
    """Só o que foi registrado à mão sai por aqui; o que veio do Pipedrive ou de planilha fica."""
    row = next((a for a, _u in manual_rows(contact) if str(a.id) == str(activity_id)), None)
    if row is None:
        raise crm.Refused("Esse registro não existe mais ou não foi feito à mão.")
    db.session.delete(row)
    db.session.commit()


def _look_there(contact: Contact) -> None:
    """Procura o telefone no Pipedrive e atualiza o cadastro de quem tiver. A busca de lá depende de como o número foi
    escrito: tenta inteiro e pelos últimos 8 dígitos, e quem confere se é o mesmo telefone é person_ids."""
    for term in (contact.phone, contact.phone[-8:]):
        body = pd._api_get("/persons/search", {"term": term, "fields": "phone", "limit": MAX_PEOPLE}, timeout=8)
        for item in ((body.get("data") or {}).get("items") or [])[:MAX_PEOPLE]:
            person_id = pd._int((item.get("item") or {}).get("id"))
            if person_id:
                pd.fetch_person(person_id)
        if pipe_historico.person_ids(contact.phone):
            return


def refresh(contact: Contact) -> str:
    """Conta neste contato tudo o que foi feito com ele no Pipedrive. Devolve o que dizer a quem pediu."""
    down = False
    try:
        _look_there(contact)
    except pd.PipedriveAPIError:
        down = True
    people = pipe_historico.person_ids(contact.phone, contact.email)[:MAX_PEOPLE]
    if not people:
        db.session.commit()
        raise crm.Refused("O Pipedrive não respondeu agora. Tente de novo daqui a pouco." if down else
                          "Ninguém no Pipedrive tem esse telefone ou e-mail. Se a abordagem foi por outro número, registre à mão.")
    there = {}
    try:
        there = pipe_historico.fetch_activities(people, time.monotonic() + pipe_historico.BUDGET)
    except pd.PipedriveAPIError:
        down = True
    copied = PipedriveActivity.query.filter(PipedriveActivity.person_id.in_(people)).all()
    for activity in copied:
        pd.sync_base_activity(activity)
    known = {i for (i,) in db.session.query(PipedriveActivity.id).filter(PipedriveActivity.id.in_(list(there) or [0]))}
    channels = dict(db.session.query(PipedriveActivityType.key, PipedriveActivityType.channel))
    other = sum(1 for a in copied if a.done and pd.base_channel(a) not in CHANNELS)
    for key, data in there.items():
        if key in known:
            continue
        kind, at = pd._scalar(data.get("type")), pd._occurred_at(data)
        channel = channels.get(kind, pd._default_channel(kind))
        if channel not in CHANNELS or at is None:
            other += 1
            continue
        Activity.query.filter_by(pd_activity_id=key).delete()
        db.session.add(Activity(upload_id=pd._pipedrive_upload(channel).id, channel=channel, phone=contact.phone,
                                contact_date=pd.to_brasilia(at).date(), pd_activity_id=key))
    db.session.flush()
    # reconhecido pelo e-mail, com outro telefone lá que não está em nenhuma base: conta neste contato
    rows = Activity.query.filter(Activity.pd_activity_id.in_([a.id for a in copied] or [0]), Activity.phone != contact.phone).all()
    in_bases = {p for (p,) in db.session.query(Contact.phone).filter(Contact.phone.in_({r.phone for r in rows} or {""}))}
    for row in rows:
        if row.phone not in in_bases:
            row.phone = contact.phone
    db.session.flush()
    ids = set(there) | {a.id for a in copied}
    counts = dict(db.session.query(Activity.channel, db.func.count(Activity.id)).filter(
        Activity.phone == contact.phone, Activity.pd_activity_id.in_(ids or [0])).group_by(Activity.channel))
    db.session.commit()
    names = [n for (n,) in db.session.query(PipedrivePerson.name).filter(PipedrivePerson.id.in_(people)) if n]
    text = f"No Pipedrive como {names[0]}: " if names else "Pipedrive: "
    text += ", ".join(f"{CHANNELS[k]} {counts[k]}" for k in CHANNELS if counts.get(k)) or "nenhuma ligação ou mensagem concluída"
    if other:
        text += f". Outras {other} concluídas (reunião, tarefa) não contam como contato"
    return text + (". O Pipedrive não respondeu: pode faltar o que é mais antigo." if down else ".")

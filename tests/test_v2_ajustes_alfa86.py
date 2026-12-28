"""2.0.0-alfa.86: ao trocar o SDR ou o closer do lead, as atividades em aberto do antigo passam para o novo."""

from app.models import db
from app.v2.models import V2Activity, V2Lead, V2LeadEvent

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import _open, add_user


def _owners(app, lead_id):
    return {a.kind: a.owner_id for a in _open(app, lead_id)}


def _swap(client, lead_id, role, user_id):
    return client.post(f"/v2/crm/leads/{lead_id}/responsavel", data={"papel": role, "pessoa": user_id or ""})


def test_troca_leva_as_atividades_do_papel(app):
    admin, lead, _ = _setup(app)
    before = _owners(app, lead.id)
    new_sdr, new_closer = add_user(app, "sonia", pd_role="sdr"), add_user(app, "caio", pd_role="closer")
    _swap(admin, lead.id, "sdr", new_sdr)
    assert _owners(app, lead.id) == {"t1": new_sdr, "confirm": new_sdr, "meeting": before["meeting"]}  # a do closer não muda
    _swap(admin, lead.id, "closer", new_closer)
    assert _owners(app, lead.id) == {"t1": new_sdr, "confirm": new_sdr, "meeting": new_closer}
    with app.app_context():
        texts = [e.text for e in V2LeadEvent.query.filter_by(lead_id=lead.id, kind="responsavel")]
        assert any("Sonia" in t and "2 atividades em aberto passaram junto" in t for t in texts)
        # o que já foi encerrado continua no nome de quem estava
        assert all(a.owner_id != new_sdr for a in V2Activity.query.filter_by(lead_id=lead.id, cancelled=True))
    confirm = [a for a in _open(app, lead.id) if a.kind == "confirm"][0]
    page = login(app, "sonia").get(f"/v2/crm/leads/{lead.id}?funil=sdr").get_data(as_text=True)
    assert f"/v2/crm/atividades/{confirm.id}/concluir" in page


def test_mesma_pessoa_nos_dois_papeis_e_sem_ninguem(app):
    admin, lead, _ = _setup(app)
    new_sdr = add_user(app, "sonia", pd_role="sdr")
    closer_id = _owners(app, lead.id)["meeting"]
    _swap(admin, lead.id, "sdr", closer_id)
    assert _owners(app, lead.id) == {"t1": closer_id, "confirm": closer_id, "meeting": closer_id}
    _swap(admin, lead.id, "sdr", new_sdr)  # sai de SDR, mas segue closer: a reunião fica
    assert _owners(app, lead.id) == {"t1": new_sdr, "confirm": new_sdr, "meeting": closer_id}
    _swap(admin, lead.id, "sdr", None)
    assert _owners(app, lead.id) == {"t1": 1, "confirm": 1, "meeting": closer_id}  # com o admin que tirou (alfa.147)
    assert admin.get(f"/v2/crm/leads/{lead.id}?funil=sdr").status_code == 200
    _swap(admin, lead.id, "sdr", new_sdr)
    assert _owners(app, lead.id) == {"t1": new_sdr, "confirm": new_sdr, "meeting": closer_id}


def test_direcionar_varios_leva_as_atividades(app):
    from app.v2 import crm

    admin, lead, _ = _setup(app)
    new_sdr = add_user(app, "sonia", pd_role="sdr")
    with app.app_context():
        crm.direct_some([db.session.get(V2Lead, lead.id)], {lead.id: new_sdr}, new_sdr, "teste")
    assert _owners(app, lead.id)["confirm"] == new_sdr

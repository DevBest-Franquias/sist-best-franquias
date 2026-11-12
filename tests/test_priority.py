import io
from datetime import date, datetime

from openpyxl import load_workbook

from app.models import (
    Activity,
    Base,
    Contact,
    DealStageChange,
    PipedriveActivity,
    PipedriveDeal,
    PipedrivePerson,
    db,
)
from app.pipedrive import _pipedrive_upload, upsert_pipeline, upsert_stage
from app.priority import Signals, classify, contact_signals, contact_tiers, pyramid

from .conftest import xlsx

PHONES = {
    "Atendeu": "11911110001",
    "Respondeu": "11911110002",
    "Reuniao": "11911110003",
    "Perdido": "11911110004",
    "Cansado": "11911110005",
    "Novo": "11911110006",
    "Decisor": "11911110007",
}


def setup_base(app, client):
    rows = [["Nome", "Telefone"]] + [[name, phone] for name, phone in PHONES.items()]
    client.post("/bases/nova", data={"name": "Lista", "file": (io.BytesIO(xlsx(rows)), "b.xlsx")},
                content_type="multipart/form-data")
    with app.app_context():
        upsert_pipeline({"id": 1, "name": "Pré-vendas"})
        for i, name in enumerate(["Lead novo", "Respondido", "Conectado", "Reunião agendada"], start=1):
            upsert_stage({"id": i, "pipeline_id": 1, "name": name, "order_nr": i})
        upload = _pipedrive_upload("ligacao")
        activity_id = 1

        def calls(phone, count, result="nao_atendida"):
            nonlocal activity_id
            for _ in range(count):
                db.session.add(PipedriveActivity(id=activity_id, subject="x", type="call", done=True,
                                                 channel="ligacao", result=result, occurred_at=datetime(2026, 11, 2)))
                db.session.add(Activity(upload_id=upload.id, channel="ligacao", phone=phone,
                                        contact_date=date(2026, 11, 2), pd_activity_id=activity_id))
                activity_id += 1

        calls(PHONES["Atendeu"], 1, "atendida")
        calls(PHONES["Cansado"], 6)
        calls(PHONES["Respondeu"], 2)
        for person_id, (key, stage, status) in enumerate([("Respondeu", 2, "open"), ("Reuniao", 4, "open"),
                                                          ("Perdido", 1, "lost"), ("Decisor", 3, "open")], start=1):
            db.session.add(PipedrivePerson(id=person_id, name=key, phones=PHONES[key]))
            db.session.add(PipedriveDeal(id=person_id, pipeline_id=1, stage_id=stage, person_id=person_id,
                                         owner_id=7, status=status))
            db.session.add(DealStageChange(deal_id=person_id, to_stage_id=stage, owner_id=7,
                                           changed_at=datetime(2026, 11, 1)))
        db.session.commit()
        return Base.query.filter_by(name="Lista").one().id


def tiers_by_name(base):
    names = {c.id: c.full_name for c in Contact.query.filter_by(base_id=base.id)}
    return {names[cid]: tier for cid, tier in contact_tiers(base).items()}


def test_tier_rules(app, client):
    base_id = setup_base(app, client)
    with app.app_context():
        base = db.session.get(Base, base_id)
        tiers = tiers_by_name(base)
        assert {name: t.key for name, t in tiers.items()} == {
            "Atendeu": "A", "Respondeu": "A", "Reuniao": "convertido", "Perdido": "C",
            "Cansado": "C", "Novo": "B", "Decisor": "A"}
        assert tiers["Atendeu"].reason == "Já atendeu uma ligação"
        assert tiers["Cansado"].reason == "6 tentativas sem resposta (nutrição)"
        assert tiers["Decisor"].reason.startswith("Conversou com o cliente")
        assert "Respondido" in tiers["Respondeu"].reason

        signals = contact_signals(base_id)
        levels = pyramid(contact_tiers(base), signals).levels
        assert (levels["A"].total, levels["A"].worked) == (3, 2)
        assert levels["convertido"].total == 1 and levels["C"].total == 2

        # base A ou em foco: quem não deu sinal sobe; base C: desce
        base.priority = "A"
        assert tiers_by_name(base)["Novo"].key == "A"
        base.priority = "C"
        assert tiers_by_name(base)["Novo"].key == "C"
        assert tiers_by_name(base)["Atendeu"].key == "A"  # sinal de interesse vale mais que a base
        base.is_focus = True
        assert tiers_by_name(base)["Novo"].reason == "Base em foco do gestor"
        assert tiers_by_name(base)["Cansado"].key == "C"  # esgotado continua C mesmo em foco


def test_classify_without_pipedrive():
    base = Base(name="x", priority="B", is_focus=False)
    assert classify(Signals(), base).reason == "Ainda não trabalhado"
    assert classify(Signals(attempts=2), base).key == "B"


def test_base_page_filter_export_and_priority_setting(app, client, user_client):
    base_id = setup_base(app, client)
    page = user_client.get(f"/bases/{base_id}").get_data(as_text=True)
    assert "Pirâmide de prospecção" in page and "Como a prioridade é calculada" in page
    assert "Salvar prioridade" not in page  # só admin muda

    filtered = user_client.get(f"/bases/{base_id}?prioridade=A").get_data(as_text=True)
    assert "3 contato(s) filtrado(s) de 7" in filtered and "Cansado" not in filtered
    both = user_client.get(f"/bases/{base_id}?prioridade=C&prioridade=convertido").get_data(as_text=True)
    assert "3 contato(s) filtrado(s)" in both

    wb = load_workbook(io.BytesIO(user_client.get(f"/bases/{base_id}/exportar.xlsx?prioridade=C").data))
    rows = list(wb.active.values)
    assert rows[0][5:7] == ("Prioridade", "Motivo da prioridade")
    assert sorted(r[0] for r in rows[1:]) == ["Cansado", "Perdido"]

    user_client.post(f"/bases/{base_id}/prioridade", data={"prioridade": "A"})
    with app.app_context():
        assert db.session.get(Base, base_id).priority == "B"
    client.post(f"/bases/{base_id}/prioridade", data={"prioridade": "Z"})
    client.post(f"/bases/{base_id}/prioridade", data={"prioridade": "A"})
    with app.app_context():
        assert db.session.get(Base, base_id).priority == "A"
    assert ">A</span>" in client.get("/").get_data(as_text=True)  # selo no card do dashboard

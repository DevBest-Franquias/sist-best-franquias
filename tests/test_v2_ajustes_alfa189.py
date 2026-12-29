"""2.0.0-alfa.189: o closer da reunião só entre quem tem agenda livre, a agenda em calendário e o e-mail no agendamento."""

from datetime import timedelta

from app.models import Base, Contact, User, db
from app.v2 import atividades as at
from app.v2.models import V2Activity, V2Lead, V2Meeting, V2Template

from .conftest import login
from .test_v2_atividades import _business, _fmt, add_user

FREE, WEEK = "/v2/crm/agenda-closers/livres", "/v2/crm/agenda-closers"


def _scene(app):
    """Dois closers; carla tem reunião às 10h do 3º dia útil. Devolve admin, ids e o horário."""
    admin = login(app, "admin")
    carla, caio = add_user(app, "carla", pd_role="closer"), add_user(app, "caio", pd_role="closer")
    sdr, when = add_user(app, "sergio", pd_role="sdr"), _business(3)
    with app.app_context():
        for name, phone in (("Ray Serenow", "21987650001"), ("Bia Rocha", "21987650002")):
            db.session.add(V2Lead(name=name, phone=phone, email=f"{phone}@x.com", category="outbound", sdr_id=sdr,
                                  sdr_stage="tentativa", sdr_stage_at=at.now_br(), created_at=at.now_br(),
                                  updated_at=at.now_br()))
        db.session.commit()
        ray, bia = (V2Lead.query.filter_by(name=n).one().id for n in ("Ray Serenow", "Bia Rocha"))
        db.session.add(V2Meeting(lead_id=ray, sdr_id=sdr, closer_id=carla, starts_at=when, mode="online", status="agendada",
                                 created_at=at.now_br()))
        db.session.commit()
    return admin, carla, caio, ray, bia, when


def _free(client, when, **args):
    return client.get(FREE, query_string={"quando": _fmt(when), **args}).get_json()


def _post(client, lead_id, closer, when, **extra):
    data = {"quando": _fmt(when), "closer": closer, "tipo": "online", "link": "https://meet.exemplo/a", **extra}
    return client.post(f"/v2/crm/leads/{lead_id}/reuniao", data=data, follow_redirects=True).get_data(as_text=True)


def test_so_os_livres_no_horario(app):
    admin, carla, caio, _ray, _bia, when = _scene(app)
    both = (f'value="{carla}"', f'value="{caio}"')
    # a reunião ocupa 1 hora: conflita com quem começa até 59 minutos antes ou depois
    for minutes, livre in ((0, False), (30, False), (-30, False), (60, True), (-60, True)):
        answer = _free(admin, when + timedelta(minutes=minutes))
        assert (both[0] in answer["options"]) is livre and both[1] in answer["options"]
        assert ("em reunião: carla" in answer["note"].lower()) is not livre
    night = _free(admin, when.replace(hour=20))
    assert night["options"] == "" and "Fora do horário de operação" in night["note"]
    past = _free(admin, when - timedelta(days=60))
    assert past["closed"] and "futuras" in past["note"]
    with app.app_context():  # o horário de operação de cada um vale
        at.set_op(caio, [0, 1, 2, 3, 4], "13:00", "21:00", caio)
        meeting_id = V2Meeting.query.one().id
    assert both[1] in _free(admin, when.replace(hour=20))["options"] and _free(admin, when)["options"] == ""
    assert both[0] in _free(admin, when, reuniao=meeting_id)["options"]  # remarcando a própria reunião


def test_videoconferencia_em_aberto_ocupa(app):
    admin, carla, _caio, ray, _bia, when = _scene(app)
    later = when.replace(hour=15)
    with app.app_context():
        for type_ in ("video", "ligacao"):
            db.session.add(V2Activity(lead_id=ray, owner_id=carla, type=type_, title="Alinhamento", created_at=at.now_br(),
                                      due_at=later if type_ == "video" else when.replace(hour=13)))
        db.session.commit()
    assert f'value="{carla}"' not in _free(admin, later)["options"]
    assert f'value="{carla}"' in _free(admin, when.replace(hour=13))["options"]  # ligação não ocupa


def test_salvar_confere_a_agenda_de_novo(app):
    admin, carla, caio, _ray, bia, when = _scene(app)
    assert "já tem reunião nesse horário" in _post(admin, bia, carla, when + timedelta(minutes=30))
    assert "fora do horário de operação" in _post(admin, bia, carla, when.replace(hour=21))
    with app.app_context():
        assert V2Meeting.query.filter_by(lead_id=bia).count() == 0
    _post(admin, bia, caio, when)
    with app.app_context():
        assert V2Meeting.query.filter_by(lead_id=bia).one().closer_id == caio


def test_agenda_em_calendario(app):
    admin, carla, caio, _ray, _bia, when = _scene(app)
    page = admin.get(WEEK, query_string={"dia": when.date().isoformat()}).get_data(as_text=True)
    assert "10:00 Ray Serenow" in page and f'data-ag-who="{carla}"' in page
    assert f'data-ag-pick="{_fmt(when)}" data-ag-free="{caio}"' in page
    assert f'data-ag-pick="{_fmt(when.replace(hour=11))}" data-ag-free="' in page
    # quem não vê o lead sabe que o horário está ocupado, sem o nome
    add_user(app, "outro", pd_role="sdr")
    page = login(app, "outro").get(WEEK, query_string={"dia": when.date().isoformat()}).get_data(as_text=True)
    assert "10:00 Reunião" in page and "Ray" not in page
    assert app.test_client().get(WEEK).status_code == 302


def test_email_sempre_no_agendamento_e_muda_na_base(app):
    admin, _carla, caio, _ray, bia, when = _scene(app)
    with app.app_context():
        base = Base(name="Feira")
        db.session.add(base)
        db.session.flush()
        db.session.add(Contact(base_id=base.id, full_name="Bia Rocha", first_name="Bia", phone="21987650002",
                               email="21987650002@x.com"))
        db.session.commit()
    page = admin.get(f"/v2/crm/leads/{bia}").get_data(as_text=True)
    form = page.split('id="agendar"')[1].split("</dialog>")[0]
    assert 'name="email" value="21987650002@x.com" required' in form
    assert "Escolha antes a data e a hora" in form and "Ver agenda dos closers" in form
    with app.app_context():
        assert User.query.get(caio).display_name not in form  # ninguém na lista antes da data
    assert "e-mail válido" in _post(admin, bia, caio, when, email="errado")
    _post(admin, bia, caio, when, email="bia@nova.com")
    with app.app_context():
        assert db.session.get(V2Lead, bia).email == "bia@nova.com" and Contact.query.one().email == "bia@nova.com"


def test_variavel_dia_da_semana(app):
    _admin, _carla, _caio, ray, _bia, _when = _scene(app)
    when = _business(3)
    nome = ["segunda", "terça", "quarta", "quinta", "sexta"][when.weekday()]
    with app.test_request_context():
        lead, me = db.session.get(V2Lead, ray), User.query.filter_by(username="sergio").one()
        activity = V2Activity(lead_id=ray, owner_id=me.id, type="whatsapp", title="Aviso")

        def text(body):
            return at.draw(V2Template(title="Aviso", text=body), activity, lead, me)

        assert text("{{data_reuniao}} ({{dia_semana}})") == f"{when:%d/%m} ({nome}-feira)"
        assert text("{{data_reuniao}}") == f"{nome}, {when:%d/%m}"  # sozinha, segue como era
    page = login(app, "admin").get("/v2/crm/mensagens?nova=1").get_data(as_text=True)
    assert 'data-tpl-var="{{dia_semana}}"' in page

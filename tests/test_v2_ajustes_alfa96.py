"""2.0.0-alfa.96: duração da gravação colada na qualificação."""

from app.goals import now_br
from app.models import db
from app.v2.models import V2Call, V2Lead, V2LeadEvent

from .test_v2_ajustes_alfa85 import _setup

LINK = "https://fs7.api4com.com/recordings/a.mp3"


def _seconds(app, lead_id):
    with app.app_context():
        return db.session.get(V2Lead, lead_id).fields().get("s2_grav_seg")


def _events(app, lead_id):
    with app.app_context():
        return V2LeadEvent.query.filter_by(lead_id=lead_id, kind="dados").count()


def test_duracao_lida_pelo_navegador(app):
    admin, lead, _meeting = _setup(app)
    url = f"/v2/crm/leads/{lead.id}"
    page = admin.get(url).get_data(as_text=True)
    assert "data-audio-clock=" in page and 'name="s2_grav_seg"' in page  # link antigo: o navegador lê ao abrir
    admin.post(f"{url}/qualificacao", data={"s2_grav": LINK, "s2_grav_seg": "269"})
    assert _seconds(app, lead.id) == 269
    page = admin.get(url).get_data(as_text=True)
    assert page.count("4min29") >= 2 and "data-audio-clock=" not in page
    before = _events(app, lead.id)
    admin.post(f"{url}/qualificacao", data={"s2_grav": LINK, "s2_grav_seg": ""})  # mesmo link: a duração fica
    assert _seconds(app, lead.id) == 269
    admin.post(f"{url}/qualificacao", data={"s2_grav": LINK, "s2_grav_seg": "300"})
    assert _seconds(app, lead.id) == 300 and _events(app, lead.id) == before
    for bad in ("", "abc", "-5", "999999"):  # link novo sem duração válida: não herda a do anterior
        admin.post(f"{url}/qualificacao", data={"s2_grav": f"https://x.example.com/{bad or 'v'}", "s2_grav_seg": bad})
        assert _seconds(app, lead.id) is None
    admin.post(f"{url}/qualificacao", data={"s2_grav": LINK, "s2_grav_seg": "60"})
    admin.post(f"{url}/qualificacao", data={"s2_grav": "", "s2_grav_seg": "60"})
    assert _seconds(app, lead.id) is None


def test_duracao_da_ligacao_do_bestpipe(app):
    admin, lead, _meeting = _setup(app)
    with app.app_context():
        db.session.add(V2Call(ref="g", user_id=1, lead_id=lead.id, phone="21999990000", source="bestpipe",
                              started_at=now_br(), created_at=now_br(), answered=True, duration=125, status="encerrada",
                              record_url=LINK))
        db.session.commit()
    admin.post(f"/v2/crm/leads/{lead.id}/qualificacao", data={"s2_grav": LINK, "s2_grav_seg": "9"})
    assert _seconds(app, lead.id) == 125
